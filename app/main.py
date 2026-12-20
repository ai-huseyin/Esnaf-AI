"""ESNAF AI FastAPI application entry point."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.database import Base, engine
from app.models import Business, Category, Customer, Expense, CashFlowLog, Product, Receipt, Sale, SaleItem, StockMovement, User  # noqa: F401 - register ORM metadata
from app.routers.assistant import router as assistant_router
from app.routers.auth import router as auth_router
from app.routers.dashboard import router as dashboard_router
from app.routers.finance import router as finance_router
from app.routers.inventory import router as inventory_router
from app.routers.ml import router as ml_router
from app.routers.receipts import router as receipts_router
from app.routers.reports import router as reports_router
from app.routers.sales import router as sales_router

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables on startup when database is reachable."""
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="Yapay Zekâ Destekli Akıllı İşletme Yönetim ve Karar Destek Platformu",
    version="0.1.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return user-friendly Turkish validation messages."""
    first_error = exc.errors()[0] if exc.errors() else {}
    msg = first_error.get("msg", "Girilen bilgiler geçersiz.")
    if msg.startswith("Value error, "):
        msg = msg.replace("Value error, ", "", 1)
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": msg},
    )


app.include_router(auth_router)
app.include_router(inventory_router)
app.include_router(sales_router)
app.include_router(finance_router)
app.include_router(receipts_router)
app.include_router(ml_router)
app.include_router(assistant_router)
app.include_router(dashboard_router)
app.include_router(reports_router)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/api/health", tags=["Sistem"])
def health_check() -> dict[str, str]:
    """Simple health check endpoint."""
    return {"status": "ok", "app": settings.APP_NAME}


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    """Serve the main authentication / landing page."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/login", include_in_schema=False)
def serve_login() -> FileResponse:
    """Serve the login page."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/register", include_in_schema=False)
def serve_register() -> FileResponse:
    """Serve the business registration page."""
    return FileResponse(str(STATIC_DIR / "register.html"))


@app.get("/products", include_in_schema=False)
def serve_products() -> FileResponse:
    """Serve the product and smart stock management page."""
    return FileResponse(str(STATIC_DIR / "products.html"))


@app.get("/sales", include_in_schema=False)
def serve_sales() -> FileResponse:
    """Serve the quick sale (POS) page."""
    return FileResponse(str(STATIC_DIR / "sales.html"))


@app.get("/customers", include_in_schema=False)
def serve_customers() -> FileResponse:
    """Serve the customer management and history page."""
    return FileResponse(str(STATIC_DIR / "customers.html"))


@app.get("/finance", include_in_schema=False)
def serve_finance() -> FileResponse:
    """Serve the finance, expense tracking, and profit margin page."""
    return FileResponse(str(STATIC_DIR / "finance.html"))


@app.get("/receipts", include_in_schema=False)
def serve_receipts() -> FileResponse:
    """Serve the OCR receipt scanning and expense conversion page."""
    return FileResponse(str(STATIC_DIR / "receipts.html"))


@app.get("/ml", include_in_schema=False)
def serve_ml() -> FileResponse:
    """Serve the ML sales forecasting and smart stock reorder page."""
    return FileResponse(str(STATIC_DIR / "ml.html"))


@app.get("/assistant", include_in_schema=False)
def serve_assistant() -> FileResponse:
    """Serve the natural language AI business assistant chat page."""
    return FileResponse(str(STATIC_DIR / "assistant.html"))


@app.get("/dashboard", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    """Serve the executive dashboard, charts, and notification center page."""
    return FileResponse(str(STATIC_DIR / "dashboard.html"))
