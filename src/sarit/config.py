from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
MANIFEST_PATH = DATA_DIR / "manifest.json"
BOUNDARIES_PATH = DATA_DIR / "word-boundaries.json"
RAW_DIR = DATA_DIR / "raw"
CORPUS_DIR = RAW_DIR / "SARIT-corpus"
TEXTS_DIR = ROOT / "texts"

CORPUS_REPO = "https://github.com/sarit/SARIT-corpus.git"
CORPUS_WEB = "https://github.com/sarit/SARIT-corpus"
SARIT_HOME = "https://sarit.indology.info"
