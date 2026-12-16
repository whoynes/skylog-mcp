"""Synthetic local Parquet catalogs for bounded MCP selection."""

import json

import duckdb
import pytest
from pydantic import ValidationError

from skylog.selection import CatalogSelection, select_sources


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / "catalog.parquet"
    with duckdb.connect(":memory:") as db:
        db.execute("""CREATE TABLE sources(label BIGINT, ra DOUBLE, dec DOUBLE,
            image_flags UBIGINT, warning_flags INTEGER, fwhm DOUBLE)""")
        db.executemany(
            "INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?)",
            [
                (9, 359.998, 0, 4, 0, 2),
                (1, 0.002, 0, 0, 0, 1),
                (3, 0, 0, 2**63, 1, 9),
                (4, 0, 0, 0, 1, 9),
                (5, 0, 0, None, 0, 9),
                (6, 0, 0, 0, 0, float("nan")),
                (7, 0, 0, 0, 0, float("inf")),
                (8, 0, 0, 0, 0, None),
                (10, 180, 0, 2**63, 1, 9),
                (11, float("inf"), 0, 0, 0, 1),
                (12, 180, 89.9999, 0, 0, 1),
                (13, 0, 90.01, 0, 0, 1),
            ],
        )
        db.execute("COPY sources TO ? (FORMAT PARQUET)", [str(path)])
    return path


@pytest.fixture
def signed_flag_catalog(tmp_path):
    path = tmp_path / "signed-flags.parquet"
    with duckdb.connect() as db:
        db.execute("CREATE TABLE sources(label INT, image_flags INT, image_flags2 INT)")
        db.executemany(
            "INSERT INTO sources VALUES (?, ?, ?)",
            [
                (1, 1, -(2**31)),
                (2, 1, -(2**31) + 1),
                (3, 1, -1),
                (4, 1, 0),
                (5, 1, 2**31 - 1),
                (6, 1, None),
                (7, -(2**31), 1),
            ],
        )
        db.execute("COPY sources TO ? (FORMAT PARQUET)", [str(path)])
    return path


def test_stage_counts_and_projected_sample(catalog):
    selection = CatalogSelection(
        cone={"ra": 0, "dec": 0, "radius_arcmin": 1},
        flag_masks={"warning_flags": 1, "image_flags": 2**63},
        cuts=[{"column": "fwhm", "min": 1, "max": 2}],
        columns=["fwhm", "label"],
    )
    result = select_sources(catalog, selection, 1)
    assert result["total_count"] == 12
    assert result["count"] == 2
    assert result["rejected_count"] == 10
    assert result["rejection_counts"] == {
        "cone": 4,
        "flags:image_flags": 2,
        "flags:warning_flags": 1,
        "cut:fwhm": 3,
    }
    assert result["sample"] == [{"fwhm": 1, "label": 1}]
    assert result["selection"] == selection.model_dump()
    assert select_sources(catalog, selection, 0)["sample"] == []


def test_polar_cone(catalog):
    selection = CatalogSelection(cone={"ra": 0, "dec": 90, "radius_arcmin": 1})
    assert [
        row["label"] for row in select_sources(catalog, selection, 5)["sample"]
    ] == [12]


def test_no_cuts_preserve_invalid_values_as_null_and_empty_result(catalog):
    result = select_sources(catalog, CatalogSelection(columns=["label", "fwhm"]), 100)
    assert result["count"] == result["total_count"] == 12
    assert result["rejection_counts"] == {}
    assert {r["label"] for r in result["sample"] if r["fwhm"] is None} == {6, 7, 8}
    json.dumps(result, allow_nan=False)
    result = select_sources(
        catalog, CatalogSelection(cuts=[{"column": "fwhm", "min": 15}]), 100
    )
    assert result["count"] == 0
    assert result["sample"] == []
    assert result["rejection_counts"] == {"cut:fwhm": 12}


@pytest.mark.parametrize(
    "request_fields",
    [
        {"columns": []},
        {"columns": ["label", "label"]},
        {"columns": ["random()"]},
        {"flag_masks": {"ra": 10}},
        {"flag_masks": {"psf_flags": 2**64}},
        {"flag_masks": {"image_flags": True}},
        {"flag_masks": {"image_flags": 0}},
        {"signed_int32_flags": ["image_flags"], "flag_masks": {"image_flags2": 1}},
        {"signed_int32_flags": ["warning_flags"], "flag_masks": {"warning_flags": 1}},
        {
            "signed_int32_flags": ["image_flags", "image_flags"],
            "flag_masks": {"image_flags": 1},
        },
        {
            "signed_int32_flags": ["image_flags", "image_flags2", "image_flags"],
            "flag_masks": {"image_flags": 1, "image_flags2": 1},
        },
        {"signed_int32_flags": ["image_flags2"], "flag_masks": {"image_flags2": 2**32}},
        {"cuts": [{"column": "fwhm"}]},
        {"cuts": [{"column": "fwhm", "min": float("nan")}]},
        {"cuts": [{"column": "fwhm", "min": 3, "max": 2}]},
        {"cuts": [{"column": "fwhm", "min": 2}] * 2},
        {"cone": {"ra": 360, "dec": 0, "radius_arcmin": 1}},
        {"cone": {"ra": 0, "dec": 0, "radius_arcmin": 31}},
        {"where": "true"},
    ],
)
def test_invalid_selections(request_fields):
    with pytest.raises(ValidationError):
        CatalogSelection(**request_fields)


