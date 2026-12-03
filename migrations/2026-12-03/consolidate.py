"""Copy Visual Engineering collections and verify each file before registration."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from threading import Lock


VOLUME = Path("E:/")
PRIMARY = VOLUME / "PIPELINES/Logos-And-Theming"
CTS = Path("D:/CTS/Logos-And-Theming")
DESIGNER = Path("D:/THEME-DESIGNER")
PRODUCTION = DESIGNER / "PRODUCTION/Pipeline"
RECEIPT = Path(__file__).parent / "files.jsonl"
EXCLUDE = {".git", ".venv", ".idea", ".build", "__pycache__", "node_modules",
           "build", "dist", "aptlantis_theme_pipeline.egg-info"}
VARIANT_DIRECTORY = Lock()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def walk(root, excluded=()):
    if not root.is_dir():
        raise FileNotFoundError(root)
    for path, directories, filenames in os.walk(root, onerror=raise_error):
        parent = Path(path)
        directories[:] = sorted(
            name for name in directories
            if name not in EXCLUDE
            and not (parent == root and name in excluded)
            and not (parent / name).is_symlink() and not (parent / name).is_junction()
        )
        for name in sorted(filenames):
            source = parent / name
            if not source.is_symlink():
                yield source


def raise_error(error):
    raise error


def tree(label, root, target, excluded=()):
    return [(label, source, target / source.relative_to(root))
            for source in walk(root, excluded)]


def output(label, root):
    copies = []
    for source in walk(root):
        relative = source.relative_to(root)
        destination = VOLUME / "THEME-OUTPUTS"
        if relative.parts[0] not in {"gen-one", "gen-two", "gen-three"}:
            destination /= "legacy"
        copies.append((label, source, destination / relative))
    return copies


def jobs():
    primary = output("e-primary", PRIMARY / "output")
    primary += tree("e-primary", PRIMARY / "assets", VOLUME / "CREATIVE-ASSETS")
    primary += tree("e-primary", PRIMARY / "evidence", VOLUME / "EVALUATIONS/pipeline")
    cts = output("d-cts", CTS / "output")
    cts += tree("d-cts", CTS / "assets", VOLUME / "CREATIVE-ASSETS")
    cts += tree("d-cts", CTS / "evidence", VOLUME / "EVALUATIONS/pipeline")
    production = output("d-production", PRODUCTION / "output")
    production += tree("d-production", PRODUCTION / "assets", VOLUME / "CREATIVE-ASSETS")
    production += tree("d-production", PRODUCTION / "evidence", VOLUME / "EVALUATIONS/production")
    production += tree("d-production", PRODUCTION, VOLUME / "ARCHIVE/production-pipeline",
                       {"output", "assets", "evidence"})
    production += tree("d-designer", DESIGNER / "RECORDS", VOLUME / "EVALUATIONS/RECORDS")
    production += tree("d-designer", DESIGNER / "tools", VOLUME / "EVALUATIONS/tools")
    for name in ("master_workbook.py", "MASTER-THEME-WORKBOOK.xlsx", "theme_audit_master.xlsx"):
        production.append(("d-designer", DESIGNER / name, VOLUME / "EVALUATIONS" / name))
    name = "New-AptlantisPalette.ps1"
    production.append(("d-designer", DESIGNER / name, VOLUME / "ARCHIVE/designer-tools" / name))
    for name in ("chromatic-atlas-themes.jsonl", "chromatic-atlas-themes.report.json"):
        production.append(("d-production", PRODUCTION / name, VOLUME / "CHROMATIC-ATLAS/catalog-exports" / name))
    return (primary, cts, production)


def copy(job):
    label, source, preferred = job
    before = source.stat()
    sha256 = digest(source)
    target = preferred
    collision = target.exists() and (
        not target.is_file() or target.stat().st_size != before.st_size or digest(target) != sha256
    )
    if collision:
        target = VOLUME / "ARCHIVE/source-variants" / label / preferred.relative_to(VOLUME)
    if target.exists():
        if not target.is_file() or target.stat().st_size != before.st_size or digest(target) != sha256:
            raise ValueError(f"Destination differs: {target}")
    else:
        if collision:
            with VARIANT_DIRECTORY:
                target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".copy-", delete=False) as stream:
            staged = Path(stream.name)
        try:
            shutil.copy2(source, staged)
            if staged.stat().st_size != before.st_size or digest(staged) != sha256:
                raise ValueError(f"Copy failed verification: {source}")
            staged.rename(target)
        finally:
            staged.unlink(missing_ok=True)
    after = source.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError(f"Source changed during copy: {source}")
    return {"origin": label, "source": str(source), "destination": str(target),
            "preferred": str(preferred), "bytes": before.st_size, "sha256": sha256,
            "variant": collision}


def main():
    batches = jobs()
    print("Source files by batch:", [len(batch) for batch in batches], flush=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    staged = RECEIPT.with_name(f"files-{stamp}.partial.jsonl")
    total = 0
    with staged.open("x", encoding="utf-8", newline="\n") as receipt, ThreadPoolExecutor(12) as pool:
        for batch in batches:
            keys = [str(job[2]).casefold() for job in batch]
            if len(set(keys)) != len(keys):
                raise ValueError("Batch maps distinct files to the same destination")
            for parent in sorted({job[2].parent for job in batch}):
                parent.mkdir(parents=True, exist_ok=True)
            for record in pool.map(copy, batch):
                receipt.write(json.dumps(record) + "\n")
                total += 1
                if total % 5000 == 0:
                    print(f"Verified {total:,} files", flush=True)
    if RECEIPT.exists():
        RECEIPT.rename(RECEIPT.with_name(f"files-{stamp}.previous.jsonl"))
    staged.rename(RECEIPT)
    print(f"Verified {total:,} source files. Receipt: {RECEIPT}", flush=True)


if __name__ == "__main__":
    main()
