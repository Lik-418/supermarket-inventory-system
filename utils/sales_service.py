"""
销售出库服务：多商品销售、库存校验、折扣计算、毛利核算、退货与查询导出。
"""

from __future__ import annotations

from utils.database import log_operation, now_str, query, query_one, transaction


def _next_order_id() -> str:
    row = query_one("SELECT MAX(CAST(SUBSTR(order_id,3) AS INTEGER)) AS n FROM sales_orders")
    return f"SO{int(row['n'] or 0) + 1:04d}"


def create_sales_order(
    sale_date: str,
    cashier: str,
    payment_method: str,
    discount_rate: float,
    remark: str,
    customer_id: str | None,
    items: list[dict],
    store: str = "总店",
) -> tuple[bool, str, str | None]:
    """
    创建销售单。discount_rate 为全局折扣率（1.0 表示不打折，0.9 表示九折）。
    items 中可带 discount 覆盖全局折扣率。
    """
    if not items:
        return False, "销售明细不能为空", None
    if customer_id and not query_one("SELECT 1 FROM customers WHERE customer_id=?", (customer_id,)):
        return False, "客户编号不存在", None
    try:
        global_discount = float(discount_rate)
    except (TypeError, ValueError):
        return False, "折扣率必须是数字", None
    if not 0 < global_discount <= 1:
        return False, "折扣率必须在 (0, 1] 范围内", None

    normalized = []
    for idx, item in enumerate(items, start=1):
        pid = str(item.get("product_id") or "").strip()
        product = query_one("SELECT * FROM products WHERE product_id=?", (pid,))
        if not product:
            return False, f"第 {idx} 行：商品 {pid} 不存在", None
        if product.get("status") == "停用":
            return False, f"第 {idx} 行：商品 {product['name']} 已停用，不能销售", None
        try:
            qty = int(float(item.get("quantity") or 0))
            unit_price = float(item.get("unit_price") or product["sale_price"])
            discount = float(item.get("discount", global_discount))
        except (TypeError, ValueError):
            return False, f"第 {idx} 行：数量、售价或折扣不是合法数字", None
        if qty <= 0:
            return False, f"第 {idx} 行：销售数量必须大于 0", None
        if unit_price <= 0:
            return False, f"第 {idx} 行：销售单价必须大于 0", None
        if not 0 < discount <= 1:
            return False, f"第 {idx} 行：折扣率必须在 (0, 1] 范围内", None
        if int(product["stock"]) < qty:
            return False, (
                f"第 {idx} 行：商品 {product['name']} 库存不足"
                f"（当前 {product['stock']}，需要 {qty}）"
            ), None
        normalized.append((product, qty, unit_price, discount))

    order_id = _next_order_id()
    create_time = now_str()
    total_amount = 0.0
    cost_amount = 0.0
    discount_amount = 0.0
    profit = 0.0
    for product, qty, unit_price, discount in normalized:
        subtotal = round(qty * unit_price * discount, 2)
        cost_price = float(product["purchase_price"])
        item_cost = round(qty * cost_price, 2)
        total_amount += subtotal
        cost_amount += item_cost
        discount_amount += round(qty * unit_price * (1 - discount), 2)
        profit += subtotal - item_cost

    total_amount = round(total_amount, 2)
    cost_amount = round(cost_amount, 2)
    discount_amount = round(discount_amount, 2)
    profit = round(profit, 2)

    try:
        with transaction() as conn:
            conn.execute(
                "INSERT INTO sales_orders(order_id,sale_date,cashier,payment_method,discount_amount,"
                "total_amount,cost_amount,profit,status,remark,create_time,customer_id,store) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (order_id, sale_date, cashier, payment_method, discount_amount, total_amount,
                 cost_amount, profit, "正常", remark, create_time, customer_id or None, store),
            )
            for product, qty, unit_price, discount in normalized:
                pid = product["product_id"]
                subtotal = round(qty * unit_price * discount, 2)
                cost_price = float(product["purchase_price"])
                item_profit = round(subtotal - qty * cost_price, 2)
                before = int(product["stock"])
                after = before - qty
                conn.execute(
                    "INSERT INTO sales_items(order_id,product_id,quantity,unit_price,discount,subtotal,"
                    "cost_price,profit) VALUES (?,?,?,?,?,?,?,?)",
                    (order_id, pid, qty, unit_price, discount, subtotal, cost_price, item_profit),
                )
                conn.execute("UPDATE products SET stock=? WHERE product_id=?", (after, pid))
                conn.execute(
                    "INSERT INTO inventory_logs(product_id,change_type,change_quantity,before_stock,"
                    "after_stock,related_order_id,operator,change_time,remark) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (pid, "销售出库", -qty, before, after, order_id, cashier,
                     create_time, "销售单出库"),
                )
        log_operation("销售出库", "创建销售单", f"{order_id} 销售额 {total_amount}", cashier)
        return True, (
            f"销售单 {order_id} 完成：销售额 ¥{total_amount:,.2f}，"
            f"成本 ¥{cost_amount:,.2f}，毛利 ¥{profit:,.2f}"
        ), order_id
    except Exception as exc:  # noqa: BLE001
        return False, f"销售出库失败：{exc}", None


