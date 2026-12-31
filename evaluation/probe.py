"""Measure HTTP and host resource observations after the demo is started."""

import csv
import ctypes
import json
import os
from pathlib import Path
from time import perf_counter, sleep

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "evaluation/results"


class Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
        (name, ctypes.c_ulonglong)
        for name in (
            "total",
            "available",
            "pagefile",
            "pagefile_free",
            "virtual",
            "virtual_free",
            "reserved",
        )
    ]


def cpu_ticks():
    values = [ctypes.c_ulonglong() for _ in range(3)]
    if not ctypes.windll.kernel32.GetSystemTimes(
        *(ctypes.byref(value) for value in values)
    ):
        raise OSError("GetSystemTimes")
    return [value.value for value in values]


def snapshot():
    mem = Memory()
    mem.length = ctypes.sizeof(mem)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
        raise OSError("GlobalMemoryStatusEx")
    return cpu_ticks(), mem.total, mem.available


def main():
    data = []
    before, total, avail = snapshot()
    with httpx.Client(timeout=15, trust_env=False) as client:
        for label, url in (
            ("Frontend login HTML", "http://127.0.0.1:3000/login"),
            ("FastAPI readiness", "http://127.0.0.1:8000/health/ready"),
        ):
            for sample in range(12):
                start = perf_counter()
                response = client.get(url)
                response.raise_for_status()
                data.append(
                    {
                        "operation": label,
                        "mode": "first" if sample == 0 else "warm",
                        "ms": round((perf_counter() - start) * 1000, 2),
                        "http_status": response.status_code,
                    }
                )
                sleep(0.1)
    after, _, avail_end = snapshot()
    idle, system, user = [end - start for start, end in zip(before, after, strict=True)]

    def size(path):
        return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())

    details = {
        "cpu_host_active_percent": round(100 * (1 - idle / max(system + user, 1)), 2),
        "ram_total_bytes": total,
        "ram_used_bytes_at_start": total - avail,
        "ram_used_bytes_at_end": total - avail_end,
        "windows_cpu_identifier": os.environ.get("PROCESSOR_IDENTIFIER"),
        "disk_whisper_bytes": size(ROOT / ".local/whisper"),
        "disk_minilm_bytes": size(ROOT / ".local/embeddings"),
        "disk_frontend_build_bytes": size(ROOT / "frontend/.next"),
    }
    (OUTPUT / "resources.json").write_text(
        json.dumps(details, indent=2), encoding="utf-8"
    )
    with (OUTPUT / "http-timing.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)


if __name__ == "__main__":
    main()
