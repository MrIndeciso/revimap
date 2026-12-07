# Reproduce EMT compatibility and implementation size

Run commands from the repository root on x86-64 Linux, in the same shell. Choose one path:

| Goal | Steps |
|---|---|
| Boot the two kernels with the supplied QEMU and boot inputs | [4](#4-install-the-runtime-dependencies-and-download-the-prebuilt-archive) → [5](#5-boot-both-kernels-and-check-the-result) |
| Build QEMU and the REVIMAP kernel locally, then run the same boots | [1](#1-install-the-source-build-dependencies) → [2](#2-download-the-source-and-stock-ubuntu-kernel) → [3](#3-build-the-boot-inputs) → [5](#5-boot-both-kernels-and-check-the-result) |
| Check the Linux and QEMU line counts | [Count implementation lines](#count-implementation-lines) |

<a id="build-the-inputs-from-source"></a>

## 1. Install the source build dependencies

| Step | Dependencies |
|---|---|
| Build Linux | Bash, GNU Make, GCC, GNU binutils, Perl, awk, sed, grep, Flex, Bison, bc, and development headers and libraries for OpenSSL and libelf |
| Build QEMU | GCC/G++, GNU Make, Ninja, pkg-config, Python 3 with setuptools, and development files for GLib, Pixman, libfdt and zlib. The pinned QEMU submodules supply Meson, dtc, keycodemapdb, Berkeley SoftFloat and TestFloat. |
| Assemble and boot | Git, curl, CA certificates, GNU coreutils, tar, gzip, cpio, a **statically linked** BusyBox with awk, and `dpkg-deb` for the Ubuntu control kernel |

Ubuntu 24.04 example:

```bash
sudo apt-get install git bash build-essential perl mawk sed grep flex bison bc libssl-dev libelf-dev \
    libglib2.0-dev libpixman-1-dev libfdt-dev zlib1g-dev pkg-config ninja-build \
    python3 python3-setuptools busybox-static coreutils tar cpio gzip curl ca-certificates dpkg
```

## 2. Download the source and stock Ubuntu kernel

```bash
git submodule update --init -- emt
git -C emt submodule update --init -- emt-linux qemu-emt
git -C emt/qemu-emt submodule update --init -- dtc meson ui/keycodemapdb \
    tests/fp/berkeley-softfloat-3 tests/fp/berkeley-testfloat-3
work=$(mktemp -d)
deb=linux-image-6.8.0-149-generic_6.8.0-149.149_amd64.deb
curl -fL "https://archive.ubuntu.com/ubuntu/pool/main/l/linux-signed/$deb" -o "$work/$deb"
```

The stock Ubuntu package is the control for the first boot. If you already extracted the supplied archive, you can use the identical package from it in step 3.

## 3. Build the boot inputs

```bash
JOBS=8 bash emt_ae/build_compatibility.sh "$work/build" "$work/$deb"
inputs="$work/build/emt-boot-inputs"
```

The build uses [kernel.config](kernel.config) for Linux and the fork’s `x86_64_revimap` target for QEMU. It copies PC firmware from the pinned QEMU tree and creates an initramfs from the host’s static BusyBox and the [guest init script](init). **Continue to [step 5](#5-boot-both-kernels-and-check-the-result).**

<a id="run-with-the-prebuilt-archive"></a>

## 4. Install the runtime dependencies and download the prebuilt archive

| Step | Dependencies |
|---|---|
| Fetch and unpack | Git, Git LFS, network access to GitHub, tar and gzip |
| Run the boot test | Python 3 (standard library) and `dpkg-deb` to extract the stock kernel |
| Load the supplied x86-64 QEMU binary | glibc (including libm, with GLIBC_2.38 symbols), GCC runtime, Pixman, Snappy, libfdt, zlib, libnuma, GLib (GIO, GObject and GModule), Zstandard, wide-character ncurses and tinfo 6, PulseAudio client library, bzip2 and Linux native AIO (`libaio.so.1t64`) |

Ubuntu 24.04 example:

```bash
sudo apt-get install git git-lfs tar gzip python3 dpkg libc6 libgcc-s1 libtinfo6 libaio1t64 libfdt1 libpixman-1-0 \
    libsnappy1v5 libnuma1 libpulse0 libglib2.0-0t64 libzstd1 libncursesw6 libbz2-1.0 zlib1g
```

Download the boot inputs from Git LFS and extract them:

```bash
git lfs install --local
git lfs pull --include="emt_ae/emt-boot-inputs.tar.gz"
work=$(mktemp -d)
tar -xzf emt_ae/emt-boot-inputs.tar.gz -C "$work"
inputs="$work/emt-boot-inputs"
```

On other distributions, check the binary’s library dependencies with `ldd "$inputs/qemu-system-revimap"`. If the required ABIs are unavailable, start at step 1 to build locally.

## 5. Boot both kernels and check the result

```bash
python3 emt_ae/run_compatibility.py "$inputs" "$work/logs"
```

Both guests run the same unmodified static BusyBox binary in four-level Legacy paging mode. Its awk program stores the integers 1 through 100,000, sums them and powers off. A successful run prints the following two lines. The runner saves each guest’s serial output in its own log and fails on a wrong or missing result, a kernel panic or BUG, a timeout, or a nonzero QEMU exit.

```text
stock: COMPAT_PASS:5000050000 (exit 0)
revimap: COMPAT_PASS:5000050000 (exit 0)
```

## Count implementation lines

1. Install Git and Python 3. The counter uses the Python standard library. The source checkout needs network access to GitHub.
2. Fetch the pinned Linux and QEMU revisions and their parents.

   ```bash
   git submodule update --init -- emt
   git -C emt submodule update --init --depth 2 -- emt-linux qemu-emt
   ```

3. Run the counter.

   ```bash
   python3 emt_ae/count_loc.py
   ```

The counter compares each Linux and QEMU working tree with its original EMT upstream revision. It counts added and replacement lines in tracked text files, including uncommitted edits. Stage a new source file with `git add` to include it. Deletions add zero lines. The top-level Linux `Makefile` and `run_linux_free_cmd` are reported separately from the implementation total.

The [published per-file counts](implementation_footprint.csv) are available for reference.
