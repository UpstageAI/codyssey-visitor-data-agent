from fastapi.testclient import TestClient

import app


def test_summary_band_values():
    data = TestClient(app.app).get("/api/summary").json()
    assert data["period"] == "2023-01-01 ~ 2026-05-31"
    assert data["count"] == 1246
    assert data["trend"] == "증가"


def test_guessable_conversation_id_is_rejected():
    response = TestClient(app.app).get("/api/conversations/abc")
    assert response.status_code == 400


def test_empty_question_is_rejected():
    response = TestClient(app.app).post("/api/chat", json={"message": ""})
    assert response.status_code == 422
