import json
import logging
import os
import re
import secrets

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from core import store
from core.chat import SUMMARY_FILE, ChatError, answer

load_dotenv()  # 내 컴퓨터에서는 .env 에서, 배포에서는 Vercel 환경변수에서 키를 읽는다
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)  # 요청 주소가 로그에 남지 않게

app = FastAPI(title="독립기념관 관람객 데이터 도우미")
# 화면을 다른 주소에 따로 배포했을 때 그 주소의 요청만 받는다(쉼표로 여러 개). 비우면 같은 주소만.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()
    ],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)

DAILY_QUESTION_LIMIT = 300  # 공개 주소라 하루 질문 수를 묶는다(데이터베이스로 셈)
CHAT_ERROR = "답을 받지 못했습니다. 잠시 뒤 다시 보내 주세요."
STORE_ERROR = "대화 기록을 저장하거나 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요."


class Question(BaseModel):
    message: str = Field(min_length=1, max_length=300)
    conversation_id: str | None = None


def error(status: int, text: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": text})


@app.get("/api/ping")
def ping() -> dict:
    return {"status": "ok"}


@app.get("/api/summary")
def summary() -> dict:
    data = json.loads(SUMMARY_FILE.read_text(encoding="utf-8"))
    return {
        "period": data["period"],
        "count": data["count"],
        "daily_mean": data["metrics"]["daily_mean"],
        # 사람이 쓴 trend 문장에서 추세 낱말 하나만 띠에 보인다. 없으면 비운다.
        "trend": next(iter(re.findall(r"증가|감소|유지", data["trend"])), ""),
    }


@app.post("/api/chat")
def chat(question: Question) -> JSONResponse:
    conversation_id = question.conversation_id or secrets.token_urlsafe(16)
    if not store.valid_id(conversation_id):
        return error(400, "대화 식별자가 올바르지 않습니다.")
    # 질문을 먼저 저장하고 센다. 동시에 몰려도, LLM 이 실패해도 그 질문은 상한에 든다.
    try:
        history = store.load(conversation_id)
        question_id = store.add(conversation_id, "user", question.message, [])
        if store.questions_today() > DAILY_QUESTION_LIMIT:
            store.retire(question_id)
            return error(429, "오늘 받을 수 있는 질문 수를 다 썼습니다. 내일 다시 와 주세요.")
    except store.StoreError as failure:
        logger.warning("데이터베이스 실패: %s", failure)
        return error(503, STORE_ERROR)
    try:
        reply, calls = answer(history, question.message)
    except ChatError as failure:
        logger.warning("LLM 호출 실패: %s", failure)
        try:
            store.retire(question_id)
        except store.StoreError as retire_failure:
            logger.warning("데이터베이스 실패: %s", retire_failure)
        return error(502, CHAT_ERROR)
    try:
        store.add(conversation_id, "assistant", reply, calls)
    except store.StoreError as failure:
        logger.warning("대화 저장 실패: %s", failure)
        return error(503, STORE_ERROR)
    return JSONResponse({"conversation_id": conversation_id, "answer": reply, "tool_calls": calls})


@app.get("/api/conversations/{conversation_id}")
def conversation(conversation_id: str) -> JSONResponse:
    if not store.valid_id(conversation_id):
        return error(400, "대화 식별자가 올바르지 않습니다.")
    try:
        return JSONResponse({"messages": store.load(conversation_id)})
    except store.StoreError as failure:
        logger.warning("데이터베이스 실패: %s", failure)
        return error(503, STORE_ERROR)


@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: str) -> JSONResponse:
    if not store.valid_id(conversation_id):
        return error(400, "대화 식별자가 올바르지 않습니다.")
    try:
        store.delete(conversation_id)
    except store.StoreError as failure:
        logger.warning("데이터베이스 실패: %s", failure)
        return error(503, STORE_ERROR)
    return JSONResponse({"deleted": conversation_id})


# /api/ 경로가 먼저 맞춰지고, 나머지 주소는 frontend/ 의 파일로 응답한다.
app.frontend("/", directory="frontend")
