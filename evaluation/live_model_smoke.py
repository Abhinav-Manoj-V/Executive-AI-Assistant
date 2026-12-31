"""Record an actual zero-fee model draft through the running demo API."""

import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main():
    account = json.loads(
        (ROOT / ".local/demo-workspace/account.json").read_text(encoding="utf-8")
    )
    prompt = (
        "Draft an email to demo@example.test thanking them for the synthetic quote."
    )
    with httpx.Client(
        base_url="http://127.0.0.1:8000",
        headers={"Origin": "http://127.0.0.1:3000"},
        timeout=180,
        trust_env=False,
    ) as client:
        assert client.post("/api/v1/auth/login", json=account).status_code == 204
        thread = (
            client.post("/api/v1/assistant/conversations")
            .raise_for_status()
            .json()["id"]
        )
        before = (
            client.get("/api/v1/assistant/usage").raise_for_status().json()["providers"]
        )
        prior = next(
            (row["requests"] for row in before if row["provider"] == "ollama"), 0
        )
        t0 = perf_counter()
        response = client.post(
            f"/api/v1/assistant/conversations/{thread}/messages",
            json={"content": prompt, "provider": "mock", "request_id": str(uuid4())},
        )
        response.raise_for_status()
        result = response.json()
        checks = (
            client.get("/api/v1/assistant/usage").raise_for_status().json()["providers"]
        )
        actual = next((row for row in checks if row["provider"] == "ollama"), {})
        pending = any(
            item["status"] == "pending" and item["action"] == "send_email"
            for item in result["approvals"]
        )
        independent = actual.get("requests", 0) > prior
        output = {
            "mode": "local Ollama with mock productivity proposal",
            "success": bool(pending and independent),
            "pending_for_review": pending,
            "local_requests": actual.get("requests", 0) - prior,
            "workspace_usage": actual,
            "result_kind": result["messages"][-1]["kind"],
            "ms": round((perf_counter() - t0) * 1000, 2),
        }
        (ROOT / "evaluation/results/ollama-app-smoke.json").write_text(
            json.dumps(output, indent=2), encoding="utf-8"
        )
        print("Local model smoke:", output["success"])
        if not output["success"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
