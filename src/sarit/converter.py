"""Convert a SARIT TEI P5 XML text into readable Markdown.

SARIT texts are critical editions: besides the text they carry an apparatus of notes, editorial
insertions and deletions, and page and line breaks of the printed edition and of manuscripts.
The Markdown keeps the text and its apparatus and leaves out what only locates it on a page:

- paragraphs are one line each; verses (``lg``/``l``) keep one line per verse line;
- ``note`` elements, apparatus readings and alternative spellings become Markdown footnotes;
- ``supplied`` text is shown in ⟨angle brackets⟩ and ``surplus`` text in {braces};
- page, folio and line numbers are left out, and a word they divide is joined;
- brackets that the source encodes as an attribute (``rend="brackets"``) are written back as brackets;
- where a reference code is the only carrier of a verse or section number, the number is written once at
  the end of the verse (``// 1.1.3 //``);
- quotations in prose (``quote``) and the blocks of base-text quotations are blockquotes, which separates
  root verses and sūtras from commentary.

Text is assembled in a raw form in which the converter's own markup (footnote marks, emphasis, breaks)
is held by private-use characters, and is escaped only when a block is finished (:func:`render`).
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from lxml import etree

from . import readable
from .meter import metre

TEI = "{http://www.tei-c.org/ns/1.0}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
NS = {"t": "http://www.tei-c.org/ns/1.0"}

# Private-use characters standing for markup and breaks until a block is finished.
FN_O, FN_C = "\ue000", "\ue001"  # around a footnote number
B_O, B_C = "\ue002", "\ue003"  # bold
I_O, I_C = "\ue004", "\ue005"  # italic
LB = "\ue010"  # line break of an edition or manuscript
NB = "\ue011"  # line break inside a word (break="no")
MARK = "\ue012"  # a page break or folio mark that has been removed
NUM_O, NUM_C = "\ue020", "\ue021"  # around the index of a removed reference code
# Brackets the source encodes as markup. They become real brackets in ``render``; until then the rules that
# look at the shape of the text pass over them, as they pass over the other markup.
R_O, R_C, S_O, S_C = "\ue030", "\ue031", "\ue032", "\ue033"
ROUND, SQUARE = (R_O, R_C), (S_O, S_C)
BRACKET_CHARS = {R_O: "(", R_C: ")", S_O: "[", S_C: "]"}
BRACKETS = R_O + R_C + S_O + S_C

FOOT = FN_O + r"\d+" + FN_C
TAG = rf"(?:{FOOT}|{NUM_O}\d+{NUM_C}|[{B_O}{B_C}{I_O}{I_C}{BRACKETS}])"

# What the ``rend`` of an element says was printed round it.
REND_BRACKETS = {"brackets": ROUND, "parentheses": ROUND, "squarebrackets": SQUARE}
# <span rend="k2"> is a square bracket, as the Jñānaśrīmitra header says. "k1", which the header does not
# describe, holds mostly "?" and short variant letters and is written as a round bracket.
SPAN_BRACKETS = {"k1": ROUND, "k2": SQUARE}
# Texts whose header says that bracketed references to other works were encoded as <ref cRef>.
BRACKETED_REFS = {
    "dharmottarapradipa", "vadanyayatika", "pramanavarttikaparisista-1", "pramanavarttikasvavrttitika",
    "nyayamanjari", "nyayavarttikatatparyatika", "vacaspati-tattvavaisaradi", "dvadasara_nayacakra",
    "nyayakumudacandra", "pramanamimamsa-and-vrtti", "siddhiviniscayatika",
}
# Texts whose header says that bracketed margin text of the manuscript was encoded as <add place="margin">.
BRACKETED_MARGIN = {"pramanavarttikasvavrttitika"}
# Prose punctuated with full stops, where a long paragraph can only be broken after one.
FULL_STOP_TEXTS = {"bana-kadambari", "trivikrama-nalacampu"}

# Invisible direction and zero-width characters (not the joiners U+200C and U+200D, which affect spelling),
# and two signs typed as private-use characters of a font: jihvāmūlīya and upadhmānīya.
CHARACTERS = {ord(c): None for c in "\u200b\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2060\ufeff"}
CHARACTERS.update({0xF131: "\u1cf5", 0xF132: "\u1cf6"})
# In two texts ञ was typed as न् with candrabindu, followed by an independent vowel: "ज्न्ँआन" is ज्ञान.
BROKEN_NYA = {"samanyadusana", "avayavinirakarana"}
MATRA = dict(zip("अआइईउऊऋएऐओऔ", ["", "ा", "ि", "ी", "ु", "ू", "ृ", "े", "ै", "ो", "ौ"]))
# Backslashes left in the source by an earlier conversion of the e-text.
ARTEFACTS = {
    "arunadatta-sarvangasundara": [("\\_", "")],  # a query mark of the encoder
    "vagbhata-rasaratnasamuccaya-comms": [("-\\-", "--")],
    "vatsyayana-nyayabhasya": [("\\\\", "//")],
}

# Letters, with the combining marks that belong to them.
LETTER = r"(?:[^\W\d_]|[\u0300-\u036f\u0900-\u0903\u093a-\u093c\u093e-\u094f\u0951-\u0957\u0962\u0963\u200c\u200d])"
# Dependent signs: no word begins with one.
DEPENDENT = r"[\u0900-\u0903\u093a-\u094f\u0955-\u0957\u0962\u0963]"
# Endings that cannot begin a word: the rest of a lemma quoted with "(i)ti" or "(i)tyādi".
ENCLITIC = (
    r"(?:त्या(?![गज])|त्ये|मित्य|मित्या|मिति|ति(?![\u0900-\u0963])|पि(?![\u0900-\u0963])|दिति|रिति|दि(?:ना)?(?![\u0900-\u0963]))"
)

# Elements that start a block (paragraph, verse, heading, …) rather than flowing inline.
BLOCKS = {
    "div", "p", "ab", "lg", "l", "head", "label", "list", "item", "table", "row", "epigraph", "trailer",
    "front", "back", "body", "text", "titlePage", "titlePart", "docTitle", "docAuthor", "docImprint", "docDate",
    "argument", "closer", "opener", "byline", "cit", "bibl", "listBibl", "sp", "speaker", "listApp",
}
IGNORED = {"anchor", "milestone", "cb", "fw", "teiHeader", "listTranspose", "transpose", "graphic"}


@dataclass
class Code:
    """A reference code removed from the text: the number it carries, if any."""

    number: str = ""  # e.g. "1.1.3"
    label: str = ""  # a section name that goes with the number ("Mātṛkā")
    other: str = ""  # a second numbering, kept after the number


@dataclass(frozen=True)
class Profile:
    """How the reference codes of one SARIT text are written."""

    pattern: str
    extend: bool = False  # a verse may continue in following paragraphs that carry no code
    parts: int = 0  # keep only this many parts of the number (the rest counts lines)
    trailing: bool = False  # the code follows its text


NUMBER = r"\d+(?:(?:\.-|[.\-,])\(?\d+\)?)*"
PROFILES: Dict[str, Profile] = {
    "carakasamhita": Profile(rf"Ca\.(?P<n>{NUMBER})\.?(?P<pada>[a-i]*)"),
    "susrutasamhita": Profile(rf"Su\.(?P<n>{NUMBER}v?)(?P<pada>[a-i]*)"),
    "astangasangraha": Profile(rf"AS\.[^\W\d_]+\.(?P<n>(?:Paribh\.)?{NUMBER})(?P<pada>[a-i]*)", extend=True),
    "astangahrdayasamhita": Profile(
        r"Ah\.(?P<n>\d+(?:\.\d+)*(?:-\d+)*(?:ū̆|ū)?(?:-?and-?\d+(?:-?ū̆)?(?:-\d+)*-?)?)(?P<pada>[a-i]*)"
    ),
    "kautalyarthasastra": Profile(rf"(?:KAZ|Kaz)[OU]?(?P<n>{NUMBER})(?P<pada>[a-i]*)"),
    "brahmapurana": Profile(rf"BRP(?P<n>{NUMBER})", parts=2),
    "manusmrti": Profile(
        r"(?:(?P<n>\d+\.\d+)(?P<pada>[a-i]*)(?:\[M?(?P<m>[\d.]+)M?[a-i]*\])?|\[M(?P<only>[\d.]+)M?[a-i]*\])"
    ),
    "naradasmrti": Profile(rf"(?P<label>Mātṛkā )?(?P<n>{NUMBER})(?P<pada>[a-i]*)"),
    "bhelasamhita": Profile(rf'(?P<n>{NUMBER})\.?(?:" cert="low)?'),
    "bhartrhari-vakyapadiya": Profile(r"(?P<n>\d+(?:\.\d+)+\*?)"),
    "patanjalayogasastra": Profile(r"\[YS\s+(?P<n>\d+\.\d+)\]", trailing=True),
    "bhattojidiksita-siddhantakaumudi": Profile(r"(?:SK\s+(?P<n>\S+)|AS\s+(?P<m>[\d\-]+))"),
}
# Line marks of manuscripts (``ed``/``edRef``) that the encoder typed without spaces where they fall inside a word.
# Elsewhere a line break with no space around it may stand between words and is read as a space.
INSIDE_WORD_MARKS = {
    "dharmottaratippanaka": {"#dhṭ-ms-A", "#dhṭ-ms-P"},
    "tarkarahasya": {"#tara-ms"},
    "vadanyayatika": {"msK"},
    "pramanavarttikavrtti": {"MA"},
    "pramanavarttikasvavrttitika": {"PSVTa"},
    "pramanavarttikalankarabhasya": {"ms", "msE", "#pva_ms"},
    "ratnakirti-nibandhavali": {"#RNAms", ""},
}
# Reference codes typed into the text, each with the text's own siglum. The number is written once, after the last
# line or sentence of a verse that carries it; the line or sentence number that follows it (":3", ";5", ".2") goes.
DANDAS = r"(?:\|\||//)"
TYPED_CODES = {
    # "// GRht_1.1 //" (root verse), "// GRhtCM_1.1:3 //" (commentary on it, sentence 3)
    "govindabhagavatpada-rasahrdayatantra": rf"(?P<open>{DANDAS})?\s*(?P<sig>GRht(?:CM)?)_(?P<n>\d+\.\d+(?:-\d+)?)"
    rf"[a-d\-]*(?::\d+(?:-\d+)?)?(?:\s*(?P<close>{DANDAS}))?",
    # "// VRrs_1.1 //" (root), "// VRrsBo_2.104;5 //" (a commentary)
    "vagbhata-rasaratnasamuccaya-comms": rf"(?P<open>{DANDAS})?\s*(?P<sig>VR(?:rs)?(?:Bo|Ṭī)?s?)_(?P<n>\d+\.\d+)"
    rf"[a-d\-]*(?:;\d+(?:-\d+)?)?(?:\s*(?P<close>{DANDAS}))?",
    # "|| (RA_1.1)", "/ (RA_16.97.1) … // (97.2)" (half-verses), "|| Ras_2.68 ||"
    "rasarnava": rf"(?P<open>\|\||//|[|/])?\s*(?:\((?:(?P<sig>RA|Ras)_)?(?P<n>\d+(?:\.\d+)?)(?:[.:]\d+)?[a-d]*\)"
    rf"|(?P<bare>RA|Ras)_(?P<m>\d+\.\d+)[a-d]*(?:\s*(?P<close>{DANDAS}))?)",
    # "(Bhṣ6.10.2.7)", "|| Bhṣ4.2.? ||"
    "bhelasamhita": r"(?P<open>(?:\|\s*){1,3})?\s*\(?Bhṣ(?P<n>\d+(?:\.[\d?]+)*)\.?\??\)?(?:\s*(?P<close>\|\|?))?",
}
# Mahābhārata: book, chapter and verse ("1-1-7"), with half-verse letters in the added passages ("1-64a-39b").
EPIC_CODE = r"(?<![\d\-])\d+-\d+[a-z]?-(\d+(?:-\d+)?)(?:[a-z]{1,2}\d*)?(?!\d|-\d)"
# In verse lines also a verse number with the letter of a half verse ("109a").
EPIC_VERSE_CODE = EPIC_CODE + r"|(?<![\w\-])(\d{1,3})[abc](?![\w\-])"
# Codes typed wrongly, put into the usual form (or removed) before they are read.
EPIC_REPAIRS = [
    (r"strIB-(?=\d+-\d+-\d+)", ""),
    (r"(?<![\d\-])(\d+)--(\d+-\d+x)(?![\w\-])", r"\1-\2"),  # "7--24-22x"
    (r"(?<![\d\-])(\d+-\d+)-b(\d+)(?![\d\-])", r"\1-\2b"),  # "3-83-b124"
    (r"(?<![\d\-])(\d+-\d+)--(\d+[a-z])(?![\d\-])", r"\1-\2"),  # "2-2--11c"
    (r"(?<![\d\-])(\d+)-(\d{3})0(\d{2}[a-z])(?![\d\-])", r"\1-\2-\3"),  # "5-192031c"
    (r"(?<![\d\-])(\d+)-(\d{2,3})(\d{2}[a-z])(?![\d\-])", r"\1-\2-\3"),  # "3-3783c"
    (r"(?<![\d\-])\d+-\d+-(?![\d\-])", ""),  # a code with no verse number
]
# Elements round which a word may be looked for across a page or line break.
PASSED = {"lb", "pb", "note", "anchor", "milestone"}
WORD_BLOCKS = {"p", "l", "ab", "div", "body", "item", "head"}
# Quotations that are quotations of another text, not layers of this one (root text, commentary, lemma).
QUOTATION_TYPES = {None, "", "double", "single"}
# Labels that only count the lines of an electronic text.
LINE_LABELS = {"sarvadarsanasangraha": r"[\[(]l\.\s*\d+(?:\.\s*\d+)?\]"}
# Margin notes that give the pages of an edition or translation for a section.
PAGE_NOTE = re.compile(r"^[\s\[]*(?:CMP\s+tr|O\s+edn|O\s+tr|K2?\s+(?:tr|edn)|V\s+edn|L\s+tr|J\s+tr|SS)(?![^\W\d_])")
# The code at the start of a variant note, which already hangs on its verse.
VARIANT_CODE = {
    "manusmrti": r"^(?:\[?M?[\d.]+M?[a-i]*(?:\[M?[\d.]*M?[a-i]*\])?\]?)c?v/\s*",
    "astangahrdayasamhita": r"^Ah\.\S*?v/\s*",
}


@dataclass
class Block:
    kind: str  # p, v (verse), l (a verse line outside lg), h (heading), list, table, break
    lines: list = field(default_factory=list)
    prefix: str = ""
    level: int = 0
    parent: int = 0


def local(el: etree._Element) -> str:
    tag = el.tag
    return tag.split("}", 1)[1] if isinstance(tag, str) and "}" in tag else (tag if isinstance(tag, str) else "")


def remove_element(el: etree._Element, replacement: str = "") -> None:
    """Take ``el`` out of the tree, leaving ``replacement`` and its tail text where it stood."""
    parent = el.getparent()
    text = replacement + (el.tail or "")
    prev = el.getprevious()
    if prev is not None:
        prev.tail = (prev.tail or "") + text
    else:
        parent.text = (parent.text or "") + text
    parent.remove(el)


class TeiConverter:
    def __init__(self, root: etree._Element, text_id: str = "", boundaries: Iterable[str] = ()):
        """``boundaries``: the places, as "before|after", where a break that the source types without spaces
        stands between two words (``data/word-boundaries.json``)."""
        self.root = root
        self.text_id = text_id
        self.boundaries = set(boundaries)
        self.used_boundaries: set = set()
        self.sigla = witness_sigla(root)
        self._stream: Optional[Tuple[str, Dict[str, int]]] = None
        self.profile = PROFILES.get(text_id)
        self.notes: List[str] = []
        self.codes: List[Code] = []
        self.in_note = 0
        self.stats: Counter = Counter()
        self.removed: List[Tuple[str, str]] = []  # (rule, text) left out, for checking that nothing else is
        self.added: List[Tuple[str, str]] = []  # (rule, text) the converter writes itself
        self.mismatches: List[Tuple[list, str]] = []  # codes that disagree with the number printed in the verse
        self._strip_comments(root)
        self.body = root.find(f".//{TEI}text")
        self.script_name = self.script(root)
        if self.body is not None:
            self._collect_words()
            self._preprocess()

    # ------------------------------------------------------------------ the source tree

    @staticmethod
    def _strip_comments(root: etree._Element) -> None:
        """Remove XML comments and processing instructions, keeping the text that follows them."""
        for node in list(root.iter(etree.Comment, etree.ProcessingInstruction)):
            if node.getparent() is not None:
                remove_element(node)

    @staticmethod
    def script(root: etree._Element) -> str:
        """``deva`` or ``iast``, from the characters of the text itself.

        Not from ``xml:lang``: some SARIT texts in Devanāgarī carry no language tag.
        """
        text = root.find(f".//{TEI}text")
        if text is None:
            return "iast"
        sample = "".join(text.itertext())
        devanagari = len(re.findall(r"[\u0900-\u097f]", sample))
        latin = len(re.findall(r"[A-Za-zÀ-ɏḀ-ỿ]", sample))
        return "deva" if devanagari > latin else "iast"

    def _collect_words(self) -> None:
        """Words and hyphenated pairs as the text writes them, to decide what a line-end hyphen means."""
        self.words: Counter = Counter()
        self.pairs: Counter = Counter()
        text = " ".join(self.body.itertext())
        for token in re.findall(rf"{LETTER}+(?:-{LETTER}+)*", text):
            parts = token.split("-")
            if len(parts) == 1:
                self.words[token] += 1
            for a, b in zip(parts, parts[1:]):
                self.pairs[(a, b)] += 1
        total = sum(1 for c in text if c.isalpha()) or 1
        # Some e-texts write every compound with hyphens: there the hyphen at a line end belongs to the word.
        self.hyphenated_text = sum(self.pairs.values()) * 1000 / total > 20

    def _drop(self, el: etree._Element, rule: str, replacement: str = "") -> None:
        self.removed.append((rule, "".join(el.itertext())))
        self.stats[rule] += 1
        remove_element(el, replacement)

    def _repair(self, replacements) -> None:
        """Apply (pattern, replacement) pairs to every piece of text in the body, recording what changes."""
        for el in self.body.iter(etree.Element):
            for attr in ("text", "tail"):
                value = getattr(el, attr)
                if not value:
                    continue
                for pattern, new in replacements:
                    for m in re.finditer(pattern, value):
                        self.removed.append(("repaired", m.group(0)))
                        self.stats["characters repaired"] += 1
                    value = re.sub(pattern, new, value)
                setattr(el, attr, value)

    def _clean_characters(self) -> None:
        for el in self.body.iter(etree.Element):
            for attr in ("text", "tail"):
                value = getattr(el, attr)
                if value:
                    setattr(el, attr, value.translate(CHARACTERS))
        if self.text_id in BROKEN_NYA:
            self._repair([
                ("न्ँ([अआइईउऊऋएऐओऔ])", lambda m: "ञ" + MATRA[m.group(1)]),
                ("न्ँ(?=[क-ह])", "ञ्"),
            ])
        if self.text_id in ARTEFACTS:
            self._repair([(re.escape(a), b.replace("\\", "\\\\")) for a, b in ARTEFACTS[self.text_id]])
        if self.text_id == "cakrapanidatta-ayurvedadipika":
            for note in list(self.body.iter(TEI + "note")):
                if re.fullmatch(r"\s*\\s\(\.\+\);\\s\s*", "".join(note.itertext())):
                    self._drop(note, "stray search pattern")

    def _space_words(self) -> None:
        """Sentences (``s``) and words (``w``) that follow one another with no white space between the tags."""
        for el in self.body.iter(TEI + "s", TEI + "w"):
            last, nxt = el, el.getnext()
            while not last.tail and nxt is not None and local(nxt) in {"note", "anchor", "milestone"}:
                last, nxt = nxt, nxt.getnext()
            if last.tail or nxt is None or nxt.tag != el.tag:
                continue
            # "lokapāla-" + "…" is one compound; a word beginning with the avagraha is written on to the last.
            if local(el) == "w" and ("".join(el.itertext()).rstrip().endswith("-")
                                     or "".join(nxt.itertext()).lstrip()[:1] in ("'", "’", "ऽ")):
                continue
            last.tail = " "
            self.stats["space between two sentences or words"] += 1

    def _footnote_markers(self) -> None:
        """Suśrutasaṃhitā: where a passage has as many printed footnote marks (†) as footnotes, each footnote
        goes where its mark stood and the mark is left out. Other marks stay: SARIT gives no note for them."""
        blocks: Dict[etree._Element, Tuple[list, list]] = {}
        for el in self.body.iter(TEI + "ref", TEI + "note"):
            marker = local(el) == "ref" and "marker" in el.get("rend", "")
            if not marker and not (local(el) == "note" and el.get("type") == "footnote"):
                continue
            block = el.getparent()
            while local(block) not in {"ab", "p", "lg", "head", "item", "trailer", "div", "body"}:
                block = block.getparent()
            blocks.setdefault(block, ([], []))[0 if marker else 1].append(el)
        for markers, notes in blocks.values():
            if len(markers) != len(notes):
                continue
            for marker, note in zip(markers, notes):
                remove_element(note)  # its tail text stays where it was
                note.tail = marker.tail
                marker.tail = None
                self.removed.append(("footnote mark", "".join(marker.itertext())))
                self.stats["footnote mark replaced by its footnote"] += 1
                marker.getparent().replace(marker, note)

    def _location_codes(self) -> None:
        """Padārthadharmasaṅgraha: the location typed at the start of each paragraph and verse line."""
        for rs in list(self.body.iter(TEI + "rs")):
            text = "".join(rs.itertext())
            # "2.3:", "1.1ab:", "8.12.2.2.A:", "8.12.2.2B1:"
            m = re.fullmatch(rf"\s*(?P<n>{NUMBER}(?:\.?[A-Z]\d?)?)[a-f]*\s*:\s*", text)
            if rs.get("type") == "text_location" and m:
                self.removed.append(("reference code", text))
                self.stats["reference code"] += 1
                remove_element(rs, self._code(Code(tidy(m.group("n")))))

    def _preprocess(self) -> None:
        body = self.body
        self._clean_characters()
        self._space_words()
        self._mark_divided_words()
        if self.text_id == "susrutasamhita":
            self._footnote_markers()
        # Margin notes giving page ranges of an edition or translation.
        for note in list(body.iter(TEI + "note")):
            if note.get("place") == "margin" and PAGE_NOTE.match("".join(note.itertext())):
                self._drop(note, "page-range margin note")
        # Manuscript folio marks printed in the text.
        for ref in list(body.iter(TEI + "ref")):
            if ref.get("target") == "#vn-msN":
                self._drop(ref, "folio mark", MARK)
            elif self.text_id == "kautalyarthasastra" and re.fullmatch(r"\s*KAZ[\d.]+[a-i]*\s*", "".join(ref.itertext())):
                self._drop(ref, "line code in a note", MARK)
        for locus in list(body.iter(TEI + "locus")):
            self._drop(locus, "folio mark", MARK)
        if self.text_id == "ratnasritika-dn":
            for el in body.iter(etree.Element):
                for attr in ("text", "tail"):
                    value = getattr(el, attr)
                    if value and "प्रति (4b) बु" in value:
                        setattr(el, attr, value.replace("प्रति (4b) बु", "प्रतिबु"))
                        self.removed.append(("folio mark", "(4b)"))
                        self.stats["folio mark"] += 1
        if self.text_id == "ayurvedasutram":
            self._number_list_items()
        if self.text_id == "caryamelapakapradipa":
            self._text_codes(r"CMP(?P<n>\d\d\.\d\d\d)/[ \t]*")
        if self.profile:
            self._label_codes()
        if self.text_id in TYPED_CODES:
            self._typed_codes(TYPED_CODES[self.text_id])
        if self.text_id.startswith("mahabharata"):
            self._repair(EPIC_REPAIRS)
            self._epic_codes_in_verses()
        if self.text_id == "prasastapada-padarthadharmasangraha":
            self._location_codes()
        if self.text_id in LINE_LABELS:
            for label in list(body.iter(TEI + "label")):
                if re.fullmatch(LINE_LABELS[self.text_id], "".join(label.itertext()).strip()):
                    self._drop(label, "line label")
        self._merge_split_paragraphs()
        self._mark_lemma_hyphens()

    def _mark_lemma_hyphens(self) -> None:
        """Words divided at a line end that the source does not mark.

        A quoted lemma that ends "word- ", and in the Pramāṇavārttikavṛtti every "word- word".
        """
        if self.text_id == "pramanavarttikavrtti":
            divided = re.compile(r"(?<=[\u0900-\u0963]-) (?=[\u0904-\u0939])")
            for el in self.body.iter(etree.Element):
                if el.text:
                    el.text = divided.sub(LB, el.text)
                if el.tail:
                    el.tail = divided.sub(LB, el.tail)
            # The same, where a quoted lemma begins after the break.
            for q in self.body.iter(TEI + "q"):
                prev = q.getprevious()
                before = prev.tail if prev is not None else q.getparent().text
                if before and re.search(r"[\u0900-\u0963]-\s+$", before):
                    before = before.rstrip() + LB
                    if prev is not None:
                        prev.tail = before
                    else:
                        q.getparent().text = before
        for q in self.body.iter(TEI + "q", TEI + "quote"):
            tail = q.tail or ""
            if q.get("type") != "lemma" or not tail[:1].isspace():
                continue
            if re.search(rf"{LETTER}-$", "".join(q.itertext())) and re.match(rf"{LETTER}", tail.lstrip()):
                q.tail = LB + tail.lstrip()

    def _code(self, code: Code) -> str:
        self.codes.append(code)
        return f"{NUM_O}{len(self.codes) - 1}{NUM_C}"

    def _parse_code(self, m: re.Match) -> Code:
        g = m.groupdict()
        number = (g.get("n") or "").strip()
        other = ""
        if self.profile.parts and number:
            number = ".".join(number.split(".")[: self.profile.parts])
        if self.text_id == "manusmrti":
            if g.get("m"):
                other = f"[M {tidy(g['m'])}]"
            elif g.get("only"):
                # A verse numbered only in Medhātithi's recension keeps the "M", so that it is not taken for
                # the verse of the same number in Kullūka's.
                number = tidy(g["only"])
                other = f"[M {number.split('.', 1)[-1]}]"
        if self.text_id == "bhattojidiksita-siddhantakaumudi" and g.get("m"):
            other = f"({g['m']})"
        return Code(tidy(number), (g.get("label") or "").strip(), other)

    def _mark_divided_words(self) -> None:
        """Give ``break="no"`` to the line breaks the source shows to be inside a word."""
        marks = INSIDE_WORD_MARKS.get(self.text_id, set())
        for el in self.body.iter(TEI + "lb", TEI + "pb"):
            if el.get("type") == "hyphen":
                el.set("break", "no")
                self.stats["word divided by a break the source calls a hyphen"] += 1
                continue
            if el.get("break") == "no":
                continue
            inside = local(el) == "lb" and (el.get("ed") or el.get("edRef") or "") in marks
            if not inside and local(el) != "pb":
                continue
            before, after = self._text_before(el), self._text_after(el)
            if not (re.search(rf"{LETTER}$", before) and re.match(rf"{LETTER}", after)):
                continue
            if self._between_words(el):
                if local(el) == "pb":
                    el.set("break", "space")
                self.stats["break typed without spaces between two words, read as a space"] += 1
            elif inside:
                el.set("break", "no")
                self.stats["word divided by a manuscript line mark without spaces"] += 1

    def _between_words(self, el: etree._Element) -> bool:
        """Whether a break typed without spaces nevertheless stands between two words."""
        a = re.search(rf"{LETTER}*\Z", self._context(el, -1)).group(0)
        b = re.match(rf"{LETTER}*", self._context(el, 1)).group(0)
        if not a or not b:
            return False
        if f"{a}|{b}" in self.boundaries:
            self.used_boundaries.add(f"{a}|{b}")
            return True
        if local(el) != "pb":
            return False
        # Within a word Devanāgarī writes no independent vowel after a letter, and a visarga only before
        # क ख प फ and the sibilants.
        if re.match("[ऄ-औॠॡ]", b):
            return True
        return (a.endswith("ः") and not re.match("[कखपफशषस]", b)) or (a.endswith("ḥ") and not re.match("[kpśṣs]", b))

    @staticmethod
    def _context(el: etree._Element, direction: int, size: int = 60) -> str:
        """Up to ``size`` characters before (-1) or after (1) ``el`` in its paragraph or line, without notes."""
        out = ""
        if direction > 0:
            out = el.tail or ""
        while len(out) < size:
            other = el.getprevious() if direction < 0 else el.getnext()
            if direction < 0:
                if other is None:
                    parent = el.getparent()
                    out = (parent.text or "") + out
                    if local(parent) in WORD_BLOCKS:
                        break
                    el = parent
                    continue
                out = (other.tail or "") + out
                if local(other) not in PASSED:
                    out = "".join(other.itertext()) + out
            else:
                if other is None:
                    parent = el.getparent()
                    if local(parent) in WORD_BLOCKS:
                        break
                    el = parent
                    out += parent.tail or ""
                    continue
                if local(other) not in PASSED:
                    out += "".join(other.itertext())
                out += other.tail or ""
            el = other
        return out[-size:] if direction < 0 else out[:size]

    @staticmethod
    def _text_before(el: etree._Element) -> str:
        """The characters just before ``el``, looking past other empty marks and notes."""
        while True:
            prev = el.getprevious()
            if prev is None:
                parent = el.getparent()
                if parent.text:
                    return parent.text[-1:]
                if local(parent) in BLOCKS:
                    return ""
                el = parent
                continue
            if prev.tail:
                return prev.tail[-1:]
            if local(prev) not in {"lb", "pb", "note", "anchor", "milestone"}:
                return "".join(prev.itertext())[-1:]
            el = prev

    @staticmethod
    def _text_after(el: etree._Element) -> str:
        """The characters just after ``el``, looking past other empty marks and notes."""
        while True:
            if el.tail:
                return el.tail[:1]
            nxt = el.getnext()
            if nxt is None:
                parent = el.getparent()
                if local(parent) in BLOCKS:
                    return ""
                el = parent
                continue
            if local(nxt) not in {"lb", "pb", "note", "anchor", "milestone"}:
                return "".join(nxt.itertext())[:1]
            el = nxt

    def _label_codes(self) -> None:
        """Replace ``label`` elements that hold reference codes by markers; other words in them stay."""
        pattern = re.compile(self.profile.pattern)
        for label in list(self.body.iter(TEI + "label")):
            if len(label):
                continue
            text = label.text or ""
            found = list(pattern.finditer(text))
            rest = pattern.sub("", text).strip(" /\n\t")
            if not found or (rest and self.text_id != "brahmapurana"):
                if text.strip() and any(c.isdigit() for c in text) and local(label.getparent()) != "note":
                    self.stats[f"label kept: {text.strip()[:40]}"] += 1
                continue
            out, end = "", 0
            if self.text_id == "susrutasamhita" and len(found) == 2 and found[0].end() == found[1].start():
                # "Su.4.1.46Su.3.9": two numbers under one label. The second is kept in brackets.
                first, second = (self._parse_code(m) for m in found)
                out = self._code(Code(first.number, other=f"[{second.number}]"))
                self.removed += [("reference code", m.group(0)) for m in found]
                self.stats["reference code"] += 2
                remove_element(label, out + text[found[1].end() :])
                continue
            for m in found:
                out += text[end : m.start()].replace("/", " ")
                out += self._code(self._parse_code(m))
                self.removed.append(("reference code", m.group(0)))
                end = m.end()
            out += text[end:]
            self.stats["reference code"] += len(found)
            remove_element(label, out)

    def _text_nodes(self, el: etree._Element):
        """The text of the body in reading order, as (element, "text" or "tail"), leaving notes out."""
        if local(el) != "note":
            if el.text:
                yield el, "text"
            for child in el:
                yield from self._text_nodes(child)
                if child.tail:
                    yield child, "tail"

    def _typed_codes(self, pattern: str) -> None:
        """Take the siglum and line number out of the codes typed into the text; see ``TYPED_CODES``."""
        regex = re.compile(pattern)
        found = []
        chapter = ""
        for el, attr in self._text_nodes(self.body):
            for m in regex.finditer(getattr(el, attr)):
                g = m.groupdict()
                number = g.get("n") or g.get("m")
                sig = g.get("sig") or g.get("bare") or ""
                if self.text_id == "rasarnava":
                    # "(97.2)" after "(RA_16.97.1)" is verse 97, half 2, of the same chapter.
                    if not sig:
                        verse = number.split(".")[0]
                        holder = el if attr == "text" else el.getparent()
                        own = re.match(rf"RA_(\d+)\.{verse}(?!\d)", holder.get(XML_ID) or "")
                        if own:
                            chapter = own.group(1)
                        elif "." not in number:
                            continue  # a number in brackets that belongs to the text
                        number = f"{chapter}.{verse}"
                    chapter = number.split(".")[0]
                    sig = ""
                # Root text and each commentary are counted apart.
                layer = re.sub(r"^VR(?:rs|s)?$", "root", sig)
                found.append((el, attr, m.start(), m.end(), layer, number, g.get("open") or "", g.get("close") or ""))
        later: Dict[str, str] = {}
        replacements: Dict[tuple, list] = {}
        for el, attr, start, end, layer, number, opening, closing in reversed(found):
            last = later.get(layer) != number or self.text_id == "bhelasamhita"
            later[layer] = number
            text = getattr(el, attr)[start:end]
            if last:
                danda = closing if len(closing) == 2 else opening if len(opening) == 2 else self._danda()
                if self.text_id == "bhelasamhita":
                    new = f" || {number} || "
                else:
                    # A single danda before the code stays; the number goes between double dandas.
                    keep = f"{opening} " if len(opening) == 1 else ""
                    new = f" {keep}{danda} {number} {danda} "
                self.stats["typed code reduced to its number"] += 1
            else:
                new = f" {opening} " if opening else " "
                self.stats["typed code left out, number written later in the verse"] += 1
            replacements.setdefault((el, attr), []).append((start, end, new))
            self.removed.append(("typed reference code", text))
            self.added.append(("number from a typed code", new))
        for (el, attr), spans in replacements.items():
            value = getattr(el, attr)
            for start, end, new in spans:  # from the end of the string backwards
                value = value[:start] + new + value[end:]
            setattr(el, attr, value)

    def _epic_codes_in_verses(self) -> None:
        """Codes typed inside verse lines: the verse number alone is kept, at the end of its words."""
        regex = re.compile(EPIC_VERSE_CODE)

        def replace(m: re.Match) -> str:
            self.removed.append(("reference code", m.group(0)))
            self.stats["reference code"] += 1
            return self._code(Code(m.group(1) or m.group(2)))

        for line in self.body.iter(TEI + "l"):
            for el, attr in list(self._text_nodes(line)):
                setattr(el, attr, regex.sub(replace, getattr(el, attr)))

    def _text_codes(self, pattern: str) -> None:
        """Reference codes typed into the text itself."""
        regex = re.compile(pattern)

        def replace(m: re.Match) -> str:
            self.removed.append(("reference code", m.group(0)))
            self.stats["reference code"] += 1
            return self._code(Code(tidy(m.group("n"))))

        for el in self.body.iter(etree.Element):
            if el.text:
                el.text = regex.sub(replace, el.text)
            if el.tail:
                el.tail = regex.sub(replace, el.tail)

    def _number_list_items(self) -> None:
        """Āyurvedasūtra: a list whose labels are the sūtra numbers becomes numbered paragraphs."""
        for lst in list(self.body.iter(TEI + "list")):
            parent, position, number = lst.getparent(), lst.getparent().index(lst), ""
            for child in list(lst):
                if local(child) == "label":
                    number = "".join(child.itertext()).strip()
                    self.removed.append(("reference code", number))
                    self.stats["reference code"] += 1
                    remove_element(child)
                    continue
                if local(child) == "item" and number:
                    child.tag = TEI + "p"
                    child.text = self._code(Code(number)) + (child.text or "")
                    number = ""
                parent.insert(position, child)
                position += 1
            if not len(lst):
                remove_element(lst)

    def _merge_split_paragraphs(self) -> None:
        """Two paragraphs that divide a word with a hyphen (a page turn in the source) are one."""
        skip = {"lb", "pb", "anchor", "milestone"}
        for p in list(self.body.iter(TEI + "p")):
            if p.getparent() is None or p.get("rend"):
                continue
            while True:
                nodes = [p.text or ""] if not len(p) else [p[-1].tail or ""]
                if not re.search(rf"{LETTER}-\s*$", nodes[0]):
                    break
                between, nxt = [], p.getnext()
                while nxt is not None and local(nxt) in skip and not (nxt.tail or "").strip():
                    between.append(nxt)
                    nxt = nxt.getnext()
                if nxt is None or local(nxt) != "p" or (p.tail or "").strip():
                    break
                if not re.match(rf"\s*{LETTER}", "".join(nxt.itertext())):
                    break
                joint = etree.SubElement(p, TEI + "lb")
                joint.tail = (nxt.text or "").lstrip()
                for el in between:
                    el.tail = None
                    p.append(el)
                for el in list(nxt):
                    p.append(el)
                p.tail = nxt.tail
                nxt.getparent().remove(nxt)
                self.stats["paragraphs joined where a word was divided"] += 1

    # ------------------------------------------------------------------ inline

    def inline(self, el: etree._Element, with_tail: bool = True) -> str:
        """Convert an element (and optionally its tail text) to raw text."""
        tag = local(el)
        out = ""
        if tag in IGNORED:
            pass
        elif tag == "lb":
            out = NB if el.get("break") == "no" else LB
        elif tag == "pb":
            self.stats["page or folio break"] += 1
            out = NB if el.get("break") == "no" else " " if el.get("break") == "space" else MARK
        elif tag == "note":
            out = self._note(el)
        elif tag == "p" and el.get("rend") == "footnotes" and self.text_id.startswith("mahabharata"):
            # Page-foot commentary inside a note: each verse's comment ends with its number, as elsewhere.
            pieces: List[Block] = []
            self._commentary_notes(el, pieces, "")
            out = " " + " ".join(b.lines[0] for b in pieces) + " "
        elif tag == "ref" and re.fullmatch(r"\s*su(?:per|pper|per)?s?c?ript\s*", el.get("rend", "")) and el.get("cRef") is not None:
            # A reference printed as a superscript mark: a footnote.
            out = self._footnote(self._children(el))
        elif tag == "choice":
            out = self._choice(el)
        elif tag == "app":
            out = self._app(el)
        elif tag == "subst":
            out = self._subst(el)
        elif tag in {"caesura", "space"}:
            out = " "
        elif tag == "stage":
            inner = self._children(el)
            out = f" {I_O}({inner.strip()}){I_C} " if inner.strip() else ""
        elif tag == "del":
            out = self._wrap(el, "{", "}")
        elif tag == "gap":
            out = "[…]" + self._children(el)
        elif tag == "supplied":
            out = self._wrap(el, "⟨", "⟩")
        elif tag == "surplus":
            out = self._wrap(el, "{", "}")
        elif tag == "hi":
            rend = el.get("rend") or el.get("rendition") or ""
            inner = self._children(el)
            if rend in {"bold", "simple:bold"}:
                out = emphasised(inner, B_O, B_C)
            elif rend in {"italic", "italics", "it", "i", "simple:italic"}:
                out = emphasised(inner, I_O, I_C)
            elif rend in REND_BRACKETS:
                out = self._bracket(inner, REND_BRACKETS[rend])
            else:
                out = inner
        elif tag == "span" and el.get("rend") in SPAN_BRACKETS:
            out = self._bracket(self._children(el), SPAN_BRACKETS[el.get("rend")])
        elif tag == "quote" and el.get("rend") in REND_BRACKETS:
            out = self._bracket(self._children(el), REND_BRACKETS[el.get("rend")])
        elif tag == "ref" and el.get("rend") in REND_BRACKETS:
            out = self._bracket(self._children(el), REND_BRACKETS[el.get("rend")])
        elif tag == "ref" and self._bracketed_ref(el):
            inner = self._children(el)
            out = self._bracket(inner, ROUND) if plain(inner) else inner
        elif tag == "add" and el.get("place") == "margin" and self.text_id in BRACKETED_MARGIN:
            out = self._bracket(self._children(el), ROUND)
        elif tag in {"emph", "foreign", "title"} and el.get(XML_LANG, "")[:2] != "sa":
            out = emphasised(self._children(el), I_O, I_C)
        else:
            out = self._children(el)
            if tag in BLOCKS:
                out = f" {out} "
        if with_tail and el.tail:
            out += el.tail
        return out

    def _children(self, el: etree._Element) -> str:
        parts = [el.text or ""]
        for ch in el:
            parts.append(self.inline(ch))
        return "".join(parts)

    @staticmethod
    def _bracket(inner: str, pair: Tuple[str, str]) -> str:
        """``inner`` with the brackets that the source encodes in an attribute; breaks and spaces stay outside."""
        lead, core, trail = re.fullmatch(
            rf"([\s{LB}{NB}{MARK}]*)(.*?)([\s{LB}{NB}{MARK}]*)", inner, re.S
        ).groups()
        shown = plain(core)
        if not shown and not re.search(FOOT, core):  # printed brackets with nothing between them
            return f"{lead}{pair[0]} {pair[1]}{trail}"
        if shown[:1] in ("(", "[") and shown[-1:] in (")", "]"):
            return inner
        return f"{lead}{pair[0]}{core}{pair[1]}{trail}"

    def _bracketed_ref(self, el: etree._Element) -> bool:
        """A reference in the running text that was printed in brackets and has none in the source's text."""
        if self.text_id not in BRACKETED_REFS or el.get("cRef") is None or self.in_note:
            return False
        if any(local(a) in {"note", "app", "listBibl"} for a in el.iterancestors()):
            return False
        parent = el.getparent()
        before = parent.text or ""
        for x in parent:
            if x is el:
                break
            if local(x) != "note":
                before += "".join(x.itertext())
            before += x.tail or ""
        text = "".join(el.itertext()).strip()
        if text[:1] in ("(", "["):
            return False
        # Already inside brackets typed in the text.
        opened = sum(before.count(c) for c in "([") - sum(before.count(c) for c in ")]")
        return opened <= 0 and (el.tail or "").lstrip()[:1] not in (")", "]")

    def _footnote(self, raw: str) -> str:
        """A footnote mark for ``raw``; inside a footnote, the text in parentheses."""
        text = self.squash(raw)
        if not text:
            return ""
        if self.in_note:
            self.stats["note inside a note, in parentheses"] += 1
            if text.startswith(R_O) and text.endswith(R_C):  # printed in round brackets already
                return f" {text} "
            return f" ({text}) "
        self.notes.append(text)
        return f"{FN_O}{len(self.notes)}{FN_C}"

    def _inside_note(self, el: etree._Element) -> str:
        self.in_note += 1
        try:
            return self.squash(self._children(el))
        finally:
            self.in_note -= 1

    def _note(self, el: etree._Element) -> str:
        text = self._inside_note(el)
        code = VARIANT_CODE.get(self.text_id)
        if code and el.get("type") == "variants":
            m = re.match(code, text)
            if m:
                self.removed.append(("line code in a note", m.group(0)))
                self.stats["line code in a note"] += 1
                text = text[m.end() :]
        if self.text_id.startswith("mahabharata"):
            m = re.match(EPIC_CODE, text)
            if m:
                self.removed.append(("reference code", m.group(0)))
                self.stats["reference code"] += 1
                text = self._numbered_comment([m.group(1)], text[m.end() :])
        if text and el.get("rend") in REND_BRACKETS:
            text = self._bracket(text, REND_BRACKETS[el.get("rend")])
        return self._footnote(text)

    def _alternative(self, label: str, el: etree._Element) -> str:
        detail = self._inside_note(el)
        if not detail:
            return ""
        self.added.append(("footnote label", label))
        return self._footnote(f"{label}: {detail}")

    def _choice(self, el: etree._Element) -> str:
        """Show the corrected / regularised / expanded reading; keep the other as a footnote."""
        labels = {"sic": "sic", "orig": "orig.", "abbr": "abbr."}
        shown = next((el.find(TEI + t) for t in ("corr", "reg", "expan") if el.find(TEI + t) is not None), None)
        if shown is None:
            return self._children(el)
        text = self._children(shown)
        for other in el:
            if other is not shown:
                text += self._alternative(labels.get(local(other), local(other)), other)
        return text

    def _witness(self, el: etree._Element) -> str:
        """The witnesses named in a ``wit`` attribute. A manuscript's folio and line ("19b5") are left out."""
        wit = (el.get("wit") or "").replace("#", "").strip()
        wit = " ".join(self.sigla.get(w, w.rpartition("__")[2]) for w in wit.split())
        return re.sub(r"\?citedRange=\S+", self._cited_range, wit)

    def _cited_range(self, m: re.Match) -> str:
        before = m.string[: m.start()].split(" ")[-1]
        cited = m.group(0).split("=", 1)[1]
        if before.endswith("ms"):
            self.stats["manuscript folio left out of a witness name"] += 1
            return ""
        return " " + cited

    def _reading(self, rdg: etree._Element) -> str:
        text = self._inside_note(rdg)
        wit = self._witness(rdg)
        self.added.append(("witness name", wit if wit else ""))
        return f"{wit}: {text}" if wit and text else (text or wit)

    def _apparatus(self, el: etree._Element) -> Tuple[List[str], List[str]]:
        """The readings and the other contents (notes, witness details) of an ``app``."""
        readings, others = [], []
        self.in_note += 1
        try:
            for child in el.iter(TEI + "rdg", TEI + "note", TEI + "witDetail"):
                ancestors = [local(a) for a in child.iterancestors()]
                inside = ancestors[: ancestors.index("app")]
                if any(a in {"rdg", "lem", "note", "witDetail"} for a in inside):
                    continue
                if local(child) == "rdg":
                    reading = self._reading(child)
                    if reading:
                        readings.append(reading)
                else:
                    text = self.squash(self._children(child))
                    if text:
                        others.append(text)
        finally:
            self.in_note -= 1
        return readings, others

    def _app(self, el: etree._Element) -> str:
        """Critical apparatus: the lemma stays in the text, the readings and notes become a footnote."""
        lem = el.find(TEI + "lem")
        text = self._children(lem) if lem is not None else ""
        readings, others = self._apparatus(el)
        if lem is not None and lem.get("wit"):
            wit = self._witness(lem)
            self.added.append(("witness name", f"lem. {wit}"))
            readings.insert(0, f"lem. {wit}")
        detail = ". ".join(x.rstrip(".") for x in ["; ".join(readings)] + others if x)
        return text + self._footnote(detail)

    def _subst(self, el: etree._Element) -> str:
        """A correction in the source: the added text is shown, the deleted text is a footnote."""
        text = ""
        for child in el:
            if local(child) == "del":
                text += self._alternative("del.", child) + (child.tail or "")
            else:
                text += self.inline(child)
        return (el.text or "") + text

    def _wrap(self, el: etree._Element, left: str, right: str) -> str:
        inner = self._children(el)
        return f"{left}{inner}{right}" if inner.strip() else inner

    # ------------------------------------------------------------------ line breaks and words

    def _keep_hyphen(self, a: str, b: str) -> bool:
        if self.hyphenated_text or "\u200c" in a or b[:1].isupper():
            return True
        return self.pairs[(a, b)] > self.words[a + b]

    def join_breaks(self, raw: str) -> str:
        """Join the words that a line, page or folio break divides. Other breaks stay as marks."""
        space = rf"[ \t\r\n{LB}{MARK}]"
        # break="no": no space, whatever surrounds it.
        raw, n = re.subn(rf"(?<={LETTER})-(?={space}*{NB})", "", raw)
        self.stats["hyphen joined"] += n
        raw = re.sub(rf"{space}*{NB}(?:{space}|{NB})*", "", raw)

        # A hyphen at the end of a line.
        def hyphen(m: re.Match) -> str:
            before = re.search(rf"{LETTER}*$", m.string[max(0, m.start() - 60) : m.start()]).group(0)
            after = re.match(rf"{LETTER}*", m.string[m.end() : m.end() + 60]).group(0)
            keep = self._keep_hyphen(before, after)
            self.stats["line-end hyphen kept, word joined" if keep else "hyphen joined"] += 1
            return ("-" if keep else "") + m.group("m1") + m.group("m2")

        raw = re.sub(
            rf"(?<={LETTER})-(?P<m1>{TAG}*)(?:[ \t]*[\r\n{LB}{MARK}]{space}*)(?P<m2>{TAG}*)(?={LETTER})", hyphen, raw
        )

        # A break before a sign or ending that cannot begin a word.
        def continuation(m: re.Match) -> str:
            self.stats["word joined across a break (cannot start a word)"] += 1
            return m.group("m1") + m.group("m2")

        tail = DEPENDENT if self.script_name != "deva" else rf"(?:{DEPENDENT}|{ENCLITIC})"
        raw = re.sub(
            rf"(?<=[\u0900-\u0963\u0971-\u097f])(?<![।॥])(?P<m1>{TAG}*)[ \t\r\n]*[{LB}{MARK}]{space}*(?P<m2>{TAG}*)(?={tail})",
            continuation,
            raw,
        )
        # A removed mark with no space around it, after punctuation, stood between words.
        raw = re.sub(rf"(?<=[।॥|.,;:?!]){MARK}(?=[^\s{LB}{MARK}{R_C}{S_C}।॥|.,;:?!)\]⟩}}])", " ", raw)
        return raw

    def squash(self, raw: str) -> str:
        """Resolve breaks and collapse white space: one line of raw text."""
        raw = self.join_breaks(raw)
        raw = re.sub(r"[ \t\r\n]*[\r\n][ \t\r\n]*", " ", raw.replace(LB, " ").replace(MARK, ""))
        return readable.clean_spaces(re.sub(r"\s+", " ", raw))

    # ------------------------------------------------------------------ blocks

    @staticmethod
    def _holds_blocks(el: etree._Element) -> bool:
        """Whether an inline element has paragraphs or verses inside it (outside notes and apparatus)."""
        if local(el) in {"note", "app", "choice", "subst", "teiHeader"}:
            return False
        for child in el:
            if local(child) in BLOCKS - {"bibl", "label"} or TeiConverter._holds_blocks(child):
                return True
        return False

    def _text_block(self, raw: str, out: List[Block], prefix: str, parent) -> None:
        """A paragraph, or a verse if the source's line breaks fall as a metre does."""
        joined = self.join_breaks(raw)
        if LB in joined:
            lines = [self.squash(x) for x in joined.split(LB)]
            lines = [x for x in lines if x]
            if len(lines) > 1 and metre([plain(x) for x in lines]):
                self.stats["verse found in a paragraph"] += 1
                out.append(Block("v", lines, prefix, parent=id(parent)))
                return
        text = self.squash(joined)
        if text:
            out.append(Block("p", [text], prefix, parent=id(parent)))

    def flow(self, el: etree._Element, depth: int, out: List[Block], prefix: str = "") -> None:
        """Append the blocks found in ``el`` (its text, inline children and block children) to ``out``."""
        buf: List[str] = [el.text or ""]
        after_block = False  # whether the words gathered follow a block inside ``el``

        def flush() -> None:
            raw = "".join(buf)
            buf.clear()
            words = plain(self.squash(raw))
            # A stray full stop or footnote mark after a verse or quotation stays with it.
            stray = words == "" or (after_block and not any(c.isalnum() for c in words))
            last = out[-1] if out else None
            if self.squash(raw) and stray and last is not None and last.kind in {"p", "v", "l"} and last.lines:
                last.lines[-1] += self.squash(raw) if words == "" else " " + self.squash(raw)
                return
            # Paragraphs are told apart by what holds them: sibling paragraphs may be the lines of one verse.
            self._text_block(raw, out, prefix, el.getparent() if local(el) in {"p", "ab"} else el)

        for ch in el:
            # A bibliographic reference inside a sentence is part of it, and so is a quotation with its reference.
            inline_bibl = local(ch) == "bibl" and local(el) not in {"listBibl", "div", "body"}
            if local(ch) == "cit" and local(el) in {"p", "ab"} and not any(
                local(x) in BLOCKS - {"bibl", "label", "cit"} for x in ch.iter(etree.Element)
            ):
                buf.append(self.inline(ch))
            elif (local(ch) in BLOCKS and not inline_bibl) or self._holds_blocks(ch):
                flush()
                self.block(ch, depth, out, prefix)
                after_block = True
                buf.append(ch.tail or "")
            elif inline_bibl:
                buf.append(" " + self._children(ch) + (ch.tail or ""))
            else:
                buf.append(self.inline(ch))
        flush()

    def block(self, el: etree._Element, depth: int, out: List[Block], prefix: str = "") -> None:
        tag = local(el)
        if tag in IGNORED:
            return
        if tag == "div":
            out.append(Block("break"))
            self.flow(el, depth + 1, out, prefix)
            out.append(Block("break"))
        elif tag == "head":
            text = self.squash(self._children(el))
            if text:
                out.append(Block("h", [text], level=min(max(depth + 1, 2), 6)))
        elif tag == "speaker":
            text = self.squash(self._children(el))
            if text:
                out.append(Block("p", [emphasised(text, B_O, B_C)], prefix, parent=-1))
        elif tag == "listApp":
            for app in el.iter(TEI + "app"):
                self._listed_app(app, out, prefix)
        elif tag == "label":
            text = self.squash(self._children(el))
            if text:
                codes = "".join(re.findall(rf"{NUM_O}\d+{NUM_C}", text))
                words = re.sub(rf"{NUM_O}\d+{NUM_C}", "", text)
                out.append(Block("p", [codes + emphasised(words, B_O, B_C)], prefix, parent=-1))
        elif tag == "lg":
            self._verse(el, depth, out, prefix)
        elif tag == "l":
            text = self.squash(self._children(el))
            if text:
                out.append(Block("l", [text], prefix, parent=id(el.getparent())))
        elif tag == "list":
            self._list(el, depth, out, prefix)
        elif tag == "table":
            self._table(el, out, prefix)
        elif tag in {"quote", "q"}:
            self._quotation(el, depth, out, prefix)
        elif tag == "trailer":
            start = len(out)
            self.flow(el, depth, out, prefix)
            for b in out[start:]:
                if b.kind in {"p", "v", "l"}:
                    b.lines = [emphasised(x, I_O, I_C) for x in b.lines]
                    b.parent = -1
        elif tag == "figDesc":
            self._text_block(self._children(el), out, prefix, el)
        elif tag == "p" and self.text_id.startswith("mahabharata") and (
            el.get("rend") == "footnotes" or re.search(EPIC_CODE, "".join(el.itertext()))
        ):
            if el.get("rend") == "footnotes":  # commentary printed at the foot of the page: a blockquote
                prefix = "> "
            if re.search(EPIC_CODE, "".join(el.itertext())):
                self._commentary_notes(el, out, prefix)
            else:
                self.flow(el, depth, out, prefix)
        elif tag in {"supplied", "surplus", "del"}:
            start = len(out)
            self.flow(el, depth, out, prefix)
            texts = [b for b in out[start:] if b.kind in {"p", "v", "l"}]
            if texts:
                left, right = ("⟨", "⟩") if tag == "supplied" else ("{", "}")
                texts[0].lines[0] = left + texts[0].lines[0]
                texts[-1].lines[-1] += right
        else:
            # p, front, back, body, text, titlePage, …
            self.flow(el, depth, out, prefix)

    def _quotation(self, el: etree._Element, depth: int, out: List[Block], prefix: str) -> None:
        """A quotation in prose is a blockquote; verse, root text, commentary and lemmata are not."""
        start = len(out)
        self.flow(el, depth, out, prefix)
        found = [b for b in out[start:] if b.kind != "break"]
        base = el.get("type") == "base-text"
        # Verse typed as a paragraph for each line. A quotation that the source marks as a layer of the text
        # (root text, commentary) is set as verse only if its lines scan: it is often headings and prose.
        if (
            len(found) > 1 and all(b.kind == "p" and b.parent != -1 and len(b.lines[0]) < 120 for b in found)
            and re.search(r"(?:\|\||//|॥)(?:[^|/।॥]{0,12}(?:\|\||//|॥))?(?:\s*iti|\s*इति)?\s*[|/।]?$", plain(found[-1].lines[0]))
            and (el.get("type") in QUOTATION_TYPES or metre([plain(b.lines[0]) for b in found]))
        ):
            lines = [line for b in found for line in b.lines]
            found = [Block("v", lines, "> " + prefix if base else prefix, parent=id(el))]
            out[start:] = found
        elif base:
            for b in found:
                b.prefix = "> " + b.prefix
        elif el.get("type") in QUOTATION_TYPES and not (el.get("ana") or "").startswith("nb"):
            for b in found:
                if b.kind in {"p", "list", "table"}:
                    b.prefix = "> "
        if el.get("rend") in REND_BRACKETS:
            texts = [b for b in found if b.kind in {"p", "v", "l", "h"} and b.lines]
            if texts:
                left, right = REND_BRACKETS[el.get("rend")]
                texts[0].lines[0] = left + texts[0].lines[0]
                texts[-1].lines[-1] += right

    def _commentary_notes(self, el: etree._Element, out: List[Block], prefix: str) -> None:
        """Mahābhārata: commentary and added passages, in which each verse is introduced by its code.

        Each piece is a paragraph for one verse and mostly ends with the verse number ("॥ 7 ॥"). The
        number is written once, at the end; the two halves of a verse ("39a", "39b") are joined.
        """
        text = self.squash(self._children(el))
        pieces = re.split(rf"({EPIC_CODE})", text)
        if pieces[0].strip():
            out.append(Block("p", [pieces[0].strip()], prefix, parent=-1))
        verses: List[Tuple[List[str], List[str]]] = []  # (numbers, words)
        for code, number, words in zip(pieces[1::3], pieces[2::3], pieces[3::3]):
            self.removed.append(("reference code", code))
            self.stats["reference code"] += 1
            chapter = code.split("-")[1]
            key = f"{chapter}/{number}"
            if verses and (verses[-1][0][-1] == key or not verses[-1][1]):
                numbers, said = verses[-1]
                if numbers[-1] != key:
                    numbers.append(key)
            else:
                verses.append(([key], []))
            if words.strip():
                verses[-1][1].append(words.strip())
        for numbers, said in verses:
            comment = self._numbered_comment([n.split("/")[1] for n in numbers], " ".join(said))
            out.append(Block("p", [comment], prefix, parent=-1))

    def _numbered_comment(self, numbers: List[str], comment: str) -> str:
        """A comment ending with its verse number (or numbers)."""
        verse = ", ".join(dict.fromkeys(numbers))
        comment = comment.strip()
        if comment and all(is_printed(n, printed_numbers(comment[-24:])) for n in numbers):
            return comment
        notes = re.search(rf"(?:{FOOT})*$", comment).group(0)
        comment = comment[: len(comment) - len(notes)].rstrip()
        comment = re.sub(r"\s*॥$", "", comment)
        self.stats["number written at the verse end"] += 1
        self.added.append(("verse number", verse))
        return f"{comment} ॥ {verse} ॥{notes}".strip()

    def _listed_app(self, app: etree._Element, out: List[Block], prefix: str) -> None:
        """An entry of an apparatus printed apart from the text: lemma, readings and notes."""
        lem = app.find(TEI + "lem")
        self.in_note += 1
        try:
            lemma = self.squash(self._children(lem)) if lem is not None else ""
        finally:
            self.in_note -= 1
        if lem is None:
            lemma = self._anchored(app.get("from"), app.get("to"))
        readings, others = self._apparatus(app)
        if lem is not None and lem.get("wit"):
            wit = self._witness(lem)
            self.added.append(("witness name", wit))
            lemma = f"{lemma} ({wit})".strip()
        detail = ". ".join(x.rstrip(".") for x in ["; ".join(readings)] + others if x)
        label = (app.get("n") or "").strip()
        if label:
            self.added.append(("apparatus number", label))
        text = " ".join(x for x in [f"{label}:" if label else "", f"{lemma}]" if lemma else "", detail] if x)
        if text:
            out.append(Block("p", [text], prefix, parent=-1))

    def _anchored(self, start: Optional[str], end: Optional[str]) -> str:
        """The words of the text between two anchors, for an apparatus entry that names them only so."""
        if not start or not end:
            return ""
        if self._stream is None:
            parts: List[str] = []
            positions: Dict[str, int] = {}
            length = 0

            def add(value: Optional[str]) -> None:
                nonlocal length
                if value:
                    parts.append(value)
                    length += len(value)

            def walk(el: etree._Element) -> None:
                tag = local(el)
                if tag == "anchor":
                    positions[el.get(XML_ID) or ""] = length
                elif tag in {"lb", "pb"}:
                    add(NB if el.get("break") == "no" else " " if tag == "lb" or el.get("break") == "space" else MARK)
                elif tag not in {"note", "listApp", "rdg", "del", "sic", "orig", "abbr"}:
                    add(el.text)
                    for child in el:
                        walk(child)
                        add(child.tail)

            walk(self.body)
            self._stream = ("".join(parts), positions)
        text, positions = self._stream
        a, b = positions.get(start.lstrip("#")), positions.get(end.lstrip("#"))
        if a is None or b is None or b <= a:
            return ""
        lemma = self.squash(text[a:b])
        if lemma:
            self.added.append(("apparatus lemma", lemma))
        return lemma

    def _list(self, el: etree._Element, depth: int, out: List[Block], prefix: str) -> None:
        items: List[Tuple[str, List[Block]]] = []
        label = ""
        if (el.text or "").strip():
            self._text_block(el.text, out, prefix, el)
        for child in el:
            tag = local(child)
            if tag == "label":
                label = " ".join(x for x in [label, self.squash(self._children(child))] if x)
            elif tag == "item":
                # A number or letter that opens the item is its label.
                if len(child) and local(child[0]) == "label" and not (child.text or "").strip():
                    first = child[0]
                    label = " ".join(x for x in [label, self.squash(self._children(first))] if x)
                    remove_element(first)
                blocks: List[Block] = []
                self.flow(child, depth, blocks)
                items.append((label, blocks))
                label = ""
            elif tag == "head":
                self.block(child, depth, out, prefix)
            elif tag in BLOCKS:
                self.block(child, depth, out, prefix)
            else:
                piece = self.inline(child, with_tail=False)
                if self.squash(piece):
                    target = items[-1][1] if items else out
                    self._text_block(piece, target, "", el)
            if (child.tail or "").strip():
                self._text_block(child.tail, items[-1][1] if items else out, "", el)
        if label:
            items.append((label, []))
        if items:
            out.append(Block("list", items, prefix))

    def _verse(self, el: etree._Element, depth: int, out: List[Block], prefix: str) -> None:
        lines: List[str] = []

        def flush() -> None:
            if lines:
                done = [self.squash(x) for x in lines]
                out.append(Block("v", [x for x in done if x], prefix, parent=id(el)))
                lines.clear()

        pending = el.text or ""
        for ch in el:
            tag = local(ch)
            if tag == "l" and not self._holds_blocks(ch):
                text = pending + self._children(ch)
                pending = ""
                if self.squash(text):
                    lines.append(text)
                pending = ch.tail or ""
            elif tag in BLOCKS or self._holds_blocks(ch):
                if self.squash(pending):
                    lines.append(pending)
                flush()
                self.block(ch, depth, out, prefix)
                pending = ch.tail or ""
            else:
                piece = self.inline(ch)
                # A note or break after a line belongs to it; other words wait for the next line.
                if lines and not self.squash(pending):
                    if tag in {"note", "lb", "pb"} and not self.squash(ch.tail or ""):
                        lines[-1] += pending + piece
                        pending = ""
                    else:
                        pending += piece
                else:
                    pending += piece
        if self.squash(pending):
            lines.append(pending)
        elif pending and lines:
            lines[-1] += pending
        flush()

    def _table(self, el: etree._Element, out: List[Block], prefix: str) -> None:
        head = el.find(TEI + "head")
        if head is not None:
            self.block(head, 2, out, prefix)
        rows = []
        for row in el.iter(TEI + "row"):
            cells = [self.squash(self._children(c)) for c in row if local(c) == "cell"]
            if cells:
                rows.append(cells)
        if rows:
            out.append(Block("table", rows, prefix))

    # ------------------------------------------------------------------ numbers and paragraphs

    def _split_verses(self, blocks: List[Block]) -> List[Block]:
        """Aṣṭāṅgasaṅgraha: a verse under one code, typed as a paragraph for each half ("… |", "… ||")."""
        if not (self.profile and self.profile.extend):
            return blocks
        out: List[Block] = []
        i = 0
        while i < len(blocks):
            j = i
            while (
                j < len(blocks) and blocks[j].kind == "p" and blocks[j].parent == blocks[i].parent
                and len(blocks[j].lines[0]) < 200 and (j == i) == (NUM_O in blocks[j].lines[0])
                and re.search(r"(?<![|])[|]$", plain(blocks[j].lines[0]))
            ):
                j += 1
            last = blocks[j] if j < len(blocks) else None
            if (
                j > i and last is not None and last.kind == "p" and last.parent == blocks[i].parent
                and NUM_O not in last.lines[0] and len(last.lines[0]) < 200 and plain(last.lines[0]).endswith("||")
            ):
                out.append(Block("v", [x.lines[0] for x in blocks[i : j + 1]], blocks[i].prefix, parent=blocks[i].parent))
                i = j + 1
                continue
            out.append(blocks[i])
            i += 1
        return out

    @staticmethod
    def _group_siblings(blocks: List[Block]) -> List[Block]:
        """Verse lines the source marks one by one: bare ``l`` elements, and paragraphs that scan."""
        out: List[Block] = []
        i = 0
        while i < len(blocks):
            b = blocks[i]
            if b.kind == "l":
                j = i + 1
                while (
                    j < len(blocks) and blocks[j].kind == "l" and blocks[j].parent == b.parent
                    and blocks[j].prefix == b.prefix and not readable.ends_stanza(plain(blocks[j - 1].lines[0], True))
                ):
                    j += 1
                out.append(Block("v", [x.lines[0] for x in blocks[i:j]], b.prefix, parent=b.parent))
                i = j
                continue
            if b.kind == "p" and b.parent != -1:
                merged = False
                for size in (4, 2):
                    run = blocks[i : i + size]
                    if (
                        len(run) == size
                        and all(x.kind == "p" and x.parent == b.parent and x.prefix == b.prefix for x in run)
                        and all(len(x.lines[0]) < 150 for x in run)
                        and re.search(r"(?:\|\||//|॥)", plain(run[-1].lines[0], True)[-24:])
                        and metre([plain(x.lines[0]) for x in run])
                    ):
                        out.append(Block("v", [x.lines[0] for x in run], b.prefix, parent=b.parent))
                        i += size
                        merged = True
                        break
                if merged:
                    continue
            out.append(b)
            i += 1
        return out

    def _danda(self) -> str:
        text = "".join(self.body.itertext())
        counts = {d: text.count(d) for d in ("॥", "||", "//")}
        best = max(counts, key=counts.get)
        return best if counts[best] else ("॥" if self.script_name == "deva" else "||")

    def _write_numbers(self, blocks: List[Block]) -> None:
        """Write each number carried only by a removed code once, at the end of its verse or section."""
        if not self.codes:
            return
        danda = self._danda()
        marker = re.compile(rf"{NUM_O}(\d+){NUM_C}")
        group: Optional[dict] = None

        def close() -> None:
            nonlocal group
            if group is None or group["end"] is None:
                if group is not None:
                    self.stats["number with no text to carry it"] += 1
                    self.mismatches.append((group["numbers"], "(no text)"))
                group = None
                return
            numbers, others = group["numbers"], group["others"]
            text = " ".join(parts[i] for parts, i in group["covered"])
            printed = printed_numbers(text)
            missing = [n for n in numbers if not is_printed(n, printed)]
            suffix = ""
            last = plain(group["end"][0][group["end"][1]])
            own = re.search(r"\d[\d.+\-()ū\u0306]*[a-f]*\s*(?:\|\||//|॥)?$", last)
            if self.text_id == "prasastapada-padarthadharmasangraha":
                # Section numbers of four parts: a "2" printed in a verse of the section is not one of them.
                printed, missing, own = [], list(numbers), None
            # A number cut short in the source ("|| 5.1" for 5.12.1) gives way to the full one.
            short = re.search(r"(?:\|\||//|॥)\s*([\d.]+)$", last)
            if short and not (numbers and numbers[0] != short.group(1) and numbers[0].startswith(short.group(1))):
                short = None
            if numbers and len(missing) == len(numbers) and own and not short:
                # The verse ends in a number of its own: the code is not its only carrier.
                self.stats["code differs from the printed verse number"] += 1
                self.mismatches.append((numbers, last[-60:]))
            elif numbers and len(missing) == len(numbers):
                span = numbers[0]
                if len(numbers) > 1:
                    a, b = numbers[0], numbers[-1]
                    same = a.rpartition(".")[0] == b.rpartition(".")[0]
                    span = f"{a}–{b.rsplit('.', 1)[-1] if same else b}"
                if group["label"]:
                    span = f"{group['label']} {span}"
                suffix = f"{danda} {span} {danda}"
                self.stats["number written at the verse end"] += 1
                self.added.append(("verse number", span))
            elif numbers:
                self.stats["code left out, number already at the verse end"] += 1
                if group["label"] and group["label"] not in text:
                    self.stats["section name of a code left out"] += 1
            if others:
                self.added.append(("second numbering", " ".join(others)))
            if suffix or others:
                parts, i = group["end"]
                line = parts[i].rstrip()
                if short:
                    self.removed.append(("number cut short in the source", short.group(1)))
                    self.stats["number cut short in the source, written in full"] += 1
                    line = re.sub(r"(?:\|\||//|॥)\s*[\d.]+(?=[^\d.]*$)", "", line).rstrip()
                notes = re.search(rf"(?:{FOOT}|[{B_C}{I_C}])*$", line).group(0)
                if suffix:
                    stem = line[: len(line) - len(notes)].rstrip()
                    if stem.endswith(danda):
                        line = f"{stem[: -len(danda)].rstrip()} {suffix}{notes}"
                    else:
                        line = f"{line} {suffix}"
                lead = re.match(r"\s*", parts[i]).group(0)
                parts[i] = lead + " ".join([line.strip()] + others)
            group = None

        def ends_double(s: str) -> bool:
            return readable.ends_stanza(plain(s, True))

        parts_of: List[Tuple[Block, int, list]] = []
        for index, b in enumerate(blocks):
            if b.kind not in {"p", "v"}:
                close()
                continue
            for li, line in enumerate(b.lines):
                pieces = marker.split(line)
                parts = pieces[0::2]
                ids = [int(x) for x in pieces[1::2]]
                parts_of.append((b, li, parts))
                for k, segment in enumerate(parts):
                    if k:
                        code = self.codes[ids[k - 1]]
                        if group is not None and code.number and group["numbers"] and code.number != group["numbers"][-1]:
                            before = plain(parts[k - 1]).strip() if k > 1 or parts[0].strip() else ""
                            end_parts, end_i = group["end"] or (None, 0)
                            if (
                                not before and b.kind == "v" and group["block"] is b and end_parts is not None
                                and not ends_double(end_parts[end_i])
                            ):
                                group["numbers"].append(code.number)  # one stanza under two numbers
                            else:
                                close()
                        if group is None:
                            group = {"numbers": [], "others": [], "covered": [], "end": None, "label": "", "block": b}
                        if code.number and code.number not in group["numbers"]:
                            group["numbers"].append(code.number)
                        if code.other and code.other not in group["others"]:
                            group["others"].append(code.other)
                        group["label"] = group["label"] or code.label
                        if self.profile and self.profile.trailing:
                            before = next((j for j in range(k - 1, -1, -1) if parts[j].strip()), None)
                            if before is not None:
                                group["covered"].append((parts, before))
                                group["end"] = (parts, before)
                                close()
                    if group is not None and segment.strip():
                        group["covered"].append((parts, k))
                        group["end"] = (parts, k)
                        group["block"] = b
                # Mahābhārata: a code numbers one verse, so it is written before any speaker line that follows.
                if (
                    self.text_id.startswith("mahabharata") and group is not None and group["end"] is not None
                    and group["end"][0] is parts and ends_double(parts[group["end"][1]])
                ):
                    close()
            if group is None:
                continue
            nxt = blocks[index + 1] if index + 1 < len(blocks) else None
            if group["end"] is None:
                follows = marker.match(nxt.lines[0].lstrip()) if nxt and nxt.kind in {"p", "v"} and nxt.lines else None
                if nxt and nxt.kind in {"p", "v"} and not follows:
                    continue  # a code on its own: its text is in the next block
                group["end"] = (parts_of[-1][2], len(parts_of[-1][2]) - 1)  # a numbered unit without text
            if nxt is None or nxt.kind not in {"p", "v"}:
                close()
                continue
            first = marker.match(nxt.lines[0].lstrip()) if nxt.lines else None
            if first and self.codes[int(first.group(1))].number in group["numbers"][-1:]:
                continue
            extend = self.profile and self.profile.extend
            if not first and extend and group["end"] and not ends_double(group["end"][0][group["end"][1]]):
                continue
            close()
        close()
        for b, li, parts in parts_of:
            b.lines[li] = re.sub(r" {2,}", " ", "".join(parts)).strip()
        for b in blocks:
            if b.kind in {"p", "v"}:
                b.lines = [x for x in b.lines if x]
            elif b.kind == "h":
                b.lines = [marker.sub("", x).strip() for x in b.lines]

    # ------------------------------------------------------------------ whole text

    def to_blocks(self, title: str = "") -> List[str]:
        """The Markdown blocks of the text, footnotes last."""
        if self.body is None:
            return []
        blocks: List[Block] = []
        self.flow(self.body, 0, blocks)
        blocks = self._group_siblings(self._split_verses(blocks))
        self._write_numbers(blocks)
        # A first heading that only repeats the title is left to the title.
        first = next((b for b in blocks if b.kind != "break"), None)
        if first and first.kind == "h" and first.level == 2 and first.lines[0] == title:
            blocks.remove(first)
            self.removed.append(("heading that repeats the title", title))
        self._attach_lone_marks(blocks)
        out = [md for b in blocks for md in self._render_block(b)]
        notes = "\n".join(f"[^{i}]: {render(n)}" for i, n in enumerate(self.notes, 1))
        if notes:
            out.append(notes)
        return out

    @staticmethod
    def _attach_lone_marks(blocks: List[Block]) -> None:
        """A footnote mark that stands on its own goes with the words before it, or else the words after."""
        text_kinds = {"p", "v", "l", "h"}
        i = 0
        while i < len(blocks):
            b = blocks[i]
            if b.kind == "p" and b.lines and re.fullmatch(rf"(?:\s*{FOOT})+\s*", b.lines[0]):
                near = [x for x in reversed(blocks[:i]) if x.kind != "break"][:1]
                after = [x for x in blocks[i + 1 :] if x.kind != "break"][:1]
                if near and near[0].kind in text_kinds and near[0].lines:
                    near[0].lines[-1] += b.lines[0].strip()
                    del blocks[i]
                    continue
                if after and after[0].kind in text_kinds and after[0].lines:
                    after[0].lines[0] = b.lines[0].strip() + after[0].lines[0]
                    del blocks[i]
                    continue
            i += 1

    def _render_block(self, b: Block) -> List[str]:
        if b.kind == "break":
            return []
        if b.kind == "h":
            return [f"{'#' * b.level} {render(b.lines[0], start=False)}"] if b.lines and b.lines[0] else []
        if b.kind == "p":
            if not b.lines or not b.lines[0]:
                return []
            pieces = balanced(readable.paragraphs(b.lines[0]))
            if self.text_id in FULL_STOP_TEXTS:
                pieces = balanced([y for x in pieces for y in sentences(x)])
            if len(pieces) > 1:
                self.stats["long paragraph broken after a sentence"] += len(pieces) - 1
            return [b.prefix + render(x) for x in pieces]
        if b.kind in {"v", "l"}:
            lines = [render(x) for x in b.lines]
            lines = [x for x in lines if x]
            if not lines:
                return []
            return ["\n".join(b.prefix + ln for ln in stanza.split("\n")) for stanza in readable.stanzas(lines)]
        if b.kind == "table":
            width = max(len(r) for r in b.lines)
            rows = [[render(c).replace("|", "\\|") for c in r] + [""] * (width - len(r)) for r in b.lines]
            lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
            lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
            return ["\n".join(b.prefix + ln for ln in lines)]
        # list
        entries, loose = [], False
        for label, blocks in b.lines:
            parts = [md for x in self._group_siblings(blocks) for md in self._render_block(x)]
            nested = bool(blocks) and blocks[0].kind in {"list", "table"}
            if label:
                mark = render(emphasised(label, B_O, B_C))
                if parts and not nested:
                    parts[0] = f"{mark} {parts[0]}"
                else:
                    parts.insert(0, mark)
            if not parts:
                continue
            loose = loose or len(parts) > 2 or (len(parts) == 2 and blocks[-1].kind != "list")
            entry = "\n\n".join(parts).split("\n")
            entries.append("\n".join(["- " + entry[0]] + ["  " + ln if ln else "" for ln in entry[1:]]))
        if not entries:
            return []
        text = ("\n\n" if loose else "\n").join(entries)
        return ["\n".join((b.prefix + ln).rstrip() for ln in text.split("\n"))]


