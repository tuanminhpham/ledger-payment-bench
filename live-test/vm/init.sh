#!/bin/sh
# Guest PID 1. The control share carries configuration and status only.
set -eu
export PATH=/bin HOME=/work LD_LIBRARY_PATH=/opt/lib TZ=UTC
/bin/busybox mount -t proc proc /proc
/bin/busybox --install -s /bin
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
mount -t sysfs sysfs /sys
mount -t tmpfs tmpfs /tmp
chmod 1777 /tmp
chmod 0755 /work
umask 077
for m in $(cat /modules/load); do insmod "$m"; done
case "$SLOT" in
  1) nodes="0 2" ;;
  2) nodes="1 3" ;;
  *) echo "Missing guest slot"; exit 2 ;;
esac
hostname "validator-$SLOT"
echo "127.0.0.1 validator-$SLOT" >> /etc/hosts
ip link set lo up
ip link set eth0 up
ip addr add "10.42.0.$((SLOT+1))/24" dev eth0
mount -t 9p -o trans=virtio,version=9p2000.L,cache=none control /share
cat /proc/sys/kernel/random/boot_id > /share/BOOT
uname -r > /share/KERNEL
stellar-core version
echo "Guest $SLOT is up"
touch /share/ONLINE
# Set coarse wall time once for consensus and measure each round trip.
# No wall time or VM clock enters a payment or scoring latency.
for k in 0 1 2 3 4; do
  while [ ! -s "/share/time.$k" ]; do sleep 0.005; done
  if [ "$k" = 0 ]; then vmclock "$(cat /share/time.0)"; fi
  vmclock > /share/stamp.tmp
  mv /share/stamp.tmp "/share/reply.$k"
done
stats() {
  echo "$(cat /sys/class/net/eth0/statistics/rx_bytes) $(cat /sys/class/net/eth0/statistics/tx_bytes) $(vmclock)"
}
run_node() {
  node="$1"
  mkdir "/work/$node"
  cd "/work/$node"
  cp "/share/$node/core.cfg" core.cfg
  chown -R 1000:1000 .
  if ! vmclock new-db > new-db.log 2>&1; then
    cp new-db.log "/share/$node/"
    touch "/share/$node/FAILED"
    exit 1
  fi
  vmclock run > run.log 2>&1 &
  pid=$!
  echo "$pid" > "/work/$node/pid"
  touch "/share/$node/STARTED"
  wait "$pid" || true
  cp run.log new-db.log "/share/$node/"
  if [ -f stellar-core.log ]; then cp stellar-core.log "/share/$node/"; fi
  if [ ! -f /share/STOP ]; then touch "/share/$node/FAILED"; fi
}
while :; do
  touch /share/READY
  for node in $nodes; do
    while [ ! -s "/share/$node/core.cfg" ] && [ ! -e /share/STOP ]; do sleep 0.02; done
  done
  rm -f /share/READY
  stats > /share/BEFORE
  children=""
  if [ ! -e /share/STOP ]; then
    for node in $nodes; do
      run_node "$node" &
      children="$children $!"
    done
  fi
  while [ ! -e /share/STOP ]; do sleep 0.1; done
  stats > /share/AFTER
  for node in $nodes; do
    if [ -s "/work/$node/pid" ]; then kill "$(cat "/work/$node/pid")" 2>/dev/null || true; fi
  done
  for pid in $children; do wait "$pid" || true; done
  for node in $nodes; do
    rm -rf "/work/$node"
    rm -f "/share/$node/STARTED"
  done
  touch /share/DONE
  while [ -e /share/STOP ]; do sleep 0.02; done
  for node in $nodes; do
    while [ -e "/share/$node/core.cfg" ]; do sleep 0.02; done
    rm -f "/share/$node/FAILED"
  done
  rm -f /share/DONE
done
