"""요약을 넣은 시스템 프롬프트와 최근 대화를 보내고, 모델이 고른 함수를 실행해 답을 받는다."""

import json
import os
from pathlib import Path

from openai import OpenAI, OpenAIError

from core.tools import TOOLS, run_tool

ROOT = Path(__file__).resolve().parent.parent
SYSTEM_FILE = ROOT / "prompts" / "system.txt"
SUMMARY_FILE = ROOT / "data" / "summary.json"
MODEL = "solar-pro4"
RECENT_MESSAGES = 6  # 직전 세 번의 질문과 답
MAX_TOOL_ROUNDS = 3


class ChatError(Exception):
    """LLM 호출이 실패했거나 답을 끝내지 못했을 때."""


def system_prompt() -> str:
    summary = SUMMARY_FILE.read_text(encoding="utf-8")
    return SYSTEM_FILE.read_text(encoding="utf-8").replace("{summary}", summary.strip())


def call_note(call: dict) -> str:
    args = call["arguments"]
    return f"[함수 호출: {call['name']} {args.get('start_date')} ~ {args.get('end_date')}]"


def history_messages(history: list[dict]) -> list[dict]:
    """저장한 대화를 모델에 보낼 꼴로 바꾼다. 앞선 답의 조회 기간도 함께 보낸다."""
    messages = []
    for row in history[-RECENT_MESSAGES:]:
        notes = [call_note(call) for call in row.get("tool_calls") or []]
        messages.append({"role": row["role"], "content": "\n".join([row["content"], *notes])})
    return messages


def answer(history: list[dict], question: str) -> tuple[str, list[dict]]:
    """답과 이번에 실행한 함수 호출 기록을 돌려준다."""
    key = os.environ.get("UPSTAGE_API_KEY")
    if not key:
        raise ChatError("환경변수 UPSTAGE_API_KEY 가 비어 있다")
    client = OpenAI(api_key=key, base_url="https://api.upstage.ai/v1", timeout=40, max_retries=1)
    messages = [
        {"role": "system", "content": system_prompt()},
        *history_messages(history),
        {"role": "user", "content": question},
    ]
    calls = []
    for _ in range(MAX_TOOL_ROUNDS):
        try:
            response = client.chat.completions.create(
                model=MODEL, temperature=0, messages=messages, tools=TOOLS
            )
        except OpenAIError as error:
            raise ChatError(str(error)) from error
        message = response.choices[0].message
        if not message.tool_calls:
            return (message.content or "").strip(), calls
        messages.append(message.model_dump(include={"role", "content", "tool_calls"}))
        for tool_call in message.tool_calls:
            result = run_tool(tool_call.function.name, tool_call.function.arguments)
            try:
                arguments = json.loads(tool_call.function.arguments)
            except json.JSONDecodeError:
                arguments = {}
            calls.append(
                {"name": tool_call.function.name, "arguments": arguments, "result": result}
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
    raise ChatError("함수 호출을 거듭하다 답을 끝내지 못함")