# ---------------------------------------------------------------------- raw text to Markdown


def tidy(number: str) -> str:
    """A number from a code without leading zeros: "01.001" is "1.1"."""
    number = re.sub(r"(?<!\d)0+(?=\d)", "", number)
    # Aṣṭāṅgahṛdaya numbers added verses "29and1": printed "29+1".
    return re.sub(r"-?and-?", "+", number).rstrip("-+")


def digits(number: str) -> List[int]:
    return [int(x) for x in re.findall(r"\d+", number)]


def printed_numbers(text: str) -> List[List[int]]:
    """The numbers printed between dandas ("|| 12 ||", "| 1 |", "|| J edn Mā 2.1 ||")."""
    found = []
    for m in re.finditer(rf"(?:\||/|।|॥)(?=([^|/।॥{FN_O}]{{0,30}})(?:\||/|।|॥|{FN_O}|$))", text):
        found += [digits(x) for x in re.findall(r"\d+(?:[.\-+(]+\d+)*", m.group(1))]
    return found


def is_printed(number: str, printed: List[List[int]]) -> bool:
    """Whether a number from a code ("1.2.5+1") is already printed at a verse end ("5+1")."""
    code = digits(number)
    return any(p and code[-len(p) :] == p for p in printed)


def plain(raw: str, keep_punctuation: bool = False) -> str:
    """Raw text without markup, for looking at its shape."""
    raw = re.sub(rf"{FOOT}|{NUM_O}\d+{NUM_C}|[{B_O}{B_C}{I_O}{I_C}]", "", raw)
    return raw if keep_punctuation else raw.strip()


