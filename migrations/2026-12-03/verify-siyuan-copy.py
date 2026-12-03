"""Verify an offline SiYuan copy without emitting configuration or note content."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from consolidate import digest, walk


def inventory(root):
    return {p.relative_to(root).as_posix(): p for p in walk(root, excluded={"temp"})
            if p.name != ".lock"}


def main():
    source, destination = map(Path, sys.argv[1:])
    original, copied = inventory(source), inventory(destination)
    if original.keys() != copied.keys():
        raise ValueError("SiYuan source and destination file inventories differ")
    notes = views = assets = size = 0
    for path, old in original.items():
        new = copied[path]
        length = old.stat().st_size
        if length != new.stat().st_size or digest(old) != digest(new):
            raise ValueError(f"SiYuan file verification failed: {path}")
        notes += path.startswith("data/") and path.endswith(".sy")
        views += path.startswith("data/storage/av/") and path.endswith(".json")
        assets += path.startswith("data/assets/")
        size += length
    receipt = {"status": "verified", "source": str(source), "destination": str(destination),
               "files": len(copied), "bytes": size, "documents": notes, "attribute_views": views,
               "assets": assets, "checked_utc": datetime.now(timezone.utc).isoformat()}
    result = json.dumps(receipt, indent=2) + "\n"
    Path(__file__).with_name("siyuan-offline-copy.json").write_text(result, encoding="utf-8")
    print(result, end="")


if __name__ == "__main__":
    main()
