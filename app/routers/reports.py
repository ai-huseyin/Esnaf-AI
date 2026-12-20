"""PDF and Excel reporting endpoints with strict owner RBAC and tenant isolation."""

from datetime import date
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_owner
from app.models.user import User
from app.services import report_service

router = APIRouter(prefix="/api/reports", tags=["Raporlama"])


def _validate_date_range(start_date: date | None, end_date: date | None) -> None:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Başlangıç tarihi bitiş tarihinden büyük olamaz.",
        )


@router.get("/pdf")
def export_pdf_report(
    start_date: date | None = Query(default=None, description="Başlangıç tarihi (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description="Bitiş tarihi (YYYY-MM-DD)"),
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export business KPIs, top products, critical stock, and expenses as a PDF file."""
    _validate_date_range(start_date, end_date)
    pdf_bytes, filename = report_service.generate_pdf_report(
        db=db,
        business_id=current_user.business_id,
        start_date=start_date,
        end_date=end_date,
    )
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/excel")
def export_excel_report(
    start_date: date | None = Query(default=None, description="Başlangıç tarihi (YYYY-MM-DD)"),
    end_date: date | None = Query(default=None, description="Bitiş tarihi (YYYY-MM-DD)"),
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export business summary, products, sales, and expenses as an Excel (.xlsx) workbook."""
    _validate_date_range(start_date, end_date)
    xlsx_bytes, filename = report_service.generate_excel_report(
        db=db,
        business_id=current_user.business_id,
        start_date=start_date,
        end_date=end_date,
    )
    return StreamingResponse(
        BytesIO(xlsx_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
