"""One recovery drill: build a temporary copy, test it, delete it, write a report.

Usage:  python -m drill.run --image ghcr.io/<you>/rebuildproof:latest
"""
import argparse
import json
import subprocess
import time
import uuid
from pathlib import Path

import httpx

from drill.smoke import run_checks

ROOT = Path(__file__).resolve().parent.parent
INFRA = ROOT / "infra"


def terraform(*args: str, capture: bool = False) -> str:
    result = subprocess.run(["terraform", f"-chdir={INFRA}", *args], check=True, text=True, capture_output=capture)
    return result.stdout or ""


def wait_until_up(url: str, timeout: int = 300) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if httpx.get(f"{url}/health", timeout=10).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(10)
    raise TimeoutError(f"{url} did not become healthy in {timeout}s")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    image = parser.parse_args().image

    run_id = uuid.uuid4().hex[:6]
    state = f"-state=drill-{run_id}.tfstate"
    variables = [f"-var=image={image}", f"-var=env=drill{run_id}"]
    report = {"run_id": run_id, "passed": False, "checks": {}, "error": None, "cleaned_up": False}
    started = time.time()

    terraform("init", "-input=false")
    try:
        terraform("apply", "-auto-approve", "-input=false", state, *variables)
        url = terraform("output", state, "-raw", "app_url", capture=True).strip()
        wait_until_up(url)
        with httpx.Client(base_url=url, timeout=30) as client:
            report["checks"] = run_checks(client)
        report["passed"] = all(report["checks"].values())
        report["recovery_seconds"] = round(time.time() - started)
    except Exception as exc:
        report["error"] = str(exc)
    finally:
        try:
            terraform("destroy", "-auto-approve", "-input=false", state, *variables)
            report["cleaned_up"] = True
        except Exception as exc:
            report["error"] = f"{report['error'] or ''} CLEANUP FAILED, delete rg-rebuildproof-drill{run_id}: {exc}"
        out = ROOT / "reports"
        out.mkdir(exist_ok=True)
        (out / f"{run_id}.json").write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2))
    return 0 if report["passed"] and report["cleaned_up"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
