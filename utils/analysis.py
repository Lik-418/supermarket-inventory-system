"""
统计分析模块：为看板、销售分析、利润分析、经营报告提供统一的数据聚合接口。

所有统计均返回 list[dict]，由页面层转换为 DataFrame 并交给 Plotly 绘图。
筛选条件统一通过参数化 SQL 传递，避免字符串拼接。
"""

from __future__ import annotations

from datetime import date, timedelta

from utils.database import query

SALES_FROM = """
    FROM sales_items si
    JOIN sales_orders so ON si.order_id = so.order_id
    JOIN products p ON si.product_id = p.product_id
    LEFT JOIN suppliers s ON p.supplier_id = s.supplier_id
"""


def sales_filter(
    date_from: str | None = None,
    date_to: str | None = None,
    category: str = "全部",
    supplier_id: str = "全部",
    store: str = "全部",
) -> tuple[str, list]:
    """生成统一的销售筛选 WHERE 片段与参数。退货订单不计入统计。"""
    conditions = ["so.status='正常'"]
    params: list = []
    if date_from:
        conditions.append("so.sale_date >= ?")
        params.append(date_from)
    if date_to:
        conditions.append("so.sale_date <= ?")
        params.append(date_to)
    if category and category != "全部":
        conditions.append("p.category = ?")
        params.append(category)
    if supplier_id and supplier_id != "全部":
        conditions.append("p.supplier_id = ?")
        params.append(supplier_id)
    if store and store != "全部":
        conditions.append("so.store = ?")
        params.append(store)
    return " AND ".join(conditions), params


def get_dashboard_metrics(
    date_from: str | None = None,
    date_to: str | None = None,
    category: str = "全部",
    supplier_id: str = "全部",
    store: str = "全部",
) -> dict:
    """经营看板核心指标。"""
    where, params = sales_filter(date_from, date_to, category, supplier_id, store)
    sales = query(
        f"SELECT COALESCE(SUM(si.subtotal),0) AS sales_amount, "
        f"COALESCE(SUM(si.quantity),0) AS sales_qty, "
        f"COALESCE(SUM(si.quantity*si.cost_price),0) AS cost_amount, "
        f"COALESCE(SUM(si.profit),0) AS profit, "
        f"COUNT(DISTINCT so.order_id) AS order_count {SALES_FROM} WHERE {where}",
        params,
    )[0]
    today = date.today().isoformat()
    month = date.today().strftime("%Y-%m")
    today_sale = query(
        f"SELECT COALESCE(SUM(si.subtotal),0) AS v {SALES_FROM} "
        "WHERE so.status='正常' AND so.sale_date=?", (today,)
    )[0]["v"]
    month_sale = query(
        f"SELECT COALESCE(SUM(si.subtotal),0) AS v {SALES_FROM} "
        "WHERE so.status='正常' AND SUBSTR(so.sale_date,1,7)=?", (month,)
    )[0]["v"]
    month_profit = query(
        f"SELECT COALESCE(SUM(si.profit),0) AS v {SALES_FROM} "
        "WHERE so.status='正常' AND SUBSTR(so.sale_date,1,7)=?", (month,)
    )[0]["v"]
    lows = query(
        "SELECT COUNT(*) AS n FROM products WHERE stock < safety_stock AND status='在售'"
    )[0]["n"]
    slow_start = (date.today() - timedelta(days=30)).isoformat()
    slow = query(
        "SELECT COUNT(*) AS n FROM products p WHERE p.status='在售' AND p.stock>0 "
        "AND NOT EXISTS (SELECT 1 FROM sales_items si JOIN sales_orders so ON si.order_id=so.order_id "
        "WHERE si.product_id=p.product_id AND so.status='正常' AND so.sale_date>=?)", (slow_start,)
    )[0]["n"]
    inventory_value = query(
        "SELECT COALESCE(SUM(stock*purchase_price),0) AS v FROM products"
    )[0]["v"]
    return {
        "product_count": query("SELECT COUNT(*) AS n FROM products")[0]["n"],
        "inventory_value": round(float(inventory_value), 2),
        "today_sales": round(float(today_sale), 2),
        "month_sales": round(float(month_sale), 2),
        "month_profit": round(float(month_profit), 2),
        "period_sales": round(float(sales["sales_amount"]), 2),
        "period_profit": round(float(sales["profit"]), 2),
        "period_qty": int(sales["sales_qty"]),
        "order_count": int(sales["order_count"]),
        "low_stock_count": int(lows),
        "slow_moving_count": int(slow),
    }