def emphasised(text: str, opening: str, closing: str) -> str:
    stripped = text.strip()
    if not stripped:
        return text
    left = text[: len(text) - len(text.lstrip())]
    right = text[len(text.rstrip()) :]
    return f"{left}{opening}{stripped}{closing}{right}"


def sentences(text: str, target: int = readable.PARAGRAPH_TARGET, limit: int = readable.PARAGRAPH_LIMIT) -> List[str]:
    """``readable.paragraphs`` for prose whose sentences end in a full stop."""
    if len(text) <= limit:
        return [text]
    result: List[str] = []
    current = ""
    for piece in re.split(rf"(?<=[.!?]) (?![\d{FN_O}])", text):
        current = f"{current} {piece}" if current else piece
        if len(current) >= target:
            result.append(current)
            current = ""
    if current:
        if result and len(current) < target // 3:
            result[-1] += " " + current
        else:
            result.append(current)
    return result


def balanced(pieces: List[str]) -> List[str]:
    """Rejoin pieces of a long paragraph cut inside emphasis, before a footnote mark or inside a reference
    number written with dandas ("४ । १ । ६")."""
    out: List[str] = []
    open_bold = False
    for piece in pieces:
        if out and (open_bold or piece.startswith(FN_O) or (
            re.search(r"[\d०-९]\s*[।|]$", plain(out[-1])) and re.match(r"[\d०-९]", plain(piece))
        )):
            out[-1] += " " + piece
        else:
            out.append(piece)
        last = out[-1]
        open_bold = last.count(B_O) != last.count(B_C) or last.count(I_O) != last.count(I_C)
    return out


