"""Query public advisories for installed-platform entries in the locked Python list."""

import json
from pathlib import Path

import httpx
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]


def main():
    pins = []
    for line in (
        (ROOT / "backend/requirements.lock").read_text(encoding="utf-8").splitlines()
    ):
        if not line or line.startswith("#"):
            continue
        pin = Requirement(line)
        if not pin.marker or pin.marker.evaluate():
            version = next(iter(pin.specifier)).version
            pins.append((pin.name, version))
    queries = [
        {"package": {"name": package, "ecosystem": "PyPI"}, "version": version}
        for package, version in pins
    ]
    response = httpx.post(
        "https://api.osv.dev/v1/querybatch", json={"queries": queries}, timeout=25
    )
    response.raise_for_status()
    result = response.json()["results"]
    findings = {
        f"{name}=={version}": [item["id"] for item in row["vulns"]]
        for (name, version), row in zip(pins, result, strict=True)
        if row.get("vulns")
    }
    data = {
        "python_pins": len(pins),
        "findings": findings,
        "pagination_pending": any(row.get("next_page_token") for row in result),
    }
    path = ROOT / "evaluation/results/dependency-scan-final.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(json.dumps(data))


if __name__ == "__main__":
    main()
