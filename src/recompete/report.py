"""Self-contained HTML report: the recompete calendar, the contracts coming due, and how each office buys."""

from __future__ import annotations

import html
import json
import sqlite3
from datetime import date

from .data import meta
from .radar import STATUS_TEXT, add_months, by_quarter, office_profiles, upcoming


def _esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def _money(v: float) -> str:
    for unit, div in (("B", 1e9), ("M", 1e6), ("k", 1e3)):
        if abs(v) >= div:
            return f"${v / div:,.1f}{unit}"
    return f"${v:,.0f}"


def _query_text(q: dict) -> str:
    f = q.get("filters", {})
    parts = []
    naics = f.get("naics_codes", {}).get("require") if isinstance(f.get("naics_codes"), dict) else None
    if naics:
        parts.append("NAICS " + ", ".join(str(n) for n in naics))
    if f.get("agencies"):
        parts.append(", ".join(a["name"] for a in f["agencies"]))
    tp = (f.get("time_period") or [{}])[0]
    if tp:
        parts.append(f"activity {tp.get('start_date')} to {tp.get('end_date')}")
    return "; ".join(parts)


def render(con: sqlite3.Connection, today: date, months: int = 18) -> str:
    items = upcoming(con, today, months)
    offices = office_profiles(con, today, months)
    quarters = by_quarter(items)
    total = sum(x["potential_value"] for x in items)
    n_awards = con.execute("SELECT count(*) FROM awards").fetchone()[0]
    through = meta(con, "latest_action")
    query = json.loads(meta(con, "query") or "{}")
    qtext = _query_text(query)
    with_offers = [x for x in items if x["offers"]]
    one = sum(1 for x in with_offers if x["offers"] == 1)
    on_vehicle = sum(1 for x in items if any(s.startswith("order on") and "only its holders" in s for s in x["signals"]))
    end = add_months(today, months)
    set_asides = sorted({x["set_aside"] for x in items if x["set_aside"]})
    office_rows = "".join(
        f"<tr><th scope=row>{_esc(o['office'])}<span class=sub2>{_esc(o['agency'])}</span></th><td>{o['awards']:,}</td><td>{_money(o['obligated'])}</td>"
        f"<td>{'' if o['median_offers'] is None else o['median_offers']}</td><td>{'' if o['one_offer_share'] is None else str(o['one_offer_share']) + '%'}</td>"
        f"<td>{o['small_business_share']}%</td><td>{o['top_share']}%<span class=sub2>{_esc(o['top_recipients'][0][0]) if o['top_recipients'] else ''}</span></td>"
        f"<td>{o['due']}<span class=sub2>{_money(o['due_value'])}</span></td></tr>"
        for o in offices[:40]
    )
    data = {
        "quarters": quarters,
        "items": [
            [
                x["final_end"],
                round(x["potential_value"]),
                x["recipient"],
                x["office"],
                x["agency"],
                x["award_type"],
                x["piid"],
                x["vehicle"],
                x["set_aside"],
                x["competed"],
                x["offers"],
                STATUS_TEXT[x["status"]] if x["status"] != "final_period" else "",
                x["signals"],
                x["url"],
                x["current_end"],
            ]
            for x in items
        ],  # fmt: skip
    }
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    sa_opts = "".join(f'<option value="{_esc(s)}">{_esc(s.title())}</option>' for s in set_asides)
    lead = (
        f"{len(items):,} contracts and orders worth {_money(total)} in potential value reach their last possible end date between "
        f"{today.isoformat()} and {end.isoformat()}, so each must be competed again or extended by exception."
    )
    if with_offers:
        lead += f" Last time, {round(100 * one / len(with_offers))}% of them received a single offer, sole-source awards included"
        lead += (
            f", and {round(100 * on_vehicle / len(items))}% are orders on multiple-award vehicles, open only to the vehicle's holders."
            if items
            else "."
        )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Recompete Radar</title>
