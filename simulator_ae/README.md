# Reproduce the simulator figures

Run commands from the repository root in the same Bash shell. [Install the plotting packages](#2-install-the-plotting-packages) once, then use the command under your figure to plot the [supplied measurements](results.csv). The replay budgets below include the simulator build, traces and outputs. CPU time is summed across jobs, and peak RAM is per job.

<a id="quick-start"></a>

## 1. Select the figure

To plot all four figures from the supplied CSV, run `python simulator_ae/plot_paper.py`. To replay all four, set `figure=all` and follow [steps 2–7](#2-install-the-plotting-packages). The combined jobfile runs 131 distinct jobs and reuses measurements shared by figures. For tracing your own program, see [Collect a single trace](#collect-a-single-trace).

<a id="native-translation-speedup-and-overhead"></a>

### Figure 9. Native translation speedup and overhead

| Simulation storage | Peak RAM | CPU time | Extra requirements |
|---|---:|---:|---|
| Allow 100 GiB, including 81.2 GiB of traces | 539 MiB/job observed | 505 CPU-h across 54 recorded jobs; allow additional time for the 55th | Sniper, GNU Parallel, 11 traces |

1. **Plot the supplied measurements.** With the [plotting environment](#2-install-the-plotting-packages) active, run:

   ```bash
   python simulator_ae/plot_paper.py --figure native
   ```

   The script writes `simulator_ae/figures/speedup_overhead_10b.pdf`. The upper panel divides baseline translation latency by each design’s translation latency at the 10B instruction target. The rightmost group shows geometric means of **1.09× for REVIMAP-2MB** and **1.07× for REVIMAP-64KB**. The lower panel reports translation latency relative to an ideal one-cycle L1 TLB.

   ![Native translation speedup over radix and overhead relative to an ideal L1 TLB by workload](previews/speedup_overhead_10b.png)

2. **Collect fresh measurements.** Set `figure=native` and follow the [replay instructions](#3-install-the-replay-tools-and-build-sniper) to download the traces, generate the jobfile, and plot the results.

<a id="effect-of-input-size-and-simulation-duration"></a>

### Figure 10. Effect of input size and simulation duration

| Simulation storage | Peak RAM | CPU time | Extra requirements |
|---|---:|---:|---|
| Allow 20 GiB, including 9.8 GiB of traces | 360 MiB/job observed | 83 CPU-h across 48 jobs | Sniper, GNU Parallel, four BFS and CC traces |

1. **Plot the supplied measurements.** With the [plotting environment](#2-install-the-plotting-packages) active, run:

   ```bash
   python simulator_ae/plot_paper.py --figure size
   ```

   The script writes `simulator_ae/figures/size_comparison.pdf`. Each panel shows baseline translation latency divided by design translation latency at 100M, 1B and 10B instructions. For the small inputs at 10B, REVIMAP-64KB reaches **1.22× for BFS** and **1.23× for CC**.

   ![BFS and CC translation speedup for regular and small inputs at 100M, 1B and 10B instructions](previews/size_comparison.png)

2. **Collect fresh measurements.** Set `figure=size` and follow the [replay instructions](#3-install-the-replay-tools-and-build-sniper) to download the traces, generate the jobfile, and plot the results.

<a id="translations-and-page-faults-by-segment"></a>

### Figure 11. Translations and page faults by segment

| Simulation storage | Peak RAM | CPU time | Extra requirements |
|---|---:|---:|---|
| Allow 100 GiB, including 81.2 GiB of traces | 340 MiB/job observed | 134 CPU-h across 11 jobs | Sniper, GNU Parallel, 11 traces |

1. **Plot the supplied measurements.** With the [plotting environment](#2-install-the-plotting-packages) active, run:

   ```bash
   python simulator_ae/plot_paper.py --figure segments
   ```

   The script writes `simulator_ae/figures/combined_page_faults_and_translations.pdf`. For each workload, the upper bar splits translations among the Legacy, Performance and Security segments. The lower bar splits page faults among the same segments. Each percentage uses the total for its own panel and workload. Both panels use REVIMAP-64KB at the 10B instruction target.

   ![Shares of translations and page faults in the Legacy, Performance and Security segments by workload](previews/combined_page_faults_and_translations.png)

2. **Collect fresh measurements.** Set `figure=segments` and follow the [replay instructions](#3-install-the-replay-tools-and-build-sniper) to download the traces, generate the jobfile, and plot the results.

<a id="virtualized-translation-speedup"></a>

### Figure 12. Virtualized translation speedup

| Simulation storage | Peak RAM | CPU time | Extra requirements |
|---|---:|---:|---|
| Allow 100 GiB, including 81.2 GiB of traces | 483 MiB/job observed | About 545 CPU-h across 44 historical runs | Sniper, GNU Parallel, 11 traces |

1. **Plot the supplied measurements.** With the [plotting environment](#2-install-the-plotting-packages) active, run:

   ```bash
   python simulator_ae/plot_paper.py --figure virt
   ```

   The script writes `simulator_ae/figures/virt_speedup_10b.pdf`. Each bar divides nested radix translation latency by the corresponding REVIMAP translation latency. The geometric means are **1.00×** for ablation, **1.15×** for mirrored guest and host placement, and **2.19×** for ideal host placement.

   ![Virtualized translation speedup over nested radix for the three REVIMAP policies](previews/virt_speedup_10b.png)

2. **Collect fresh measurements.** Set `figure=virt` and follow the [replay instructions](#3-install-the-replay-tools-and-build-sniper) to download the traces, generate the jobfile, and plot the results.

## 2. Install the plotting packages

Use Python 3.12 with `venv` and pip. On Ubuntu 24.04, install the interpreter and virtual environment support with `sudo apt-get install python3 python3-venv`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install numpy==2.2.4 pandas==2.2.3 matplotlib==3.10.1
```

To plot the supplied CSV, run the command under [your figure](#1-select-the-figure). For a fresh replay, set `figure` as shown there and continue to step 3.

<a id="shared-replay-setup"></a>

## 3. Install the replay tools and build Sniper

Use x86-64 Linux. Install the host tools below, using your distribution’s development packages for the headers and linker libraries.

| Step | Dependencies |
|---|---|
| Build Sniper | GCC and G++ with C++20 support, GNU binutils, GNU Make, Bash, standard Linux shell tools (including `rev`), Git, wget, CA certificates, tar, gzip and xz |
| Compile and link libraries | Boost headers, zlib, bzip2 and SQLite 3 development files, and CPython development files matching `python3` (including `Python.h`, libpython and `python3-config --embed`) |
| Download traces and replay | Hugging Face CLI (`hf`, from `huggingface_hub`), GNU Parallel (`parallel`), Bash, and Python 3.12 with its standard `sqlite3` module |
| Plot replay outputs | NumPy, pandas and Matplotlib from step 2 |

The Makefile downloads Intel SDE 9.44.0 with Pin, pinplay-tools, Intel XED and mbuild, CPU LibTorch 2.5.0, and McPAT 1.0. The first build needs HTTPS access to GitHub and snipersim.org. The Python packages and traces come from PyPI and Hugging Face.

Ubuntu 24.04 example, with the Python environment from step 2 active:

```bash
sudo apt-get install build-essential bash coreutils util-linux git wget ca-certificates tar gzip xz-utils \
    python3-dev python3-venv libboost-dev libbz2-dev libsqlite3-dev zlib1g-dev parallel
python -m pip install huggingface_hub
git submodule update --init -- virtuoso
make -C virtuoso/simulator/sniper USE_SDE=1 -j8
```

## 4. Download the traces

Run the following command block with the figure selected in step 1. The input-size figure uses four BFS and CC traces. The other selections use all 11 traces.

```bash
inputs=(--include 'traces/*.sift')
if [[ $figure == size ]]; then
    inputs=(traces/{bfs_newds,bfs_small,cc_newds,cc_small}.sift)
fi
hf download robertolini/revimap-traces --repo-type dataset \
    --revision cb5f924972fbd10b111341f490a99e9a3828aed3 \
    "${inputs[@]}" --local-dir paper-inputs
```

<a id="inspect-jobs-and-export-counters"></a>

## 5. Generate and run the jobfile

Use a fresh output directory for each replay. The first command below sets its path. The generator writes one command per simulation to `jobfiles/paper-$figure.sh`. The launcher runs up to 16 jobs concurrently. Set `JOBS` to fit the available CPUs and memory.

```bash
out="paper-runs/$figure"
python simulator_ae/run_paper.py figure "$figure" paper-inputs/traces "$out"
JOBS=16 bash "jobfiles/parallel-paper-$figure.sh"
```

To inspect the resolved Sniper commands, add `--dry-run` to the generator invocation. Each run uses the matching files under `simulator_ae/configs/` and `simulator_ae/mappings/` and records its command, log and simulator statistics. Short traces finish when the instruction stream ends.

## 6. Export the replay measurements

```bash
python simulator_ae/export_results.py "$out" --figure "$figure"
csv="$out/results.csv"
figdir="$out/figures"
```

The exporter checks the recorded stop count and reports failed or missing jobs by name. Rerunning the exporter refreshes the CSV.

## 7. Generate the PDFs

```bash
python simulator_ae/plot_paper.py --figure "$figure" --csv "$csv" --outdir "$figdir"
```

| Figure | File in `$figdir` |
|---|---|
| `native` | `speedup_overhead_10b.pdf` |
| `size` | `size_comparison.pdf` |
| `segments` | `combined_page_faults_and_translations.pdf` |
| `virt` | `virt_speedup_10b.pdf` |

A completed native replay also contains all 11 measurements for the segment figure. To plot it directly from the native export:

```bash
python simulator_ae/plot_paper.py --figure segments --csv paper-runs/native/results.csv --outdir paper-runs/native/figures
```

## Collect a single trace

### 1. Build the recorder

Use the Python environment and Sniper build from steps [2](#2-install-the-plotting-packages) and [3](#3-install-the-replay-tools-and-build-sniper). Skip the workload trace download and replay.

The paper’s single-thread tracing procedure uses two launches of the same executable. The [collector](collect_trace.py) stops the first at exec and writes its initial Linux memory map. It then runs the same command under Sniper’s SDE recorder to capture the instructions and subsequent mapping events. Use `setarch x86_64 -R` for both launches so ASLR stays disabled.

### 2. Install the tracing dependencies

The collector requires x86-64 Linux with procfs and permission to trace a child process and disable ASLR, Python 3.12 with libdebug 0.8.0.post2, and `setarch` from util-linux. The example uses GNU coreutils for `wc`. Building libdebug from source also uses the C/C++ toolchain, Python and Linux development headers, libelf, libdwarf and libiberty. Its Ubuntu installation recipe includes the glibc debug symbols.

In the Python environment from the shared setup, install the tracing dependencies for your distribution. Ubuntu example:

```bash
sudo apt-get install util-linux coreutils python3-dev g++ make libelf-dev libdwarf-dev libiberty-dev linux-headers-generic libc6-dbg
python -m pip install libdebug==0.8.0.post2
```

### 3. Record the program and check its outputs

```bash
setarch x86_64 -R python simulator_ae/collect_trace.py -o example-trace/wc -- /usr/bin/wc -c /etc/hosts
```

| Output | Contents |
|---|---|
| `example-trace/wc.mmap_initial` | Executable path followed by the initial mappings from `/proc/<pid>/maps`, each prefixed with `VMA_DETAILS:` |
| `example-trace/wc.sift` | Detailed instruction stream |
| `example-trace/wc.mmap` | Mapping events recorded during execution |

Replace the command after `--` to trace another program. The default limit is 10 billion instructions or program exit, whichever comes first. Use `-i COUNT` before `--` to change it.
