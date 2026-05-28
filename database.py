from __future__ import annotations

import json
import logging
import re
from typing import Any

import duckdb
import pandas as pd

from config import ANNOTATIONS_CSV, DB_PATH, ENA_PROJECT_ACCESSION, ensure_directories

LOGGER = logging.getLogger(__name__)


def normalize_column_name(name: str) -> str:
    value = re.sub(r"[^0-9a-zA-Z]+", "_", name.strip()).strip("_").lower()
    return value or "unnamed_column"


def normalize_columns(columns: list[str]) -> tuple[list[str], dict[str, str]]:
    counts: dict[str, int] = {}
    normalized: list[str] = []
    mapping: dict[str, str] = {}

    for original in columns:
        base = normalize_column_name(original)
        counts[base] = counts.get(base, 0) + 1
        final = base if counts[base] == 1 else f"{base}_{counts[base]}"
        normalized.append(final)
        mapping[final] = original

    return normalized, mapping


class DatabaseManager:
    def __init__(self, db_path: str = str(DB_PATH)) -> None:
        ensure_directories()
        self.db_path = db_path
        self.connection = duckdb.connect(self.db_path)
        self._initialize_metadata_tables()

    def close(self) -> None:
        self.connection.close()

    def _initialize_metadata_tables(self) -> None:
        self.connection.execute(
            """
            create table if not exists ena_ingest_metadata (
                result_type varchar primary key,
                source_project varchar,
                source_endpoint varchar,
                row_count bigint,
                raw_table_name varchar,
                raw_file_path varchar,
                fetched_at timestamp default current_timestamp,
                normalized_to_original_json varchar
            )
            """
        )
        self.connection.execute(
            """
            create table if not exists local_annotations (
                annotation_key varchar primary key,
                sample_accession varchar,
                analysis_accession varchar,
                run_accession varchar,
                study_accession varchar,
                y_haplogroup varchar,
                mt_haplogroup varchar,
                period_label varchar,
                region_label varchar,
                notes varchar
            )
            """
        )

    def seed_annotation_csv(self) -> None:
        if ANNOTATIONS_CSV.exists():
            return

        template = pd.DataFrame(
            columns=[
                "annotation_key",
                "sample_accession",
                "analysis_accession",
                "run_accession",
                "study_accession",
                "y_haplogroup",
                "mt_haplogroup",
                "period_label",
                "region_label",
                "notes",
            ]
        )
        template.to_csv(ANNOTATIONS_CSV, index=False)

    def import_annotation_csv(self) -> None:
        self.seed_annotation_csv()
        annotations = pd.read_csv(ANNOTATIONS_CSV, dtype=str).fillna("")
        self.connection.register("annotations_df", annotations)
        self.connection.execute("delete from local_annotations")
        self.connection.execute("insert into local_annotations select * from annotations_df")
        self.connection.unregister("annotations_df")

    def write_raw_table(
        self,
        result_type: str,
        frame: pd.DataFrame,
        source_endpoint: str,
        raw_file_path: str,
    ) -> dict[str, str]:
        raw_table_name = f"raw_{result_type}"
        normalized_frame = frame.copy()
        normalized_columns, mapping = normalize_columns(list(normalized_frame.columns))
        normalized_frame.columns = normalized_columns

        self.connection.register("raw_df", normalized_frame)
        self.connection.execute(f"create or replace table {raw_table_name} as select * from raw_df")
        self.connection.unregister("raw_df")

        self.connection.execute(
            """
            insert into ena_ingest_metadata (
                result_type,
                source_project,
                source_endpoint,
                row_count,
                raw_table_name,
                raw_file_path,
                fetched_at,
                normalized_to_original_json
            )
            values (?, ?, ?, ?, ?, ?, current_timestamp, ?)
            on conflict(result_type) do update set
                source_project = excluded.source_project,
                source_endpoint = excluded.source_endpoint,
                row_count = excluded.row_count,
                raw_table_name = excluded.raw_table_name,
                raw_file_path = excluded.raw_file_path,
                fetched_at = excluded.fetched_at,
                normalized_to_original_json = excluded.normalized_to_original_json
            """,
            [
                result_type,
                ENA_PROJECT_ACCESSION,
                source_endpoint,
                len(normalized_frame),
                raw_table_name,
                raw_file_path,
                json.dumps(mapping, ensure_ascii=True),
            ],
        )
        return mapping

    def rebuild_samples_index(self) -> None:
        parts: list[pd.DataFrame] = []

        for result_type in ("analysis", "read_run", "sample"):
            table_name = f"raw_{result_type}"
            if not self.table_exists(table_name):
                continue

            frame = self.connection.execute(f"select * from {table_name}").df().fillna("")
            if frame.empty:
                continue

            parts.append(self._build_unified_frame(frame, result_type))

        unified = pd.concat(parts, ignore_index=True) if parts else self._empty_samples_index()
        self.connection.register("samples_index_df", unified)
        self.connection.execute("create or replace table samples_index as select * from samples_index_df")
        self.connection.unregister("samples_index_df")

        self.connection.execute("create index if not exists idx_samples_index_result_type on samples_index(result_type)")
        self.connection.execute("create index if not exists idx_samples_index_sample_accession on samples_index(sample_accession)")
        self.connection.execute("create index if not exists idx_samples_index_analysis_accession on samples_index(analysis_accession)")
        self.connection.execute("create index if not exists idx_samples_index_run_accession on samples_index(run_accession)")
        self.connection.execute("create index if not exists idx_samples_index_study_accession on samples_index(study_accession)")

    def _build_unified_frame(self, frame: pd.DataFrame, result_type: str) -> pd.DataFrame:
        records: list[dict[str, Any]] = []
        ftp_columns = [col for col in frame.columns if "ftp" in col or col.endswith("_url") or "aspera" in col]

        for _, row in frame.iterrows():
            row_dict = {key: self._stringify(value) for key, value in row.to_dict().items()}
            record = {
                "source_project": ENA_PROJECT_ACCESSION,
                "result_type": result_type,
                "sample_accession": self._pick(row_dict, "sample_accession", "accession", result_type == "sample"),
                "analysis_accession": self._pick(row_dict, "analysis_accession", "analysis_accession", result_type == "analysis"),
                "run_accession": self._pick(row_dict, "run_accession", "accession", result_type == "read_run"),
                "study_accession": self._pick(
                    row_dict,
                    "study_accession",
                    "secondary_study_accession",
                    "project_accession",
                    "study",
                ),
                "scientific_name": self._pick(row_dict, "scientific_name"),
                "ftp_fields_json": json.dumps({col: row_dict.get(col, "") for col in ftp_columns if row_dict.get(col, "")}, ensure_ascii=True),
                "raw_row": json.dumps(row_dict, ensure_ascii=True),
            }
            records.append(record)

        return pd.DataFrame.from_records(records)

    def search_samples_index(
        self,
        query_text: str = "",
        result_type: str = "all",
        search_field: str = "y_haplogroup",
        limit: int = 500,
    ) -> pd.DataFrame:
        self.import_annotation_csv()

        if not self.table_exists("samples_index"):
            return pd.DataFrame()

        params: list[Any] = []
        clauses = ["1 = 1"]

        if result_type != "all":
            clauses.append("s.result_type = ?")
            params.append(result_type)

        if query_text.strip():
            needle = f"%{query_text.strip()}%"
            if search_field == "any":
                clauses.append(
                    """
                    (
                        cast(s.sample_accession as varchar) ilike ?
                        or cast(s.analysis_accession as varchar) ilike ?
                        or cast(s.run_accession as varchar) ilike ?
                        or cast(s.study_accession as varchar) ilike ?
                        or cast(s.scientific_name as varchar) ilike ?
                        or cast(s.raw_row as varchar) ilike ?
                        or cast(a.y_haplogroup as varchar) ilike ?
                        or cast(a.mt_haplogroup as varchar) ilike ?
                        or cast(a.period_label as varchar) ilike ?
                        or cast(a.region_label as varchar) ilike ?
                        or cast(a.notes as varchar) ilike ?
                    )
                    """
                )
                params.extend([needle] * 11)
            else:
                if search_field == "y_haplogroup":
                    clauses.append("cast(a.y_haplogroup as varchar) ilike ?")
                    params.append(needle)
                elif search_field == "mt_haplogroup":
                    clauses.append("cast(a.mt_haplogroup as varchar) ilike ?")
                    params.append(needle)
                elif search_field in {"sample_accession", "analysis_accession", "run_accession", "study_accession"}:
                    clauses.append(f"cast(s.{search_field} as varchar) ilike ?")
                    params.append(needle)
                else:
                    raise ValueError(f"Unsupported search field: {search_field}")

        sql = f"""
            select
                s.*,
                a.annotation_key,
                a.y_haplogroup,
                a.mt_haplogroup,
                a.period_label,
                a.region_label,
                a.notes
            from samples_index s
            left join local_annotations a
                on a.sample_accession = s.sample_accession
                or (a.analysis_accession <> '' and a.analysis_accession = s.analysis_accession)
                or (a.run_accession <> '' and a.run_accession = s.run_accession)
            where {" and ".join(clauses)}
            limit {int(limit)}
        """
        return self.connection.execute(sql, params).df()

    def inspect_table_columns(self, result_type: str) -> pd.DataFrame:
        table_name = f"raw_{result_type}"
        if not self.table_exists(table_name):
            return pd.DataFrame(columns=["column_name", "column_type"])
        return self.connection.execute(
            f"""
            select column_name, data_type as column_type
            from information_schema.columns
            where table_name = '{table_name}'
            order by ordinal_position
            """
        ).df()

    def table_exists(self, table_name: str) -> bool:
        count = self.connection.execute(
            """
            select count(*)
            from information_schema.tables
            where table_name = ?
            """,
            [table_name],
        ).fetchone()[0]
        return bool(count)

    @staticmethod
    def _empty_samples_index() -> pd.DataFrame:
        return pd.DataFrame(
            columns=[
                "source_project",
                "result_type",
                "sample_accession",
                "analysis_accession",
                "run_accession",
                "study_accession",
                "scientific_name",
                "ftp_fields_json",
                "raw_row",
            ]
        )

    @staticmethod
    def _pick(row_dict: dict[str, str], *keys: Any) -> str:
        for key in keys:
            if isinstance(key, bool):
                continue
            value = row_dict.get(str(key), "")
            if value:
                return value
        if keys and isinstance(keys[-1], bool) and keys[-1]:
            return row_dict.get("accession", "")
        return ""

    @staticmethod
    def _stringify(value: Any) -> str:
        if value is None:
            return ""
        return str(value)
