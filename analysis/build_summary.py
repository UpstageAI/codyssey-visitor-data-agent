"""원본 CSV 를 정제해 data/visitors_daily.csv, data/summary.json 의 수치 필드, 차트를 다시 만든다.

    uv run python analysis/build_summary.py

summary.json 의 trend · observations 는 사람이 쓴 문장이라 다시 실행해도 그대로 둔다.
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # 그림 창 없이 파일로만 그린다
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "독립기념관 일별 관람객수_20260531.csv"
CLEAN = ROOT / "data" / "visitors_daily.csv"
SUMMARY = ROOT / "data" / "summary.json"
CHARTS = ROOT / "analysis"
START, END = "2023-01-01", "2026-05-31"
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
OUTLIER_RATIO = 4
KOREAN_FONTS = ["AppleGothic", "NanumGothic", "Noto Sans CJK KR", "Malgun Gothic"]


def use_korean_font() -> None:
    """설치된 한글 글꼴 하나를 고른다. 없으면 차트의 한글이 네모로 나온다."""
    installed = {font.name for font in font_manager.fontManager.ttflist}
    for name in KOREAN_FONTS:
        if name in installed:
            plt.rcParams["font.family"] = name
            plt.rcParams["axes.unicode_minus"] = False
            return
    print("한글 글꼴이 없다(Ubuntu 는 fonts-nanum 설치). 차트의 한글이 네모로 나온다")


def load_raw() -> pd.DataFrame:
    # 원본은 CP949 로 저장되어 있다. UTF-8 로 읽으면 머리글이 깨진다.
    raw = pd.read_csv(RAW, encoding="cp949")
    raw.columns = ["date", "visitors"]
    raw["date"] = pd.to_datetime(raw["date"], format="%Y-%m-%d")
    return raw


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    # 같은 날짜가 두 행이면 합친다(이 원본에는 없음). 날짜 오름차순으로 정렬한다.
    daily = raw.groupby("date", as_index=False)["visitors"].sum().sort_values("date")
    daily = daily[(daily["date"] >= START) & (daily["date"] <= END)].reset_index(drop=True)
    # 앞뒤 14일(29일) 중앙값의 4배를 넘는 날을 이상치로 본다. 주말은 늘 평일보다 많아
    # 전체 분포의 사분위 기준(Q3 + 3 IQR)으로는 평범한 가을 주말까지 56일이 걸렸다.
    # 공휴일 · 연휴처럼 실제로 많이 온 날이라 지우지 않고 표시만 한다.
    series = daily.set_index("date")["visitors"].asfreq("D")
    nearby = series.rolling(29, center=True, min_periods=15).median()
    daily["is_outlier"] = (series > OUTLIER_RATIO * nearby).reindex(daily["date"]).to_numpy()
    daily["weekday"] = daily["date"].dt.dayofweek.map(lambda i: WEEKDAYS[i])
    return daily[["date", "visitors", "weekday", "is_outlier"]]


def missing_dates(daily: pd.DataFrame) -> list[str]:
    full = pd.date_range(START, END, freq="D")
    return [d.strftime("%Y-%m-%d") for d in full.difference(daily["date"])]


def report_raw(raw: pd.DataFrame) -> None:
    span = pd.date_range(raw["date"].min(), raw["date"].max(), freq="D")
    print(f"원본 {len(raw)}행, {raw['date'].min():%Y-%m-%d} ~ {raw['date'].max():%Y-%m-%d}")
    print(f"원본 같은 날짜 두 행: {raw['date'].duplicated().sum()}건")
    gaps, zeros = len(span.difference(raw["date"])), (raw["visitors"] == 0).sum()
    print(f"원본 빠진 날: {gaps}일, 관람객 0명인 날: {zeros}일")
    top = raw.nlargest(3, "visitors")
    print("원본 큰 값:", ", ".join(f"{r.date:%Y-%m-%d} {r.visitors:,}" for r in top.itertuples()))


def trend_frame(daily: pd.DataFrame) -> pd.DataFrame:
    series = daily.set_index("date")["visitors"].asfreq("D")
    frame = pd.DataFrame({"visitors": series})
    frame["ma7"] = series.rolling(7, min_periods=5).mean()
    week = series.rolling(7, min_periods=7).sum()
    frame["wow_pct"] = (week / week.shift(7) - 1) * 100  # 직전 7일 합 대비 변화율
    return frame


def monthly(daily: pd.DataFrame) -> pd.DataFrame:
    month = daily.set_index("date")["visitors"].resample("MS").sum()
    out = pd.DataFrame({"total": month})
    out["mom_pct"] = month.pct_change() * 100  # 전월 대비
    out["yoy_pct"] = month.pct_change(12) * 100  # 전년 같은 달 대비
    return out


def draw(daily: pd.DataFrame, frame: pd.DataFrame, months: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(frame.index, frame["visitors"], color="#c9d1d9", linewidth=0.8, label="일별")
    ax.plot(frame.index, frame["ma7"], color="#1f6feb", linewidth=1.6, label="7일 이동평균")
    ax.set_title("독립기념관 일별 관람객 수와 7일 이동평균(2023-01 ~ 2026-05)")
    ax.set_ylabel("명")
    ax.legend()
    fig.tight_layout()
    fig.savefig(CHARTS / "trend.png", dpi=120)
    plt.close(fig)

    by_weekday = daily.groupby("weekday")["visitors"].mean().reindex(WEEKDAYS)
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.bar(by_weekday.index, by_weekday.values, color="#1f6feb")
    ax.set_title("요일별 하루 평균 관람객(2023-01 ~ 2026-05)")
    ax.set_ylabel("명")
    fig.tight_layout()
    fig.savefig(CHARTS / "weekday.png", dpi=120)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 3.5))
    ax.bar(months.index.strftime("%y-%m"), months["total"], color="#8250df")
    ax.set_title("월별 관람객 합계")
    ax.set_ylabel("명")
    ax.tick_params(axis="x", labelrotation=90, labelsize=7)
    fig.tight_layout()
    fig.savefig(CHARTS / "monthly.png", dpi=120)
    plt.close(fig)


def year_label(daily: pd.DataFrame, year: int) -> str:
    """열두 달이 다 있지 않은 해는 들어 있는 달을 밝힌다(예: 2026(1 ~ 5월))."""
    months = daily.loc[daily["date"].dt.year == year, "date"].dt.month
    return str(year) if months.nunique() == 12 else f"{year}({months.min()} ~ {months.max()}월)"


def summarize(daily: pd.DataFrame, gaps: list[str]) -> dict:
    top = daily.loc[daily["visitors"].idxmax()]
    low = daily.loc[daily["visitors"].idxmin()]
    by_year = daily.groupby(daily["date"].dt.year)["visitors"].sum()
    return {
        "period": f"{daily['date'].min():%Y-%m-%d} ~ {daily['date'].max():%Y-%m-%d}",
        "count": len(daily),
        "metrics": {
            "daily_mean": round(float(daily["visitors"].mean()), 1),
            "daily_median": int(daily["visitors"].median()),
            "daily_max": {"date": f"{top['date']:%Y-%m-%d}", "value": int(top["visitors"])},
            "daily_min": {"date": f"{low['date']:%Y-%m-%d}", "value": int(low["visitors"])},
            "yearly_total": {
                year_label(daily, year): int(total) for year, total in by_year.items()
            },
            "missing_dates": gaps,
            "outlier_days": int(daily["is_outlier"].sum()),
        },
    }


def main() -> None:
    use_korean_font()
    raw = load_raw()
    report_raw(raw)
    daily = clean(raw)
    gaps = missing_dates(daily)
    out = daily.assign(date=daily["date"].dt.strftime("%Y-%m-%d"))
    out.to_csv(CLEAN, index=False, encoding="utf-8")
    frame, months = trend_frame(daily), monthly(daily)
    draw(daily, frame, months)

    summary = summarize(daily, gaps)
    if SUMMARY.exists():
        # 사람이 쓴 문장은 그대로 둔다. 수치가 바뀌면 문장 속 근거 수치는 직접 고친다.
        old = json.loads(SUMMARY.read_text(encoding="utf-8"))
        summary["trend"] = old.get("trend", "")
        summary["observations"] = old.get("observations", [])
    else:
        summary["trend"], summary["observations"] = "", []
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"정제 {summary['count']}행, {summary['period']}, 빠진 날 {gaps}")
    print(f"이상치 표시 {summary['metrics']['outlier_days']}일:")
    for r in daily[daily["is_outlier"]].itertuples():
        print(f"  {r.date:%Y-%m-%d}({r.weekday}) {r.visitors:,}")
    print("metrics:", json.dumps(summary["metrics"], ensure_ascii=False))
    print(
        "요일별 평균:",
        daily.groupby("weekday")["visitors"].mean().reindex(WEEKDAYS).round(0).to_dict(),
    )
    usual = daily[~daily["is_outlier"]].groupby(daily["date"].dt.year)["visitors"].sum()
    print("이상치를 뺀 연간 합계:", {int(y): int(v) for y, v in usual.items()})
    print("월별 합계 · 전월 대비 · 전년 같은 달 대비(최근 6개월):")
    print(months.tail(6).round(1).to_string())
    print(
        "7일 이동평균 · 직전 7일 대비(마지막 날):",
        frame[["ma7", "wow_pct"]].iloc[-1].round(1).to_dict(),
    )


if __name__ == "__main__":
    main()
