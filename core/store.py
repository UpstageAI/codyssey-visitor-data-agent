"""대화 기록을 Supabase 의 chat_messages 표(db/schema.sql)에 저장하고 불러온다."""

import os
import re
from datetime import UTC, datetime

import httpx

CONVERSATION_ID = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


class StoreError(Exception):
    """데이터베이스 접속 정보가 없거나 요청이 실패했을 때."""


def _request(method: str, query: str = "", **kwargs) -> httpx.Response:
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SECRET_KEY")
    if not url or not key:
        raise StoreError("환경변수 SUPABASE_URL · SUPABASE_SECRET_KEY 가 비어 있다")
    headers = {"apikey": key, "Authorization": f"Bearer {key}", **kwargs.pop("headers", {})}
    try:
        response = httpx.request(
            method,
            f"{url.rstrip('/')}/rest/v1/chat_messages{query}",
            headers=headers,
            timeout=10,
            **kwargs,
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        # 오류 글에는 대화 식별자가 든 주소가 들어 있어 상태 코드만 남긴다.
        raise StoreError(f"HTTP {error.response.status_code}") from error
    except httpx.HTTPError as error:
        raise StoreError(type(error).__name__) from error
    return response


def valid_id(conversation_id: str) -> bool:
    return bool(CONVERSATION_ID.fullmatch(conversation_id))


def load(conversation_id: str) -> list[dict]:
    query = f"?conversation_id=eq.{conversation_id}&order=id.asc&select=role,content,tool_calls"
    return _request("GET", query).json()


def append_turn(conversation_id: str, question: str, answer: str, tool_calls: list[dict]) -> None:
    """질문과 답을 한 요청으로 저장한다. 둘 다 저장되거나 둘 다 안 된다."""
    rows = [
        {"conversation_id": conversation_id, "role": "user", "content": question, "tool_calls": []},
        {
            "conversation_id": conversation_id,
            "role": "assistant",
            "content": answer,
            "tool_calls": tool_calls,
        },
    ]
    _request("POST", json=rows, headers={"Prefer": "return=minimal"})


def delete(conversation_id: str) -> None:
    """대화를 지운다. 행을 없애면 하루 질문 수도 줄어 상한을 피할 수 있어 내용만 비운다."""
    _request(
        "PATCH",
        f"?conversation_id=eq.{conversation_id}",
        json={"conversation_id": "deleted", "content": "", "tool_calls": []},
        headers={"Prefer": "return=minimal"},
    )


def questions_today() -> int:
    """오늘(UTC) 저장된 질문 수. 하루 상한을 셀 때 쓴다."""
    midnight = datetime.now(UTC).strftime("%Y-%m-%dT00:00:00Z")
    response = _request(
        "GET",
        f"?role=eq.user&created_at=gte.{midnight}&select=id",
        headers={"Prefer": "count=exact", "Range": "0-0"},
    )
    total = response.headers.get("content-range", "").rpartition("/")[2]
    if not total.isdigit():
        # 셀 수 없으면 상한이 조용히 꺼지지 않게 실패로 본다.
        raise StoreError(f"질문 수를 셀 수 없음: content-range={total!r}")
    return int(total)
