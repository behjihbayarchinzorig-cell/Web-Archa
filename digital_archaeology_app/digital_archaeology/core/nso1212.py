"""Read one small, public NSO/PxWeb indicator without storing it in the app database."""
from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from urllib.parse import quote

import pandas as pd
import requests

BASE_URL = "https://data.1212.mn/api/v1/en/NSO"
SECTOR = "Society, development"
SUBSECTOR = "Millennium Development Goals Indicators"
TABLE = "DT_NSO_2800_051V1.px"


class NSOError(RuntimeError):
    """The National Statistics Office API returned an error or unsupported shape."""


@dataclass
class NSOSeries:
    title: str
    frame: pd.DataFrame
    source_url: str


class NSOClient:
    def __init__(self, session: requests.Session | None = None, user_agent: str = "DigitalArchaeologyMN/0.1",
                 timeout: float = 30.0, min_interval: float = 1.1):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self.timeout = timeout
        self.min_interval = min_interval
        self._last_request: float | None = None
        self._request_lock = threading.Lock()

    def _wait_turn(self) -> None:
        now = time.monotonic()
        if self._last_request is not None:
            delay = self.min_interval - (now - self._last_request)
            if delay > 0:
                time.sleep(delay)
        self._last_request = time.monotonic()

    @property
    def endpoint(self) -> str:
        return "/".join((BASE_URL, quote(SECTOR, safe=""), quote(SUBSECTOR, safe=""), TABLE))

    def fetch_internet_users(self) -> NSOSeries:
        """Fetch all values for the small annual internet-use table and flatten JSON-stat2."""
        try:
            with self._request_lock:
                self._wait_turn()
                metadata_response = self.session.get(self.endpoint, timeout=self.timeout)
            metadata_response.raise_for_status()
            metadata = metadata_response.json()
        except (requests.RequestException, ValueError) as error:
            raise NSOError(f"Could not read the NSO table metadata: {error}") from error

        variables = metadata.get("variables")
        if not isinstance(variables, list) or not variables:
            raise NSOError("The NSO API returned no table dimensions.")
        query = []
        total = 1
        for variable in variables:
            codes = variable.get("values") or []
            if not codes:
                raise NSOError(f"The NSO table has no selectable values for {variable.get('text', 'a dimension')}.")
            total *= len(codes)
            query.append({"code": variable["code"], "selection": {"filter": "item", "values": codes}})
        if total > 5000:
            raise NSOError("The selected NSO table is larger than this view's safe request limit.")

        try:
            with self._request_lock:
                self._wait_turn()
                response = self.session.post(self.endpoint,
                                             json={"query": query, "response": {"format": "json-stat2"}},
                                             timeout=self.timeout)
            response.raise_for_status()
            result = response.json()
        except (requests.RequestException, ValueError) as error:
            raise NSOError(f"Could not retrieve NSO indicator values: {error}") from error

        frame = _jsonstat_frame(result)
        if frame.empty:
            raise NSOError("The NSO API returned no values for this table.")
        title = str(result.get("label") or metadata.get("title") or "Internet users per 1,000 population")
        page_url = ("https://data.1212.mn/pxweb/en/NSO/NSO__Society%2C%20development__"
                    "Millennium%20Development%20Goals%20Indicators/DT_NSO_2800_051V1.px/")
        return NSOSeries(title, frame, page_url)


def _jsonstat_frame(payload: dict) -> pd.DataFrame:
    """Convert a JSON-stat2 response to labeled rows without assuming dimension order."""
    dimensions = payload.get("dimension") or {}
    ids = payload.get("id") or list(dimensions)
    values = payload.get("value") or []
    sizes = payload.get("size") or []
    if not ids or not sizes or math.prod(sizes) != len(values):
        raise NSOError("The NSO API returned an invalid JSON-stat2 response.")

    labels_by_dimension = []
    for dimension_id in ids:
        dimension = dimensions.get(dimension_id) or {}
        category = dimension.get("category") or {}
        index = category.get("index") or {}
        labels = category.get("label") or {}
        if isinstance(index, dict):
            keys = sorted(index, key=lambda key: index[key])
        elif isinstance(index, list):
            keys = index
        else:
            keys = list(labels)
        labels_by_dimension.append([labels.get(key, key) for key in keys])

    rows = []
    for offset, cell_value in enumerate(values):
        coordinates = []
        remainder = offset
        for position, size in enumerate(sizes):
            stride = math.prod(sizes[position + 1:]) if position + 1 < len(sizes) else 1
            coordinates.append(remainder // stride)
            remainder %= stride
        row = {str(dimension_id): labels_by_dimension[pos][coord]
               for pos, (dimension_id, coord) in enumerate(zip(ids, coordinates))}
        row["Value"] = cell_value
        rows.append(row)
    return pd.DataFrame(rows)
