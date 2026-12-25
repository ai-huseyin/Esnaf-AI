"""Natural language AI business assistant API endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_business_id
from app.core.rate_limit import rate_limit
from app.schemas.assistant import (
    AssistantAskRequest,
    AssistantAskResponse,
    AssistantSuggestionsResponse,
)
from app.services import assistant_service

router = APIRouter(prefix="/api/assistant", tags=["Yapay Zekâ Asistanı"])


@router.get("/suggestions", response_model=AssistantSuggestionsResponse)
def get_assistant_suggestions(
    _business_id: int = Depends(get_current_business_id),
) -> AssistantSuggestionsResponse:
    """Return predefined Turkish quick-ask sample questions."""
    return AssistantSuggestionsResponse(suggestions=assistant_service.DEFAULT_SUGGESTIONS)


@router.post(
    "/ask",
    response_model=AssistantAskResponse,
    dependencies=[Depends(rate_limit("assistant_ask", max_requests=20, window_seconds=60))],
)
def ask_assistant(
    payload: AssistantAskRequest,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> AssistantAskResponse:
    """Answer a natural language Turkish question using only the tenant's isolated data."""
    return assistant_service.ask_assistant(
        db=db,
        business_id=business_id,
        question=payload.question,
    )
