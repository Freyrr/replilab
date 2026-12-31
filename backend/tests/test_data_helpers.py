from pathlib import Path
from uuid import uuid4

import pytest

from app.core.json_schema import infer_schema, merge_schemas
from app.core.redaction import redact_html, redact_json, redact_text
from app.domain.analysis.snapshot import resource_of
from app.services.artifacts import ArtifactStore
from app.services.crawler.urls import (
    has_action_token,
    is_card,
    is_destructive,
    normalize_url,
    path_template,
    record_id,
)
from app.services.passwords import hash_password, verify_password
from app.services.secrets import SecretBox


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("/a#x", "https://example.test/a"),
        ("?b=2&a=1&utm_source=z", "https://example.test/?a=1&b=2"),
        ("/a?token=s3cr3t&page=2", "https://example.test/a?page=2"),
        ("HTTPS://EXAMPLE.test:443", "https://example.test/"),
        ("mailto:x@example.test", None),
        ("javascript:alert(1)", None),
    ],
)
def test_normalize_url(url: str, expected: str | None) -> None:
    assert normalize_url(url, "https://example.test/") == expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/logout", True),
        ("/orders/3/delete", True),
        ("/x?action=remove", True),
        ("/utente/esci", True),
        ("/deleted-scenes", False),
        ("/orders/3", False),
    ],
)
def test_destructive_links(path: str, expected: bool) -> None:
    assert is_destructive(f"https://example.test{path}") is expected


def test_path_template() -> None:
    base = "https://example.test"
    assert path_template(f"{base}/orders/12/items/{uuid4()}") == "/orders/{id}/items/{id}"
    assert path_template(f"{base}/orders/new") == "/orders/new"
    assert path_template(f"{base}/orders/SAL-ORD-2026-00005") == "/orders/{id}"
    assert path_template(f"{base}/item/SKU004") == "/item/{id}"
    assert path_template(f"{base}/app/customer/Ditta%20Rossi%20Srl") == "/app/customer/{id}"
    assert path_template(f"{base}/Chi%20siamo") == "/Chi%20siamo"
    assert path_template(f"{base}/news/covid-19") == "/news/covid-19"
    assert path_template(base) == "/"
    assert path_template(f"{base}/#/orders/12?tab=1") == "/#/orders/{id}"


@pytest.mark.parametrize(
    ("path", "template", "resource"),
    [
        ("/orders/card.php?id=3&saved=1", "/orders/card.php?id={id}", "orders"),
        ("/societe/card.php?socid=7", "/societe/card.php?socid={id}", "societe"),
        ("/orders/list.php", "/orders/list.php", "orders"),
        # Il cliente qui è un filtro dell'elenco, non il record mostrato.
        ("/orders/list.php?socid=7", "/orders/list.php", "orders"),
        ("/orders/card.php?action=create", "/orders/card.php?action=create", "orders"),
        ("/orders/card.php?id=3&action=edit", "/orders/card.php?id={id}&action=edit", "orders"),
        ("/view_invoice.php?id=3", "/view_invoice.php?id={id}", "invoice"),
        ("/invoice.aspx?ID=3", "/invoice.aspx?ID={id}", "invoice"),
        ("/orders?sort=name&page=2", "/orders", "orders"),
        ("/orders?action=nome", "/orders", "orders"),
        ("/orders?id=nuovo", "/orders", "orders"),
    ],
)
def test_records_told_apart_by_a_parameter(path: str, template: str, resource: str) -> None:
    found = path_template(f"https://example.test{path}")
    assert (found, resource_of(found)) == (template, resource)
    assert is_card(found) == found.endswith("{id}")


def test_links_with_an_anti_forgery_token_have_effects() -> None:
    assert has_action_token("/orders/card.php?action=modif&token=3f&id=1")
    assert has_action_token("/a?_csrf_token=x")
    assert not has_action_token("/orders/card.php?id=1&tokens=3")
    assert record_id("https://example.test/orders/card.php?saved=1&id=31") == "31"
    assert record_id("https://example.test/orders/31") == "31"


def test_client_routes_are_pages_and_anchors_are_not() -> None:
    base = "https://example.test/"
    assert normalize_url(f"{base}#/orders/1") == f"{base}#/orders/1"
    assert normalize_url(f"{base}#!/orders") == f"{base}#!/orders"
    assert normalize_url(f"{base}#capitolo-2") == base
    assert normalize_url(f"{base}#/x?access_token=abc&b=1") == f"{base}#/x?b=1"
    assert normalize_url(f"{base}#access_token=abc") == base
    assert is_destructive(f"{base}#/logout")


def test_merge_keeps_only_what_was_always_present() -> None:
    schema = infer_schema([{"id": 1, "note": None}, {"id": 2.5, "tag": "a"}])
    assert schema["items"]["required"] == ["id"]
    assert schema["items"]["properties"]["id"]["type"] == "number"
    assert merge_schemas(infer_schema(None), infer_schema("a"))["type"] == ["null", "string"]


def test_redaction_of_captured_data() -> None:
    data = redact_json({"id": 7, "password": "x", "nested": [{"note": "scrivi a a.b@c.test"}]})
    assert data["id"] == 7
    assert "a.b@c.test" not in str(data)
    assert data["password"] != "x"


def test_personal_data_used_as_a_field_name() -> None:
    body = {"user_info": {"a.b@c.test": {"name": "A"}, "d.e@c.test": {"name": "B", "zone": "x"}}}
    schema = infer_schema(body)
    assert "c.test" not in str(redact_json(body)) + str(schema)
    (known,) = schema["properties"]["user_info"]["properties"].values()
    assert known["required"] == ["name"]
    assert "4111 1111 1111 1111" not in redact_text("carta 4111 1111 1111 1111")
    html = redact_html('<input type="hidden" name="csrf" value="abc"><input value="ok">')
    assert "abc" not in html
    assert 'value="ok"' in html


def test_artifacts_stay_inside_their_folder(tmp_path: Path) -> None:
    store, project = ArtifactStore(tmp_path / "a"), uuid4()
    (tmp_path / "outside.txt").write_text("x")
    uri, digest = store.save(project, b"dati", "txt")
    assert store.save(project, b"dati", "txt") == (uri, digest)
    assert store.read(uri) == b"dati"
    with pytest.raises(FileNotFoundError):
        store.path("../outside.txt")
    store.delete_project(project)
    with pytest.raises(FileNotFoundError):
        store.read(uri)


def test_secret_box_shares_one_key(tmp_path: Path) -> None:
    first, second = SecretBox(tmp_path / "k"), SecretBox(tmp_path / "k")
    sealed = first.seal({"password": "s3cr3t"})
    assert b"s3cr3t" not in sealed
    assert second.open(sealed) == {"password": "s3cr3t"}


def test_password_hashing_uses_a_salt_and_constant_time_comparison() -> None:
    first, second = hash_password("una password lunga"), hash_password("una password lunga")
    assert first != second
    assert verify_password("una password lunga", first)
    assert verify_password("una password lunga", second)
    assert not verify_password("altra password lunga", first)
    assert not verify_password("una password lunga", "malformato")
