"""Transfer the Logos-Themes workspace, reviewed inputs and published snapshot."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile


SOURCE = Path("A:/doc-sites/Logos-Themes")
PUBLISHING = Path("E:/PUBLISHING")
SITE = PUBLISHING / "Logos-Themes"
SERVED = PUBLISHING / "served/Logos-Themes/dist"
MEDIA_SOURCE = Path("A:/images")
MEDIA = Path("E:/CREATIVE-ASSETS/publishing/Logos-Themes")
RECORD = Path(__file__).parent


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def raise_error(error):
    raise error


def files(root, omit=()):
    for directory, folders, filenames in os.walk(root, onerror=raise_error):
        parent = Path(directory)
        folders[:] = sorted(
            name for name in folders
            if not (parent / name).is_symlink() and not (parent / name).is_junction()
            and (parent / name).relative_to(root).as_posix() not in omit
        )
        for name in sorted(filenames):
            source = parent / name
            if not source.is_symlink() and not source.name.endswith(".pyc"):
                yield source


def migrate(job):
    origin, source, destination = job
    previous = source.stat()
    expected = digest(source)
    if not destination.exists():
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".copy-", delete=False) as stream:
            staged = Path(stream.name)
        try:
            shutil.copy2(source, staged)
            if digest(staged) != expected:
                raise ValueError(f"Copy failed verification: {source}")
            staged.rename(destination)
        finally:
            staged.unlink(missing_ok=True)
    current = source.stat()
    if (previous.st_size, previous.st_mtime_ns) != (current.st_size, current.st_mtime_ns):
        raise ValueError(f"Source changed during verification: {source}")
    if destination.stat().st_size != previous.st_size or digest(destination) != expected:
        raise ValueError(f"Destination differs: {destination}")
    return {"kind": origin, "source": source.as_posix(), "destination": destination.as_posix(),
            "bytes": previous.st_size, "sha256": expected}


def tree_jobs(origin, root, target, omit=()):
    return [(origin, source, target / source.relative_to(root)) for source in files(root, omit)]


def approved_media():
    def source_paths(value):
        if isinstance(value, str) and value.replace("\\", "/").lower().startswith("a:/images/"):
            yield Path(value)
        elif isinstance(value, dict):
            for node in value.values():
                yield from source_paths(node)
        elif isinstance(value, list):
            for node in value:
                yield from source_paths(node)

    approved = set()
    for manifest in sorted((SOURCE / "source-tracking").glob("curated-assets*.json")):
        approved.update(source_paths(json.loads(manifest.read_text(encoding="utf-8-sig"))))
    return [("media", source, MEDIA / source.resolve(strict=True).relative_to(MEDIA_SOURCE))
            for source in sorted(approved)]


def main():
    batch = tree_jobs("published", SOURCE / "dist", SERVED)
    if not batch or not (SOURCE / "dist/index.html").is_file():
        raise ValueError("Published source directory must contain the current site")
    batch += tree_jobs("source", SOURCE, SITE, {".astro", ".idea", "dist", "node_modules",
                                                   ".private/visual-preview-dist"})
    helper = SOURCE.parent / "shared/cloudflare-scripts.mjs"
    batch.append(("shared", helper, PUBLISHING / "shared" / helper.name))
    batch += approved_media()
    for parent in sorted({job[2].parent for job in batch}):
        parent.mkdir(parents=True, exist_ok=True)
    counts = {}
    snapshot = hashlib.sha256()
    staged = RECORD / "copies.partial.jsonl"
    with staged.open("w", encoding="utf-8", newline="\n") as ledger, ThreadPoolExecutor(12) as pool:
        for i, row in enumerate(pool.map(migrate, batch), start=1):
            ledger.write(json.dumps(row) + "\n")
            counts[row["kind"]] = counts.get(row["kind"], 0) + 1
            if row["kind"] == "published":
                relative = Path(row["destination"]).relative_to(SERVED).as_posix()
                snapshot.update(f'{relative}\x00{row["bytes"]}\x00{row["sha256"]}\n'.encode())
            if i % 5000 == 0:
                print(f"Verified {i:,} files", flush=True)
    staged.replace(RECORD / "copies.jsonl")
    record = {"source_revision": "6a4ad34fe0b7daf0e23f873fcd14707b4148b7fc",
              "source": SOURCE.as_posix(), "site": SITE.as_posix(), "served": SERVED.as_posix(),
              "published_tree_sha256": snapshot.hexdigest(), "files_verified": counts}
    (RECORD / "copy-summary.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
