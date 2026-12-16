"""Operator-controlled local capacity checks shared by planning and staging."""

import os
import shutil
from pathlib import Path


def cache_free_bytes():
    root = Path(os.getenv("SKYLOG_CACHE_DIR", "~/.cache/skylog")).expanduser().resolve()
    # A first-use cache may be absent. Inspect its future filesystem without mkdir.
    while not root.exists() and root != root.parent:
        root = root.parent
    if not root.is_dir():
        raise ValueError("Invalid cache directory")
    return shutil.disk_usage(root).free


def storage_limit(name, default):
    try:
        value = int(os.getenv(name, default))
    except ValueError:
        raise ValueError("Invalid worker storage limit") from None
    if value < 0:
        raise ValueError("Invalid worker storage limit")
    return value
