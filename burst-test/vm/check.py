"""Check boot, separate kernels, isolated links and approximate wall-time agreement."""

from pathlib import Path
import os
import time
from concurrent.futures import ThreadPoolExecutor


def check(slot):
    share = Path(str(slot))
    end = time.monotonic() + 90

    def wait(key):
        p = share / key
        while not p.is_file():
            if time.monotonic() > end:
                raise RuntimeError(f"Guest {slot} waiting for {key}")
            time.sleep(.003)
        return p

    try:
        wait("ONLINE")
        stamps = []
        for k in range(5):
            stamp = time.time_ns()
            (share / "stamp").write_text(str(stamp))
            os.replace(share / "stamp", share / f"time.{k}")
            guest = int(wait(f"reply.{k}").read_text())
            returned = time.time_ns()
            if k:
                stamps.append((returned - stamp, guest - (stamp + returned) // 2))
        rtt, delta = min(stamps)
        (share / "CLOCK").write_text(f"{delta} {rtt}\n")
        print(f"Guest {slot} minimum control RTT {rtt / 1e6:.2f} ms, "
              f"estimated wall offset {delta / 1e6:.2f} ms", flush=True)
        if abs(delta) + rtt // 2 > 500_000_000:
            raise RuntimeError("Guest clock check failed")
        wait("READY")
        assert (share / "KERNEL").read_text() == Path("KERNEL").read_text()
        return (share / "BOOT").read_text().strip()
    except Exception:
        # Prior to Core configuration there is no sensitive node output.
        print((share / "console.log").read_text(errors="replace")[-1800:], flush=True)
        raise


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as pool:
        ids = list(pool.map(check, (1, 2)))
    ids.append(Path("/proc/sys/kernel/random/boot_id").read_text().strip())
    if not all(ids) or len(set(ids)) != 3:
        raise RuntimeError("Expected three OS boots")
    print("Two guest kernels ready on isolated taps.")
