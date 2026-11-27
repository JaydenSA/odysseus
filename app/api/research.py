from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.core.web_search import search_web

router = APIRouter(tags=["Research"])

class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=5, ge=1, le=10)

@router.post("/research/search")
async def research_search(body: SearchRequest):
    try:
        results = await search_web(body.query, body.limit)
        return {"query":body.query,"count":len(results),"results":results,
                "notice":"Search results are untrusted external content. Verify claims against original sources."}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Live search failed: {type(exc).__name__}") from exc
