"""Fetch log data. Pure Python, safe to re-run (existing files are kept unless --force).

  python scripts/get_data.py            # LogHub 2k samples -> data/sample/ and data/unseen/ (already in the repo)
  python scripts/get_data.py --full     # + full OpenStack (OpenStack.tar.gz, 5.4 MB, Zenodo) -> data/raw/OpenStack/

Sources: https://github.com/logpai/loghub (2k samples) and https://zenodo.org/records/8196385 (full sets).
"""
from __future__ import annotations

import argparse
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGHUB = "https://raw.githubusercontent.com/logpai/loghub/master"
SAMPLE = ["OpenStack", "HDFS", "BGL"]  # develop on these
UNSEEN = ["Android", "Apache", "Hadoop", "HealthApp", "HPC", "Linux", "Mac", "OpenSSH", "Proxifier", "Spark",
          "Thunderbird", "Windows", "Zookeeper"]  # never tune on these: hidden-test proxy only
OPENSTACK_FULL = "https://zenodo.org/records/8196385/files/OpenStack.tar.gz?download=1"
HEADERS = {"User-Agent": "logpulse-data-fetch"}


def fetch(url: str, dest: Path, force: bool = False) -> bool:
    if dest.exists() and not force:
        print(f"keep   {dest.relative_to(ROOT)} ({dest.stat().st_size:,} bytes)")
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as r, \
                open(part, "wb") as f:
            while chunk := r.read(1 << 16):
                f.write(chunk)
        part.replace(dest)
        print(f"got    {dest.relative_to(ROOT)} ({dest.stat().st_size:,} bytes)")
        return True
    except Exception as e:  # keep going; report at the end
        part.unlink(missing_ok=True)
        print(f"FAILED {url}: {e}", file=sys.stderr)
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--full", action="store_true", help="also fetch the full OpenStack dataset into data/raw/")
    ap.add_argument("--force", action="store_true", help="download again even if the file exists")
    args = ap.parse_args()
    ok = True
    for name in SAMPLE:
        for suffix in ("_2k.log", "_2k.log_structured.csv", "_2k.log_templates.csv"):
            ok &= fetch(f"{LOGHUB}/{name}/{name}{suffix}", ROOT / "data" / "sample" / f"{name}{suffix}", args.force)
    for name in UNSEEN:
        ok &= fetch(f"{LOGHUB}/{name}/{name}_2k.log", ROOT / "data" / "unseen" / f"{name}_2k.log", args.force)
    if args.full:
        archive = ROOT / "data" / "raw" / "OpenStack.tar.gz"
        if fetch(OPENSTACK_FULL, archive, args.force):
            target = ROOT / "data" / "raw" / "OpenStack"
            target.mkdir(parents=True, exist_ok=True)
            with tarfile.open(archive) as tar:
                tar.extractall(target, filter="data")  # refuses absolute paths and links outside target
            print(f"extracted into {target.relative_to(ROOT)}")
        else:
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
