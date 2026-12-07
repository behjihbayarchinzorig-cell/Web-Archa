"""Read the Data.mn published CSV for Mongolia's historical telecom indicators."""
from __future__ import annotations

from io import BytesIO

import pandas as pd
import requests

CSV_URL = "https://data.mn/datasets/telecommunications-national-en.csv"
DATASET_URL = "https://data.mn/en/data/telecommunications-national"


class DataMNError(RuntimeError):
    """Data.mn could not provide a readable CSV dataset."""


def fetch_telecommunications(session: requests.Session | None = None, user_agent: str = "DigitalArchaeologyMN/0.1") -> pd.DataFrame:
    """Fetch the public CSV once; callers cache the result and do not persist it."""
    client = session or requests.Session()
    client.headers.update({"User-Agent": user_agent})
    try:
        response = client.get(CSV_URL, timeout=30)
        response.raise_for_status()
        frame = pd.read_csv(BytesIO(response.content))
    except (requests.RequestException, pd.errors.ParserError, pd.errors.EmptyDataError,
            UnicodeDecodeError, ValueError) as error:
        raise DataMNError(f"Could not load Data.mn's telecommunications CSV: {error}") from error
    if frame.empty or frame.shape[1] < 2:
        raise DataMNError("Data.mn returned an empty or unsupported dataset.")
    frame.columns = [str(column).strip() for column in frame.columns]
    return frame
