"""Recognise Sanskrit metre, to find verses that SARIT encodes as prose (``p`` with ``lb``).

Many ``p`` elements end in a verse number but are commentary, so the number proves nothing. Lines are kept
as verse lines only when their syllables scan as anuṣṭubh, as a metre with equal quarters (the same pattern
of heavy and light syllables in each line), or as āryā.
"""

from __future__ import annotations

import re
from typing import List, Optional

_LONG_VOWELS = "आईऊॠॡएऐओऔ"
_LONG_SIGNS = "ाीूॄॣेैोौॉॊ"
_IAST_VOWEL = r"ai|au|[aāiīuūṛṝḷḹeo]"


def weights(line: str) -> List[str]:
    """``G`` (heavy) or ``L`` (light) for each syllable of a line in Devanāgarī or IAST."""
    syllables: List[str] = []
    cluster = 0

    def close() -> None:
        if cluster >= 2 and syllables:
            syllables[-1] = "G"

    if re.search("[\u0900-\u097f]", line):
        s = re.sub("[^\u0900-\u0963]", "", line).replace("़", "")
        i = 0
        while i < len(s):
            c = s[i]
            if "क" <= c <= "ह" or "क़" <= c <= "य़":
                if s[i + 1 : i + 2] == "्":
                    cluster += 1
                    i += 2
                    continue
                cluster += 1
                close()
                cluster = 0
                sign = s[i + 1 : i + 2]
                if sign and ("ा" <= sign <= "ौ" or sign in "ॢॣ"):
                    syllables.append("G" if sign in _LONG_SIGNS else "L")
                    i += 2
                else:
                    syllables.append("L")
                    i += 1
                continue
            if "ऄ" <= c <= "औ" or c in "ॠॡ":
                close()
                cluster = 0
                syllables.append("G" if c in _LONG_VOWELS else "L")
            elif c in "ंः" and syllables:
                syllables[-1] = "G"
            i += 1
    else:
        s = re.sub("[^a-zāīūṛṝḷḹṅñṭḍṇśṣṃḥ]", "", line.lower())
        for t in re.findall(_IAST_VOWEL + r"|[kgcjṭḍtdpb]h|.", s):
            if re.fullmatch(_IAST_VOWEL, t):
                close()
                cluster = 0
                syllables.append("L" if t in ("a", "i", "u", "ṛ", "ḷ") else "G")
            elif t in "ṃḥ":
                if syllables:
                    syllables[-1] = "G"
            else:
                cluster += 1
    if cluster and syllables:
        syllables[-1] = "G"
    return syllables


def _arya_half(w: List[str], sixth_short: bool) -> bool:
    """One half of an āryā: 7½ feet of four morae; the sixth foot of the second half is one short syllable."""
    feet = [4] * 5 + ([1] if sixth_short else [4]) + [4]
    i = 0
    for n, size in enumerate(feet):
        foot = []
        morae = 0
        while morae < size and i < len(w) - 1:
            morae += 2 if w[i] == "G" else 1
            foot.append(w[i])
            i += 1
        if morae != size:
            return False
        if size == 4 and n in (0, 2, 4, 6) and foot == ["L", "G", "L"]:
            return False
        if n == 5 and size == 4 and foot not in (["L", "G", "L"], ["L", "L", "L", "L"]):
            return False
    return i == len(w) - 1  # the final syllable counts as long


def metre(lines: List[str]) -> Optional[str]:
    """The kind of metre the lines scan as, or ``None``."""
    n = len(lines)
    if n not in (2, 4, 6):
        return None
    found = [weights(re.sub(r"\([^)]*\)", "", line)) for line in lines]
    sizes = [len(w) for w in found]
    if min(sizes) < 7 or max(sizes) > 46:
        return None
    if all(15 <= s <= 17 for s in sizes):
        good = sum(len(w) == 16 and w[12:15] == ["L", "G", "L"] for w in found)
        if good >= n - (1 if n > 2 else 0):
            return "anustubh"
    if max(sizes) - min(sizes) <= 1 and min(sizes) >= 11:
        common = max(set(sizes), key=sizes.count)
        same = [w for w in found if len(w) == common]
        if len(same) >= n - (1 if n >= 4 else 0) and len(same) > 1:
            differences = [sum(a != b for a, b in zip(same[0][:-1], w[:-1])) for w in same[1:]]
            allowed = 3 if common in (11, 12) and n == 4 else max(1, common // 11)
            if common in (22, 23, 24):
                allowed = 4  # two upajāti quarters: the first syllable of each is free
            if all(d <= allowed for d in differences):
                return "equal"
    if n == 2 and _arya_half(found[0], False) and (_arya_half(found[1], True) or _arya_half(found[1], False)):
        return "arya"
    return None