def _is_mark(c: str) -> bool:
    return len(c) == 1 and (unicodedata.category(c)[0] == "M" or c in "\u200c\u200d")


def _is_punct(c: str) -> bool:
    # The avagraha is a letter in Devanāgarī but an apostrophe in the IAST version.
    return len(c) == 1 and (unicodedata.category(c)[0] in "PS" or c == "\u093d")


def _is_word(c: str) -> bool:
    return bool(c) and not c.isspace() and not _is_punct(c)


def _flanked(s: str, opening: str, closing: str) -> str:
    """Move the edges of each emphasised span so that Markdown reads the delimiters as emphasis."""
    # One span for nested or adjacent ones.
    s = re.sub(rf"{closing}(\s*){opening}", r"\1", s)
    flat, depth = [], 0
    for c in s:
        if c == opening:
            depth += 1
            if depth > 1:
                continue
        elif c == closing:
            depth -= 1
            if depth > 0:
                continue
        flat.append(c)
    s = "".join(flat)
    out, pos = "", 0
    for m in re.finditer(rf"{opening}([^{opening}{closing}]*){closing}", s):
        before = out + s[pos : m.start()]
        content = m.group(1)
        after = s[m.end() :]
        # What follows, with the other kind of delimiter set aside.
        lead, trail = "", ""
        while content:
            token = re.match(rf"\s+|{FOOT}|\\.|.", content, re.S).group(0)
            previous = (before + lead)[-1:]
            if token.isspace() or token.startswith(FN_O) or _is_mark(token) or (
                (token.startswith("\\") or _is_punct(token)) and token not in (B_O, B_C, I_O, I_C) and _is_word(previous)
            ):
                lead += token
                content = content[len(token) :]
            else:
                break
        while content:
            found = re.search(rf"(?:\s+|{FOOT}|\\.|.)$", content, re.S).group(0)
            marks = re.match(r"[\u0300-\u036f\u0900-\u0903\u093a-\u094f\u0951-\u0957\u0962\u0963\u200c\u200d]*", after).group(0)
            if marks:
                content += marks
                after = after[len(marks) :]
                continue
            following = (trail + after)[:1]
            if found.isspace() or found.startswith(FN_O) or (
                (found.startswith("\\") or (len(found) == 1 and _is_punct(found))) and found not in (B_O, B_C, I_O, I_C)
                and (_is_word(following) or following == FN_O)
            ):
                trail = found + trail
                content = content[: -len(found)]
            else:
                break
        if any(unicodedata.category(c)[0] in "LNPS" for c in re.sub(FOOT, "", content)):
            out = f"{before}{lead}{opening}{content}{closing}{trail}"
        else:
            out = f"{before}{lead}{content}{trail}"
        pos = len(s) - len(after)
    return out + s[pos:]


