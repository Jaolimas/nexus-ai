from collections import Counter
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

from backend.organization.catalog import Catalog, load_catalog

Change = Callable[[dict[str, Any]], object]


def test_catalog_matches_the_specification() -> None:
    catalog = load_catalog()
    headcount = Counter(agent.department for agent in catalog.agents)
    assert headcount == {
        "EXEC": 4, "MKT": 5, "MAR": 6, "SAL": 6, "FIN": 5,
        "OPS": 5, "HR": 4, "LEG": 3, "TECH": 5, "AUD": 4,
    }  # fmt: skip
    managers = {agent.code: agent.reports_to for agent in catalog.agents}
    assert len(managers) == 47
    assert managers["EXEC-001"] is None
    assert managers["OPS-001"] == managers["EXEC-004"] == "EXEC-002"
    assert {managers[f"FIN-00{n}"] for n in range(1, 6)} == {"EXEC-003"}
    assert managers["AUD-004"] == "AUD-001"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda c: c["agents"].append(c["agents"][5]), "repetidos"),
        (lambda c: c["agents"][5].update(reports_to="ZZZ-999"), "superior"),
        (lambda c: c["agents"][5].update(department="ZZZ"), "departamento"),
        (lambda c: c["agents"][0].update(reports_to="EXEC-002"), "ciclo"),
        (lambda c: c["agents"][5].update(reports_to=None), "topo"),
        (lambda c: c["departments"][0].update(lead="ZZZ-999"), "liderança"),
        (lambda c: c["agents"][0].update(status="active"), "extra_forbidden"),
    ],
)
def test_broken_catalogs_are_rejected(change: Change, message: str) -> None:
    data = load_catalog().model_dump()
    change(data)
    with pytest.raises(ValidationError) as error:
        Catalog.model_validate(data)
    assert message in str(error.value) or message in {e["type"] for e in error.value.errors()}
