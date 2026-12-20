"""利润分析：毛利结构、ABC 分类、亏损识别、盈亏平衡与定价建议。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from utils import analysis
from utils.database import query
from utils.ui import bootstrap, common_filters, show_empty, styled_table, to_df
from utils.visualization import CHART_CONFIG, bar_chart, profit_scatter

st.set_page_config(page_title="利润分析", page_icon="💹", layout="wide")
bootstrap()
st.title("💹 利润与成本分析")

f = common_filters("profit")
s = analysis.get_profit_summary(**f)
c1, c2, c3, c4 = st.columns(4)
c1.metric("销售额", f"¥{s['sales_amount']:,.2f}")
c2.metric("销售成本", f"¥{s['cost_amount']:,.2f}")
c3.metric("毛利", f"¥{s['profit']:,.2f}")
c4.metric("毛利率", f"{s['margin_rate']:.2%}")

st.subheader("📊 利润结构")
category = to_df(analysis.get_category_sales(**f))
if not category.empty:
    st.plotly_chart(bar_chart(category, "category", "profit", "各分类毛利"),
                    use_container_width=True, config=CHART_CONFIG)

low = to_df(analysis.get_low_margin_products(**f))
if not low.empty:
    st.plotly_chart(profit_scatter(low, "销量 vs 毛利（气泡大小=销售额，颜色=毛利率）"),
                    use_container_width=True, config=CHART_CONFIG)

st.subheader("🏷️ 商品利润明细")
tabs = st.tabs(["高毛利商品", "低毛利 / 亏损", "高销量低利润", "ABC 分类"])
with tabs[0]:
    high = low.sort_values("margin_rate", ascending=False).head(15)
    styled_table(high, status_col="profit_tag")
with tabs[1]:
    styled_table(low.sort_values("profit").head(20), status_col="profit_tag")
with tabs[2]:
    hv = low[(low["sales_qty"] >= low["sales_qty"].median()) &
             (low["margin_rate"] < 0.15)] if not low.empty else low
    styled_table(hv.sort_values("sales_qty", ascending=False))
with tabs[3]:
    abc = to_df(analysis.get_abc_classification(**f))
    styled_table(abc[["product_id", "name", "sales_amount", "share", "cumulative", "abc"]].head(30))
    st.caption("A 类：累计销售额占比 ≤70%；B 类：≤90%；C 类：其余。")

st.subheader("🧮 盈亏平衡与定价建议")
b1, b2 = st.columns(2)
fixed_cost = b1.number_input("月固定成本（元）", value=20000, step=1000)
target_margin = b2.slider("目标毛利率", 0.1, 0.6, 0.3, 0.01)
if s["margin_rate"] > 0:
    need = fixed_cost / s["margin_rate"]
    st.info(f"按当前毛利率 {s['margin_rate']:.2%}，盈亏平衡所需月销售额约 **¥{need:,.2f}**；"
            f"当前筛选期销售额 ¥{s['sales_amount']:,.2f}。")
else:
    st.warning("当前毛利率非正数，无法计算盈亏平衡点，请先调整定价或成本。")

products = to_df(query("SELECT product_id,name,purchase_price,sale_price,category FROM products"))
if not products.empty:
    products["建议售价"] = (products["purchase_price"] / (1 - target_margin)).round(2)
    products["调价建议"] = products.apply(
        lambda r: "提高售价" if r["建议售价"] > r["sale_price"] * 1.02
        else ("可降价促销" if r["建议售价"] < r["sale_price"] * 0.9 else "保持"), axis=1
    )
    with st.expander("查看全部商品定价建议", expanded=False):
        styled_table(products)
