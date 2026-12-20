"""销售分析：趋势、分类、占比、热销/滞销、毛利分布、支付与门店分析。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from utils import analysis, inventory_service as inv
from utils.ui import bootstrap, common_filters, show_empty, styled_table, to_df
from utils.visualization import (
    CHART_CONFIG, bar_chart, line_trend, margin_distribution, pie_chart, top_bar,
)

st.set_page_config(page_title="销售分析", page_icon="📈", layout="wide")
bootstrap()
st.title("📈 销售分析")

f = common_filters("sales_analysis")
freq = st.radio("统计粒度", ["日", "月"], horizontal=True, key="sa_freq")

trend = to_df(analysis.get_trend(freq, **f))
if not show_empty(trend, "当前筛选条件下暂无销售数据。"):
    st.plotly_chart(line_trend(trend, "period", ["sales_amount", "sales_qty", "profit"],
                               f"{freq}度销售趋势"),
                    use_container_width=True, config=CHART_CONFIG)

c1, c2 = st.columns(2)
cat = to_df(analysis.get_category_sales(**f))
with c1:
    if not cat.empty:
        st.plotly_chart(bar_chart(cat, "category", "sales_amount", "商品分类销售额"),
                        use_container_width=True, config=CHART_CONFIG)
with c2:
    if not cat.empty:
        st.plotly_chart(pie_chart(cat, "category", "sales_amount", "商品分类销售占比"),
                        use_container_width=True, config=CHART_CONFIG)

c3, c4 = st.columns(2)
top = to_df(analysis.get_top_products(10, f["date_from"], f["date_to"],
                                      f["category"], f["supplier_id"], f["store"]))
with c3:
    if not top.empty:
        st.plotly_chart(top_bar(top, "name", "sales_qty", "热销商品 Top 10（按销量）"),
                        use_container_width=True, config=CHART_CONFIG)
with c4:
    slow = to_df(analysis.get_slow_products(30))
    st.plotly_chart(top_bar(slow, "name", "stock", "滞销商品排行（库存占用）"),
                    use_container_width=True, config=CHART_CONFIG)

c5, c6 = st.columns(2)
low = to_df(analysis.get_low_margin_products(**f))
with c5:
    if not low.empty:
        st.plotly_chart(margin_distribution(low, "name", "margin_rate", "商品毛利率分布"),
                        use_container_width=True, config=CHART_CONFIG)
with c6:
    pay = to_df(analysis.get_payment_share(**f))
    if not pay.empty:
        st.plotly_chart(pie_chart(pay, "payment", "sales_amount", "支付方式占比"),
                        use_container_width=True, config=CHART_CONFIG)

c7, c8 = st.columns(2)
with c7:
    sup = to_df(analysis.get_supplier_purchase())
    if not sup.empty:
        st.plotly_chart(bar_chart(sup, "supplier", "amount", "供应商采购金额对比"),
                        use_container_width=True, config=CHART_CONFIG)
with c8:
    stores = to_df(analysis.get_store_sales(**f))
    if not stores.empty:
        st.plotly_chart(bar_chart(stores, "store", "sales_amount", "门店销售额对比"),
                        use_container_width=True, config=CHART_CONFIG)

with st.expander("📋 滞销商品明细", expanded=False):
    styled_table(slow)