def test_incompatible_schema_and_limit(catalog):
    with pytest.raises(ValueError, match="psf_flags"):
        select_sources(catalog, CatalogSelection(flag_masks={"psf_flags": 1}), 0)
    for limit in (-1, True, 101):
        with pytest.raises(ValueError, match="limit"):
            select_sources(catalog, CatalogSelection(), limit)


def test_extended_sources_and_secondary_flags(tmp_path):
    path = tmp_path / "shapes.parquet"
    with duckdb.connect(":memory:") as db:
        db.execute(
            """
            COPY (SELECT * FROM (VALUES
                (2, TRUE, 4, 17), (1, TRUE, 4, 19), (1, TRUE, 4, 18),
                (3, FALSE, 0, 18), (4, TRUE, 2, 18), (5, NULL, 0, 17)
            ) AS t(label, is_extended, image_flags2, kron_flux))
            TO ? (FORMAT PARQUET)
        """,
            [str(path)],
        )
    selection = CatalogSelection(
        columns=["label", "is_extended", "kron_flux"],
        cuts=[{"column": "is_extended", "min": 1}],
        flag_masks={"image_flags2": 2},
    )
    result = select_sources(path, selection, 2)
    assert result["sample"] == [
        {"label": 1, "is_extended": True, "kron_flux": 18},
        {"label": 1, "is_extended": True, "kron_flux": 19},
    ]
    assert result["sample"][0]["is_extended"] is True
    assert result["count"] == 3
    assert result["rejection_counts"] == {"flags:image_flags2": 1, "cut:is_extended": 2}


@pytest.mark.parametrize(
    ("mask", "expected"),
    [
        (1, [{"label": 1, "image_flags2": -(2**31)}, {"label": 4, "image_flags2": 0}]),
        (
            2**31,
            [
                {"label": 4, "image_flags2": 0},
                {"label": 5, "image_flags2": 2**31 - 1},
                {"label": 7, "image_flags2": 1},
            ],
        ),
        (2**32 - 1, [{"label": 4, "image_flags2": 0}]),
    ],
)
def test_signed_int32_opt_in_preserves_sample_and_rejects_nulls(
    signed_flag_catalog, mask, expected
):
    selection = CatalogSelection(
        signed_int32_flags=["image_flags2"],
        flag_masks={"image_flags2": mask},
        columns=["label", "image_flags2"],
    )
    result = select_sources(signed_flag_catalog, selection, 7)
    assert result["sample"] == expected
    assert result["rejection_counts"] == {"flags:image_flags2": 7 - len(expected)}


def test_signed_int32_handling_is_per_column(signed_flag_catalog):
    fields = {
        "flag_masks": {"image_flags": 1, "image_flags2": 2**31},
        "columns": ["label", "image_flags", "image_flags2"],
    }
    default = select_sources(signed_flag_catalog, CatalogSelection(**fields), 7)
    secondary_only = select_sources(
        signed_flag_catalog,
        CatalogSelection(signed_int32_flags=["image_flags2"], **fields),
        7,
    )
    both = select_sources(
        signed_flag_catalog,
        CatalogSelection(signed_int32_flags=["image_flags", "image_flags2"], **fields),
        7,
    )
    assert default["sample"] == secondary_only["sample"] == []
    assert (
        default["rejection_order"]
        == both["rejection_order"]
        == ["flags:image_flags", "flags:image_flags2"]
    )
    assert both["sample"] == [{"label": 7, "image_flags": -(2**31), "image_flags2": 1}]


def test_negative_flags_still_fail_masks_without_opt_in(signed_flag_catalog):
    selection = CatalogSelection(flag_masks={"image_flags2": 1}, columns=["label"])
    result = select_sources(signed_flag_catalog, selection, 7)
    assert result["sample"] == [{"label": 4}]
    assert result["rejection_counts"] == {"flags:image_flags2": 6}


@pytest.mark.parametrize("wrong_type", ["SMALLINT", "BIGINT", "UINTEGER", "UBIGINT"])
def test_signed_int32_requires_signed_integer_storage(tmp_path, wrong_type):
    path = tmp_path / "wrong-flag-type.parquet"
    with duckdb.connect() as db:
        db.execute(
            f"COPY (SELECT 1 AS label, 0::{wrong_type} AS image_flags) TO ? (FORMAT PARQUET)",
            [str(path)],
        )
    selection = CatalogSelection(
        signed_int32_flags=["image_flags"],
        flag_masks={"image_flags": 1},
        columns=["label"],
    )
    with pytest.raises(ValueError, match="incompatible catalog column: image_flags"):
        select_sources(path, selection, 1)


def test_cone_includes_boundary_away_from_meridian(tmp_path):
    path = tmp_path / "edge.parquet"
    with duckdb.connect() as db:
        db.execute(
            "COPY (SELECT 1 AS label, 30 + 1 / 3600 AS ra, 0 AS dec) TO ? (FORMAT PARQUET)",
            [str(path)],
        )
    selection = CatalogSelection(cone={"ra": 30, "dec": 0, "radius_arcmin": 1 / 60})
    assert select_sources(path, selection, 1)["count"] == 1
