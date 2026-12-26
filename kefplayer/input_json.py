"""Shared validation for user-selected JSON profiles and radio favorites."""

from typing import Any


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Doppelter JSON-Schlüssel. Datei auf widersprüchliche Angaben prüfen.")
        result[key] = value
    return result
