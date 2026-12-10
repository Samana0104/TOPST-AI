"""TOPST 보드(AI-G/D3-G)에서 추론 결과를 받는 서버.
API 문서: http://<pi IP>:8000/docs
"""
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI
from pydantic import BaseModel

from . import db


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="TOPST Server", lifespan=lifespan)


class ResultIn(BaseModel):
    board: str          # "ai-g" | "d3-g"
    data: dict          # 추론 결과 (형식은 후처리 정해지면 구체화)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/results")
def post_result(result: ResultIn):
    return {"id": db.add_result(result.board, result.data)}


@app.get("/results")
def get_results(board: Optional[str] = None, limit: int = 50):
    return db.list_results(board, limit)
