"""补货建议：基于历史平均销量的规则预测与智能补货量计算。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from utils.database import query
from utils.forecast import predict_all, predict_demand
from utils.inventory_service import get_replenishment_suggestions
from utils.ui import bootstrap, download_button, show_empty, styled_table, to_df
from utils.visualization import CHART_CONFIG, forecast_chart

st.set_page_config(page_title="补货建议", page_icon="🛒", layout="wide")
bootstrap()
st.title("🛒 智能补货建议")

with st.expander("🧠 预测算法说明（规则法，可解释）", expanded=True):
    st.markdown(
        "1. 取近 **N 天**内状态为“正常”的销售明细，按商品汇总销量；\n"
        "2. 基础日均销量 = 窗口期总销量 ÷ N；\n"
        "3. 将窗口期对半切分，近半段日均记为 A，远半段日均记为 B；\n"
        "4. 趋势系数 = `clip(1 + (A - B) / max(B, 1) × 0.5, 0.7, 1.3)`；\n"
        "5. 预测需求 = 基础日均销量 × 预测天数 × 趋势系数（向上取整）；\n"
        "6. **建议补货量 = 预测需求 + 安全库存 - 当前库存**（不小于 0）。\n\n"
        "> 该方法无需机器学习依赖、计算透明，适合课程答辩讲解；"
        "若需更高精度，可在 forecast.py 中替换为时间序列模型。"
    )

c1, c2 = st.columns(2)
horizon = c1.slider("预测天数", 1, 30, 7)
window = c2.slider("历史窗口天数", 7, 90, 30)

suggestions = to_df(get_replenishment_suggestions(horizon, window))
st.subheader(f"📋 未来 {horizon} 天补货建议（共 {len(suggestions)} 项）")
if not show_empty(suggestions, "当前没有需要补货的商品。"):
    styled_table(suggestions[[
        "product_id", "name", "category", "stock", "safety_stock", "base_daily",
        "trend", "trend_factor", "predicted_qty", "suggest_qty", "urgency", "estimate_cost",
    ]], status_col="urgency")
    st.caption(f"预计补货总成本：¥{suggestions['estimate_cost'].sum():,.2f}")
    download_button(suggestions, "补货建议清单.csv", "导出补货建议清单")

st.subheader("📈 单品预测明细")
pmap = {r["product_id"]: r["name"] for r in query("SELECT product_id,name FROM products")}
pid = st.selectbox("选择商品", list(pmap.keys()), format_func=lambda x: f"{x} - {pmap[x]}")
pred = predict_demand(pid, horizon, window)
k1, k2, k3, k4 = st.columns(4)
k1.metric("历史窗口销量", pred["history_total"])
k2.metric("基础日均销量", pred["base_daily"])
k3.metric("趋势", pred["trend"], delta=f"系数 {pred['trend_factor']}")
k4.metric("预测需求", f"{pred['predicted_qty']} 件")

start = (pd.Timestamp.today() - pd.Timedelta(days=window - 1)).strftime("%Y-%m-%d")
history = to_df(query(
    "SELECT so.sale_date AS period, SUM(si.quantity) AS qty FROM sales_items si "
    "JOIN sales_orders so ON si.order_id=so.order_id "
    "WHERE si.product_id=? AND so.status='正常' AND so.sale_date>=? "
    "GROUP BY so.sale_date ORDER BY so.sale_date", (pid, start)
))
future = pd.DataFrame({
    "period": [f"+{i + 1}天" for i in range(horizon)],
    "qty": [round(pred["base_daily"] * pred["trend_factor"], 1)] * horizon,
})
st.plotly_chart(forecast_chart(history, future, f"{pmap[pid]} 历史销量与预测需求"),
                use_container_width=True, config=CHART_CONFIG)

with st.expander("📋 全部商品预测明细", expanded=False):
    allp = to_df(predict_all(horizon, window))
    styled_table(allp[["product_id", "name", "category", "stock", "safety_stock",
                       "base_daily", "trend", "predicted_qty"]])
