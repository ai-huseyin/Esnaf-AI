"""Machine Learning service for sales forecasting, trend analysis, and stock reorder suggestions."""

from __future__ import annotations

import logging
import math
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.inventory import Product
from app.models.sales import Sale, SaleItem
from app.schemas.ml import (
    DailyForecastPoint,
    ReorderSuggestionItem,
    ReorderSuggestionsResponse,
    SalesForecastResponse,
    SeasonalInsight,
)

logger = logging.getLogger(__name__)

MIN_TRAINING_DAYS = 7
FEATURE_COLUMNS = [
    "day_index",
    "day_of_week",
    "is_weekend",
    "day_of_month",
    "week_of_year",
    "month",
]

TURKISH_WEEKDAYS = {
    0: "Pazartesi",
    1: "Salı",
    2: "Çarşamba",
    3: "Perşembe",
    4: "Cuma",
    5: "Cumartesi",
    6: "Pazar",
}


def get_models_dir() -> Path:
    """Resolve the directory where per-business .joblib models are stored."""
    models_path = Path(os.getenv("MODELS_DIR", settings.MODELS_DIR))
    models_path.mkdir(parents=True, exist_ok=True)
    return models_path


def get_business_model_path(business_id: int) -> Path:
    """Return the isolated .joblib model path for a specific business."""
    return get_models_dir() / f"{business_id}_sales.joblib"


def _build_time_features(dates: pd.DatetimeIndex, origin_date: pd.Timestamp) -> pd.DataFrame:
    """Transform a DatetimeIndex into time-series features (day, week, month)."""
    iso_cal = dates.isocalendar()
    return pd.DataFrame(
        {
            "day_index": (dates - origin_date).days.astype(float),
            "day_of_week": dates.dayofweek.astype(float),
            "is_weekend": (dates.dayofweek >= 5).astype(float),
            "day_of_month": dates.day.astype(float),
            "week_of_year": iso_cal.week.to_numpy(dtype=float),
            "month": dates.month.astype(float),
        }
    )


def _load_daily_sales_dataframe(db: Session, business_id: int) -> pd.DataFrame:
    """Query and clean historical sales for a single business into a continuous daily DataFrame."""
    rows = (
        db.query(Sale.sale_date, Sale.final_amount)
        .filter(Sale.business_id == business_id)
        .order_by(Sale.sale_date.asc())
        .all()
    )
    if not rows:
        return pd.DataFrame(columns=["date", "amount"])

    raw_df = pd.DataFrame(
        [
            {
                "sale_date": r.sale_date,
                "amount": float(r.final_amount or 0.0),
            }
            for r in rows
        ]
    )
    raw_df["date"] = pd.to_datetime(raw_df["sale_date"], utc=True).dt.tz_localize(None).dt.floor("D")
    raw_df["amount"] = pd.to_numeric(raw_df["amount"], errors="coerce").fillna(0.0).clip(lower=0.0)

    grouped = raw_df.groupby("date", as_index=False)["amount"].sum()
    min_date = grouped["date"].min()
    max_date = grouped["date"].max()

    full_index = pd.date_range(start=min_date, end=max_date, freq="D")
    daily_df = (
        grouped.set_index("date")
        .reindex(full_index, fill_value=0.0)
        .rename_axis("date")
        .reset_index()
    )
    return daily_df