def get_trend(
    freq: str = "日",
    date_from: str | None = None,
    date_to: str | None = None,
    category: str = "全部",
    supplier_id: str = "全部",
    store: str = "全部",
) -> list[dict]:
    """销售额 / 销量 / 利润趋势。freq: 日 或 月。"""
    where, params = sales_filter(date_from, date_to, category, supplier_id, store)
    expr = "SUBSTR(so.sale_date,1,7)" if freq == "月" else "so.sale_date"
    return query(
        f"SELECT {expr} AS period, "
        "COALESCE(SUM(si.subtotal),0) AS sales_amount, "
        "COALESCE(SUM(si.quantity),0) AS sales_qty, "
        "COALESCE(SUM(si.profit),0) AS profit "
        f"{SALES_FROM} WHERE {where} GROUP BY period ORDER BY period",
        params,
    )


def get_category_sales(**filters) -> list[dict]:
    where, params = sales_filter(
        filters.get("date_from"), filters.get("date_to"), "全部",
        filters.get("supplier_id", "全部"), filters.get("store", "全部"),
    )
    return query(
        "SELECT COALESCE(p.category,'未分类') AS category, "
        "SUM(si.subtotal) AS sales_amount, SUM(si.quantity) AS sales_qty, "
        "SUM(si.profit) AS profit "
        f"{SALES_FROM} WHERE {where} GROUP BY category ORDER BY sales_amount DESC", params
    )


def get_category_stock_value() -> list[dict]:
    return query(
        "SELECT COALESCE(category,'未分类') AS category, "
        "COALESCE(SUM(stock*purchase_price),0) AS value, COUNT(*) AS product_count "
        "FROM products GROUP BY category ORDER BY value DESC"
    )


def get_top_products(
    limit: int = 10,
    date_from: str | None = None,
    date_to: str | None = None,
    category: str = "全部",
    supplier_id: str = "全部",
    store: str = "全部",
) -> list[dict]:
    where, params = sales_filter(date_from, date_to, category, supplier_id, store)
    return query(
        "SELECT p.product_id, p.name, p.category, SUM(si.quantity) AS sales_qty, "
        "SUM(si.subtotal) AS sales_amount, SUM(si.profit) AS profit "
        f"{SALES_FROM} WHERE {where} "
        "GROUP BY p.product_id ORDER BY sales_qty DESC LIMIT ?", params + [limit]
    )


def get_slow_products(days: int = 30) -> list[dict]:
    start = (date.today() - timedelta(days=days)).isoformat()
    return query(
        "SELECT p.product_id, p.name, p.category, p.stock, p.purchase_price, p.sale_price, "
        "COALESCE(SUM(si.quantity),0) AS sold_qty "
        "FROM products p LEFT JOIN sales_items si ON p.product_id=si.product_id "
        "LEFT JOIN sales_orders so ON si.order_id=so.order_id AND so.status='正常' AND so.sale_date>=? "
        "WHERE p.status='在售' GROUP BY p.product_id HAVING sold_qty=0 "
        "ORDER BY p.stock DESC", (start,)
    )


def get_low_margin_products(
    date_from: str | None = None,
    date_to: str | None = None,
    category: str = "全部",
    supplier_id: str = "全部",
    store: str = "全部",
) -> list[dict]:
    where, params = sales_filter(date_from, date_to, category, supplier_id, store)
    rows = query(
        "SELECT p.product_id, p.name, p.category, SUM(si.subtotal) AS sales_amount, "
        "SUM(si.quantity*si.cost_price) AS cost_amount, SUM(si.profit) AS profit, "
        "SUM(si.quantity) AS sales_qty "
        f"{SALES_FROM} WHERE {where} GROUP BY p.product_id ORDER BY profit ASC", params
    )
    for row in rows:
        amount = float(row["sales_amount"] or 0)
        row["margin_rate"] = round(float(row["profit"] or 0) / amount, 4) if amount else 0.0
        row["profit_tag"] = "亏损" if row["profit"] < 0 else ("低毛利" if row["margin_rate"] < 0.15 else "正常")
    return rows


