"""recompete command line."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, timedelta
from typing import List, Optional

from . import __version__
from .data import CACHE, DB_NAME, build, connect, fetch, meta, request_body
from .radar import STATUS_TEXT, incumbent, office_profiles, upcoming


def _money(v: Optional[float]) -> str:
    if v is None:
        return ""
    for unit, div in (("B", 1e9), ("M", 1e6), ("k", 1e3)):
        if abs(v) >= div:
            return f"${v / div:,.1f}{unit}"
    return f"${v:,.0f}"


def _date(s: str) -> date:
    return date.fromisoformat(s)


def cmd_fetch(args) -> int:
    end = date.today()
    start = date(end.year - args.years, 10, 1) if end.month >= 10 else date(end.year - args.years - 1, 10, 1)
    body = request_body(args.naics, args.agency, start, end, args.psc)
    zp = fetch(args.cache, body, log=lambda m: print(m, file=sys.stderr))
    n = build([zp], os.path.join(args.cache, DB_NAME), body)
    print(f"{n:,} contracts and orders with activity {start} to {end} in {os.path.join(args.cache, DB_NAME)}", file=sys.stderr)
    return 0


def cmd_build(args) -> int:
    os.makedirs(args.cache, exist_ok=True)
    n = build(args.files, os.path.join(args.cache, DB_NAME))
    print(f"{n:,} contracts and orders", file=sys.stderr)
    return 0


def cmd_upcoming(args) -> int:
    con = connect(args.cache)
    today = _date(args.as_of) if args.as_of else date.today()
    items = upcoming(con, today, args.months, args.office, args.min_value, args.set_aside)
    if args.json:
        print(json.dumps(items, indent=1))
        return 0
    total = sum(x["potential_value"] for x in items)
    print(
        f"{len(items)} contracts and orders reach their last possible end date by {today + timedelta(days=round(args.months * 30.44))} "
        f"({_money(total)} potential value). Data through {meta(con, 'latest_action')}.\n"
    )
    for x in items[: args.top]:
        print(f"{x['final_end']}  {_money(x['potential_value']):>8}  {x['recipient']}")
        print(
            f"    {x['office']} ({x['agency']}), {x['award_type'].lower()} {x['piid']}{', ' + x['vehicle'] if x['vehicle'] else ''}"
        )
        last = [
            x["set_aside"] or "no set-aside recorded",
            x["competed"].lower() if x["competed"] else "",
            f"{x['offers']} offer{'s' if x['offers'] != 1 else ''}" if x["offers"] else "",
        ]
        print(f"    last time: {', '.join(p for p in last if p)}")
        if x["status"] != "final_period":
            print(f"    {STATUS_TEXT[x['status']].lower()} (current end {x['current_end']})")
        if x["signals"]:
            print(f"    signals: {'; '.join(x['signals'])}")
        print(f"    {x['url']}")
    if len(items) > args.top:
        print(f"\n{len(items) - args.top} more; raise --top or narrow with --office, --set-aside or --min-value.")
    return 0


def cmd_offices(args) -> int:
    con = connect(args.cache)
    today = _date(args.as_of) if args.as_of else date.today()
    rows = office_profiles(con, today, args.months, args.min_awards)
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    print(f"{'Office':<46} {'Awards':>6} {'Obligated':>10} {'Median offers':>13} {'One offer':>9} {'Top vendor':>10} {'Due':>4}")
    for o in rows[: args.top]:
        print(
            f"{o['office'][:46]:<46} {o['awards']:>6} {_money(o['obligated']):>10} {o['median_offers'] if o['median_offers'] is not None else '':>13} "
            f"{(str(o['one_offer_share']) + '%') if o['one_offer_share'] is not None else '':>9} {str(o['top_share']) + '%':>10} {o['due']:>4}"
        )
    print(
        "\nTop vendor: the largest recipient's share of the office's obligations. Due: contracts reaching their last end date in the window."
    )
    return 0


def cmd_incumbent(args) -> int:
    con = connect(args.cache)
    today = _date(args.as_of) if args.as_of else date.today()
    res = incumbent(con, args.name, today)
    if not res["awards"]:
        print(f"no awards to a recipient matching {args.name!r}", file=sys.stderr)
        return 1
    print(f"{', '.join(res['recipients'][:5])}: {res['awards']} contracts and orders, {_money(res['obligated'])} obligated")
    print("Offices: " + ", ".join(f"{o} ({n})" for o, n in res["offices"]))
    print("\nStill running:")
    for x in res["live"]:
        print(
            f"  {x['final_end']}  {_money(x['potential_value']):>8}  {x['piid']:<20} {x['office'][:40]}  {STATUS_TEXT[x['status']].lower()}"
        )
    return 0


def cmd_report(args) -> int:
    from .report import render

    con = connect(args.cache)
    today = _date(args.as_of) if args.as_of else date.today()
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(render(con, today, args.months))
    print(f"wrote {args.output}", file=sys.stderr)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="recompete", description="Federal contracts that must be competed again soon, from USAspending."
    )
    ap.add_argument("--version", action="version", version=f"recompete {__version__}")
    ap.add_argument("--cache", default=CACHE, help=f"data folder (default {CACHE})")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch", help="download contract awards from USAspending and build the database")
    p.add_argument("--naics", nargs="+", default=[], help="NAICS codes, e.g. 541611 541512")
    p.add_argument("--psc", nargs="+", help="product or service codes")
    p.add_argument("--agency", nargs="+", help='awarding agencies by name, e.g. "Department of Veterans Affairs"')
    p.add_argument("--years", type=int, default=3, help="fiscal years of contract activity to include (default 3)")
    p.set_defaults(fn=cmd_fetch)
    p = sub.add_parser("build", help="build the database from USAspending zips already on disk")
    p.add_argument("files", nargs="+")
    p.set_defaults(fn=cmd_build)
    for name, fn, helptext in (("upcoming", cmd_upcoming, "contracts reaching their last possible end date soon"),
                               ("offices", cmd_offices, "how each contracting office buys")):  # fmt: skip
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--months", type=int, default=18)
        p.add_argument("--as-of", help="reference date (default today)")
        p.add_argument("--top", type=int, default=20)
        p.add_argument("--json", action="store_true")
        if name == "upcoming":
            p.add_argument("--office", help="office code or part of its name")
            p.add_argument("--set-aside", help="e.g. SDVOSB, 8(A), WOMEN, HUBZONE, SMALL BUSINESS")
            p.add_argument("--min-value", type=float, default=0)
        else:
            p.add_argument("--min-awards", type=int, default=10)
        p.set_defaults(fn=fn)
    p = sub.add_parser("incumbent", help="one company's awards and when they end")
    p.add_argument("name", help="company name (or part), or UEI")
    p.add_argument("--as-of")
    p.set_defaults(fn=cmd_incumbent)
    p = sub.add_parser("report", help="write a self-contained HTML report")
    p.add_argument("-o", "--output", default="recompete_radar.html")
    p.add_argument("--months", type=int, default=18)
    p.add_argument("--as-of")
    p.set_defaults(fn=cmd_report)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