def render(raw: str, start: bool = True) -> str:
    """Escape a finished line of raw text and write the converter's own markup into it."""
    raw = re.sub(rf"{NUM_O}\d+{NUM_C}", "", raw).strip()
    raw = raw.translate(str.maketrans(BRACKET_CHARS))
    if not raw:
        return ""
    # A footnote mark never comes between a letter and its vowel sign.
    raw = re.sub(rf"((?:{FOOT})+)([\u0900-\u0903\u093a-\u094fॢॣ]+)", r"\2\1", raw)
    text = readable.escape(raw) if start else readable.escape("\x07" + raw)[1:]
    text = _flanked(text, B_O, B_C)
    text = _flanked(text, I_O, I_C)
    text = text.replace(B_O, "**").replace(B_C, "**").replace(I_O, "*").replace(I_C, "*")
    text = re.sub(r" {2,}", " ", text).strip()
    if start and text[:1] not in ("*", "\\"):
        text = readable.escape_start(text)
    text = re.sub(rf"^({FOOT}):", r"\1 :", text)  # not a footnote definition
    text = re.sub(rf"({FOOT})\(", r"\1\\(", text)  # a footnote mark before a bracket is not a link
    return re.sub(rf"{FN_O}(\d+){FN_C}", r"[^\1]", text)


