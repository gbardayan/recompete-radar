from datetime import date

from recompete.data import read_zip, request_body, trim

FIXTURE = __import__("os").path.join(__import__("os").path.dirname(__file__), "fixtures", "usaspending_sample.zip")


def test_trim_types_and_set_aside():
    r = trim(
        {
            "total_obligated_amount": "1234.5",
            "number_of_offers_received": "",
            "period_of_performance_potential_end_date": "2027-05-10 00:00:00",
            "type_of_set_aside": "NO SET ASIDE USED.",
            "recipient_name": " ACME LLC ",
        }
    )
    assert r["obligated"] == 1234.5 and r["offers"] is None and r["potential_end"] == "2027-05-10"
    assert r["set_aside"] == "" and r["recipient"] == "ACME LLC"


def test_request_body():
    b = request_body(["541611"], ["Department of Veterans Affairs"], date(2023, 10, 1), date(2026, 11, 17), psc=["R499"])
    f = b["filters"]
    assert f["award_type_codes"] == ["A", "B", "C", "D"] and f["naics_codes"] == {"require": ["541611"]}
    assert f["time_period"][0] == {"start_date": "2023-10-01", "end_date": "2026-11-17", "date_type": "action_date"}
    assert f["agencies"][0]["tier"] == "toptier" and f["psc_codes"] == {"require": [["R499"]]}


def test_zip_reader_skips_subawards():
    rows = list(read_zip(FIXTURE))
    assert len(rows) == 150 and all(r["key"].startswith("CONT_AWD_") for r in rows)


def test_build(con):
    assert con.execute("SELECT count(*) FROM awards").fetchone()[0] == 150
    assert con.execute("SELECT value FROM meta WHERE key = 'latest_action'").fetchone()[0] >= "2025"
