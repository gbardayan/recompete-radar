# recompete-radar

[![ci](https://gh.hhj520.top/GITHUB_USER/recompete-radar/actions/workflows/ci.yml/badge.svg)](https://gh.hhj520.top/GITHUB_USER/recompete-radar/actions/workflows/ci.yml)

Small businesses that sell to the federal government win most of their work when an existing contract runs out and has to be competed again. Finding those recompetes early is the core of government business development. recompete-radar finds them in USAspending's public contract data. For each contract coming due, it also shows how the last competition went: who holds it, how many offers came in, whether it was set aside, and whether only holders of a particular contract vehicle can bid. It also profiles how each contracting office buys.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/calendar-dark.png">
  <img alt="Bar chart of the potential value of management consulting contracts reaching their last possible end date, by federal fiscal quarter from FY27 Q1 to FY28 Q3: $9.8B, $6.3B, $2.8B, $6.6B, $4.9B, $1.9B and $1.2B." src="docs/calendar-light.png">
</picture>

The full report is at [`docs/index.html`](docs/index.html) and published at https://GITHUB_USER.github.io/recompete-radar/. It has a fiscal-quarter calendar, a filterable list and office profiles.

## Example: federal management consulting

The report, the chart above and the files in [`analysis/`](analysis) come from one query. It covers every contract and order under NAICS 541611 (administrative and general management consulting) with any action from 2023-10-01 to 2026-11-17: 31,319 contracts and orders, from 1,280 contracting offices to 4,191 companies. Actions are recorded through 2026-11-13.

**What comes due.** As of 2026-11-17, 4,415 of them reach their last possible end date in the next 18 months, carrying $33.4 billion in potential value. The value is concentrated. The ten largest hold 42% of it, two USAID task orders alone account for $10.9 billion, and the median is $778,000.

**How they were competed last time:**

| | Share of the 4,415 |
|---|---:|
| Received a single offer (sole-source awards included) | 55% of those with an offer count |
| Not competed at all | 1,114 contracts |
| Orders on multiple-award vehicles | 35% |
| Set aside | 21% |

Of the set-asides, 327 were small business, 319 8(a) sole source and 168 SDVOSB.

**Offices differ widely.** Among the 66 offices with at least 100 awards, the median office gave half its awards (53%) to the only bidder. The range runs from 4% at U.S. Special Operations Command headquarters to over 90% at three offices.

```
$ recompete upcoming --set-aside "SERVICE DISABLED" --top 2
168 contracts and orders reach their last possible end date by 2028-05-18 ($1.9B potential value). Data through 2026-11-13.

2027-02-01   $756.5M  UNIVERSAL STRATEGY GROUP, INC.
    ACQUISITIONS - INL (Department of State), bpa call 191NLE21F7056, BPA 191NLE19A0005
    last time: SERVICE DISABLED VETERAN OWNED SMALL BUSINESS SET-ASIDE, competed under sap, 1 offer
    signals: one offer last time; order on a BPA: only its holders can bid
    https://www.usaspending.gov/award/CONT_AWD_191NLE21F7056_1900_191NLE19A0005_1900/
2027-07-24   $200.6M  TOTALLY JOINED FOR ACHIEVING COLLABORATIVE TECHNIQUES (TJFACT), LLC
    ACQUISITIONS - INL (Department of State), bpa call 191NLE22F7030, BPA 191NLE19A0004
    last time: SERVICE DISABLED VETERAN OWNED SMALL BUSINESS SET-ASIDE, competed under sap, 3 offers
    current end date has passed; running toward the potential end (current end 2025-08-24)
    signals: order on a BPA: only its holders can bid
```

Commercial platforms such as GovWin IQ, Bloomberg Government, GovTribe and HigherGov sell recompete tracking. recompete-radar is free and open, and every label it puts on a contract comes from a rule you can read in [`radar.py`](src/recompete/radar.py).

## When a contract comes due

A contract has two end dates in the data:

- **Current end date.** This moves out each time the government exercises an option.
- **Potential end date.** This is the last day the contract can run if every option is exercised.

Past the potential end date, the work has to be competed again, or extended through a justification such as a bridge contract. So recompete-radar treats the **potential end date** as the date that matters, and labels each contract:

- **In its last period.** No options are left. The current and potential end dates match.
- **Options remain.** The incumbent will probably continue to the potential end date, unless the government declines an option.
- **Current end date has passed, potential has not.** This usually means the record lags an option the agency has exercised. These contracts are listed with their potential end date and marked, rather than dropped.

The signals come from the last competition:

- **One offer last time.** The incumbent faced no bidders, or the award was sole source.
- **Not competed last time.**
- **Sole-source set-aside.** For example, SDVOSB or 8(a) sole source.
- **Order on a multiple-award vehicle**, such as a GSA Schedule, a GWAC, an agency IDIQ or a BPA. Usually only that vehicle's holders can compete for the follow-on, so a firm without the vehicle needs a teaming partner.

## How each office buys

`recompete offices` and the report profile every contracting office in the data:

- awards and dollars obligated
- the mix of set-asides
- the median number of offers, and the share of awards that drew a single offer
- the share awarded to small businesses
- the largest vendor's share of the office's spending
- what comes due in the window

An office where one vendor takes most of the money and most awards draw a single offer is a different market from one with six offers per award and no dominant vendor.

## Quick start

```
pip install -e .
recompete fetch --naics 541611 --years 3                          # USAspending builds the file; this waits for it
recompete fetch --naics 541511 541512 --agency "Department of Veterans Affairs"
recompete upcoming --months 18 --set-aside "SERVICE DISABLED" --min-value 1000000
recompete offices
recompete incumbent "Booz Allen"                                  # a competitor's contracts and when they end
recompete report -o radar.html
```

- `fetch` asks USAspending's bulk download API for every contract, purchase order, delivery order and BPA call with activity in the period, in the codes and agencies you name.
- It waits until the file is built, which takes from a minute to half an hour depending on size, then loads it into SQLite.
- The data lives in `~/.cache/recompete-radar`, or `$RECOMPETE_CACHE` if set.
- `--json` on `upcoming` and `offices` gives machine-readable output.

The package needs Python 3.9 or later and nothing outside the standard library.

## Caveats

- **DoD data runs late.** USAspending publishes Department of Defense contract actions after a 90-day delay.
- **Follow-ons aren't linked.** A follow-on awarded under a new contract number is not linked to the contract it replaces, so some contracts listed as coming due may already have successors.
- **Values are ceilings.** Potential value is a ceiling including all options, not money that will be spent.
- **Reported fields.** Competition, offers and set-aside are as reported by contracting officers. On orders, the set-aside is often recorded on the parent vehicle instead.

## Development

```
pip install -e ".[dev]"
pytest              # offline tests on a 150-contract sample
pytest -m network   # checks that the USAspending API still returns the fields used
ruff check src tests tools && ruff format --check src tests tools
python tools/make_fixture.py PrimeAwardSummariesAndSubawards_....zip   # rebuild the test sample
```

CI runs the offline tests on Python 3.9, 3.11 and 3.13, and checks the live API weekly.

## License

The code is under the Apache License 2.0. The contract records are U.S. Government data from [USAspending.gov](https://www.usaspending.gov). See [NOTICE](NOTICE).
