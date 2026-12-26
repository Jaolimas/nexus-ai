from typing import Any

import pytest

from backend.skills.contracts import SkillError
from backend.skills.executor import execute
from backend.skills.registry import load_skills

SKILL = load_skills()["data_analysis"]


def run(arguments: dict[str, Any], text: str = "") -> dict[str, Any]:
    result: dict[str, Any] = execute(SKILL, arguments, {"pedido": text, "R1": text})["result"]
    return result


SOURCES = ["pedido"]


def table(rows: list[list[Any]], **changes: Any) -> dict[str, Any]:
    base = {"sources": SOURCES, "columns": ["área", "valor"], "rows": rows}
    return {**base, "group_by": None, "metric": None, **changes}


def test_describes_numbers_and_reports_what_is_missing() -> None:
    result = run(table([["a", 0.1], ["b", 0.2], ["a", None], ["a", 0.1]]))
    area, value = result["columns"]
    assert (area["kind"], area["most_common"]) == ("text", ["a (3)", "b (1)"])
    assert (value["total"], value["missing"], value["median"]) == (0.4, 1, 0.1)
    assert result["repeated_rows"] == 1
    assert len(result["notes"]) == 2


def test_groups_by_a_column_from_largest_to_smallest() -> None:
    result = run(table([["a", 1], ["b", 3], ["a", None]], group_by="área", metric="valor"))
    assert [(g["value"], g["total"], g["share_percent"]) for g in result["groups"]] == [
        ("b", 3, 75),
        ("a", 1, 25),
    ]
    assert result["groups"][1]["mean"] == 1


def test_shares_are_omitted_when_there_are_negative_totals() -> None:
    result = run(table([["a", -1], ["b", 3]], group_by="área", metric="valor"))
    assert [group["share_percent"] for group in result["groups"]] == [None, None]


def test_mixed_columns_are_never_added() -> None:
    result = run(table([["a", 1], ["b", "dois"]]))
    assert (result["columns"][1]["kind"], result["columns"][1]["total"]) == ("mixed", None)


@pytest.mark.parametrize(
    "arguments",
    [
        table([["a"]]),
        table([["a", 1]], columns=["x", "x"]),
        table([["a", 1]], group_by="área", metric="outra"),
        table([["a", "x"]], group_by="área", metric="valor"),
    ],
)
def test_inconsistent_tables_are_refused(arguments: dict[str, Any]) -> None:
    with pytest.raises(SkillError) as error:
        run(arguments)
    assert error.value.code == "invalid_input"
