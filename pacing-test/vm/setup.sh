#!/usr/bin/env bash
# Build a RAM-only guest from the signed Ubuntu apt indexes and the pinned Core
# runtime. Run as the same ordinary user that will run QEMU.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
: "${VMROOT:?set VMROOT to a fresh absolute path}" "${CORE_RUNTIME:?missing extracted Core runtime}"
[[ $EUID != 0 && $VMROOT == /* && $CORE_RUNTIME == /* ]]
mkdir -p "$VMROOT"
cd "$VMROOT"
mkdir debs rootfs kernel-debs
kernel=$(apt-cache depends linux-image-virtual | awk '$1=="Depends:" && $2 ~ /^linux-image-[0-9].*-generic$/ {print $2; exit}')
[[ $kernel =~ ^linux-image-[0-9]+[.0-9-]+-generic$ ]]
version=${kernel#linux-image-}
(
  cd debs
  apt-get -o Acquire::Retries=3 download "$kernel" "linux-modules-$version"
  for archive in *.deb; do dpkg-deb -x "$archive" ../kernel-debs; done
)
if [[ ! -d kernel-debs/lib/modules && -d kernel-debs/usr/lib/modules ]]; then
  ln -s usr/lib kernel-debs/lib
fi
cp "kernel-debs/boot/vmlinuz-$version" vmlinuz
for m in 9p 9pnet_virtio virtio_net; do
  if [[ -z $(find -L kernel-debs/lib/modules -name "$m.ko*" -print -quit) ]]; then
    (cd debs && apt-get -o Acquire::Retries=3 download "linux-modules-extra-$version" &&
      dpkg-deb -x linux-modules-extra-*.deb ../kernel-debs)
    break
  fi
done
sha256sum debs/*.deb > packages.sha256
depmod -b "$VMROOT/kernel-debs" "$version"
mkdir -p rootfs/{bin,dev,proc,sys,run,tmp,root,share,work,etc,lib64,opt/lib,modules}
cp -L "$(command -v busybox)" rootfs/bin/busybox
if file rootfs/bin/busybox | grep -q "dynamically linked"; then
  echo "A static BusyBox is required" >&2
  exit 1
fi
ln -s busybox rootfs/bin/sh
cp "$here/init.sh" rootfs/init
chmod 0755 rootfs/init
chmod -R a+rX rootfs
gcc -std=c11 -static -O2 -Wall -Wextra -Werror "$here/clock.c" -o rootfs/bin/vmclock
core="$CORE_RUNTIME/usr/bin/stellar-core"
cp -L "$core" rootfs/bin/stellar-core
LD_LIBRARY_PATH="$CORE_RUNTIME/usr/lib/x86_64-linux-gnu" ldd "$core" > deps.txt
if grep 'not found' deps.txt; then exit 1; fi
while read -r name path; do
  [[ "$path" == /* && "$name" != */* ]]
  cp -L "$path" "rootfs/opt/lib/$name"
done < <(awk '$2=="=>" {print $1,$3}' deps.txt)
cp -L /lib64/ld-linux-x86-64.so.2 rootfs/lib64/
printf 'root:x:0:0:root:/root:/bin/sh\ncore:x:1000:1000:core:/work:/bin/sh\n' > rootfs/etc/passwd
printf 'root:x:0:\ncore:x:1000:\n' > rootfs/etc/group
printf '127.0.0.1 localhost\n::1 localhost\n' > rootfs/etc/hosts
printf 'hosts: files\n' > rootfs/etc/nsswitch.conf
for module in virtio_pci virtio_net 9pnet_virtio 9p; do
  modprobe -d "$VMROOT/kernel-debs" -S "$version" --show-depends "$module"
done > module-list
while read -r file; do
  name=$(basename "$file" | sed 's/\.ko.*/.ko/')
  if [[ $file == *.zst ]]; then zstd -dq "$file" -o "rootfs/modules/$name"
  elif [[ $file == *.xz ]]; then xz -dc "$file" > "rootfs/modules/$name"
  else cp "$file" "rootfs/modules/$name"; fi
  echo "/modules/$name" >> rootfs/modules/load
done < <(awk '$1=="insmod" && !seen[$2]++ {print $2}' module-list)
(
 cd rootfs
 chmod -R a+rX .
 find . -print0 | LC_ALL=C sort -z | cpio --quiet -o --null -H newc --owner=0:0 | gzip -1 > ../initramfs.gz
)
mkdir -p 1/{0,2} 2/{1,3}
cp "$here/boot.sh" "$here/check.py" .
printf '%s\n' "$version" > KERNEL
sha256sum vmlinuz initramfs.gz
qemu-system-x86_64 -version | head -1
