from dataclasses import asdict
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda, RunnablePassthrough
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field

from .search import Search

WEB = Path(__file__).with_name("_web")


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=1000)
    mode: Literal["bm25", "vector", "hybrid"] = "hybrid"
    k: int = Field(default=3, ge=1, le=20, strict=True)


def context(state: dict) -> str:
    return "\n\n".join(f"[{i}] {chunk.text}" for i, chunk in enumerate(state["hits"], 1))


def mock_answer(prompt) -> str:
    return prompt.messages[1].content or "関連する抜粋が見つかりませんでした。"


def make_chain(search: Search):
    retrieve = RunnableLambda(lambda request: {
        "question": request.question,
        "hits": search.search(request.question, request.mode, request.k),
    })
    prompt = ChatPromptTemplate.from_messages([
        ("system", "文脈を根拠にし、出典の番号を添えて回答してください。"),
        ("human", "{context}"),
        ("human", "{question}"),
    ])
    answer = (
        RunnablePassthrough.assign(context=RunnableLambda(context))
        | prompt | RunnableLambda(mock_answer) | StrOutputParser()
    )
    return retrieve | RunnablePassthrough.assign(answer=answer)


def create_app(search: Search) -> FastAPI:
    app = FastAPI(title="ローカル文書検索", docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    chain = make_chain(search)
    app.mount("/assets", StaticFiles(directory=WEB), name="assets")

    @app.get("/", include_in_schema=False)
    def ui():
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})

    @app.post("/ask")
    def ask(request: Question):
        with tracing_context(enabled=False):
            result = chain.invoke(request)
        return {
            "answer": result["answer"],
            "answer_mode": "extractive_mock",
            "sources": [asdict(chunk) for chunk in result["hits"]],
        }

    return app
