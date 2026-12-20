"""销售出库：多商品销售、折扣、库存校验、退货与销售记录。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from utils import analysis, sales_service as ss
from utils.database import query, query_one
from utils.product_service import product_options
from utils.ui import bootstrap, common_filters, download_button, require_admin, show_empty, styled_table, to_df
from utils.visualization import CHART_CONFIG, line_trend

st.set_page_config(page_title="销售出库", page_icon="💰", layout="wide")
role = bootstrap()
st.title("💰 销售出库")

# ---------------- 创建销售单 ----------------
with st.expander("➕ 创建销售单（支持多商品明细与折扣）", expanded=True):
    if require_admin(role):
        c1, c2, c3 = st.columns(3)
        sdate = c1.date_input("销售日期")
        cashier = c2.text_input("收银员", "刘洋")
        payment = c3.selectbox("支付方式", ["微信", "支付宝", "现金", "银行卡", "会员卡"])
        c4, c5, c6 = st.columns(3)
        discount = c4.selectbox("折扣率", [1.0, 0.95, 0.9, 0.85, 0.8],
                                format_func=lambda x: f"{x:.0%}")
        store = c5.selectbox("门店", ["总店", "城东分店", "城西分店"])
        customers = query("SELECT customer_id,name FROM customers ORDER BY customer_id")
        cmap = {r["customer_id"]: r["name"] for r in customers}
        customer_id = c6.selectbox("会员客户", [""] + list(cmap.keys()),
                                   format_func=lambda x: "非会员" if x == "" else cmap.get(x, x))
        remark = st.text_input("备注")

        st.markdown("**添加商品明细**")
        prod_opts = product_options()
        prod_map = dict(prod_opts)
        a, b, c = st.columns([4, 1, 2])
        pid = a.selectbox("商品", [o[1] for o in prod_opts],
                          format_func=lambda x: prod_map.get(x, x), key="so_pid")
        prod = query_one("SELECT stock,sale_price,status FROM products WHERE product_id=?", (pid,))
        stock = int(prod["stock"]) if prod else 0
        b.number_input("可用库存", value=stock, disabled=True, key="so_stock")
        qty = c.number_input("销售数量", min_value=1, max_value=max(stock, 1), step=1)
        if st.button("加入销售单", use_container_width=True):
            if prod and prod["status"] == "停用":
                st.error("该商品已停用，不能销售")
            elif qty > stock:
                st.error(f"库存不足，当前仅 {stock} 件")
            else:
                st.session_state.so_cart.append({
                    "product_id": pid, "quantity": int(qty),
                    "unit_price": float(prod["sale_price"]), "discount": float(discount),
                })
                st.success(f"已加入 {prod_map.get(pid, pid)} × {qty}")

        cart = st.session_state.so_cart
        if cart:
            cart_df = pd.DataFrame(cart)
            cart_df["小计"] = (cart_df["quantity"] * cart_df["unit_price"] * cart_df["discount"]).round(2)
            cart_df["商品名称"] = cart_df["product_id"].map(
                lambda x: query_one("SELECT name FROM products WHERE product_id=?", (x,))["name"])
            st.dataframe(cart_df[["product_id", "商品名称", "quantity", "unit_price", "discount", "小计"]],
                         use_container_width=True, hide_index=True,
                         column_config={"product_id": "编号", "quantity": "数量",
                                        "unit_price": "售价", "discount": "折扣", "小计": "小计"})
            st.caption(f"应收金额：¥{cart_df['小计'].sum():,.2f}")
            x, y = st.columns([3, 1])
            if x.button("✅ 确认销售", type="primary", use_container_width=True):
                ok, msg, _ = ss.create_sales_order(
                    sdate.isoformat(), cashier, payment, discount, remark,
                    customer_id or None,
                    [{"product_id": i["product_id"], "quantity": i["quantity"],
                      "unit_price": i["unit_price"], "discount": i["discount"]} for i in cart],
                    store=store,
                )
                (st.success if ok else st.error)(msg)
                if ok:
                    st.session_state.so_cart = []
                    st.rerun()
            if y.button("清空", use_container_width=True):
                st.session_state.so_cart = []
                st.rerun()

# ---------------- 销售记录 ----------------
st.subheader("📋 销售记录")
f = common_filters("so")
c1, c2, c3 = st.columns(3)
payment_filter = c1.selectbox("支付方式", ["全部", "微信", "支付宝", "现金", "银行卡", "会员卡"])
cashier_filter = c2.selectbox("收银员", ["全部"] + [r["cashier"] for r in
                              query("SELECT DISTINCT cashier FROM sales_orders")])
status_filter = c3.selectbox("订单状态", ["全部", "正常", "已退货"])
orders = ss.list_sales_orders(
    f["date_from"], f["date_to"], f.get("product_id", "全部"), f["category"],
    f["supplier_id"], payment_filter, cashier_filter, status_filter,
)
odf = to_df(orders)
if not show_empty(odf, "暂无销售记录。"):
    styled_table(odf[[
        "order_id", "sale_date", "store", "cashier", "payment_method",
        "item_count", "total_qty", "total_amount", "profit", "status",
    ]], status_col="status")

    oid = st.selectbox("查看销售单明细", odf["order_id"].tolist())
    items = to_df(ss.get_sales_items(oid))
    styled_table(items)
    if require_admin(role):
        selected = odf[odf["order_id"] == oid].iloc[0]
        if selected["status"] == "正常":
            if st.button("办理退货（恢复库存并冲减销售额）"):
                ok, msg = ss.return_sales_order(oid)
                (st.success if ok else st.error)(msg)
                st.rerun()
        else:
            st.info("该订单已退货")

    trend = to_df(analysis.get_trend("日", **f))
    if not trend.empty:
        st.plotly_chart(line_trend(trend, "period", ["sales_amount", "profit"], "销售趋势"),
                        use_container_width=True, config=CHART_CONFIG)

st.subheader("📁 导出销售记录")
download_button(to_df(ss.get_sales_records()), "销售记录.csv", "导出销售明细 CSV")
