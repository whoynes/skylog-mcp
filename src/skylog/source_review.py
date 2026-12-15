"""Read relevant public files on each use. Never execute remote code."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import requests

from .instruments import AREA, JEFF_REV, WFI_REV

WFI = "roman-wfi-tools"
TELEMETRY = [
    (
        WFI,
        WFI_REV,
        "src/roman_telem.py",
        "eb91b2734922f4dfec58d40f9c7a96ed5898e123a1fe312ce0aa24d4fdb2d930",
    ),
    (
        WFI,
        WFI_REV,
        "config/ACS_Attitude.txt",
        "e7235d7465a43ba0f4ff8a1662b69aa5c1d4e3fa3eaafe7260f417306cc40800",
    ),
]
FILTER = [
    (
        "JeffTools",
        JEFF_REV,
        "src/RomanTools/data/F184_us220240305_bandpasses.txt",
        "19caa31dfaa4503f0a518ceab886e7fa4f72da167052d8c611f36b5c487ef433",
    ),
    (
        "JeffTools",
        JEFF_REV,
        "src/RomanTools/data/skinny_us220240305_bandpasses.txt",
        "bfc8cb72edc12e031817245e952e26ea5e61d1965297c9a793eaee397020bc13",
    ),
    (
        WFI,
        WFI_REV,
        "src/roman_mast.py",
        "28f86df953b1f0e3f63edfc2995cff6bddfb9fd0fbc06fe4bf93fcf95c196ebd",
    ),
    (
        "JeffTools",
        JEFF_REV,
        "src/RomanTools/telescope/instrument/filter/image_filter.py",
        "b21510af0d22d485c8ae47583abae4b0ab1f618bc32903b8fa8f62fd114ce0ce",
    ),
    (
        "JeffTools",
        JEFF_REV,
        "notebooks/Example.ipynb",
        "caa03c7906f13296f6f931ae2788a919a113fad744acf99bfc3519c87adf3a59",
    ),
]
DIRECTORY = (
    "roman_technical_information/data/WideFieldInstrument/Imaging/EffectiveAreas"
)


def check(source):
    repo, pin, path, expected = source
    name = f"RomanSpaceTelescope/{repo}"
    review = {
        "pinned": f"https://github.com/{name}/blob/{pin}/{path}",
        "current": f"https://github.com/{name}/blob/HEAD/{path}",
        "expected_sha256": expected,
        "status": "unavailable",
    }
    try:
        with requests.get(
            f"https://raw.githubusercontent.com/{name}/HEAD/{path}",
            headers={"Cache-Control": "no-cache", "Accept-Encoding": "identity"},
            stream=True,
            allow_redirects=False,
            timeout=(3, 6),
        ) as response:
            if response.status_code != 200:
                return review
            digest = hashlib.sha256()
            remaining = 1024 * 1024
            for chunk in response.iter_content(65536):
                remaining -= len(chunk)
                if remaining < 0:
                    return review
                digest.update(chunk)
            review["current_sha256"] = digest.hexdigest()
            review["status"] = (
                "matched" if digest.hexdigest() == expected else "changed"
            )
    except requests.RequestException:
        pass
    return review


def reviewed(result):
    sources = TELEMETRY
    if "reference_file" in result:
        sources = FILTER + [
            (
                "roman-technical-information",
                AREA["revision"],
                f"{DIRECTORY}/{result['reference_file']}",
                result["reference_sha256"],
            )
        ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        result["source_review"] = {
            "checked_at": datetime.now(UTC).isoformat(),
            "files": list(pool.map(check, sources)),
        }
    return result
