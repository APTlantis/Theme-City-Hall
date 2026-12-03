"""Verify the published snapshot at the old and new Caddy origins."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import http.client
import json
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

from copy_site import RECORD, SERVED, SOURCE, digest, files


SERVER = Path("A:/webserver")
COMPOSE = SERVER / "docker-compose.yml"
CADDYFILE = SERVER / "Caddyfile"
OLD_MOUNT = b"A:/doc-sites/Logos-Themes/dist:/srv/logos-themes-docs:ro"
NEW_MOUNT = b"E:/PUBLISHING/served/Logos-Themes/dist:/srv/logos-themes-docs:ro"
CADDY = "caddy-aptlantis"
SHADOW = "logos-themes-e-publishing-check"
THEMES = "themes.aptlantis.net"
SITE = "aptlantis.net"
WIZARD = "wizard.aptlantis.net"
ORIGIN = 8100
SHADOW_PORT = 18100
STABLE_HEADERS = ("cache-control", "cloudflare-cdn-cache-control", "content-type", "content-encoding")


def run(*args):
    result = subprocess.run(args, capture_output=True, encoding="utf-8", check=False)
    if result.returncode:
        raise RuntimeError(f"{' '.join(args[:4])}: {result.stderr.strip()}")
    return result.stdout.strip()


def inspect(kind, selector):
    return json.loads(run("docker", kind, "inspect", selector))[0]


def write_json(name, data):
    (RECORD / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def compare_snapshot():
    rows = []
    with (RECORD / "copies.jsonl").open(encoding="utf-8") as ledger:
        for raw in ledger:
            row = json.loads(raw)
            if row["kind"] == "published":
                rows.append(row)
    expected = {Path(row["destination"]).relative_to(SERVED).as_posix(): row for row in rows}
    for root in (SOURCE / "dist", SERVED):
        present = {path.relative_to(root).as_posix() for path in files(root)}
        if present != expected.keys():
            raise ValueError(f"Published directory inventory changed: {root}")
    def verify(item):
        relative, row = item
        if any(digest(root / relative) != row["sha256"] for root in (SOURCE / "dist", SERVED)):
            raise ValueError(f"Published file changed: {relative}")

    with ThreadPoolExecutor(12) as pool:
        for _ in pool.map(verify, expected.items()):
            pass


def route_list():
    theme_index = sorted((SERVED / "themes").glob("*/index.html"))[0].parent
    asset = sorted((SERVED / "_astro").glob("*.css"))[0]
    package = next((p for p in sorted((SERVED / "downloads").rglob("*"))
                    if p.is_file() and p.suffix.lower() in {".zip", ".json", ".css", ".pptx", ".pdf"}), None)
    if package is None:
        package = next(p for p in sorted((SERVED / "previews").rglob("*.json")) if p.is_file())

    def uri(path):
        suffix = "/" if path.is_dir() else ""
        return "/" + quote(path.relative_to(SERVED).as_posix(), safe="/") + suffix

    return [(THEMES, path, 200) for path in ("/", "/themes/", uri(theme_index), uri(asset), uri(package))]


def local_request(port, host, path):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        connection.request("GET", path, headers={"Host": host, "Accept-Encoding": "identity"})
        response = connection.getresponse()
        content = response.read()
        return {"status": response.status, "sha256": hashlib.sha256(content).hexdigest(),
                "bytes": len(content), "headers": {key: response.getheader(key) for key in STABLE_HEADERS}}
    finally:
        connection.close()


def sample(port, routes):
    results = {}
    for host, path, status in routes:
        result = local_request(port, host, path)
        if result["status"] != status:
            raise RuntimeError(f"{port} {host}{path}: expected {status}, got {result['status']}")
        results[host + path] = result
    return results


def wait_for_origin(port):
    for _ in range(30):
        try:
            if local_request(port, THEMES, "/")["status"] == 200:
                return
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError(f"Caddy did not become ready on port {port}")


def public_sample(routes):
    results = {}
    for host, path, _ in routes:
        url = f"https://{host}{path}"
        request = Request(url, headers={"User-Agent": "Mozilla/5.0 Aptlantis deployment verification",
                                        "Accept-Encoding": "identity"})
        try:
            with urlopen(request, timeout=20) as response:
                content = response.read()
                results[url] = {"status": response.status, "bytes": len(content),
                                "sha256": hashlib.sha256(content).hexdigest(),
                                "type": response.headers.get_content_type(),
                                "final_url": response.url}
        except OSError as exc:
            results[url] = {"error": str(exc)}
    return results


def mount(source, target):
    return ("--mount", f"type=bind,src={source.as_posix()},dst={target},readonly")


def current_server():
    live = inspect("container", CADDY)
    if not live["State"]["Running"] or live["Config"]["Labels"]["com.docker.compose.project"] != "webserver":
        raise RuntimeError("Expected the running webserver Compose project")
    if inspect("image", "caddy:latest")["Id"] != live["Image"]:
        raise RuntimeError("The local Caddy tag differs from the currently running image")
    disk = json.loads(run("docker", "exec", CADDY, "caddy", "adapt", "--config", "/etc/caddy/Caddyfile",
                          "--adapter", "caddyfile"))
    running = json.loads(run("docker", "exec", CADDY, "wget", "-qO-", "http://127.0.0.1:2019/config/"))
    if disk != running:
        raise RuntimeError("Effective Caddy configuration differs from the mounted file")
    return live, hashlib.sha256(json.dumps(running, sort_keys=True).encode()).hexdigest()


def save_before(path, content):
    if path.exists() and path.read_bytes() != content:
        raise ValueError(f"Backup differs from the current file: {path}")
    if not path.exists():
        path.write_bytes(content)


def install_compose(content):
    with tempfile.NamedTemporaryFile(dir=COMPOSE.parent, prefix=".logos-themes-", delete=False) as stream:
        staged = Path(stream.name)
        stream.write(content)
    try:
        staged.replace(COMPOSE)
    finally:
        staged.unlink(missing_ok=True)


def make_cutover():
    original = COMPOSE.read_bytes()
    if original.count(OLD_MOUNT) != 1 or NEW_MOUNT in original:
        raise ValueError("Expected one current A: Logos-Themes mount")
    config = CADDYFILE.read_bytes()
    compare_snapshot()
    live, config_sha = current_server()
    routes = route_list() + [(THEMES, "/_logos-themes-migration-missing-2026-12-03", 404),
                            (SITE, "/", 200), (WIZARD, "/", 200)]
    baseline = sample(ORIGIN, routes)
    public_routes = [route for route in routes if route[2] == 200]
    before_public = public_sample(public_routes)
    write_json("public-before.json", before_public)
    established = {url for url, result in before_public.items() if result.get("status") == 200}
    if not all(f"https://{host}/" in established for host in (THEMES, SITE, WIZARD)):
        raise RuntimeError("A public homepage baseline failed before cutover")

    run("docker", "run", "--rm", "--detach", "--name", SHADOW,
        "--publish", f"127.0.0.1:{SHADOW_PORT}:8100",
        *mount(CADDYFILE, "/etc/caddy/Caddyfile"),
        *mount(Path("A:/aptlantis.net/dist"), "/srv/aptlantis.net"),
        *mount(Path("A:/doc-sites/Command-Wizard/dist"), "/srv/commandwizard-docs"),
        *mount(SERVED, "/srv/logos-themes-docs"), live["Image"])
    try:
        wait_for_origin(SHADOW_PORT)
        shadow_sample = sample(SHADOW_PORT, routes)
        if baseline != shadow_sample:
            raise RuntimeError("Temporary E: origin differs from the existing origin")
        write_json("shadow-origin.json", shadow_sample)
    finally:
        run("docker", "stop", SHADOW)

    save_before(RECORD / "compose-before.yml", original)
    save_before(RECORD / "Caddyfile-before", config)
    expected = original.replace(OLD_MOUNT, NEW_MOUNT)
    compose = ("docker", "compose", "--project-name", "webserver", "--project-directory",
               SERVER.as_posix(), "--file", COMPOSE.as_posix())
    if COMPOSE.read_bytes() != original or CADDYFILE.read_bytes() != config:
        raise RuntimeError("Shared server files changed during preflight")
    if inspect("image", "caddy:latest")["Id"] != live["Image"]:
        raise RuntimeError("The pinned local Caddy image changed during preflight")

    try:
        install_compose(expected)
        run(*compose, "config", "--quiet")
        run(*compose, "up", "--detach", "--no-deps", "--pull", "never", "caddy")
        wait_for_origin(ORIGIN)
        after = sample(ORIGIN, routes)
        if baseline != after:
            raise RuntimeError("Production origin differs after the mount change")
        active, active_config_sha = current_server()
        if active["Image"] != live["Image"] or active_config_sha != config_sha:
            raise RuntimeError("Caddy image or effective route configuration changed")
        mounted = {row["Destination"]: row for row in active["Mounts"]}
        new = mounted["/srv/logos-themes-docs"]
        if new["RW"] or not new["Source"].casefold().endswith("/e/publishing/served/logos-themes/dist"):
            raise RuntimeError("The active theme mount is not the approved read-only E: directory")
        if any(row != mounted[row["Destination"]] for row in live["Mounts"]
               if row["Destination"] != "/srv/logos-themes-docs"):
            raise RuntimeError("An unrelated Caddy mount changed")
        public = public_sample(public_routes)
        write_json("public-after.json", public)
        if any(public[url].get("status") != 200 or public[url].get("type") != before_public[url]["type"]
               for url in established):
            raise RuntimeError("A previously healthy public route failed after cutover")
    except Exception as error:
        if COMPOSE.read_bytes() == original:
            raise
        if COMPOSE.read_bytes() != expected:
            raise RuntimeError("Compose file changed independently; inspect before rolling back") from error
        install_compose(original)
        run(*compose, "up", "--detach", "--no-deps", "--pull", "never", "caddy")
        wait_for_origin(ORIGIN)
        if sample(ORIGIN, routes) != baseline:
            raise RuntimeError("Rollback origin did not match the original checks") from error
        write_json("rollback.json", {"status": "restored", "cause": str(error)})
        raise

    receipt = {"status": "verified", "checked_utc": datetime.now(timezone.utc).isoformat(),
               "image": live["Image"], "config_sha256": config_sha,
               "before_container": live["Id"], "after_container": active["Id"],
               "theme_mount": new, "origin": after, "public_routes_rechecked": sorted(established)}
    write_json("hosting.json", receipt)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cutover", action="store_true", required=True)
    parser.parse_args()
    make_cutover()
