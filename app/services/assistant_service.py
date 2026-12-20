"""Natural language Turkish AI business assistant service.

Classifies user intent using Scikit-learn TF-IDF + cosine similarity,
extracts date/period and product parameters, and delegates strictly to
tenant-isolated (`business_id` from JWT) ORM/ML services. Never generates
or executes raw SQL from user input.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.inventory import Product
from app.models.sales import Sale, SaleItem
from app.schemas.assistant import (
    AssistantAskResponse,
    AssistantMetricCard,
)
from app.services import finance_service, inventory_service, ml_service

DEFAULT_SUGGESTIONS: list[str] = [
    "Geçen ay en çok hangi ürünü sattım?",
    "Hangi ürünlerim uzun zamandır satılmıyor?",
    "Bu hafta hangi ürünlerin stoğu azalabilir?",
    "Gelir ve gider durumum nasıl?",
    "Satışlarım geçen aya göre nasıl değişti?",
]

INTENT_LABELS: dict[str, str] = {
    "top_selling_product": "En Çok Satan Ürünler",
    "stagnant_products": "Hareketsiz / Satılmayan Ürünler",
    "low_stock_forecast": "Stok Azalma & Sipariş Tahmini",
    "finance_status": "Gelir, Gider & Kârlılık Durumu",
    "sales_comparison": "Dönemsel Satış Karşılaştırması",
    "sales_forecast": "Gelecek Satış Tahmini",
    "customer_risk": "Müşteri Kayıp (Churn) Riski",
    "unknown": "Anlaşılamayan Soru",
}

_INTENT_TRAINING_SAMPLES: dict[str, list[str]] = {
    "top_selling_product": [
        "geçen ay en çok hangi ürünü sattım",
        "en çok satan ürün hangisi",
        "en çok sattığım ürünler neler",
        "bu hafta en çok ne sattım",
        "en popüler ürünüm hangisi",
        "en fazla ciro getiren ürün",
        "en çok satılan ürünler listesi",
        "hangi üründen daha çok sattım",
    ],
    "stagnant_products": [
        "hangi ürünlerim uzun zamandır satılmıyor",
        "uzun süredir satılmayan ürünler",
        "hiç satılmayan ürünler hangileri",
        "elimde kalan durgun ürünler neler",
        "hareketsiz stoklarım hangileri",
        "son zamanlarda satılmayan ürünler",
        "satışı durmuş ürünler",
    ],
    "low_stock_forecast": [
        "bu hafta hangi ürünlerin stoğu azalabilir",
        "stoğu azalan ürünler hangileri",
        "stoğu bitecek ürünler neler",
        "kritik stok seviyesindeki ürünler",
        "hangi ürünlerden sipariş vermeliyim",
        "stok tahmini ve sipariş önerisi",
        "yakında tükenecek ürünler",
    ],
    "finance_status": [
        "gelir ve gider durumum nasıl",
        "gelir gider özeti",
        "kar zarar durumum nedir",
        "bu ay ne kadar kazandım",
        "finansal durumum nasıl",
        "toplam gelir ve giderlerim",
        "net karım ne kadar",
        "nakit akışı durumum",
    ],
    "sales_comparison": [
        "satışlarım geçen aya göre nasıl değişti",
        "cirom geçen aya göre nasıl",
        "geçen haftaya göre satışlarım arttı mı",
        "satış karşılaştırması",
        "satışlarım yükseldi mi düştü mü",
        "dönemsel satış değişimi nasıl",
        "geçen ayla bu ayın satış farkı",
    ],
    "sales_forecast": [
        "önümüzdeki hafta satışlar nasıl olur",
        "gelecek hafta ciro tahmini",
        "yarın ne kadar satış yaparım",
        "aylık satış tahminim nedir",
    ],
    "customer_risk": [
        "riskli müşterilerim kimler",
        "kayıp riski yüksek müşteriler",
        "uzun süredir gelmeyen müşteriler",
        "müşteri segmentleri nasıl",
    ],
}

_INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "top_selling_product": (
        "en cok",
        "en fazla",
        "populer",
        "hangi urunu sattim",
        "en cok satan",
        "top",
    ),
    "stagnant_products": (
        "satilmiyor",
        "satilmayan",
        "uzun zamandir",
        "uzun suredir",
        "hareketsiz",
        "durgun",
        "elinde kalan",
    ),
    "low_stock_forecast": (
        "stogu azal",
        "stok azal",
        "bitecek",
        "tukenecek",
        "kritik stok",
        "siparis ver",
        "stok tahmin",
    ),
    "finance_status": (
        "gelir",
        "gider",
        "kar zarar",
        "net kar",
        "finansal",
        "kazandim",
        "nakit akis",
    ),
    "sales_comparison": (
        "nasil degisti",
        "gore nasil",
        "karsilastir",
        "artti mi",
        "dustu mu",
        "satislarim gecen",
        "cirom gecen",
    ),
    "sales_forecast": (
        "satis tahmin",
        "onumuzdeki hafta",
        "gelecek hafta",
        "yarin ne kadar",
    ),
    "customer_risk": (
        "riskli musteri",
        "kayip riski",
        "churn",
        "musteri segment",
    ),
}

_ASCII_TR_MAP = str.maketrans(
    {
        "ç": "c",
        "ğ": "g",
        "ı": "i",
        "İ": "i",
        "ö": "o",
        "ş": "s",
        "ü": "u",
        "Ç": "c",
        "Ğ": "g",
        "Ö": "o",
        "Ş": "s",
        "Ü": "u",
    }
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_tr(text: str) -> str:
    """Normalize Turkish text to lowercase ASCII-folded tokens for robust matching."""
    lowered = text.replace("İ", "i").replace("I", "ı").lower()
    folded = lowered.translate(_ASCII_TR_MAP)
    cleaned = re.sub(r"[^a-z0-9\s]", " ", folded)
    return re.sub(r"\s+", " ", cleaned).strip()


def _format_tr_currency(amount: float) -> str:
    """Format a float as Turkish Lira string, e.g. '1.250,50 ₺'."""
    formatted = f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{formatted} ₺"


def _format_tr_pct(pct: float | None) -> str:
    if pct is None:
        return "Veri yok"
    sign = "+" if pct > 0 else ""
    return f"{sign}{pct:.1f}%"


class _IntentClassifier:
    """TF-IDF character + word n-gram intent classifier for Turkish business queries."""

    def __init__(self) -> None:
        self._intents: list[str] = []
        corpus: list[str] = []
        for intent, samples in _INTENT_TRAINING_SAMPLES.items():
            for sample in samples:
                self._intents.append(intent)
                corpus.append(_normalize_tr(sample))

        self._word_vectorizer = TfidfVectorizer(ngram_range=(1, 2))
        self._char_vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
        self._word_matrix = self._word_vectorizer.fit_transform(corpus)
        self._char_matrix = self._char_vectorizer.fit_transform(corpus)

    def predict(self, question: str) -> tuple[str, float]:
        norm_q = _normalize_tr(question)
        if len(norm_q) < 3:
            return "unknown", 0.0

        q_word = self._word_vectorizer.transform([norm_q])
        q_char = self._char_vectorizer.transform([norm_q])

        word_sims = cosine_similarity(q_word, self._word_matrix)[0]
        char_sims = cosine_similarity(q_char, self._char_matrix)[0]
        combined = 0.55 * word_sims + 0.45 * char_sims

        intent_scores: dict[str, float] = {}
        for idx, intent in enumerate(self._intents):
            score = float(combined[idx])
            if score > intent_scores.get(intent, 0.0):
                intent_scores[intent] = score

        # Apply small deterministic boost when explicit domain phrases appear
        for intent, keywords in _INTENT_KEYWORDS.items():
            hits = sum(1 for kw in keywords if kw in norm_q)
            if hits > 0:
                intent_scores[intent] = min(
                    1.0, intent_scores.get(intent, 0.0) + 0.15 * min(hits, 2)
                )

        best_intent = max(intent_scores, key=lambda k: intent_scores[k])
        best_score = round(float(intent_scores[best_intent]), 3)

        domain_anchors = (
            "sat",
            "ciro",
            "urun",
            "stok",
            "gelir",
            "gider",
            "kar",
            "zarar",
            "finans",
            "musteri",
            "siparis",
            "nakit",
            "kazan",
            "segment",
            "churn",
            "tahmin",
            "maliyet",
            "fiyat",
        )
        has_domain_anchor = any(anchor in norm_q for anchor in domain_anchors)

        if best_score < 0.28 or (not has_domain_anchor and best_score < 0.55):
            return "unknown", best_score
        return best_intent, best_score


_CLASSIFIER = _IntentClassifier()


def _extract_parameters(
    db: Session,
    business_id: int,
    question: str,
) -> dict[str, Any]:
    """Extract time period, day window, and optional product mention from question."""
    norm_q = _normalize_tr(question)
    params: dict[str, Any] = {
        "period": "monthly",
        "period_key": "last_30_days",
        "period_label": "Son 30 Gün",
        "days": 30,
        "product_id": None,
        "product_name": None,
    }

    match_days = re.search(r"son\s+(\d+)\s+gun", norm_q)
    if match_days:
        days_val = max(1, min(365, int(match_days.group(1))))
        params["days"] = days_val
        params["period_key"] = "custom_days"
        params["period_label"] = f"Son {days_val} Gün"
        params["period"] = "daily" if days_val <= 1 else ("weekly" if days_val <= 7 else "monthly")
    elif "dun" in norm_q:
        params["period"] = "daily"
        params["period_key"] = "yesterday"
        params["period_label"] = "Dün"
        params["days"] = 1
    elif "bugun" in norm_q:
        params["period"] = "daily"
        params["period_key"] = "today"
        params["period_label"] = "Bugün"
        params["days"] = 1
    elif "gecen hafta" in norm_q:
        params["period"] = "weekly"
        params["period_key"] = "last_week"
        params["period_label"] = "Geçen Hafta"
        params["days"] = 7
    elif "bu hafta" in norm_q:
        params["period"] = "weekly"
        params["period_key"] = "this_week"
        params["period_label"] = "Bu Hafta (Son 7 Gün)"
        params["days"] = 7
    elif "gecen ay" in norm_q:
        params["period"] = "monthly"
        params["period_key"] = "last_month"
        params["period_label"] = "Geçen Ay"
        params["days"] = 30
    elif "bu ay" in norm_q:
        params["period"] = "monthly"
        params["period_key"] = "this_month"
        params["period_label"] = "Bu Ay"
        params["days"] = 30

    # Match active product name belonging strictly to this business
    products = (
        db.query(Product.id, Product.name)
        .filter(Product.business_id == business_id, Product.is_active.is_(True))
        .all()
    )
    matched_product: tuple[int, str] | None = None
    best_len = 0
    for pid, pname in products:
        norm_name = _normalize_tr(pname)
        if len(norm_name) >= 3 and norm_name in norm_q and len(norm_name) > best_len:
            matched_product = (pid, pname)
            best_len = len(norm_name)

    if matched_product:
        params["product_id"] = matched_product[0]
        params["product_name"] = matched_product[1]

    return params


def _date_bounds_for_key(period_key: str, days: int, now: datetime) -> tuple[datetime, datetime]:
    """Resolve UTC start/end timestamps for extracted period keys."""
    if period_key == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return start, now
    if period_key == "yesterday":
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return today_start - timedelta(days=1), today_start
    if period_key == "last_week":
        return now - timedelta(days=14), now - timedelta(days=7)
    if period_key == "this_week":
        return now - timedelta(days=7), now
    if period_key == "last_month":
        this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        prev_month_end = this_month_start
        prev_month_last_day = this_month_start - timedelta(days=1)
        prev_month_start = prev_month_last_day.replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        )
        return prev_month_start, prev_month_end
    if period_key == "this_month":
        return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0), now
    return now - timedelta(days=days), now


def _handle_top_selling_product(
    db: Session,
    business_id: int,
    params: dict[str, Any],
) -> tuple[str, list[AssistantMetricCard], dict[str, Any]]:
    now = _utcnow()
    period_key = params["period_key"]
    start, end = _date_bounds_for_key(period_key, params["days"], now)
    used_label = params["period_label"]

    def _query_top(q_start: datetime, q_end: datetime):
        return (
            db.query(
                Product.id,
                Product.name,
                Product.unit,
                Product.stock_quantity,
                func.coalesce(func.sum(SaleItem.quantity), 0).label("total_qty"),
                func.coalesce(func.sum(SaleItem.line_total), 0).label("total_revenue"),
            )
            .join(SaleItem, SaleItem.product_id == Product.id)
            .join(Sale, Sale.id == SaleItem.sale_id)
            .filter(
                Product.business_id == business_id,
                SaleItem.business_id == business_id,
                Sale.business_id == business_id,
                Sale.sale_date >= q_start,
                Sale.sale_date <= q_end,
            )
            .group_by(Product.id, Product.name, Product.unit, Product.stock_quantity)
            .order_by(func.sum(SaleItem.quantity).desc(), func.sum(SaleItem.line_total).desc())
            .limit(5)
            .all()
        )

    rows = _query_top(start, end)
    # If user asked for previous calendar month/week and no data exists yet, check recent 30 days
    if not rows and period_key in {"last_month", "last_week"}:
        fallback_days = 30 if period_key == "last_month" else 7
        rows = _query_top(now - timedelta(days=fallback_days), now)
        if rows:
            used_label = f"{params['period_label']} (Son {fallback_days} Gün)"

    if not rows:
        return (
            f"{used_label} döneminde işletmenize ait satış kaydı bulunamadı. "
            "Hızlı Satış ekranından satış eklediğinizde en çok satan ürünlerinizi burada görebilirsiniz.",
            [],
            {"period_label": used_label, "items": []},
        )

    items = [
        {
            "product_id": int(r.id),
            "product_name": r.name,
            "unit": r.unit,
            "current_stock": int(r.stock_quantity),
            "total_quantity": int(r.total_qty),
            "total_revenue": round(float(r.total_revenue), 2),
        }
        for r in rows
    ]
    leader = items[0]
    others = ", ".join(
        f"{it['product_name']} ({it['total_quantity']} {it['unit']})" for it in items[1:3]
    )
    answer = (
        f"{used_label} döneminde en çok sattığınız ürün **{leader['product_name']}** oldu. "
        f"Toplam **{leader['total_quantity']} {leader['unit']}** satılarak "
        f"**{_format_tr_currency(leader['total_revenue'])}** ciro elde edildi."
    )
    if others:
        answer += f" Onu sırasıyla {others} takip etti."

    highlights = [
        AssistantMetricCard(label="Lider Ürün", value=leader["product_name"], tone="accent"),
        AssistantMetricCard(
            label="Satış Adedi",
            value=f"{leader['total_quantity']} {leader['unit']}",
            tone="success",
        ),
        AssistantMetricCard(
            label="Ürün Cirosu",
            value=_format_tr_currency(leader["total_revenue"]),
            tone="success",
        ),
        AssistantMetricCard(
            label="Mevcut Stok",
            value=f"{leader['current_stock']} {leader['unit']}",
            tone="warning" if leader["current_stock"] <= 5 else "neutral",
        ),
    ]
    return answer, highlights, {"period_label": used_label, "items": items}


def _handle_stagnant_products(
    db: Session,
    business_id: int,
    params: dict[str, Any],
) -> tuple[str, list[AssistantMetricCard], dict[str, Any]]:
    days = max(7, min(365, int(params.get("days") or 30)))
    items, total = inventory_service.list_inactive_products(
        db=db,
        business_id=business_id,
        days=days,
        limit=5,
        offset=0,
    )

    if total == 0:
        return (
            f"Harika! Son {days} gün içinde stoğu olup da hiç satılmayan hareketsiz ürününüz bulunmuyor.",
            [AssistantMetricCard(label="Hareketsiz Ürün", value="0 Ürün", tone="success")],
            {"days": days, "total": 0, "items": []},
        )

    names_preview = ", ".join(
        f"{item.name} ({item.stock_quantity} {item.unit})" for item in items[:3]
    )
    total_tied_value = round(sum(float(it.sale_price) * it.stock_quantity for it in items), 2)
    answer = (
        f"Son {days} gündür satışı gerçekleşmeyen **{total} adet** stoklu ürününüz bulunuyor. "
        f"Öne çıkanlar: {names_preview}. Bu ürünler için kampanya veya indirim düşünebilirsiniz."
    )
    highlights = [
        AssistantMetricCard(label="Hareketsiz Ürün", value=f"{total} Ürün", tone="warning"),
        AssistantMetricCard(label="İnceleme Süresi", value=f"Son {days} Gün", tone="neutral"),
        AssistantMetricCard(
            label="İlk 5 Stok Değeri",
            value=_format_tr_currency(total_tied_value),
            tone="accent",
        ),
    ]
    serialized = [
        {
            "product_id": it.id,
            "product_name": it.name,
            "stock_quantity": it.stock_quantity,
            "unit": it.unit,
            "days_without_sale": it.days_without_sale,
        }
        for it in items
    ]
    return answer, highlights, {"days": days, "total": total, "items": serialized}


def _handle_low_stock_forecast(
    db: Session,
    business_id: int,
    params: dict[str, Any],
) -> tuple[str, list[AssistantMetricCard], dict[str, Any]]:
    reorder = ml_service.get_reorder_suggestions(
        db=db,
        business_id=business_id,
        lookback_days=30,
        target_coverage_days=14,
    )
    at_risk = [
        item
        for item in reorder.items
        if item.urgency in {"critical", "warning"}
        or (item.days_until_stockout is not None and item.days_until_stockout <= 7.0)
    ]

    if not at_risk:
        return (
            "Faz 6 stok tahmin analizine göre bu hafta stoğu kritik seviyeye düşmesi beklenen bir ürün bulunmuyor.",
            [
                AssistantMetricCard(label="Kritik Ürün", value="0 Ürün", tone="success"),
                AssistantMetricCard(
                    label="İncelenen Ürün", value=f"{reorder.total_products} Ürün", tone="neutral"
                ),
            ],
            {"critical_count": 0, "warning_count": 0, "items": []},
        )

    top_items = at_risk[:5]
    summary_parts = []
    for item in top_items[:3]:
        eta = (
            f"~{item.days_until_stockout:.1f} gün"
            if item.days_until_stockout is not None
            else "kritik seviye"
        )
        summary_parts.append(
            f"{item.product_name} (stok: {item.current_stock} {item.unit}, {eta}, öneri: +{item.recommended_order_quantity})"
        )

    answer = (
        f"Stok tahmin servisine göre **{reorder.critical_count} kritik** ve **{reorder.warning_count} uyarı** "
        f"seviyesinde ürün tespit edildi. Öncelikli ürünler: {'; '.join(summary_parts)}."
    )
    highlights = [
        AssistantMetricCard(
            label="Kritik Ürün", value=f"{reorder.critical_count} Ürün", tone="danger"
        ),
        AssistantMetricCard(
            label="Uyarı Seviyesi", value=f"{reorder.warning_count} Ürün", tone="warning"
        ),
        AssistantMetricCard(
            label="En Acil Ürün", value=top_items[0].product_name, tone="accent"
        ),
    ]
    serialized = [
        {
            "product_id": it.product_id,
            "product_name": it.product_name,
            "current_stock": it.current_stock,
            "days_until_stockout": it.days_until_stockout,
            "recommended_order_quantity": it.recommended_order_quantity,
            "urgency": it.urgency,
        }
        for it in top_items
    ]
    return (
        answer,
        highlights,
        {
            "critical_count": reorder.critical_count,
            "warning_count": reorder.warning_count,
            "items": serialized,
        },
    )


def _handle_finance_status(
    db: Session,
    business_id: int,
    params: dict[str, Any],
) -> tuple[str, list[AssistantMetricCard], dict[str, Any]]:
    period: Literal["daily", "weekly", "monthly"] = params["period"]
    summary = finance_service.get_finance_summary(
        db=db,
        business_id=business_id,
        period=period,
    )
    ps = summary.period_summary
    status_text = (
        "kârdasınız"
        if ps.status == "profit"
        else ("zarardasınız" if ps.status == "loss" else "başa baş durumdasınız")
    )
    answer = (
        f"**{ps.period_label}** finansal özetinize göre toplam geliriniz **{_format_tr_currency(ps.revenue)}**, "
        f"toplam gideriniz **{_format_tr_currency(ps.expenses)}** ve net kârınız "
        f"**{_format_tr_currency(ps.net_profit)}** ({status_text})."
    )
    if summary.category_breakdown:
        top_cat = summary.category_breakdown[0]
        answer += (
            f" En büyük gider kaleminiz **{top_cat.category_label}** "
            f"({_format_tr_currency(top_cat.total_amount)}, %{top_cat.percentage:.1f})."
        )
    if summary.anomalies:
        answer += f" Ayrıca {len(summary.anomalies)} adet olağandışı gider uyarısı tespit edildi."

    profit_tone: Literal["success", "danger", "neutral"] = (
        "success" if ps.net_profit > 0 else ("danger" if ps.net_profit < 0 else "neutral")
    )
    highlights = [
        AssistantMetricCard(
            label="Toplam Gelir", value=_format_tr_currency(ps.revenue), tone="success"
        ),
        AssistantMetricCard(
            label="Toplam Gider", value=_format_tr_currency(ps.expenses), tone="warning"
        ),
        AssistantMetricCard(
            label="Net Kâr", value=_format_tr_currency(ps.net_profit), tone=profit_tone
        ),
    ]
    return (
        answer,
        highlights,
        {
            "period": ps.period,
            "period_label": ps.period_label,
            "revenue": ps.revenue,
            "expenses": ps.expenses,
            "net_profit": ps.net_profit,
            "status": ps.status,
            "anomaly_count": len(summary.anomalies),
        },
    )


def _handle_sales_comparison(
    db: Session,
    business_id: int,
    params: dict[str, Any],
) -> tuple[str, list[AssistantMetricCard], dict[str, Any]]:
    period: Literal["daily", "weekly", "monthly"] = params["period"]
    summary = finance_service.get_finance_summary(
        db=db,
        business_id=business_id,
        period=period,
    )
    ps = summary.period_summary
    pct = ps.revenue_change_pct

    if pct is None and ps.revenue > 0:
        change_desc = "önceki dönemde satış kaydı olmadığı için artış yönünde görünüyor"
        tone: Literal["success", "danger", "neutral"] = "success"
    elif pct is None:
        change_desc = "karşılaştırma için yeterli satış verisi bulunmuyor"
        tone = "neutral"
    elif pct > 0:
        change_desc = f"önceki döneme göre **%{pct:.1f} arttı**"
        tone = "success"
    elif pct < 0:
        change_desc = f"önceki döneme göre **%{abs(pct):.1f} azaldı**"
        tone = "danger"
    else:
        change_desc = "önceki dönemle aynı seviyede kaldı"
        tone = "neutral"

    answer = (
        f"**{ps.period_label}** cironuz **{_format_tr_currency(ps.revenue)}** olarak gerçekleşti "
        f"(önceki dönem: **{_format_tr_currency(ps.previous_revenue)}**). "
        f"Satışlarınız {change_desc}."
    )
    highlights = [
        AssistantMetricCard(
            label="Mevcut Dönem", value=_format_tr_currency(ps.revenue), tone="accent"
        ),
        AssistantMetricCard(
            label="Önceki Dönem", value=_format_tr_currency(ps.previous_revenue), tone="neutral"
        ),
        AssistantMetricCard(label="Değişim", value=_format_tr_pct(pct), tone=tone),
    ]
    return (
        answer,
        highlights,
        {
            "period": ps.period,
            "period_label": ps.period_label,
            "revenue": ps.revenue,
            "previous_revenue": ps.previous_revenue,
            "revenue_change_pct": pct,
        },
    )


def _handle_sales_forecast(
    db: Session,
    business_id: int,
) -> tuple[str, list[AssistantMetricCard], dict[str, Any]]:
    forecast = ml_service.get_sales_forecast(db=db, business_id=business_id, retrain=False)
    answer = (
        f"Makine öğrenmesi tahmin modeline göre günlük ortalama **{_format_tr_currency(forecast.daily_forecast)}**, "
        f"önümüzdeki 7 gün için **{_format_tr_currency(forecast.weekly_forecast)}** ve 30 gün için "
        f"**{_format_tr_currency(forecast.monthly_forecast)}** ciro bekleniyor. "
        f"Trend: {forecast.trend_summary}"
    )
    highlights = [
        AssistantMetricCard(
            label="Günlük Tahmin", value=_format_tr_currency(forecast.daily_forecast), tone="accent"
        ),
        AssistantMetricCard(
            label="Haftalık Tahmin", value=_format_tr_currency(forecast.weekly_forecast), tone="success"
        ),
        AssistantMetricCard(
            label="Aylık Tahmin", value=_format_tr_currency(forecast.monthly_forecast), tone="neutral"
        ),
    ]
    return (
        answer,
        highlights,
        {
            "daily_forecast": forecast.daily_forecast,
            "weekly_forecast": forecast.weekly_forecast,
            "monthly_forecast": forecast.monthly_forecast,
            "trend_direction": forecast.trend_direction,
        },
    )


def _handle_customer_risk(
    db: Session,
    business_id: int,
) -> tuple[str, list[AssistantMetricCard], dict[str, Any]]:
    churn = ml_service.get_churn_risk(db=db, business_id=business_id, retrain=False)
    high_risk = [c for c in churn.customers if c.risk_level == "high"]
    if not high_risk:
        return (
            "Şu anda yüksek kayıp (churn) riski taşıyan müşteriniz görünmüyor.",
            [AssistantMetricCard(label="Yüksek Riskli", value="0 Müşteri", tone="success")],
            {"high_risk_count": 0, "items": []},
        )

    names = ", ".join(c.full_name for c in high_risk[:3])
    answer = (
        f"Toplam **{churn.high_risk_count} yüksek riskli** müşteriniz bulunuyor. "
        f"Öne çıkan müşteriler: {names}. Müşteri Analizi ekranından kampanya önerilerini inceleyebilirsiniz."
    )
    highlights = [
        AssistantMetricCard(
            label="Yüksek Riskli", value=f"{churn.high_risk_count} Müşteri", tone="danger"
        ),
        AssistantMetricCard(
            label="Orta Riskli", value=f"{churn.medium_risk_count} Müşteri", tone="warning"
        ),
    ]
    return (
        answer,
        highlights,
        {"high_risk_count": churn.high_risk_count, "medium_risk_count": churn.medium_risk_count},
    )


def ask_assistant(
    db: Session,
    business_id: int,
    question: str,
) -> AssistantAskResponse:
    """Process a natural language Turkish question strictly within `business_id`."""
    cleaned_question = question.strip()
    now = _utcnow()

    if not cleaned_question:
        return AssistantAskResponse(
            business_id=business_id,
            question=question,
            intent="unknown",
            intent_label=INTENT_LABELS["unknown"],
            confidence=0.0,
            is_fallback=True,
            answer=(
                "Lütfen işletmenizle ilgili bir soru yazın. Aşağıdaki örnek sorulardan birini "
                "seçerek hemen başlayabilirsiniz."
            ),
            highlights=[],
            data={},
            suggestions=DEFAULT_SUGGESTIONS,
            extracted_params={},
            answered_at=now,
        )

    intent, confidence = _CLASSIFIER.predict(cleaned_question)
    params = _extract_parameters(db=db, business_id=business_id, question=cleaned_question)

    if intent == "top_selling_product":
        answer, highlights, data = _handle_top_selling_product(db, business_id, params)
        is_fallback = False
        suggestions: list[str] = []
    elif intent == "stagnant_products":
        answer, highlights, data = _handle_stagnant_products(db, business_id, params)
        is_fallback = False
        suggestions = []
    elif intent == "low_stock_forecast":
        answer, highlights, data = _handle_low_stock_forecast(db, business_id, params)
        is_fallback = False
        suggestions = []
    elif intent == "finance_status":
        answer, highlights, data = _handle_finance_status(db, business_id, params)
        is_fallback = False
        suggestions = []
    elif intent == "sales_comparison":
        answer, highlights, data = _handle_sales_comparison(db, business_id, params)
        is_fallback = False
        suggestions = []
    elif intent == "sales_forecast":
        answer, highlights, data = _handle_sales_forecast(db, business_id)
        is_fallback = False
        suggestions = []
    elif intent == "customer_risk":
        answer, highlights, data = _handle_customer_risk(db, business_id)
        is_fallback = False
        suggestions = []
    else:
        is_fallback = True
        answer = (
            "Sorunuzu tam olarak anlayamadım, ancak işletme verileriniz üzerinden satış, stok, "
            "finans ve müşteri analizleri hakkında yardımcı olabilirim. "
            "Aşağıdaki örnek sorulardan birini deneyebilirsiniz:"
        )
        highlights = []
        data = {}
        suggestions = DEFAULT_SUGGESTIONS

    return AssistantAskResponse(
        business_id=business_id,
        question=cleaned_question,
        intent=intent,
        intent_label=INTENT_LABELS.get(intent, INTENT_LABELS["unknown"]),
        confidence=confidence,
        is_fallback=is_fallback,
        answer=answer,
        highlights=highlights,
        data=data,
        suggestions=suggestions,
        extracted_params=params,
        answered_at=now,
    )
