# 독립기념관 관람객 데이터 도우미

독립기념관 일별 관람객 수(2023-01-01 ~ 2026-05-31)를 정제 · 분석한 요약과 기간 수치 조회 함수로 질문에 답하는 채팅 서비스다. "2025-10-01부터 2025-10-09까지 관람객 합계는?" 처럼 물으면 모델이 함수를 불러 정제한 데이터로 계산한 값으로 답한다.

- 배포 주소: https://codyssey-visitor-data-agent.vercel.app
- 화면만 나눠 배포한 주소(보너스): https://codyssey-visitor-data-agent-web.vercel.app
- 사용한 LLM 모델: Upstage `solar-pro4`
- 분석 노트: [analysis/분석노트.md](analysis/분석노트.md), 요약 파일: [data/summary.json](data/summary.json)
- 기획: [기획서.md](기획서.md) · 만들며 고친 것과 답 대조: [제작검증기록.md](제작검증기록.md)

## 실행 방법

배포 주소에서:

1. 접속하면 위쪽 띠에 데이터 기간 · 행 수 · 일평균 · 최근 추세가 보인다.
2. 대화창에 질문을 보낸다. 기간 수치는 날짜(YYYY-MM-DD)로 적으면 정확하다. 답 아래의 `[함수 호출: …]` 줄이 모델이 함수를 불러 조회한 기간이다.
3. 대화는 주소의 `?c=<대화 식별자>` 로 저장된다. 새로 고침하거나 그 주소를 다른 브라우저에서 열면 같은 대화가 보인다. "이 대화 지우기" 는 데이터베이스에서 지우고, "새 대화" 는 새 식별자로 시작한다.

| 화면 | 그림 |
| --- | --- |
| 첫 화면과 요약 띠 | [docs/screens/home.png](docs/screens/home.png) |
| 답 대조 대화(함수 호출 표시) | [docs/screens/chat.png](docs/screens/chat.png) |
| 나눈 화면 주소에서 같은 대화 | [docs/screens/split-web.png](docs/screens/split-web.png) |

정제 · 요약을 다시 만들 때(같은 원본으로. 새로 받은 원본이면 `analysis/build_summary.py` 의 `RAW` 파일 이름과 `START` · `END` 기간, 차트 제목을 함께 고친다):

```bash
uv run python analysis/build_summary.py
```

`data/visitors_daily.csv`, `data/summary.json` 의 `period` · `count` · `metrics`, `analysis/*.png` 가 다시 만들어진다. `trend` · `observations` 는 직접 쓴 문장이라 그대로 남으므로 수치가 바뀌면 직접 고친다.

## 환경변수

값은 저장소에 적지 않는다. 배포에서는 Vercel 프로젝트의 Environment Variables 에, 내 컴퓨터에서는 `.env`(`.env.example` 을 복사해 값을 채움, 커밋하지 않음)에 넣는다.

| 이름 | 쓰는 곳 |
| --- | --- |
| `UPSTAGE_API_KEY` | LLM(`core/chat.py`) |
| `SUPABASE_URL`, `SUPABASE_SECRET_KEY` | 대화 기록 데이터베이스(`core/store.py`) |
| `ALLOWED_ORIGINS` | 나눈 화면 주소(쉼표로 여러 개). 한 주소로만 쓰면 비워 둔다 |
| `API_BASE` | 화면만 배포한 프로젝트에서 서버 주소(`frontend/vercel.json` 이 `config.js` 에 씀) |

## 데이터 출처

- 제공 기관: 독립기념관
- 데이터: 공공데이터포털 "독립기념관_관람객수(일별)"
- 페이지: https://www.data.go.kr/data/15143661/fileData.do
- 이용 조건: 이용허락범위 제한 없음
- 원본 파일: `data/독립기념관 일별 관람객수_20260531.csv`(내려받은 그대로, CP949)

## 배포

