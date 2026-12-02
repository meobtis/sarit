"""Devanāgarī → IAST transliteration with Aksharamukha (https://www.aksharamukha.com/python).

Only characters of the Devanāgarī block are transliterated, so Markdown syntax, Latin text (such as
German or English notes), editorial marks and numbers outside Devanāgarī are left as they are.
The dandas ``।`` and ``॥`` are written ``|`` and ``||``, the convention of GRETIL and DSBC; Aksharamukha
would render them as ``.`` and ``..``. Errors of typing that would spoil the transliteration are mended here
only; the Devanāgarī files keep the source's spelling.
"""

from __future__ import annotations

import re
import warnings
from importlib import metadata
from typing import List

# Devanāgarī, Devanāgarī Extended, Vedic Extensions and the joiners, without the dandas (U+0964, U+0965).
RUN = re.compile(r"[ऀ-ॣ०-ॿ᳐-᳹꣠-ꣿ\u200c\u200d]+")
CHUNK = 20000  # runs per call to Aksharamukha
DEPENDENT = re.compile("[\u093E-\u094D\u0962\u0963]")
CONSONANT_END = re.compile("[\u0915-\u0939\u0958-\u095F]\u093C?$")
BETWEEN = re.compile(r"(?:[⟨⟩{}*\\()\[\]]|\[\^\d+\])+")  # editorial brackets, emphasis, footnote marks


def _process(text: str) -> str:
    with warnings.catch_warnings():
        # Aksharamukha 2.3 has invalid escape sequences in regular expressions that Python 3.12+ warns about.
        warnings.simplefilter("ignore", SyntaxWarning)
        from aksharamukha import transliterate
    return transliterate.process("Devanagari", "IAST", text)


def tool_version() -> str:
    return f"Aksharamukha {metadata.version('aksharamukha')}"


# The abbreviation sign is often typed as the Devanāgarī digit zero: "प्र० वा०". A zero beside a letter, and not
# part of a number, is that sign.
LETTERS = "\u0900-\u0963\u0971-\u097F"
ZERO_SIGN = re.compile(rf"(?<=[{LETTERS}])०(?![०-९])|(?<![०-९])०(?=[{LETTERS}])")
# A virāma typed next to a vowel sign ("ु्", "्ु") is an error of the source: Aksharamukha would write "_" or "ŭ".
STRAY_VIRAMA = re.compile("(?<=[\u093E-\u094C\u0962\u0963])\u094D+|\u094D+(?=[\u093E-\u094C\u0962\u0963])")
# Rows of a Markdown table, where the bar separates cells.
TABLE_ROW = re.compile(r"(?m)^(?:> |- |  )*\|.*\|[ \t]*$")

# The nukta is a typing artefact in Sanskrit texts: "गौड़" is gauḍa, "गाढ़" gāḍha, "स्फ़ुट" sphuṭa (Aksharamukha would
# read the last as "sfuṭa"). The precomposed letters U+0958 to U+095F are replaced by their base letter, and any
# remaining nukta (U+093C) is removed.
NUKTA = {
    "\u0958": "\u0915", "\u0959": "\u0916", "\u095A": "\u0917", "\u095B": "\u091C",
    "\u095C": "\u0921", "\u095D": "\u0922", "\u095E": "\u092B", "\u095F": "\u092F",
    # NFC composes these three letters with the nukta.
    "\u0929": "\u0928", "\u0931": "\u0930", "\u0934": "\u0933",
}
NUKTA_RE = re.compile("[" + "".join(NUKTA) + "\u093C]")


def devanagari_to_iast(text: str) -> str:
    """Transliterate the Devanāgarī in ``text`` to IAST, leaving everything else unchanged."""
    # Dandas as in GRETIL and DSBC (Aksharamukha writes "." and ".."), and the abbreviation sign ॰ as the
    # degree sign that SARIT's own Latin-script texts use ("naimitta°").
    # In a table the bars of the dandas are escaped, so that they do not divide a cell.
    text = TABLE_ROW.sub(lambda m: m.group(0).replace("।", "\\|").replace("॥", "\\|\\|"), text)
    text = text.replace("।", "|").replace("॥", "||").replace("॰", "°")
    text = ZERO_SIGN.sub("°", text)
    text = NUKTA_RE.sub(lambda m: NUKTA.get(m.group(0), ""), text)
    text = STRAY_VIRAMA.sub("", text)
    found = list(RUN.finditer(text))
    runs: List[str] = [m.group(0) for m in found]
    # A vowel sign or virāma that markup separates from its consonant ("क⟨ा⟩") is transliterated with a
    # carrier consonant, and the consonant before it loses its inherent "a": k⟨ā⟩, not ka⟨a⟩.
    split = [i for i, run in enumerate(runs) if DEPENDENT.match(run)]
    for i in split:
        runs[i] = "क" + runs[i]
    out: List[str] = []
    for i in range(0, len(runs), CHUNK):
        part = runs[i : i + CHUNK]
        # One run per line: a single call, and line breaks are not changed by the transliteration.
        result = _process("\n".join(part)).split("\n")
        if len(result) != len(part):
            raise RuntimeError("Aksharamukha changed the number of lines; cannot map the runs back")
        out.extend(result)
    for i in split:
        out[i] = out[i][1:]
        if i and CONSONANT_END.search(found[i - 1].group(0)) and out[i - 1].endswith("a"):
            between = text[found[i - 1].end() : found[i].start()]
            if BETWEEN.fullmatch(between):
                out[i - 1] = out[i - 1][:-1]
    it = iter(out)
    # Aksharamukha writes ळ as "l̤" (IAST writes ḷ) and puts a zero-width space after some accents.
    return RUN.sub(lambda _m: next(it).replace("l\u0324", "\u1E37").replace("\u200b", ""), text)


def capitalise(text: str) -> str:
    return text[:1].upper() + text[1:]
