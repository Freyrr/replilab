import json
import logging
import sys

import pytest

from app.core.logging import JsonFormatter, redact


@pytest.mark.parametrize(
    "text",
    [
        "Authorization: Bearer s3cr3t",
        "Cookie: a=1; sid=s3cr3t",
        "password=s3cr3t",
        '{"access_token": "s3cr3t"}',
        "GET /x?api_key=s3cr3t&page=2",
        "postgresql://user:s3cr3t@db/name",
    ],
)
def test_redact_removes_secrets(text: str) -> None:
    assert "s3cr3t" not in redact(text)


def test_redact_keeps_ordinary_text() -> None:
    assert redact("GET /orders?page=2 200") == "GET /orders?page=2 200"


def test_formatter_redacts_extra_and_exceptions() -> None:
    try:
        raise RuntimeError("password=s3cr3t")
    except RuntimeError:
        record = logging.getLogger("t").makeRecord(
            "t",
            logging.ERROR,
            "f",
            1,
            "errore %s",
            ("db",),
            sys.exc_info(),
            extra={"headers": {"Cookie": "s3cr3t", "Accept": "*/*"}},
        )
    output = JsonFormatter().format(record)
    payload = json.loads(output)
    assert "s3cr3t" not in output
    assert payload["message"] == "errore db"
    assert payload["extra"]["headers"]["Accept"] == "*/*"
