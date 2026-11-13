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

        fm = {"title": entry["title"], "category": entry["category"], "sarit_id": entry["id"],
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
        path.write_text(f"---\n{head}\n---\n\n# {entry['title']}\n\n{body}", encoding="utf-8")
        written.append((entry, script, path, len(conv.notes), path.stat().st_size))
        click.echo(f"  {entry['id']:32} {script:11} {path.stat().st_size // 1024:5} KB  {len(conv.notes):5} notes → {path.relative_to(TEXTS_DIR.parent)}")

    if not only:
        write_catalog(written, commit)
    click.echo(f"Converted {len(written)} texts.")


def write_catalog(written, commit):
    lines = [
        "# SARIT Buddhist texts: catalog\n",
        f"Buddhist Sanskrit texts from [SARIT]({CORPUS_WEB}) (Search and Retrieval of Indic Texts), converted to Markdown "
        f"from commit [`{commit[:10]}`]({CORPUS_WEB}/tree/{commit}).\n",
        f"**Total texts:** {len(written)}\n",
        "| Title | Author | Script | Licence | Markdown | TEI XML |",
        "|---|---|---|---|---|---|",
    ]
    for entry, script, path, _notes, _size in written:
        fm = yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])
        rel = path.relative_to(TEXTS_DIR)
        lines.append(
            f"| {entry['title']} | {fm.get('author', '')} | {script} | {fm.get('licence', '')} | "
            f"[{rel.stem}]({rel.as_posix().replace(' ', '%20')}) | [XML]({fm['source_url']}) |"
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