<meta name="description" content="Federal contracts that must be competed again soon, and how the last competition went, from USAspending.">
<style>
:root {{
  color-scheme: light;
  --page: #f9f9f7; --surface: #fcfcfb; --ink: #0b0b0b; --ink-2: #52514e; --muted: #898781;
  --grid: #e1e0d9; --axis: #c3c2b7; --ring: rgba(11,11,11,0.10); --wash: rgba(11,11,11,0.04);
  --series-1: #2a78d6; --series-2: #eb6834; --link: #1c5cab;
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    color-scheme: dark;
    --page: #0d0d0d; --surface: #1a1a19; --ink: #f0efec; --ink-2: #c3c2b7; --muted: #898781;
    --grid: #2c2c2a; --axis: #383835; --ring: rgba(255,255,255,0.10); --wash: rgba(255,255,255,0.05);
    --series-1: #3987e5; --series-2: #d95926; --link: #86b6ef;
  }}
}}
:root[data-theme="dark"] {{
  color-scheme: dark;
  --page: #0d0d0d; --surface: #1a1a19; --ink: #f0efec; --ink-2: #c3c2b7; --muted: #898781;
  --grid: #2c2c2a; --axis: #383835; --ring: rgba(255,255,255,0.10); --wash: rgba(255,255,255,0.05);
  --series-1: #3987e5; --series-2: #d95926; --link: #86b6ef;
}}
* {{ box-sizing: border-box; }}
html {{ -webkit-text-size-adjust: 100%; }}
body {{ margin: 0; background: var(--page); color: var(--ink); font: 16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; }}
main {{ max-width: 980px; margin: 0 auto; padding: 40px 16px 64px; }}
h1 {{ font-size: 2rem; line-height: 1.15; margin: 0 0 8px; letter-spacing: -0.01em; }}
h2 {{ font-size: 1.3rem; line-height: 1.25; margin: 0 0 6px; }}
p {{ margin: 0 0 12px; max-width: 70ch; }}
a {{ color: var(--link); }}
:focus-visible {{ outline: 2px solid var(--series-1); outline-offset: 2px; }}
.sub {{ color: var(--ink-2); font-size: 1.05rem; margin-bottom: 4px; }}
.source {{ color: var(--muted); font-size: 0.85rem; margin-bottom: 28px; }}
.lead {{ font-size: 1.08rem; margin-bottom: 32px; }}
section {{ background: var(--surface); border: 1px solid var(--ring); border-radius: 10px; padding: 24px 20px; margin: 0 0 20px; }}
.note {{ color: var(--ink-2); font-size: 0.92rem; }}
.controls {{ display: flex; flex-wrap: wrap; gap: 10px; margin: 14px 0 8px; align-items: center; }}
.controls input[type=search] {{ flex: 1 1 220px; }}
input[type=search], select {{ font: inherit; font-size: 0.95rem; color: var(--ink); background: var(--page); border: 1px solid var(--axis); border-radius: 6px; padding: 7px 10px; min-width: 0; max-width: 100%; }}
.controls label {{ display: inline-flex; align-items: center; gap: 6px; font-size: 0.92rem; color: var(--ink-2); }}
.count {{ color: var(--muted); font-size: 0.85rem; margin: 2px 0 6px; }}
.tablewrap {{ overflow-x: auto; margin: 10px 0 4px; }}
table {{ border-collapse: collapse; width: 100%; font-size: 0.9rem; }}
table.wide {{ min-width: 720px; }}
th, td {{ text-align: left; padding: 8px 12px 8px 0; border-bottom: 1px solid var(--grid); vertical-align: top; }}
thead th {{ color: var(--muted); font-weight: 500; font-size: 0.82rem; border-bottom-color: var(--axis); }}
tbody th {{ font-weight: 500; }}
td {{ font-variant-numeric: tabular-nums; }}
.sub2 {{ display: block; color: var(--muted); font-size: 0.8rem; font-weight: 400; }}
.sig {{ display: inline-block; font-size: 0.76rem; border: 1px solid var(--axis); border-radius: 999px; padding: 0 8px; margin: 3px 4px 0 0; color: var(--ink-2); }}
.sig.hot {{ border-color: var(--series-2); color: var(--ink); }}
.chart {{ position: relative; margin: 10px 0 6px; }}
.chart svg {{ display: block; width: 100%; overflow: visible; }}
.chart text {{ fill: var(--muted); font-size: 12px; font-variant-numeric: tabular-nums; }}
.tip {{ position: absolute; pointer-events: none; background: var(--surface); color: var(--ink); border: 1px solid var(--ring); border-radius: 8px;
  padding: 8px 10px; font-size: 0.85rem; box-shadow: 0 4px 16px rgba(0,0,0,0.12); display: none; z-index: 2; }}