def _analyze_trend_and_seasonality(daily_df: pd.DataFrame) -> tuple[str, float, str, SeasonalInsight]:
    """Compute sales trend direction/percentage and weekday seasonal patterns."""
    if daily_df.empty:
        return (
            "stable",
            0.0,
            "Trend analizi için henüz satış verisi bulunmuyor.",
            SeasonalInsight(
                peak_day=None,
                lowest_day=None,
                weekend_share_percent=0.0,
                summary="Mevsimsel dağılım için satış verisi bekleniyor.",
            ),
        )

    amounts = daily_df["amount"].to_numpy(dtype=float)
    if len(amounts) >= 14:
        recent_avg = float(np.mean(amounts[-7:]))
        prev_avg = float(np.mean(amounts[-14:-7]))
    elif len(amounts) >= 4:
        mid = len(amounts) // 2
        prev_avg = float(np.mean(amounts[:mid]))
        recent_avg = float(np.mean(amounts[mid:]))
    else:
        recent_avg = float(np.mean(amounts))
        prev_avg = recent_avg

    if prev_avg > 0:
        trend_pct = round(((recent_avg - prev_avg) / prev_avg) * 100.0, 1)
    elif recent_avg > 0:
        trend_pct = 100.0
    else:
        trend_pct = 0.0

    if trend_pct > 5.0:
        trend_direction = "up"
        trend_summary = f"Son dönemde satışlar %{abs(trend_pct):.1f} artış eğiliminde."
    elif trend_pct < -5.0:
        trend_direction = "down"
        trend_summary = f"Son dönemde satışlar %{abs(trend_pct):.1f} düşüş eğiliminde."
    else:
        trend_direction = "stable"
        trend_summary = "Satışlar son dönemde dengeli bir seyir izliyor."

    df_copy = daily_df.copy()
    df_copy["dow"] = pd.to_datetime(df_copy["date"]).dt.dayofweek
    dow_means = df_copy.groupby("dow")["amount"].mean()

    peak_dow = int(dow_means.idxmax())
    low_dow = int(dow_means.idxmin())
    peak_day = TURKISH_WEEKDAYS[peak_dow]
    lowest_day = TURKISH_WEEKDAYS[low_dow]

    total_amount = float(df_copy["amount"].sum())
    weekend_amount = float(df_copy[df_copy["dow"] >= 5]["amount"].sum())
    weekend_share = round((weekend_amount / total_amount) * 100.0, 1) if total_amount > 0 else 0.0

    seasonal_summary = (
        f"En yüksek satış ortalaması {peak_day}, en düşük ortalama {lowest_day} günlerinde; "
        f"hafta sonu ciro payı %{weekend_share:.1f}."
    )
    return (
        trend_direction,
        trend_pct,
        trend_summary,
        SeasonalInsight(
            peak_day=peak_day,
            lowest_day=lowest_day,
            weekend_share_percent=weekend_share,
            summary=seasonal_summary,
        ),
    )


