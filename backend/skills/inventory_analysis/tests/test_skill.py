from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["inventory_analysis"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def stock(**changes: float) -> dict[str, Any]:
    item = {
        "name": "Caneca",
        "on_hand": 20,
        "on_order": 0,
        "unit_cost": 12,
        "daily_demand": 3,
        "lead_time_days": 7,
        "safety_days": 3,
        **changes,
    }
    return {"sources": SOURCES, "currency": "BRL", "cover_days": 30, "items": [item]}


def test_suggests_enough_to_restore_the_cover() -> None:
    item = run(stock())["items"][0]
    # Ponto de pedido: 3 x (7 + 3) = 30. Compra: 30 + 3 x 30 - 20 = 100.
    assert (item["reorder_point"], item["suggested_order"]) == (30, 100)
    assert (item["suggested_order_cost"], item["days_of_stock"]) == (1200, 6.7)


@pytest.mark.parametrize(
    ("changes", "status", "order"),
    [
        ({"on_hand": 0}, "out_of_stock", 120),
        ({"on_hand": 0, "on_order": 200}, "out_of_stock", 0),
        ({"on_order": 50}, "ok", 0),
        ({"on_hand": 500}, "excess", 0),
        ({"daily_demand": 0}, "no_demand", 0),
        ({"daily_demand": 0.35, "on_hand": 1}, "order_now", 13),
    ],
)
def test_status_considers_what_is_on_the_way(
    changes: dict[str, float], status: str, order: float
) -> None:
    item = run(stock(**changes))["items"][0]
    assert (item["status"], item["suggested_order"]) == (status, order)


def test_classifies_items_by_consumed_value() -> None:
    arguments = stock()
    template = arguments["items"][0]
    arguments["items"] = [
        {**template, "name": name, "unit_cost": 1, "daily_demand": value}
        for name, value in (("menor", 4), ("maior", 80), ("médio", 16), ("parado", 0))
    ]
    classes = {item["name"]: item["value_class"] for item in run(arguments)["items"]}
    assert classes == {"maior": "A", "médio": "B", "menor": "C", "parado": "C"}


def test_a_single_item_is_class_a() -> None:
    assert run(stock())["items"][0]["value_class"] == "A"


def test_negative_stock_is_refused() -> None:
    with pytest.raises(SkillError):
        run(stock(on_hand=-1))
