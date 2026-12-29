from typing import Any

import pytest

from app.domain.analysis.functional import analyze_functional
from app.domain.analysis.lists import control_of
from app.domain.reconstruction.comparison import Comparator
from app.schemas.findings import FeatureAttributes
from tests.factories import ORIGIN, World, form


def lists(world: World) -> dict[str, tuple[list[str], str]]:
    return {
        f.key.removeprefix("list:"): (f.attributes.fields, f.status)
        for f in analyze_functional(world.snapshot()).findings
        if isinstance(f.attributes, FeatureAttributes) and f.attributes.category == "list"
    }


def links(*paths: str) -> list[dict[str, str]]:
    return [{"url": ORIGIN + path, "label": "x"} for path in paths]


def get_form(action: str, *fields: tuple[str, str]) -> dict[str, Any]:
    result = form(action, "Vai")
    base = form(action, "Vai", required=False)["fields"][0]
    fields_ = [base | {"name": name, "type": kind} for name, kind in fields]
    return result | {"method": "GET", "fields": fields_}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("page", "pagination"),
        ("page[size]", "pagination"),
        ("per_page", "pagination"),
        ("cursor", "pagination"),
        ("sort", "sort"),
        ("order_by", "sort"),
        ("q", "search"),
        ("status", "filter"),
        ("filter[status]", "filter"),
        ("order_id", "filter"),
        ("customer", "filter"),
    ],
)
def test_parameter_names(name: str, expected: str) -> None:
    assert control_of(name) == expected


def test_controls_from_links_and_forms() -> None:
    world = World()
    header = get_form("/search", ("q", "search"), ("token", "hidden"))
    world.page(
        "/orders",
        components={
            "links": links("/orders?page=2&utm_source=x", "/orders?sort=date", "/customers?id=7"),
            "forms": [header, get_form("/orders", ("status", "select"))],
        },
    )
    world.page("/customers", components={"forms": [header]})
    assert lists(world) == {
        "/orders:pagination": (["page"], "observed"),
        "/orders:sort": (["sort"], "observed"),
        "/orders:filter": (["status"], "observed"),
        # La ricerca dell'intestazione è una sola, anche se compare in due pagine.
        "/search:search": (["q"], "observed"),
    }


def test_controls_without_parameters() -> None:
    world = World()
    button = {"selector": "button", "label": "Successiva »", "repeated": False}
    table = {"columns": [{"label": "Data", "sortable": True}]}
    world.page("/orders", components={"buttons": [button], "tables": [table]})
    assert lists(world) == {
        "/orders:pagination": ([], "inferred"),
        "/orders:sort": ([], "observed"),
    }


def test_controls_from_api_calls() -> None:
    world = World()
    page = world.page("/orders")
    query = {"offset": "0", "sort": "date", "tenant": "7", "q": "Mario Rossi"}
    world.observe("GET", "/api/orders", 200, [], query=query, page_id=page.id)
    found = lists(world)
    assert found == {
        "/orders:pagination": (["offset"], "observed"),
        "/orders:sort": (["sort"], "observed"),
        "/orders:search": (["q"], "observed"),
    }
    # Restano i nomi dei parametri, mai ciò che una persona ha cercato.
    assert "Mario" not in str(analyze_functional(world.snapshot()))


def test_writing_forms_and_other_sites_are_not_controls() -> None:
    world = World()
    components = {
        "forms": [form("/orders", "Crea", required=True)],
        "links": [{"url": "https://altro.test/orders?page=2", "label": "x"}],
    }
    world.page("/orders", components=components)
    assert lists(world) == {}


def test_missing_pagination_is_a_difference() -> None:
    source, rebuilt = World(), World()
    source.page("/orders", components={"links": links("/orders?page=2")})
    rebuilt.page("/orders")
    for world in (source, rebuilt):
        world.pages[0].evidence = []
    checks = Comparator(source.snapshot(), rebuilt.snapshot(), lambda _: b"").run().checks
    assert [(c.subject, c.passed) for c in checks if c.category == "list"] == [
        ("/orders: paginazione in /orders", False)
    ]
