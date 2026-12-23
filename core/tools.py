"""정제한 데이터(data/visitors_daily.csv)로 기간 수치를 계산하는 함수와, 모델에 알리는 함수 설명."""

import csv
import json
from datetime import date
from functools import cache
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "visitors_daily.csv"
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]

PERIOD_PARAMETERS = {
    "type": "object",
    "properties": {
        "start_date": {"type": "string", "description": "시작일, YYYY-MM-DD"},
        "end_date": {"type": "string", "description": "종료일(포함), YYYY-MM-DD"},
    },
    "required": ["start_date", "end_date"],
}
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_visitor_stats",
            "description": "시작일부터 종료일까지 독립기념관 관람객 수의 합계와 하루 평균을 "
            "정제한 일별 데이터에서 계산한다. 기간의 수치를 묻는 질문에 쓴다.",
            "parameters": PERIOD_PARAMETERS,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weekday_average",
            "description": "시작일부터 종료일까지 요일별(월 ~ 일) 하루 평균 관람객 수를 계산한다. "
            "어느 요일에 많이 오는지, 요일마다 몇 명인지 묻는 질문에 쓴다.",
            "parameters": PERIOD_PARAMETERS,
        },
    },
]


@cache
def load_daily() -> dict[date, int]:
    with DATA_FILE.open(encoding="utf-8") as file:
        return {
            date.fromisoformat(row["date"]): int(row["visitors"]) for row in csv.DictReader(file)
        }


def select_period(start_date: str, end_date: str) -> tuple[dict[date, int], dict]:
    """기간 안의 값과 응답에 함께 실을 기간 정보를 돌려준다. 값이 없으면 빈 사전."""
    daily = load_daily()
    first, last = min(daily), max(daily)
    info = {"start_date": start_date, "end_date": end_date, "data_period": f"{first} ~ {last}"}
    try:
        start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    except ValueError:
        return {}, {**info, "error": "날짜는 YYYY-MM-DD 로 적는다"}
    if start > end:
        return {}, {**info, "error": "시작일이 종료일보다 늦다"}
    rows = {day: value for day, value in daily.items() if start <= day <= end}
    if not rows:
        return {}, {**info, "no_data": True}
    used_start, used_end = min(rows), max(rows)
    span = (min(end, last) - max(start, first)).days + 1
    info |= {"used_period": f"{used_start} ~ {used_end}", "missing_days": span - len(rows)}
    if start < first or end > last:
        info["note"] = "요청한 기간 일부가 데이터 기간 밖이라 데이터가 있는 날만 계산함"
    return rows, info


def get_visitor_stats(start_date: str, end_date: str) -> dict:
    rows, info = select_period(start_date, end_date)
    if not rows:
        return info
    total = sum(rows.values())
    return {**info, "days": len(rows), "total": total, "daily_mean": round(total / len(rows), 1)}


def get_weekday_average(start_date: str, end_date: str) -> dict:
    rows, info = select_period(start_date, end_date)
    if not rows:
        return info
    by_weekday: dict[str, list[int]] = {name: [] for name in WEEKDAYS}
    for day, value in rows.items():
        by_weekday[WEEKDAYS[day.weekday()]].append(value)
    means = {name: round(sum(v) / len(v), 1) for name, v in by_weekday.items() if v}
    return {**info, "days": len(rows), "weekday_mean": means}


FUNCTIONS = {"get_visitor_stats": get_visitor_stats, "get_weekday_average": get_weekday_average}


def run_tool(name: str, arguments: str) -> dict:
    """모델이 고른 함수를 실행한다. 이름이나 인자가 틀리면 오류를 결과로 돌려준다."""
    function = FUNCTIONS.get(name)
    if function is None:
        return {"error": f"없는 함수: {name}"}
    try:
        return function(**json.loads(arguments))
    except (json.JSONDecodeError, TypeError) as error:
        return {"error": f"인자를 읽지 못함: {error}"}
