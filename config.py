from __future__ import annotations

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "akbari_ena.duckdb"
ANNOTATIONS_CSV = DATA_DIR / "annotations.csv"

ENA_PROJECT_ACCESSION = "PRJEB106907"
ENA_PORTAL_BASE_URL = "https://www.ebi.ac.uk/ena/portal/api"
ENA_BROWSER_BASE_URL = "https://www.ebi.ac.uk/ena/browser/api"
ENA_RESULT_TYPES = ("analysis", "read_run", "sample")
HTTP_TIMEOUT_SECONDS = 120
USER_AGENT = "akbari-ancient-dna-local-search/1.0"


def ensure_directories() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
