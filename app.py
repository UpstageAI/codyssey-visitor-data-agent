from fastapi import FastAPI

app = FastAPI(title="독립기념관 관람객 데이터 도우미")


@app.get("/api/ping")
def ping() -> dict:
    return {"status": "ok"}


# /api/ 경로가 먼저 맞춰지고, 나머지 주소는 frontend/ 의 파일로 응답한다.
app.frontend("/", directory="frontend")
