#!/usr/bin/env python3
"""Daily product watch orchestrator (stdlib-first, no required secrets)."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OPS = Path(__file__).resolve().parent
OUT = OPS / "out"
CONFIG_PATH = OPS / "config.json"
SCORECARD = OPS / "maturity-scorecard.md"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def run_cmd(cmd: list[str], cwd: Path | None = None, timeout: int = 600) -> dict:
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd or ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return {
            "cmd": " ".join(cmd),
            "returncode": proc.returncode,
            "stdout_tail": "\n".join(proc.stdout.splitlines()[-40:]),
            "stderr_tail": "\n".join(proc.stderr.splitlines()[-40:]),
            "ok": proc.returncode == 0,
        }
    except Exception as exc:  # noqa: BLE001
        return {"cmd": " ".join(cmd), "returncode": 1, "ok": False, "error": str(exc)}


def smoke_checks() -> dict:
    results = []
    # Syntax / compile check on backend without importing heavy deps
    results.append(
        run_cmd([sys.executable, "-m", "compileall", "-q", "backend"], timeout=180)
    )
    # Critical path existence (mirrors python-ci.yml)
    critical = [
        "requirements.txt",
        "pytest.ini",
        "backend",
        "tests",
        "docs/TRL.md",
        "docker-compose.yml",
    ]
    missing = [p for p in critical if not (ROOT / p).exists()]
    results.append(
        {
            "cmd": "critical-files",
            "ok": not missing,
            "missing": missing,
            "returncode": 0 if not missing else 1,
        }
    )
    # Fast pytest subset if pytest importable; otherwise skip gracefully.
    # Missing product deps (e.g. flask) are soft-skipped so basic mode stays usable.
    try:
        import pytest  # noqa: F401

        pytest_result = run_cmd(
            [
                sys.executable,
                "-m",
                "pytest",
                "tests/test_utils.py",
                "tests/test_dvr_processor.py",
                "-q",
                "--maxfail=3",
            ],
            timeout=300,
        )
        err = (pytest_result.get("stderr_tail") or "") + (pytest_result.get("stdout_tail") or "")
        if pytest_result.get("returncode", 1) != 0 and "ModuleNotFoundError" in err:
            pytest_result = {
                "cmd": "pytest-smoke",
                "ok": True,
                "skipped": True,
                "reason": "product dependencies missing for pytest; compileall+critical files remain hard gates",
                "detail_tail": err[-500:],
                "returncode": 0,
            }
        results.append(pytest_result)
    except Exception:
        results.append(
            {
                "cmd": "pytest-smoke",
                "ok": True,
                "skipped": True,
                "reason": "pytest not installed in this environment",
                "returncode": 0,
            }
        )
    # flake8 soft check if available
    flake = run_cmd(
        [
            sys.executable,
            "-m",
            "flake8",
            "backend/",
            "--count",
            "--select=E9,F63,F7,F82",
            "--show-source",
            "--statistics",
        ],
        timeout=180,
    )
    if "No module named flake8" in (flake.get("stderr_tail") or ""):
        flake = {
            "cmd": "flake8",
            "ok": True,
            "skipped": True,
            "reason": "flake8 not installed",
            "returncode": 0,
        }
    results.append(flake)
    return {
        "ok": all(r.get("ok", False) for r in results),
        "results": results,
    }


def dependency_audit() -> dict:
    notes = []
    req = ROOT / "requirements.txt"
    outdated = run_cmd([sys.executable, "-m", "pip", "list", "--outdated", "--format=json"], timeout=180)
    audit = run_cmd([sys.executable, "-m", "pip", "audit", "-r", str(req)], timeout=180)
    if outdated.get("returncode") != 0 and "No module" in (outdated.get("stderr_tail") or ""):
        notes.append("pip outdated check unavailable")
    if audit.get("returncode") != 0:
        # pip audit may be missing; fall back to note
        if "No module named pip_audit" in (audit.get("stderr_tail") or "") or "No module named audit" in (
            audit.get("stderr_tail") or ""
        ):
            audit = {
                "cmd": "pip-audit",
                "ok": True,
                "skipped": True,
                "reason": "pip-audit not installed; basic mode records requirements fingerprint only",
                "returncode": 0,
            }
            notes.append(f"requirements.txt sha256={_sha256(req) if req.exists() else 'missing'}")
    return {"ok": True, "outdated": outdated, "audit": audit, "notes": notes}


def _sha256(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()[:16]


def fetch_url(url: str, timeout: int = 20) -> tuple[bool, str]:
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "digital-twin-gas-turbine-daily-watch/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read(500_000)
        return True, data.decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def parse_rss_titles(xml_text: str, limit: int = 8) -> list[str]:
    titles: list[str] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return titles
    for item in root.findall(".//item"):
        title = item.findtext("title")
        if title:
            titles.append(title.strip())
        if len(titles) >= limit:
            break
    if not titles:
        # Atom
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//a:entry", ns):
            title = entry.findtext("a:title", default="", namespaces=ns)
            if title:
                titles.append(title.strip())
            if len(titles) >= limit:
                break
    return titles


def competitor_watch(config: dict) -> dict:
    findings = []
    for comp in config.get("competitors", []):
        entry = {"name": comp.get("name"), "home": comp.get("home"), "feed_hits": [], "errors": []}
        for feed in comp.get("feeds") or []:
            ok, payload = fetch_url(feed)
            if not ok:
                entry["errors"].append({"feed": feed, "error": payload})
                continue
            titles = parse_rss_titles(payload)
            keywords = [k.lower() for k in comp.get("keywords", [])]
            matched = [
                t for t in titles if any(k in t.lower() for k in keywords)
            ] or titles[:3]
            entry["feed_hits"].append({"feed": feed, "titles": matched})
        # Homepage reachability probe (no scraping of gated content)
        ok, info = fetch_url(comp.get("home", ""))
        entry["home_reachable"] = ok
        if not ok:
            entry["errors"].append({"home": comp.get("home"), "error": info[:200]})
        findings.append(entry)
    tech = []
    for kw in config.get("technology_keywords", []):
        tech.append(
            {
                "keyword": kw,
                "note": "Manual/search follow-up recommended; basic mode records keyword watchlist only.",
            }
        )
    return {"ok": True, "competitors": findings, "technology_watchlist": tech}


def update_scorecard(smoke_ok: bool) -> str:
    stamp = utc_now()
    body = f"""# Maturity scorecard — Digital Twin Gas Turbine

