"""
商品服务：商品增删改查、筛选、状态判定、导入导出与删除约束检查。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from utils.database import execute, log_operation, query, query_one

NEAR_EXPIRY_DAYS = 15
HIGH_STOCK_MULTIPLIER = 3


def parse_date(value) -> date | None:
    """兼容多种日期写法，失败返回 None。"""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip().replace("/", "-")
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y.%m.%d"):
        try:
            return datetime.strptime(text[:19], fmt).date()
        except ValueError:
            continue
    return None


def classify_stock_status(row: dict, today: date | None = None) -> str:
    """按库存、效期、状态综合判定商品标签。"""
    today = today or date.today()
    stock = int(row.get("stock") or 0)
    safety = int(row.get("safety_stock") or 0)
    if str(row.get("status") or "") == "停用":
        return "停用"
    production = parse_date(row.get("production_date"))
    shelf = row.get("shelf_life_days")
    if production and shelf:
        try:
            expiry = production + timedelta(days=int(shelf))
            if expiry < today:
                return "过期"
            if expiry <= today + timedelta(days=NEAR_EXPIRY_DAYS):
                return "临期"
        except (TypeError, ValueError):
            pass
    if stock < 0:
        return "库存异常"
    if stock < safety:
        return "低库存"
    if stock > safety * HIGH_STOCK_MULTIPLIER:
        return "高库存"
    return "正常"


def list_products(
    keyword: str = "",
    category: str = "",
    supplier_id: str = "",
    stock_status: str = "全部",
    min_price: float | None = None,
    max_price: float | None = None,
    min_margin: float | None = None,
    min_shelf_days: int | None = None,
) -> list[dict]:
    """多条件查询商品，返回带供应商名称与状态标签的字典列表。"""
    sql = """
        SELECT p.*, s.name AS supplier_name
        FROM products p LEFT JOIN suppliers s ON p.supplier_id = s.supplier_id
        WHERE 1=1
    """
    params: list = []
    if keyword:
        sql += " AND (p.name LIKE ? OR p.product_id LIKE ? OR p.spec LIKE ?)"
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw])
    if category and category != "全部":
        sql += " AND p.category = ?"
        params.append(category)
    if supplier_id and supplier_id != "全部":
        sql += " AND p.supplier_id = ?"
        params.append(supplier_id)
    if min_price is not None:
        sql += " AND p.sale_price >= ?"
        params.append(min_price)
    if max_price is not None:
        sql += " AND p.sale_price <= ?"
        params.append(max_price)

    rows = query(sql, params)
    result = []
    for row in rows:
        purchase_p = float(row["purchase_price"] or 0)
        sale_p = float(row["sale_price"] or 0)
        margin = (sale_p - purchase_p) / sale_p if sale_p else 0.0
        row["margin_rate"] = round(margin, 4)
        row["stock_status"] = classify_stock_status(row)
        production = parse_date(row.get("production_date"))
        shelf = row.get("shelf_life_days")
        row["expiry_date"] = (
            (production + timedelta(days=int(shelf))).isoformat()
            if production and shelf else ""
        )
        row["remain_shelf_days"] = (
            (production + timedelta(days=int(shelf)) - date.today()).days
            if production and shelf else None
        )
        if min_margin is not None and margin * 100 < float(min_margin):
            continue
        if min_shelf_days is not None and (
            row["remain_shelf_days"] is None or row["remain_shelf_days"] < int(min_shelf_days)
        ):
            continue
        if stock_status != "全部" and row["stock_status"] != stock_status:
            continue
        result.append(row)
    return result


def get_product(product_id: str) -> dict | None:
    return query_one("SELECT * FROM products WHERE product_id=?", (product_id,))


def get_categories() -> list[str]:
    rows = query("SELECT DISTINCT category FROM products WHERE category IS NOT NULL ORDER BY category")
    return [r["category"] for r in rows]


def product_options() -> list[tuple[str, str]]:
    """返回 (显示文本, 商品编号) 列表，供下拉框使用。"""
    rows = query("SELECT product_id,name,spec FROM products ORDER BY product_id")
    return [(f"{r['product_id']} - {r['name']}（{r['spec'] or ''}）", r["product_id"]) for r in rows]


def _validate_product(data: dict, exclude_id: str | None = None) -> str | None:
    """返回错误字符串，校验通过返回 None。"""
    pid = str(data.get("product_id") or "").strip()
    name = str(data.get("name") or "").strip()
    if not pid:
        return "商品编号不能为空"
    if not name:
        return "商品名称不能为空"
    exists = query_one("SELECT product_id FROM products WHERE product_id=?", (pid,))
    if exists and exists["product_id"] != exclude_id:
        return f"商品编号 {pid} 已存在，请勿重复添加"
    supplier_id = str(data.get("supplier_id") or "").strip()
    if supplier_id and not query_one("SELECT 1 FROM suppliers WHERE supplier_id=?", (supplier_id,)):
        return f"供应商 {supplier_id} 不存在"
    for field, label in (("purchase_price", "进价"), ("sale_price", "售价"),
                         ("stock", "库存"), ("safety_stock", "安全库存")):
        try:
            value = float(data.get(field) or 0)
            if value < 0:
                return f"{label}不能为负数"
        except (TypeError, ValueError):
            return f"{label}必须是数字"
    for field in ("production_date", "inbound_date"):
        raw = data.get(field)
        if raw not in (None, "") and parse_date(raw) is None:
            return f"{field} 日期格式错误，应为 YYYY-MM-DD"
    return None


def add_product(data: dict, operator: str = "管理员") -> tuple[bool, str]:
    error = _validate_product(data)
    if error:
        return False, error
    try:
        execute(
            "INSERT INTO products(product_id,name,category,spec,unit,supplier_id,purchase_price,sale_price,"
            "stock,safety_stock,shelf_life_days,production_date,inbound_date,status,remark) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                str(data["product_id"]).strip(), str(data["name"]).strip(),
                data.get("category"), data.get("spec"), data.get("unit"),
                data.get("supplier_id") or None,
                float(data.get("purchase_price") or 0), float(data.get("sale_price") or 0),
                int(float(data.get("stock") or 0)), int(float(data.get("safety_stock") or 0)),
                int(data.get("shelf_life_days")) if data.get("shelf_life_days") not in (None, "") else None,
                str(data.get("production_date")) if data.get("production_date") else None,
                str(data.get("inbound_date")) if data.get("inbound_date") else None,
                data.get("status") or "在售", data.get("remark"),
            ),
        )
        log_operation("商品管理", "新增商品", data["product_id"], operator)
        return True, f"商品 {data['product_id']} 添加成功"
    except Exception as exc:  # noqa: BLE001 - 给用户友好提示
        return False, f"添加失败：{exc}"


def update_product(product_id: str, data: dict, operator: str = "管理员") -> tuple[bool, str]:
    old = get_product(product_id)
    if not old:
        return False, "商品不存在"
    merged = dict(old)
    merged.update(data)
    merged["product_id"] = product_id
    error = _validate_product(merged, exclude_id=product_id)
    if error:
        return False, error
    try:
        execute(
            "UPDATE products SET name=?,category=?,spec=?,unit=?,supplier_id=?,purchase_price=?,sale_price=?,"
            "stock=?,safety_stock=?,shelf_life_days=?,production_date=?,inbound_date=?,status=?,remark=? "
            "WHERE product_id=?",
            (
                merged["name"], merged.get("category"), merged.get("spec"), merged.get("unit"),
                merged.get("supplier_id") or None,
                float(merged.get("purchase_price") or 0), float(merged.get("sale_price") or 0),
                int(float(merged.get("stock") or 0)), int(float(merged.get("safety_stock") or 0)),
                int(merged["shelf_life_days"]) if merged.get("shelf_life_days") not in (None, "") else None,
                str(merged["production_date"]) if merged.get("production_date") else None,
                str(merged["inbound_date"]) if merged.get("inbound_date") else None,
                merged.get("status") or "在售", merged.get("remark"), product_id,
            ),
        )
        if (float(old["purchase_price"]) != float(merged.get("purchase_price") or 0)
                or float(old["sale_price"]) != float(merged.get("sale_price") or 0)):
            execute(
                "INSERT INTO price_history(product_id,old_purchase,new_purchase,old_sale,new_sale,"
                "change_time,operator) VALUES (?,?,?,?,?,?,?)",
                (product_id, float(old["purchase_price"]), float(merged.get("purchase_price") or 0),
                 float(old["sale_price"]), float(merged.get("sale_price") or 0),
                 datetime.now().strftime("%Y-%m-%d %H:%M:%S"), operator),
            )
        log_operation("商品管理", "编辑商品", product_id, operator)
        return True, f"商品 {product_id} 更新成功"
    except Exception as exc:  # noqa: BLE001
        return False, f"更新失败：{exc}"


def set_product_status(product_id: str, status: str, operator: str = "管理员") -> tuple[bool, str]:
    if not get_product(product_id):
        return False, "商品不存在"
    execute("UPDATE products SET status=? WHERE product_id=?", (status, product_id))
    log_operation("商品管理", "修改状态", f"{product_id} -> {status}", operator)
    return True, f"商品 {product_id} 已设为 {status}"


def delete_product(product_id: str, operator: str = "管理员") -> tuple[bool, str]:
    """删除前检查业务关联；存在采购/销售/流水记录时禁止物理删除。"""
    if not get_product(product_id):
        return False, "商品不存在"
    checks = [
        ("采购明细", "SELECT 1 FROM purchase_items WHERE product_id=? LIMIT 1"),
        ("销售明细", "SELECT 1 FROM sales_items WHERE product_id=? LIMIT 1"),
        ("库存流水", "SELECT 1 FROM inventory_logs WHERE product_id=? LIMIT 1"),
    ]
    for label, sql in checks:
        if query_one(sql, (product_id,)):
            return False, f"该商品存在{label}记录，不能物理删除。建议将商品状态改为“停用”。"
    try:
        execute("DELETE FROM products WHERE product_id=?", (product_id,))
        log_operation("商品管理", "删除商品", product_id, operator)
        return True, f"商品 {product_id} 已删除"
    except Exception as exc:  # noqa: BLE001
        return False, f"删除失败：{exc}"


def import_products(rows: list[dict], operator: str = "管理员") -> tuple[int, list[str]]:
    """批量导入商品，逐行校验，错误行不影响其他行。"""
    required = ["product_id", "name", "category", "purchase_price", "sale_price", "stock", "safety_stock"]
    errors: list[str] = []
    ok = 0
    seen: set[str] = set()
    for i, row in enumerate(rows, start=1):
        missing = [c for c in required if c not in row or row[c] in (None, "")]
        if missing:
            errors.append(f"第 {i} 行：缺少必填字段 {', '.join(missing)}")
            continue
        pid = str(row["product_id"]).strip()
        if pid in seen or query_one("SELECT 1 FROM products WHERE product_id=?", (pid,)):
            errors.append(f"第 {i} 行：商品编号 {pid} 重复")
            continue
        error = _validate_product(row)
        if error:
            errors.append(f"第 {i} 行：{error}")
            continue
        success, msg = add_product(row, operator)
        if success:
            ok += 1
            seen.add(pid)
        else:
            errors.append(f"第 {i} 行：{msg}")
    return ok, errors
