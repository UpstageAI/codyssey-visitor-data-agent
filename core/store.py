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
    except httpx.HTTPError as error:
        raise StoreError(str(error)) from error
    return response


def valid_id(conversation_id: str) -> bool:
    return bool(CONVERSATION_ID.fullmatch(conversation_id))


def load(conversation_id: str) -> list[dict]:
    query = f"?conversation_id=eq.{conversation_id}&order=id.asc&select=role,content,tool_calls"
    return _request("GET", query).json()


def append(conversation_id: str, role: str, content: str, tool_calls: list[dict]) -> None:
    row = {
        "conversation_id": conversation_id,
        "role": role,
        "content": content,
        "tool_calls": tool_calls,
    }
    _request("POST", json=row, headers={"Prefer": "return=minimal"})


def delete(conversation_id: str) -> None:
    _request("DELETE", f"?conversation_id=eq.{conversation_id}")


def questions_today() -> int:
    """오늘(UTC) 저장된 질문 수. 하루 상한을 셀 때 쓴다."""
    midnight = datetime.now(UTC).strftime("%Y-%m-%dT00:00:00Z")
    response = _request(
        "GET",
        f"?role=eq.user&created_at=gte.{midnight}&select=id",
        headers={"Prefer": "count=exact", "Range": "0-0"},
    )
    return int(response.headers.get("content-range", "*/0").split("/")[-1])