def text_of(el: Optional[etree._Element]) -> str:
    if el is None:
        return ""
    return re.sub(r"\s+", " ", "".join(el.itertext()).translate(CHARACTERS)).strip()


def witness_sigla(root: etree._Element) -> Dict[str, str]:
    """The siglum of each witness that the header declares with one ("nyāma-wit__ka" is क)."""
    sigla: Dict[str, str] = {}
    for witness in root.iter(TEI + "witness"):
        key = witness.get(XML_ID)
        name = text_of(witness.find(TEI + "abbr"))
        if not name and not len(witness):
            # The siglum alone, or followed by an explanation ("X: Placeholder used when …").
            name = text_of(witness).split(":", 1)[0]
        if key and name and len(name) <= 4:
            sigla[key] = name
    return sigla


def _resolve_references(el: etree._Element, root: etree._Element) -> str:
    """The text of a ``resp``, an empty reference to the bibliography filled with its editor and year."""
    parts = [el.text or ""]
    for child in el:
        if not isinstance(child.tag, str):
            parts.append(child.tail or "")
            continue
        inner = text_of(child)
        if local(child) == "ref" and not inner:
            key = (child.get("target") or "").lstrip("#")
            target = next((x for x in root.iter(etree.Element) if x.get(XML_ID) == key), None) if key else None
            if target is not None:
                who = next(target.iter(TEI + "editor"), None)
                who = who if who is not None else next(target.iter(TEI + "author"), None)
                date = next(iter(target.iter(TEI + "date")), None)
                inner = " ".join(x for x in [text_of(who), text_of(date)] if x)
        parts.append(inner)
        tail = child.tail or ""
        if local(child) == "ref" and inner and tail[:1].isalnum():
            tail = ", " + tail  # "grant no. HG-11232164" and "2013–2016" are not one number
        parts.append(tail)
    text = re.sub(r"\s+", " ", "".join(parts).translate(CHARACTERS)).strip()
    text = re.sub(r",?\s*\bsee(?=\s*\))", "", text)  # a "see" whose reference is empty and points nowhere
    return re.sub(r"\s+([,)])", r"\1", text.replace("( )", "").replace("()", "")).strip()


