"""Convert a SARIT TEI P5 XML text into Markdown.

SARIT texts are critical editions: besides the text they carry an apparatus of notes, editorial
insertions and deletions, and page and line breaks of the printed edition and of manuscripts.
The conversion keeps the text readable and keeps what a reader needs to cite it:

- verses (``lg``/``l``) keep their line structure, using Markdown hard breaks;
- ``note`` elements become Markdown footnotes (``[^1]``), so the apparatus stays out of the way;
- ``supplied`` text is shown in ⟨angle brackets⟩ and ``surplus`` text in {braces};
- page breaks of the base edition (the one used most often in the file) are marked ``[p. n]``;
  manuscript folio breaks and line breaks are omitted;
- ``lb break="no"`` joins the two halves of a word split across lines;
- base-text quotations (``quote``) are blockquotes, which separates root verses from commentary.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Dict, List, Optional

from lxml import etree

TEI = "{http://www.tei-c.org/ns/1.0}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
NS = {"t": "http://www.tei-c.org/ns/1.0"}

# Sentinels for line breaks, resolved after the whole inline run has been assembled.
LB = "\x00LB\x00"
NB = "\x00NB\x00"

# Elements that start a block (paragraph, verse, heading, …) rather than flowing inline.
BLOCKS = {
    "div", "p", "ab", "lg", "l", "head", "label", "list", "item", "table", "row", "epigraph", "trailer",
    "front", "back", "body", "text", "titlePage", "titlePart", "docTitle", "docAuthor", "docImprint", "docDate",
    "argument", "closer", "opener", "byline", "cit", "bibl", "listBibl", "sp", "speaker", "listApp",
}
IGNORED = {
    "anchor", "milestone", "cb", "fw", "figure", "teiHeader", "gap_block",
    "listTranspose", "transpose", "witDetail", "graphic", "figDesc",
}


def local(el: etree._Element) -> str:
    tag = el.tag
    return tag.split("}", 1)[1] if isinstance(tag, str) and "}" in tag else (tag if isinstance(tag, str) else "")


def esc(text: str) -> str:
    """Escape characters that Markdown or HTML would otherwise interpret."""
    return (
        text.replace("\\", "\\\\")
        .replace("*", "\\*")
        .replace("_", "\\_")
        .replace("`", "\\`")
        .replace("[", "\\[")
        .replace("]", "\\]")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def squash(text: str) -> str:
    """Resolve line-break sentinels and collapse whitespace."""
    text = re.sub(r"\s*" + re.escape(NB) + r"\s*", "", text)
    text = text.replace(LB, " ")
    text = re.sub(r"[ \t\r\n ]+", " ", text)
    return text.strip()


class TeiConverter:
    def __init__(self, root: etree._Element):
        self.root = root
        self._strip_comments(root)
        self.notes: List[str] = []
        self.base_edition = self._base_edition()

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _strip_comments(root: etree._Element) -> None:
        """Remove XML comments and processing instructions, keeping the text that follows them."""
        for node in list(root.iter(etree.Comment, etree.ProcessingInstruction)):
            parent = node.getparent()
            if parent is None:
                continue
            if node.tail:
                prev = node.getprevious()
                if prev is not None:
                    prev.tail = (prev.tail or "") + node.tail
                else:
                    parent.text = (parent.text or "") + node.tail
            parent.remove(node)

    def _base_edition(self) -> str:
        """The page-break key (``ed``/``edRef`` value, or '') used most often in the text."""
        counts: Counter = Counter()
        for pb in self.root.iter(TEI + "pb"):
            counts[pb.get("ed") or pb.get("edRef") or ""] += 1
        return counts.most_common(1)[0][0] if counts else ""

    @staticmethod
    def script(root: etree._Element) -> str:
        """``devanagari`` or ``romanized``, from the characters of the text itself.

        Not from ``xml:lang``: some SARIT texts in Devanāgarī carry no language tag.
        """
        text = root.find(f".//{TEI}text")
        if text is None:
            return "romanized"
        sample = "".join(text.itertext())
        devanagari = len(re.findall(r"[\u0900-\u097F]", sample))
        latin = len(re.findall(r"[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]", sample))
        return "devanagari" if devanagari > latin else "romanized"

    # ------------------------------------------------------------------ inline

    def inline(self, el: etree._Element, with_tail: bool = True) -> str:
        """Convert an element (and optionally its tail text) to inline Markdown."""
        tag = local(el)
        out = ""
        if tag in IGNORED:
            pass
        elif tag == "lb":
            out = NB if el.get("break") == "no" else LB
        elif tag == "pb":
            out = self._pagebreak(el)
        elif tag == "note":
            out = self._note(el)
            # "[^1]:" at the start of a line would be read as a footnote definition.
            if out and el.tail and el.tail.lstrip().startswith(":"):
                out += " "
        elif tag == "choice":
            out = self._choice(el)
        elif tag == "app":
            out = self._app(el)
        elif tag == "subst":
            out = self._subst(el)
        elif tag in {"caesura", "space"}:
            out = " "
        elif tag == "c":
            out = ""
        elif tag == "stage":
            inner = squash(self._children(el))
            out = f" *({inner})* " if inner else ""
        elif tag == "del":
            out = self._wrap(el, "{", "}")
        elif tag == "gap":
            out = "[…]"
        elif tag == "supplied":
            out = self._wrap(el, "⟨", "⟩")
        elif tag == "surplus":
            out = self._wrap(el, "{", "}")
        elif tag == "hi":
            rend = el.get("rend", "")
            inner = self._children(el)
            if rend == "bold" and inner.strip():
                out = f"**{inner.strip()}**"
            elif rend in {"italic", "it", "i"} and inner.strip():
                out = f"*{inner.strip()}*"
            else:
                out = inner
        elif tag in {"emph", "foreign", "title"} and el.get(XML_LANG, "")[:2] != "sa":
            inner = self._children(el)
            out = f"*{inner.strip()}*" if inner.strip() else inner
        else:
            out = self._children(el)
        if with_tail and el.tail:
            out += esc(el.tail)
        return out

    def _children(self, el: etree._Element) -> str:
        parts = [esc(el.text)] if el.text else []
        for ch in el:
            parts.append(self.inline(ch))
        return "".join(parts)

    def _choice(self, el: etree._Element) -> str:
        """Show the corrected / regularised / expanded reading; keep the other as a footnote."""
        pairs = [("corr", "sic", "sic"), ("reg", "orig", "orig."), ("expan", "abbr", "abbr.")]
        for shown, other, label in pairs:
            keep, drop = el.find(TEI + shown), el.find(TEI + other)
            if keep is not None:
                text = self._children(keep)
                if drop is not None:
                    detail = squash(self._children(drop))
                    if detail:
                        self.notes.append(f"{label}: {detail}")
                        text += f"[^{len(self.notes)}]"
                return text
        return self._children(el)

    def _app(self, el: etree._Element) -> str:
        """Critical apparatus: the lemma stays in the text, the readings become a footnote."""
        lem = el.find(TEI + "lem")
        readings = []
        for rdg in el.findall(TEI + "rdg"):
            text = squash(self._children(rdg))
            wit = (rdg.get("wit") or "").replace("#", "").strip()
            if text or wit:
                readings.append(f"{wit}: {text}".strip(": ") if wit and text else (text or wit))
        text = self._children(lem) if lem is not None else ""
        if lem is not None and lem.get("wit"):
            readings.insert(0, f"lem. {(lem.get('wit') or '').replace('#', '')}")
        if readings:
            self.notes.append("; ".join(readings))
            text += f"[^{len(self.notes)}]"
        return text

    def _subst(self, el: etree._Element) -> str:
        """A correction in the source: the added text is shown, the deleted text is a footnote."""
        add, dele = el.find(TEI + "add"), el.find(TEI + "del")
        text = self._children(add) if add is not None else ""
        if dele is not None:
            detail = squash(self._children(dele))
            if detail:
                self.notes.append(f"del.: {detail}")
                text += f"[^{len(self.notes)}]"
        return text

    def _wrap(self, el: etree._Element, left: str, right: str) -> str:
        inner = self._children(el)
        return f"{left}{inner}{right}" if inner.strip() else inner

    def _pagebreak(self, el: etree._Element) -> str:
        key = el.get("ed") or el.get("edRef") or ""
        n = el.get("n", "").strip()
        if key != self.base_edition or not n or el.get("rend") == "margin":
            return ""
        return f" `[p. {n}]` "

    def _note(self, el: etree._Element) -> str:
        text = squash(self._children(el))
        if not text:
            return ""
        self.notes.append(text)
        return f"[^{len(self.notes)}]"

    # ------------------------------------------------------------------ blocks

    def flow(self, el: etree._Element, depth: int, out: List[str], prefix: str = "") -> None:
        """Append the blocks found in ``el`` (its text, inline children and block children) to ``out``."""
        buf: List[str] = [esc(el.text)] if el.text else []

        def flush() -> None:
            text = squash("".join(buf))
            buf.clear()
            if text:
                out.append(prefix + text)

        for ch in el:
            tag = local(ch)
            if tag in BLOCKS or (tag in {"quote", "q"} and self._has_blocks(ch)):
                flush()
                self.block(ch, depth, out, prefix)
                if ch.tail:
                    buf.append(esc(ch.tail))
            else:
                buf.append(self.inline(ch))
        flush()

    @staticmethod
    def _has_blocks(el: etree._Element) -> bool:
        return any(local(c) in BLOCKS for c in el)

    def block(self, el: etree._Element, depth: int, out: List[str], prefix: str = "") -> None:
        tag = local(el)
        if tag in IGNORED:
            return
        if tag == "div":
            self.flow(el, depth + 1, out, prefix)
        elif tag == "head":
            text = squash(self._children(el))
            if text:
                out.append(f"{'#' * min(max(depth + 1, 2), 6)} {text}")
        elif tag == "speaker":
            text = squash(self._children(el))
            if text:
                out.append(f"{prefix}**{text}**")
        elif tag == "listApp":
            for app in el.iter(TEI + "app"):
                readings = []
                for rdg in app.findall(TEI + "rdg"):
                    wit = (rdg.get("wit") or "").replace("#", "").strip()
                    text = squash(self._children(rdg))
                    readings.append(f"{wit}: {text}" if wit and text else (text or wit))
                if readings:
                    label = (app.get("n") or "").strip()
                    out.append(f"{prefix}- {label + ': ' if label else ''}{'; '.join(readings)}")
        elif tag == "label":
            text = squash(self._children(el))
            if text:
                out.append(f"{prefix}**{text}**")
        elif tag == "lg":
            self._verse(el, depth, out, prefix)
        elif tag == "l":
            text = squash(self._children(el))
            if text:
                out.append(prefix + text)
        elif tag == "list":
            for item in el:
                if local(item) == "item":
                    text = squash(self._children(item))
                    if text:
                        out.append(f"{prefix}- {text}")
        elif tag == "table":
            self._table(el, out, prefix)
        elif tag in {"quote", "q"}:
            self.flow(el, depth, out, "> ")
        elif tag == "trailer":
            text = squash(self._children(el))
            if text:
                out.append(f"{prefix}*{text}*")
        elif tag == "epigraph":
            self.flow(el, depth, out, prefix)
        else:
            # p, front, back, body, text, titlePage, …
            self.flow(el, depth, out, prefix)

    def _verse(self, el: etree._Element, depth: int, out: List[str], prefix: str) -> None:
        lines: List[str] = []

        def flush() -> None:
            if lines:
                out.append(prefix + ("  \n" + prefix).join(lines))
                lines.clear()

        pending = ""
        for ch in el:
            tag = local(ch)
            if tag == "l":
                text = squash(pending + self._children(ch))
                pending = ""
                if text:
                    lines.append(text)
                if ch.tail and ch.tail.strip():
                    pending = esc(ch.tail)
            elif tag == "lg":
                flush()
                self._verse(ch, depth, out, prefix)
            elif tag in BLOCKS:
                flush()
                self.block(ch, depth, out, prefix)
            else:
                piece = self.inline(ch)
                if lines:
                    lines[-1] = squash(lines[-1] + piece)
                else:
                    pending += piece
        if pending.strip():
            lines.append(squash(pending))
        flush()

    def _table(self, el: etree._Element, out: List[str], prefix: str) -> None:
        rows = []
        for row in el.iter(TEI + "row"):
            cells = [squash(self._children(c)).replace("|", "\\|") for c in row if local(c) == "cell"]
            if cells:
                rows.append(cells)
        if not rows:
            return
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
        lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
        out.append("\n".join(prefix + ln for ln in lines))

    # ------------------------------------------------------------------ whole text

    def to_markdown(self) -> str:
        blocks: List[str] = []
        text = self.root.find(f".//{TEI}text")
        if text is None:
            return ""
        self.flow(text, 0, blocks)
        body = "\n\n".join(b for b in blocks if b.strip())
        body = re.sub(r"\n{3,}", "\n\n", body)
        # Footnote definitions go at the end, one line each (note text is already flattened).
        notes = "\n".join(f"[^{i}]: {n}" for i, n in enumerate(self.notes, 1))
        return body + ("\n\n" + notes if notes else "") + "\n"


def text_of(el: Optional[etree._Element]) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip() if el is not None else ""


def header_metadata(root: etree._Element) -> Dict[str, object]:
    """Contributors, funder, licence and source edition from the TEI header."""
    meta: Dict[str, object] = {}

    contributors: List[str] = []
    for resp in root.xpath("//t:teiHeader//t:titleStmt/t:respStmt", namespaces=NS):
        what = text_of(resp.find(f"{TEI}resp"))
        who = text_of(resp.find(f"{TEI}name")) or text_of(resp.find(f"{TEI}persName"))
        if what and who:
            item = f"{what}: {who}"
            if item not in contributors:
                contributors.append(item)
    if contributors:
        meta["contributors"] = contributors

    funder = text_of(root.find(f".//{TEI}titleStmt/{TEI}funder"))
    if funder:
        meta["funder"] = funder

    pub = root.find(f".//{TEI}publicationStmt")
    if pub is not None:
        pub_text = text_of(pub)
        licence = licence_of(pub_text)
        if licence:
            meta["licence"], meta["licence_url"] = licence
        c = re.search(r"Copyright (?!Notice)[^.]*?(?=Distributed|$)", pub_text)
        if not c:  # e.g. "Copyright 2017 Dr. Dhaval Patel Distributed by …": the title "Dr." contains a full stop
            c = re.search(r"Copyright (?!Notice).{0,100}?(?=\s+Distributed)", pub_text)
        if c:
            meta["copyright"] = c.group(0).strip().rstrip(".:")

    # Source edition: editor, title, place: publisher, year (edition; series).
    sd = root.find(f".//{TEI}sourceDesc")
    described = describe_edition(sd) if sd is not None else ""
    if not described and sd is not None:
        # No structured bibliography: use the description as it is, cut at a word boundary.
        raw = text_of(sd)
        if raw:
            described = raw if len(raw) <= 300 else raw[:300].rsplit(" ", 1)[0] + " …"
    if described:
        meta["source_edition"] = described
    return meta


def header_authors(root: etree._Element) -> str:
    seen: List[str] = []
    for a in root.xpath("//t:teiHeader//t:titleStmt/t:author", namespaces=NS):
        name = text_of(a)
        if name and name not in seen:
            seen.append(name)
    return "; ".join(seen)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" :>.,;")


def describe_edition(sd: etree._Element) -> str:
    """Describe the printed edition a text is based on, from the first ``bibl``/``biblStruct`` in sourceDesc."""
    node = sd.find(f"{TEI}biblStruct")
    if node is not None:
        mono = node.find(f"{TEI}monogr")
        if mono is None:
            return ""
        series_parent = node
    else:
        node = sd.find(f"{TEI}bibl")
        if node is None:
            return ""
        mono = series_parent = node

    titles = [_clean(text_of(t)) for t in mono.findall(f"{TEI}title") if t.get("level") != "s"]
    editors = [_clean(text_of(e)) for e in mono.findall(f"{TEI}editor")]
    imprint = mono.find(f"{TEI}imprint")
    scope = imprint if imprint is not None else mono
    place = _clean(text_of(scope.find(f"{TEI}pubPlace"))) or _clean(text_of(scope.find(f"{TEI}address")))
    publisher = _clean(text_of(scope.find(f"{TEI}publisher")))
    date = _clean(text_of(scope.find(f"{TEI}date")))
    edition = _clean(text_of(mono.find(f"{TEI}edition")))
    series = series_parent.find(f"{TEI}series")
    series_text = ""
    if series is not None:
        st = _clean(text_of(series.find(f"{TEI}title")))
        sn = _clean(text_of(series.find(f"{TEI}biblScope")))
        series_text = f"{st} {sn}".strip() if st else _clean(text_of(series))

    parts = []
    if editors:
        parts.append(f"{' and '.join(e for e in editors if e)} (ed.)")
    if titles:
        parts.append(". ".join(t.rstrip(".") for t in titles if t))
    imprint_text = ", ".join(x for x in [": ".join(y for y in [place, publisher] if y), date] if x)
    if imprint_text:
        parts.append(imprint_text)
    line = ". ".join(parts)
    extra = "; ".join(x for x in [edition, series_text] if x)
    return f"{line} ({extra})" if extra and line else line


CC_KINDS = {"Attribution-ShareAlike": "BY-SA", "Attribution": "BY", "Attribution-NonCommercial": "BY-NC",
            "Attribution-NonCommercial-ShareAlike": "BY-NC-SA", "Attribution-NoDerivatives": "BY-ND"}


def licence_of(pub_text: str):
    """(name, url) of the licence stated in a publicationStmt, in the long or the short form, or None."""
    m = re.search(r"Creative Commons ([A-Za-z\- ]+?) (\d\.\d)", pub_text)
    if m:
        kind = CC_KINDS.get(m.group(1).strip(), m.group(1).strip())
        version = m.group(2)
    else:
        m = re.search(r"\bCC[ -](BY(?:-NC)?(?:-SA|-ND)?)[ -](\d\.\d)", pub_text)
        if not m:
            if re.search(r"\bMIT [Ll]icen[cs]e\b", pub_text):
                return "MIT", "https://opensource.org/license/mit"
            return None
        kind, version = m.group(1), m.group(2)
    return f"CC {kind} {version}", f"https://creativecommons.org/licenses/{kind.lower()}/{version}/"
