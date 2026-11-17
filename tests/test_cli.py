import json

from recompete.cli import main


def test_upcoming(cache, capsys):
    assert main(["--cache", cache, "upcoming", "--as-of", "2026-11-17", "--top", "3"]) == 0
    out = capsys.readouterr().out
    assert "reach their last possible end date" in out and "last time:" in out


def test_upcoming_json_and_offices(cache, capsys):
    assert main(["--cache", cache, "upcoming", "--as-of", "2026-11-17", "--json"]) == 0
    items = json.loads(capsys.readouterr().out)
    assert items and {"final_end", "potential_value", "signals", "url"} <= set(items[0])
    assert main(["--cache", cache, "offices", "--as-of", "2026-11-17", "--min-awards", "5"]) == 0
    assert "Top vendor" in capsys.readouterr().out


def test_incumbent_and_report(cache, capsys, tmp_path):
    assert main(["--cache", cache, "incumbent", "zzzz no such company"]) == 1
    out = tmp_path / "radar.html"
    assert main(["--cache", cache, "report", "--as-of", "2026-11-17", "-o", str(out)]) == 0
    html = out.read_text(encoding="utf-8")
    assert "<title>Recompete Radar</title>" in html and 'src="http' not in html
