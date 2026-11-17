"""Which contracts reach their last possible end date soon, and what the last competition for them looked like.

A contract's current end date moves each time the government exercises an option; its
potential end date is the last day it can run if every option is exercised. A contract
can be extended past the potential end only by a new justification (a bridge or a
sole-source extension), so the potential end date is when the requirement has to be
competed again. USAspending sometimes leaves the current end date behind after an
option is exercised; such contracts are reported as running toward their potential end.
"""

from __future__ import annotations

import re
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import date
from typing import Dict, List, Optional


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise ValueError(d)


def status(current_end: Optional[str], potential_end: Optional[str], today: str) -> str:
    final = max(x for x in (current_end, potential_end) if x) if (current_end or potential_end) else None
    if not final or final < today:
        return "ended"
    if current_end and current_end < today:
        return "end_date_not_updated"  # running on an option USAspending has not recorded, or ending early
    if potential_end and current_end and potential_end > current_end:
        return "options_remaining"
    return "final_period"


VEHICLES = {
    "FSS": "a GSA Schedule",
    "GWAC": "a GWAC",
    "IDC": "an IDIQ contract",
    "BPA": "a BPA",
    "BOA": "a basic ordering agreement",
}

STATUS_TEXT = {
    "final_period": "In its last period: no options left",
    "options_remaining": "Options remain",
    "end_date_not_updated": "Current end date has passed; running toward the potential end",
    "ended": "Ended",
}


def signals(r: sqlite3.Row) -> List[str]:
    out = []
    if r["offers"] == 1:
        out.append("one offer last time")
    comp = (r["competed"] or "").upper()
    if "NOT COMPETED" in comp or "NOT AVAILABLE" in comp:
        out.append("not competed last time")
    if "SOLE SOURCE" in (r["set_aside"] or "").upper():
        out.append("sole-source set-aside")
    if r["parent_type"]:
        vehicle = VEHICLES.get(r["parent_type"], r["parent_type"])
        if (r["parent_multiple"] or "").upper().startswith("MULT"):
            out.append(f"order on {vehicle}: only its holders can bid")
        else:
            out.append(f"order on a single-award {re.sub(r'^an? ', '', vehicle)}")
    return out


def upcoming(
    con: sqlite3.Connection,
    today: Optional[date] = None,
    months: int = 18,
    office: Optional[str] = None,
    min_value: float = 0,
    set_aside: Optional[str] = None,
) -> List[Dict[str, object]]:
    """Contracts whose potential end date falls within the window, largest first."""
    today = today or date.today()
    lo, hi = today.isoformat(), add_months(today, months).isoformat()
    sql = "SELECT * FROM awards WHERE coalesce(potential_end, current_end) BETWEEN ? AND ? AND coalesce(potential_value, 0) >= ?"
    args: List[object] = [lo, hi, min_value]
    if office:
        sql += " AND (office_code = ? OR office LIKE ?)"
        args += [office, f"%{office}%"]
    if set_aside:
        sql += " AND set_aside LIKE ?"
        args.append(f"%{set_aside}%")
    out = []
    for r in con.execute(sql, args):
        final = max(x for x in (r["current_end"], r["potential_end"]) if x)
        out.append({
            "piid": r["piid"], "final_end": final, "current_end": r["current_end"],
            "status": status(r["current_end"], r["potential_end"], lo),
            "potential_value": r["potential_value"] or 0.0, "obligated": r["obligated"] or 0.0,
            "recipient": r["recipient"], "office": r["office"], "office_code": r["office_code"],
            "agency": r["sub_agency"] or r["agency"], "award_type": r["award_type"],
            "vehicle": f"{r['parent_type']} {r['parent_piid']}".strip() if r["parent_piid"] else "",
            "set_aside": r["set_aside"], "competed": r["competed"],
            "offers": int(r["offers"]) if r["offers"] is not None else None,
            "pricing": r["pricing"], "naics": r["naics"], "psc": r["psc"], "psc_desc": r["psc_desc"], "start": r["start"],
            "business_size": r["business_size"], "signals": signals(r), "url": r["url"],
        })  # fmt: skip
    out.sort(key=lambda x: -x["potential_value"])
    return out


