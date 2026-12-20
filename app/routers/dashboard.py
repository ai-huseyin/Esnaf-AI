"""Executive Dashboard and Notification Center API endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_business_id
from app.schemas.dashboard import DashboardSummaryResponse, NotificationsResponse
from app.services import dashboard_service

router = APIRouter(prefix="/api", tags=["Yönetim Paneli ve Bildirimler"])


@router.get("/dashboard/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return KPIs, sales vs expense comparison, forecast, category sales, and customer segments."""
    return dashboard_service.get_dashboard_summary(db=db, business_id=business_id)


@router.get("/notifications", response_model=NotificationsResponse)
def get_notifications(
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> NotificationsResponse:
    """Return prioritized critical stock, expense anomaly, and churn risk alerts."""
    return dashboard_service.get_notifications(db=db, business_id=business_id)