.tip b {{ display: block; margin-bottom: 2px; }}
button.more {{ font: inherit; font-size: 0.9rem; margin-top: 10px; background: none; border: 1px solid var(--axis); color: var(--ink); border-radius: 6px; padding: 6px 12px; cursor: pointer; }}
dl {{ margin: 8px 0 0; }}
dt {{ font-weight: 600; margin-top: 10px; }}
dd {{ margin: 2px 0 0; color: var(--ink-2); max-width: 70ch; }}
@media (max-width: 600px) {{
  h1 {{ font-size: 1.6rem; }} section {{ padding: 18px 14px; }}
  #due {{ min-width: 0; }} #due thead {{ display: none; }} #due, #due tbody {{ display: block; }}
  #due tr {{ display: grid; grid-template-columns: auto 1fr; gap: 2px 12px; padding: 10px 0; border-bottom: 1px solid var(--grid); }}
  #due td, #due th {{ border: 0; padding: 0; }}
  #due td:nth-child(n+3) {{ grid-column: 1 / -1; }}
}}
</style>
</head>
<body>
<main>
<h1>Recompete radar</h1>
<p class="sub">Federal contracts that must be competed again soon, and how the last competition for each one went.</p>
<p class="source">{n_awards:,} contracts and orders from USAspending{" (" + _esc(qtext) + ")" if qtext else ""}. Contract actions recorded through {through}.</p>
<p class="lead">{_esc(lead)}</p>

<section aria-labelledby="h-cal">
<h2 id="h-cal">When they come due</h2>
<p class="note">Potential value of contracts and orders reaching their last possible end date, by federal fiscal quarter (October start).</p>
<div class="chart" id="cal"><div class="tip" id="cal-tip" role="status"></div></div>
</section>

<section aria-labelledby="h-due">
<h2 id="h-due">Contracts coming due</h2>
<p class="note">Largest first. "Last time" is how the current contract was competed. Orders on a multiple-award vehicle are usually competed again among that vehicle's holders.</p>
<div class="controls">
<input type="search" id="q" placeholder="Company, office or contract number" aria-label="Search contracts">
<select id="sa" aria-label="Set-aside"><option value="">Any set-aside</option><option value="-">No set-aside recorded</option>{sa_opts}</select>
<select id="veh" aria-label="Vehicle"><option value="">Any vehicle</option><option value="none">Standalone contracts</option><option value="FSS">GSA Schedule orders</option><option value="IDC">IDIQ orders</option><option value="BPA">BPA calls</option><option value="GWAC">GWAC orders</option></select>
<label><input type="checkbox" id="one"> One offer or not competed last time</label>
</div>
<p class="count" id="count" aria-live="polite"></p>
<div class="tablewrap"><table class="wide" id="due">
<thead><tr><th scope=col>Last end date</th><th scope=col>Potential value</th><th scope=col>Incumbent</th><th scope=col>Office</th><th scope=col>Last time</th></tr></thead>
<tbody></tbody></table></div>
<button class="more" id="more" type="button">Show more</button>
</section>