def header_metadata(root: etree._Element, all_volumes: bool = False) -> Dict[str, object]:
    """Contributors, funders, licence, copyright notice and source edition from the TEI header."""
    meta: Dict[str, object] = {}

    contributors: List[str] = []
    for resp in root.xpath("//t:teiHeader//t:titleStmt/t:respStmt", namespaces=NS):
        roles: List[str] = []
        others: List[Tuple[str, str]] = []  # a role that names its person inside the ``resp``
        for r in resp.findall(f"{TEI}resp"):
            if r.find(f".//{TEI}q") is not None or "rights statement" in text_of(r):
                continue  # a statement about rights typed as a role
            inside = r.find(f"{TEI}persName")
            what = _resolve_references(r, root).rstrip(" .:;,")
            if inside is not None and what.startswith(text_of(inside)):
                others.append((what[len(text_of(inside)) :].strip(" .:;,"), text_of(inside)))
            elif what:
                roles.append(what)
        who = ", ".join(dict.fromkeys(
            x for x in (text_of(n) for n in resp if local(n) in {"name", "persName", "orgName"}) if x
        ))
        for what, name in [("; ".join(roles), who)] + others:
            item = ": ".join(x for x in [what, name] if x)
            if name and item not in contributors:
                contributors.append(item)
    if contributors:
        meta["contributors"] = contributors

    funders = [text_of(f) for f in root.findall(f".//{TEI}titleStmt/{TEI}funder")]
    funder = "; ".join(dict.fromkeys(f for f in funders if f))
    if funder:
        meta["funder"] = funder

    pub = root.find(f".//{TEI}publicationStmt")
    if pub is not None:
        licence = licence_of(text_of(pub))
        if licence:
            meta["licence"], meta["licence_url"] = licence
        notice = copyright_of(pub)
        if notice:
            meta["copyright"] = notice

    # Source edition: editor, title, place: publisher, year (edition; series).
    sd = root.find(f".//{TEI}sourceDesc")
    described = describe_edition(sd, all_volumes) if sd is not None else ""
    if described:
        meta["source_edition"] = described
    return meta


