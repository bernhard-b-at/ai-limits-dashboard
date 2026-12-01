"""UI messages shared by the web server and the optional Pi display."""

import json
import locale
from pathlib import Path

def unique_keys(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"Duplicate translation key: {key}")
        value[key] = item
    return value


CATALOG = json.loads(Path(__file__).with_name("languages.json").read_text(encoding="utf-8"),
                     object_pairs_hook=unique_keys)
MESSAGES = {code: entry["messages"] for code, entry in CATALOG.items()}
NAMES = {code: entry["name"] for code, entry in CATALOG.items()}
RTL = tuple(code for code, entry in CATALOG.items() if entry["direction"] == "rtl")
LANGUAGE_ALIASES = {"iw": "he", "in": "id"}


def resolve_language(code):
    code = str(code).replace("_", "-").lower()
    if code == "auto":
        code = (locale.getlocale()[0] or "en").replace("_", "-").lower()
    parts = code.split("-")
    if parts[0] == "zh":
        for script, known in (("hans", "zh-Hans"), ("hant", "zh-Hant")):
            if script in parts[1:]:
                return known
        return "zh-Hant" if any(p in ("hant", "tw", "hk", "mo") for p in parts[1:]) else "zh-Hans"
    primary = LANGUAGE_ALIASES.get(parts[0], parts[0])
    return primary if primary in MESSAGES else "en"


def message(code, key):
    return MESSAGES[resolve_language(code)].get(key) or MESSAGES["en"][key]


def browser_script():
    data = json.dumps({"names": NAMES, "messages": MESSAGES, "rtl": RTL, "aliases": LANGUAGE_ALIASES},
                     ensure_ascii=True, separators=(",", ":"))
    script = Path(__file__).with_name("languages.js").read_text(encoding="utf-8")
    return "const languageData = " + data + ";\n" + script
