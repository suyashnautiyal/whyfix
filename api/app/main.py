from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import connection, pool
from .ranker import match
from .schemas import HealthResponse, MatchRequest, MatchResponse


@asynccontextmanager
async def lifespan(_: FastAPI):
    pool.open()
    try:
        yield
    finally:
        pool.close()


app = FastAPI(title="whyfix API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.cors_origin],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    with connection() as conn:
        count = conn.execute(
            "select count(*) from issues where embedding is not null"
        ).fetchone()[0]
    return HealthResponse(status="ok", issues_indexed=count)


@app.post("/match", response_model=MatchResponse)
def match_route(req: MatchRequest) -> MatchResponse:
    picks, considered = match(req.resume, req.k)
    return MatchResponse(matches=picks, candidates_considered=considered)
