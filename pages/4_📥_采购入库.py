"""采购入库：多商品采购单、库存自动增加、流水与趋势分析。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from utils import analysis, purchase_service as ps
from utils.product_service import get_categories, product_options
from utils.supplier_service import supplier_options
from utils.ui import bootstrap, common_filters, download_button, require_admin, show_empty, styled_table, to_df
from utils.visualization import CHART_CONFIG, bar_chart

st.set_page_config(page_title="采购入库", page_icon="📥", layout="wide")
role = bootstrap()
st.title("📥 采购入库")

# ---------------- 创建采购单 ----------------
with st.expander("➕ 创建采购单（支持多商品明细）", expanded=True):
    if require_admin(role):
        sup_opts = supplier_options()
        sup_map = dict(sup_opts)
        c1, c2, c3 = st.columns(3)
        supplier_id = c1.selectbox("供应商", [o[1] for o in sup_opts],
                                   format_func=lambda x: sup_map.get(x, x))
        pdate = c2.date_input("入库日期")
        operator = c3.text_input("经办人", "张伟")
        remark = st.text_input("备注")

        st.markdown("**添加商品明细**")
        prod_opts = product_options()
        prod_map = dict(prod_opts)
        a, b, c = st.columns([4, 1, 2])
        pid = a.selectbox("商品", [o[1] for o in prod_opts],
                          format_func=lambda x: prod_map.get(x, x), key="po_pid")
        qty = b.number_input("数量", min_value=1, step=1)
        from utils.database import query_one
        current = query_one("SELECT purchase_price FROM products WHERE product_id=?", (pid,))
        default_price = float(current["purchase_price"]) if current else 0.0
        price = c.number_input("进价", min_value=0.01, value=max(default_price, 0.01), step=0.1)
        if st.button("加入采购单", use_container_width=True):
            st.session_state.cart.append({"product_id": pid, "quantity": int(qty), "unit_price": float(price)})
            st.success(f"已加入 {prod_map.get(pid, pid)} × {qty}")

        cart = st.session_state.cart
        if cart:
            cart_df = pd.DataFrame(cart)
            cart_df["subtotal"] = cart_df["quantity"] * cart_df["unit_price"]
            cart_df["商品名称"] = cart_df["product_id"].map(
                lambda x: query_one("SELECT name FROM products WHERE product_id=?", (x,))["name"]
            )
            st.dataframe(cart_df[["product_id", "商品名称", "quantity", "unit_price", "subtotal"]],
                         use_container_width=True, hide_index=True,
                         column_config={"product_id": "编号", "quantity": "数量",
                                        "unit_price": "进价", "subtotal": "小计"})
            st.caption(f"采购总金额：¥{cart_df['subtotal'].sum():,.2f}")
            x, y = st.columns([3, 1])
            if x.button("✅ 确认入库", type="primary", use_container_width=True):
                ok, msg, _ = ps.create_purchase_order(
                    supplier_id, pdate.isoformat(), operator, remark,
                    [{"product_id": i["product_id"], "quantity": i["quantity"],
                      "unit_price": i["unit_price"]} for i in cart],
                )
                (st.success if ok else st.error)(msg)
                if ok:
                    st.session_state.cart = []
                    st.rerun()
            if y.button("清空", use_container_width=True):
                st.session_state.cart = []
                st.rerun()

# ---------------- 采购记录查询 ----------------
st.subheader("📋 采购记录")
f = common_filters("po", with_store=False)
orders = ps.list_purchase_orders(f["supplier_id"], f["date_from"], f["date_to"], f["category"])
odf = to_df(orders)
if not show_empty(odf, "暂无采购记录。"):
    styled_table(odf[[
        "order_id", "purchase_date", "supplier_name", "operator", "item_count",
        "total_amount", "status", "remark",
    ]])
    st.subheader("📄 采购单明细")
    oid = st.selectbox("查看采购单明细", odf["order_id"].tolist())
    items = to_df(ps.get_purchase_items(oid))
    styled_table(items)
    if require_admin(role):
        if st.button("撤销该采购单（冲回库存）"):
            ok, msg = ps.delete_purchase_order(oid)
            (st.success if ok else st.error)(msg)
            st.rerun()

    sup_amount = to_df(analysis.get_supplier_purchase())
    if not sup_amount.empty:
        st.plotly_chart(bar_chart(sup_amount, "supplier", "amount", "供应商采购金额对比"),
                        use_container_width=True, config=CHART_CONFIG)

st.subheader("📁 导出采购记录")
download_button(to_df(ps.get_purchase_records()), "采购记录.csv", "导出采购明细 CSV")
