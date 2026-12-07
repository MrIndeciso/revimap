# Table III. FPGA resource utilization and estimated maximum frequency

**Resources.** Chisel elaboration needs 40 GiB of available RAM per design. The prebuilt archive is 45.4 MiB and expands to 554 MiB of HDL. Allow additional storage for Vivado reports and intermediate checkpoints. The six final routed checkpoints alone occupied about 13 GiB. Vivado uses eight threads per design. Implementation took 1.6–7.3 hours per design on the synthesis host, in addition to synthesis.

## Print the supplied table

From the repository root, use Python 3.12 and its standard library to print [the paper measurements](paper-results.csv).

```bash
python3 xiangshan_ae/fpga/report.py
```

Each column is one of the six designs. Parentheses give the percentage change relative to Radix48. The three-segment 64 KiB design uses **2,243,581 LUTs (+3.16%)** and reaches an estimated **52.38 MHz (−0.68%)**.

## Measure your own implementation

1. **Choose the RTL input.** [Download the prebuilt RTL](#3-download-the-prebuilt-rtl) used for the paper, or [build it from Chisel](#1-install-the-chisel-toolchain-and-fetch-xiangshan).
2. **Run Vivado.** [Synthesize, place and route](#4-synthesize-place-and-route) the designs.
3. **Print your table.** [Read the routed reports](#5-read-the-results) from your work directory.

<a id="dependencies"></a>

## 1. Install the Chisel toolchain and fetch XiangShan

On the elaboration host, complete **steps 1–3** of the [XiangShan toolchain setup](../README.md#1-install-the-build-tools), then return here. Those steps install the Linux build tools, Python 3.12, JDK 17 and Mill 0.12.3, and fetch the pinned XiangShan submodules. The build downloads Chisel 6.6.0 and firtool 1.62.1.

<a id="run-radix48"></a>

## 2. Generate RTL and prepare the Vivado inputs

Use a fresh work directory for changed RTL. To reproduce the complete table, keep `design=all`. To start with the Radix48 baseline alone, set `design=radix48` instead.

```bash
design=all
python3 xiangshan_ae/fpga/run_fpga.py rtl --variant "$design" --work fpga-runs
python3 xiangshan_ae/fpga/run_fpga.py prepare --variant "$design" --work fpga-runs
```

The first command elaborates the single-core FPGA design with latency tracing disabled. The second writes `fpga-runs/vivado/<variant>/inputs/`. It adds the CPU and JTAG clock wrapper, passes the clock through the clock gate, and applies UltraRAM inference attributes to two L3 arrays.

**Continue to [step 4](#4-synthesize-place-and-route).** If Vivado runs on another machine, copy `fpga-runs/vivado/` to the same relative path in a checkout of this handout at the same revision on that machine.

<a id="start-from-prebuilt-rtl"></a>

## 3. Download the prebuilt RTL

On the Vivado host, install Git, Git LFS, tar and gzip. The download requires network access to GitHub. On Ubuntu:

```bash
sudo apt-get install git git-lfs tar gzip
```

Fetch the [RTL archive](prebuilt-rtl.tar.gz) and extract it into a new work directory. It includes the Verilog and SystemVerilog inputs for all six paper designs, including their wrappers, clock gates and UltraRAM adaptations.

```bash
git lfs install --local
git lfs pull --include="xiangshan_ae/fpga/prebuilt-rtl.tar.gz"
mkdir fpga-runs
tar -xzf xiangshan_ae/fpga/prebuilt-rtl.tar.gz -C fpga-runs
```

<a id="run-the-six-designs"></a>

## 4. Synthesize, place and route

On the Vivado host you need Linux, Bash, Python 3.12 (standard library), and licensed AMD Vivado **2022.2.2**, build **3788238**, with Virtex UltraScale+ VU19P support. The target part is `xcvu19p-fsva3824-2-e`.

In Bash, source `settings64.sh` from your Vivado installation. From the repository root, select the prepared design or `all` and start implementation:

```bash
design=all
python3 xiangshan_ae/fpga/run_fpga.py implement --variant "$design" --work fpga-runs
```

If you prepared just Radix48 in step 2, use `design=radix48` here. The driver processes one design at a time and reuses completed stages in the same work directory. It prints measured and paper values side by side after implementation.

## 5. Read the results

To print Table III from your own routed designs, run the command below. The final table reports LUTs, FFs and estimated maximum frequency. Parentheses give the percentage change relative to your routed Radix48 baseline. Frequency changes use the displayed MHz values. For a single design, replace `all` with its name.

```bash
python3 xiangshan_ae/fpga/run_fpga.py report --variant all --work fpga-runs
```

For Radix48 the paper reports **2,174,913 LUTs, 737,088 FFs and 52.74 MHz**. The reporter prints resource counts for the overall CPU, backend, frontend, memory block, page walker, L2 and L3. The page walker is part of the memory block. The component rows overlap.

The CPU clock target is 20 ns (50 MHz), with 0.2 ns setup and 0.05 ns hold uncertainty. JTAG has an asynchronous 100 ns clock. External interface paths are excluded from this CPU-internal measurement. After routing, the flow holds placement and routing fixed and sweeps the CPU clock period at 0.01 ns resolution. It checks setup, hold and pulse-width timing. Estimated Fmax in MHz is 1000 divided by the accepted period in ns. A fresh route can yield a different period and utilization.

Inspect `fpga-runs/vivado/<variant>/postroute/` for the hierarchical utilization report, the 50 MHz timing summary, the frequency sweep and the timing report at the estimated frequency. The reporter exits with an error for incomplete routing or failed timing. Differences from the paper are displayed for comparison.
