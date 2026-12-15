from fastapi import FastAPI

app = FastAPI(title="电语智图")


@app.get("/api/health")
def health() -> dict[str, str]:
    """仅检查 API 进程。"""
    return {"status": "ok"}
