"""Set up the fixed reproduction benchmark for the independent schedule set."""
from pathlib import Path
import hashlib
import shutil

root = Path(__file__).resolve().parent
src = root.parent / "transfer-test"
for line in (src/"frozen.txt").read_text().splitlines():
    digest, name = line.split("  ", 1)
    if hashlib.sha256((src/name).read_bytes()).hexdigest() != digest:
        raise ValueError("Source changed: " + name)
for name in ("launch.sh", "run_one.py", "entry_bridge.py", "schedule.py",
             "collect.py", "verify_xdr.py"):
    dest = root/name
    if dest.exists():
        raise FileExistsError(dest)
    if name == "launch.sh":
        code = (src/name).read_text().replace("460[0-7]|510[0-3]", "520[0-7]")
        dest.write_text(code)
    elif name == "schedule.py":
        code = (src/name).read_text().replace(
            "tuple(range(4600, 4608)) + tuple(range(5100, 5104))", "tuple(range(5200, 5208))")
        dest.write_text(code)
    else:
        shutil.copyfile(src/name, dest)
