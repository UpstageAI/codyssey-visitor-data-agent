import json

from core.tools import get_visitor_stats, get_weekday_average, load_daily, run_tool


def expected_total(start, end):
    return sum(v for d, v in load_daily().items() if start <= d.isoformat() <= end)


def test_period_total_and_mean_come_from_the_cleaned_file():
    result = get_visitor_stats("2025-03-01", "2025-03-07")
    assert result["total"] == expected_total("2025-03-01", "2025-03-07")
    assert result["days"] == 7
    assert result["daily_mean"] == round(result["total"] / 7, 1)


def test_missing_day_is_counted():
    assert get_visitor_stats("2025-05-25", "2025-05-31")["missing_days"] == 1


def test_period_outside_the_data_has_no_data():
    result = get_visitor_stats("2022-12-01", "2022-12-31")
    assert result["no_data"] is True
    assert "total" not in result


def test_partly_outside_period_uses_only_days_with_data():
    result = get_visitor_stats("2026-05-25", "2026-06-10")
    assert result["used_period"] == "2026-05-25 ~ 2026-05-31"
    assert "note" in result


def test_bad_tool_name_or_arguments_become_an_error_result():
    assert "error" in run_tool("delete_everything", "{}")
    assert "error" in run_tool("get_visitor_stats", "not json")
    assert "error" in run_tool(
        "get_visitor_stats", json.dumps({"start_date": "2025-13-01", "end_date": "2025-12-31"})
    )


def test_weekday_average_groups_days_by_weekday():
    result = get_weekday_average("2025-03-03", "2025-03-16")  # 월요일부터 두 주
    daily = load_daily()
    mondays = [v for d, v in daily.items() if d.isoformat() in ("2025-03-03", "2025-03-10")]
    assert result["weekday_mean"]["월"] == round(sum(mondays) / 2, 1)
    assert list(result["weekday_mean"]) == ["월", "화", "수", "목", "금", "토", "일"]
