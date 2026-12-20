"""数据导入导出与备份恢复：CSV/Excel 校验导入、全量导出、SQLite 备份恢复、操作日志。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from utils import analysis, inventory_service as inv, product_service as ps, purchase_service, sales_service, supplier_service as ss
from utils.database import DB_PATH, close_connection, init_db, query
from utils.init_data import initialize_mock_data
from utils.sales_service import get_customer_stats
from utils.ui import bootstrap, download_button, require_admin, show_empty, styled_table, to_df

st.set_page_config(page_title="数据导入导出", page_icon="📁", layout="wide")
role = bootstrap()
st.title("📁 数据导入、导出与备份")

# ---------------- 初始化 ----------------
with st.container(border=True):
    st.subheader("🚀 一键初始化模拟数据")
    st.caption("生成 30 商品 / 8 供应商 / 100 采购单 / 300 销售单，并构造低库存、临期、过期、滞销、退货场景。")
    if require_admin(role):
        if st.button("重置并生成模拟数据", type="primary"):
            result = initialize_mock_data(reset=True)
            st.success(f"初始化完成：{result}")
            st.rerun()

# ---------------- 导入 ----------------
st.subheader("📤 导入 CSV / Excel")
st.caption("上传前会检查必填字段、数据类型、编号是否存在与重复；错误行会给出具体行号，不影响其他行。")
tab1, tab2, tab3 = st.tabs(["商品", "供应商", "采购 / 销售"])
with tab1:
    up = st.file_uploader("商品文件", type=["csv", "xlsx"], key="imp_p")
    if up and require_admin(role):
        try:
            df = pd.read_csv(up) if up.name.endswith(".csv") else pd.read_excel(up)
            st.caption(f"读取 {len(df)} 行；必填：product_id,name,category,purchase_price,sale_price,stock,safety_stock")
            if st.button("导入商品", type="primary", key="go_p"):
                ok, errors = ps.import_products(df.to_dict("records"))
                st.success(f"成功 {ok} 行")
                for e in errors[:30]:
                    st.error(e)
                if ok:
                    st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"文件解析失败：{exc}")
with tab2:
    up = st.file_uploader("供应商文件", type=["csv", "xlsx"], key="imp_s")
    if up and require_admin(role):
        try:
            df = pd.read_csv(up) if up.name.endswith(".csv") else pd.read_excel(up)
            if st.button("导入供应商", type="primary", key="go_s"):
                ok, errors = ss.import_suppliers(df.to_dict("records"))
                st.success(f"成功 {ok} 行")
                for e in errors[:30]:
                    st.error(e)
                if ok:
                    st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"文件解析失败：{exc}")
with tab3:
    kind = st.selectbox("文件类型", ["采购单", "销售单"])
    up = st.file_uploader(f"{kind}文件", type=["csv", "xlsx"], key="imp_biz")
    if up and require_admin(role):
        try:
            df = pd.read_csv(up) if up.name.endswith(".csv") else pd.read_excel(up)
            if st.button(f"导入{kind}", type="primary", key="go_biz"):
                ok = 0
                errors = []
                if kind == "采购单":
                    groups: dict = {}
                    for _, r in df.iterrows():
                        key = (r.get("supplier_id"), str(r.get("purchase_date")), r.get("operator", "管理员"))
                        groups.setdefault(key, []).append({
                            "product_id": r.get("product_id"), "quantity": r.get("quantity"),
                            "unit_price": r.get("unit_price"),
                        })
                    for (sid, pdate, operator), items in groups.items():
                        success, msg, _ = purchase_service.create_purchase_order(
                            sid, pdate, operator, "文件导入", items)
                        if success:
                            ok += 1
                        else:
                            errors.append(f"{sid} {pdate}: {msg}")
                else:
                    groups = {}
                    for _, r in df.iterrows():
                        key = (str(r.get("sale_date")), r.get("cashier", "导入"),
                               r.get("payment_method", "现金"))
                        groups.setdefault(key, []).append({
                            "product_id": r.get("product_id"), "quantity": r.get("quantity"),
                            "unit_price": r.get("unit_price", 0), "discount": r.get("discount", 1),
                        })
                    for (sdate, cashier, payment), items in groups.items():
                        success, msg, _ = sales_service.create_sales_order(
                            sdate, cashier, payment, 1.0, "文件导入", None, items)
                        if success:
                            ok += 1
                        else:
                            errors.append(f"{sdate} {cashier}: {msg}")
                st.success(f"成功导入 {ok} 张单据")
                for e in errors[:30]:
                    st.error(e)
                if ok:
                    st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"文件解析失败：{exc}")

# ---------------- 导出 ----------------
st.subheader("📥 全量导出")
exports = [
    ("商品数据", to_df(ps.list_products()), "商品数据.csv"),
    ("供应商数据", to_df(ss.list_suppliers()), "供应商数据.csv"),
    ("采购明细", to_df(purchase_service.get_purchase_records()), "采购明细.csv"),
    ("销售明细", to_df(sales_service.get_sales_records()), "销售明细.csv"),
    ("库存预警", to_df(inv.get_alerts("全部")), "库存预警.csv"),
    ("利润分析", to_df(analysis.get_low_margin_products()), "利润分析.csv"),
    ("补货建议", to_df(inv.get_replenishment_suggestions(7, 30)), "补货建议.csv"),
]
ecols = st.columns(len(exports))
for col, (label, df, filename) in zip(ecols, exports):
    with col:
        download_button(df, filename, f"导出{label}")

# ---------------- 备份恢复 ----------------
st.subheader("💾 数据库备份与恢复")
b1, b2 = st.columns(2)
with b1:
    if DB_PATH.exists():
        st.download_button("下载 SQLite 数据库备份", data=DB_PATH.read_bytes(),
                           file_name="supermarket_backup.db", mime="application/octet-stream",
                           use_container_width=True)
    else:
        st.info("数据库文件尚未生成")
with b2:
    restore = st.file_uploader("上传 .db 文件恢复", type=["db"], key="restore_db")
    if restore and require_admin(role):
        if st.button("确认恢复数据库", type="primary"):
            try:
                close_connection()
                DB_PATH.write_bytes(restore.getbuffer())
                init_db()
                st.success("数据库已恢复，请刷新页面")
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(f"恢复失败：{exc}")

# ---------------- 日志与统计 ----------------
st.subheader("📜 操作日志 / 价格历史 / 客户消费")
tabs = st.tabs(["操作日志", "价格变化记录", "客户消费统计"])
with tabs[0]:
    styled_table(to_df(analysis.get_operation_logs(100)))
with tabs[1]:
    styled_table(to_df(analysis.get_price_history(100)))
with tabs[2]:
    styled_table(to_df(get_customer_stats()))
