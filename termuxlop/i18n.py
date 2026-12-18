# SPDX-License-Identifier: GPL-3.0-only
"""Cached, local UTF-8 message catalogs. UI text is never a protocol value."""
from functools import lru_cache
import json
from pathlib import Path
import re
from string import Formatter
from types import MappingProxyType

_LOCALES = Path(__file__).resolve().with_name("locales")
_LOCALE = re.compile(r"[a-z]{2,3}(?:-[a-zA-Z0-9]{2,8})*")
_KEY = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+")
_FIELD = re.compile(r"[a-z][a-z0-9_]*")


class CatalogError(ValueError):
    """The canonical or requested catalog cannot be validated."""


def placeholders(message):
    fields = set()
    for _, name, spec, conversion in Formatter().parse(message):
        if name is not None:
            if not _FIELD.fullmatch(name) or spec or conversion is not None:
                raise CatalogError("Use simple named placeholders, e.g. {token}")
            fields.add(name)
    return fields


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise CatalogError(f"Duplicate message ID: {key}")
        result[key] = value
    return result


@lru_cache(maxsize=16)
def _load(directory, locale):
    path = directory / f"{locale}.json"
    try:
        catalog = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        if not isinstance(catalog, dict) or not catalog:
            raise CatalogError("Expected a non-empty object")
        for key, value in catalog.items():
            if not _KEY.fullmatch(key) or not isinstance(value, str) or not value:
                raise CatalogError(f"Invalid message: {key}")
            if any(not char.isprintable() and char not in "\n\t" for char in value):
                raise CatalogError(f"Unexpected control character: {key}")
            placeholders(value)
    except (OSError, ValueError) as exc:
        raise CatalogError(f"Invalid locale catalog {locale}: {exc}") from exc
    return MappingProxyType(catalog)


def validate(locale, *, directory=None, complete=False):
    """Check a catalog against English; raise on invalid/extra keys or fields."""
    if not isinstance(locale, str) or not _LOCALE.fullmatch(locale):
        raise CatalogError("Invalid locale name")
    directory = Path(directory) if directory is not None else _LOCALES
    canonical = _load(directory, "en")
    translated = _load(directory, locale)
    if translated.keys() - canonical.keys() or (complete and translated.keys() != canonical.keys()):
        raise CatalogError(f"Message IDs differ from English: {locale}")
    for key, message in translated.items():
        if placeholders(message) != placeholders(canonical[key]):
            raise CatalogError(f"Placeholder mismatch in {locale}: {key}")
    return translated


@lru_cache(maxsize=16)
def _optional(directory, locale):
    try:
        return validate(locale, directory=directory)
    except CatalogError:
        # Keep the application usable, including security prompts, with English.
        return {}


def t(locale, message_id, /, **values):
    canonical = _load(_LOCALES, "en")
    if message_id not in canonical:
        raise CatalogError(f"Unknown English message ID: {message_id}")
    message = canonical[message_id]
    if isinstance(locale, str) and locale != "en" and len(locale) <= 35 and _LOCALE.fullmatch(locale):
        message = _optional(_LOCALES, locale).get(message_id, message)
    if "{yes_key}" in message:
        values["yes_key"] = affirmative_answers(locale)[0]
    # Messages without fields may contain escaped literal braces.
    return message.format(**values)


def affirmative_answers(locale):
    """Existing CLI input tokens, deliberately independent of catalog data."""
    return ("a", "ano") if locale == "cs" else ("y", "yes")


def confirmation_token(locale):
    """Exact confirmation for remote mutations and key enrollment."""
    return "ANO" if locale == "cs" else "YES"