<section aria-labelledby="h-off">
<h2 id="h-off">How each office buys</h2>
<p class="note">Offices with at least 10 contracts or orders in the data, by dollars obligated. Top vendor is the largest recipient's share of the office's obligations; due is what reaches its last end date in the next {months} months.</p>
<div class="tablewrap"><table class="wide">
<thead><tr><th scope=col>Office</th><th scope=col>Awards</th><th scope=col>Obligated</th><th scope=col>Median offers</th><th scope=col>One offer</th><th scope=col>Small business</th><th scope=col>Top vendor</th><th scope=col>Due</th></tr></thead>
<tbody>{office_rows}</tbody></table></div>
</section>

<section aria-labelledby="h-method">
<h2 id="h-method">How this was made</h2>
<dl>
<dt>Data</dt><dd>Prime award summaries for contracts, purchase orders, delivery orders and BPA calls from the <a href="https://api.usaspending.gov/">USAspending API</a>, which republishes the Federal Procurement Data System. Each row is one contract or order with its latest values. Department of Defense actions appear after a 90-day delay.</dd>
<dt>The last possible end date</dt><dd>A contract's current end date moves each time an option is exercised; its potential end date is the last day it can run if every option is. Past that date the requirement has to be competed again or extended through a justification such as a bridge contract, so the potential end date is the date that matters. When the current end date has passed but the potential end date has not, the record usually lags an option exercise; those contracts are marked.</dd>
<dt>Caveats</dt><dd>A follow-on may already have been awarded under a new contract number, which this data does not link to the old one. Values are ceilings, not money that will be spent. Offers and competition fields are as reported by contracting officers.</dd>
</dl>
</section>
</main>
<script id="data" type="application/json">{payload}</script>
<script>
(() => {{
  const D = JSON.parse(document.getElementById('data').textContent);
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const NS = 'http://www.w3.org/2000/svg';
  const el = (t, a, p) => {{ const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; }};
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({{'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}}[c]));
  const money = v => v >= 1e9 ? '$' + (v / 1e9).toFixed(1) + 'B' : v >= 1e6 ? '$' + (v / 1e6).toFixed(1) + 'M' : v >= 1e3 ? '$' + Math.round(v / 1e3) + 'k' : '$' + Math.round(v);

  const box = document.getElementById('cal'), tip = document.getElementById('cal-tip');
  function drawCal() {{
    box.querySelectorAll('svg').forEach(n => n.remove());
    const Q = D.quarters; if (!Q.length) return;
    const W = box.clientWidth, H = 220, m = {{l: 52, r: 8, t: 22, b: 28}};
    const max = Math.max(...Q.map(q => q[2])), step = Math.pow(10, Math.floor(Math.log10(max || 1))), top = Math.ceil(max / step) * step;
    const svg = el('svg', {{viewBox: `0 0 ${{W}} ${{H}}`, height: H, role: 'img', 'aria-label': 'Potential value coming due by fiscal quarter'}});
    box.insertBefore(svg, tip);
    const y = v => m.t + (H - m.t - m.b) * (1 - v / top);
    for (let v = 0; v <= top + 1; v += top / 4) {{
      el('line', {{x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: v === 0 ? css('--axis') : css('--grid')}}, svg);
      el('text', {{x: m.l - 8, y: y(v) + 4, 'text-anchor': 'end'}}, svg).textContent = money(v);
    }}
    const slot = (W - m.l - m.r) / Q.length, bw = Math.min(48, slot * 0.6);
    Q.forEach((q, i) => {{
      const cx = m.l + slot * (i + 0.5), t = y(q[2]), r = Math.min(4, (y(0) - t) / 2);
      el('path', {{d: `M${{cx - bw / 2}},${{y(0)}}V${{t + r}}Q${{cx - bw / 2}},${{t}} ${{cx - bw / 2 + r}},${{t}}H${{cx + bw / 2 - r}}Q${{cx + bw / 2}},${{t}} ${{cx + bw / 2}},${{t + r}}V${{y(0)}}Z`, fill: css('--series-1')}}, svg);
      if (slot > 52) el('text', {{x: cx, y: t - 6, 'text-anchor': 'middle', style: 'fill:var(--ink)'}}, svg).textContent = money(q[2]);
      el('text', {{x: cx, y: H - 8, 'text-anchor': 'middle'}}, svg).textContent = slot > 56 ? q[0] : q[0].replace('FY', '').replace(' Q', '.');
      const hit = el('rect', {{x: cx - slot / 2, y: m.t, width: slot, height: H - m.t - m.b, fill: 'transparent'}}, svg);
      hit.addEventListener('pointerenter', () => {{ tip.innerHTML = '<b>' + q[0] + '</b>' + q[1] + ' contracts and orders<br>' + money(q[2]) + ' potential value'; tip.style.display = 'block';
        tip.style.left = Math.min(Math.max(0, cx - 80), W - 170) + 'px'; tip.style.top = '0px'; }});
      hit.addEventListener('pointerleave', () => tip.style.display = 'none');
    }});
  }}
  drawCal();
  let rt; addEventListener('resize', () => {{ clearTimeout(rt); rt = setTimeout(drawCal, 120); }});
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', drawCal);

  const tb = document.querySelector('#due tbody'), q = document.getElementById('q'), sa = document.getElementById('sa'), veh = document.getElementById('veh'), one = document.getElementById('one');
  const count = document.getElementById('count'), more = document.getElementById('more');
  let limit = 50;
  function render() {{
    const term = q.value.trim().toLowerCase();
    const rows = D.items.filter(r => (!term || (r[2] + ' ' + r[3] + ' ' + r[6] + ' ' + r[7]).toLowerCase().includes(term))
      && (!sa.value || (sa.value === '-' ? !r[8] : r[8] === sa.value))
      && (!veh.value || (veh.value === 'none' ? !r[7] : r[7].startsWith(veh.value + ' ')))
      && (!one.checked || r[10] === 1 || /NOT COMPETED|NOT AVAILABLE/i.test(r[9] || '')));
    count.textContent = rows.length + ' of ' + D.items.length + ' contracts and orders, ' + money(rows.reduce((s, r) => s + r[1], 0)) + ' potential value';
    tb.innerHTML = rows.slice(0, limit).map(r => {{
      const last = [r[8] || 'No set-aside recorded', r[9] ? r[9].toLowerCase() : '', r[10] ? r[10] + (r[10] === 1 ? ' offer' : ' offers') : ''].filter(Boolean).join(', ');
      const sigs = r[12].map(s => '<span class="sig' + (/one offer|not competed|sole-source/.test(s) ? ' hot' : '') + '">' + esc(s) + '</span>').join('');
      return '<tr><td>' + r[0] + (r[11] ? '<span class="sub2">' + esc(r[11]) + '</span>' : '') + '</td><td>' + money(r[1]) + '</td><td><a href="' + esc(r[13]) + '">' + esc(r[2]) + '</a><span class="sub2">' +
        esc(r[5].toLowerCase()) + ' ' + esc(r[6]) + (r[7] ? ' on ' + esc(r[7]) : '') + '</span></td><td>' + esc(r[3]) + '<span class="sub2">' + esc(r[4]) + '</span></td><td>' + esc(last) + '<div>' + sigs + '</div></td></tr>';
    }}).join('');
    more.hidden = rows.length <= limit;
  }}
  [q, sa, veh, one].forEach(c => c.addEventListener('input', () => {{ limit = 50; render(); }}));
  more.addEventListener('click', () => {{ limit += 100; render(); }});
  render();
}})();
</script>
</body>
</html>
"""
