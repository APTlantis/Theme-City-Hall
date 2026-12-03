"""Deploy the exact accepted Gen Three build with an origin check and rollback."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


RECORD = Path(__file__).resolve().parent
sys.path.insert(0, str(RECORD.parent / "logos-themes-publishing-2026-12-03"))

from cutover import (CADDY, CADDYFILE, COMPOSE, ORIGIN, SERVER, SITE, THEMES, WIZARD,
                     current_server, inspect, install_compose, local_request, mount, run,
                     sample, save_before, wait_for_origin)


WORKSPACE = Path("E:/PUBLISHING/Logos-Themes/.private/gen-three-2026-12-03")
SOURCE = WORKSPACE / "dist"
SERVING = Path("E:/PUBLISHING/served/Logos-Themes")
OLD = SERVING / "dist"
NEW = SERVING / "gen-three-2026-12-03/dist"
TARGET = "/srv/logos-themes-docs"
SHADOW = "logos-themes-gen-three-origin-check"
SHADOW_PORT = 18100
OLD_BIND = (OLD.as_posix() + ":" + TARGET + ":ro").encode()
NEW_BIND = (NEW.as_posix() + ":" + TARGET + ":ro").encode()

DETAILS = ["/themes/aptlantis-ada-v1/", "/themes/aptlantis-official-v2/",
           "/themes/aptlantis-officialv2/"]
DOWNLOADS = ["/previews/schemes/aptlantis-officialv2.json",
             "/themes/audits/aptlantis-ada-v1/mermaid.json"]
RETIRED = ["/themes/apt-ada/", "/themes/accessibility/apt-ada/siyuan/",
           "/previews/schemes/apt-Ada.json", "/downloads/apt-Ada/aptlantis-ada-sample.pptx",
           "/atlas/examples/apt-Ada/", "/history/2026-10-16/atlas/"]
OTHER = [(SITE, "/", 200), (WIZARD, "/", 200)]
THEME_ROUTES = [(THEMES, path, 200) for path in
                ["/", "/themes/", *DETAILS, "/atlas/", "/themes/compare/",
                 "/themes/accessibility/aptlantis-ada-v1/mermaid/", *DOWNLOADS]]
THEME_ROUTES += [(THEMES, path, 404) for path in RETIRED]


def write_record(name, value):
    (RECORD / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def read_record(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    def fail(error):
        raise error

    if not root.is_dir():
        raise ValueError(f"Missing snapshot: {root}")
    paths = []
    for parent, dirs, files in os.walk(root, onerror=fail, followlinks=False):
        base = Path(parent)
        if any((base / name).is_symlink() or (base / name).is_junction() for name in dirs):
            raise ValueError(f"Unexpected linked directory under {base}")
        for name in files:
            path = base / name
            if path.is_symlink():
                raise ValueError(f"Unexpected linked file: {path}")
            paths.append(path.relative_to(root).as_posix())
    return sorted(paths)


def tree_digest(root, paths):
    result = hashlib.sha256()
    with ThreadPoolExecutor(max_workers=12) as pool:
        for name, value in zip(paths, pool.map(digest, (root / path for path in paths)), strict=True):
            result.update(f"{name}\x00{(root / name).stat().st_size}\x00{value}\n".encode())
    return result.hexdigest()


def stage():
    reviewed = read_record(WORKSPACE / "candidate-verification.json")
    browser = read_record(WORKSPACE / "browser-verification.json")
    if reviewed["status"] != "verified" or browser["status"] != "verified" or reviewed["themes"] != 50:
        raise ValueError("The candidate lacks its accepted verification")
    expected = reviewed["candidate_tree_sha256"]
    names = inventory(SOURCE)
    if len(names) != reviewed["candidate_files"]:
        raise ValueError("Candidate inventory changed since review")
    if not NEW.exists():
        stage_root = NEW.parent / "stage"
        stage_root.mkdir(parents=True, exist_ok=False)
        for parent in sorted({(stage_root / name).parent for name in names}):
            parent.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=12) as pool:
            for _ in pool.map(lambda name: shutil.copy2(SOURCE / name, stage_root / name), names):
                pass
        if inventory(stage_root) != names or tree_digest(stage_root, names) != expected:
            raise ValueError("Staged copy differs from the accepted candidate. It remains private.")
        boundary = SERVING.resolve(strict=True)
        if not stage_root.resolve(strict=True).is_relative_to(boundary) or not NEW.parent.resolve(strict=True).is_relative_to(boundary):
            raise ValueError("The staged snapshot is outside the intended serving root")
        stage_root.rename(NEW)
    elif inventory(NEW) != names or tree_digest(NEW, names) != expected:
        raise ValueError("Existing versioned snapshot differs from the accepted candidate")
    result = {"status": "verified", "files": len(names), "tree_sha256": expected,
              "candidate": SOURCE.as_posix(), "serving_snapshot": NEW.as_posix(),
              "rollback_snapshot": OLD.as_posix()}
    write_record("snapshot.json", result)
    print(json.dumps(result, indent=2), flush=True)


def sampled_public(routes):
    results = {}
    for host, route, _ in routes:
        uri = f"https://{host}{route}"
        request = Request(uri, headers={"User-Agent": "Mozilla/5.0 Aptlantis deployment verification",
                                        "Accept-Encoding": "identity"})
        try:
            response = urlopen(request, timeout=15)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            results[uri] = {"status": response.code, "url": response.url,
                            "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
                            "type": response.headers.get_content_type(),
                            "cache": response.headers.get("CF-Cache-Status")}
            if route == "/themes/" and host == THEMES:
                results[uri]["gen_three"] = all(
                    marker.encode() in body for marker in (DETAILS[1], DETAILS[2])
                )
    return results


def assert_public(results, routes):
    for host, route, code in routes:
        uri = f"https://{host}{route}"
        item = results[uri]
        if item["status"] != code or item["url"] != uri:
            raise RuntimeError(f"{uri}: expected HTTPS {code} at the exact route, got {item['status']} {item['url']}")
        if route in DOWNLOADS and item["sha256"] != digest(NEW / route.lstrip("/")):
            raise RuntimeError(f"Public artifact bytes differ: {uri}")
        if route == "/themes/" and host == THEMES and not item["gen_three"]:
            raise RuntimeError("The public gallery still serves the prior collection")


def verify_origin(port, other_before):
    wait_for_origin(port)
    result = sample(port, THEME_ROUTES + OTHER)
    for host, route, code in THEME_ROUTES:
        if code == 200:
            expected = NEW / (route.lstrip("/") + ("index.html" if route.endswith("/") else ""))
            if result[host + route]["sha256"] != digest(expected):
                raise RuntimeError(f"Origin bytes differ: {route}")
    if {key: result[key] for key in other_before} != other_before:
        raise RuntimeError("An unrelated static origin changed")
    return result


def cutover():
    snapshot = read_record(RECORD / "snapshot.json")
    reviewed = read_record(WORKSPACE / "candidate-verification.json")
    if snapshot["tree_sha256"] != reviewed["candidate_tree_sha256"] or snapshot["serving_snapshot"] != NEW.as_posix():
        raise ValueError("Serving snapshot lacks accepted verification")
    if not (OLD / "themes/apt-ada/index.html").is_file() or not (NEW / "themes/aptlantis-ada-v1/index.html").is_file():
        raise ValueError("Expected the prior and Gen Three snapshots side by side")
    config = CADDYFILE.read_bytes()
    original = COMPOSE.read_bytes()
    if original.count(OLD_BIND) != 1 or NEW_BIND in original:
        raise ValueError("The current Compose configuration has drifted")
    expected = original.replace(OLD_BIND, NEW_BIND)
    live, config_hash = current_server()
    other_before = sample(ORIGIN, OTHER)
    old_routes = [(THEMES, "/", 200), (THEMES, "/themes/", 200), (THEMES, "/themes/apt-ada/", 200)] + OTHER
    before = sample(ORIGIN, old_routes)
    write_record("origin-before.json", before)
    old_public = sampled_public(old_routes)
    if any(record["status"] != 200 for record in old_public.values()):
        raise RuntimeError("A previously served homepage or theme did not respond before cutover")
    write_record("public-before.json", old_public)

    run("docker", "run", "--rm", "--detach", "--name", SHADOW,
        "--publish", f"127.0.0.1:{SHADOW_PORT}:8100",
        *mount(CADDYFILE, "/etc/caddy/Caddyfile"),
        *mount(Path("A:/aptlantis.net/dist"), "/srv/aptlantis.net"),
        *mount(Path("A:/doc-sites/Command-Wizard/dist"), "/srv/commandwizard-docs"),
        *mount(NEW, TARGET), live["Image"])
    try:
        shadow = verify_origin(SHADOW_PORT, other_before)
        write_record("shadow-origin.json", shadow)
    finally:
        run("docker", "stop", SHADOW)
    print("Temporary Caddy verified the accepted release and retired URLs.", flush=True)

    save_before(RECORD / "compose-before.yml", original)
    save_before(RECORD / "Caddyfile-before", config)
    if COMPOSE.read_bytes() != original or CADDYFILE.read_bytes() != config:
        raise RuntimeError("Shared server files changed during preflight")
    if inspect("image", "caddy:latest")["Id"] != live["Image"]:
        raise RuntimeError("The running local image changed during preflight")
    compose = ("docker", "compose", "--project-name", "webserver", "--project-directory",
               SERVER.as_posix(), "--file", COMPOSE.as_posix())
    try:
        install_compose(expected)
        run(*compose, "config", "--quiet")
        run(*compose, "up", "--detach", "--no-deps", "--pull", "never", "caddy")
        after = verify_origin(ORIGIN, other_before)
        if after != shadow:
            raise RuntimeError("The production origin differs from the verified temporary origin")
        active, after_config = current_server()
        mounted = {item["Destination"]: item for item in active["Mounts"]}
        new = mounted[TARGET]
        suffix = "/" + NEW.as_posix().replace(":", "", 1).lower()
        if new["RW"] or not new["Source"].lower().endswith(suffix):
            raise RuntimeError("Expected the read-only Gen Three mount")
        if active["Image"] != live["Image"] or after_config != config_hash:
            raise RuntimeError("Caddy image or effective configuration changed")
        if any(item != mounted[item["Destination"]] for item in live["Mounts"] if item["Destination"] != TARGET):
            raise RuntimeError("An unrelated Caddy mount changed")
        for attempt in range(3):
            try:
                public = sampled_public(THEME_ROUTES + OTHER)
                write_record("public-after.json", public)
                assert_public(public, THEME_ROUTES + OTHER)
                break
            except (RuntimeError, URLError, TimeoutError):
                if attempt == 2:
                    raise
                time.sleep(5)
    except Exception as error:
        current = COMPOSE.read_bytes()
        if current == original:
            raise
        if current != expected:
            raise RuntimeError("Compose changed independently. Inspect it before reverting the mount.") from error
        install_compose(original)
        run(*compose, "up", "--detach", "--no-deps", "--pull", "never", "caddy")
        wait_for_origin(ORIGIN)
        if sample(ORIGIN, old_routes) != before:
            raise RuntimeError("Rollback origin differs from the baseline") from error
        write_record("rollback.json", {"status": "restored", "cause": str(error)})
        raise

    receipt = {"status": "published", "checked_utc": datetime.now(timezone.utc).isoformat(),
               "snapshot": snapshot, "image": active["Image"], "caddy_config_sha256": config_hash,
               "previous_container": live["Id"], "container": active["Id"], "mount": new,
               "origin_checks": after, "public_checks": len(public), "retired_checks": len(RETIRED)}
    write_record("deployment.json", receipt)
    print(json.dumps(receipt, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("stage", "cutover"))
    args = parser.parse_args()
    if args.phase == "stage":
        stage()
    else:
        cutover()
