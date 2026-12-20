"""
采购入库服务：多商品采购单创建、库存自动增加、流水记录、查询与导出。
"""

from __future__ import annotations

from datetime import datetime

from utils.database import execute, log_operation, now_str, query, query_one, transaction


def _next_order_id() -> str:
    row = query_one(
        "SELECT MAX(CAST(SUBSTR(order_id,3) AS INTEGER)) AS n FROM purchase_orders"
    )
    n = int(row["n"] or 0) + 1
    return f"PO{n:04d}"


def create_purchase_order(
    supplier_id: str,
    purchase_date: str,
    operator: str,
    remark: str,
    items: list[dict],
) -> tuple[bool, str, str | None]:
    """
    创建采购单（支持多商品明细）。
    items: [{"product_id":..., "quantity":..., "unit_price":...}, ...]
    """
    supplier = query_one("SELECT * FROM suppliers WHERE supplier_id=?", (supplier_id,))
    if not supplier:
        return False, "供应商不存在，请重新选择", None
    if supplier.get("status") == "终止合作":
        return False, "该供应商已终止合作，不能创建采购单", None
    if not items:
        return False, "采购明细不能为空", None

    normalized = []
    for idx, item in enumerate(items, start=1):
        pid = str(item.get("product_id") or "").strip()
        if not pid:
            return False, f"第 {idx} 行：商品编号不能为空", None
        product = query_one("SELECT * FROM products WHERE product_id=?", (pid,))
        if not product:
            return False, f"第 {idx} 行：商品 {pid} 不存在", None
        try:
            qty = int(float(item.get("quantity") or 0))
            price = float(item.get("unit_price") or 0)
        except (TypeError, ValueError):
            return False, f"第 {idx} 行：数量或进价不是合法数字", None
        if qty <= 0:
            return False, f"第 {idx} 行：采购数量必须大于 0", None
        if price <= 0:
            return False, f"第 {idx} 行：采购进价必须大于 0", None
        normalized.append((product, qty, price))

    order_id = _next_order_id()
    create_time = now_str()
    total = round(sum(qty * price for _, qty, price in normalized), 2)

    try:
        with transaction() as conn:
            conn.execute(
                "INSERT INTO purchase_orders(order_id,supplier_id,purchase_date,operator,total_amount,"
                "status,remark,create_time) VALUES (?,?,?,?,?,?,?,?)",
                (order_id, supplier_id, purchase_date, operator, total, "已完成", remark, create_time),
            )
            for product, qty, price in normalized:
                pid = product["product_id"]
                before = int(product["stock"])
                after = before + qty
                subtotal = round(qty * price, 2)
                conn.execute(
                    "INSERT INTO purchase_items(order_id,product_id,quantity,unit_price,subtotal) "
                    "VALUES (?,?,?,?,?)", (order_id, pid, qty, price, subtotal)
                )
                conn.execute(
                    "UPDATE products SET stock=?, purchase_price=?, inbound_date=? WHERE product_id=?",
                    (after, price, purchase_date, pid),
                )
                conn.execute(
                    "INSERT INTO inventory_logs(product_id,change_type,change_quantity,before_stock,"
                    "after_stock,related_order_id,operator,change_time,remark) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (pid, "采购入库", qty, before, after, order_id, operator,
                     create_time, "采购单入库"),
                )
                if abs(float(product["purchase_price"]) - price) > 0.001:
                    conn.execute(
                        "INSERT INTO price_history(product_id,old_purchase,new_purchase,old_sale,new_sale,"
                        "change_time,operator) VALUES (?,?,?,?,?,?,?)",
                        (pid, float(product["purchase_price"]), price, None, None, create_time, operator),
                    )
        log_operation("采购入库", "创建采购单", f"{order_id} 金额 {total}", operator)
        return True, f"采购单 {order_id} 入库成功，总金额 ¥{total:,.2f}", order_id
    except Exception as exc:  # noqa: BLE001
        return False, f"采购入库失败：{exc}", None


