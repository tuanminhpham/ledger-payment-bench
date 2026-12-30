#!/usr/bin/env bash
# Only bridge, tap and namespace setup require privileges.
set -euo pipefail
: "${VMROOT:?}" "${SUDO_UID:?}" "${SUDO_GID:?}"
[[ $EUID == 0 && $SUDO_UID != 0 && $VMROOT == /* ]]
[[ "$(readlink /proc/self/ns/net)" != "$(readlink /proc/1/ns/net)" ]]
[[ -z "$(ip -o link show | grep -v ': lo:' || true)" ]]
ip link set lo up
ip link add br0 type bridge
ip addr add 10.42.0.1/24 dev br0
ip link set br0 up
for n in 1 2; do
  ip tuntap add dev "tap$n" mode tap user "$SUDO_UID"
  ip link set "tap$n" master br0
  ip link set "tap$n" up
done
[[ -z "$(ip route show default)" ]]
exec setpriv --reuid="$SUDO_UID" --regid="$SUDO_GID" --init-groups --no-new-privs \
  env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME="$VMROOT" VMROOT="$VMROOT" \
  bash "$VMROOT/boot.sh"
