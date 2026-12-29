import io

from PIL import Image

from app.domain.reconstruction.comparison import Check, Comparator, visual_similarity
from tests.factories import World, form, shop


def picture(color: str, height: int = 100) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (320, height), color).save(buffer, "PNG")
    return buffer.getvalue()


def failures(source: World, rebuilt: World) -> list[Check]:
    result = Comparator(source.snapshot(), rebuilt.snapshot(), lambda _: picture("white")).run()
    return [check for check in result.checks if not check.passed]


def test_visual_similarity() -> None:
    assert visual_similarity(picture("white"), picture("white")) == 1
    assert visual_similarity(picture("white"), picture("black")) == 0
    assert visual_similarity(picture("white"), picture("white", 200)) == 0.5


def test_identical_applications_have_no_differences() -> None:
    assert failures(shop(), shop()) == []


def test_differences_are_specific() -> None:
    rebuilt = shop()
    rebuilt.pages = [page for page in rebuilt.pages if page.template != "/orders/new"]
    rebuilt.observations = []
    rebuilt.observe("GET", "/api/orders", 200, [{"id": "1", "status": "draft"}])
    found = {(check.category, check.subject): check for check in failures(shop(), rebuilt)}
    assert ("page", "/orders/new") in found
    assert ("api", "GET /api/customers (200)") in found
    structure = found[("api", "GET /api/orders (200): struttura")]
    assert "[].id: atteso ['integer'], trovato ['string']" in structure.actual
    assert "[].customer_id: assente" in structure.actual


def test_changed_constraint_is_reported() -> None:
    source, rebuilt = World(), World()
    for world, required in ((source, True), (rebuilt, False)):
        world.page("/new", "N", components={"forms": [form("/x", "Crea", required=required)]})
    (check,) = failures(source, rebuilt)
    assert "required=True" in check.expected


def test_action_not_executed_is_a_limit_not_a_difference() -> None:
    source, rebuilt = World(), World()
    for world in (source, rebuilt):
        create = form("/orders", "Crea", required=True)
        page = world.page("/orders/new", "Nuovo", components={"forms": [create]})
        world.action(page, create)
    source.observe("POST", "/orders", 303, None)
    result = Comparator(source.snapshot(), rebuilt.snapshot(), lambda _: picture("white")).run()
    assert all(check.passed for check in result.checks)
    assert any("POST /orders" in w and "non verificato" in w for w in result.warnings)

    # Se il modulo manca del tutto, invece, è una differenza.
    assert any(check.subject == "POST /orders (303)" for check in failures(source, World()))
