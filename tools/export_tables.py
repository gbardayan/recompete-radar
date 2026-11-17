"""Write analysis/upcoming.csv and analysis/offices.csv from a built database.

python tools/export_tables.py 2026-11-17
"""

import csv
import os
import sys
from datetime import date

from recompete.data import connect
from recompete.radar import STATUS_TEXT, office_profiles, upcoming

as_of = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "analysis")
os.makedirs(out, exist_ok=True)
con = connect()
items = upcoming(con, as_of, 18)
cols = [
    "final_end", "current_end", "status", "potential_value", "obligated", "recipient", "office", "office_code", "agency",
    "award_type", "piid", "vehicle", "set_aside", "competed", "offers", "pricing", "naics", "psc", "signals", "url",
]  # fmt: skip
with open(os.path.join(out, "upcoming.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(cols)
    for x in items:
        w.writerow([STATUS_TEXT[x[c]] if c == "status" else "; ".join(x[c]) if c == "signals" else x[c] for c in cols])
with open(os.path.join(out, "offices.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow([
        "office_code", "office", "agency", "awards", "obligated", "recipients", "median_offers", "one_offer_pct",
        "small_business_pct", "top_vendor", "top_vendor_pct", "due_18m", "due_18m_value",
    ])  # fmt: skip
    for o in office_profiles(con, as_of, 18):
        top = o["top_recipients"][0][0] if o["top_recipients"] else ""
        w.writerow([
            o["office_code"], o["office"], o["agency"], o["awards"], round(o["obligated"], 2), o["recipients"],
            o["median_offers"], o["one_offer_share"], o["small_business_share"], top, o["top_share"], o["due"],
            round(o["due_value"], 2),
        ])  # fmt: skip
print(len(items), "upcoming;", out)
