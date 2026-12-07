# Table IV. Instruction and data translation latency

**Resources for a full run.** Budget 60 GiB of disk for six builds, images and logs, and at least 40 GiB of available RAM during each build. Designs build one at a time. Each RTL simulation uses four threads.

## Print the supplied table

From the repository root, use Python 3.12 and its standard library to print the [supplied cycle measurements](translation_cycles.csv).

```bash
python3 xiangshan_ae/run_cycles.py --print-table xiangshan_ae/translation_cycles.csv
```

Each entry gives **data / instruction** latency in cycles. A hot Radix48 walk on a 4 KiB page takes **69 / 69** cycles. A hot walk in the three-segment 64 KiB Performance segment takes **47 / 47** cycles. See the [complete example output](#example-results).

## Collect fresh measurements

Follow steps 1–5 below from the repository root in the same shell to build the designs, run the tests and print your table. For FPGA utilization and maximum frequency, see [Table III](fpga/README.md).

<a id="required-dependencies"></a>

## 1. Install the build tools

| Component | Version or Ubuntu 24.04 package | Used for |
|---|---|---|
| Python | Python 3.12 (`python3`), standard library | Generate RISC-V images, run the experiments and export cycle counts |
| Java and Mill | OpenJDK 17 and Mill 0.12.3 | Compile Scala and elaborate XiangShan |
| RTL generation | Chisel 6.6.0 and firtool 1.62.1 | Generate SystemVerilog. The build downloads these on first use |
| Verilator | 5.020 (`verilator`) | Compile the RTL into a CPU simulator |
| Host compilers | GCC/G++ 13 and Clang/Clang++ 18 (`build-essential`, `clang`) | Build the emulator and DiffTest harness |
| Build utilities and libraries | Bash, GNU Make, GNU time (`/usr/bin/time`), Device Tree Compiler (`dtc`), zlib and Zstandard development headers and libraries | Run the build, emit the device tree and link the harness |
| Source and tool downloads | `git`, `curl`, `ca-certificates` | Fetch pinned repositories and Mill |

Use x86-64 Linux and allow HTTPS access to GitHub and the Maven repositories for the first build. The following package names are for Ubuntu 24.04. On other distributions, set `JAVA_HOME` to the installed JDK 17 directory. Run the following commands from the handout root.

```bash
sudo apt-get update
sudo apt-get install bash build-essential clang openjdk-17-jdk-headless verilator \
    python3 time device-tree-compiler zlib1g-dev libzstd-dev git curl ca-certificates
```

## 2. Install Mill and select JDK 17

```bash
mkdir -p .cycle-tools
curl -fL https://repo.maven.apache.org/maven2/com/lihaoyi/mill-dist/0.12.3/mill-dist-0.12.3.jar \
    -o .cycle-tools/mill
chmod +x .cycle-tools/mill
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64  # Ubuntu 24.04
export PATH="$PWD/.cycle-tools:$JAVA_HOME/bin:$PATH"
```

## 3. Fetch XiangShan and its source dependencies

Use the pinned revisions in the handout. The first XiangShan command fetches the pinned RTL source. Its direct submodules include DiffTest, Rocket Chip, CoupledL2 and OpenLLC. Rocket Chip also needs CDE and HardFloat, and OpenLLC needs openNCB. Use a full clone of XiangShan because Mill reads its Git history during elaboration.

```bash
git submodule update --init -- xiangshan
git -C xiangshan submodule update --init
git -C xiangshan/rocket-chip submodule update --init -- cde hardfloat
git -C xiangshan/openLLC submodule update --init -- openNCB
```

<a id="run-the-measurements"></a>

## 4. Build the designs and run the measurements

Build and run all six designs from the repository root.

```bash
python3 xiangshan_ae/run_cycles.py --work cycle-runs
```

To check a single design first, add `--variant radix48`. Running the full command afterward reuses its completed work. Adjust `--jobs` for compilation and `--run-jobs` for concurrent simulations.

For each design the driver elaborates the Chisel source, builds the Verilator emulator, and runs a bare-metal correctness image and the timing images with seed 1. DiffTest records RTL events with instruction-by-instruction NEMU comparison disabled. The benchmark checks the guest’s success trap and uses the RTL events to verify the translation path and count cycles.

## 5. Read the measurements

Step 4 prints the table for the designs you ran. Each row gives a configuration, segment and page size. The **Hot PTW** and **Cold PTW** columns show **data / instruction** latency in cycles using Kunminghu’s default AXI RAM. For a hot walk, the TLBs and page-walk caches are cold and the page-table entries are in the memory cache. For a cold walk, both translation and memory caches are cold. Cold data entries are means over eight samples, shown to one decimal place. Each cold instruction entry comes from one sample. The measured L1 TLB and complete translation-cache hit latencies appear below the table.

To print **your own measurements** again, run:

```bash
python3 xiangshan_ae/run_cycles.py --print-table cycle-runs/translation_cycles.csv
```

The CSV retains the individual samples, counts, means, minima and maxima. The per-case logs are under `cycle-runs/runs/<variant>/seed-1/`.

## Example results

Example output from the [supplied paper measurements](translation_cycles.csv). Each pair gives data-access cycles first and instruction-fetch cycles second.

```text
Address-translation latency in cycles (data / instruction)
Hot PTW: cold translation caches, cached page tables. Cold PTW: cold translation and memory caches.
Configuration               Segment / page size            Hot PTW        Cold PTW
----------------------------------------------------------------------------------
Baseline                    N/A, 4 KiB                     69 / 69     211.6 / 206
                            N/A, 2 MiB                     50 / 50     155.1 / 153
----------------------------------------------------------------------------------
5-level Radix (57-bit VA)   N/A, 4 KiB                     73 / 73     249.3 / 244
                            N/A, 2 MiB                     60 / 60     201.3 / 197
----------------------------------------------------------------------------------
6-level Radix (64-bit VA)   N/A, 4 KiB                     86 / 86     296.3 / 291
                            N/A, 2 MiB                     73 / 73     249.3 / 244
----------------------------------------------------------------------------------
REVIMAP two-segment         Legacy, 4 KiB                  69 / 69     211.6 / 206
                            Legacy, 2 MiB                  50 / 50     155.1 / 153
                            Performance, 64 KiB            47 / 47     153.0 / 150
----------------------------------------------------------------------------------
REVIMAP 64K                 Legacy, 4 KiB                  69 / 69     211.6 / 206
                            Legacy, 2 MiB                  50 / 50     155.1 / 153
                            Performance, 64 KiB            47 / 47     153.0 / 150
                            Security, 4 KiB                29 / 29       67.0 / 67
                            Security, 2 MiB                29 / 29       67.0 / 67
----------------------------------------------------------------------------------
REVIMAP 2MB                 Legacy, 4 KiB                  69 / 69     211.6 / 206
                            Legacy, 2 MiB                  50 / 50     155.1 / 153
                            Performance, 2 MiB             34 / 34     104.0 / 103
                            Security, 4 KiB                29 / 29       67.0 / 67
                            Security, 2 MiB                29 / 29       67.0 / 67
----------------------------------------------------------------------------------
L1 TLB hits (cycles): 1
Complete translation-cache hits (cycles): 3
```
