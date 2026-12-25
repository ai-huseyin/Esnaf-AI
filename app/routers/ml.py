"""Machine Learning sales forecasting and smart stock reorder API endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_business_id
from app.core.rate_limit import rate_limit
from app.schemas.ml import (
    ChurnRiskResponse,
    CustomerSegmentsResponse,
    PriceSimulationRequest,
    PriceSimulationResponse,
    ReorderSuggestionsResponse,
    SalesForecastResponse,
)
from app.services import ml_service

router = APIRouter(
    prefix="/api/ml",
    tags=["Makine Öğrenmesi & Tahmin"],
    dependencies=[Depends(rate_limit("ml_analysis", max_requests=20, window_seconds=60))],
)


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


@router.get("/customer-segments", response_model=CustomerSegmentsResponse)
def get_customer_segments(
    retrain: bool = Query(default=False, description="K-Means modelini önbellekten okumak yerine yeniden eğit"),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> CustomerSegmentsResponse:
    """Segment customers into Sadık, Potansiyel, and Riskli via K-Means RFM clustering."""
    return ml_service.get_customer_segments(
        db=db,
        business_id=business_id,
        retrain=retrain,
    )


@router.get("/churn-risk", response_model=ChurnRiskResponse)
def get_churn_risk(
    retrain: bool = Query(default=False, description="Churn modelini önbellekten okumak yerine yeniden eğit"),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> ChurnRiskResponse:
    """Score customer churn risk (0-1) and return automated retention campaign suggestions."""
    return ml_service.get_churn_risk(
        db=db,
        business_id=business_id,
        retrain=retrain,
    )


@router.post("/price-simulation", response_model=PriceSimulationResponse)
def post_price_simulation(
    payload: PriceSimulationRequest,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> PriceSimulationResponse:
    """Simulate demand, revenue, and net profit impact of a product price change."""
    return ml_service.simulate_price(
        db=db,
        business_id=business_id,
        payload=payload,
    )
