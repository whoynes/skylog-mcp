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