Vercel(Hobby)에 FastAPI 앱으로 올렸다. `app.py` 의 `app` 을 Vercel 이 찾고, `app.frontend("/", directory="frontend")` 로 화면을 같은 주소에서 낸다.

1. 데이터베이스: Supabase 프로젝트의 SQL Editor 에서 `db/schema.sql` 을 한 번 실행한다.
2. `npx vercel@latest link` 로 프로젝트를 만들고 `npx vercel@latest env add <이름> production` 으로 환경변수를 넣는다.
3. `npx vercel@latest deploy --prod` 로 배포한다.
4. 화면만 나눠 배포할 때는 `frontend/` 를 루트 폴더로 하는 프로젝트를 하나 더 만들고 `API_BASE` 를 넣어 배포한 뒤, 서버 프로젝트의 `ALLOWED_ORIGINS` 에 그 주소를 넣는다.

GitHub 저장소를 Vercel 에 연결해 올릴 때마다 배포되게 하는 것은 아직 못 했다. Vercel 계정의 GitHub 연결이 무효라 계정 본인 확인을 다시 해야 한다(제작 검증 기록 막힌 지점 3).

## 호출 제한

배포 주소는 누구나 열 수 있어서 하루 질문을 300개(데이터베이스에 저장한 오늘 질문 수, UTC 기준)로 묶었다. 넘으면 "오늘 받을 수 있는 질문 수를 다 썼습니다" 가 나온다.

## 내 컴퓨터에서 실행

- Python 3.12(Vercel Python 런타임의 기본 판). `fastapi` · `uvicorn` 이 3.11 이상을 요구한다
- 새 Ubuntu 22.04 에서 준비: `apt-get update && apt-get install -y curl git` (root 가 아니면 앞에 `sudo`)
- uv 설치: `curl -LsSf https://astral.sh/uv/install.sh | sh` 뒤 `source $HOME/.local/bin/env`
- `requirements.txt` 는 `uv.lock` 에서 `uv export` 로 만든 같은 목록이다
- 아래 명령은 모두 이 저장소 맨 위 폴더에서 친다

uv:

```bash
cp .env.example .env   # 값을 채운다
uv sync
uv run uvicorn app:app --port 8080
```

pip(Python 3.12 가 있을 때. Ubuntu 22.04 는 `python3.12` · `python3.12-venv` 를 deadsnakes PPA 로 설치):

```bash
cp .env.example .env   # 값을 채운다
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --port 8080
```

브라우저에서 `http://127.0.0.1:8080` 을 연다. `http://127.0.0.1:8080/api/ping` 은 `{"status":"ok"}` 를 돌려준다.

## 폴더 구성

| 경로 | 내용 |
| --- | --- |
| `frontend/` | 채팅 화면(`index.html` · `script.js` · `style.css`), 서버 주소 설정(`config.js`), 나눈 배포의 빌드 설정(`vercel.json`) |
| `app.py` | 서버. `/api/ping` · `/api/summary` · `/api/chat` · `/api/conversations/{id}` |
| `core/chat.py` | 요약을 넣은 시스템 프롬프트, 최근 대화, 함수 호출을 거쳐 답 받기 |
| `core/tools.py` | 기간 수치 조회 함수 `get_visitor_stats`, 요일별 평균 `get_weekday_average`, 모델에 알리는 설명 |
| `core/store.py` | Supabase 에 대화 저장 · 불러오기 · 지우기 |
| `prompts/system.txt` | 시스템 프롬프트(`{summary}` 자리) |
| `data/` | 원본, 정제한 파일 `visitors_daily.csv`, 요약 파일 `summary.json` |
| `analysis/` | 분석 노트, 차트, 정제 · 요약 스크립트 `build_summary.py` |
| `db/schema.sql` | 대화 기록 표 |
| `tests/` | 함수 · 대화 전달 · 화면 경로 시험 |

## 테스트

```bash
uv run pytest -q
uvx ruff check .
```
