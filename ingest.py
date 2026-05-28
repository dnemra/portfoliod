from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from config import ENA_PROJECT_ACCESSION, ENA_RESULT_TYPES, RAW_DIR, ensure_directories
from database import DatabaseManager
from ena_client import ENAClient


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
LOGGER = logging.getLogger(__name__)


def ingest_project(project_accession: str = ENA_PROJECT_ACCESSION, result_types: tuple[str, ...] = ENA_RESULT_TYPES) -> None:
    ensure_directories()
    client = ENAClient()
    db = DatabaseManager()

    try:
        study_xml = client.fetch_study_xml(project_accession)
        client.save_raw_text(study_xml, RAW_DIR / f"{project_accession}_study.xml")
        LOGGER.info("Saved ENA Browser XML for %s", project_accession)
    except Exception as exc:
        LOGGER.warning("Could not download ENA Browser XML for %s: %s", project_accession, exc)

    try:
        for result_type in result_types:
            LOGGER.info("Inspecting ENA return fields for result_type=%s", result_type)
            try:
                available_fields = client.fetch_return_fields(result_type)
                LOGGER.info("Available columns for %s: %s", result_type, ", ".join(available_fields))
            except Exception as exc:
                LOGGER.warning("Failed to inspect returnFields for %s: %s", result_type, exc)

            LOGGER.info("Fetching data for %s", result_type)
            frame, source_endpoint = client.fetch_result_type(project_accession, result_type)
            if frame.empty:
                LOGGER.warning("No rows returned for %s", result_type)
                continue

            LOGGER.info("Discovered columns for %s: %s", result_type, ", ".join(frame.columns))
            raw_path = RAW_DIR / f"{project_accession}_{result_type}.tsv"
            client.save_raw_tsv(frame, raw_path)
            db.write_raw_table(
                result_type=result_type,
                frame=frame,
                source_endpoint=source_endpoint,
                raw_file_path=str(raw_path),
            )

        db.rebuild_samples_index()
        db.import_annotation_csv()
        LOGGER.info("Ingestion completed successfully")
    finally:
        db.close()


def inspect_columns(result_type: str | None = None) -> None:
    db = DatabaseManager()
    try:
        selected = (result_type,) if result_type else ENA_RESULT_TYPES
        for current in selected:
            frame = db.inspect_table_columns(current)
            if frame.empty:
                LOGGER.info("No local raw table found for %s", current)
                continue
            LOGGER.info("Local normalized columns for %s:", current)
            for _, row in frame.iterrows():
                LOGGER.info("  %s (%s)", row["column_name"], row["column_type"])
    finally:
        db.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ingest ENA project metadata for PRJEB106907 into DuckDB.")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("ingest", help="Perform a full ingest from ENA.")
    subparsers.add_parser("refresh", help="Refresh existing local data from ENA.")

    inspect_parser = subparsers.add_parser("inspect-columns", help="Inspect locally stored columns.")
    inspect_parser.add_argument("--result-type", choices=ENA_RESULT_TYPES)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command in (None, "ingest", "refresh"):
        ingest_project()
        return 0

    if args.command == "inspect-columns":
        inspect_columns(result_type=args.result_type)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
