# SARIT texts: TEI XML to Markdown

All 83 texts of [SARIT](https://github.com/sarit/SARIT-corpus) (Search and Retrieval of Indic Texts), converted from TEI P5
XML to Markdown, with an IAST version of every Sanskrit text in Devanāgarī. They are the source for the SARIT texts in
[MEOBTIS](https://meobtis.github.io), an index of Buddhist texts in Sanskrit, alongside
[meobtis/gretil](https://github.com/meobtis/gretil) and [meobtis/dsbc](https://github.com/meobtis/dsbc).

This repository is **complete**: it has every text in SARIT, not only the Buddhist ones. Each text says whether it is
Buddhist in its front matter (`buddhist: true` or `false`), so that a website or a tool can choose what to show.
Of the 24 Buddhist texts, MEOBTIS lists 23: it leaves out the SARIT *Buddhacarita* (see below). See [texts/CATALOG.md](texts/CATALOG.md) for the full list. The texts are
converted from SARIT-corpus commit [`1eac9ee0b0`](https://github.com/sarit/SARIT-corpus/tree/1eac9ee0b055c8d11147edac4a75c76008ccc363).

| Category | Buddhist | Texts | Examples |
| :--- | :---: | ---: | :--- |
| Buddhist Epistemology and Logic | yes | 20 | Dharmottarapradīpa, Dharmottaraṭippanaka, Tarkarahasya, Tarkabhāṣā … |
| Buddhist Literature | yes | 1 | Buddhacarita |
| Buddhist Philosophy | yes | 1 | Tattvasaṅgrahapañjikā |
| Buddhist Tantra | yes | 1 | Caryāmelāpakapradīpa |
| Poetics | yes | 1 | Kāvyādarśa with Ratnaśrī |
| Hindu Philosophy | no | 15 | Nyāyamañjarī, Nyāyavārttikatātparyaṭīkā, Nyāyabhāṣya, Padārthadharmasaṅgraha … |
| Medicine and Alchemy | no | 15 | Carakasaṃhitā, Carakasaṃhitā with Cakrapāṇidatta's Āyurvedadīpikā, Suśrutasaṃhitā, Aṣṭāṅgahṛdayasaṃhitā … |
| Regional-Language Poetry | no | 9 | Bandīmocana, Jīvanacaritra, Bhāratībhūṣaṇa, Rāmāśvamedha bhāṣā … |
| Jain Philosophy | no | 5 | Dvādaśāraṃ Nayacakram, Nyāyakumudacandra, Pramāṇamīmāṃsā with Vṛtti, Sarvārthasiddhi … |
| Law and Politics | no | 4 | Manusmṛti, Nāradasmṛti, Mitākṣarā, Arthaśāstra |
| Literature | no | 4 | Kādambarī, Nalacampū, Setubandha (Rāvaṇavaha), Saduktikarṇāmṛta |
| Epic and Purāṇa | no | 3 | Mahābhārata, Brahmapurāṇa, Skandapurāṇa |
| Grammar | no | 2 | Vākyapadīya, Siddhāntakaumudī |
| Poetics | no | 2 | Daśarūpaka with Avaloka, Sarasvatīkaṇṭhābharaṇa |

The categories are this repository's own, assigned when the text list was made (`data/manifest.json`).
`asvaghosa-buddhacarita` is a Buddhist text with a caveat: its SARIT version (Peter Schreiner's, after Johnston's edition)
is coded for linguistic analysis, with markers inside the words (`X(C … C)`, `*`, `+`) that are kept as they are.
`sarvadarsanasangraha` surveys the philosophical schools, Buddhist ones among them, and is marked `buddhist: false`.

## About SARIT

SARIT is a library of TEI-encoded Indic texts. From 2013 to 2017 it was funded by the German Research Foundation (DFG)
and the US National Endowment for the Humanities (NEH) as the project *"SARIT: Enriching Digital Text Collections in
Indology"*. Its focus is Buddhist epistemology and logic (*pramāṇa*), Vedic hermeneutics and literary theory, and it holds
many other texts besides, from medicine to the Mahābhārata. The texts are critical editions: each is keyed in from a printed
edition, which its header names, and carries that edition's apparatus.

## Licence

**Each text keeps its own licence**, the one stated in its SARIT header, which is recorded in the `licence` and
`licence_url` fields of its front matter: **CC BY-SA 4.0** (57 texts), **CC BY-SA 3.0** (25) and **MIT**
(1, the *Siddhāntakaumudī*, by Dr. Dhaval Patel). The conversion to Markdown is an adaptation, so the Markdown files are
distributed under the same licence as the text they come from. In line with the licences, each file says that changes were made
(`changes`) and credits the people and institutions named in the SARIT header (`contributors`, `funder`, `copyright`). Please
keep these when you reuse a text, and cite the printed edition named in `source_edition`.

## Layout

```
texts/
├── CATALOG.md          catalogue with links to each Markdown file and its TEI XML
├── devanagari/         texts in Devanāgarī (41)
└── romanized/          texts in IAST: 42 as edited, and 31 transliterated from the Devanāgarī texts
data/manifest.json      the texts converted: SARIT file, title, category, buddhist, language
data/word-boundaries.json  places where a break typed without spaces stands between two words
src/sarit/              the converter (Python, run with uv); readable.py holds the layout rules shared with
                        the other MEOBTIS source repositories
```

Each Markdown file begins with YAML front matter:

```yaml
title: Nairātmyasiddhi
category: Buddhist Epistemology and Logic
buddhist: true                            # false for texts on other subjects
language: sa                              # sa, pra (Prakrit), braj or avadhi
sarit_id: jitari-nairatmyasiddhi          # file name in SARIT-corpus, without .xml
source_url: https://github.com/sarit/SARIT-corpus/blob/<commit>/jitari-nairatmyasiddhi.xml
script: iast                              # or deva
author: Jitāri
source_edition: …                         # the printed edition the text was keyed from
contributors: […]                         # data entry and encoding, from the SARIT header
funder: …
licence: CC BY-SA 4.0
licence_url: https://creativecommons.org/licenses/by-sa/4.0/
```

## IAST versions of the Devanāgarī texts

Many of SARIT's texts are in Devanāgarī, so each Sanskrit text in Devanāgarī also has an IAST version in `texts/romanized/`,
with the same file name (31 in all). They are **machine transliterations** of the Devanāgarī edition, made with
[Aksharamukha](https://www.aksharamukha.com/python), and the Devanāgarī text remains the authoritative one. A transliterated
file says so in its front matter:

```yaml
sarit_id: tarkabhasa-iast                  # the Devanāgarī text's id, with -iast
script: iast
transliterated_from: texts/devanagari/Tarkabhāṣā.md
transliteration:
  tool: Aksharamukha 2.3
  from: Devanagari
  to: IAST
```

Only Devanāgarī characters are transliterated (and `author` and `source_edition` in the front matter). Markdown, editorial marks, Latin digits and Latin text (for example the
German or English notes) are unchanged, and the structure of the file stays the same, line for line (a number that would
open a Markdown list once in Latin digits is escaped). A vowel sign that an editorial mark separates from its consonant is
written as the vowel (`क⟨ा⟩` is *k⟨ā⟩*). The conventions:

- the dandas `।` and `॥` are written `|` and `||` (as in GRETIL and DSBC; Aksharamukha's own output would be `.` and `..`),
  and `\|` inside a table;
- the abbreviation sign is written `°` (as in SARIT's own IAST texts), whether the source types `॰` or the digit zero
  beside a letter (`प्र०`);
- `ळ` is written *ḷ*;
- typing errors of the source are mended in the IAST only: a nukta is dropped (`गौड़` is *gauḍa*, `गाढ़` *gāḍha*), and so is a
  virāma typed next to a vowel sign.

**Not transliterated:** the 10 Devanāgarī texts that are not in Sanskrit, because a mechanical IAST would misrepresent
them: *Jīvanacaritra*, *Śrīśivavivāhakavitāvalī*, *Rāmāśvamedha bhāṣā*, *Aparokṣānubhūti with Jñānadāsa's commentary*, *Rāmāyaṇasaṭīka*, *Bhāratībhūṣaṇa*, *Rāgabinoda*, *Śakuntalā upākhyāna*, *Pīyūṣalaharī*, *Bandīmocana*. They are in Braj or Awadhi (`language: braj` or `avadhi`).
Texts that mix scripts (for example *Manusmṛti*, in IAST with passages in Devanāgarī) are kept as they are.

To check that Aksharamukha follows the usual IAST conventions, I compared it with the human-keyed IAST of the
[Digital Sanskrit Buddhist Canon](https://github.com/meobtis/dsbc): for 338 DSBC works with both a Devanāgarī and a romanised
edition, the transliterated Devanāgarī agrees with the romanised edition word for word in the median case (0.999, ignoring
spelling of nasals and punctuation). Differences come from the two editions being keyed independently.

## Markdown layout

The files are written to be read as they stand, in the same way in every MEOBTIS source repository:

- A title, headings for chapters and sections, one paragraph per line, and one verse line per line with a blank line
  between stanzas.
- Section and verse numbers are kept. Line numbers, printed page numbers and manuscript folio numbers are left out;
  cite from the printed edition or the source.
- Words divided at a line or page end are joined.
- Ordinary Markdown: signs in the text that Markdown would read as markup are escaped with a backslash.

## Conversion

```bash
uv run sarit convert
```

converts every text in `data/manifest.json` from the SARIT TEI XML in `data/raw/` to `texts/`, writes the IAST versions and
the catalogue (see Usage below for fetching the corpus). Specific to SARIT:

- **Verses** (`lg`, `l`) keep their lines; a caesura is a space. Verses that the TEI marks only as paragraphs or line breaks
  are set as verse when their syllables scan (`src/sarit/meter.py`); a paragraph that merely ends in a verse number, as
  commentary does, stays prose.
- **Quotations**: base-text quotations (`quote type="base-text"`) that stand as paragraphs or verses, such as the root
  verses and sūtras of a commentary, are blockquotes (`>`), and so are unclassified quotations in prose. In the
  Mahābhārata the commentary printed at the foot of the page is a blockquote too.
- **Brackets** that SARIT encodes as markup (`rend="brackets"`, `"parentheses"`, `"squarebrackets"`, `k1`, `k2`, margin
  text of the *Pramāṇavārttikasvavṛttiṭīkā*) are written back. References to other works that the text's header says were
  printed in brackets are put in round brackets, whichever kind the print used. The *Jñānaśrīmitranibandhāvali* header
  describes `k2` (square) but not `k1`, which is written as a round bracket.
- **Speeches** in plays (`sp`) have the speaker in bold and stage directions in italics.
- **Footnotes** (`[^1]`) hold notes, the readings and notes of the critical apparatus (the lemma stays in the text), and
  alternative spellings: when the editor corrected a reading (`choice`, `subst`), the corrected one is shown and the other is
  a footnote starting `sic:`, `orig.:`, `abbr.:` or `del.:`. References printed as superscripts are footnotes too. A note
  inside a note is given in parentheses. An apparatus printed apart from the text stays where it is, one entry per paragraph,
  with the words of the text it refers to as its lemma and the witnesses' printed sigla where the header gives them.
  Where a passage of the *Suśrutasaṃhitā* has as many footnote marks (†) as footnotes, each footnote stands at its mark;
  other marks are kept, because SARIT gives no note for them.
- **Editorial marks**: text supplied by the editor is in ⟨angle brackets⟩ and text the editor considers surplus is in
  {braces}. `[…]` marks a gap.
- **Numbers**: where SARIT's reference code (`Ca.1.1.3ab`, `CMP02.080/`, `[YS 1.2]`, a sūtra label) is the only carrier of a
  verse or section number, the number is written once at the end of the verse or section, in the text's own danda
  (`// 1.1.3 //`); a verse spread over two numbers gets a range (`|| 7.7–8 ||`). Where the number is already printed there,
  the code is dropped. A second numbering is kept after it (`[M 61]` in the Manusmṛti for Medhātithi's verse, `(5-3-2)` in the
  Siddhāntakaumudī for the Aṣṭādhyāyī sūtra; also `[M n]` for a verse of the Manusmṛti found only in Medhātithi's
  recension). The rules for each text are in `PROFILES` in `src/sarit/converter.py`.
- **Left out**: page and folio breaks, folio marks printed in the text, margin notes giving the pages of an edition or
  translation, electronic line labels, and the code that opens a variant note.
- **Divided words** are joined where the TEI says so (`break="no"`, `type="hyphen"`, or a manuscript line mark typed
  without spaces, in the texts listed in `INSIDE_WORD_MARKS`). A hyphen at a line end is removed unless the text writes that
  compound with a hyphen. Any other line break is a space, unless the second part cannot begin a word (a vowel sign; in
  Devanāgarī also *-ti*, *-tyādi* and the like). A page break typed without spaces mostly falls inside a word and is
  joined; it is a space where the spelling shows two words (an independent vowel or, mostly, a visarga before it) and at
  the places listed in `data/word-boundaries.json`, which also lists such places for manuscript line marks. The list was
  made by reading the candidates; add to it when another turns up. Many manuscript line marks in the *Vādanyāyaṭīkā* have
  spaces round them although they fall inside words, and most of those words stay divided.
- **Headings** follow the `div`/`head` structure. Tables and lists stay tables and lists.
- Very long paragraphs are broken after a sentence (in the *Kādambarī* and *Nalacampū*, also after a full stop).
- **Errors of encoding** that are mended, and noted in the file's `changes`: ञ typed as `न्ँ` before a vowel
  (*Sāmānyadūṣaṇa*, *Avayavinirākaraṇa*), stray backslash codes in a few e-texts, and mistyped Mahābhārata reference
  codes. Invisible direction and zero-width characters are removed (the joiners are kept), and the two private-use
  characters of the *Siddhāntakaumudī* are written as ᳵ and ᳶ.
- Whether a text is `deva` or `iast` is decided from its characters, not from its `xml:lang`: some Devanāgarī texts in
  SARIT carry no language tag.

What is **not** carried over: manuscript descriptions and other header material beyond the front-matter fields, and the layout
of the printed edition (see the TEI XML).

## Usage

Requires [uv](https://docs.astral.sh/uv/). The project pins Python 3.12, because Aksharamukha 2.3 does not run on Python 3.14
or later.

```bash
uv sync
uv run sarit sync       # clone or update SARIT-corpus into data/raw/ (git-ignored)
uv run sarit convert    # convert all texts in data/manifest.json to texts/, then write the IAST versions
uv run sarit convert --only <id>   # convert one text
uv run sarit transliterate   # only (re)write the IAST versions of the Devanāgarī texts
uv run sarit info
```

To convert a particular version of the corpus, run `uv run sarit sync --ref <commit, tag or branch>` and then
`uv run sarit convert`. `uv run sarit convert --only <id>` converts one text, its IAST version and the catalogue. The texts are
written only if the whole run succeeds. When SARIT adds a text, add its SARIT file name to `data/manifest.json` with a title,
a category, `buddhist` and `language`, and run `sarit convert`. Two optional manifest fields correct what is read from a
header: `author` (`""` for none) and `all_volumes: true` (every bibliography entry is a volume of the source edition). The two files in
SARIT-corpus that are not texts (`00-sarit-tei-header-template.xml` and the aggregator `saritcorpus.xml`) are not converted.