def return_sales_order(order_id: str, operator: str = "管理员") -> tuple[bool, str]:
    """退货：校验原单、恢复库存、冲减销售额与利润（通过状态标记实现净额剔除）。"""
    order = query_one("SELECT * FROM sales_orders WHERE order_id=?", (order_id,))
    if not order:
        return False, "销售单不存在"
    if order["status"] == "已退货":
        return False, "该销售单已退货，请勿重复操作"
    items = get_sales_items(order_id)
    try:
        with transaction() as conn:
            for item in items:
                pid = item["product_id"]
                product = query_one("SELECT stock FROM products WHERE product_id=?", (pid,))
                before = int(product["stock"]) if product else 0
                after = before + int(item["quantity"])
                conn.execute("UPDATE products SET stock=? WHERE product_id=?", (after, pid))
                conn.execute(
                    "INSERT INTO inventory_logs(product_id,change_type,change_quantity,before_stock,"
                    "after_stock,related_order_id,operator,change_time,remark) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (pid, "退货入库", int(item["quantity"]), before, after, order_id,
                     operator, now_str(), "退货恢复库存"),
                )
            conn.execute(
                "UPDATE sales_orders SET status='已退货', remark=? WHERE order_id=?",
                ((order["remark"] or "") + "；已退货冲减销售额与利润", order_id),
            )
        log_operation("销售出库", "销售退货", f"{order_id} 冲减销售额 {order['total_amount']}", operator)
        return True, f"销售单 {order_id} 已退货，库存已恢复，销售额与利润已冲减"
    except Exception as exc:  # noqa: BLE001
        return False, f"退货失败：{exc}"


def list_sales_orders(
    date_from: str | None = None,
    date_to: str | None = None,
    product_id: str = "全部",
    category: str = "全部",
    supplier_id: str = "全部",
    payment_method: str = "全部",
    cashier: str = "全部",
    status: str = "全部",
    keyword: str = "",
) -> list[dict]:
    sql = """
        SELECT so.*, c.name AS customer_name,
               COUNT(si.id) AS item_count,
               COALESCE(SUM(si.quantity),0) AS total_qty
        FROM sales_orders so
        LEFT JOIN customers c ON so.customer_id=c.customer_id
        LEFT JOIN sales_items si ON so.order_id=si.order_id
        WHERE 1=1
    """
    params: list = []
    if date_from:
        sql += " AND so.sale_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND so.sale_date <= ?"
        params.append(date_to)
    if payment_method and payment_method != "全部":
        sql += " AND so.payment_method = ?"
        params.append(payment_method)
    if cashier and cashier != "全部":
        sql += " AND so.cashier = ?"
        params.append(cashier)
    if status and status != "全部":
        sql += " AND so.status = ?"
        params.append(status)
    if keyword:
        sql += " AND (so.order_id LIKE ? OR so.cashier LIKE ?)"
        kw = f"%{keyword}%"
        params.extend([kw, kw])
    if product_id and product_id != "全部":
        sql += " AND EXISTS (SELECT 1 FROM sales_items s1 WHERE s1.order_id=so.order_id AND s1.product_id=?)"
        params.append(product_id)
    if category and category != "全部":
        sql += (" AND EXISTS (SELECT 1 FROM sales_items s2 JOIN products p2 ON s2.product_id=p2.product_id "
                "WHERE s2.order_id=so.order_id AND p2.category=?)")
        params.append(category)
    if supplier_id and supplier_id != "全部":
        sql += (" AND EXISTS (SELECT 1 FROM sales_items s3 JOIN products p3 ON s3.product_id=p3.product_id "
                "WHERE s3.order_id=so.order_id AND p3.supplier_id=?)")
        params.append(supplier_id)
    sql += " GROUP BY so.order_id ORDER BY so.sale_date DESC, so.order_id DESC"
    return query(sql, params)


def get_sales_items(order_id: str) -> list[dict]:
    return query(
        "SELECT si.*, p.name AS product_name, p.category, p.spec, p.unit, s.name AS supplier_name "
        "FROM sales_items si "
        "LEFT JOIN products p ON si.product_id=p.product_id "
        "LEFT JOIN suppliers s ON p.supplier_id=s.supplier_id "
        "WHERE si.order_id=? ORDER BY si.id", (order_id,)
    )


def get_sales_records() -> list[dict]:
    """导出用：销售单 + 明细的扁平记录。"""
    return query(
        "SELECT so.order_id, so.sale_date, so.cashier, so.payment_method, so.customer_id, "
        "c.name AS customer_name, si.product_id, p.name AS product_name, p.category, "
        "si.quantity, si.unit_price, si.discount, si.subtotal, si.cost_price, si.profit, "
        "so.status, so.remark "
        "FROM sales_orders so "
        "LEFT JOIN customers c ON so.customer_id=c.customer_id "
        "LEFT JOIN sales_items si ON so.order_id=si.order_id "
        "LEFT JOIN products p ON si.product_id=p.product_id "
        "ORDER BY so.sale_date DESC, so.order_id DESC"
    )


def get_customer_stats() -> list[dict]:
    """客户消费统计（加分项）。"""
    return query(
        "SELECT c.customer_id, c.name, c.level, COUNT(DISTINCT so.order_id) AS order_count, "
        "COALESCE(SUM(so.total_amount),0) AS total_amount, "
        "COALESCE(SUM(so.profit),0) AS total_profit "
        "FROM customers c LEFT JOIN sales_orders so ON c.customer_id=so.customer_id "
        "AND so.status='正常' "
        "GROUP BY c.customer_id ORDER BY total_amount DESC"
    )