def get_payment_share(**filters) -> list[dict]:
    where, params = sales_filter(
        filters.get("date_from"), filters.get("date_to"), "全部",
        filters.get("supplier_id", "全部"), filters.get("store", "全部"),
    )
    return query(
        "SELECT so.payment_method AS payment, SUM(si.subtotal) AS sales_amount, "
        f"COUNT(DISTINCT so.order_id) AS order_count {SALES_FROM} WHERE {where} "
        "GROUP BY payment ORDER BY sales_amount DESC", params
    )


def get_supplier_purchase() -> list[dict]:
    return query(
        "SELECT COALESCE(s.name,po.supplier_id) AS supplier, SUM(po.total_amount) AS amount, "
        "COUNT(*) AS order_count FROM purchase_orders po "
        "LEFT JOIN suppliers s ON po.supplier_id=s.supplier_id "
        "GROUP BY po.supplier_id ORDER BY amount DESC"
    )


def get_profit_summary(
    date_from: str | None = None,
    date_to: str | None = None,
    category: str = "全部",
    supplier_id: str = "全部",
    store: str = "全部",
) -> dict:
    where, params = sales_filter(date_from, date_to, category, supplier_id, store)
    row = query(
        "SELECT COALESCE(SUM(si.subtotal),0) AS sales_amount, "
        "COALESCE(SUM(si.quantity*si.cost_price),0) AS cost_amount, "
        "COALESCE(SUM(si.profit),0) AS profit "
        f"{SALES_FROM} WHERE {where}", params
    )[0]
    # 折扣金额记录在 sales_orders 上，单独统计
    discount_row = query(
        "SELECT COALESCE(SUM(discount_amount),0) AS v FROM sales_orders so WHERE so.status='正常'"
    )[0]
    sales_amount = float(row["sales_amount"] or 0)
    return {
        "sales_amount": round(sales_amount, 2),
        "cost_amount": round(float(row["cost_amount"] or 0), 2),
        "profit": round(float(row["profit"] or 0), 2),
        "margin_rate": round(float(row["profit"] or 0) / sales_amount, 4) if sales_amount else 0.0,
        "discount_amount": round(float(discount_row["v"] or 0), 2),
    }


def get_abc_classification(
    date_from: str | None = None,
    date_to: str | None = None,
    category: str = "全部",
    supplier_id: str = "全部",
    store: str = "全部",
) -> list[dict]:
    """ABC 分类：累计销售额占比 ≤70% 为 A，≤90% 为 B，其余为 C。"""
    rows = get_top_products(10000, date_from, date_to, category, supplier_id, store)
    total = sum(float(r["sales_amount"] or 0) for r in rows)
    cumulative = 0.0
    for row in rows:
        share = float(row["sales_amount"] or 0) / total if total else 0
        cumulative += share
        row["share"] = round(share, 4)
        row["cumulative"] = round(cumulative, 4)
        row["abc"] = "A" if cumulative <= 0.7 else ("B" if cumulative <= 0.9 else "C")
    return rows


def get_store_sales(**filters) -> list[dict]:
    where, params = sales_filter(
        filters.get("date_from"), filters.get("date_to"), "全部",
        filters.get("supplier_id", "全部"), "全部",
    )
    return query(
        "SELECT so.store, SUM(si.subtotal) AS sales_amount, SUM(si.profit) AS profit, "
        f"COUNT(DISTINCT so.order_id) AS order_count {SALES_FROM} WHERE {where} "
        "GROUP BY so.store ORDER BY sales_amount DESC", params
    )


def get_price_history(limit: int = 100) -> list[dict]:
    return query(
        "SELECT ph.*, p.name AS product_name FROM price_history ph "
        "LEFT JOIN products p ON ph.product_id=p.product_id "
        "ORDER BY ph.change_time DESC LIMIT ?", (limit,)
    )


def get_operation_logs(limit: int = 100) -> list[dict]:
    return query("SELECT * FROM operation_logs ORDER BY op_time DESC, id DESC LIMIT ?", (limit,))
