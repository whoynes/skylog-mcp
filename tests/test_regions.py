from unittest.mock import Mock

import pytest

from skylog import regions


@pytest.fixture
def survey(monkeypatch):
    monkeypatch.setattr(regions, "_MAX_ROWS", 4)
    monkeypatch.setattr(regions, "_PAGE", 2)
    monkeypatch.setattr(regions.ledger, "record_search", Mock(return_value=1))
    planner = Mock(return_value={"eligible": True})
    monkeypatch.setattr(regions, "plan_catalogs", planner)

    def run(keys):
        def search(params):
            start = params["offset"]
            return [
                {
                    "fileSetName": key,
                    "dataset_category": "skycell",
                    "optical_element": params["optical_element"],
                    "s_region": "CIRCLE 0 0 1",
                }
                for key in keys[start : start + params["limit"]]
            ]

        monkeypatch.setattr(regions.roman, "search", search)
        return regions.region_report(
            None,
            "agent",
            ra=0,
            dec=0,
            radius_arcmin=1,
            filters=["F158"],
            budget_bytes=5,
        )

    return run, planner


@pytest.mark.parametrize(
    ("keys", "reason"),
    [("abcde", "page_limit"), ("abab", "repeated_page"), ("abb", "repeated_page")],
)
def test_never_plan_incomplete_pages(survey, keys, reason):
    run, planner = survey
    result = run(keys)
    assert not result["complete"] and reason in result["filters"]["F158"]["issues"]
    assert result["plan"]["blockers"] == ["incomplete_region"]
    planner.assert_not_called()


def test_probe_exact_full_last_page(survey):
    run, planner = survey
    result = run("abcd")
    assert result["complete"] and len(result["filters"]["F158"]["search_ids"]) == 3
    planner.assert_called_once_with(None, list("abcd"), 5)