def _train_and_save_model(business_id: int, daily_df: pd.DataFrame) -> dict[str, Any]:
    """Train a Ridge regression pipeline on daily sales features and persist to .joblib."""
    dates = pd.DatetimeIndex(daily_df["date"])
    origin_date = dates.min()
    last_date = dates.max()

    X = _build_time_features(dates, origin_date)[FEATURE_COLUMNS]
    y = daily_df["amount"].to_numpy(dtype=float)

    pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("regressor", Ridge(alpha=1.0)),
        ]
    )

    # Evaluate on a chronological holdout slice when enough history exists
    if len(daily_df) >= 10:
        split_idx = max(len(daily_df) - max(2, len(daily_df) // 5), 5)
        X_train, X_val = X.iloc[:split_idx], X.iloc[split_idx:]
        y_train, y_val = y[:split_idx], y[split_idx:]
        pipeline.fit(X_train, y_train)
        val_preds = np.clip(pipeline.predict(X_val), 0.0, None)
        mae = round(float(mean_absolute_error(y_val, val_preds)), 2)
        rmse = round(float(root_mean_squared_error(y_val, val_preds)), 2)
    else:
        pipeline.fit(X, y)
        preds = np.clip(pipeline.predict(X), 0.0, None)
        mae = round(float(mean_absolute_error(y, preds)), 2)
        rmse = round(float(root_mean_squared_error(y, preds)), 2)

    # Refit on full available history for production forecasting
    pipeline.fit(X, y)

    trained_at = datetime.now(timezone.utc)
    artifact = {
        "business_id": business_id,
        "model": pipeline,
        "feature_columns": FEATURE_COLUMNS,
        "origin_date": origin_date.isoformat(),
        "last_date": last_date.isoformat(),
        "training_days": int(len(daily_df)),
        "mae": mae,
        "rmse": rmse,
        "trained_at": trained_at.isoformat(),
    }

    model_path = get_business_model_path(business_id)
    joblib.dump(artifact, model_path)
    logger.info(
        "Sales forecast model trained for business_id=%s (days=%s, MAE=%.2f, RMSE=%.2f, path=%s)",
        business_id,
        len(daily_df),
        mae,
        rmse,
        model_path,
    )
    return artifact


def _predict_horizon(artifact: dict[str, Any], horizon_days: int = 30) -> list[DailyForecastPoint]:
    """Generate clipped daily forecasts starting from the day after the last training date."""
    origin_date = pd.Timestamp(artifact["origin_date"])
    last_date = pd.Timestamp(artifact["last_date"])
    today = pd.Timestamp(datetime.now(timezone.utc).date())
    forecast_start = max(last_date, today) + pd.Timedelta(days=1)

    future_dates = pd.date_range(start=forecast_start, periods=horizon_days, freq="D")
    X_future = _build_time_features(future_dates, origin_date)[artifact["feature_columns"]]
    raw_preds = artifact["model"].predict(X_future)
    clipped_preds = np.clip(raw_preds, 0.0, None)

    points: list[DailyForecastPoint] = []
    for dt, val in zip(future_dates, clipped_preds):
        points.append(
            DailyForecastPoint(
                date=dt.strftime("%Y-%m-%d"),
                day_name=TURKISH_WEEKDAYS[int(dt.dayofweek)],
                predicted_amount=round(float(val), 2),
            )
        )
    return points


def get_sales_forecast(
    db: Session,
    business_id: int,
    retrain: bool = False,
) -> SalesForecastResponse:
    """Return daily/weekly/monthly sales forecasts, trend analysis, and model metrics."""
    daily_df = _load_daily_sales_dataframe(db=db, business_id=business_id)
    trend_dir, trend_pct, trend_summary, seasonal = _analyze_trend_and_seasonality(daily_df)
    training_days = int(len(daily_df))

    if training_days < MIN_TRAINING_DAYS:
        avg_daily = float(daily_df["amount"].mean()) if training_days > 0 else 0.0
        today = pd.Timestamp(datetime.now(timezone.utc).date())
        fallback_points = [
            DailyForecastPoint(
                date=(today + pd.Timedelta(days=i + 1)).strftime("%Y-%m-%d"),
                day_name=TURKISH_WEEKDAYS[int((today + pd.Timedelta(days=i + 1)).dayofweek)],
                predicted_amount=round(avg_daily, 2),
            )
            for i in range(7)
        ]

        if training_days == 0:
            message = (
                "Satış tahmini modeli için henüz geçmiş satış verisi bulunmuyor. "
                f"En az {MIN_TRAINING_DAYS} günlük satış kaydı oluştuğunda model otomatik eğitilecektir."
            )
        else:
            message = (
                f"Şu ana kadar {training_days} günlük satış verisi bulundu. "
                f"Regresyon modeli için en az {MIN_TRAINING_DAYS} günlük veri gerektiğinden "
                "günlük ortalama tabanlı güvenli istatistiksel tahmin gösteriliyor."
            )

        return SalesForecastResponse(
            business_id=business_id,
            daily_forecast=round(avg_daily, 2),
            weekly_forecast=round(avg_daily * 7, 2),
            monthly_forecast=round(avg_daily * 30, 2),
            trend_direction=trend_dir,
            trend_percentage=trend_pct,
            trend_summary=trend_summary,
            seasonal_insights=seasonal,
            daily_series=fallback_points,
            training_days=training_days,
            is_fallback=True,
            model_type="statistical_fallback",
            model_cached=False,
            mae=None,
            rmse=None,
            trained_at=None,
            message=message,
        )

    model_path = get_business_model_path(business_id)
    model_cached = False
    artifact: dict[str, Any] | None = None

    if not retrain and model_path.exists():
        loaded = joblib.load(model_path)
        if isinstance(loaded, dict) and loaded.get("business_id") == business_id:
            artifact = loaded
            model_cached = True

    if artifact is None:
        artifact = _train_and_save_model(business_id=business_id, daily_df=daily_df)
        model_cached = False

    future_30 = _predict_horizon(artifact, horizon_days=30)
    daily_val = round(future_30[0].predicted_amount, 2) if future_30 else 0.0
    weekly_val = round(sum(p.predicted_amount for p in future_30[:7]), 2)
    monthly_val = round(sum(p.predicted_amount for p in future_30), 2)

    trained_at_raw = artifact.get("trained_at")
    trained_at_dt = datetime.fromisoformat(trained_at_raw) if trained_at_raw else None

    return SalesForecastResponse(
        business_id=business_id,
        daily_forecast=daily_val,
        weekly_forecast=weekly_val,
        monthly_forecast=monthly_val,
        trend_direction=trend_dir,
        trend_percentage=trend_pct,
        trend_summary=trend_summary,
        seasonal_insights=seasonal,
        daily_series=future_30[:7],
        training_days=int(artifact.get("training_days", training_days)),
        is_fallback=False,
        model_type="ridge_regression",
        model_cached=model_cached,
        mae=artifact.get("mae"),
        rmse=artifact.get("rmse"),
        trained_at=trained_at_dt,
        message=(
            "Önbellekteki eğitilmiş modelden tahmin üretildi."
            if model_cached
            else "Satış tahmini modeli güncel verilerle eğitildi ve önbelleğe kaydedildi."
        ),
    )


def get_reorder_suggestions(
    db: Session,
    business_id: int,
    lookback_days: int = 30,
    target_coverage_days: int = 14,
) -> ReorderSuggestionsResponse:
    """Compute product-level daily sales velocity, days until stockout, and reorder quantities."""
    products = (
        db.query(Product)
        .filter(Product.business_id == business_id, Product.is_active.is_(True))
        .order_by(Product.name.asc())
        .all()
    )

    if not products:
        return ReorderSuggestionsResponse(
            business_id=business_id,
            lookback_days=lookback_days,
            target_coverage_days=target_coverage_days,
            total_products=0,
            critical_count=0,
            warning_count=0,
            normal_count=0,
            items=[],
            message="Sipariş önerisi hesaplamak için aktif ürün bulunamadı.",
        )

    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    sales_rows = (
        db.query(SaleItem.product_id, func.sum(SaleItem.quantity).label("total_qty"))
        .join(Sale, Sale.id == SaleItem.sale_id)
        .filter(
            SaleItem.business_id == business_id,
            Sale.business_id == business_id,
            Sale.sale_date >= cutoff,
        )
        .group_by(SaleItem.product_id)
        .all()
    )
    sold_by_product = {int(r.product_id): int(r.total_qty or 0) for r in sales_rows}

    items: list[ReorderSuggestionItem] = []
    critical_count = 0
    warning_count = 0
    normal_count = 0

    for product in products:
        total_sold = sold_by_product.get(product.id, 0)
        velocity = round(total_sold / float(lookback_days), 2)

        if product.stock_quantity <= 0:
            days_until_stockout: float | None = 0.0
        elif velocity > 0:
            days_until_stockout = round(product.stock_quantity / velocity, 1)
        else:
            days_until_stockout = None

        target_stock = max(
            product.min_stock_level,
            int(math.ceil(velocity * target_coverage_days)),
        )
        if product.stock_quantity < target_stock or product.stock_quantity <= product.min_stock_level:
            recommended_qty = max(1, target_stock - product.stock_quantity)
        else:
            recommended_qty = 0

        if (
            product.stock_quantity <= 0
            or product.stock_quantity <= product.min_stock_level
            or (days_until_stockout is not None and days_until_stockout <= 3.0)
        ):
            urgency = "critical"
            urgency_label = "Acil Sipariş"
            critical_count += 1
            if product.stock_quantity <= 0:
                reason = "Stok tükendi; acil tedarik gerekiyor."
            elif days_until_stockout is not None and days_until_stockout <= 3.0:
                reason = f"Mevcut hızla yaklaşık {days_until_stockout:.1f} gün içinde tükenecek."
            else:
                reason = "Stok kritik eşik seviyesinin altında."
        elif (days_until_stockout is not None and days_until_stockout <= 7.0) or recommended_qty > 0:
            urgency = "warning"
            urgency_label = "Yakında Sipariş"
            warning_count += 1
            if days_until_stockout is not None:
                reason = f"Mevcut hızla {days_until_stockout:.1f} günlük stok kaldı."
            else:
                reason = f"{target_coverage_days} günlük hedef stok için takviye önerilir."
        else:
            urgency = "normal"
            urgency_label = "Stok Yeterli"
            normal_count += 1
            reason = (
                f"Mevcut stok {days_until_stockout:.1f} gün yeterli."
                if days_until_stockout is not None
                else "Son dönemde satış çıkışı yok; mevcut stok yeterli."
            )

        items.append(
            ReorderSuggestionItem(
                product_id=product.id,
                product_name=product.name,
                sku=product.sku,
                unit=product.unit,
                current_stock=product.stock_quantity,
                min_stock_level=product.min_stock_level,
                total_sold_lookback=total_sold,
                daily_sales_velocity=velocity,
                days_until_stockout=days_until_stockout,
                recommended_order_quantity=recommended_qty,
                urgency=urgency,
                urgency_label=urgency_label,
                reason=reason,
            )
        )

    urgency_rank = {"critical": 0, "warning": 1, "normal": 2}
    items.sort(
        key=lambda item: (
            urgency_rank[item.urgency],
            item.days_until_stockout if item.days_until_stockout is not None else float("inf"),
            item.product_name.lower(),
        )
    )

    if not sales_rows:
        message = (
            f"Son {lookback_days} günde satış hareketi bulunmadığından öneriler "
            "minimum stok eşiklerine göre listelendi."
        )
    else:
        message = (
            f"Son {lookback_days} günlük satış hızı ve {target_coverage_days} günlük "
            "hedef stok süresi baz alınarak sipariş önerileri hesaplandı."
        )

    return ReorderSuggestionsResponse(
        business_id=business_id,
        lookback_days=lookback_days,
        target_coverage_days=target_coverage_days,
        total_products=len(items),
        critical_count=critical_count,
        warning_count=warning_count,
        normal_count=normal_count,
        items=items,
        message=message,
    )
