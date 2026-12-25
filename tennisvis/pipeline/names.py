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


_ENGLISH = {None, "", "USA", "GBR", "IRL", "AUS", "CAN", "NZL", "RSA"}
_IRISH = """boyle brien bryant callaghan carroll cathain connell connor connors conor daly dea donnell donoghue donohue donovan doyle driscoll dwyer farrell
flaherty flynn gara gorman grady hagan halloran hanlon hara hare kane keefe keeffe kelly leary loughlin mahoney mahony malley mara meara neal neil neill regan
reilly riordan rourke ryan shannessy shaughnessy shea sullivan toole"""


def proper(name, ioc=None):
    """The capitals and apostrophes the archive leaves out: "Pat Mcenroe" -> "Pat McEnroe", "Alex Obrien" -> "Alex O'Brien", but Akiko Ohara of Japan stays."""
    name = re.sub(r"\bMc([a-z])(?=[a-z]{2})", lambda m: "Mc" + m[1].upper(), name)
    if ioc in _ENGLISH:
        name = re.sub(rf"(?<= )O({'|'.join(_IRISH.split())})$", lambda m: "O'" + m[1].capitalize(), name)
    return name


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
