"""Download ClinOCR-Bench v1.0, the source of the borrowed pages, into data/raw/.

    uv run python -m evals.packets.fetch

The pages are synthetic clinical documents that were printed, damaged and scanned
(MIT license, see THIRD_PARTY.md). The release is pinned by checksum: a different file
stops the run instead of quietly changing the packets.
"""

from __future__ import annotations

import hashlib
import urllib.request
import zipfile
from pathlib import Path

URL = "https://github.com/ClinOCR-Bench/ClinOCR-Bench/releases/download/v1.0/ClinOCR-Bench-v1.0.zip"
SHA256 = "ce1d231138050abf7f458ba5e6bd75c6ee2f3832b72f22296843da4c5ba45457"
RAW = Path(__file__).resolve().parents[2] / "data" / "raw"
CLINOCR = RAW / "clinocr-bench"


def verify(data: bytes, expected: str = SHA256) -> None:
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise SystemExit(f"Checksum mismatch: expected {expected}, got {actual}")


def main() -> None:
    if CLINOCR.exists():
        print(f"Already there: {CLINOCR}")
        return
    RAW.mkdir(parents=True, exist_ok=True)
    archive = RAW / "clinocr-bench-v1.0.zip"
    if not archive.exists():
        with urllib.request.urlopen(URL, timeout=300) as response:
            archive.write_bytes(response.read())
    verify(archive.read_bytes())
    # Extract under a temporary name, so an interrupted run is not taken for a finished one.
    partial = CLINOCR.with_suffix(".partial")
    with zipfile.ZipFile(archive) as z:
        z.extractall(partial)
    partial.rename(CLINOCR)
    print(f"Extracted to {CLINOCR}")


if __name__ == "__main__":
    main()