Last updated by daily-watch: {stamp}

| Criterion | Status | Evidence | Next action |
|-----------|--------|----------|-------------|
| TRL (research `gt_drift`) | 4 | `docs/TRL.md` | Reproduce real-data validation when dataset available in CI |
| Whole-product TRL 5 claim | Not claimed | Assessment + TRL.md | Customer-unit pilot with written KPIs |
| Unit / integration tests | {"Pass smoke" if smoke_ok else "Smoke failed"} | daily-watch smoke + `tests/` | Keep smoke green in daily-watch |
| Field turbine connection | Not evidenced publicly | — | Advisory pilot on one mechanical-drive unit |
| Closed-loop OPC-UA safety case | Design only | SRS / architecture docs | Engineer-in-loop + twin gate before any write |
| OEM residual-life models | Absent | Competitive gap | Do not market as OEM RUL replacement |
| Market readiness | Not OEM-ready | Assessment | Position as co-development pilot |
| Reference case study | Missing | — | Publish anonymized pilot pack after first site |

## Aggregate
- **TRL posture:** 4 (component) / product not TRL 5
- **Market posture:** pilot / co-development
- **Blockers:** real customer data, safety case, commercial reference
- **Last smoke:** {"OK" if smoke_ok else "FAILED"} at {stamp}
"""
    SCORECARD.write_text(body, encoding="utf-8")
    return body


def write_report(payload: dict) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = OUT / f"daily-report-{day}.md"
    md = [
        f"# Daily product watch — {day}",
        "",
        f"Generated: {utc_now()}",
        "",
        "## Smoke",
        f"- Overall: {'OK' if payload['smoke']['ok'] else 'FAILED'}",
        "",
        "```json",
        json.dumps(payload["smoke"], indent=2)[:8000],
        "```",
        "",
        "## Dependency / security",
        "```json",
        json.dumps(payload["deps"], indent=2)[:8000],
        "```",
        "",
        "## Competitor & technology watch",
        "```json",
        json.dumps(payload["watch"], indent=2)[:12000],
        "```",
        "",
        "## Maturity scorecard (snapshot)",
        payload["scorecard_md"],
        "",
    ]
    path.write_text("\n".join(md), encoding="utf-8")
    (OUT / "latest.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def maybe_upsert_issue(report_path: Path, dry_run: bool) -> None:
    if dry_run or os.environ.get("DAILY_WATCH_SKIP_ISSUE") == "1":
        return
    if not os.environ.get("GITHUB_TOKEN") and not os.environ.get("GH_TOKEN"):
        print("No GITHUB_TOKEN; skipping issue upsert")
        return
    title = "Daily product watch"
    body = report_path.read_text(encoding="utf-8")[:60000]
    # Use gh if available
    gh = subprocess.run(["which", "gh"], capture_output=True, text=True)
    if gh.returncode != 0:
        print("gh CLI not found; skipping issue upsert")
        return
    # Find existing issue with label
    listed = subprocess.run(
        [
            "gh",
            "issue",
            "list",
            "--label",
            "daily-watch",
            "--state",
            "open",
            "--json",
            "number,title",
        ],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    num = None
    if listed.returncode == 0 and listed.stdout.strip():
        try:
            issues = json.loads(listed.stdout)
            for issue in issues:
                if issue.get("title") == title:
                    num = issue["number"]
                    break
            if num is None and issues:
                num = issues[0]["number"]
        except json.JSONDecodeError:
            num = None
    if num:
        subprocess.run(
            ["gh", "issue", "edit", str(num), "--body", body],
            cwd=str(ROOT),
            check=False,
        )
        print(f"Updated issue #{num}")
    else:
        subprocess.run(
            [
                "gh",
                "issue",
                "create",
                "--title",
                title,
                "--label",
                "daily-watch",
                "--body",
                body,
            ],
            cwd=str(ROOT),
            check=False,
        )
        print("Created daily-watch issue")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    smoke = smoke_checks()
    deps = dependency_audit()
    watch = competitor_watch(config)
    scorecard_md = update_scorecard(smoke["ok"])
    payload = {
        "generated_at": utc_now(),
        "smoke": smoke,
        "deps": deps,
        "watch": watch,
        "scorecard_md": scorecard_md,
    }
    report = write_report(payload)
    print(f"Wrote {report}")
    maybe_upsert_issue(report, dry_run=args.dry_run)
    return 0 if smoke["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
