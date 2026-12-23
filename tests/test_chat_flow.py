"""/api/chat 을 바깥 자리(데이터베이스 HTTP, LLM 클라이언트)만 바꿔 끝까지 돌린다."""

import json
from types import SimpleNamespace
from typing import ClassVar

from fastapi.testclient import TestClient

import app
from core import chat, store


class FakeSupabase:
    """chat_messages 표를 메모리에 두는 PostgREST 흉내."""

    def __init__(self):
        self.rows = []

    def __call__(self, method, url, headers=None, json=None, **_):
        query = url.split("?", 1)[1] if "?" in url else ""
        if method == "POST":
            row = {**json, "id": len(self.rows) + 1}
            self.rows.append(row)
            return SimpleNamespace(raise_for_status=lambda: None, headers={}, json=lambda: [row])
        if method == "PATCH":
            field, value = query.split("=eq.")
            for row in self.rows:
                if str(row[field.lstrip("?")]) == value:
                    row.update(json)
            return SimpleNamespace(raise_for_status=lambda: None, headers={}, json=lambda: None)
        if "role=eq.user" in query:
            count = sum(row["role"] == "user" for row in self.rows)
            return SimpleNamespace(
                raise_for_status=lambda: None, headers={"content-range": f"0-0/{count}"}
            )
        target = query.split("conversation_id=eq.")[1].split("&")[0]
        found = [row for row in self.rows if row["conversation_id"] == target]
        return SimpleNamespace(raise_for_status=lambda: None, headers={}, json=lambda: found)


def reply(content=None, tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    message.model_dump = lambda include=None: {"role": "assistant", "content": content or ""}
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def lookup(n):
    arguments = json.dumps({"start_date": "2025-03-01", "end_date": "2025-03-07"})
    function = SimpleNamespace(name="get_visitor_stats", arguments=arguments)
    return [SimpleNamespace(id=f"call_{n}", function=function)]


class FakeOpenAI:
    """요청마다 함수를 부르다가 tool_choice 가 none 이면 답한다."""

    choices: ClassVar[list[str]] = []

    def __init__(self, **_):
        self.chat = self
        self.completions = self

    def create(self, tool_choice="auto", **_):
        FakeOpenAI.choices.append(tool_choice)
        if tool_choice == "none":
            return reply(content="합계는 43,589명입니다.")
        return reply(tool_calls=lookup(len(FakeOpenAI.choices)))


def test_lookups_end_with_an_answer_instead_of_an_error(monkeypatch):
    monkeypatch.setenv("UPSTAGE_API_KEY", "test")
    monkeypatch.setattr(chat, "OpenAI", FakeOpenAI)
    FakeOpenAI.choices = []
    answer, calls = chat.answer([], "3월 첫 주 합계를 세 번 알려줘")
    assert answer == "합계는 43,589명입니다."
    assert len(calls) == chat.MAX_TOOL_ROUNDS
    assert FakeOpenAI.choices[-1] == "none"


def test_deleting_a_chat_does_not_give_back_the_daily_limit(monkeypatch):
    monkeypatch.setenv("UPSTAGE_API_KEY", "test")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test")
    monkeypatch.setattr(store.httpx, "request", FakeSupabase())
    monkeypatch.setattr(chat, "OpenAI", FakeOpenAI)
    monkeypatch.setattr(app, "DAILY_QUESTION_LIMIT", 1)
    client = TestClient(app.app)
    first = client.post("/api/chat", json={"message": "3월 첫 주 합계는?"}).json()
    conversation = first["conversation_id"]
    assert len(client.get(f"/api/conversations/{conversation}").json()["messages"]) == 2
    assert client.delete(f"/api/conversations/{conversation}").status_code == 200
    assert client.get(f"/api/conversations/{conversation}").json()["messages"] == []
    assert client.post("/api/chat", json={"message": "또 물어요"}).status_code == 429


class BrokenOpenAI(FakeOpenAI):
    def create(self, **_):
        raise chat.OpenAIError("service down")


def test_a_question_whose_answer_failed_still_counts(monkeypatch):
    monkeypatch.setenv("UPSTAGE_API_KEY", "test")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test")
    database = FakeSupabase()
    monkeypatch.setattr(store.httpx, "request", database)
    monkeypatch.setattr(chat, "OpenAI", BrokenOpenAI)
    monkeypatch.setattr(app, "DAILY_QUESTION_LIMIT", 1)
    client = TestClient(app.app)
    failed = client.post("/api/chat", json={"message": "3월 첫 주 합계는?"})
    assert failed.status_code == 502
    assert [row["conversation_id"] for row in database.rows] == ["retired"]
    monkeypatch.setattr(chat, "OpenAI", FakeOpenAI)
    assert client.post("/api/chat", json={"message": "다시 물어요"}).status_code == 429
