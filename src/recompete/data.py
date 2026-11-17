"""Pull federal contract awards from USAspending and keep the fields a recompete search needs.

USAspending's bulk download endpoint builds a zip of prime award summaries (one row per
contract or order, with its latest values) for a set of filters. It takes from seconds to
minutes; the job is polled until the file is ready.
"""

from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import time
import urllib.request
import zipfile
from datetime import date
from typing import Dict, Iterable, List, Optional

API = "https://api.usaspending.gov/api/v2"
CACHE = os.path.expanduser(os.environ.get("RECOMPETE_CACHE", "~/.cache/recompete-radar"))
DB_NAME = "awards.sqlite"
CONTRACT_TYPES = ["A", "B", "C", "D"]  # BPA call, purchase order, delivery order, definitive contract

COLUMNS = {
    "contract_award_unique_key": "key",
    "award_id_piid": "piid",
    "parent_award_id_piid": "parent_piid",
    "parent_award_agency_name": "parent_agency",
    "parent_award_type": "parent_type",
    "parent_award_single_or_multiple": "parent_multiple",
    "award_type": "award_type",
    "total_obligated_amount": "obligated",
    "current_total_value_of_award": "current_value",
    "potential_total_value_of_award": "potential_value",
    "award_base_action_date": "base_date",
    "award_latest_action_date": "latest_action",
    "period_of_performance_start_date": "start",
    "period_of_performance_current_end_date": "current_end",
    "period_of_performance_potential_end_date": "potential_end",
    "solicitation_identifier": "solicitation",
    "awarding_agency_name": "agency",
    "awarding_sub_agency_name": "sub_agency",
    "awarding_office_code": "office_code",
    "awarding_office_name": "office",
    "recipient_uei": "uei",
    "recipient_name": "recipient",
    "recipient_parent_name": "recipient_parent",
    "primary_place_of_performance_state_code": "state",
    "type_of_contract_pricing": "pricing",
    "product_or_service_code": "psc",
    "product_or_service_code_description": "psc_desc",
    "naics_code": "naics",
    "naics_description": "naics_desc",
    "extent_competed": "competed",
    "solicitation_procedures": "procedures",
    "type_of_set_aside": "set_aside",
    "number_of_offers_received": "offers",
    "contracting_officers_determination_of_business_size": "business_size",
    "usaspending_permalink": "url",
    "last_modified_date": "modified",
}
NUMERIC = {"obligated", "current_value", "potential_value", "offers"}
DATES = {"base_date", "latest_action", "start", "current_end", "potential_end"}


def _post(path: str, body: Dict[str, object]) -> Dict[str, object]:
    req = urllib.request.Request(f"{API}{path}", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def _get(url: str) -> Dict[str, object]:
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def request_body(
    naics: List[str], agencies: Optional[List[str]], start: date, end: date, psc: Optional[List[str]] = None
) -> Dict[str, object]:
    filters: Dict[str, object] = {
        "award_type_codes": CONTRACT_TYPES,
        "time_period": [{"start_date": start.isoformat(), "end_date": end.isoformat(), "date_type": "action_date"}],
    }
    if naics:
        filters["naics_codes"] = {"require": list(naics)}
    if psc:
        filters["psc_codes"] = {"require": [[p] for p in psc]}
    if agencies:
        filters["agencies"] = [{"type": "awarding", "tier": "toptier", "name": a} for a in agencies]
    return {"filters": filters, "file_format": "csv"}


def fetch(dest: str, body: Dict[str, object], timeout: int = 1800, poll: int = 15, log=print) -> str:
    """Ask USAspending to build the file, wait for it, download it. Returns the zip path."""
    os.makedirs(dest, exist_ok=True)
    job = _post("/download/awards/", body)
    name, url = job["file_name"], job["file_url"]
    log(f"requested {name}")
    waited = 0
    while True:
        status = _get(f"{API}/download/status?file_name={name}")
        if status["status"] == "finished":
            break
        if status["status"] == "failed":
            raise RuntimeError(f"USAspending could not build {name}: {status.get('message')}")
        if waited >= timeout:
            raise TimeoutError(f"{name} not ready after {timeout} s; check {API}/download/status?file_name={name}")
        log(f"  {status['status']}: {status.get('total_rows') or 0} rows so far")
        time.sleep(poll)
        waited += poll
    path = os.path.join(dest, name)
    urllib.request.urlretrieve(url, path + ".part")
    os.replace(path + ".part", path)
    return path


def read_zip(path: str) -> Iterable[Dict[str, object]]:
    """Rows of every prime award summary file for contracts in the zip, trimmed to COLUMNS."""
    with zipfile.ZipFile(path) as z:
        for name in sorted(n for n in z.namelist() if "Contracts_PrimeAwardSummaries" in n):
            with z.open(name) as fh:
                for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace")):
                    yield trim(row)


def trim(row: Dict[str, str]) -> Dict[str, object]:
    out: Dict[str, object] = {}
    for src, dst in COLUMNS.items():
        v = (row.get(src) or "").strip()
        if dst in NUMERIC:
            try:
                out[dst] = float(v) if v else None
            except ValueError:
                out[dst] = None
        elif dst in DATES:
            out[dst] = v[:10] or None
        else:
            out[dst] = v
    out["set_aside"] = "" if out["set_aside"].upper() in ("NO SET ASIDE USED.", "NO SET ASIDE USED") else out["set_aside"]
    return out


def build(zip_paths: Iterable[str], db_path: str, query: Optional[Dict[str, object]] = None) -> int:
    tmp = db_path + ".building"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    cols = list(COLUMNS.values())
    con.execute(f"CREATE TABLE awards ({', '.join(c + (' REAL' if c in NUMERIC else ' TEXT') for c in cols)}, PRIMARY KEY (key))")
    sql = f"INSERT OR REPLACE INTO awards ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})"
    n = 0
    for zp in zip_paths:
        batch = []
        for rec in read_zip(zp):
            batch.append(tuple(rec[c] for c in cols))
            if len(batch) >= 5000:
                con.executemany(sql, batch)
                n += len(batch)
                batch = []
        con.executemany(sql, batch)
        n += len(batch)
    for idx in ("office_code", "recipient", "potential_end", "naics"):
        con.execute(f"CREATE INDEX ix_{idx} ON awards ({idx})")
    con.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    latest = con.execute("SELECT max(latest_action) FROM awards").fetchone()[0]
    con.executemany(
        "INSERT INTO meta VALUES (?, ?)",
        [("built", date.today().isoformat()), ("latest_action", latest or ""), ("query", json.dumps(query or {}))],
    )
    con.commit()
    con.close()
    os.replace(tmp, db_path)
    return n


def connect(cache: str = CACHE) -> sqlite3.Connection:
    path = os.path.join(cache, DB_NAME)
    if not os.path.exists(path):
        raise SystemExit(f"no database in {cache}; run `recompete fetch` first")
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def meta(con: sqlite3.Connection, key: str) -> str:
    row = con.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else ""
