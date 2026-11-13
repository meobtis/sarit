# SARIT Buddhist Sanskrit texts: TEI XML to Markdown

Buddhist Sanskrit texts from [SARIT](https://github.com/sarit/SARIT-corpus) (Search and Retrieval of Indic Texts),
converted from TEI P5 XML to Markdown. They are part of [MEOBTIS](https://meobtis.github.io), an index of Buddhist
texts in Sanskrit, alongside [meobtis/gretil](https://github.com/meobtis/gretil) and
[meobtis/dsbc](https://github.com/meobtis/dsbc).

**23 texts**, mostly Buddhist epistemology and logic (the Pramāṇavārttika and its commentaries, Dharmottara, Jitāri,
Ratnakīrti, Jñānaśrīmitra, Mokṣākaragupta), plus the *Tattvasaṅgrahapañjikā*, Āryadeva's *Caryāmelāpakapradīpa*
and the *Kāvyādarśa* with Ratnaśrījñāna's commentary. See [texts/CATALOG.md](texts/CATALOG.md). The texts are converted
from SARIT-corpus commit [`1eac9ee0b0`](https://github.com/sarit/SARIT-corpus/tree/1eac9ee0b055c8d11147edac4a75c76008ccc363).

## About SARIT

SARIT is a library of TEI-encoded Indic texts. From 2013 to 2017 it was funded by the German Research Foundation
(DFG) and the US National Endowment for the Humanities (NEH) as the project
*"SARIT: Enriching Digital Text Collections in Indology"*. Its Buddhist content concentrates on Buddhist epistemology
and logic (*pramāṇa*). The texts are critical editions: each is keyed in from a printed edition, which its header
names, and carries that edition's apparatus.

## Licence

**Each text keeps its own licence**, the one stated in its SARIT header, which is recorded in the
`licence` and `licence_url` fields of its front matter: for these 23 texts, Creative Commons Attribution-ShareAlike
(**CC BY-SA 4.0**, and **CC BY-SA 3.0** for two texts edited by Christian K. Wedemeyer). The conversion to Markdown is an
adaptation, so the Markdown files are distributed under the same licence as the text they come from. In line with the
licence, each file says that changes were made (`changes`) and credits the people and institutions named in the SARIT
header (`contributors`, `funder`, `copyright`). Please keep these when you reuse a text, and cite the printed edition
named in `source_edition`.

## Layout

```
texts/
├── CATALOG.md          catalogue with links to each Markdown file and its TEI XML
├── devanagari/         texts in Devanāgarī (12)
└── romanized/          texts in IAST (11)
data/manifest.json      the texts converted: SARIT file, title, category
src/sarit/              the converter (Python, run with uv)
```

Each Markdown file begins with YAML front matter:

```yaml
title: Nairātmyasiddhi
category: Buddhist Epistemology and Logic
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

## Conversion conventions

TEI is richer than Markdown. The conversion keeps the text readable and keeps what a reader needs to cite it:

- **Verses** (`lg`, `l`) keep their lines, using Markdown hard breaks.
- **Base-text quotations** (`quote`), such as the root verses of a commentary, are blockquotes (`>`).
- **Notes** (`note`: variant readings, parallels, the editor's remarks) are Markdown footnotes (`[^1]`).
  When the editor corrected a reading (`choice` with `sic` and `corr`), the corrected reading is shown and the
  original is a footnote starting `sic:`.
- **Editorial marks**: text supplied by the editor is in ⟨angle brackets⟩ and text the editor considers surplus is in
  {braces}. `[…]` marks a gap.
- **Page breaks** of the base edition (the one with most page breaks in the file) are marked `[p. n]`. Folio breaks of
  manuscripts, and line breaks, are omitted; a word split across a line break is joined.
- **Headings** follow the `div`/`head` structure. Tables become Markdown tables.
- The text's own characters are kept as they are, except that Markdown and HTML control characters are escaped.

What is **not** carried over: manuscript descriptions and other header material beyond the fields above (see the TEI
XML), and the precise layout of the printed edition.

## What is not included

SARIT-corpus has 83 texts. This repository has the Buddhist ones, excluding:

- non-Buddhist texts (Vedic, Hindu, Jain, medical and other works);
- Aśvaghoṣa's *Buddhacarita*, whose SARIT version (Peter Schreiner's, after Johnston) is coded for linguistic analysis
  with markers inside the words (`X(C … C)`, `*`, `+`) that do not suit reading. The [Digital Sanskrit Buddhist
  Canon](https://github.com/meobtis/dsbc) has the text.

## Usage

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run sarit sync       # clone or update SARIT-corpus into data/raw/ (git-ignored)
uv run sarit convert    # convert the texts in data/manifest.json to texts/
uv run sarit info
```

`uv run sarit sync --ref <commit>` converts a particular version of the corpus. To add a text, add its SARIT file name
to `data/manifest.json` and run `sarit convert`.
