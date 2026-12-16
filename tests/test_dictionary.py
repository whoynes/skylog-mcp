"""Reference invariants for Roman pipeline-dependent quality words."""

import hashlib
import re
from importlib.resources import files
from typing import get_args

import pytest

from skylog.catalog import CatalogInputError
from skylog.dictionary import Level, Release, explain
from skylog.dictionary_sources import _SOURCES
from skylog.selection import FlagColumn, NumericColumn


def test_each_citation_is_pinned_and_reachable_from_a_supported_field():
    used = set()
    for version in get_args(Release):
        for name in (*get_args(NumericColumn), "label", *get_args(FlagColumn)):
            if version == "0.20.2" and name in {
                "image_flags2",
                "det_significance",
                "det_template",
            }:
                with pytest.raises(CatalogInputError):
                    explain(name, version, "L2")
                continue
            result = explain(name, version, "L2")
            for source in result["sources"]:
                assert re.fullmatch(
                    r"https://github.com/(spacetelescope/(romancal|rad|roman_datamodels)|astropy/photutils)/blob/[0-9a-f]{40}/[a-zA-Z0-9_./-]+",
                    source["url"],
                )
                assert re.fullmatch("[0-9a-f]{64}", source["sha256"])
                used.add(source["url"])
    assert used == {source["url"] for source in _SOURCES.values()}


def test_upstream_licenses():
    for name, digest in {
        "romancal": "c1e62c21a71a388a56872400cdfc9d204d855ba9bbeea5cd67ee97b3ceef4ffd",
        "roman_datamodels": "ea2774dec3b5a85074a72cd4a236f3cb72a2d1d176a711b29b2719c89baf9a21",
    }.items():
        license_bytes = (
            files("skylog.upstream").joinpath(name, "LICENSE.txt").read_bytes()
        )
        assert hashlib.sha256(license_bytes).hexdigest() == digest


@pytest.mark.parametrize("level", get_args(Level))
@pytest.mark.parametrize("version", get_args(Release))
def test_every_flag_bit_is_decoded_or_preserved(level, version):
    for name in get_args(FlagColumn):
        if version == "0.20.2" and name == "image_flags2":
            continue
        definitions = explain(name, version, level)["definitions"]
        assert len({d["mask"] for d in definitions}) == len(definitions)
        for word in [0, 2**32 - 1, *(1 << i for i in range(32))]:
            result = explain(name, version, level, word)
            assert result["decoded"] == [d for d in definitions if d["mask"] & word]
            known = sum(bit["mask"] for bit in result["decoded"])
            assert known & result["unknown_mask"] == 0
            assert known | result["unknown_mask"] == word


def test_versioned_masks_and_namespaces():
    assert explain("psf_flags", "0.20.2", "L2", 4095)["unknown_mask"] == 4032
    assert explain("psf_flags", "1.2.0", "L2", 4095)["unknown_mask"] == 0
    dq = explain("image_flags", "1.2.0", "L2", 2**32 - 1)
    assert dq["unknown_mask"] == sum(1 << i for i in (14, 26, 27, 29))
    assert len(dq["decoded"]) == 28
    assert "Forced" in " ".join(dq["caveats"])
    assert explain("image_flags2", "1.2.0", "L2", 128)["unknown_mask"] == 128
    assert explain("warning_flags", "1.2.0", "L2", 128)["unknown_mask"] == 128
    assert explain("image_flags", "0.20.2", "L2", 128)["unknown_mask"] == 128


@pytest.mark.parametrize("column", ["image_flags", "image_flags2"])
def test_signed_words_preserve_the_top_bit_and_all_lower_bits(column):
    for raw in (-(2**31), -(2**31) + 128, -1, 0, 2**31 - 1):
        result = explain(column, "1.2.0", "L2", raw, signed_int32=True)
        assert result.pop("raw_value") == raw
        assert result == explain(column, "1.2.0", "L2", raw % 2**32)


def test_no_implicit_reinterpretations_or_latest_version():
    for args in [
        ("image_flags", "1.2.0", "L2", None),
        ("warning_flags", "1.2.0", "L2", -1),
        ("image_flags", "0.20.2", "L2", -1),
        ("image_flags", "latest", "L2", 0),
        ("image_flags", "1.2.0", "L1", 0),
    ]:
        with pytest.raises(CatalogInputError):
            explain(*args, signed_int32=True)


@pytest.mark.parametrize("version", get_args(Release))
def test_ellipticity_discloses_the_conflicting_formula(version):
    entry = explain("ellipticity", version, "L2")
    assert "1 - semiminor / semimajor" in entry["meaning"]
    assert "reverses" in " ".join(entry["caveats"])
    assert any("astropy/photutils" in s["url"] for s in entry["sources"])
