import unittest
from unittest.mock import Mock

from core.data_mn import fetch_telecommunications
from core.nso1212 import NSOClient, _jsonstat_frame


class FakeResponse:
    def __init__(self, payload=None, text="", content=b"", status=200):
        self._payload = payload
        self.text = text
        self.content = content
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


class ContextSourceClientTests(unittest.TestCase):
    def test_nso_client_reads_metadata_then_json_stat2(self):
        session = Mock()
        session.headers = {}
        session.get.return_value = FakeResponse({
            "title": "Internet use",
            "variables": [{"code": "Time", "values": ["2023", "2024"]}],
        })
        session.post.return_value = FakeResponse({
            "label": "Internet use",
            "id": ["Time"],
            "size": [2],
            "value": [10, 12],
            "dimension": {"Time": {"category": {
                "index": {"2023": 0, "2024": 1},
                "label": {"2023": "2023", "2024": "2024"},
            }}},
        })
        result = NSOClient(session=session, min_interval=0).fetch_internet_users()
        self.assertEqual(result.title, "Internet use")
        self.assertEqual(result.frame["Value"].tolist(), [10, 12])
        session.get.assert_called_once()
        session.post.assert_called_once()

    def test_datamn_client_reads_published_csv_shape(self):
        session = Mock()
        session.headers = {}
        session.get.return_value = FakeResponse(content=(
            b"year,indicator,value\n1940,Post offices (count),25.0\n1947,Post offices (count),30.0\n"
        ))
        frame = fetch_telecommunications(session=session)
        self.assertEqual(list(frame.columns), ["year", "indicator", "value"])
        self.assertEqual(frame["value"].tolist(), [25.0, 30.0])
        session.get.assert_called_once()


class NSOJsonStatTests(unittest.TestCase):
    def test_dense_json_stat2_is_flattened_with_labels(self):
        payload = {
            "id": ["Region", "Time"],
            "size": [2, 2],
            "value": [12.0, 15.0, 20.0, 24.0],
            "dimension": {
                "Region": {"category": {
                    "index": {"national": 0, "capital": 1},
                    "label": {"national": "National", "capital": "Capital"},
                }},
                "Time": {"category": {
                    "index": {"y2023": 0, "y2024": 1},
                    "label": {"y2023": "2023", "y2024": "2024"},
                }},
            },
        }
        frame = _jsonstat_frame(payload)
        self.assertEqual(list(frame.columns), ["Region", "Time", "Value"])
        self.assertEqual(frame["Value"].tolist(), [12.0, 15.0, 20.0, 24.0])
        self.assertEqual(frame.loc[3, "Time"], "2024")

    def test_invalid_json_stat2_shape_raises_clear_error(self):
        with self.assertRaisesRegex(RuntimeError, "invalid JSON-stat2"):
            _jsonstat_frame({"id": ["Time"], "size": [2], "value": [1], "dimension": {}})


if __name__ == "__main__":
    unittest.main()
