"""Check the E: workspace through the live SiYuan kernel and preserve source content."""

import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote
from urllib.request import urlopen


EVALUATIONS = Path("E:/EVALUATIONS")
WORKBOOK = EVALUATIONS / "THEME-WORKBOOK"
ORIGINAL = Path("D:/THEME-DESIGNER/THEME-WORKBOOK")
sys.path.insert(0, str(EVALUATIONS / "tools"))

from sync_siyuan_audits import API, GENERATIONS, load


def require(condition, message):
    if not condition:
        raise ValueError(message)


def indexed(api, notebook, ids, tags=False):
    ids = sorted(ids)
    found = set()
    for offset in range(0, len(ids), 40):
        batch = ids[offset:offset + 40]
        require(all(re.fullmatch(r"\d{14}-[a-z0-9]{7}", value) for value in batch), "Invalid document ID")
        inside = ",".join("'" + value + "'" for value in batch)
        if tags:
            query = (f"SELECT DISTINCT root_id AS id FROM spans WHERE box='{notebook}' "
                     f"AND type IN ('textmark tag','tag') AND content='pipeline/audit' AND root_id IN ({inside})")
        else:
            query = f"SELECT id FROM blocks WHERE box='{notebook}' AND type='d' AND id IN ({inside})"
        found.update(row["id"] for row in api.call("/api/query/sql", {"stmt": query, "mode": "readonly"}))
    return found


def main():
    config = load(WORKBOOK / "conf/conf.json")
    require(Path(config["system"]["workspaceDir"]).resolve() == WORKBOOK.resolve(), "Wrong live workspace")
    api = API(WORKBOOK)
    state = load(EVALUATIONS / "RECORDS/siyuan-sync/state.json")
    notebook = state["notebook"]
    require(re.fullmatch(r"\d{14}-[a-z0-9]{7}", notebook), "Invalid notebook ID")
    actual = {row["id"] for row in api.call("/api/notebook/lsNotebooks")["notebooks"]}
    expected = {p.name for p in (ORIGINAL / "data").iterdir() if (p / ".siyuan/conf.json").is_file()}
    require(actual == expected and notebook in actual, "Notebook IDs differ")

    report_ids = {value["id"] for value in state["reports"].values()}
    theme_ids = {value["id"] for value in state["themes"].values()}
    docs = report_ids | theme_ids | set(GENERATIONS.values()) | {state["overview"]["id"]}
    require(indexed(api, notebook, docs) == docs, "Native index is missing audit documents")
    require(indexed(api, notebook, report_ids, tags=True) == report_ids, "Native index is missing report tags")

    report_view = state["databases"]["Reports"]
    expected_items = {row["item"] for row in state["reports"].values()}
    items = []
    for page in range(1, (len(expected_items) + 99) // 100 + 1):
        rendered = api.render(report_view["id"], report_view["block"], report_view["views"]["All reports"],
                              size=100, page=page)
        require(rendered["view"]["rowCount"] == len(expected_items), "Live report count differs")
        items.extend(row["id"] for row in rendered["view"]["rows"])
    require(len(items) == len(expected_items) and set(items) == expected_items, "Live report row IDs differ")
    theme_view = state["databases"]["Themes"]
    themes = api.render(theme_view["id"], theme_view["block"], size=1)
    require(themes["view"]["rowCount"] == len(theme_ids), "Live theme count differs")
    for key in ("gen-one/apt-Ada", "gen-one/apt-Prometheus", "gen-two/apt-Factor"):
        block = state["themes"][key]["database_" + report_view["id"]]
        view = api.render(report_view["id"], block, report_view["views"]["All reports"], size=50)
        retained = {r["item"] for k, r in state["reports"].items() if k.startswith(key + "/")}
        require({row["id"] for row in view["view"]["rows"]} == retained, f"View context differs for {key}")

    search = api.call("/api/search/fullTextSearchBlock", {
        "query": "recorded contrast", "paths": [notebook], "page": 1, "method": 0
    })
    require(search["matchedBlockCount"] > 0, "Live full-text search returned no matches")

    asset_root = WORKBOOK / "data/assets"
    asset = min((p for p in asset_root.rglob("*") if p.is_file()), key=lambda p: p.stat().st_size)
    relative = asset.relative_to(asset_root).as_posix()
    with urlopen(api.base + "/assets/" + quote(relative), timeout=30) as response:
        fetched = hashlib.sha256(response.read()).digest()
    require(fetched == hashlib.sha256(asset.read_bytes()).digest(), "Live asset bytes differ")

    documents = list((ORIGINAL / "data").rglob("*.sy"))
    require(all((WORKBOOK / path.relative_to(ORIGINAL)).read_bytes() == path.read_bytes() for path in documents),
            "A copied document changed during activation")
    views = list((ORIGINAL / "data/storage/av").glob("*.json"))
    require(all((WORKBOOK / path.relative_to(ORIGINAL)).read_bytes() == path.read_bytes() for path in views),
            "A copied view or annotation changed during activation")

    evidence = {"status": "verified", "workspace": str(WORKBOOK), "kernel": config["system"]["kernelVersion"],
                "notebooks": len(actual), "preserved_document_bytes": len(documents),
                "preserved_view_bytes": len(views), "indexed_audit_documents": len(docs),
                "indexed_report_tags": len(report_ids), "live_reports": len(items), "live_themes": len(theme_ids),
                "theme_contexts_verified": 3, "search_matches": search["matchedBlockCount"],
                "served_asset_verified": True}
    result = json.dumps(evidence, indent=2) + "\n"
    Path(__file__).with_name("siyuan-live.json").write_text(result, encoding="utf-8")
    print(result, end="")


if __name__ == "__main__":
    main()
