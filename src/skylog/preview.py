"""Bounded retrieval of public Roman WFI PNG previews."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import requests
from astroquery.mast import MastMissions

from .worker import ENDPOINT

MAX_PREVIEW_BYTES = 10 * 1024 * 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _manifest(file_set: str) -> tuple[str, int]:
    """Resolve exactly one public preview from the MAST product manifest."""
    products = MastMissions(mission="roman_wfi").get_product_list(file_set)
    name = f"{file_set}_preview.png"
    matches = [
        row
        for row in products
        if row["dataset"] == file_set
        and row["filename"] == name
        and row["access"] == "PUBLIC"
        and row["uri"] == f"{file_set}/{name}"
    ]
    if len(matches) != 1:
        raise ValueError("No unambiguous public Roman preview")
    try:
        size = int(matches[0]["size"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Invalid Roman preview size") from exc
    if not 0 < size <= MAX_PREVIEW_BYTES:
        raise ValueError("Roman preview exceeds the permitted size")
    return str(matches[0]["uri"]), size


def fetch_preview(
    conn, *, file_set: str, destination: Path, agent: str
) -> dict[str, str | int]:
    """Fetch a known observation's public PNG preview without overwriting files."""
    if not isinstance(file_set, str) or not file_set.strip():
        raise ValueError("file_set must be a non-empty string")
    if not isinstance(agent, str) or not 1 <= len(agent.strip()) <= 100:
        raise ValueError("agent must be 1–100 characters")
    destination = Path(destination)
    if destination.exists():
        raise ValueError("destination already exists")

    known = conn.execute(
        "SELECT 1 FROM observations WHERE observation_id = %s", (file_set,)
    ).fetchone()
    if known is None:
        raise ValueError("Unknown file set")

    uri, expected_size = _manifest(file_set)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=".skylog-preview-", dir=destination.parent
    )
    temporary = Path(temporary_name)
    size = 0
    prefix = bytearray()
    try:
        with (
            os.fdopen(fd, "wb") as output,
            requests.get(
                ENDPOINT,
                params={"product_name": uri},
                stream=True,
                timeout=(10, 45),
            ) as response,
        ):
            response.raise_for_status()
            for chunk in response.iter_content(chunk_size=256 * 1024):
                if not isinstance(chunk, bytes):
                    raise TypeError("preview stream must contain bytes")
                size += len(chunk)
                if size > MAX_PREVIEW_BYTES or size > expected_size:
                    raise ValueError("preview exceeds its permitted size")
                if len(prefix) < len(PNG_MAGIC):
                    prefix.extend(chunk[: len(PNG_MAGIC) - len(prefix)])
                output.write(chunk)
        if size != expected_size:
            raise ValueError(f"expected {expected_size} bytes, received {size}")
        if bytes(prefix) != PNG_MAGIC:
            raise ValueError("preview is not a PNG")

        try:
            # Linking the completed temporary file is an atomic exclusive create.
            os.link(temporary, destination)
        except FileExistsError as exc:
            raise ValueError("destination already exists") from exc
        temporary.unlink()
    finally:
        temporary.unlink(missing_ok=True)

    conn.execute(
        "INSERT INTO tool_log(agent,tool,succeeded) VALUES (%s,%s,%s)",
        (agent.strip(), "read_preview", True),
    )
    return {"file_set": file_set, "destination": str(destination), "size": size}
