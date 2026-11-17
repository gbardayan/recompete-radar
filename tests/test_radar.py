from datetime import date

from recompete.radar import add_months, by_quarter, incumbent, office_profiles, signals, status, upcoming

TODAY = date(2026, 11, 17)


def test_add_months_clamps_to_month_end():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2027, 11, 30), 3) == date(2028, 2, 29)
    assert add_months(date(2026, 11, 17), 18) == date(2028, 5, 17)


def test_status():
    t = "2026-11-17"
    assert status("2027-03-01", "2027-03-01", t) == "final_period"
    assert status("2027-03-01", "2029-03-01", t) == "options_remaining"
    assert status("2025-03-01", "2027-03-01", t) == "end_date_not_updated"
    assert status("2025-03-01", "2025-03-01", t) == "ended"
    assert status(None, None, t) == "ended"


def test_signals():
    row = {
        "offers": 1.0,
        "competed": "NOT COMPETED",
        "set_aside": "SDVOSB SOLE SOURCE",
        "parent_type": "FSS",
        "parent_multiple": "MULTIPLE AWARD",
    }
    assert signals(row) == [
        "one offer last time",
        "not competed last time",
        "sole-source set-aside",
        "order on a GSA Schedule: only its holders can bid",
    ]
    single = {
        "offers": 4.0,
        "competed": "FULL AND OPEN COMPETITION",
        "set_aside": "",
        "parent_type": "IDC",
        "parent_multiple": "SINGLE AWARD",
    }
    assert signals(single) == ["order on a single-award IDIQ contract"]


def test_fiscal_quarters():
    items = [{"final_end": d, "potential_value": 1.0} for d in ("2026-10-01", "2026-12-31", "2027-01-02", "2027-09-30")]
    assert by_quarter(items) == [["FY27 Q1", 2, 2.0], ["FY27 Q2", 1, 1.0], ["FY27 Q4", 1, 1.0]]


def test_upcoming_window_and_order(con):
    items = upcoming(con, TODAY, 18)
    assert items, "the sample should have contracts coming due"
    assert all("2026-11-17" <= x["final_end"] <= "2028-05-17" for x in items)
    assert [x["potential_value"] for x in items] == sorted((x["potential_value"] for x in items), reverse=True)
    assert all(x["status"] != "ended" for x in items)
    sdv = upcoming(con, TODAY, 18, set_aside="SERVICE DISABLED")
    assert sdv and all("SERVICE DISABLED" in x["set_aside"] for x in sdv)


def test_office_profiles(con):
    offices = office_profiles(con, TODAY, 18, min_awards=5)
    assert offices == sorted(offices, key=lambda o: -o["obligated"])
    top = offices[0]
    assert 0 < top["top_share"] <= 100 and abs(sum(s for _, s in top["set_aside"]) - 100) < 0.5
    assert top["recipients"] >= len(top["top_recipients"])


def test_incumbent(con):
    name = con.execute("SELECT recipient FROM awards GROUP BY recipient ORDER BY count(*) DESC LIMIT 1").fetchone()[0]
    res = incumbent(con, name[:12], TODAY)
    assert res["awards"] >= 1 and name in res["recipients"]
    assert [x["final_end"] for x in res["live"]] == sorted(x["final_end"] for x in res["live"])
