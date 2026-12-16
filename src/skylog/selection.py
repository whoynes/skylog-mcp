"""Bounded selections over a single verified, staged Roman Parquet catalog."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Annotated, Literal, get_args

import duckdb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .catalog import CatalogInputError

NumericColumn = Literal[
    "ra",
    "dec",
    "x_centroid",
    "y_centroid",
    "det_significance",
    "ellipticity",
    "orientation_pix",
    "orientation_sky",
    "semimajor",
    "semiminor",
    "fwhm",
    "kron_abmag",
    "aper04_flux",
    "nn_distance",
    "det_template",
    "sharpness",
    "roundness1",
    "kron_flux",
    "kron_flux_err",
    "aper04_flux_err",
    "kron_abmag_err",
    "is_extended",
]
FlagColumn = Literal["image_flags", "image_flags2", "psf_flags", "warning_flags"]
SignedInt32FlagColumn = Literal["image_flags", "image_flags2"]
SampleColumn = NumericColumn | FlagColumn | Literal["label"]
FlagMask = Annotated[int, Field(gt=0, le=2**64 - 1)]
_UINT32_MAX = 2**32 - 1
# Only fixed identifiers from this map may enter SQL.
_IDENTIFIERS = {
    column: f'"{column}"'
    for column in (*get_args(NumericColumn), *get_args(FlagColumn), "label")
}
_INTEGER_TYPES = {
    "TINYINT",
    "SMALLINT",
    "INTEGER",
    "BIGINT",
    "UTINYINT",
    "USMALLINT",
    "UINTEGER",
    "UBIGINT",
}


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class CatalogCone(_Input):
    """Inclusive ICRS cone. Center coordinates are in degrees."""

    ra: float = Field(ge=0, lt=360)
    dec: float = Field(ge=-90, le=90)
    radius_arcmin: float = Field(gt=0, le=30)


class NumericCut(_Input):
    """Inclusive interval on finite values in the column's native catalog units."""

    column: NumericColumn
    min: float | None = None
    max: float | None = None

    @model_validator(mode="after")
    def validate_bounds(self):
        if self.min is None and self.max is None:
            raise ValueError("a numeric cut needs min or max")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min must be less than or equal to max")
        return self


class CatalogSelection(_Input):
    """Rows must pass the cone, then every excluded-bit mask and numeric cut."""

    cone: CatalogCone | None = None
    flag_masks: dict[FlagColumn, FlagMask] = Field(default_factory=dict, max_length=4)
    signed_int32_flags: list[SignedInt32FlagColumn] = Field(
        default_factory=list,
        max_length=2,
        description="Signed int32 image flag columns to interpret as 32-bit bit patterns in flag_masks.",
    )
    cuts: list[NumericCut] = Field(default_factory=list, max_length=16)
    columns: list[SampleColumn] = Field(
        default_factory=lambda: ["label", "ra", "dec"],
        min_length=1,
        max_length=len(_IDENTIFIERS),
    )

    @model_validator(mode="after")
    def validate_columns(self):
        if len(set(self.columns)) != len(self.columns):
            raise ValueError("sample columns must be unique")
        if len(set(self.signed_int32_flags)) != len(self.signed_int32_flags):
            raise ValueError("signed_int32_flags columns must be unique")
        for column in self.signed_int32_flags:
            if column not in self.flag_masks:
                raise ValueError(f"signed int32 column {column} requires a flag mask")
            if self.flag_masks[column] > _UINT32_MAX:
                raise ValueError(
                    f"flag mask for signed int32 column {column} must fit in 32 bits"
                )
        if len({cut.column for cut in self.cuts}) != len(self.cuts):
            raise ValueError("combine bounds for the same column in one cut")
        return self


