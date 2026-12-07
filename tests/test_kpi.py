from core.kpi import compute_kpis, format_kpis


def test_kpi_rates():
    kpis = compute_kpis({"counters": {
        "app_start": 10, "crash": 1,
        "export_start": 5, "export_done": 4, "export_fail": 1,
        "crash_recovered": 2,
    }})
    assert kpis["crash_free_sessions"] == 9
    assert abs(kpis["crash_free_rate"] - 0.9) < 1e-9
    assert abs(kpis["render_success_rate"] - 0.8) < 1e-9
    assert "Crash-free rate" in format_kpis(kpis)


def test_kpi_empty():
    kpis = compute_kpis({})
    assert kpis["crash_free_rate"] is None
    assert kpis["render_success_rate"] is None
