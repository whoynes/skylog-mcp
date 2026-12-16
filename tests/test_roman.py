import json
from unittest.mock import Mock

import pytest
from astropy.table import MaskedColumn, Table

from skylog.roman import criteria, search


def test_detector_search():
    client = Mock()
    client.query_criteria.return_value = Table(
        {
            "fileSetName": ["example"],
            "s_region": ["POLYGON ICRS ..."],
            "program": [1054],
            "exposure_time": [float("nan")],
            "detector": MaskedColumn(["WFI01"], mask=[True]),
        }
    )
    params = criteria(1054, detector="wfi01", optical_element="f146", limit=1)
    (row,) = search(params, client=client)
    assert params == {
        "program": 1054,
        "detector": "WFI01",
        "optical_element": "F146",
        "limit": 1,
        "dataset_category": "detector",
        "offset": 0,
        "sort_by": "fileSetName",
    }
    assert client.query_criteria.call_args.kwargs["limit"] == 1
    assert row["detector"] is row["exposure_time"] is None
    assert json.loads(json.dumps(row, allow_nan=False))["program"] == 1054


@pytest.mark.parametrize(
    "kwargs",
    [{"limit": 0}, {"limit": 101}, {"detector": "WFI19"}, {"optical_element": "*"}],
)
def test_invalid_query(kwargs):
    with pytest.raises(ValueError):
        criteria(1054, **kwargs)


def test_missing_identity():
    client = Mock()
    client.query_criteria.return_value = [{}]
    with pytest.raises(ValueError, match="fileSetName"):
        search(criteria(1054), client=client)


def test_skycell_page():
    client = Mock()
    client.query_criteria.return_value = [
        {"fileSetName": "tile", "detector": None, "productLevel": "3, 4"}
    ]
    params = criteria(
        1061, dataset_category="skycell", optical_element="f158", offset=20, limit=20
    )
    (row,) = search(params, client=client)
    query = client.query_criteria.call_args.kwargs
    assert query["dataset_category"] == row["dataset_category"] == "skycell"
    assert query["sort_by"] == "fileSetName"
    assert query["offset"] == query["limit"] == 20
    assert query["optical_element"] == "F158"
    assert "detector" not in query and row["detector"] is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"dataset_category": "unknown"},
        {"dataset_category": "skycell", "detector": "WFI01"},
        {"dataset_category": "skycell", "offset": -1},
        {"dataset_category": "skycell", "offset": 1000001},
        {"offset": -1},
    ],
)
def test_reject_invalid_pages(kwargs):
    with pytest.raises(ValueError):
        criteria(1061, **kwargs)


def test_position_date_and_grism():
    params = criteria(
        ra=52.479167,
        dec=-52.58,
        radius_arcmin=1,
        visit_after="2026-10-26",
        optical_element="grism",
        offset=20,
    )
    assert "program" not in params
    assert params["radius"] == 1
    assert list(map(float, params["coordinates"].split())) == [52.479167, -52.58]
    assert params["visit_start_time"] == ">2026-10-26"
    assert params["optical_element"] == "GRISM"
    assert params["sort_by"] == "fileSetName" and params["offset"] == 20


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"ra": 1},
        {"ra": 360, "dec": 1, "radius_arcmin": 1},
        {"ra": 1, "dec": -91, "radius_arcmin": 1},
        {"ra": 1, "dec": 1, "radius_arcmin": 31},
        {"ra": 1, "dec": float("nan"), "radius_arcmin": 1},
        {"visit_after": "2026-02-30"},
        {"visit_after": "2026-10-26", "dataset_category": "skycell"},
        {"program": 1061, "dataset_category": "skycell", "optical_element": "GRISM"},
    ],
)
def test_invalid_search_scope(args):
    with pytest.raises(ValueError):
        criteria(**args)
