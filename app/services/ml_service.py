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
from fastapi import HTTPException, status
from sklearn.cluster import KMeans
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.inventory import Product
from app.models.sales import Customer, Sale, SaleItem
from app.schemas.ml import (
    ChurnRiskItem,
    ChurnRiskResponse,
    CustomerSegmentItem,
    CustomerSegmentsResponse,
    CustomerSegmentSummary,
    DailyForecastPoint,
    PriceSimulationRequest,
    PriceSimulationResponse,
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


# ---------------------------------------------------------------------------
# Phase 7: Customer RFM, K-Means Segmentation, Churn Risk & Price Simulation
# ---------------------------------------------------------------------------

MIN_SEGMENT_CUSTOMERS = 6
RFM_FEATURE_COLUMNS = ["recency_days", "frequency", "monetary"]
SEGMENT_LABELS = {
    "loyal": "Sadık",
    "potential": "Potansiyel",
    "at_risk": "Riskli",
}
CHURN_RISK_LABELS = {
    "high": "Yüksek Risk",
    "medium": "Orta Risk",
    "low": "Düşük Risk",
}


def get_customer_segments_model_path(business_id: int) -> Path:
    """Return the isolated .joblib K-Means model path for a business."""
    return get_models_dir() / f"{business_id}_customer_segments.joblib"


def get_churn_model_path(business_id: int) -> Path:
    """Return the isolated .joblib churn model path for a business."""
    return get_models_dir() / f"{business_id}_churn.joblib"


def _build_rfm_dataframe(db: Session, business_id: int) -> pd.DataFrame:
    """Prepare vectorized RFM (Recency, Frequency, Monetary) features per active customer."""
    customers = (
        db.query(Customer.id, Customer.full_name, Customer.phone, Customer.created_at)
        .filter(
            Customer.business_id == business_id,
            Customer.is_active.is_(True),
        )
        .all()
    )
    if not customers:
        return pd.DataFrame(
            columns=["customer_id", "full_name", "phone", "recency_days", "frequency", "monetary"]
        )

    cust_df = pd.DataFrame(
        [
            {
                "customer_id": c.id,
                "full_name": c.full_name,
                "phone": c.phone,
                "created_at": c.created_at,
            }
            for c in customers
        ]
    )
    cust_df["created_dt"] = pd.to_datetime(cust_df["created_at"], utc=True).dt.tz_localize(None)

    sales_rows = (
        db.query(Sale.customer_id, Sale.sale_date, Sale.final_amount)
        .filter(
            Sale.business_id == business_id,
            Sale.customer_id.isnot(None),
        )
        .all()
    )

    now_ts = pd.Timestamp.now(tz="UTC").tz_localize(None)

    if sales_rows:
        sales_df = pd.DataFrame(
            [
                {
                    "customer_id": r.customer_id,
                    "sale_dt": r.sale_date,
                    "amount": float(r.final_amount or 0.0),
                }
                for r in sales_rows
            ]
        )
        sales_df["sale_dt"] = pd.to_datetime(sales_df["sale_dt"], utc=True).dt.tz_localize(None)
        sales_df["amount"] = pd.to_numeric(sales_df["amount"], errors="coerce").fillna(0.0).clip(lower=0.0)

        agg_df = (
            sales_df.groupby("customer_id", as_index=False)
            .agg(
                last_sale=("sale_dt", "max"),
                frequency=("sale_dt", "count"),
                monetary=("amount", "sum"),
            )
        )
        merged = cust_df.merge(agg_df, on="customer_id", how="left")
    else:
        merged = cust_df.copy()
        merged["last_sale"] = pd.NaT
        merged["frequency"] = 0
        merged["monetary"] = 0.0

    merged["frequency"] = merged["frequency"].fillna(0).astype(int)
    merged["monetary"] = merged["monetary"].fillna(0.0).astype(float).round(2)

    has_sale = merged["last_sale"].notna()
    recency = pd.Series(0, index=merged.index, dtype=int)
    recency.loc[has_sale] = (
        (now_ts - merged.loc[has_sale, "last_sale"]).dt.days.clip(lower=0).astype(int)
    )
    # Customers without any purchase receive a conservative high recency (min 90 days)
    recency.loc[~has_sale] = (
        (now_ts - merged.loc[~has_sale, "created_dt"]).dt.days.clip(lower=90).astype(int)
    )
    merged["recency_days"] = recency

    return merged[["customer_id", "full_name", "phone", "recency_days", "frequency", "monetary"]]


def _rule_based_segment(recency_days: int, frequency: int) -> str:
    """Deterministic RFM rule fallback when customer count is insufficient for K-Means."""
    if frequency == 0 or recency_days > 45:
        return "at_risk"
    if frequency >= 3 and recency_days <= 20:
        return "loyal"
    return "potential"


def _train_and_save_kmeans(business_id: int, rfm_df: pd.DataFrame) -> dict[str, Any]:
    """Fit a 3-cluster K-Means pipeline on RFM features and persist to .joblib."""
    X = rfm_df[RFM_FEATURE_COLUMNS].astype(float)
    pipeline = Pipeline(
        steps=[
            ("scaler", StandardScaler()),
            ("model", KMeans(n_clusters=3, random_state=42, n_init=10)),
        ]
    )
    pipeline.fit(X)

    # Order cluster centroids by health score: low recency, high frequency, high monetary
    centers = pipeline.named_steps["model"].cluster_centers_
    cluster_scores = {
        idx: float(-centers[idx][0] + centers[idx][1] + centers[idx][2])
        for idx in range(len(centers))
    }
    ordered_clusters = sorted(cluster_scores.keys(), key=lambda c: cluster_scores[c], reverse=True)
    cluster_to_segment = {
        ordered_clusters[0]: "loyal",
        ordered_clusters[1]: "potential",
        ordered_clusters[2]: "at_risk",
    }

    trained_at = datetime.now(timezone.utc)
    artifact = {
        "pipeline": pipeline,
        "cluster_to_segment": cluster_to_segment,
        "trained_at": trained_at,
        "feature_columns": RFM_FEATURE_COLUMNS,
    }
    joblib.dump(artifact, get_customer_segments_model_path(business_id))
    return artifact


def get_customer_segments(
    db: Session,
    business_id: int,
    retrain: bool = False,
) -> CustomerSegmentsResponse:
    """Segment customers into Sadik, Potansiyel, and Riskli via K-Means RFM clustering."""
    rfm_df = _build_rfm_dataframe(db, business_id)
    total_customers = len(rfm_df)

    if total_customers == 0:
        return CustomerSegmentsResponse(
            business_id=business_id,
            total_customers=0,
            model_type="rfm_rule_fallback",
            model_cached=False,
            is_fallback=True,
            trained_at=None,
            summary=CustomerSegmentSummary(loyal_count=0, potential_count=0, at_risk_count=0),
            customers=[],
            message="Segmentasyon için henüz aktif müşteri kaydı bulunmuyor.",
        )

    # Check if there is enough data and at least 3 distinct RFM profiles for K-Means
    unique_profiles = len(rfm_df[RFM_FEATURE_COLUMNS].drop_duplicates())
    use_fallback = total_customers < MIN_SEGMENT_CUSTOMERS or unique_profiles < 3

    model_cached = False
    trained_at: datetime | None = None

    if use_fallback:
        segments = [
            _rule_based_segment(int(row.recency_days), int(row.frequency))
            for row in rfm_df.itertuples(index=False)
        ]
        model_type = "rfm_rule_fallback"
        message = (
            f"K-Means kümeleme için en az {MIN_SEGMENT_CUSTOMERS} farklı müşteri profili gerekir "
            f"(mevcut: {total_customers}). Güvenli kural tabanlı RFM segmentasyonu uygulandı."
        )
    else:
        model_path = get_customer_segments_model_path(business_id)
        artifact: dict[str, Any] | None = None
        if model_path.exists() and not retrain:
            try:
                loaded = joblib.load(model_path)
                if isinstance(loaded, dict) and "pipeline" in loaded and "cluster_to_segment" in loaded:
                    artifact = loaded
                    model_cached = True
            except Exception as exc:
                logger.warning("K-Means joblib load failed for business %s: %s", business_id, exc)

        if artifact is None:
            artifact = _train_and_save_kmeans(business_id, rfm_df)
            model_cached = False

        trained_at = artifact.get("trained_at")
        labels = artifact["pipeline"].predict(rfm_df[RFM_FEATURE_COLUMNS].astype(float))
        cluster_map = artifact["cluster_to_segment"]
        segments = [cluster_map.get(int(lbl), "potential") for lbl in labels]
        model_type = "kmeans"
        message = (
            "Önbellekteki K-Means RFM modeli kullanıldı."
            if model_cached
            else "Müşteriler RFM metrikleriyle K-Means (3 küme) kullanılarak segmentlendi."
        )

    counts = {"loyal": 0, "potential": 0, "at_risk": 0}
    items: list[CustomerSegmentItem] = []

    for row, seg in zip(rfm_df.itertuples(index=False), segments):
        counts[seg] += 1
        items.append(
            CustomerSegmentItem(
                customer_id=int(row.customer_id),
                full_name=row.full_name,
                phone=row.phone,
                recency_days=int(row.recency_days),
                frequency=int(row.frequency),
                monetary=round(float(row.monetary), 2),
                segment=seg,
                segment_label=SEGMENT_LABELS[seg],
                rfm_summary=f"{int(row.recency_days)} gün önce • {int(row.frequency)} işlem • {float(row.monetary):,.2f} ₺",
            )
        )

    seg_order = {"loyal": 0, "potential": 1, "at_risk": 2}
    items.sort(key=lambda item: (seg_order[item.segment], -item.monetary, item.recency_days))

    return CustomerSegmentsResponse(
        business_id=business_id,
        total_customers=total_customers,
        model_type=model_type,
        model_cached=model_cached,
        is_fallback=use_fallback,
        trained_at=trained_at,
        summary=CustomerSegmentSummary(
            loyal_count=counts["loyal"],
            potential_count=counts["potential"],
            at_risk_count=counts["at_risk"],
        ),
        customers=items,
        message=message,
    )


def _heuristic_churn_score(recency_days: int, frequency: int) -> float:
    """Compute a bounded [0.0, 1.0] churn risk score using recency and frequency."""
    recency_component = min(recency_days / 90.0, 1.0)
    freq_protection = 1.0 / (1.0 + 0.45 * frequency)
    score = 0.65 * recency_component + 0.35 * freq_protection
    return round(float(max(0.0, min(1.0, score))), 4)


def _build_retention_action(full_name: str, risk_level: str, recency_days: int) -> tuple[str, str]:
    """Generate automated retention action and ready-to-send campaign message."""
    first_name = full_name.strip().split()[0] if full_name.strip() else "Değerli Müşterimiz"
    if risk_level == "high":
        action = "%15 'Sizi Özledik' geri kazanım indirimi veya özel kupon gönderin."
        campaign = (
            f"Merhaba {first_name}, {recency_days} gündür sizi göremedik! "
            "Size özel %15 indirim fırsatıyla yeniden mağazamıza bekleriz."
        )
    elif risk_level == "medium":
        action = "%10 sadakat indirimi ve yeni ürün bilgilendirmesi paylaşın."
        campaign = (
            f"Merhaba {first_name}, yeni sezon ürünlerimizde geçerli %10 indirim "
            "fırsatını kaçırmayın!"
        )
    else:
        action = "VIP teşekkür mesajı ve sadakat puanı hatırlatması gönderin."
        campaign = (
            f"Merhaba {first_name}, bizi tercih ettiğiniz için teşekkür ederiz! "
            "Sadık müşterilerimize özel ayrıcalıklardan yararlanmaya devam edebilirsiniz."
        )
    return action, campaign


def _train_and_save_churn_model(business_id: int, rfm_df: pd.DataFrame) -> dict[str, Any]:
    """Train a LogisticRegression churn scorer and persist to .joblib."""
    X = rfm_df[RFM_FEATURE_COLUMNS].astype(float)
    y = ((rfm_df["recency_days"] >= 45) | (rfm_df["frequency"] == 0)).astype(int)

    pipeline = Pipeline(
        steps=[
            ("scaler", StandardScaler()),
            ("model", LogisticRegression(random_state=42, max_iter=500)),
        ]
    )
    pipeline.fit(X, y)

    trained_at = datetime.now(timezone.utc)
    artifact = {
        "pipeline": pipeline,
        "trained_at": trained_at,
        "feature_columns": RFM_FEATURE_COLUMNS,
    }
    joblib.dump(artifact, get_churn_model_path(business_id))
    return artifact


def get_churn_risk(
    db: Session,
    business_id: int,
    retrain: bool = False,
) -> ChurnRiskResponse:
    """Score customer churn risk in [0, 1] and generate retention campaign recommendations."""
    rfm_df = _build_rfm_dataframe(db, business_id)
    total_customers = len(rfm_df)

    if total_customers == 0:
        return ChurnRiskResponse(
            business_id=business_id,
            total_customers=0,
            high_risk_count=0,
            medium_risk_count=0,
            low_risk_count=0,
            model_type="heuristic_fallback",
            model_cached=False,
            is_fallback=True,
            trained_at=None,
            items=[],
            message="Churn analizi için henüz aktif müşteri kaydı bulunmuyor.",
        )

    y_labels = ((rfm_df["recency_days"] >= 45) | (rfm_df["frequency"] == 0)).astype(int)
    has_both_classes = y_labels.nunique() >= 2
    use_fallback = total_customers < MIN_SEGMENT_CUSTOMERS or not has_both_classes

    model_cached = False
    trained_at: datetime | None = None

    if use_fallback:
        scores = [
            _heuristic_churn_score(int(row.recency_days), int(row.frequency))
            for row in rfm_df.itertuples(index=False)
        ]
        model_type = "heuristic_fallback"
        message = (
            f"Lojistik regresyon churn modeli için en az {MIN_SEGMENT_CUSTOMERS} müşteri ve "
            "hem aktif hem riskli örnekler gerekir. Güvenli sezgisel skorlama kullanıldı."
        )
    else:
        model_path = get_churn_model_path(business_id)
        artifact: dict[str, Any] | None = None
        if model_path.exists() and not retrain:
            try:
                loaded = joblib.load(model_path)
                if isinstance(loaded, dict) and "pipeline" in loaded:
                    artifact = loaded
                    model_cached = True
            except Exception as exc:
                logger.warning("Churn joblib load failed for business %s: %s", business_id, exc)

        if artifact is None:
            artifact = _train_and_save_churn_model(business_id, rfm_df)
            model_cached = False

        trained_at = artifact.get("trained_at")
        probs = artifact["pipeline"].predict_proba(rfm_df[RFM_FEATURE_COLUMNS].astype(float))[:, 1]
        scores = [round(float(max(0.0, min(1.0, p))), 4) for p in probs]
        model_type = "logistic_regression"
        message = (
            "Önbellekteki Churn Riski modeli kullanıldı."
            if model_cached
            else "Müşteri kayıp (churn) riski Lojistik Regresyon modeli ile skorlandı."
        )

    high_count = 0
    medium_count = 0
    low_count = 0
    items: list[ChurnRiskItem] = []

    for row, score in zip(rfm_df.itertuples(index=False), scores):
        if score >= 0.70:
            risk_level = "high"
            high_count += 1
        elif score >= 0.40:
            risk_level = "medium"
            medium_count += 1
        else:
            risk_level = "low"
            low_count += 1

        action, campaign = _build_retention_action(
            row.full_name, risk_level, int(row.recency_days)
        )
        items.append(
            ChurnRiskItem(
                customer_id=int(row.customer_id),
                full_name=row.full_name,
                phone=row.phone,
                recency_days=int(row.recency_days),
                frequency=int(row.frequency),
                monetary=round(float(row.monetary), 2),
                churn_score=score,
                risk_level=risk_level,
                risk_label=CHURN_RISK_LABELS[risk_level],
                recommended_action=action,
                campaign_message=campaign,
            )
        )

    items.sort(key=lambda item: (-item.churn_score, -item.recency_days))

    return ChurnRiskResponse(
        business_id=business_id,
        total_customers=total_customers,
        high_risk_count=high_count,
        medium_risk_count=medium_count,
        low_risk_count=low_count,
        model_type=model_type,
        model_cached=model_cached,
        is_fallback=use_fallback,
        trained_at=trained_at,
        items=items,
        message=message,
    )


def simulate_price(
    db: Session,
    business_id: int,
    payload: PriceSimulationRequest,
) -> PriceSimulationResponse:
    """Simulate revenue, demand, and profit impact of a price change using elasticity."""
    product = (
        db.query(Product)
        .filter(
            Product.id == payload.product_id,
            Product.business_id == business_id,
            Product.is_active.is_(True),
        )
        .first()
    )
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Simülasyon için aktif ürün bulunamadı.",
        )

    cutoff = datetime.now(timezone.utc) - timedelta(days=payload.lookback_days)
    sold_qty = (
        db.query(func.coalesce(func.sum(SaleItem.quantity), 0))
        .join(Sale, Sale.id == SaleItem.sale_id)
        .filter(
            Sale.business_id == business_id,
            SaleItem.product_id == product.id,
            Sale.sale_date >= cutoff,
        )
        .scalar()
    )
    total_sold = int(sold_qty or 0)
    used_reference_volume = total_sold == 0
    if total_sold > 0:
        current_monthly_units = max(1, round((total_sold / payload.lookback_days) * 30))
    else:
        current_monthly_units = max(product.min_stock_level * 2, 10)

    cost_price = float(product.cost_price or 0.0)
    current_price = float(product.sale_price or 0.0)
    simulated_price = round(max(0.0, current_price * (1.0 + payload.price_change_percent / 100.0)), 2)

    unit_change_percent = round(payload.price_change_percent * payload.elasticity, 2)
    estimated_monthly_units = max(
        0, round(current_monthly_units * (1.0 + unit_change_percent / 100.0))
    )

    current_revenue = round(current_price * current_monthly_units, 2)
    estimated_revenue = round(simulated_price * estimated_monthly_units, 2)

    current_profit = round((current_price - cost_price) * current_monthly_units, 2)
    estimated_profit = round((simulated_price - cost_price) * estimated_monthly_units, 2)
    profit_change_amount = round(estimated_profit - current_profit, 2)

    if abs(current_profit) > 0:
        profit_change_percent = round((profit_change_amount / abs(current_profit)) * 100.0, 2)
    elif profit_change_amount > 0:
        profit_change_percent = 100.0
    elif profit_change_amount < 0:
        profit_change_percent = -100.0
    else:
        profit_change_percent = 0.0

    current_margin_percent = (
        round(((current_price - cost_price) / current_price) * 100.0, 2)
        if current_price > 0
        else 0.0
    )
    simulated_margin_percent = (
        round(((simulated_price - cost_price) / simulated_price) * 100.0, 2)
        if simulated_price > 0
        else 0.0
    )
    is_below_cost = simulated_price < cost_price

    if is_below_cost:
        recommendation = (
            f"Uyarı: Simüle edilen fiyat ({simulated_price:.2f} ₺), ürün maliyetinin "
            f"({cost_price:.2f} ₺) altında! Zarar etmemek için fiyatı maliyetin üzerinde tutun."
        )
    elif profit_change_amount > 0:
        recommendation = (
            f"Bu fiyat değişimi aylık net kârı {profit_change_amount:,.2f} ₺ "
            f"(+%{profit_change_percent:.1f}) artırabilir."
        )
    elif profit_change_amount < 0:
        recommendation = (
            f"Talep esnekliği nedeniyle bu değişim aylık kârı {abs(profit_change_amount):,.2f} ₺ "
            f"azaltabilir. Daha küçük oranlar test edebilirsiniz."
        )
    else:
        recommendation = "Mevcut fiyat ve simülasyon arasında net kâr farkı oluşmadı."

    if used_reference_volume:
        recommendation += (
            f" (Not: Son {payload.lookback_days} günde satış olmadığından aylık {current_monthly_units} "
            f"{product.unit} referans hacmi kullanıldı.)"
        )

    return PriceSimulationResponse(
        business_id=business_id,
        product_id=product.id,
        product_name=product.name,
        unit=product.unit,
        cost_price=round(cost_price, 2),
        current_price=round(current_price, 2),
        simulated_price=simulated_price,
        price_change_percent=round(payload.price_change_percent, 2),
        elasticity=round(payload.elasticity, 2),
        current_monthly_units=current_monthly_units,
        estimated_monthly_units=estimated_monthly_units,
        unit_change_percent=unit_change_percent,
        current_monthly_revenue=current_revenue,
        estimated_monthly_revenue=estimated_revenue,
        current_monthly_profit=current_profit,
        estimated_monthly_profit=estimated_profit,
        profit_change_amount=profit_change_amount,
        profit_change_percent=profit_change_percent,
        current_margin_percent=current_margin_percent,
        simulated_margin_percent=simulated_margin_percent,
        is_below_cost=is_below_cost,
        recommendation=recommendation,
    )