def _share(counter: Counter, total: int) -> List[List[object]]:
    return [[k or "(none recorded)", round(100 * v / total, 1)] for k, v in counter.most_common()]


def office_profiles(
    con: sqlite3.Connection, today: Optional[date] = None, months: int = 18, min_awards: int = 10
) -> List[Dict[str, object]]:
    """How each office buys: set-asides, competition, vehicles, and how concentrated its spending is."""
    today = today or date.today()
    lo, hi = today.isoformat(), add_months(today, months).isoformat()
    groups: Dict[str, List[sqlite3.Row]] = defaultdict(list)
    for r in con.execute("SELECT * FROM awards"):
        groups[r["office_code"]].append(r)
    out = []
    for code, rs in groups.items():
        if len(rs) < min_awards:
            continue
        offers = [r["offers"] for r in rs if r["offers"] is not None and r["offers"] > 0]
        by_recipient: Dict[str, float] = defaultdict(float)
        for r in rs:
            by_recipient[r["recipient"]] += r["obligated"] or 0.0
        total = sum(by_recipient.values())
        top = sorted(by_recipient.items(), key=lambda kv: -kv[1])
        due = [r for r in rs if lo <= (r["potential_end"] or r["current_end"] or "") <= hi]
        out.append({
            "office_code": code, "office": Counter(r["office"] for r in rs).most_common(1)[0][0],
            "agency": Counter(r["sub_agency"] or r["agency"] for r in rs).most_common(1)[0][0],
            "awards": len(rs), "obligated": total, "recipients": len(by_recipient),
            "set_aside": _share(Counter(r["set_aside"] for r in rs), len(rs)),
            "small_business_share": round(
                100 * sum(1 for r in rs if (r["business_size"] or "").upper().startswith("SMALL")) / len(rs), 1
            ),
            "median_offers": statistics.median(offers) if offers else None,
            "one_offer_share": round(100 * sum(1 for o in offers if o == 1) / len(offers), 1) if offers else None,
            "vehicles": _share(Counter(r["parent_type"] for r in rs), len(rs)),
            "top_recipients": [[name, round(100 * v / total, 1) if total else 0.0] for name, v in top[:5]],
            "top_share": round(100 * top[0][1] / total, 1) if total and top else 0.0,
            "due": len(due), "due_value": sum(r["potential_value"] or 0.0 for r in due),
        })  # fmt: skip
    out.sort(key=lambda o: -o["obligated"])
    return out


def incumbent(con: sqlite3.Connection, name: str, today: Optional[date] = None) -> Dict[str, object]:
    today = today or date.today()
    rs = con.execute(
        "SELECT * FROM awards WHERE recipient LIKE ? OR recipient_parent LIKE ? OR uei = ?", (f"%{name}%", f"%{name}%", name)
    ).fetchall()
    lo = today.isoformat()
    live = [r for r in rs if (r["potential_end"] or r["current_end"] or "") >= lo]
    return {
        "query": name,
        "recipients": sorted({r["recipient"] for r in rs}),
        "awards": len(rs),
        "obligated": sum(r["obligated"] or 0.0 for r in rs),
        "offices": Counter(r["office"] for r in rs).most_common(8),
        "live": sorted(
            [
                {
                    "piid": r["piid"],
                    "office": r["office"],
                    "final_end": r["potential_end"] or r["current_end"],
                    "potential_value": r["potential_value"] or 0.0,
                    "status": status(r["current_end"], r["potential_end"], lo),
                    "url": r["url"],
                }
                for r in live
            ],
            key=lambda x: x["final_end"],
        ),  # fmt: skip
    }


def by_quarter(items: List[Dict[str, object]]) -> List[List[object]]:
    """Federal fiscal quarters (October start) of each final end date, with count and potential value."""
    q: Dict[str, List[float]] = defaultdict(lambda: [0, 0.0])
    for x in items:
        y, m = int(x["final_end"][:4]), int(x["final_end"][5:7])
        fy = y + 1 if m >= 10 else y
        fq = ((m - 10) % 12) // 3 + 1
        key = f"FY{fy % 100:02d} Q{fq}"
        q[key][0] += 1
        q[key][1] += x["potential_value"]
    return [[k, int(v[0]), round(v[1], 2)] for k, v in sorted(q.items(), key=lambda kv: (kv[0][2:4], kv[0][-1]))]
