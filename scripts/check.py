"""Costruisce e avvia lo stack, poi esegue tutti i controlli in parallelo.

Richiede solo Docker e Python: `python scripts/check.py`.
"""

import json
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
RUN = ["docker", "compose", "--profile", "test", "run", "--rm", "--no-deps", "-T"]
BACKEND = [*RUN, "backend-tests"]
PYTEST = ["pytest", "-p", "no:cacheprovider"]
DISCOVERY = ["tests/test_discovery.py"]
ADAPTER = [
    f"tests/test_{name}.py"
    for name in (
        "crawl4ai_adapter", "blueprint", "reconstruction", "write_channels", "spa",
        "related_origins",
    )
]
# Tutti gli altri test con il browser: un file nuovo entra da solo.
SITES = [
    name
    for path in sorted((ROOT / "backend/tests").glob("test_*.py"))
    if "mark.browser" in path.read_text(encoding="utf-8")
    and (name := f"tests/{path.name}") not in DISCOVERY + ADAPTER
]
LABS = ["lab", "lab-adapter", "lab-sites", "rebuild"]

CHECKS = {
    "backend: immagine API": [*RUN, "backend", "python", "-c", "import app.main"],
    "backend: lint e tipi": [
        *BACKEND, "sh", "-c", "ruff check . && ruff format --check . && mypy",
    ],
    "backend: unit": [*BACKEND, *PYTEST, "-m", "not integration and not browser"],
    "backend: PostgreSQL": [*BACKEND, *PYTEST, "-m", "integration"],
    # Ogni gruppo ha la sua app demo, perché i test ne azzerano i dati.
    "backend: discovery": [*BACKEND, *PYTEST, "-m", "browser", *DISCOVERY],
    "backend: Crawl4AI e Blueprint": [
        *RUN, "-e", "REPLILAB_DEMO_URL=http://lab-adapter:8000", "backend-tests",
        *PYTEST, "-m", "browser", *ADAPTER,
    ],
    "backend: siti di prova": [
        *RUN, "-e", "REPLILAB_DEMO_URL=http://lab-sites:8000", "backend-tests",
        *PYTEST, "-m", "browser", *SITES,
    ],
    "app demo": [*RUN, "demo-tests"],
    "frontend": [*RUN, "frontend-tests"],
    "validazione reale: unit": [sys.executable, "scripts/test_validate_realworld.py"],
}


def execute(command: list[str]) -> tuple[bool, str]:
    try:
        done = subprocess.run(
            command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", timeout=1500,
        )
    except subprocess.TimeoutExpired as error:
        return False, f"Tempo scaduto dopo {error.timeout} s"
    return done.returncode == 0, done.stdout


def smoke() -> tuple[bool, str]:
    def get(url: str) -> str:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.read().decode()

    try:
        ready = json.loads(get("http://127.0.0.1:5173/api/v1/health/ready"))
        assert ready["status"] == "ok", ready
        assert "<title>Replilab</title>" in get("http://127.0.0.1:5173/")
        assert "Demo Shop" in get("http://127.0.0.1:8100/")
    except (OSError, ValueError, KeyError, AssertionError) as error:
        return False, repr(error)
    return True, "dashboard, API tramite proxy, database e app demo rispondono"


def timed(name: str, command: list[str] | None) -> bool:
    start = time.monotonic()
    ok, output = execute(command) if command else smoke()
    label = "PASS" if ok else "FAIL"
    print(f"\n=== {label} {name} ({time.monotonic() - start:.0f} s)\n{output.strip()}", flush=True)
    return ok


def main() -> int:
    compose = ["docker", "compose"]
    for step in (
        [*compose, "--profile", "test", "build", "--quiet"],
        [*compose, "up", "--detach", "--wait", "--wait-timeout", "120"],
        [*compose, "--profile", "test", "up", "--detach", "--wait", *LABS],
    ):
        if subprocess.run(step, cwd=ROOT).returncode:
            print(f"FAIL {' '.join(step)}")
            return 1
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(timed, [*CHECKS, "smoke"], [*CHECKS.values(), None]))
    finally:
        subprocess.run([*compose, "--profile", "test", "stop", *LABS], cwd=ROOT)
    print(f"\n{sum(results)}/{len(results)} controlli superati")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
