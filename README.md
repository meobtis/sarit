# SARIT texts: TEI XML to Markdown

All 83 texts of [SARIT](https://github.com/sarit/SARIT-corpus) (Search and Retrieval of Indic Texts), converted from TEI P5
XML to Markdown, with an IAST version of every Sanskrit text in Devanāgarī. They are the source for the SARIT texts in
[MEOBTIS](https://meobtis.github.io), an index of Buddhist texts in Sanskrit, alongside
[meobtis/gretil](https://github.com/meobtis/gretil) and [meobtis/dsbc](https://github.com/meobtis/dsbc).

This repository is **complete**: it has every text in SARIT, not only the Buddhist ones. Each text says whether it is
Buddhist in its front matter (`buddhist: true` or `false`), so that a website or a tool can choose what to show.
MEOBTIS lists only the 24 Buddhist texts. See [texts/CATALOG.md](texts/CATALOG.md) for the full list. The texts are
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
src/sarit/              the converter (Python, run with uv)
```

Each Markdown file begins with YAML front matter:

```yaml
title: Nairātmyasiddhi
category: Buddhist Epistemology and Logic
buddhist: true                            # false for texts on other subjects
language: sa                              # sa, pra (Prakrit), braj or avadhi
sarit_id: jitari-nairatmyasiddhi          # file name in SARIT-corpus, without .xml
source_url: https://github.com/sarit/SARIT-corpus/blob/<commit>/jitari-nairatmyasiddhi.xml
script: romanized                         # or devanagari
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
sarit_id: jitari-jatinirakrti-iast        # the Devanāgarī text's id, with -iast
script: romanized
transliterated_from: texts/devanagari/Tarkabhāṣā.md
transliteration:
  tool: Aksharamukha 2.3
  from: Devanagari
  to: IAST
```

Only Devanāgarī characters are transliterated. Markdown, editorial marks, page numbers, numbers and Latin text (for example
the German or English notes) are unchanged, and the structure of the file stays the same, line for line. Three conventions:
the dandas `।` and `॥` are written `|` and `||` (as in GRETIL and DSBC; Aksharamukha's own output would be `.` and `..`); the
abbreviation sign `॰` is written `°` (as in SARIT's own IAST texts); and a nukta is dropped, because in Sanskrit texts it is a
typing artefact (`गौड़` is *gauḍa*, `गाढ़` *gāḍha*).

**Not transliterated:** the 10 Devanāgarī texts that are not in Sanskrit, because a mechanical IAST would misrepresent
them: *Jīvanacaritra*, *Śrīśivavivāhakavitāvalī*, *Rāmāśvamedha bhāṣā*, *Aparokṣānubhūti with Jñānadāsa's commentary*, *Rāmāyaṇasaṭīka*, *Bhāratībhūṣaṇa*, *Rāgabinoda*, *Śakuntalā upākhyāna*, *Pīyūṣalaharī*, *Bandīmocana*. They are in Braj or Awadhi (`language: braj` or `avadhi`).
Texts that mix scripts (for example *Manusmṛti*, in IAST with passages in Devanāgarī) are kept as they are.

To check that Aksharamukha follows the usual IAST conventions, I compared it with the human-keyed IAST of the
[Digital Sanskrit Buddhist Canon](https://github.com/meobtis/dsbc): for 338 DSBC works with both a Devanāgarī and a romanised
edition, the transliterated Devanāgarī agrees with the romanised edition word for word in the median case (0.999, ignoring
spelling of nasals and punctuation). Differences come from the two editions being keyed independently.

## Conversion conventions

TEI is richer than Markdown. The conversion keeps the text readable and keeps what a reader needs to cite it:

- **Verses** (`lg`, `l`) keep their lines, using Markdown hard breaks; a caesura is a space.
- **Base-text quotations** (`quote`), such as the root verses of a commentary, are blockquotes (`>`).
- **Speeches** in plays (`sp`) have the speaker in bold and stage directions in italics.
- **Notes** (`note`: variant readings, parallels, the editor's remarks) are Markdown footnotes (`[^1]`). The same goes for
  critical apparatus (`app`, `rdg`): the lemma stays in the text and the other readings are a footnote. When the editor
  corrected a reading (`choice` with `sic` and `corr`, or `subst`), the corrected reading is shown and the original is a
  footnote starting `sic:` or `del.:`.
- **Editorial marks**: text supplied by the editor is in ⟨angle brackets⟩ and text the editor considers surplus is in
  {braces}. `[…]` marks a gap.
- **Page breaks** of the base edition (the one with most page breaks in the file) are marked `[p. n]`. Folio breaks of
  manuscripts, and line breaks, are omitted; a word split across a line break is joined.
- **Headings** follow the `div`/`head` structure. Tables become Markdown tables.
- The text's own characters are kept as they are, except that Markdown and HTML control characters are escaped.
- Whether a text is `devanagari` or `romanized` is decided from its characters, not from its `xml:lang`: some Devanāgarī
  texts in SARIT carry no language tag.

For every text, the letters in the Markdown file agree with the letters in the TEI text to within about 1%, which is a check
that nothing was lost (the difference is mainly manuscript folio markers and ignored elements). What is **not** carried over:
manuscript descriptions and other header material beyond the fields above (see the TEI XML), and the precise layout of the
printed edition.

## Usage

Requires [uv](https://docs.astral.sh/uv/). The project pins Python 3.12, because Aksharamukha 2.3 does not run on Python 3.14
or later.

```bash
uv sync
uv run sarit sync       # clone or update SARIT-corpus into data/raw/ (git-ignored)
uv run sarit convert    # convert all texts in data/manifest.json to texts/, then write the IAST versions
uv run sarit transliterate   # only (re)write the IAST versions of the Devanāgarī texts
uv run sarit info
```

`uv run sarit sync --ref <commit>` converts a particular version of the corpus. When SARIT adds a text, add its SARIT file name
to `data/manifest.json` with a title, a category, `buddhist` and `language`, and run `sarit convert`. The two files in
SARIT-corpus that are not texts (`00-sarit-tei-header-template.xml` and the aggregator `saritcorpus.xml`) are not converted.
