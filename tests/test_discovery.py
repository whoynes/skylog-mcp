"""Archive and resolver fixtures never open network connections."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
import requests
from astropy.table import MaskedColumn, Table

from skylog import discovery
from skylog.discovery import DiscoveryError


def test_connect_and_read_timeouts_for_mast(monkeypatch):
    calls = []

    def transport(adapter, request, **kwargs):
        calls.append((request.method, request.url, kwargs["timeout"]))
        if request.method == "POST":
            raise requests.Timeout("private URL")
        response = requests.Response()
        response.request = request
        response.status_code = 200
        response._content = json.dumps(
            [
                {"column_name": column, "qual_type": "string", "description": ""}
                for column in discovery.roman.COLUMNS
            ]
        ).encode()
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", transport)
    survey = discovery.survey_region(ra=0, dec=0, filters=["F062", "F106"])
    assert not survey["complete"] and "private" not in json.dumps(survey)
    with pytest.raises(DiscoveryError, match="manifest unavailable"):
        discovery.public_product("sample", "catalog")
    with pytest.raises(DiscoveryError, match="metadata query failed"):
        discovery.latest_observations(program=1089, order_by="file")
    base = "https://mast.stsci.edu/search/"
    assert calls == [
        ("GET", base + "util/api/v0.1/column_list?mission=roman_wfi", (5, 30)),
        ("POST", base + "roman_wfi/api/v0.1/search", (5, 30)),
        ("POST", base + "roman_wfi/api/v0.1/search", (5, 30)),
        ("POST", base + "roman_wfi/api/v0.1/post_list_products", (5, 30)),
        ("GET", base + "util/api/v0.1/column_list?mission=roman_wfi", (5, 30)),
        ("POST", base + "roman_wfi/api/v0.1/search", (5, 75)),
    ]


def test_unknown_filter_never_reaches_mast(archive, resolver):
    for query in (discovery.search_archive, discovery.latest_observations):
        with pytest.raises(DiscoveryError, match="filter"):
            query(target="M51", optical_element="F159")
    archive.assert_not_called()
    resolver.assert_not_called()


@pytest.fixture
def resolver(monkeypatch):
    response = MagicMock(status_code=200)
    response.__enter__.return_value = response
    get = Mock(return_value=response)
    monkeypatch.setattr(discovery.requests, "get", get)
    return get


def test_name_resolution(resolver):
    row = {
        "resolver": "SIMBAD",
        "searchString": "m51",
        "canonicalName": "M 51",
        "ra": 202.469575,
        "decl": 47.195258,
        "cacheDate": "Oct 16, 2026",
    }
    resolver.return_value.raw.read.return_value = json.dumps(
        {"resolvedCoordinate": [row]}
    ).encode()
    result = discovery.resolve_target(" M51 ")
    assert result["source"] == "STScI SANTA / SIMBAD"
    assert result["canonical_name"] == "M 51"
    assert result["ra"] == row["ra"] and result["dec"] == row["decl"]
    assert result["resolver_cache_date"] == row["cacheDate"]
    resolver.assert_called_once_with(
        "https://mastresolver.stsci.edu/Santa-war/query",
        params={"name": "M51", "resolver": "SIMBAD", "outputFormat": "json"},
        stream=True,
        allow_redirects=False,
        timeout=(5, 15),
    )
    resolver.return_value.raw.read.assert_called_once_with(32769, decode_content=True)


@pytest.mark.parametrize(
    "matches",
    [
        [],
        [{}, {}],
        [{"resolver": "NED"}],
        [{"searchString": "m52", "resolver": "SIMBAD", "ra": 1, "decl": 2}],
        [{"searchString": "m51", "resolver": "SIMBAD", "ra": 1, "decl": 91}],
    ],
)
def test_never_guess_coordinates(resolver, matches):
    resolver.return_value.raw.read.return_value = json.dumps(
        {"resolvedCoordinate": matches}
    ).encode()
    with pytest.raises(DiscoveryError):
        discovery.resolve_target("M51")


def test_resolver_errors_are_bounded_and_sanitized(resolver):
    resolver.return_value.raw.read.return_value = (
        b" " * 32769 + b'{"resolvedCoordinate":[]}'
    )
    with pytest.raises(DiscoveryError, match="unavailable"):
        discovery.resolve_target("M51")
    resolver.side_effect = OSError("private URL")
    with pytest.raises(DiscoveryError, match="unavailable") as exc:
        discovery.resolve_target("M51")
    assert "private" not in str(exc.value)


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"ra": 1},
        {"ra": 360, "dec": 12},
        {"ra": 0, "dec": float("nan")},
        {"target": "M51", "ra": 1, "dec": 2},
        {"target": "  "},
        {"target": "M51\nM31"},
    ],
)
def test_validate_targets_locally(resolver, args):
    with pytest.raises(DiscoveryError):
        discovery.resolve_target(**args)
    assert discovery.resolve_target(ra=0, dec=-90)["source"] == "caller"
    resolver.assert_not_called()


@pytest.fixture
def archive(monkeypatch):
    search = Mock(return_value=[])
    monkeypatch.setattr(discovery.roman, "search", search)
    return search


def test_cone_page_probes_one_extra_and_marks_center(archive):
    archive.return_value = [
        {"fileSetName": "a", "s_region": "CIRCLE 359.999 0 1"},
        {"fileSetName": "b", "s_region": "CIRCLE 1 0 0.01"},
        {"fileSetName": "c", "s_region": "unknown"},
        {"fileSetName": "d"},
    ]
    page = discovery.search_archive(ra=0, dec=0, limit=3, offset=12)
    params = archive.call_args.args[0]
    assert params["limit"] == 4 and page["criteria"]["limit"] == 3
    assert params["radius"] == 3 and params["sort_by"] == "fileSetName"
    assert params["optical_element"] == [
        "F062",
        "F087",
        "F106",
        "F129",
        "F146",
        "F158",
        "F184",
        "F213",
    ]
    assert page["truncated"] and page["next_offset"] == 15
    assert [r["covers_center"] for r in page["results"]] == [True, False, None]
    archive.return_value = []
    last = discovery.search_archive(program=1089, optical_element="grism", offset=15)
    assert last["criteria"]["optical_element"] == "GRISM"
    assert not last["truncated"] and last["next_offset"] is None


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"limit": 21, "program": 1089},
        {"program": 0},
        {"order_by": "release"},
        {"visit_after": "2026-02-30"},
        {"detector": "WFI02"},
        {"optical_element": "F062"},
        {"ra": 1, "dec": 2, "radius_arcmin": 31},
    ],
)
def test_latest_needs_valid_scope(archive, args):
    with pytest.raises(DiscoveryError):
        discovery.latest_observations(**args)
    archive.assert_not_called()


@pytest.mark.parametrize(
    ("order", "field"), [("visit", "visit_start_time"), ("file", "filedate")]
)
def test_latest_uses_stable_order(archive, order, field):
    page = discovery.latest_observations(visit_after="2026-11-01", order_by=order)
    params = archive.call_args.args[0]
    assert params["sort_by"] == [field, "fileSetName"]
    assert params["sort_desc"] == [True, False]
    assert params["visit_start_time"] == ">2026-11-01"
    assert "release" in page["scope"]


def test_exact_observation(archive):
    row = {"fileSetName": "f", "optical_element": "F062"}
    archive.return_value = [row]
    assert discovery.observation("f") == row
    assert archive.call_args.args[0] == {"fileSetName": "f", "limit": 2}
    for rows in ([], [row, row], [{"fileSetName": "wrong"}], [{}]):
        archive.return_value = rows
        with pytest.raises(DiscoveryError):
            discovery.observation("f")


def test_region_distinguishes_failed_and_empty_filters(archive):
    archive.side_effect = [
        [{"fileSetName": "x", "optical_element": "F062", "s_region": "CIRCLE 0 0 1"}],
        OSError("private URL"),
        [],
        [],
        [],
        [],
        [],
        [],
    ]
    survey = discovery.survey_region(ra=0, dec=0)
    bands = survey["filters"]
    assert len(bands) == archive.call_count == 8 and "DARK" not in bands
    assert not survey["complete"] and survey["unique_file_sets"] == 1
    assert bands["F062"]["center_file_sets"] == ["x"]
    assert bands["F062"]["coverage"]["center_depth"] == 1
    assert bands["F087"]["coverage"] is None and not bands["F087"]["complete"]
    assert (
        bands["F106"]["coverage"]["footprint_count"] == 0 and bands["F106"]["complete"]
    )
    assert "private" not in json.dumps(survey)


@pytest.mark.parametrize(
    ("ids", "issue"),
    [
        ("abcd", None),
        ("abcde", "page_limit"),
        ("abab", "repeated_page"),
    ],
)
def test_survey_bounds_and_deduplicates(monkeypatch, archive, ids, issue):
    monkeypatch.setattr(discovery, "_MAX_ROWS", 4)
    monkeypatch.setattr(discovery, "_PAGE", 2)

    def fetch(params, **kwargs):
        start = params["offset"]
        return [
            {
                "fileSetName": key,
                "dataset_category": "skycell",
                "optical_element": "F158",
            }
            for key in ids[start : start + params["limit"]]
        ]

    archive.side_effect = fetch
    survey = discovery.survey_region(
        ra=0, dec=0, dataset_category="skycell", filters=["f158", "F158"]
    )
    result = survey["filters"]["F158"]
    assert result["issues"] == ([issue] if issue else [])
    assert survey["complete"] == (issue is None)
    assert result["coverage"]["center_depth"] is None
    assert survey["unique_file_sets"] == len(set(ids[:4]))
    assert archive.call_count == (2 if issue == "repeated_page" else 3)


@pytest.fixture
def manifest(monkeypatch):
    client = Mock()
    monkeypatch.setattr(discovery.roman, "RomanArchive", Mock(return_value=client))
    return client.get_product_list


@pytest.mark.parametrize(
    "name", ["", "../x", "x.png", "https://bad", "x?secret", "x y", "x" * 257]
)
def test_invalid_ids_rejected_before_lookup(name, manifest, archive):
    with pytest.raises(DiscoveryError):
        discovery.public_product(name, "preview")
    with pytest.raises(DiscoveryError):
        discovery.observation(name)
    manifest.assert_not_called()
    archive.assert_not_called()


def product(suffix="cal.asdf"):
    return {
        "dataset": "f",
        "filename": f"f_{suffix}",
        "uri": f"f/f_{suffix}",
        "access": "PUBLIC",
        "size": 42,
    }


@pytest.mark.parametrize(
    ("kind", "suffix"),
    [
        ("image", "cal.asdf"),
        ("catalog", "cat.parquet"),
        ("preview", "preview.png"),
    ],
)
def test_public_product_is_manifest_only(manifest, kind, suffix):
    rows = Table(rows=[product(suffix)])
    rows["crds_context_used"] = MaskedColumn(["missing"], mask=[True])
    rows["calibration_software_version"] = ["1.2"]
    manifest.return_value = rows
    result = discovery.public_product("f", kind)
    manifest.assert_called_once_with("f")
    assert json.loads(json.dumps(result)) == {
        "file_set": "f",
        "uri": f"f/f_{suffix}",
        "filename": f"f_{suffix}",
        "size": 42,
        "calibration_software_version": "1.2",
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"access": "PRIVATE"},
        {"dataset": "g"},
        {"filename": "wrong"},
        {"uri": "https://bad"},
        {"size": 0},
        {"size": True},
        {"size": 1.9},
    ],
)
def test_reject_unverified_or_duplicate_products(manifest, changes):
    for rows in ([{**product(), **changes}], [product(), product()]):
        manifest.return_value = rows
        with pytest.raises(DiscoveryError):
            discovery.public_product("f", "image")


def test_update_checks_compare_source_metadata_only(archive, manifest):
    manifest.return_value = [{**product(), "crds_context_used": "new"}]
    cache = Mock()
    cache.lookup.return_value = None
    assert discovery.check_updates(cache, "f")["status"] == "not_cached"
    # A cached science block can be far smaller than its original ASDF.
    metadata = {"source": {"size": 42}}
    cache.lookup.return_value = SimpleNamespace(
        metadata=metadata, size=12, sha256="digest"
    )
    same = discovery.check_updates(cache, "f")
    assert same["status"] == "unknown" and not same["changes"]
    assert same["compared_fields"] == ["source.size"]
    archive.assert_not_called()
    metadata["source"]["crds_context_used"] = "old"
    metadata["observation"] = {"filedate": "earlier"}
    archive.return_value = [{"fileSetName": "f", "filedate": "later"}]
    update = discovery.check_updates(cache, "f")
    assert update["status"] == "metadata_changed"
    assert update["changes"] == {
        "source.crds_context_used": {"cached": "old", "archive": "new"},
        "observation.filedate": {"cached": "earlier", "archive": "later"},
    }
    cache.get.assert_not_called()
