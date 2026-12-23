"""Run a healthy drill plus every damage case, then write reports/dashboard.html.

    python -m drill.suite
"""
import html
import json
from datetime import datetime

from drill.local import DAMAGE, ROOT, drill


def judge(damage: str | None, report: dict) -> bool:
    """Healthy must pass. Damaged must fail for the expected reason, not by accident."""
    if not report["cleaned_up"]:
        return False
    if damage is None:
        return report["passed"]
    return not report["passed"] and any(DAMAGE[damage][1] in p for p in report["problems"])


def dashboard(results: list[dict]) -> str:
    rows = ""
    for r in results:
        found = r["problems"][0].strip().splitlines()[-1] if r["problems"] else "no problems"
        looked_fine = bool(r["checks"]) and all(r["checks"].values())
        cells = [
            r["damage"] or "healthy backup",
            "yes" if looked_fine else "no / not reached",
            found[:120],
            f"{r['recovery_seconds']} s" if "recovery_seconds" in r else "-",
        ]
        mark = '<td class="ok">correct</td>' if r["correct"] else '<td class="bad">WRONG</td>'
        rows += "<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in cells) + mark + "</tr>\n"
    correct = sum(r["correct"] for r in results)
    return f"""<!doctype html><meta charset="utf-8"><title>RebuildProof results</title>
<style>body{{font-family:sans-serif;margin:2rem}}table{{border-collapse:collapse}}
td,th{{border:1px solid #bbb;padding:.4rem .7rem;text-align:left}}.ok{{color:#060}}.bad{{color:#b00;font-weight:bold}}</style>
<h1>RebuildProof recovery drills</h1>
<p>{correct} of {len(results)} drills judged correctly. Run on {datetime.now():%d %b %Y %H:%M}.</p>
<table><tr><th>Case</th><th>Basic app checks passed?</th><th>Drill found</th><th>Recovery time</th><th>Verdict</th></tr>
{rows}</table>"""


def main() -> int:
    results = []
    for damage in [None, *DAMAGE]:
        print(f"\n=== {damage or 'healthy backup'} ===")
        report = drill(damage)
        report["correct"] = judge(damage, report)
        results.append(report)
    out = ROOT / "reports"
    (out / "suite.json").write_text(json.dumps(results, indent=2))
    (out / "dashboard.html").write_text(dashboard(results), encoding="utf-8")
    print(f"\n{sum(r['correct'] for r in results)}/{len(results)} correct. Open {out / 'dashboard.html'}")
    return 0 if all(r["correct"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
