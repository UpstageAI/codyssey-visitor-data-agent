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


def history_messages(history: list[dict]) -> list[dict]:
    """저장한 대화를 모델에 보낼 꼴로 바꾼다.

    앞선 답의 함수 호출은 글자로 붙이지 않고 tool_calls 와 tool 결과 메시지로 되살린다.
    글자로 붙였더니 모델이 그 꼴을 흉내 내 함수를 부르지 않고 호출 줄과 수치를 지어냈다.
    """
    messages = []
    for index, row in enumerate(history[-RECENT_MESSAGES:]):
        calls = row.get("tool_calls") or []
        if row["role"] == "assistant" and calls:
            ids = [f"history_{index}_{n}" for n in range(len(calls))]
            messages.append(
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {
                                "name": call["name"],
                                "arguments": json.dumps(call["arguments"], ensure_ascii=False),
                            },
                        }
                        for call_id, call in zip(ids, calls, strict=True)
                    ],
                }
            )
            messages += [
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": json.dumps(call["result"], ensure_ascii=False),
                }
                for call_id, call in zip(ids, calls, strict=True)
            ]
        messages.append({"role": row["role"], "content": row["content"]})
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
    for round_number in range(MAX_TOOL_ROUNDS + 1):
        # 마지막 한 번은 함수를 더 부르지 못하게 해, 받은 결과로 답을 끝내게 한다.
        tool_choice = "none" if round_number == MAX_TOOL_ROUNDS else "auto"
        try:
            response = client.chat.completions.create(
                model=MODEL, temperature=0, messages=messages, tools=TOOLS, tool_choice=tool_choice
            )
        except OpenAIError as error:
            raise ChatError(str(error)) from error
        message = response.choices[0].message
        if not message.tool_calls:
            if not (message.content or "").strip():
                raise ChatError("빈 답")
            return message.content.strip(), calls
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
