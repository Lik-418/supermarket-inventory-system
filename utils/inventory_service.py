"""
库存服务：库存总览、预警识别、周转分析、补货建议与手工调整。
"""

from __future__ import annotations

import math
from datetime import date, timedelta

from utils.database import log_operation, now_str, query, query_one, transaction
from utils.forecast import predict_all
from utils.product_service import classify_stock_status


def get_inventory_overview() -> list[dict]:
    """返回带库存状态、库存价值、近期销量与可售天数的商品库存表。"""
    rows = query(
        "SELECT p.*, s.name AS supplier_name FROM products p "
        "LEFT JOIN suppliers s ON p.supplier_id=s.supplier_id ORDER BY p.product_id"
    )
    start = (date.today() - timedelta(days=29)).isoformat()
    sales = query(
        "SELECT si.product_id, SUM(si.quantity) AS qty FROM sales_items si "
        "JOIN sales_orders so ON si.order_id=so.order_id "
        "WHERE so.status='正常' AND so.sale_date>=? GROUP BY si.product_id", (start,)
    )
    sold_map = {r["product_id"]: int(r["qty"] or 0) for r in sales}
    for row in rows:
        stock = int(row["stock"] or 0)
        row["stock_status"] = classify_stock_status(row)
        row["inventory_value"] = round(stock * float(row["purchase_price"] or 0), 2)
        sold = sold_map.get(row["product_id"], 0)
        row["sold_30d"] = sold
        daily = sold / 30
        row["days_of_cover"] = round(stock / daily, 1) if daily > 0 else None
    return rows


def get_alerts(alert_type: str = "全部") -> list[dict]:
    """按预警类型筛选库存：低库存/高库存/临期/过期/库存异常。"""
    rows = get_inventory_overview()
    mapping = {
        "低库存": {"低库存"},
        "高库存": {"高库存"},
        "临期": {"临期"},
        "过期": {"过期"},
        "库存异常": {"库存异常"},
        "全部": {"低库存", "高库存", "临期", "过期", "库存异常"},
    }
    allowed = mapping.get(alert_type, set())
    return [r for r in rows if r["stock_status"] in allowed]


def get_replenishment_suggestions(
    horizon_days: int = 7,
    window_days: int = 30,
) -> list[dict]:
    """
    补货建议 = 预测周期销量 + 安全库存 - 当前库存。

    预测逻辑见 forecast.py：近 window_days 天历史日均销量 × 趋势系数。
    仅对在售商品生成建议，结果按缺口从大到小排序。
    """
    predictions = predict_all(horizon_days, window_days)
    result = []
    for pred in predictions:
        if pred["status"] != "在售":
            continue
        stock = int(pred["stock"] or 0)
        safety = int(pred["safety_stock"] or 0)
        need = pred["predicted_qty"] + safety - stock
        suggest = max(0, math.ceil(need))
        if suggest <= 0:
            continue
        if stock <= 0:
            urgency = "紧急"
        elif stock < safety:
            urgency = "高"
        elif stock < pred["predicted_qty"]:
            urgency = "中"
        else:
            urgency = "低"
        row = dict(pred)
        row["suggest_qty"] = suggest
        row["urgency"] = urgency
        row["estimate_cost"] = round(suggest * float(
            query_one("SELECT purchase_price FROM products WHERE product_id=?",
                      (pred["product_id"],))["purchase_price"] or 0
        ), 2)
        result.append(row)
    return sorted(result, key=lambda r: (-r["suggest_qty"], r["product_id"]))


def get_inventory_turnover(days: int = 90) -> list[dict]:
    """
    库存周转近似分析：
    周转次数 = 区间销售成本 / 平均库存；平均库存 ≈ 当前库存 + 区间销量/2。
    周转天数 = 区间天数 / 周转次数。
    """
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    rows = query(
        "SELECT p.product_id, p.name, p.category, p.stock, p.purchase_price, "
        "COALESCE(SUM(si.quantity),0) AS sold_qty, "
        "COALESCE(SUM(si.quantity*si.cost_price),0) AS cogs "
        "FROM products p LEFT JOIN sales_items si ON p.product_id=si.product_id "
        "LEFT JOIN sales_orders so ON si.order_id=so.order_id "
        "AND so.status='正常' AND so.sale_date>=? "
        "GROUP BY p.product_id ORDER BY p.product_id", (start,)
    )
    for row in rows:
        sold = int(row["sold_qty"] or 0)
        avg_stock = float(row["stock"] or 0) + sold / 2
        cogs = float(row["cogs"] or 0)
        turnover = cogs / avg_stock if avg_stock > 0 else 0.0
        row["avg_inventory"] = round(avg_stock, 1)
        row["cogs"] = round(cogs, 2)
        row["turnover_times"] = round(turnover, 2)
        row["turnover_days"] = round(days / turnover, 1) if turnover > 0 else None
    return rows


def adjust_stock(product_id: str, change_qty: int, operator: str, remark: str) -> tuple[bool, str]:
    """手工调整库存（管理员），写入库存流水。"""
    product = query_one("SELECT * FROM products WHERE product_id=?", (product_id,))
    if not product:
        return False, "商品不存在"
    try:
        change = int(change_qty)
    except (TypeError, ValueError):
        return False, "调整数量必须是整数"
    if change == 0:
        return False, "调整数量不能为 0"
    before = int(product["stock"])
    after = before + change
    if after < 0:
        return False, f"调整后库存为 {after}，不能出现负数库存"
    try:
        with transaction() as conn:
            conn.execute("UPDATE products SET stock=? WHERE product_id=?", (after, product_id))
            conn.execute(
                "INSERT INTO inventory_logs(product_id,change_type,change_quantity,before_stock,"
                "after_stock,related_order_id,operator,change_time,remark) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (product_id, "手工调整", change, before, after, "MANUAL", operator, now_str(), remark),
            )
        log_operation("库存管理", "手工调整库存", f"{product_id} {before}->{after}", operator)
        return True, f"库存已调整：{before} → {after}"
    except Exception as exc:  # noqa: BLE001
        return False, f"调整失败：{exc}"


def get_inventory_logs(
    product_id: str = "全部",
    change_type: str = "全部",
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 500,
) -> list[dict]:
    sql = (
        "SELECT l.*, p.name AS product_name FROM inventory_logs l "
        "LEFT JOIN products p ON l.product_id=p.product_id WHERE 1=1"
    )
    params: list = []
    if product_id and product_id != "全部":
        sql += " AND l.product_id=?"
        params.append(product_id)
    if change_type and change_type != "全部":
        sql += " AND l.change_type=?"
        params.append(change_type)
    if date_from:
        sql += " AND l.change_time>=?"
        params.append(date_from)
    if date_to:
        sql += " AND l.change_time<=?"
        params.append(date_to + " 23:59:59")
    sql += " ORDER BY l.change_time DESC, l.id DESC LIMIT ?"
    params.append(limit)
    return query(sql, params)
