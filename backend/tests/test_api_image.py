"""L'immagine dell'API non contiene il browser: importarlo per sbaglio ne impedisce l'avvio."""

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
BLOCKED = "import sys; sys.modules |= dict.fromkeys(['playwright', 'crawl4ai']); import app.main"


def test_api_starts_without_the_browser() -> None:
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", BLOCKED],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-800:]
