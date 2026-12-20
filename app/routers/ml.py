"""Machine Learning sales forecasting and smart stock reorder API endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_business_id
from app.schemas.ml import ReorderSuggestionsResponse, SalesForecastResponse
from app.services import ml_service

router = APIRouter(prefix="/api/ml", tags=["Makine Öğrenmesi & Tahmin"])


@router.get("/sales-forecast", response_model=SalesForecastResponse)
def get_sales_forecast(
    retrain: bool = Query(default=False, description="Modeli önbellekten okumak yerine yeniden eğit"),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> SalesForecastResponse:
    """Return daily/weekly/monthly sales forecasts, trend analysis, and MAE/RMSE metrics."""
    return ml_service.get_sales_forecast(
        db=db,
        business_id=business_id,
        retrain=retrain,
    )


@router.get("/reorder-suggestions", response_model=ReorderSuggestionsResponse)
def get_reorder_suggestions(
    lookback_days: int = Query(default=30, ge=7, le=180),
    target_coverage_days: int = Query(default=14, ge=3, le=90),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> ReorderSuggestionsResponse:
    """Return product-level stockout estimates and smart reorder quantities."""
    return ml_service.get_reorder_suggestions(
        db=db,
        business_id=business_id,
        lookback_days=lookback_days,
        target_coverage_days=target_coverage_days,
    )
