"""Offline checks. Run with Python 3.11 or later, without ComfyUI or a Snap login."""
import ast
import json
import re
import sys
import tomllib
from pathlib import Path
from urllib.parse import unquote

root = Path(__file__).resolve().parents[1]
config = tomllib.loads((root / "pyproject.toml").read_text())
assert set(config["project"]["dependencies"]) == set((root / "requirements.txt").read_text().splitlines())
if "--registry" in sys.argv:
    if not config["tool"]["comfy"]["PublisherId"].strip():
        sys.exit("Registry check stopped. Set your confirmed PublisherId in pyproject.toml first.")
    assert config["project"]["urls"]["Repository"].startswith("https://github.com/")
for p in root.rglob("*.py"):
    if ".venv" not in p.parts:
        ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
for doc in [root / "README.md", *(root / "docs").glob("*.md")]:
    for url in re.findall(r'\]\(([^)]+)\)', doc.read_text(encoding="utf-8")):
        if not url.startswith(("https://", "#")):
            assert (doc.parent / unquote(url)).exists(), url
flows = sorted((root / "example_workflows").glob("*.json"))
assert len(flows) >= 4
for path in flows:
    raw = path.read_text(encoding="utf-8")
    assert not re.search(r'/Users/|/home/|/private/|/tmp/|[A-Z]:\\\\|https?://|\[temp\]|conversation_id|checkpoint_id', raw), path
    flow = json.loads(raw)
    nodes = {n["id"]: n for n in flow["nodes"]}
    assert len(nodes) == len(flow["nodes"])
    for link, src, slot, target, port, kind in flow["links"]:
        assert link in nodes[src]["outputs"][slot]["links"]
        assert nodes[target]["inputs"][port]["link"] == link
    for node in nodes.values():
        name = node["type"]
        values = node.get("widgets_values", [])
        named = node.get("widgets_values_named", {})
        if name == "EasyLensSend":
            assert values[1] is False and named.get("send", False) is False
        if name == "EasyLensEffectTrain":
            assert values[0] is False and named.get("approve_training", False) is False
        if name == "EasyLensBuild":
            assert values[1].startswith("man-") and values[2] is True
        if name == "LoadImage":
            assert (root / "examples" / "input" / values[0]).is_file()
    print("OK", path.name)
print("Offline checks passed.")
