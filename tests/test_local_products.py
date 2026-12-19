"""Verify the bounded transfer path without contacting an archive."""

import hashlib
import io
import json
from unittest.mock import MagicMock, Mock

import pytest
from PIL import Image

from skylog import discovery, local_imaging, local_products, roman
from skylog.catalog import CatalogInputError
from skylog.local_cache import Cache
from skylog.local_products import LIMITS, ProductError


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYLOG_CACHE_ONLY", "0")
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", str(128 << 20))
    cache = Cache(tmp_path)
    response = MagicMock()
    response.__enter__.return_value = response
    get = Mock(return_value=response)
    monkeypatch.setattr(local_products.requests, "get", get)
    record = {"fileSetName": "one", "optical_element": "F062"}
    monkeypatch.setattr(
        discovery, "observation", lambda key: dict(record, fileSetName=key)
    )
    manifest = {"file_set": "one", "uri": "one/one_preview.png", "size": 6}
    monkeypatch.setattr(discovery, "public_product", lambda key, kind: manifest)
    return cache, record, manifest, get, response


def test_distinct_preview_and_input_digests_and_verified_hit(archive):
    cache, _, manifest, get, response = archive
    source = io.BytesIO()
    Image.new("RGB", (1200, 600), "navy").save(source, "PNG")
    data = source.getvalue()
    manifest["size"] = len(data)
    response.iter_content.return_value = (data[:15], data[15:])
    first, png = local_products.preview(cache, "one")
    second, reused = local_products.preview(cache, "one")
    get.assert_called_once_with(
        roman.ENDPOINT,
        params={"product_name": manifest["uri"]},
        stream=True,
        headers={"Accept-Encoding": "identity"},
        timeout=(10, 60),
    )
    assert png.data == reused.data
    assert Image.open(io.BytesIO(png.data)).size == (1024, 512)
    assert json.loads(first)["preview_sha256"] == hashlib.sha256(png.data).hexdigest()
    assert json.loads(second)["input"]["sha256"] == hashlib.sha256(data).hexdigest()
    assert json.loads(second)["input"]["reused"]


@pytest.mark.parametrize("size", [0, -1, True, LIMITS["preview"] + 1])
def test_bad_manifest_never_opens_transfer(archive, size):
    cache, _, manifest, get, _ = archive
    manifest["size"] = size
    with pytest.raises(ProductError, match="size"):
        local_products.preview(cache, "one")
    get.assert_not_called()
    assert cache.status()["product_count"] == 0


@pytest.mark.parametrize(
    "chunks,reason",
    [
        ([b"one"], "incomplete"),
        ([b"1234", b"567"], "advertised size"),
        ([b"remote"], "damaged"),
    ],
)
def test_partial_or_wrong_preview_leaves_no_blobs(archive, chunks, reason):
    cache, _, _, _, response = archive
    response.iter_content.return_value = chunks
    with pytest.raises(ProductError, match=reason):
        local_products.preview(cache, "one")
    assert list(cache.root.iterdir()) == [cache.root / ".lock"]


def test_bad_parquet_not_published(archive):
    cache, _, _, _, response = archive
    response.iter_content.return_value = [b"remote"]
    with pytest.raises(ProductError, match="damaged"):
        local_products.query(cache, "one", None, 1)
    assert cache.lookup("catalog", "one") is None


@pytest.mark.parametrize("second_band", ["F062", "GRISM", "F999", None])
def test_matching_requires_distinct_imaging_bands_before_fetch(
    archive, monkeypatch, second_band
):
    cache, _, _, get, _ = archive
    monkeypatch.setattr(
        discovery,
        "observation",
        lambda key: {"optical_element": "F062" if key == "one" else second_band},
    )
    with pytest.raises(CatalogInputError, match="distinct"):
        local_products.match(cache, "one", "two", 0.3, 5)
    get.assert_not_called()


def test_matching_rejects_identical_catalog_bytes(archive):
    cache, _, _, get, _ = archive
    for key, band in (("one", "F062"), ("two", "F158")):

        def publish(path, key=key, band=band):
            path.write_bytes(b"same")
            return {"observation": {"fileSetName": key, "optical_element": band}}

        cache.get("catalog", key, 4, publish)
    with pytest.raises(CatalogInputError, match="same catalog"):
        local_products.match(cache, "one", "two", 0.3, 5)
    get.assert_not_called()


@pytest.mark.parametrize(
    "metadata",
    [
        {"optical_element": "GRISM"},
        {"optical_element": "PRISM"},
        {"dataset_category": "skycell"},
    ],
)
def test_non_imaging_field_refused_before_range_read(archive, metadata):
    cache, record, _, get, _ = archive
    record.update(metadata)
    with pytest.raises(local_imaging.ImageInputError, match="individual"):
        local_imaging.image(cache, "one")
    get.assert_not_called()
