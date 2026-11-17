"""Build tests/fixtures/usaspending_sample.zip from a USAspending award download.

A seeded sample of 150 contracts and orders, cut to the columns recompete-radar reads,
in a zip laid out like USAspending's (plus an empty subaward file, which must be ignored).

    python tools/make_fixture.py PrimeAwardSummariesAndSubawards_....zip
"""

import csv
import io
import os
import random
import sys
import zipfile

from recompete.data import COLUMNS

src = sys.argv[1]
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests", "fixtures", "usaspending_sample.zip")
with zipfile.ZipFile(src) as z:
    name = next(n for n in z.namelist() if "Contracts_PrimeAwardSummaries" in n)
    rows = list(csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8")))
rows = random.Random(20261118).sample(rows, min(150, len(rows)))
buf = io.StringIO()
w = csv.DictWriter(buf, fieldnames=list(COLUMNS), extrasaction="ignore")
w.writeheader()
w.writerows(rows)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("Contracts_PrimeAwardSummaries_fixture_1.csv", buf.getvalue())
    z.writestr("Contracts_Subawards_fixture_1.csv", "prime_award_unique_key,subaward_number\n")
print(len(rows), "rows ->", out, os.path.getsize(out), "bytes")
