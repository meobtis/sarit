import json
import re
import shutil
import subprocess
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path

import click
import yaml
from lxml import etree

from . import readable
from .config import BOUNDARIES_PATH, CORPUS_DIR, CORPUS_REPO, CORPUS_WEB, MANIFEST_PATH, RAW_DIR, TEXTS_DIR
from .converter import TeiConverter, header_authors, header_metadata
from .translit import capitalise, devanagari_to_iast, tool_version

# The folder of texts/ for each script.
SCRIPT_DIRS = {"deva": "devanagari", "iast": "romanized"}

# Languages of Devanāgarī texts in SARIT for which no IAST version is made.
NOT_TRANSLITERATED = {"braj", "avadhi"}

ILLEGAL = re.compile(r'[/\\:*?"<>|]+')


def safe_name(name: str) -> str:
    name = unicodedata.normalize("NFC", name)
    name = ILLEGAL.sub("_", name)
    return re.sub(r"\s+", " ", name).strip(". ")[:120] or "untitled"


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def load_manifest():
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


@click.group()
def main():
    """Convert the texts of SARIT (TEI XML) to Markdown."""


@main.command()
@click.option("--ref", default=None, help="Commit, tag or branch of SARIT-corpus to check out (default: latest on the default branch).")
def sync(ref):
    """Clone or update the SARIT corpus into data/raw/ (git-ignored)."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if (CORPUS_DIR / ".git").exists():
        git("fetch", "--quiet", "--tags", "origin", cwd=CORPUS_DIR)
    else:
        subprocess.run(["git", "clone", "--quiet", CORPUS_REPO, str(CORPUS_DIR)], check=True)
    # A branch name means the branch as it now is on the server, not a local branch left behind by the fetch.
    target = ref or "origin/HEAD"
    if ref and git("for-each-ref", f"refs/remotes/origin/{ref}", cwd=CORPUS_DIR):
        target = f"origin/{ref}"
    git("checkout", "--quiet", "--detach", target, cwd=CORPUS_DIR)
    click.echo(f"SARIT-corpus at {git('rev-parse', 'HEAD', cwd=CORPUS_DIR)} ({git('log', '-1', '--format=%cs', cwd=CORPUS_DIR)})")


@main.command()
@click.option("--only", default=None, help="Convert only this manifest id.")
def convert(only):
    """Convert the texts listed in data/manifest.json to Markdown in texts/."""
    if not (CORPUS_DIR / ".git").exists():
        raise click.ClickException("Run 'sarit sync' first.")
    commit = git("rev-parse", "HEAD", cwd=CORPUS_DIR)
    entries = [e for e in load_manifest() if not only or e["id"] == only]
    if not entries:
        raise click.ClickException(f"{only!r} is not in data/manifest.json")
    boundaries = json.loads(BOUNDARIES_PATH.read_text(encoding="utf-8"))["texts"]
    TEXTS_DIR.mkdir(parents=True, exist_ok=True)
    # Everything is written to a build folder and moved into texts/ only when all of it has succeeded.
    with tempfile.TemporaryDirectory(prefix=".build-", dir=TEXTS_DIR.parent) as folder:
        build = Path(folder)
        written = _convert_entries(entries, build, commit, boundaries)
        for _, script, path in written:
            if script == "deva":
                make_romanized(build, only=path.name)
        if only:
            _replace_text(build, only)
        else:  # whole folders, so that a text that changes script or title does not leave a stale file behind
            for sub in SCRIPT_DIRS.values():
                shutil.rmtree(TEXTS_DIR / sub, ignore_errors=True)
                if (build / sub).exists():
                    shutil.move(str(build / sub), str(TEXTS_DIR / sub))
    write_catalog(commit if not only else "")
    click.echo(f"Converted {len(written)} texts.")


def _replace_text(build: Path, text_id: str) -> None:
    """Move the files built for one text into texts/, removing the files it had before."""
    new = sorted(build.glob("*/*.md"))
    ids = {text_id, f"{text_id}-iast"}
    old = [p for p in TEXTS_DIR.glob("*/*.md") if read_text(p)[0].get("sarit_id") in ids]
    for path in new:
        target = TEXTS_DIR / path.parent.name / path.name
        if target.exists() and target not in old:
            raise click.ClickException(f"{target} belongs to another text; give one a different title in data/manifest.json")
    for path in old:
        path.unlink()
    for path in new:
        (TEXTS_DIR / path.parent.name).mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(TEXTS_DIR / path.parent.name / path.name))


def _convert_entries(entries, build: Path, commit: str, boundaries: dict) -> list:
    written = []
    for entry in entries:
        xml = CORPUS_DIR / f"{entry['id']}.xml"
        root = etree.parse(str(xml)).getroot()
        meta = header_metadata(root, entry.get("all_volumes", False))
        conv = TeiConverter(root, entry["id"], boundaries.get(entry["id"], ()))
        script = conv.script_name
        blocks = conv.to_blocks(entry["title"])
        # "author": "" in the manifest: the header names someone who is not the author.
        author = entry["author"] if "author" in entry else header_authors(root)

        fm = {"title": entry["title"], "category": entry["category"], "buddhist": entry["buddhist"],
              "language": entry["language"], "sarit_id": entry["id"],
              "source_url": f"{CORPUS_WEB}/blob/{commit}/{entry['id']}.xml", "script": script}
        if author:
            fm["author"] = author
        for key in ("source_edition", "contributors", "funder", "copyright", "licence", "licence_url"):
            if key in meta:
                fm[key] = meta[key]
        if entry.get("note"):
            fm["note"] = entry["note"]
        fm["sarit_commit"] = commit
        fm["changes"] = (
            "Converted from SARIT TEI XML to Markdown. Notes of the apparatus and alternative readings are footnotes; "
            "supplied text is in ⟨⟩ and surplus text in {}; page, folio and line numbers are omitted and section and "
            "verse numbers are kept."
        )
        if conv.stats["characters repaired"]:
            fm["changes"] += " Errors of encoding in the source (described in the README) are mended."

        unused = set(boundaries.get(entry["id"], ())) - conv.used_boundaries
        if unused:
            click.echo(f"  warning: word boundaries not found in {entry['id']}: {', '.join(sorted(unused))}", err=True)

        out_dir = build / SCRIPT_DIRS[script]
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{safe_name(entry['title'])}.md"
        if path.exists():
            raise click.ClickException(f"Two texts are called {entry['title']!r} ({path.name}); give one a different title in data/manifest.json")
        path.write_text(readable.document(fm, entry["title"], blocks), encoding="utf-8")
        written.append((entry, script, path))
        click.echo(f"  {entry['id']:32} {script:11} {path.stat().st_size // 1024:5} KB  {len(conv.notes):5} notes → texts/{path.relative_to(build)}")
    return written


def read_text(path: Path):
    """Split a Markdown file into (front matter dict, body)."""
    _, head, body = path.read_text(encoding="utf-8").split("---\n", 2)
    return yaml.safe_load(head), body


def make_romanized(texts_dir: Path = TEXTS_DIR, only: str = "*.md") -> int:
    """Write an IAST version of every Devanāgarī text to romanized/ (see ``sarit transliterate``)."""
    count = 0
    out_dir = texts_dir / "romanized"
    out_dir.mkdir(parents=True, exist_ok=True)
    version = tool_version()
    for path in sorted((texts_dir / "devanagari").glob("*.md")):
        if only != "*.md" and path.name != only:
            continue
        fm, body = read_text(path)
        if fm.get("language") in NOT_TRANSLITERATED:
            continue  # Braj and Awadhi are not Sanskrit: a mechanical IAST would misrepresent them
        target = out_dir / path.name
        if target.exists() and "transliterated_from" not in read_text(target)[0]:
            raise click.ClickException(f"{target} exists and is not a transliteration; refusing to overwrite it")
        new = {}
        for key, value in fm.items():
            if key == "author":
                new[key] = "; ".join(capitalise(devanagari_to_iast(x)) for x in value.split("; "))
            elif key == "source_edition":
                new[key] = devanagari_to_iast(value)
            elif key == "sarit_id":
                new[key] = f"{value}-iast"
            elif key == "script":
                new[key] = "iast"
                new["transliterated_from"] = f"texts/devanagari/{path.name}"
                new["transliteration"] = {
                    "tool": version,
                    "from": "Devanagari",
                    "to": "IAST",
                    "note": "Machine transliteration of the Devanāgarī edition, which is the authoritative text. "
                    "Dandas are written | and ||.",
                }
            elif key == "changes":
                new[key] = f"{value} Transliterated from Devanāgarī to IAST with {version}."
            else:
                new[key] = value
        # Transliterated digits can open a numbered list ("1."), as Devanāgarī digits cannot: escape them.
        body = re.sub(
            r"(?m)^((?:> |- |\[\^\d+\]: )*)(\d{1,9})([.)])(?=\s|$)", r"\1\2\\\3", devanagari_to_iast(body)
        )
        target.write_text(readable.front_matter(new) + body, encoding="utf-8")
        count += 1
        click.echo(f"  IAST   {path.stem[:50]:50} {target.stat().st_size // 1024:5} KB")
    return count


@main.command()
def transliterate():
    """Write an IAST version of every Devanāgarī text to texts/romanized/ with Aksharamukha."""
    n = make_romanized()
    write_catalog("")  # the texts stay at the commit they were converted from
    click.echo(f"Transliterated {n} texts.")


def write_catalog(commit: str):
    rows = []
    for path in TEXTS_DIR.glob("*/*.md"):
        fm, _ = read_text(path)
        rows.append((path, fm))
    if not commit:  # not a full conversion: the commit that most of the texts were converted from
        found = Counter(fm["sarit_commit"] for _, fm in rows if fm.get("sarit_commit"))
        commit = max(sorted(found), key=found.__getitem__, default="")
    rows.sort(key=lambda r: (not r[1].get("buddhist", True), r[1]["category"], r[1]["title"].lower(), r[0].parent.name))
    buddhist = sum(1 for _, fm in rows if fm.get("buddhist", True) and "transliterated_from" not in fm)
    texts = sum(1 for _, fm in rows if "transliterated_from" not in fm)
    lines = [
        "# SARIT texts: catalog\n",
        f"All texts of [SARIT]({CORPUS_WEB}) (Search and Retrieval of Indic Texts), converted to Markdown from commit "
        f"[`{commit[:10]}`]({CORPUS_WEB}/tree/{commit}). **{texts} texts**: {buddhist} Buddhist (`buddhist: true`) and "
        f"{texts - buddhist} on other subjects (`buddhist: false`, kept so that this repository is complete). Every Sanskrit text "
        "in Devanāgarī also has an IAST version, transliterated with Aksharamukha.\n",
        f"**Total files:** {len(rows)}\n",
        "| Title | Author | Category | Buddhist | Script | Licence | Markdown | TEI XML |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for path, fm in rows:
        rel = path.relative_to(TEXTS_DIR)
        script = SCRIPT_DIRS[fm["script"]] + (" (transliterated)" if "transliterated_from" in fm else "")
        lines.append(
            f"| {fm['title']} | {fm.get('author', '')} | {fm['category']} | {'yes' if fm.get('buddhist', True) else 'no'} | "
            f"{script} | {fm.get('licence', '')} | [{rel.stem}]({rel.as_posix().replace(' ', '%20')}) | [XML]({fm['source_url']}) |"
        )
    (TEXTS_DIR / "CATALOG.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


@main.command()
def info():
    """Show the state of the checkout and the manifest."""
    manifest = load_manifest()
    click.echo(f"{len(manifest)} texts in manifest")
    if (CORPUS_DIR / ".git").exists():
        click.echo(f"SARIT-corpus at {git('rev-parse', 'HEAD', cwd=CORPUS_DIR)}")
    else:
        click.echo("SARIT-corpus not synced (run 'sarit sync')")
    click.echo(f"{len(list(TEXTS_DIR.glob('*/*.md')))} Markdown files in texts/")
