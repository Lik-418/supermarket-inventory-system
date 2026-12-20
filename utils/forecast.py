"""
销量预测模块（规则法，可在页面中完整说明算法逻辑）。

算法：近期历史平均销量 + 趋势修正
1. 取自今天起往前 window_days 天内、状态为“正常”的销售明细，按商品汇总销量；
2. 基础日均销量 = 窗口期总销量 / window_days；
3. 将窗口期对半切分，近半段日均记为 A，远半段日均记为 B；
4. 趋势系数 = clip(1 + (A - B) / max(B, 1) * 0.5, 0.7, 1.3)；
5. 预测需求量 = 基础日均销量 × 预测天数 × 趋势系数，结果向上取整。

该方法是无需机器学习依赖的“可解释规则预测”，适合课程演示与补货决策。
"""

from __future__ import annotations

import math
from datetime import date, timedelta

from utils.database import query


def _window_bounds(window_days: int) -> tuple[str, str]:
    today = date.today()
    return (
        (today - timedelta(days=window_days - 1)).isoformat(),
        today.isoformat(),
    )


def predict_demand(
    product_id: str,
    horizon_days: int = 7,
    window_days: int = 30,
) -> dict:
    """预测单个商品未来 horizon_days 天的需求量。"""
    start, end = _window_bounds(window_days)
    rows = query(
        "SELECT so.sale_date, si.quantity FROM sales_items si "
        "JOIN sales_orders so ON si.order_id=so.order_id "
        "WHERE si.product_id=? AND so.status='正常' AND so.sale_date BETWEEN ? AND ?",
        (product_id, start, end),
    )
    total = sum(int(r["quantity"]) for r in rows)
    base_daily = total / window_days if window_days > 0 else 0.0

    mid = date.today() - timedelta(days=window_days // 2)
    mid_str = mid.isoformat()
    recent = sum(int(r["quantity"]) for r in rows if r["sale_date"] >= mid_str)
    older = total - recent
    half = max(1, window_days // 2)
    a = recent / half
    b = older / half
    factor = 1 + (a - b) / max(b, 1.0) * 0.5
    factor = max(0.7, min(1.3, factor))

    if total == 0:
        trend = "无销量"
    elif factor > 1.05:
        trend = "上升"
    elif factor < 0.95:
        trend = "下降"
    else:
        trend = "平稳"

    predicted = math.ceil(base_daily * horizon_days * factor)
    return {
        "product_id": product_id,
        "window_days": window_days,
        "history_total": total,
        "base_daily": round(base_daily, 2),
        "trend": trend,
        "trend_factor": round(factor, 3),
        "horizon_days": horizon_days,
        "predicted_qty": predicted,
    }


def predict_all(horizon_days: int = 7, window_days: int = 30) -> list[dict]:
    """批量预测全部在售商品。"""
    products = query(
        "SELECT product_id,name,category,stock,safety_stock,status FROM products ORDER BY product_id"
    )
    result = []
    for p in products:
        pred = predict_demand(p["product_id"], horizon_days, window_days)
        merged = dict(p)
        merged.update(pred)
        result.append(merged)
    return result