def list_purchase_orders(
    supplier_id: str = "全部",
    date_from: str | None = None,
    date_to: str | None = None,
    category: str = "全部",
    keyword: str = "",
) -> list[dict]:
    sql = """
        SELECT po.*, s.name AS supplier_name,
               COUNT(pi.id) AS item_count,
               COALESCE(SUM(pi.subtotal),0) AS calc_amount
        FROM purchase_orders po
        LEFT JOIN suppliers s ON po.supplier_id = s.supplier_id
        LEFT JOIN purchase_items pi ON po.order_id = pi.order_id
        WHERE 1=1
    """
    params: list = []
    if supplier_id and supplier_id != "全部":
        sql += " AND po.supplier_id = ?"
        params.append(supplier_id)
    if date_from:
        sql += " AND po.purchase_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND po.purchase_date <= ?"
        params.append(date_to)
    if keyword:
        sql += " AND (po.order_id LIKE ? OR po.operator LIKE ?)"
        kw = f"%{keyword}%"
        params.extend([kw, kw])
    if category and category != "全部":
        sql += (" AND EXISTS (SELECT 1 FROM purchase_items pi2 JOIN products p2 "
                "ON pi2.product_id=p2.product_id WHERE pi2.order_id=po.order_id AND p2.category=?)")
        params.append(category)
    sql += " GROUP BY po.order_id ORDER BY po.purchase_date DESC, po.order_id DESC"
    return query(sql, params)


def get_purchase_items(order_id: str) -> list[dict]:
    return query(
        "SELECT pi.*, p.name AS product_name, p.spec, p.unit "
        "FROM purchase_items pi LEFT JOIN products p ON pi.product_id=p.product_id "
        "WHERE pi.order_id=? ORDER BY pi.id", (order_id,)
    )


def delete_purchase_order(order_id: str, operator: str = "管理员") -> tuple[bool, str]:
    """撤销采购单：冲回库存并删除明细，库存不足时禁止撤销。"""
    items = get_purchase_items(order_id)
    if not query_one("SELECT 1 FROM purchase_orders WHERE order_id=?", (order_id,)):
        return False, "采购单不存在"
    for item in items:
        product = query_one("SELECT stock FROM products WHERE product_id=?", (item["product_id"],))
        if not product or int(product["stock"]) < int(item["quantity"]):
            return False, f"商品 {item['product_id']} 当前库存不足，无法撤销采购单"
    try:
        with transaction() as conn:
            for item in items:
                pid = item["product_id"]
                before = int(query_one("SELECT stock FROM products WHERE product_id=?", (pid,))["stock"])
                after = before - int(item["quantity"])
                conn.execute("UPDATE products SET stock=? WHERE product_id=?", (after, pid))
                conn.execute(
                    "INSERT INTO inventory_logs(product_id,change_type,change_quantity,before_stock,"
                    "after_stock,related_order_id,operator,change_time,remark) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (pid, "采购撤销", -int(item["quantity"]), before, after, order_id,
                     operator, now_str(), "撤销采购单"),
                )
            conn.execute("DELETE FROM purchase_items WHERE order_id=?", (order_id,))
            conn.execute("DELETE FROM purchase_orders WHERE order_id=?", (order_id,))
        log_operation("采购入库", "撤销采购单", order_id, operator)
        return True, f"采购单 {order_id} 已撤销，库存已冲回"
    except Exception as exc:  # noqa: BLE001
        return False, f"撤销失败：{exc}"


def get_purchase_records() -> list[dict]:
    """导出用：采购单 + 明细的扁平记录。"""
    return query(
        "SELECT po.order_id, po.purchase_date, po.supplier_id, s.name AS supplier_name, "
        "po.operator, pi.product_id, p.name AS product_name, p.category, "
        "pi.quantity, pi.unit_price, pi.subtotal, po.status, po.remark "
        "FROM purchase_orders po "
        "LEFT JOIN suppliers s ON po.supplier_id=s.supplier_id "
        "LEFT JOIN purchase_items pi ON po.order_id=pi.order_id "
        "LEFT JOIN products p ON pi.product_id=p.product_id "
        "ORDER BY po.purchase_date DESC, po.order_id DESC"
    )
