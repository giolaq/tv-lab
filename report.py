"""Portable, offline results without active content or remote requests."""

from html import escape
import json


def save(folder, report):
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    result = "Passed" if report["passed"] else "Failed"
    color = "#8eeac2" if report["passed"] else "#ffa787"
    fields = [
        ("Target", report["target"]),
        ("Package", report["package"]),
        ("Smoke test", report.get("smoke", "Incomplete")),
        ("Cleanup", report["cleanup"]),
    ]
    for key in ("region", "stack"):
        if key in report:
            fields.append((key.title(), report[key]))
    summary = report.get("agent", {}).get("summary", "")
    details = "".join(
        f"<div><dt>{key}</dt><dd>{escape(str(value))}</dd></div>"
        for key, value in fields
    )
    frames = []

    def add(name, label):
        if (folder / name).is_file():
            frames.append(
                f'<figure><a href="{name}"><img src="{name}" alt="{escape(label)}"></a>'
                f"<figcaption>{escape(label)}</figcaption></figure>"
            )

    for name, label in (
        ("home.jpg", "Before launch"),
        ("startup.jpg", "Startup"),
        ("stable.jpg", "After 30 seconds"),
    ):
        add(name, label)
    trace = folder / "actions.jsonl"
    if trace.exists():
        actions = []
        for row in trace.read_text().splitlines():
            try:
                item = json.loads(row)
                if item["tool"] == "frame":
                    if (
                        item["file"].startswith("agent-")
                        and item["file"][6:-4].isdigit()
                        and item["file"].endswith(".jpg")
                    ):
                        add(
                            item["file"],
                            "Agent · " + (" → ".join(actions) or "Screenshot"),
                        )
                    actions = []
                elif item["tool"] in ("launch", "key"):
                    actions.append(item["argument"])
            except (ValueError, KeyError, TypeError):
                continue
    add("after-agent.jpg", "After agent")
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'">
<title>TV Lab · {result}</title>
<style>
body{{margin:5% auto;width:min(90%,1140px);font:16px/1.55 system-ui;color:#ebeff5;background:#101318;overflow-wrap:anywhere}}
strong{{color:{color};letter-spacing:.09em}}h1{{font-size:clamp(24px,4vw,42px);margin:10px 0}}
dl,section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,325px),1fr));gap:18px}}
dl{{padding:22px;background:#1c222a;border-radius:14px}}dt{{font-size:13px;color:#abb9ca}}dd,figure{{margin:0}}
img{{border-radius:10px;width:100%}}figcaption{{color:#b7c3d4}}pre{{white-space:pre-wrap;color:#ffa787}}
</style><strong>TV LAB &nbsp; / &nbsp; {result.upper()}</strong><h1>{escape(report["component"])}</h1>
<dl>{details}</dl><p>{escape(summary)}</p><pre>{escape(report.get("error", ""))}</pre>
<section>{"".join(frames)}</section></html>"""
    (folder / "index.html").write_text(page)
