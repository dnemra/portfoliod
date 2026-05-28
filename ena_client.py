from __future__ import annotations

import logging
from io import StringIO
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from config import (
    ENA_BROWSER_BASE_URL,
    ENA_PORTAL_BASE_URL,
    ENA_PROJECT_ACCESSION,
    HTTP_TIMEOUT_SECONDS,
    USER_AGENT,
)

LOGGER = logging.getLogger(__name__)


class ENAClient:
    def __init__(self, timeout: int = HTTP_TIMEOUT_SECONDS) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def _get_text(self, endpoint: str, params: dict[str, Any] | None = None, base_url: str = ENA_PORTAL_BASE_URL) -> str:
        url = f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"
        response = self.session.get(url, params=params, timeout=self.timeout)
        response.raise_for_status()
        return response.text

    def fetch_return_fields(self, result_type: str) -> list[str]:
        text = self._get_text("returnFields", params={"result": result_type})
        fields = [line.strip() for line in text.splitlines() if line.strip()]
        LOGGER.info("ENA returnFields for %s: %d fields discovered", result_type, len(fields))
        return fields

    def fetch_filereport(self, accession: str, result_type: str) -> pd.DataFrame:
        text = self._get_text(
            "filereport",
            params={
                "accession": accession,
                "result": result_type,
                "format": "tsv",
                "download": "true",
                "limit": 0,
            },
        )
        return self._tsv_to_dataframe(text)

    def fetch_search(self, result_type: str, query: str) -> pd.DataFrame:
        text = self._get_text(
            "search",
            params={
                "result": result_type,
                "query": query,
                "format": "tsv",
                "limit": 0,
            },
        )
        return self._tsv_to_dataframe(text)

    def fetch_study_xml(self, accession: str = ENA_PROJECT_ACCESSION) -> str:
        return self._get_text(f"xml/{accession}", base_url=ENA_BROWSER_BASE_URL)

    def fetch_result_type(self, accession: str, result_type: str) -> tuple[pd.DataFrame, str]:
        strategies: list[tuple[str, callable]] = [
            ("filereport", lambda: self.fetch_filereport(accession, result_type)),
        ]

        if result_type == "sample":
            query = f'study_accession="{accession}" OR secondary_study_accession="{accession}"'
            strategies.append(("search", lambda: self.fetch_search(result_type, query)))

        last_error: Exception | None = None
        for strategy_name, strategy in strategies:
            try:
                frame = strategy()
            except requests.RequestException as exc:
                last_error = exc
                LOGGER.warning("ENA %s request failed for %s: %s", strategy_name, result_type, exc)
                continue

            if frame.empty:
                LOGGER.warning("ENA %s returned an empty table for %s", strategy_name, result_type)
                continue

            LOGGER.info(
                "ENA %s returned %d rows and %d columns for %s",
                strategy_name,
                len(frame),
                len(frame.columns),
                result_type,
            )
            return frame, strategy_name

        if last_error:
            raise RuntimeError(f"Failed to fetch {result_type} metadata from ENA") from last_error
        return pd.DataFrame(), "empty"

    @staticmethod
    def save_raw_tsv(frame: pd.DataFrame, output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(output_path, sep="\t", index=False)

    @staticmethod
    def save_raw_text(text: str, output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(text, encoding="utf-8")

    @staticmethod
    def _tsv_to_dataframe(text: str) -> pd.DataFrame:
        stripped = text.strip()
        if not stripped:
            return pd.DataFrame()
        return pd.read_csv(StringIO(stripped), sep="\t", dtype=str).fillna("")
