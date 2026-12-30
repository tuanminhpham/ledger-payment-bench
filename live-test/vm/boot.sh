#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $EUID != 0 && -w /dev/kvm && -r /dev/kvm ]]
cd "$VMROOT"
for n in 1 2; do
  qemu-system-x86_64 \
    -name "validator-$n" -nodefaults -no-user-config \
    -machine pc,accel=kvm -cpu host -smp 1 -m 1536 \
    -display none -monitor none -serial "file:$VMROOT/$n/console.log" \
    -rtc base=utc,clock=host -no-reboot \
    -netdev "tap,id=net$n,ifname=tap$n,script=no,downscript=no" \
    -device "virtio-net-pci,netdev=net$n,mac=52:54:00:04:00:0$n" \
    -fsdev "local,id=fs$n,path=$VMROOT/$n,security_model=none,multidevs=remap" \
    -device "virtio-9p-pci,fsdev=fs$n,mount_tag=control" \
    -kernel "$VMROOT/vmlinuz" -initrd "$VMROOT/initramfs.gz" \
    -append "console=ttyS0 rdinit=/init panic=1 net.ifnames=0 quiet SLOT=$n" \
    -pidfile "$VMROOT/$n/qemu.pid" -daemonize
done
python3 check.py
