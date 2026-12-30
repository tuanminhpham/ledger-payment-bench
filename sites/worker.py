"""Run one temporary validator over an already authenticated SSH session.

No control listener. Install this source at ~/ledger-payment-bench/sites/worker.py.
"""
from contextlib import contextmanager
from hashlib import sha256
import http.client
import json
import tomllib
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode

CORE = "dd24eb86d322ca58345bcaa04dfe6bd5922f74fe49e4725cd36b92bc22ac3eac"
BASE = 28000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def binary():
    executable = Path(shutil.which("stellar-core") or "/nonexistent")
    require(sha256(executable.read_bytes()).hexdigest() == CORE, "unexpected Core binary")
    require(os.geteuid() != 0, "use a dedicated non-root user")
    return str(executable)


def interface(address):
    info = json.loads(subprocess.check_output(["ip", "-j", "-4", "addr", "show"], timeout=5))
    interfaces = [item["ifname"] for item in info for addr in item["addr_info"]
                  if addr["local"] == address]
    require(len(interfaces) == 1, "controller / worker address not on this host")
    return interfaces[0]


def counters(dev):
    root = Path("/sys/class/net") / dev / "statistics"
    return [int((root / name).read_text()) for name in ("rx_bytes", "tx_bytes")]


def identity(address):
    binary()
    detected = subprocess.run(["systemd-detect-virt"], capture_output=True, text=True, timeout=5)
    require(detected.returncode == 1 and detected.stdout.strip() == "none",
            "hypervisor or container identified, or detection unavailable")
    require("hypervisor" not in Path("/proc/cpuinfo").read_text().split(),
            "CPU reports hypervisor")
    ntp = subprocess.check_output(["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                                  text=True, timeout=5)
    require(ntp.strip() == "yes", "clock not synchronized")
    proof = Path.home() / ".config/ledger-payment-bench/asset-evidence.pdf"
    machine = Path("/etc/machine-id").read_bytes().strip()
    boot = Path("/proc/sys/kernel/random/boot_id").read_bytes().strip()
    require(machine and boot and proof.stat().st_size > 0, "host identity or evidence missing")
    return dict(boot=sha256(boot).hexdigest(), machine=sha256(machine).hexdigest(),
                evidence=sha256(proof.read_bytes()).hexdigest(),
                worker=sha256(Path(__file__).read_bytes()).hexdigest(),
                kernel=os.uname().release, core=CORE, address=address, virtualized=False,
                ntp=True)


def api(port, route, params):
    require(route in ("info", "peers", "upgrades", "tx"), "unknown Core endpoint")
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        client.request("GET", "/" + route + "?" + urlencode(params))
        reply = client.getresponse()
        require(reply.status == 200, "Core HTTP request failed")
        return reply.read().decode()
    finally:
        client.close()


@contextmanager
def validator(directory, index, cfg):
    require(index in (0, 1), "unknown validator")
    settings = tomllib.loads(cfg)
    require(settings.get("PUBLIC_HTTP_PORT") is False and settings.get("HTTP_PORT") == BASE+index
            and settings.get("PEER_PORT") == BASE+20+index
            and settings.get("NETWORK_PASSPHRASE") ==
                f"Private local ANET measurement {BASE} ; disposable assets"
            and settings.get("PREFERRED_PEERS_ONLY") is True
            and settings.get("HISTORY") == {"local": {"get": "cp history/{0} {1}"}}
            and settings.get("DATABASE") == "sqlite3://stellar.db",
            "invalid test environment")
    (directory / "core.cfg").write_text(cfg)
    executable = binary()
    with (directory / "core.log").open("wb") as logfile:
        params = dict(cwd=directory, stdout=logfile, stderr=subprocess.STDOUT,
                      stdin=subprocess.DEVNULL)
        subprocess.run([executable, "new-db", "--conf", "core.cfg"], check=True,
                       timeout=20, **params)
        core = subprocess.Popen([executable, "run", "--conf", "core.cfg"], **params)
        try:
            yield core
        finally:
            if core.poll() is None:
                core.terminate()
                try:
                    core.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    core.kill()
                    core.wait()


def reply(data):
    print(json.dumps(data, separators=(",", ":")), flush=True)


def receive():
    line = sys.stdin.buffer.readline(262144)
    if not line:
        return {"op": "stop"}
    require(line.endswith(b"\n"), "truncated request")
    return json.loads(line)


def serve():
    os.umask(0o077)
    first = receive()
    require(first["op"] == "identify", "identity must precede setup")
    ip = first["address"]
    dev = interface(ip)
    reply(identity(ip))
    while True:
        msg = receive()
        if msg["op"] == "stop":
            return
        if msg["op"] == "clock":
            reply(time.time_ns())
            continue
        require(msg["op"] == "start", "unexpected startup command")
        break
    i = msg["index"]
    with tempfile.TemporaryDirectory(prefix="private-validator-") as folder:
        with validator(Path(folder), i, msg["config"]) as proc:
            reply(counters(dev))
            while True:
                request = receive()
                if request["op"] == "stop":
                    break
                require(proc.poll() is None and request["op"] == "get", "worker stopped")
                try:
                    answer = api(BASE+i, request["route"], request["params"])
                except (OSError, http.client.HTTPException, ValueError):
                    reply(None)   # The database can still be opening.
                else:
                    reply(answer)
    reply(counters(dev))


if __name__ == "__main__":
    def expired(*_):
        raise TimeoutError("worker expired")
    signal.signal(signal.SIGALRM, expired)
    signal.signal(signal.SIGTERM, expired)
    signal.alarm(600)
    serve()
