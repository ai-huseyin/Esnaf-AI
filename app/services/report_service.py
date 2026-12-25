"""Report generation service for Phase 10 PDF (ReportLab) and Excel (openpyxl) exports."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.business import Business
from app.models.finance import Expense, ExpenseCategory
from app.models.inventory import Product
from app.models.sales import Customer, PaymentMethod, Sale, SaleItem

EXPENSE_CATEGORY_TR: dict[ExpenseCategory, str] = {
    ExpenseCategory.RENT: "Kira",
    ExpenseCategory.UTILITIES: "Faturalar",
    ExpenseCategory.SUPPLIES: "Tedarik",
    ExpenseCategory.SALARY: "Personel",
    ExpenseCategory.TAX: "Vergi",
    ExpenseCategory.MARKETING: "Pazarlama",
    ExpenseCategory.MAINTENANCE: "Bakım",
    ExpenseCategory.OTHER: "Diğer",
}

PAYMENT_METHOD_TR: dict[PaymentMethod, str] = {
    PaymentMethod.CASH: "Nakit",
    PaymentMethod.CARD: "Kredi/Banka Kartı",
    PaymentMethod.TRANSFER: "Havale/EFT",
    PaymentMethod.CREDIT: "Veresiye",
}

_FONT_REGULAR = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"
_FONTS_REGISTERED = False


def _ensure_turkish_fonts() -> tuple[str, str]:
    """Register a Unicode/Turkish-capable TTF font pair once for ReportLab."""
    global _FONT_REGULAR, _FONT_BOLD, _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return _FONT_REGULAR, _FONT_BOLD

    candidates = [
        (
            "EsnafSans",
            "EsnafSans-Bold",
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("C:/Windows/Fonts/arialbd.ttf"),
        ),
        (
            "EsnafSans",
            "EsnafSans-Bold",
            Path("C:/Windows/Fonts/segoeui.ttf"),
            Path("C:/Windows/Fonts/segoeuib.ttf"),
        ),
        (
            "EsnafSans",
            "EsnafSans-Bold",
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ),
    ]

    for reg_name, bold_name, reg_path, bold_path in candidates:
        if reg_path.exists():
            try:
                pdfmetrics.registerFont(TTFont(reg_name, str(reg_path)))
                if bold_path.exists():
                    pdfmetrics.registerFont(TTFont(bold_name, str(bold_path)))
                    _FONT_BOLD = bold_name
                else:
                    _FONT_BOLD = reg_name
                _FONT_REGULAR = reg_name
                break
            except Exception:
                continue

    _FONTS_REGISTERED = True
    return _FONT_REGULAR, _FONT_BOLD


def resolve_date_range(
    start_date: date | None,
    end_date: date | None,
) -> tuple[date, date, datetime, datetime]:
    """Resolve optional report dates into inclusive UTC datetime bounds."""
    resolved_end = end_date or datetime.now(timezone.utc).date()
    resolved_start = start_date or (resolved_end - timedelta(days=29))
    start_dt = datetime.combine(resolved_start, time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(resolved_end, time.max, tzinfo=timezone.utc)
    return resolved_start, resolved_end, start_dt, end_dt


def _format_currency_tr(value: float | int | Any) -> str:
    amount = float(value or 0.0)
    formatted = f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{formatted} TL"


def _format_dt_tr(dt: datetime | None) -> str:
    if dt is None:
        return "-"
    return dt.strftime("%d.%m.%Y %H:%M")


def _collect_report_data(
    db: Session,
    business_id: int,
    start_dt: datetime,
    end_dt: datetime,
) -> dict[str, Any]:
    """Fetch all scoped business data needed for PDF and Excel reports."""
    business = db.query(Business).filter(Business.id == business_id).first()
    business_name = business.name if business else f"İşletme #{business_id}"

    sales = (
        db.query(Sale)
        .options(joinedload(Sale.customer))
        .filter(
            Sale.business_id == business_id,
            Sale.sale_date >= start_dt,
            Sale.sale_date <= end_dt,
        )
        .order_by(Sale.sale_date.desc())
        .all()
    )

    expenses = (
        db.query(Expense)
        .filter(
            Expense.business_id == business_id,
            Expense.is_active.is_(True),
            Expense.expense_date >= start_dt,
            Expense.expense_date <= end_dt,
        )
        .order_by(Expense.expense_date.desc())
        .all()
    )

    products = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(
            Product.business_id == business_id,
            Product.is_active.is_(True),
        )
        .order_by(Product.name.asc())
        .all()
    )

    active_customer_count = (
        db.query(func.count(Customer.id))
        .filter(Customer.business_id == business_id, Customer.is_active.is_(True))
        .scalar()
        or 0
    )

    top_products = (
        db.query(
            SaleItem.product_name,
            func.coalesce(func.sum(SaleItem.quantity), 0).label("total_qty"),
            func.coalesce(func.sum(SaleItem.line_total), 0).label("total_revenue"),
        )
        .join(Sale, Sale.id == SaleItem.sale_id)
        .filter(
            SaleItem.business_id == business_id,
            Sale.business_id == business_id,
            Sale.sale_date >= start_dt,
            Sale.sale_date <= end_dt,
        )
        .group_by(SaleItem.product_name)
        .order_by(func.sum(SaleItem.line_total).desc())
        .limit(10)
        .all()
    )

    total_sales = sum(float(s.final_amount or 0) for s in sales)
    total_expenses = sum(float(e.amount or 0) for e in expenses)
    net_profit = total_sales - total_expenses
    profit_margin = (net_profit / total_sales * 100.0) if total_sales > 0 else 0.0

    critical_products = [p for p in products if p.stock_quantity <= p.min_stock_level]

    expense_by_category: dict[str, float] = {}
    for exp in expenses:
        cat_label = EXPENSE_CATEGORY_TR.get(exp.category, "Diğer")
        expense_by_category[cat_label] = expense_by_category.get(cat_label, 0.0) + float(exp.amount or 0)

    return {
        "business_name": business_name,
        "sales": sales,
        "expenses": expenses,
        "products": products,
        "critical_products": critical_products,
        "top_products": top_products,
        "expense_by_category": sorted(
            expense_by_category.items(), key=lambda item: item[1], reverse=True
        ),
        "kpis": {
            "total_sales": round(total_sales, 2),
            "sales_count": len(sales),
            "total_expenses": round(total_expenses, 2),
            "net_profit": round(net_profit, 2),
            "profit_margin": round(profit_margin, 2),
            "product_count": len(products),
            "critical_stock_count": len(critical_products),
            "active_customer_count": int(active_customer_count),
        },
    }


def generate_pdf_report(
    db: Session,
    business_id: int,
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[bytes, str]:
    """Build a Turkish-safe PDF business performance report for the given date range."""
    resolved_start, resolved_end, start_dt, end_dt = resolve_date_range(start_date, end_date)
    data = _collect_report_data(db, business_id, start_dt, end_dt)
    font_regular, font_bold = _ensure_turkish_fonts()

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"ESNAF AI Raporu - {data['business_name']}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "EsnafTitle",
        parent=styles["Heading1"],
        fontName=font_bold,
        fontSize=16,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "EsnafSubtitle",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=12,
    )
    section_style = ParagraphStyle(
        "EsnafSection",
        parent=styles["Heading2"],
        fontName=font_bold,
        fontSize=11.5,
        textColor=colors.HexColor("#1e293b"),
        spaceBefore=10,
        spaceAfter=6,
    )
    note_style = ParagraphStyle(
        "EsnafNote",
        parent=styles["Normal"],
        fontName=font_regular,
        fontSize=9,
        textColor=colors.HexColor("#64748b"),
        spaceAfter=8,
    )

    def _styled_table(rows: list[list[str]], col_widths: list[float]) -> Table:
        tbl = Table(rows, colWidths=col_widths, repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), font_bold),
                    ("FONTSIZE", (0, 0), (-1, 0), 9),
                    ("FONTNAME", (0, 1), (-1, -1), font_regular),
                    ("FONTSIZE", (0, 1), (-1, -1), 8.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        return tbl

    kpis = data["kpis"]
    safe_business_name = xml_escape(str(data["business_name"]))
    elements: list[Any] = [
        Paragraph(f"{safe_business_name} — İşletme Performans Raporu", title_style),
        Paragraph(
            f"Tarih Aralığı: {resolved_start.strftime('%d.%m.%Y')} - {resolved_end.strftime('%d.%m.%Y')} "
            f"| Oluşturulma: {datetime.now(timezone.utc).strftime('%d.%m.%Y %H:%M')} UTC",
            subtitle_style,
        ),
        Paragraph("1. Temel Performans Göstergeleri (KPI)", section_style),
    ]

    kpi_rows = [
        ["Gösterge", "Değer", "Gösterge", "Değer"],
        [
            "Toplam Satış (Ciro)",
            _format_currency_tr(kpis["total_sales"]),
            "Satış İşlem Adedi",
            str(kpis["sales_count"]),
        ],
        [
            "Toplam Gider",
            _format_currency_tr(kpis["total_expenses"]),
            "Net Kâr",
            _format_currency_tr(kpis["net_profit"]),
        ],
        [
            "Kâr Marjı",
            f"%{kpis['profit_margin']:.1f}",
            "Aktif Müşteri Sayısı",
            str(kpis["active_customer_count"]),
        ],
        [
            "Aktif Ürün Sayısı",
            str(kpis["product_count"]),
            "Kritik Stoktaki Ürün",
            str(kpis["critical_stock_count"]),
        ],
    ]
    elements.append(_styled_table(kpi_rows, [45 * mm, 44 * mm, 45 * mm, 44 * mm]))
    elements.append(Spacer(1, 6))

    elements.append(Paragraph("2. En Çok Satan Ürünler (Dönem İçi)", section_style))
    if data["top_products"]:
        top_rows = [["Ürün Adı", "Satılan Adet", "Toplam Ciro"]]
        for item in data["top_products"]:
            top_rows.append(
                [
                    str(item.product_name),
                    str(int(item.total_qty or 0)),
                    _format_currency_tr(item.total_revenue),
                ]
            )
        elements.append(_styled_table(top_rows, [98 * mm, 35 * mm, 45 * mm]))
    else:
        elements.append(Paragraph("Seçilen tarih aralığında satış kaydı bulunmamaktadır.", note_style))

    elements.append(Paragraph("3. Kritik Stok Uyarıları", section_style))
    if data["critical_products"]:
        crit_rows = [["Ürün Adı", "Mevcut Stok", "Kritik Eşik", "Birim"]]
        for prod in data["critical_products"][:15]:
            crit_rows.append(
                [
                    prod.name,
                    str(prod.stock_quantity),
                    str(prod.min_stock_level),
                    prod.unit,
                ]
            )
        elements.append(_styled_table(crit_rows, [90 * mm, 30 * mm, 30 * mm, 28 * mm]))
    else:
        elements.append(Paragraph("Kritik stok seviyesinin altında ürün bulunmamaktadır.", note_style))

    elements.append(Paragraph("4. Kategori Bazlı Gider Dağılımı", section_style))
    if data["expense_by_category"]:
        exp_rows = [["Gider Kategorisi", "Toplam Tutar"]]
        for cat_name, amount in data["expense_by_category"]:
            exp_rows.append([cat_name, _format_currency_tr(amount)])
        elements.append(_styled_table(exp_rows, [118 * mm, 60 * mm]))
    else:
        elements.append(Paragraph("Seçilen tarih aralığında gider kaydı bulunmamaktadır.", note_style))

    doc.build(elements)
    filename = f"esnaf_rapor_{resolved_end.strftime('%Y%m%d')}.pdf"
    return buffer.getvalue(), filename


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_excel_cell(value: Any) -> Any:
    """Prevent CSV/Excel Formula Injection by prefixing dangerous leading chars."""
    if isinstance(value, str):
        stripped = value.lstrip()
        if stripped.startswith(_FORMULA_PREFIXES) and stripped != "-":
            return f"'{value}"
    return value


def _append_safe_row(ws: Any, row: list[Any]) -> None:
    """Append a row to an openpyxl worksheet after formula-injection sanitization."""
    ws.append([_sanitize_excel_cell(cell) for cell in row])


def _style_excel_sheet(ws: Any, headers: list[str]) -> None:
    """Apply dark header styling, freeze pane, and auto-fit column widths."""
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    ws.append(headers)
    ws.freeze_panes = "A2"

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")


def _autofit_columns(ws: Any) -> None:
    for col_idx in range(1, ws.max_column + 1):
        max_len = 10
        col_letter = get_column_letter(col_idx)
        for row_idx in range(1, ws.max_row + 1):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        ws.column_dimensions[col_letter].width = min(max_len + 4, 42)


def generate_excel_report(
    db: Session,
    business_id: int,
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[bytes, str]:
    """Build a multi-sheet Excel (.xlsx) report for summary, inventory, sales, and finance."""
    resolved_start, resolved_end, start_dt, end_dt = resolve_date_range(start_date, end_date)
    data = _collect_report_data(db, business_id, start_dt, end_dt)
    kpis = data["kpis"]

    wb = Workbook()

    # Sheet 1: Özet
    ws_summary = wb.active
    ws_summary.title = "Özet"
    _style_excel_sheet(ws_summary, ["Metrik", "Değer"])
    summary_rows = [
        ("İşletme Adı", data["business_name"]),
        (
            "Rapor Tarih Aralığı",
            f"{resolved_start.strftime('%d.%m.%Y')} - {resolved_end.strftime('%d.%m.%Y')}",
        ),
        ("Toplam Satış (TL)", kpis["total_sales"]),
        ("Satış İşlem Adedi", kpis["sales_count"]),
        ("Toplam Gider (TL)", kpis["total_expenses"]),
        ("Net Kâr (TL)", kpis["net_profit"]),
        ("Kâr Marjı (%)", kpis["profit_margin"]),
        ("Aktif Ürün Sayısı", kpis["product_count"]),
        ("Kritik Stoktaki Ürün Sayısı", kpis["critical_stock_count"]),
        ("Aktif Müşteri Sayısı", kpis["active_customer_count"]),
    ]
    for row in summary_rows:
        _append_safe_row(ws_summary, list(row))
    _autofit_columns(ws_summary)

    # Sheet 2: Ürünler ve Stok
    ws_products = wb.create_sheet(title="Ürünler ve Stok")
    _style_excel_sheet(
        ws_products,
        [
            "ID",
            "Ürün Adı",
            "Kategori",
            "SKU",
            "Birim",
            "Maliyet (TL)",
            "Satış Fiyatı (TL)",
            "Mevcut Stok",
            "Kritik Eşik",
            "Stok Durumu",
        ],
    )
    for prod in data["products"]:
        status_label = "Kritik" if prod.stock_quantity <= prod.min_stock_level else "Yeterli"
        _append_safe_row(
            ws_products,
            [
                prod.id,
                prod.name,
                prod.category.name if prod.category else "-",
                prod.sku or "-",
                prod.unit,
                float(prod.cost_price or 0),
                float(prod.sale_price or 0),
                prod.stock_quantity,
                prod.min_stock_level,
                status_label,
            ],
        )
    _autofit_columns(ws_products)

    # Sheet 3: Satışlar
    ws_sales = wb.create_sheet(title="Satışlar")
    _style_excel_sheet(
        ws_sales,
        [
            "Satış ID",
            "Tarih",
            "Müşteri",
            "Ödeme Yöntemi",
            "Ara Toplam (TL)",
            "İndirim (TL)",
            "Net Tutar (TL)",
            "Not",
        ],
    )
    for sale in data["sales"]:
        _append_safe_row(
            ws_sales,
            [
                sale.id,
                _format_dt_tr(sale.sale_date),
                sale.customer.full_name if sale.customer else "Misafir Müşteri",
                PAYMENT_METHOD_TR.get(sale.payment_method, str(sale.payment_method.value)),
                float(sale.total_amount or 0),
                float(sale.discount_amount or 0),
                float(sale.final_amount or 0),
                sale.note or "-",
            ],
        )
    _autofit_columns(ws_sales)

    # Sheet 4: Finans ve Giderler
    ws_finance = wb.create_sheet(title="Finans ve Giderler")
    _style_excel_sheet(
        ws_finance,
        ["Gider ID", "Tarih", "Başlık", "Kategori", "Ödeme Yöntemi", "Tutar (TL)", "Not"],
    )
    for exp in data["expenses"]:
        _append_safe_row(
            ws_finance,
            [
                exp.id,
                _format_dt_tr(exp.expense_date),
                exp.title,
                EXPENSE_CATEGORY_TR.get(exp.category, "Diğer"),
                PAYMENT_METHOD_TR.get(exp.payment_method, str(exp.payment_method.value)),
                float(exp.amount or 0),
                exp.notes or "-",
            ],
        )
    _autofit_columns(ws_finance)

    buffer = BytesIO()
    wb.save(buffer)
    filename = f"esnaf_rapor_{resolved_end.strftime('%Y%m%d')}.xlsx"
    return buffer.getvalue(), filename
