# REVIMAP artifact evaluation

REVIMAP lets different regions of a process’s virtual address space use different page sizes and translation mechanisms. This artifact uses Virtuoso to measure translation performance, XiangShan to measure RTL latency and FPGA implementation cost, and EMT Linux/QEMU to evaluate compatibility and implementation size.

<a id="clone-the-artifact"></a>

## 1. Install Git

Install Git on a machine with HTTPS access to GitHub. Install Git LFS as well if you plan to use the prebuilt EMT boot inputs or XiangShan FPGA RTL. On Ubuntu:

```bash
sudo apt-get install git
```

## 2. Clone the handout

```bash
GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/MrIndeciso/revimap.git
cd revimap
```

This downloads the guides, scripts and paper CSVs. Each guide fetches the submodules, traces or prebuilt files its experiment needs. Run its commands from this directory.

<a id="reproduce-a-paper-result"></a>

## 3. Choose the figure or result to reproduce

| Paper reference | Result | Reproduction guide |
|---|---|---|
| Figure 9 | Native translation speedup over radix and overhead relative to an ideal L1 TLB | [Native execution](simulator_ae/README.md#figure-9-native-translation-speedup-and-overhead) |
| Figure 10 | BFS and CC speedup by input size and instruction count | [Workload size and duration](simulator_ae/README.md#figure-10-effect-of-input-size-and-simulation-duration) |
| Figure 11 | Translation and page fault shares by segment | [Segment distribution](simulator_ae/README.md#figure-11-translations-and-page-faults-by-segment) |
| Figure 12 | Virtualized translation speedup over nested radix | [Virtualized execution](simulator_ae/README.md#figure-12-virtualized-translation-speedup) |
| Table III | FPGA resource utilization and estimated maximum frequency | [Print the table](xiangshan_ae/fpga/README.md#print-the-supplied-table), [use prebuilt RTL](xiangshan_ae/fpga/README.md#3-download-the-prebuilt-rtl) or [build from Chisel](xiangshan_ae/fpga/README.md#1-install-the-chisel-toolchain-and-fetch-xiangshan) |
| Table IV | XiangShan instruction and data translation latency in cycles | [RTL measurements](xiangshan_ae/README.md) |
| Section VII-C | Unmodified kernel boot and unmodified userspace execution | [EMT compatibility tests](emt_ae/README.md) |
| Section VII-C | Linux and QEMU implementation size in lines of code | [EMT line counts](emt_ae/README.md#count-implementation-lines) |

## Evaluation machines

| | Simulator and artifact host | FPGA synthesis host |
|---|---|---|
| OS | Ubuntu 24.04.4 LTS | Ubuntu 22.04.5 LTS |
| CPU | Intel Xeon Gold 6418H, 32 vCPUs at 2.1 GHz | Intel Xeon Gold 6418H, 48 vCPUs at 2.1 GHz |
| RAM | 128 GB | 128 GB |
| Storage | 500 GB NVMe SSD | 2 TB NVMe SSD |


## License and citation

Revimap is available under the [this License](license-revimap.lic). Bundled third-party code
is covered by the license notices included with it.

If you use this work, please cite:

```bibtex
@inproceedings{revimap2027bertolini,
  title = {REVIMAP: REinventing VIrtual Memory Addressing using Partitioned Spaces},
  author = {Bertolini, Roberto Alessandro and Binosi, Lorenzo and Conficconi, Davide},
  booktitle = {2027 IEEE International Symposium on High Performance Computer Architecture (HPCA)},
  pages = {1-12},
  year = {2027},
  organization = {IEEE}
}
```
