"""USAspending still answers with the fields recompete-radar reads.   pytest -m network"""

import json
import urllib.request

import pytest

from recompete.data import API


@pytest.mark.network
def test_award_search_returns_end_dates():
    body = {
        "filters": {
            "award_type_codes": ["A", "B", "C", "D"],
            "naics_codes": {"require": ["541611"]},
            "time_period": [{"start_date": "2025-10-01", "end_date": "2026-09-30"}],
        },
        "fields": ["Award ID", "Recipient Name", "End Date", "Award Amount"],
        "limit": 5,
        "page": 1,
    }
    req = urllib.request.Request(
        f"{API}/search/spending_by_award/", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.load(r)["results"]
    assert res and all("End Date" in x for x in res)
