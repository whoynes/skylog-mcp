import pytest

from skylog.analytics import analyze, export_parquet

ROWS = [
    {
        "fileSetName": "b",
        "detector": "WFI01",
        "optical_element": "F146",
        "exposure_time": 2.5,
        "program": 1,
    },
    {
        "fileSetName": "a",
        "detector": "WFI02",
        "optical_element": "F087",
        "exposure_time": 1.5,
        "program": 1,
    },
    {
        "fileSetName": "c",
        "detector": "WFI01",
        "optical_element": "F146",
        "exposure_time": 3.0,
        "program": 1,
    },
]


def test_empty_and_summary():
    assert analyze([]) == []
    assert analyze(ROWS) == [
        {
            "detector": "WFI01",
            "optical_element": "F146",
            "exposure_count": 2,
            "total_exposure_time": 5.5,
        },
        {
            "detector": "WFI02",
            "optical_element": "F087",
            "exposure_count": 1,
            "total_exposure_time": 1.5,
        },
    ]


def test_exposure_filter_and_limit():
    result = analyze(ROWS, report="exposures", detector="wfi01", limit=1)
    assert result == [
        {
            "fileSetName": "b",
            "detector": "WFI01",
            "optical_element": "F146",
            "exposure_time": 2.5,
            "exposure_start_time": None,
            "exposure_end_time": None,
            "program": 1,
        }
    ]


@pytest.mark.parametrize(
    "kwargs", [{"report": "drop"}, {"detector": "WFI19"}, {"limit": 0}, {"limit": 101}]
)
def test_unsafe_inputs_rejected(kwargs):
    with pytest.raises((ValueError, TypeError)):
        analyze(ROWS, **kwargs)
    with pytest.raises((ValueError, TypeError)):
        analyze([{"fileSetName": "x", "detector": "WFI01; DROP TABLE observations"}])


def test_parquet_roundtrip(tmp_path):
    path = tmp_path / "rows.parquet"
    export_parquet(ROWS, path)
    import duckdb

    got = (
        duckdb.connect()
        .execute(
            "SELECT COUNT(*), SUM(exposure_time) FROM read_parquet(?)", [str(path)]
        )
        .fetchone()
    )
    assert got == (3, 7.0)


def test_export_preserves_skycell_and_visit_context(tmp_path):
    import duckdb

    path = tmp_path / "sky.parquet"
    export_parquet(
        [
            {"fileSetName": "stack", "dataset_category": "skycell"},
            {
                "fileSetName": "spectrum",
                "visit_id": "0001",
                "visit_start_time": "2026-01-01",
                "pa_aperture": 42.5,
            },
        ],
        path,
    )
    with duckdb.connect() as db:
        assert db.execute(
            "SELECT dataset_category,visit_id,visit_start_time,pa_aperture FROM read_parquet(?) ORDER BY fileSetName",
            [str(path)],
        ).fetchall() == [
            ("detector", "0001", "2026-01-01", 42.5),
            ("skycell", None, None, None),
        ]
