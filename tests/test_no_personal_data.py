"""Repot ska inte innehålla någon riktig adress eller intern information."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Adressen som användes vid utvecklingen får aldrig hamna i repot.
FORBIDDEN = ("Dalkärrsleden", "162 71", "Vällingby")

TEXT_SUFFIXES = {
    ".py",
    ".json",
    ".md",
    ".yaml",
    ".yml",
    ".txt",
    ".html",
    ".cfg",
    ".ini",
    ".toml",
}


def test_no_personal_address_in_repo():
    offenders: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in TEXT_SUFFIXES:
            continue
        if ".git" in path.parts:
            continue
        if path.name in {"test_no_personal_data.py"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for needle in FORBIDDEN:
            if needle in text:
                offenders.append(f"{path.relative_to(ROOT)}: {needle}")

    assert not offenders, "Riktiga adresser i repot: " + ", ".join(offenders)
