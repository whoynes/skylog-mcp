from types import SimpleNamespace

import pytest

from skylog import preview

PNG = b"\x89PNG\r\n\x1a\n" + b"fixture"


class Conn:
    def __init__(self, known=True):
        self.known = known
        self.logged = []

    def execute(self, query, params):
        if query.startswith("SELECT"):
            return SimpleNamespace(fetchone=lambda: (1,) if self.known else None)
        self.logged.append((query, params))


class Response:
    def __init__(self, chunks):
        self.chunks = chunks

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size):
        return iter(self.chunks)


def install_manifest(monkeypatch, file_set="obs"):
    monkeypatch.setattr(
        preview,
        "MastMissions",
        lambda **kw: SimpleNamespace(
            get_product_list=lambda value: [
                {
                    "dataset": value,
                    "filename": f"{value}_preview.png",
                    "access": "PUBLIC",
                    "uri": f"{value}/{value}_preview.png",
                    "size": len(PNG),
                }
            ]
        ),
    )


def test_fetch_preview_validates_manifest_and_logs_success(tmp_path, monkeypatch):
    install_manifest(monkeypatch)
    monkeypatch.setattr(
        preview.requests, "get", lambda *args, **kwargs: Response([PNG])
    )
    conn = Conn()

    result = preview.fetch_preview(
        conn, file_set="obs", destination=tmp_path / "preview.png", agent="scout"
    )

    assert result["size"] == len(PNG)
    assert (tmp_path / "preview.png").read_bytes() == PNG
    assert conn.logged[-1][1] == ("scout", "read_preview", True)


def test_fetch_preview_rejects_bad_png_and_leaves_no_file(tmp_path, monkeypatch):
    install_manifest(monkeypatch)
    monkeypatch.setattr(
        preview.requests, "get", lambda *args, **kwargs: Response([b"x" * len(PNG)])
    )

    with pytest.raises(ValueError, match="not a PNG"):
        preview.fetch_preview(
            Conn(), file_set="obs", destination=tmp_path / "preview.png", agent="scout"
        )
    assert not (tmp_path / "preview.png").exists()


def test_fetch_preview_never_overwrites_existing_destination(tmp_path, monkeypatch):
    install_manifest(monkeypatch)
    monkeypatch.setattr(
        preview.requests, "get", lambda *args, **kwargs: Response([PNG])
    )
    destination = tmp_path / "preview.png"
    destination.write_bytes(b"original")

    with pytest.raises(ValueError, match="already exists"):
        preview.fetch_preview(
            Conn(), file_set="obs", destination=destination, agent="scout"
        )
    assert destination.read_bytes() == b"original"
