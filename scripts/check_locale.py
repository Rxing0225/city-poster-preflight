"""Offline fixture checks; not a renderer, language reviewer or fact checker."""
import argparse
import json
from pathlib import Path
import re
import unicodedata as ud

LOCALE = re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*")
RTL_SCRIPT = {"Arab", "Hebr", "Thaa", "Nkoo", "Adlm", "Rohg", "Syrc", "Samr", "Mand"}
RTL_LANG = {"ar", "fa", "he", "ur", "dv", "ps", "yi", "sd", "ug", "ckb"}
BAD_BIDI = {"LRE", "RLE", "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"}
MARKS = {"\u200e", "\u200f", "\u061c"}
ROOT = Path(__file__).resolve().parents[1]
COORDS = re.compile(r"(\d{1,2})°(\d{2})′([NS]) (\d{1,3})°(\d{2})′([EW])", re.ASCII)

def valid_coordinates(value):
    m = COORDS.fullmatch(value) if isinstance(value, str) else None
    if not m:
        return False
    lat, lm, _, lon, om, _ = m.groups()
    lat, lm, lon, om = map(int, (lat, lm, lon, om))
    return lm < 60 and om < 60 and (60*lat+lm) <= 5400 and (60*lon+om) <= 10800

def validate(row):
    errors = []
    tag = row.get("locale", "")
    if not isinstance(tag, str) or not LOCALE.fullmatch(tag):
        errors.append("missing or malformed locale shape (not a registry check)")
        tag = ""
    parts = tag.split("-")
    scripts = [x.title() for x in parts[1:] if len(x) == 4 and x.isalpha()]
    base = parts[0].lower()
    # Known cases only. Unknown scripts/locales require manual review.
    direction = "rtl" if scripts and scripts[0] in RTL_SCRIPT else "ltr" if scripts and scripts[0] in {"Latn", "Jpan", "Hans", "Hant", "Cyrl", "Kore"} else "rtl" if not scripts and base in RTL_LANG else "ltr" if not scripts and base in {"zh", "ja", "ko", "fr", "en", "pt", "es", "de", "th", "hi", "ru"} else None
    if row.get("direction") not in {"ltr", "rtl"} or (direction and row.get("direction") != direction):
        errors.append("text direction mismatch")
    for key in ("city", "spot", "headline"):
        value = row.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{key}: missing or empty")
            continue
        if ud.normalize("NFC", value) != value:
            errors.append(f"{key}: normalize to NFC")
        if any(ch in MARKS or ud.category(ch) in {"Cc", "Cs", "Zl", "Zp"} or ud.bidirectional(ch) in BAD_BIDI or ch == "\ufffd" for ch in value):
            errors.append(f"{key}: control, invalid glyph or hard line break")
    if row.get("edition") != "B":
        errors.append("expected the copy-bearing B edition")
    if (row.get("coordinates") is not None or row.get("review") == "release-ready") and not valid_coordinates(row.get("coordinates")):
        errors.append("invalid or missing WGS84 display coordinates")
    if row.get("review") == "release-ready":
        for field in ("source", "coordinate_source", "copy_review", "raster_review", "png_sha256"):
            if not row.get(field):
                errors.append(f"missing release evidence: {field}")
        if not re.fullmatch(r"[a-fA-F0-9]{64}", str(row.get("png_sha256", ""))):
            errors.append("invalid raster SHA-256")
    return errors

def smoke(rows):
    assert all(not validate(x) for x in rows)
    ar = next(x for x in rows if x["locale"] == "ar-AE")
    fr = next(x for x in rows if x["locale"] == "fr-CA")
    assert validate(dict(ar, direction="ltr"))
    assert validate(dict(fr, city="Montre\u0301al"))
    assert validate(dict(ar, headline="\u202e" + ar["headline"]))
    assert validate(dict(fr, headline=" "))
    assert validate(dict(ar, review="release-ready"))
    assert valid_coordinates("33°52′S 151°13′E")
    assert valid_coordinates("90°00′N 180°00′W")
    assert not valid_coordinates("90°01′N 180°00′W")
    assert not valid_coordinates("25°13′N 055°60′E")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, nargs="?", default=ROOT/"examples"/"locale-smoke-tests.json")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    rows = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
    if args.self_test:
        smoke(rows)
    failures = [(r.get("id"), validate(r)) for r in rows if validate(r)]
    for item, errors in failures:
        print(item + ": " + "; ".join(errors))
    print(f"{len(rows)-len(failures)}/{len(rows)} passed metadata checks. Visual and language approval not implied.")
    raise SystemExit(bool(failures))
