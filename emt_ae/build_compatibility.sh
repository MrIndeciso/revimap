#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 ]]; then
    echo "Usage: $0 NEW_BUILD_DIR STOCK_KERNEL_DEB" >&2
    exit 2
fi
here=$(cd "$(dirname "$0")" && pwd)
build=$(realpath -m "$1")
package=$(realpath -e "$2")
package_name=linux-image-6.8.0-149-generic_6.8.0-149.149_amd64.deb
if [[ $(dpkg-deb -f "$package" Package) != linux-image-6.8.0-149-generic ||
      $(dpkg-deb -f "$package" Version) != 6.8.0-149.149 ||
      $(dpkg-deb -f "$package" Architecture) != amd64 ]]; then
    echo "Expected the Ubuntu amd64 package $package_name" >&2
    exit 1
fi
mkdir "$build"
out="$build/emt-boot-inputs"
mkdir -p "$out/pc-bios" "$build"/{kernel,qemu,qemu-src,initramfs}
linux="$here/../emt/emt-linux"
qemu="$here/../emt/qemu-emt"
jobs=${JOBS:-$(nproc)}

cp "$here/kernel.config" "$build/kernel/.config"
make -C "$linux" O="$build/kernel" ARCH=x86_64 olddefconfig
make -C "$linux" O="$build/kernel" ARCH=x86_64 -j"$jobs" bzImage
cp "$build/kernel/arch/x86/boot/bzImage" "$out/"
cp "$build/kernel/.config" "$out/kernel.config"

git -C "$qemu" archive HEAD | tar -x -C "$build/qemu-src"
for dep in dtc meson ui/keycodemapdb tests/fp/berkeley-{softfloat,testfloat}-3; do
    pinned=$(git -C "$qemu" rev-parse "HEAD:$dep")
    git -C "$qemu/$dep" archive "$pinned" | tar -x -C "$build/qemu-src/$dep"
done
cd "$build/qemu-src"
cp configs/targets/{x86_64_revimap,x86_64}-softmmu.mak
cp configs/devices/{x86_64_revimap,x86_64}-softmmu/default.mak
cd "$build/qemu"
"$build/qemu-src/configure" --target-list=x86_64-softmmu --enable-plugins \
    --disable-slirp --disable-capstone --disable-werror --disable-docs \
    --disable-linux-io-uring --disable-gtk --disable-sdl --disable-vnc \
    --with-git-submodules=ignore --meson=internal
ninja -j"$jobs" qemu-system-x86_64
cp qemu-system-x86_64 "$out/qemu-system-revimap"
cp "$build/qemu-src"/pc-bios/{bios,bios-256k,kvmvapic,linuxboot,linuxboot_dma,multiboot,vgabios,vgabios-stdvga}.bin "$out/pc-bios/"

cd "$build/initramfs"
install -m 755 "$(command -v busybox)" busybox
install -m 755 "$here/init" init
printf '%s\n' init busybox | cpio --quiet -o -H newc --owner=0:0 | gzip -n > "$out/initrd.gz"
cp "$package" "$out/$package_name"
echo "Boot inputs are in $out"
