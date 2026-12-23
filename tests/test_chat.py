from core.chat import history_messages, system_prompt


def test_summary_is_put_into_the_system_prompt():
    prompt = system_prompt()
    assert "{summary}" not in prompt
    assert '"period": "2023-01-01 ~ 2026-05-31"' in prompt


def test_past_function_calls_are_replayed_as_tool_messages():
    call = {
        "name": "get_visitor_stats",
        "arguments": {"start_date": "2025-03-01", "end_date": "2025-03-07"},
        "result": {"total": 43589},
    }
    history = [
        {"role": "user", "content": "3월 첫 주 합계는?", "tool_calls": []},
        {"role": "assistant", "content": "43,589명입니다.", "tool_calls": [call]},
    ]
    roles = [m["role"] for m in history_messages(history)]
    assert roles == ["user", "assistant", "tool", "assistant"]
    assert "[함수 호출" not in str(history_messages(history))


def test_only_recent_messages_are_sent():
    history = [{"role": "user", "content": str(i), "tool_calls": []} for i in range(10)]
    assert [m["content"] for m in history_messages(history)] == ["4", "5", "6", "7", "8", "9"]
