"""Validate editable local SVG designs for post-submission feedback and optionally render previews.

Screenshots in previews/ are design previews, never evidence that the application ran.
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import threading
import xml.etree.ElementTree as ET
from uuid import uuid4

DESIGN = Path(__file__).resolve().parent
ROOT = DESIGN.parents[2]


def find_agent_browser() -> Path | None:
    candidates = [
        ROOT / "frontend/node_modules/agent-browser/bin/agent-browser.js",
        ROOT.parent.parent / "frontend/node_modules/agent-browser/bin/agent-browser.js",
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()

    manifest = json.loads((DESIGN / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["screens"]) == 5, "Expected 5 screens in manifest.json"
    for item in manifest["screens"]:
        svg_path = DESIGN / item["file"]
        root = ET.parse(svg_path).getroot()
        ns = {"s": "http://www.w3.org/2000/svg"}
        assert not root.findall(".//s:image", ns), item["file"]
        assert not root.findall(".//s:script", ns), item["file"]
        assert len(root.findall(".//s:text", ns)) == item["textLayers"], item["file"]

    if not args.render:
        total = sum(x["textLayers"] for x in manifest["screens"])
        print(f"5 SVGs valid; {total} text layers; no raster images or embedded scripts.")
        return

    browser = find_agent_browser()
    if browser is None:
        raise FileNotFoundError("agent-browser not found in frontend/node_modules")

    previews = DESIGN / "previews"
    previews.mkdir(exist_ok=True)

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(DESIGN)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    session = "feedback-design-" + uuid4().hex[:8]

    def call(*operands):
        value = subprocess.run(
            ["node", str(browser), "--session", session, "--json", *operands],
            capture_output=True,
            encoding="utf-8",
            timeout=60,
        )
        result = json.loads(value.stdout)
        if value.returncode or not result.get("success"):
            raise AssertionError(result.get("error") or value.stderr)
        return result.get("data", {})

    checks = []
    try:
        for item in manifest["screens"]:
            call("set", "viewport", str(item["width"]), str(min(item["height"], 1100)))
            call("open", f"http://127.0.0.1:{server.server_port}/{item['file']}")
            call("snapshot", "-i")
            overflow = call(
                "eval",
                """(() => {
                  const svg = document.querySelector('svg');
                  const { width, height } = svg.viewBox.baseVal;
                  return [...svg.querySelectorAll('text')]
                    .map(t => ({ text: t.textContent, box: t.getBBox() }))
                    .filter(({ box: b }) => b.x < -1 || b.y < -1 || b.x + b.width > width + 1 || b.y + b.height > height + 1)
                    .map(x => x.text);
                })()""",
            )["result"]
            assert not overflow, (item["file"], overflow)
            call("screenshot", str(previews / item["file"].replace(".svg", ".png")), "--full")
            checks.append(
                {
                    "screen": item["file"],
                    "width": item["width"],
                    "height": item["height"],
                    "textWithinCanvas": True,
                }
            )
        (previews / "checks.json").write_text(
            json.dumps(checks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps({"rendered": len(checks), "textWithinCanvas": True}))
    finally:
        call("close")
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
