"""The README repeats a few headline figures. Keep them tied to the results."""

from pathlib import Path

README = Path(__file__).resolve().parents[1] / "README.md"


def test_readme_figures_match_the_results(real):
    text = README.read_text(encoding="utf-8")
    kpi = real["kpi_summary"][0]
    assert f"{kpi['incidents']:,} real IT incidents" in text

    checks = {r["step"]: r for r in real["sla_flag_check"]}
    assert f"{checks[1]['matching']:,} of {checks[1]['incidents']:,} misses flip" in text
    assert f"{checks[5]['matching']:,} incidents were then closed in one evening" in text
    fast_but_missed = 100 * checks[6]["matching"] / checks[6]["incidents"]
    assert f"{fast_but_missed:.1f}% of incidents that had been fixed" in text

    overall = next(r for r in real["period_check"] if r["measure"] == "Overall")
    assert f"from {overall['march_within_24h_pct']}% within 24 hours in March" in text
    assert f"to {overall['may_within_24h_pct']}% in May" in text

    priority = {r["priority"]: r for r in real["sla_by_priority"]}
    assert f"{priority['1 - Critical']['resolved_within_4h_pct']}% of Critical incidents" in text
    assert f"against {priority['3 - Moderate']['resolved_within_4h_pct']}% of Moderate ones" in text

    paths = real["handling_paths"]
    total = sum(r["incidents"] for r in paths)
    slow = sum(r["slow_incidents"] for r in paths)
    straight = next(
        r
        for r in paths
        if r["handling"] == "Not reassigned" and r["waiting"] == "No wait on caller"
    )
    assert f"{100 * (total - straight['incidents']) / total:.1f}% of the volume" in text
    assert (
        f"{100 * (slow - straight['slow_incidents']) / slow:.1f}% of everything that took longer"
        in text
    )

    top = max(
        (r for r in real["recurring_issues"] if r["specific_symptom"]), key=lambda r: r["incidents"]
    )
    assert f"logged {top['incidents']:,} times" in text and top["problem_linked"] == 0
    assert f"{len(list((README.parent / 'sql' / 'queries').glob('*.sql')))} queries" in text
