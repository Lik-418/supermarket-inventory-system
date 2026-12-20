"""
供应商服务：供应商增删改查、供货表现统计与导入校验。
"""

from __future__ import annotations

from utils.database import execute, log_operation, query, query_one


def list_suppliers(keyword: str = "", status: str = "全部") -> list[dict]:
    """查询供应商并汇总商品数、采购金额、最近采购时间与供货表现。"""
    sql = """
        SELECT s.*,
               (SELECT COUNT(*) FROM products p WHERE p.supplier_id=s.supplier_id) AS product_count,
               (SELECT COALESCE(SUM(po.total_amount),0) FROM purchase_orders po
                 WHERE po.supplier_id=s.supplier_id) AS purchase_amount,
               (SELECT MAX(po.purchase_date) FROM purchase_orders po
                 WHERE po.supplier_id=s.supplier_id) AS last_purchase_date
        FROM suppliers s WHERE 1=1
    """
    params: list = []
    if keyword:
        sql += " AND (s.name LIKE ? OR s.supplier_id LIKE ? OR s.contact_person LIKE ?)"
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw])
    if status and status != "全部":
        sql += " AND s.status = ?"
        params.append(status)
    sql += " ORDER BY s.supplier_id"
    rows = query(sql, params)
    for row in rows:
        amount = float(row["purchase_amount"] or 0)
        count = int(row["product_count"] or 0)
        if amount >= 100000 and count >= 4:
            level = "优秀"
        elif amount >= 40000 or count >= 3:
            level = "良好"
        else:
            level = "一般"
        row["performance"] = level
    return rows


def get_supplier(supplier_id: str) -> dict | None:
    return query_one("SELECT * FROM suppliers WHERE supplier_id=?", (supplier_id,))


def supplier_options() -> list[tuple[str, str]]:
    rows = query("SELECT supplier_id,name FROM suppliers ORDER BY supplier_id")
    return [(f"{r['supplier_id']} - {r['name']}", r["supplier_id"]) for r in rows]


def _validate(data: dict, exclude_id: str | None = None) -> str | None:
    sid = str(data.get("supplier_id") or "").strip()
    name = str(data.get("name") or "").strip()
    if not sid:
        return "供应商编号不能为空"
    if not name:
        return "供应商名称不能为空"
    old = query_one("SELECT supplier_id FROM suppliers WHERE supplier_id=?", (sid,))
    if old and old["supplier_id"] != exclude_id:
        return f"供应商编号 {sid} 已存在"
    phone = str(data.get("phone") or "").strip()
    if phone and not phone.replace("-", "").replace(" ", "").isdigit():
        return "联系电话只能包含数字、空格或短横线"
    return None


def add_supplier(data: dict, operator: str = "管理员") -> tuple[bool, str]:
    error = _validate(data)
    if error:
        return False, error
    try:
        execute(
            "INSERT INTO suppliers(supplier_id,name,contact_person,phone,address,payment_method,status,remark) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                str(data["supplier_id"]).strip(), str(data["name"]).strip(),
                data.get("contact_person"), data.get("phone"), data.get("address"),
                data.get("payment_method"), data.get("status") or "合作中", data.get("remark"),
            ),
        )
        log_operation("供应商管理", "新增供应商", data["supplier_id"], operator)
        return True, f"供应商 {data['supplier_id']} 添加成功"
    except Exception as exc:  # noqa: BLE001
        return False, f"添加失败：{exc}"


def update_supplier(supplier_id: str, data: dict, operator: str = "管理员") -> tuple[bool, str]:
    old = get_supplier(supplier_id)
    if not old:
        return False, "供应商不存在"
    merged = dict(old)
    merged.update(data)
    merged["supplier_id"] = supplier_id
    error = _validate(merged, exclude_id=supplier_id)
    if error:
        return False, error
    try:
        execute(
            "UPDATE suppliers SET name=?,contact_person=?,phone=?,address=?,payment_method=?,status=?,remark=? "
            "WHERE supplier_id=?",
            (
                merged["name"], merged.get("contact_person"), merged.get("phone"),
                merged.get("address"), merged.get("payment_method"),
                merged.get("status") or "合作中", merged.get("remark"), supplier_id,
            ),
        )
        log_operation("供应商管理", "编辑供应商", supplier_id, operator)
        return True, f"供应商 {supplier_id} 更新成功"
    except Exception as exc:  # noqa: BLE001
        return False, f"更新失败：{exc}"


def delete_supplier(supplier_id: str, operator: str = "管理员") -> tuple[bool, str]:
    if not get_supplier(supplier_id):
        return False, "供应商不存在"
    if query_one("SELECT 1 FROM products WHERE supplier_id=? LIMIT 1", (supplier_id,)):
        return False, "该供应商仍有关联商品，不能删除。建议将合作状态改为“终止合作”。"
    if query_one("SELECT 1 FROM purchase_orders WHERE supplier_id=? LIMIT 1", (supplier_id,)):
        return False, "该供应商存在采购记录，不能删除。建议将合作状态改为“终止合作”。"
    try:
        execute("DELETE FROM suppliers WHERE supplier_id=?", (supplier_id,))
        log_operation("供应商管理", "删除供应商", supplier_id, operator)
        return True, f"供应商 {supplier_id} 已删除"
    except Exception as exc:  # noqa: BLE001
        return False, f"删除失败：{exc}"


def set_supplier_status(supplier_id: str, status: str, operator: str = "管理员") -> tuple[bool, str]:
    if not get_supplier(supplier_id):
        return False, "供应商不存在"
    execute("UPDATE suppliers SET status=? WHERE supplier_id=?", (status, supplier_id))
    log_operation("供应商管理", "修改合作状态", f"{supplier_id} -> {status}", operator)
    return True, f"供应商 {supplier_id} 已设为 {status}"


def import_suppliers(rows: list[dict], operator: str = "管理员") -> tuple[int, list[str]]:
    required = ["supplier_id", "name"]
    errors: list[str] = []
    ok = 0
    seen: set[str] = set()
    for i, row in enumerate(rows, start=1):
        missing = [c for c in required if c not in row or row[c] in (None, "")]
        if missing:
            errors.append(f"第 {i} 行：缺少必填字段 {', '.join(missing)}")
            continue
        sid = str(row["supplier_id"]).strip()
        if sid in seen:
            errors.append(f"第 {i} 行：供应商编号 {sid} 在文件中重复")
            continue
        error = _validate(row)
        if error:
            errors.append(f"第 {i} 行：{error}")
            continue
        success, msg = add_supplier(row, operator)
        if success:
            ok += 1
            seen.add(sid)
        else:
            errors.append(f"第 {i} 行：{msg}")
    return ok, errors