def _stages(selection):
    """Yield (rejection key, pass predicate, bound values) in first-failure order."""
    if cone := selection.cone:
        # Haversine stays accurate across the meridian and for small radii.
        # Guard trigonometry explicitly since invalid catalog angles can be infinite.
        yield (
            "cone",
            """
            CASE WHEN ra >= 0 AND ra < 360 AND dec BETWEEN -90 AND 90 THEN
                sin(radians((dec::DOUBLE - ?) / 2)) ** 2
                + cos(radians(dec::DOUBLE)) * ?
                * sin(radians((ra::DOUBLE - ?) / 2)) ** 2 <= ?
            ELSE FALSE END
        """,
            [
                cone.dec,
                math.cos(math.radians(cone.dec)),
                cone.ra,
                (
                    math.sin(math.radians(cone.radius_arcmin / 60) / 2)
                    + 4 * math.ulp(1.0)
                )
                ** 2,
            ],
        )
    for column, mask in sorted(selection.flag_masks.items()):
        ident = _IDENTIFIERS[column]
        if column in selection.signed_int32_flags:
            flag_value = f"({ident}::BIGINT & {_UINT32_MAX}::BIGINT)"
            predicate = f"({flag_value} & ?::BIGINT) = 0"
        else:
            predicate = f"(try_cast({ident} AS UBIGINT) & ?::UBIGINT) = 0"
        yield f"flags:{column}", predicate, [mask]
    for cut in selection.cuts:
        ident = _IDENTIFIERS[cut.column]
        if cut.column == "is_extended":
            ident = f"{ident}::INTEGER"
        tests, params = [f"isfinite({ident})"], []
        if cut.min is not None:
            tests.append(f"{ident} >= ?")
            params.append(cut.min)
        if cut.max is not None:
            tests.append(f"{ident} <= ?")
            params.append(cut.max)
        yield f"cut:{cut.column}", " AND ".join(tests), params


def select_sources(path: Path, selection: CatalogSelection, limit: int) -> dict:
    """Count all rows and return at most 100 sample rows from a verified local file."""
    if type(limit) is not int or not 0 <= limit <= 100:
        raise ValueError("limit must be between 0 and 100")
    stages = list(_stages(selection))
    required = {"label", *selection.columns, *selection.flag_masks}
    required.update(cut.column for cut in selection.cuts)
    if selection.cone:
        required.update(("ra", "dec"))
    # 0 means selected. NULL predicates (missing flags/values) reject the row.
    reason = "0"
    if stages:
        clauses = [
            f"WHEN ({test}) IS NOT TRUE THEN {i}"
            for i, (_, test, _) in enumerate(stages, 1)
        ]
        reason = "CASE " + " ".join(clauses) + " ELSE 0 END"
    params = [value for _, _, values in stages for value in values]
    config = {"threads": "1", "memory_limit": "256MB", "max_temp_directory_size": "0B"}
    with duckdb.connect(":memory:", config=config) as db:
        try:
            sources = db.read_parquet(str(path))
            schema = dict(zip(sources.columns, map(str, sources.types), strict=True))
            for name in sorted(required):
                types = _INTEGER_TYPES
                if name in selection.signed_int32_flags:
                    types = {"INTEGER"}
                elif name == "is_extended":
                    types = {"BOOLEAN"}
                elif name in get_args(NumericColumn):
                    types = types | {"FLOAT", "DOUBLE"}
                if schema.get(name) not in types:
                    raise CatalogInputError(
                        f"missing or incompatible catalog column: {name}"
                    )
            sources.create_view("sources")
            counts = dict(
                db.execute(
                    f"SELECT {reason}, count(*) FROM sources GROUP BY 1", params
                ).fetchall()
            )
            columns = ", ".join(_IDENTIFIERS[name] for name in selection.columns)
            order = ", ".join(
                _IDENTIFIERS[name]
                for name in dict.fromkeys(["label", *selection.columns])
            )
            rows = db.execute(
                f"SELECT {columns} FROM sources WHERE ({reason}) = 0 ORDER BY {order} LIMIT ?",
                [*params, limit],
            ).fetchall()
        except duckdb.OutOfMemoryException as exc:
            raise CatalogInputError(
                "catalog selection exceeded its memory limit"
            ) from exc
        except duckdb.Error as exc:
            raise ValueError(
                "staged catalog is not a compatible Roman source catalog"
            ) from exc
    total = sum(counts.values())
    selected = counts.get(0, 0)
    return {
        "selection": selection.model_dump(),
        "units": "Native catalog values. Check product units and flag definitions before interpreting cuts.",
        "rejection_order": [name for name, _, _ in stages],
        "limitations": "First failed criterion per detection. No implicit quality or completeness correction.",
        "count": selected,
        "total_count": total,
        "rejected_count": total - selected,
        "rejection_counts": {
            name: counts.get(i, 0) for i, (name, _, _) in enumerate(stages, 1)
        },
        "sample": [
            dict(
                zip(
                    selection.columns,
                    (
                        None if isinstance(v, float) and not math.isfinite(v) else v
                        for v in row
                    ),
                    strict=True,
                )
            )
            for row in rows
        ],
    }
