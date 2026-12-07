"""Prepare the CPU-only Vivado fileset from a single XiangShan RTL directory."""
import filecmp
import re
import shutil
import tempfile
from pathlib import Path


def wrapper(source):
    match = re.search(r'^module XSTop\s*\((.*?)\n\);', source, re.M | re.S)
    if not match:
        raise ValueError('Cannot parse XSTop port list')
    declarations = match.group(1)
    ports = []
    for entry in declarations.split(','):
        m = re.fullmatch(r'\s*(input|output)\s*(\[\d+:\d+\])?\s*(\w+)\s*', entry)
        if not m:
            raise ValueError(f"Unknown XSTop port declaration: {entry}")
        ports.append(m.group(3))
    if len(set(ports)) != len(ports) or not {'io_clock', 'io_systemjtag_jtag_TCK'} <= set(ports):
        raise ValueError("Missing or repeated XSTop ports")
    clock_map = {'io_clock': 'cpu_clock', 'io_systemjtag_jtag_TCK': 'jtag_clock'}
    connections = ',\n'.join(f'    .{p}({clock_map.get(p, p)})' for p in ports)
    text = ('module cpu_measure_top(' + declarations + '\n);\n'
            '  wire cpu_clock, jtag_clock;\n'
            '  BUFG cpu_bufg (.I(io_clock), .O(cpu_clock));\n'
            '  BUFG jtag_bufg (.I(io_systemjtag_jtag_TCK), .O(jtag_clock));\n'
            '  XSTop u_cpu (\n' + connections + '\n  );\nendmodule\n')
    return text


def prepare(source, design):
    top = (source / "XSTop.sv").read_text()
    files = sorted(p for p in source.iterdir() if p.suffix in (".sv", ".v"))
    overrides = {"ClockGate.sv", "array_0_0_ext.v", "array_0_1_ext.v"}
    names = {p.name for p in files}
    if not overrides <= names or "cpu_measure_top.sv" in names:
        raise ValueError(f"Unexpected FPGA module inventory in {source}")
    design.mkdir(exist_ok=True, parents=True)
    inputs = design / "inputs"
    with tempfile.TemporaryDirectory(dir=design) as tmp:
        staged = Path(tmp) / "inputs"
        staged.mkdir()
        for rtl in files:
            dest = staged / rtl.name
            if rtl.name not in overrides:
                shutil.copyfile(rtl, dest)
                continue
            original = rtl.read_text()
            if rtl.name == "ClockGate.sv":
                updated, n = re.subn(r"  reg EN;.*?  assign Q = CK & EN;",
                                     "  // FPGA measurement: documented ungated clock implementation.\n  assign Q = CK;",
                                     original, flags=re.S)
            else:
                width = 63 if rtl.name == "array_0_0_ext.v" else 31
                decl = f"reg [{width}:0] ram [12287:0];"
                n = original.count("  " + decl)
                updated = original.replace("  " + decl, '  (* ram_style = "ultra" *) ' + decl)
            if n != 1:
                raise ValueError(f"Expected one FPGA adaptation in {rtl}")
            dest.write_text(updated)
        (staged / "cpu_measure_top.sv").write_text(wrapper(top))
        if inputs.exists():
            if ({p.name for p in staged.iterdir()} != {p.name for p in inputs.iterdir()}
                    or any(not filecmp.cmp(p, inputs / p.name, shallow=False) for p in staged.iterdir())):
                raise ValueError(f"RTL differs from {inputs}. Use a fresh work directory.")
        else:
            staged.rename(inputs)
    print(f"{design.name}: {len(files) + 1} Vivado sources in {inputs}", flush=True)
