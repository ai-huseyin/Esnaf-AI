"""OCR receipt scanning and expense conversion API endpoints."""

import asyncio

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_business_id, get_current_user
from app.core.rate_limit import rate_limit
from app.models.user import User
from app.schemas.receipt import (
    ReceiptListResponse,
    ReceiptRead,
    ReceiptToExpenseRequest,
    ReceiptToExpenseResponse,
)
from app.services import receipt_service

router = APIRouter(prefix="/api/receipts", tags=["Fiş OCR"])


@router.post(
    "/scan",
    response_model=ReceiptRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("receipt_scan", max_requests=10, window_seconds=60))],
)
async def scan_receipt(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReceiptRead:
    """Upload a receipt image, preprocess with Pillow, run Tesseract OCR, and extract fields."""
    content = await file.read(settings.MAX_RECEIPT_SIZE_BYTES + 1)
    stored_filename, mime_type, original_filename, saved_path, ocr_result = await asyncio.to_thread(
        receipt_service.process_upload_and_ocr,
        current_user.business_id,
        file.filename,
        content,
    )
    return receipt_service.create_receipt_record(
        db=db,
        current_user=current_user,
        original_filename=original_filename,
        stored_filename=stored_filename,
        file_path=saved_path,
        content_type=mime_type,
        file_size_bytes=len(content),
        ocr_result=ocr_result,
    )


@router.get("", response_model=ReceiptListResponse)
def list_receipts(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> ReceiptListResponse:
    """List paginated scanned receipts for the authenticated business."""
    items, total = receipt_service.list_receipts(
        db=db,
        business_id=business_id,
        limit=limit,
        offset=offset,
    )
    return ReceiptListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{receipt_id}", response_model=ReceiptRead)
def get_receipt(
    receipt_id: int,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> ReceiptRead:
    """Get a single receipt record scoped to the authenticated business."""
    return receipt_service.get_receipt(db=db, business_id=business_id, receipt_id=receipt_id)


@router.get("/{receipt_id}/image")
def get_receipt_image(
    receipt_id: int,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Serve the stored receipt image for preview (tenant-isolated)."""
    file_path, media_type = receipt_service.get_receipt_image_info(
        db=db,
        business_id=business_id,
        receipt_id=receipt_id,
    )
    return FileResponse(path=str(file_path), media_type=media_type)


@router.post("/{receipt_id}/to-expense", response_model=ReceiptToExpenseResponse)
def convert_receipt_to_expense(
    receipt_id: int,
    payload: ReceiptToExpenseRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReceiptToExpenseResponse:
    """Approve/edit OCR fields and convert the receipt into a Faz 4 Expense."""
    return receipt_service.convert_receipt_to_expense(
        db=db,
        current_user=current_user,
        receipt_id=receipt_id,
        payload=payload,
    )


@router.delete("/{receipt_id}", status_code=status.HTTP_200_OK)
def delete_receipt(
    receipt_id: int,
    business_id: int = Depends(get_current_business_id),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Soft-delete a scanned receipt scoped to the authenticated business."""
    receipt_service.soft_delete_receipt(
        db=db,
        business_id=business_id,
        receipt_id=receipt_id,
    )
    return {"detail": "Fiş kaydı silindi."}
