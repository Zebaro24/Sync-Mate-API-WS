"""Озвучки со страницы тайтла: язык по флажку, версия фильма по data-атрибутам."""

import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Tag

from app.modules.rezka.schemas import Voice

_VERSIONS = (("c", "camrip"), ("a", "ads"), ("d", "director"))
_KEY_RE = re.compile(r"^(\d{1,9})(c?a?d?)$")


def _language(item: Tag, name: str) -> tuple[str, str]:
    flag = item.select_one("img")
    if flag is not None:
        code = urlsplit(str(flag.get("src") or "")).path.rpartition("/")[2].partition(".")[0].lower()
        return str(flag.get("title") or flag.get("alt") or "").strip(), code
    if name.lower().startswith("оригинал"):
        return "Оригинал", ""
    return "Русский", "ru"  # сайт русский: флажок он ставит только у остальных


def parse_voices(soup: BeautifulSoup) -> list[Voice]:
    voices: dict[str, Voice] = {}
    for item in soup.select(".b-translator__item[data-translator_id]"):
        translator = int(str(item["data-translator_id"]))
        key = f"{translator}" + "".join(letter for letter, flag in _VERSIONS if item.get(f"data-{flag}") == "1")
        name = " ".join(item.get_text(" ", strip=True).split()) or f"Озвучка {translator}"
        language, country = _language(item, name)
        premium = "b-prem_translator" in (item.get("class") or [])
        voices.setdefault(
            key, Voice(key=key, id=translator, name=name, language=language, country=country, premium=premium)
        )
    return list(voices.values())


def split_key(key: str) -> tuple[int, dict[str, int]]:
    """«80d» -> (80, флаги версии, как их шлёт сам сайт)."""
    match = _KEY_RE.match(key)
    if match is None:
        raise ValueError(f"bad voice key: {key!r}")
    letters = match.group(2)
    return int(match.group(1)), {f"is_{flag}": int(letter in letters) for letter, flag in _VERSIONS}
