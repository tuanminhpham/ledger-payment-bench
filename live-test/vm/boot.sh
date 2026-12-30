#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $EUID != 0 ]]
cd "$VMROOT"
accel=tcg
if [[ -w /dev/kvm && -r /dev/kvm ]] &&
python3 - <<'KVM_CHECK'
import fcntl, os
with open("/dev/kvm", "r+b", buffering=0) as fd:
    version = fcntl.ioctl(fd, 0xAE00, 0)
    print(f"KVM API {version} accessible as regular user", flush=True)
    if version != 12:
        raise RuntimeError("Unsupported KVM API")
KVM_CHECK
then
  accel=kvm
fi
boot() {
  local n=$1
  echo "Starting guest $n on $accel"
  local -a machine=(-machine pc -accel tcg,thread=multi -cpu max -smp 2)
  if [[ "$accel" == kvm ]]; then machine=(-machine pc,accel=kvm -cpu host -smp 1); fi
  qemu-system-x86_64 \
    -name "validator-$n" -nodefaults -no-user-config \
    "${machine[@]}" -m 1536 \
    -display none -monitor none -serial "file:$VMROOT/$n/console.log" \
    -rtc base=utc,clock=host -no-reboot \
    -netdev "tap,id=net$n,ifname=tap$n,script=no,downscript=no" \
    -device "virtio-net-pci,netdev=net$n,mac=52:54:00:04:00:0$n" \
    -fsdev "local,id=fs$n,path=$VMROOT/$n,security_model=none,multidevs=remap" \
    -device "virtio-9p-pci,fsdev=fs$n,mount_tag=control" \
    -kernel "$VMROOT/vmlinuz" -initrd "$VMROOT/initramfs.gz" \
    -append "console=ttyS0 rdinit=/init panic=1 net.ifnames=0 quiet SLOT=$n" \
    -pidfile "$VMROOT/$n/qemu.pid" -daemonize
}
if [[ "$accel" == kvm ]]; then
  if ! boot 1; then
    accel=tcg
  elif ! boot 2; then
    kill "$(cat 1/qemu.pid)" || true
    sleep 1
    accel=tcg
  fi
fi
if [[ "$accel" == tcg ]]; then
  boot 1
  boot 2
fi
echo "$accel" | tee ACCEL
python3 check.py
