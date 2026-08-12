"""Offline knowledge base loader for DeepCare.

Loads structured clinical knowledge from JSON files at startup.
Sources: WHO IMCI, ETAT, malaria/dengue/TB guidelines, and regional disease patterns.
"""
from __future__ import annotations

import json
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"

_knowledge: dict | None = None
_synonyms: dict[str, str] | None = None


def _load_json(path: Path) -> dict | list:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def load_knowledge() -> dict:
    """Load and cache the knowledge base from data/knowledge.json."""
    global _knowledge
    if _knowledge is None:
        _knowledge = _load_json(DATA_DIR / "knowledge.json")
    return _knowledge


def load_synonyms() -> dict[str, str]:
    """Load and cache synonym map from data/synonyms.json."""
    global _synonyms
    if _synonyms is None:
        _synonyms = _load_json(DATA_DIR / "synonyms.json")
    return _synonyms


def get_conditions() -> list[dict]:
    """Return all condition entries from the knowledge base."""
    return load_knowledge().get("conditions", [])


def get_danger_signs() -> tuple[str, ...]:
    """Return WHO/IMCI danger sign phrases."""
    kb = load_knowledge()
    signs = kb.get("danger_signs", [])
    return tuple(signs)


def get_sources() -> list[str]:
    """Return list of knowledge source references."""
    return load_knowledge().get("sources", [])


def get_version() -> str:
    """Return knowledge base version string."""
    return load_knowledge().get("version", "unknown")


def expand_synonyms(text: str) -> str:
    """Append canonical terms for any synonym phrases found in text."""
    synonyms = load_synonyms()
    lower = text.lower()
    extras: list[str] = []
    for phrase, canonical in synonyms.items():
        if phrase in lower:
            extras.append(canonical)
    if extras:
        return text + " " + " ".join(extras)
    return text
