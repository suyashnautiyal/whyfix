from pydantic import BaseModel, Field


class MatchRequest(BaseModel):
    resume: str = Field(..., min_length=50, max_length=20000)
    k: int = Field(default=5, ge=1, le=10)


class IssueMatch(BaseModel):
    repo: str
    title: str
    url: str
    labels: list[str]
    why: str


class MatchResponse(BaseModel):
    matches: list[IssueMatch]
    candidates_considered: int


class HealthResponse(BaseModel):
    status: str
    issues_indexed: int
