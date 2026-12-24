"""Turning player names into comparable keys."""

import re
import unicodedata

_LETTERS = str.maketrans({
    "ł": "l", "Ł": "l", "ø": "o", "Ø": "o", "đ": "d", "Đ": "d", "ð": "d", "ß": "ss",
    "æ": "ae", "Æ": "ae", "œ": "oe", "ı": "i", "þ": "th", "ħ": "h",
})


def repair(text):
    """Undo UTF-8 text that was decoded with the wrong character set ("JoÃ£o" -> "João")."""
    for _ in range(3):
        if not text or not re.search("[ÃÂ]", text):
            break
        for codec in ("cp1252", "latin1"):
            try:
                text = text.encode(codec).decode("utf8")
                break
            except UnicodeError:
                continue
        else:
            break
    return text


def norm(text):
    """Lower case, no accents, single spaces: "Félix Auger-Aliassime" -> "felix auger aliassime"."""
    text = unicodedata.normalize("NFKD", (text or "").translate(_LETTERS))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"['’`´.]", "", text)).strip()


def key(text):
    """Order-free key, so "Zheng Qinwen" and "Qinwen Zheng" are equal."""
    return " ".join(sorted(norm(repair(text)).split()))


def slug(text):
    return norm(text).replace(" ", "-")
