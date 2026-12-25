"""Business logic for receipt scanning, retrieval, and conversion to expenses."""

from decimal import Decimal
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.models.receipt import Receipt, ReceiptStatus
from app.models.user import User
from app.schemas.finance import ExpenseCreate
from app.schemas.receipt import (
    ReceiptRead,
    ReceiptToExpenseRequest,
    ReceiptToExpenseResponse,
)
from app.services import finance_service
from app.services.ocr_service import (
    OcrExtractionResult,
    get_upload_root,
    run_ocr_on_image_bytes,
    save_receipt_file,
    strip_image_metadata,
    validate_receipt_upload,
)


def _to_receipt_read(receipt: Receipt) -> ReceiptRead:
    return ReceiptRead(
        id=receipt.id,
        business_id=receipt.business_id,
        user_id=receipt.user_id,
        user_name=receipt.user.full_name if receipt.user else None,
        expense_id=receipt.expense_id,
        original_filename=receipt.original_filename,
        stored_filename=receipt.stored_filename,
        content_type=receipt.content_type,
        file_size_bytes=receipt.file_size_bytes,
        image_url=f"/api/receipts/{receipt.id}/image",
        raw_text=receipt.raw_text,
        merchant_name=receipt.merchant_name,
        receipt_date=receipt.receipt_date,
        total_amount=float(receipt.total_amount) if receipt.total_amount is not None else None,
        ocr_warning=receipt.ocr_warning,
        needs_manual_review=receipt.status == ReceiptStatus.MANUAL_REQUIRED,
        status=receipt.status,
        created_at=receipt.created_at,
        updated_at=receipt.updated_at,
    )


def _get_receipt_for_business(
    db: Session,
    business_id: int,
    receipt_id: int,
) -> Receipt:
    receipt = (
        db.query(Receipt)
        .options(joinedload(Receipt.user))
        .filter(
            Receipt.id == receipt_id,
            Receipt.business_id == business_id,
            Receipt.is_active.is_(True),
        )
        .first()
    )
    if receipt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fiş kaydı bulunamadı.",
        )
    return receipt


def process_upload_and_ocr(
    business_id: int,
    filename: str | None,
    content: bytes,
) -> tuple[str, str, str, Path, OcrExtractionResult]:
    """Validate, strip EXIF, store with UUID name, and run OCR on receipt bytes."""
    ext, mime_type = validate_receipt_upload(filename=filename, content=content)
    format_map = {".jpg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
    clean_content = strip_image_metadata(content, format_map[ext])
    stored_filename, saved_path = save_receipt_file(
        business_id=business_id,
        ext=ext,
        content=clean_content,
    )
    safe_original_name = Path(filename).name if filename else stored_filename
    ocr_result = run_ocr_on_image_bytes(clean_content)
    return stored_filename, mime_type, safe_original_name, saved_path, ocr_result


def create_receipt_record(
    db: Session,
    current_user: User,
    original_filename: str,
    stored_filename: str,
    file_path: Path,
    content_type: str,
    file_size_bytes: int,
    ocr_result: OcrExtractionResult,
) -> ReceiptRead:
    """Persist scanned receipt metadata and extracted fields."""
    receipt_status = (
        ReceiptStatus.MANUAL_REQUIRED
        if ocr_result.needs_manual_review
        else ReceiptStatus.SCANNED
    )

    receipt = Receipt(
        business_id=current_user.business_id,
        user_id=current_user.id,
        original_filename=original_filename[:255],
        stored_filename=stored_filename,
        file_path=str(file_path),
        content_type=content_type,
        file_size_bytes=file_size_bytes,
        raw_text=ocr_result.raw_text or None,
        merchant_name=ocr_result.merchant_name,
        receipt_date=ocr_result.receipt_date,
        total_amount=ocr_result.total_amount,
        ocr_warning=ocr_result.warning,
        status=receipt_status,
        is_active=True,
    )
    db.add(receipt)
    db.commit()

    created = _get_receipt_for_business(
        db=db,
        business_id=current_user.business_id,
        receipt_id=receipt.id,
    )
    return _to_receipt_read(created)


def list_receipts(
    db: Session,
    business_id: int,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[ReceiptRead], int]:
    """List paginated active receipts scoped to a business."""
    query = (
        db.query(Receipt)
        .options(joinedload(Receipt.user))
        .filter(
            Receipt.business_id == business_id,
            Receipt.is_active.is_(True),
        )
    )
    total = query.count()
    items = (
        query.order_by(Receipt.created_at.desc(), Receipt.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [_to_receipt_read(item) for item in items], total


def get_receipt(
    db: Session,
    business_id: int,
    receipt_id: int,
) -> ReceiptRead:
    """Get single receipt scoped to business."""
    receipt = _get_receipt_for_business(db=db, business_id=business_id, receipt_id=receipt_id)
    return _to_receipt_read(receipt)


def get_receipt_image_info(
    db: Session,
    business_id: int,
    receipt_id: int,
) -> tuple[Path, str]:
    """Return verified file path and media type for a receipt image."""
    receipt = _get_receipt_for_business(db=db, business_id=business_id, receipt_id=receipt_id)
    upload_root = get_upload_root()
    business_dir = (upload_root / str(business_id)).resolve()
    file_path = Path(receipt.file_path).resolve()

    if business_dir not in file_path.parents or not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fiş görseli sunucuda bulunamadı.",
        )

    return file_path, receipt.content_type


def convert_receipt_to_expense(
    db: Session,
    current_user: User,
    receipt_id: int,
    payload: ReceiptToExpenseRequest,
) -> ReceiptToExpenseResponse:
    """Convert a scanned/reviewed receipt into a Faz 4 Expense + CashFlowLog."""
    receipt = _get_receipt_for_business(
        db=db,
        business_id=current_user.business_id,
        receipt_id=receipt_id,
    )

    if receipt.status == ReceiptStatus.CONVERTED and receipt.expense_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bu fiş zaten bir gider kaydına dönüştürülmüş.",
        )

    expense_payload = ExpenseCreate(
        category=payload.category,
        title=payload.merchant_name,
        amount=payload.total_amount,
        expense_date=payload.receipt_date or receipt.receipt_date,
        payment_method=payload.payment_method,
        notes=payload.notes or f"Fiş OCR #{receipt.id}",
    )
    expense_read = finance_service.create_expense(
        db=db,
        current_user=current_user,
        payload=expense_payload,
    )

    receipt.merchant_name = payload.merchant_name
    receipt.total_amount = Decimal(str(payload.total_amount)).quantize(Decimal("0.01"))
    receipt.receipt_date = expense_read.expense_date
    receipt.expense_id = expense_read.id
    receipt.status = ReceiptStatus.CONVERTED
    receipt.ocr_warning = None
    db.commit()

    updated_receipt = _get_receipt_for_business(
        db=db,
        business_id=current_user.business_id,
        receipt_id=receipt.id,
    )

    return ReceiptToExpenseResponse(
        receipt=_to_receipt_read(updated_receipt),
        expense=expense_read,
        detail="Fiş başarıyla gider kaydına dönüştürüldü.",
    )


def soft_delete_receipt(
    db: Session,
    business_id: int,
    receipt_id: int,
) -> None:
    """Soft-delete a receipt record scoped to business."""
    receipt = _get_receipt_for_business(db=db, business_id=business_id, receipt_id=receipt_id)
    receipt.is_active = False
    db.commit()