def copyright_of(pub: etree._Element) -> str:
    """The copyright notices of the paragraphs of a publicationStmt, without the heading and the licence."""
    found: List[str] = []
    for p in pub.iter(TEI + "p", TEI + "licence", TEI + "ab"):
        if any(local(x) in {"p", "ab", "licence"} for x in p.iterdescendants(etree.Element)):
            continue
        text = re.sub(r"^Copyright Notice\s*:?", "", text_of(p)).strip()
        text = re.split(r"\s*(?:Distributed\b|\bCC[ -]BY\b|This (?:work|file) is licen[cs]ed)", text)[0]
        if re.search(r"assumes? no responsibility", text) or not re.search(r"[Cc]opyright (?:\(|©|\d|[A-Z])", text):
            continue
        text = text.strip().rstrip(" .:|;,")
        if text and text not in found:
            found.append(text)
    return "; ".join(found)


def header_authors(root: etree._Element) -> str:
    seen: List[str] = []
    for a in root.xpath("//t:teiHeader//t:titleStmt/t:author", namespaces=NS):
        name = text_of(a)
        if name and name not in seen:
            seen.append(name)
    return "; ".join(seen)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" :>.,;")


def _bibliography(el: etree._Element) -> List[etree._Element]:
    """The ``bibl`` and ``biblStruct`` entries of a sourceDesc, in the order of the document."""
    found: List[etree._Element] = []
    for child in el:
        if not isinstance(child.tag, str):
            continue
        if local(child) in {"bibl", "biblStruct"}:
            found.append(child)
        elif local(child) in {"p", "listBibl"}:
            found += _bibliography(child)
    return found


def describe_edition(sd: etree._Element, all_volumes: bool = False) -> str:
    """Describe the printed edition a text is based on: the first bibliography entry of sourceDesc, or all of
    them where the manifest says that they are the volumes of the edition (``all_volumes``)."""
    entries = _bibliography(sd)
    if not entries:
        return _clean(text_of(sd))
    chosen = entries if all_volumes else entries[:1]
    described = [x for x in (_describe(node) for node in chosen) if x]
    if not all_volumes and described:
        # A note beside the entry, such as "Sanskrit with Braj translation."
        note = entries[0].getnext()
        if note is not None and local(note) == "note" and local(entries[0].getparent()) == "p" and text_of(note):
            described[0] = f"{described[0].rstrip('.')}. {text_of(note)}"
    return " | ".join(described) if len(described) > 1 else "".join(described)


def _describe(node: etree._Element) -> str:
    if local(node) == "biblStruct":
        mono = node.find(f"{TEI}monogr")
        if mono is None:
            return _clean(text_of(node))
        series_parent = node
    else:
        mono = series_parent = node

    ms = node.find(f".//{TEI}msIdentifier")
    if ms is not None:
        parts = [", ".join(x for x in (text_of(c) for c in ms) if x)]
        parts.append(text_of(node.find(f"{TEI}extent")))
        owner = text_of(node.find(f"{TEI}persName"))
        parts.append(f"Owner: {owner}" if owner else "")
        ref = node.find(f"{TEI}ref")
        if ref is not None:
            parts.append(" ".join(x for x in [text_of(ref), f"({ref.get('target')})" if ref.get("target") else ""] if x))
        return ". ".join(x.rstrip(".") for x in parts if x)

    titles = [_clean(text_of(t)) for t in mono.findall(f"{TEI}title") if t.get("level") != "s"]
    if not titles and not mono.findall(f"{TEI}editor"):  # a description in running words
        return re.sub(r"(?<!\.)\.\.(?!\.)", ".", text_of(node))
    editors = [_clean(text_of(e)) for e in mono.findall(f"{TEI}editor")]
    imprint = mono.find(f"{TEI}imprint")
    scope = imprint if imprint is not None else mono

    def known(value: str) -> str:
        return "" if value.lower() == "unknown" else value

    place = _clean(text_of(scope.find(f"{TEI}pubPlace"))) or _clean(text_of(scope.find(f"{TEI}address")))
    publisher = known(_clean(text_of(scope.find(f"{TEI}publisher"))))
    dates = sorted(scope.findall(f"{TEI}date"), key=lambda d: d.get("calendar") is not None)
    date = ""
    if dates:
        date = known(_clean(text_of(dates[0]) or dates[0].get("when") or dates[0].get("when-iso") or ""))
    edition = _clean(text_of(mono.find(f"{TEI}edition")))
    series = series_parent.find(f"{TEI}series")
    series_text = ""
    if series is not None:
        st = _clean(text_of(series.find(f"{TEI}title")))
        sn = _clean(text_of(series.find(f"{TEI}biblScope")))
        series_text = f"{st} {sn}".strip() if st else _clean(text_of(series))
    scope_el = mono.find(f"{TEI}biblScope")
    volume = _clean(text_of(scope_el))
    pages = ""
    if volume and scope_el.get("unit") in {"p", "pp", "page"}:
        volume, pages = "", f"pp. {volume}"

    parts = []
    if editors:
        parts.append(f"{' and '.join(e for e in editors if e)} (ed.)")
    if titles:
        parts.append(". ".join(t.rstrip(".") for t in titles if t))
    if volume:
        parts.append(volume)
    imprint_text = ", ".join(x for x in [": ".join(y for y in [place, publisher] if y), date] if x)
    if imprint_text:
        parts.append(imprint_text)
    if pages:
        parts.append(pages)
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
