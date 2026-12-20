"""经营数据看板：核心指标、趋势、分类结构与风险清单。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from utils import analysis
from utils.ui import badge, bootstrap, common_filters, show_empty, styled_table, to_df
from utils.visualization import CHART_CONFIG, bar_chart, line_trend, pie_chart

st.set_page_config(page_title="经营看板", page_icon="📊", layout="wide")
bootstrap()
st.title("📊 经营数据看板")

f = common_filters("dash")
freq = st.radio("趋势粒度", ["日", "月"], horizontal=True, key="dash_freq")

metrics = analysis.get_dashboard_metrics(**f)
cols = st.columns(4)
cols[0].metric("商品总数", f"{metrics['product_count']} 个")
cols[1].metric("库存总价值", f"¥{metrics['inventory_value']:,.2f}")
cols[2].metric("今日销售额", f"¥{metrics['today_sales']:,.2f}")
cols[3].metric("本月销售额", f"¥{metrics['month_sales']:,.2f}")
cols2 = st.columns(4)
cols2[0].metric("本月毛利", f"¥{metrics['month_profit']:,.2f}")
cols2[1].metric("筛选期销售额", f"¥{metrics['period_sales']:,.2f}")
cols2[2].metric("订单数量", f"{metrics['order_count']} 单")
cols2[3].metric("低库存商品", f"{metrics['low_stock_count']} 个",
                delta=f"滞销 {metrics['slow_moving_count']} 个", delta_color="off")

trend = to_df(analysis.get_trend(freq, **f))
if not show_empty(trend, "当前筛选条件下暂无销售数据。"):
    st.plotly_chart(
        line_trend(trend, "period", ["sales_amount", "profit", "sales_qty"],
                   f"{freq}度销售额 / 毛利 / 销量趋势"),
        use_container_width=True, config=CHART_CONFIG,
    )

c1, c2 = st.columns([3, 2])
cat = to_df(analysis.get_category_sales(**f))
with c1:
    if not cat.empty:
        st.plotly_chart(bar_chart(cat, "category", "sales_amount", "各分类销售额"),
                        use_container_width=True, config=CHART_CONFIG)
with c2:
    stock_cat = to_df(analysis.get_category_stock_value())
    if not stock_cat.empty:
        st.plotly_chart(pie_chart(stock_cat, "category", "value", "库存价值占比"),
                        use_container_width=True, config=CHART_CONFIG)

st.subheader("📋 重点商品清单")
tabs = st.tabs(["🔥 热销商品", "⚠️ 低库存", "💸 低毛利 / 亏损"])
with tabs[0]:
    top = to_df(analysis.get_top_products(10, f["date_from"], f["date_to"],
                                          f["category"], f["supplier_id"], f["store"]))
    styled_table(top)
with tabs[1]:
    from utils.inventory_service import get_alerts
    low = to_df(get_alerts("低库存"))
    styled_table(low, status_col="stock_status")
with tabs[2]:
    lm = to_df(analysis.get_low_margin_products(**f))
    styled_table(lm, status_col="profit_tag")

with st.expander("🏬 门店销售对比", expanded=False):
    stores = to_df(analysis.get_store_sales(**f))
    styled_table(stores)
