"""Dalla discovery al Blueprint, con revisione umana, sull'app demo reale."""

import hashlib
import io
import json
import re
import zipfile
from typing import Any

import pytest
import yaml
from rdflib import Graph

from tests.lab import API, Lab

pytestmark = pytest.mark.browser


async def test_discovery_to_reviewed_blueprint(lab: Lab) -> None:
    base = f"/projects/{lab.project}"
    lab.enable_writes()
    run_id = lab.start("admin")
    await lab.work()
    await lab.login(run_id, "admin")
    lab.post(
        f"/actions/{lab.action('Crea')['id']}/approve",
        {"values": {"customer_id": "2", "description": "Una panca"}},
    )
    await lab.work()
    lab.post(f"/actions/{lab.action('Passa a confirmed')['id']}/approve", {"values": {}})
    await lab.work()

    entities = {e["name"]: e for e in lab.get(f"{base}/entities")}
    assert set(entities) == {"Order", "Customer"}
    (workflow,) = lab.get(f"{base}/workflows")
    transitions = {
        (t["source"], t["target"]): t["status"] for t in workflow["attributes"]["transitions"]
    }
    assert transitions[("draft", "confirmed")] == "observed"
    assert transitions[("confirmed", "shipped")] == "inferred"
    assert transitions[(None, "draft")] == "observed"
    assert lab.client.get(f"{API}/workflows/{workflow['id']}/diagram.bpmn").status_code == 200

    # Revisione: una rinomina, un rifiuto e una versione superata.
    review = {"finding_id": entities["Order"]["id"], "version": entities["Order"]["version"]}
    verified = lab.post("/reviews", {**review, "decision": "verified", "name": "Ordine"})
    assert (verified["status"], verified["name"]) == ("verified", "Ordine")
    lab.post("/reviews", {**review, "decision": "rejected"}, (409,))
    feature = next(f for f in lab.get(f"{base}/features") if f["key"] == "view:/about")
    rejected = {"finding_id": feature["id"], "version": feature["version"], "decision": "rejected"}
    lab.post("/reviews", rejected)

    # Una nuova analisi non annulla le decisioni prese.
    other = next(a for a in lab.get(f"{base}/actions") if a["label"] == "Passa a shipped")
    lab.post(f"/actions/{other['id']}/approve", {"values": {}})
    await lab.work()
    kept = {f["key"]: f for f in lab.get(f"{base}/findings")}
    assert kept["entity:Order"]["name"] == "Ordine"
    assert kept["entity:Order"]["status"] == "verified"
    assert kept["view:/about"]["status"] == "rejected"

    blueprint = lab.post(f"{base}/blueprints")
    assert blueprint["valid"], blueprint["problems"]
    content = lab.client.get(f"{API}/blueprints/{blueprint['id']}/export").content
    archive = zipfile.ZipFile(io.BytesIO(content))

    def read(path: str) -> bytes:
        return archive.read(f"reconstruction-blueprint/{path}")

    def data(path: str) -> Any:
        return json.loads(read(path))["data"]

    manifest = json.loads(read("manifest.json"))
    for path, digest in manifest["files"].items():
        assert hashlib.sha256(read(path)).hexdigest() == digest
    assert manifest["software"]["crawl4ai"]
    known = {item["id"] for item in data("evidence/evidence-index.json")}
    for name in ("features", "business-rules", "permissions"):
        for finding in data(f"functional/{name}.json"):
            assert finding["evidence"] or finding["status"] == "hypothesis"
            assert set(finding["evidence"]) <= known
    assert "view:/about" not in {f["key"] for f in data("functional/features.json")}
    assert "/api/orders" in yaml.safe_load(read("api/openapi.yaml"))["paths"]
    for name in ("domain", "application", "shapes"):
        assert len(Graph().parse(data=read(f"ontology/{name}.ttl"), format="turtle"))
    # Lo schema proposto deve essere SQL valido per PostgreSQL.
    with lab.engine.connect() as connection, connection.begin() as transaction:
        connection.exec_driver_sql("CREATE SCHEMA proposta; SET LOCAL search_path TO proposta")
        connection.exec_driver_sql(read("data-model/proposed-schema.sql").decode())
        transaction.rollback()
    assert data("reconstruction/tasks.json")
    assert data("discovery/coverage.json")["workflow_coverage"]["value"] >= 3
    text = content + b"".join(archive.read(name) for name in archive.namelist())
    assert b"demo-admin" not in text
    assert b"uno@example.test" not in text
    assert lab.post(f"{base}/blueprints")["number"] == 2

    # In inglese: stessi dati salvati, testi tradotti in uscita e contenuti del sito intatti.
    lab.client.cookies.set("replilab_lang", "en")
    english = {f["key"]: f for f in lab.get(f"{base}/findings")}
    assert english.keys() == kept.keys()
    view = english["view:/orders/{id}"]
    assert (kept[view["key"]]["name"], view["name"]) == ("Dettaglio di orders", "Details of orders")
    assert english["entity:Order"]["name"] == "Ordine"
    diagram = lab.client.get(f"{API}/workflows/{workflow['id']}/diagram.bpmn").text
    assert "Life cycle of Order" in diagram
    rule = next(f for f in english.values() if f["key"].endswith(":description:required"))
    assert "is required" in rule["name"]
    # Confermare senza correggere non deve salvare la traduzione al posto dell'originale.
    review = {key: view[key] for key in ("version", "name", "description")}
    lab.post("/reviews", {**review, "finding_id": view["id"], "decision": "verified"})
    assert lab.get(f"{base}/reviews")[0]["changes"] == {}
    exported = lab.post(f"{base}/blueprints")
    assert exported["valid"], exported["problems"]
    content = lab.client.get(f"{API}/blueprints/{exported['id']}/export").content
    archive = zipfile.ZipFile(io.BytesIO(content))
    italian = re.compile(
        r"\b(non|della|dell|dello|sono|azione|pagina|accesso|osservat[ao]|dedotto|ipotesi|nessun[ao]"
        r"|evidenze|quando|allora|dato|preme|compila|obbligatorio|elenco|funzionalità|entità)\b",
        re.IGNORECASE,
    )
    folder = "reconstruction-blueprint/"
    checked = [n for n in archive.namelist() if n.endswith((".md", ".sql", ".mmd", "tasks.json"))]
    checked += [n for n in archive.namelist() if n.startswith(f"{folder}validation/")]
    assert len(checked) > 20
    left = [
        (name.removeprefix(folder), line)
        for name in checked
        for line in read_text(archive, name).splitlines()
        if italian.search(line)
    ]
    assert left == []
    lab.client.cookies.delete("replilab_lang")
    assert {f["key"]: f["name"] for f in lab.get(f"{base}/findings")} == {
        key: finding["name"] for key, finding in kept.items()
    }


def read_text(archive: zipfile.ZipFile, name: str) -> str:
    return archive.read(name).decode()
