import json
import re
import subprocess
import unicodedata
from pathlib import Path

import click
import yaml
from lxml import etree

from .config import CORPUS_DIR, CORPUS_REPO, CORPUS_WEB, MANIFEST_PATH, RAW_DIR, TEXTS_DIR
from .converter import TeiConverter, header_authors, header_metadata
from .translit import capitalise, devanagari_to_iast, tool_version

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
    """Convert Buddhist Sanskrit texts from SARIT (TEI XML) to Markdown."""


@main.command()
@click.option("--ref", default=None, help="Commit, tag or branch of SARIT-corpus to use (default: latest on the default branch).")
def sync(ref):
    """Clone or update the SARIT corpus into data/raw/ (git-ignored)."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if (CORPUS_DIR / ".git").exists():
        git("fetch", "--quiet", "origin", cwd=CORPUS_DIR)
        git("checkout", "--quiet", ref or "origin/HEAD", cwd=CORPUS_DIR)
    else:
        subprocess.run(["git", "clone", "--quiet", CORPUS_REPO, str(CORPUS_DIR)], check=True)
        if ref:
            git("checkout", "--quiet", ref, cwd=CORPUS_DIR)
    click.echo(f"SARIT-corpus at {git('rev-parse', 'HEAD', cwd=CORPUS_DIR)} ({git('log', '-1', '--format=%cs', cwd=CORPUS_DIR)})")


@main.command()
@click.option("--only", default=None, help="Convert only this manifest id.")
def convert(only):
    """Convert the texts listed in data/manifest.json to Markdown in texts/."""
    if not (CORPUS_DIR / ".git").exists():
        raise click.ClickException("Run 'sarit sync' first.")
    commit = git("rev-parse", "HEAD", cwd=CORPUS_DIR)
    if not only:  # start clean, so that a text that changes script does not leave a stale file behind
        for sub in ("devanagari", "romanized"):
            for old in (TEXTS_DIR / sub).glob("*.md"):
                old.unlink()
    entries = [e for e in load_manifest() if not only or e["id"] == only]
    written = []
    for entry in entries:
        xml = CORPUS_DIR / f"{entry['id']}.xml"
        root = etree.parse(str(xml)).getroot()
        conv = TeiConverter(root)
        script = conv.script(root)
        body = conv.to_markdown()
        # Drop a heading that only repeats the title.
        body = re.sub(r"^(\s*`\[p\. [^\]]*\]`\s*)?## " + re.escape(entry["title"]) + r"\n+", lambda m: m.group(1) or "", body, count=1)
        meta = header_metadata(root)
        author = entry.get("author") or header_authors(root)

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
            "Converted from SARIT TEI XML to Markdown. Notes of the apparatus are footnotes; supplied text is in ⟨⟩ "
            "and surplus text in {}; page breaks of the base edition are marked [p. n]; manuscript folio and line "
            "breaks are omitted."
        )
        head = yaml.dump(fm, allow_unicode=True, default_flow_style=False, sort_keys=False, width=100).strip()

        out_dir = TEXTS_DIR / script
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{safe_name(entry['title'])}.md"
        if path.exists():
            raise click.ClickException(f"Two texts are called {entry['title']!r} ({path.name}); give one a different title in data/manifest.json")
        path.write_text(f"---\n{head}\n---\n\n# {entry['title']}\n\n{body}", encoding="utf-8")
        written.append((entry, script, path, len(conv.notes), path.stat().st_size))
        click.echo(f"  {entry['id']:32} {script:11} {path.stat().st_size // 1024:5} KB  {len(conv.notes):5} notes → {path.relative_to(TEXTS_DIR.parent)}")

    click.echo(f"Converted {len(written)} texts.")
    if not only:
        make_romanized()
        write_catalog(commit)


def read_text(path: Path):
    """Split a Markdown file into (front matter dict, body)."""
    _, head, body = path.read_text(encoding="utf-8").split("---\n", 2)
    return yaml.safe_load(head), body


def make_romanized() -> int:
    """Write an IAST version of every Devanāgarī text to texts/romanized/ (see ``sarit transliterate``)."""
    count = 0
    out_dir = TEXTS_DIR / "romanized"
    out_dir.mkdir(parents=True, exist_ok=True)
    version = tool_version()
    for path in sorted((TEXTS_DIR / "devanagari").glob("*.md")):
        fm, body = read_text(path)
        if fm.get("language") in NOT_TRANSLITERATED:
            continue  # Braj and Awadhi are not Sanskrit: a mechanical IAST would misrepresent them
        target = out_dir / path.name
        if target.exists() and "transliterated_from" not in read_text(target)[0]:
            raise click.ClickException(f"{target} exists and is not a transliteration; refusing to overwrite it")
        new = {}
        for key, value in fm.items():
            if key == "sarit_id":
                new[key] = f"{value}-iast"
            elif key == "script":
                new[key] = "romanized"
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
        head = yaml.dump(new, allow_unicode=True, default_flow_style=False, sort_keys=False, width=100).strip()
        target.write_text(f"---\n{head}\n---\n{devanagari_to_iast(body)}", encoding="utf-8")
        count += 1
        click.echo(f"  IAST   {path.stem[:50]:50} {target.stat().st_size // 1024:5} KB")
    return count


@main.command()
def transliterate():
    """Write an IAST version of every Devanāgarī text to texts/romanized/ with Aksharamukha."""
    n = make_romanized()
    write_catalog(git("rev-parse", "HEAD", cwd=CORPUS_DIR) if (CORPUS_DIR / ".git").exists() else "")
    click.echo(f"Transliterated {n} texts.")


def write_catalog(commit: str):
    rows = []
    for path in TEXTS_DIR.glob("*/*.md"):
        fm, _ = read_text(path)
        rows.append((path, fm))
    commit = commit or rows[0][1].get("sarit_commit", "")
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
        script = fm["script"] + (" (transliterated)" if "transliterated_from" in fm else "")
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
