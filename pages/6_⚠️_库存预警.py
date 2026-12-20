"""库存预警：低库存 / 高库存 / 临期 / 过期识别、周转分析与库存流水。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from utils import inventory_service as inv
from utils.database import query
from utils.product_service import product_options
from utils.ui import bootstrap, download_button, require_admin, show_empty, styled_table, to_df
from utils.visualization import CHART_CONFIG, turnover_bar

st.set_page_config(page_title="库存预警", page_icon="⚠️", layout="wide")
role = bootstrap()
st.title("⚠️ 库存管理与预警")

overview = to_df(inv.get_inventory_overview())
if overview.empty:
    st.info("暂无商品数据，请先初始化模拟数据。")
    st.stop()

cols = st.columns(4)
status_counts = overview["stock_status"].value_counts().to_dict()
for col, key, label in zip(cols, ["低库存", "临期", "过期", "高库存"],
                           ["低库存", "临期商品", "过期商品", "高库存/积压"]):
    col.metric(label, f"{status_counts.get(key, 0)} 个")

st.subheader("📦 库存总览")
alert_type = st.selectbox("库存状态筛选", ["全部", "低库存", "高库存", "临期", "过期", "库存异常", "正常"])
filtered = inv.get_alerts(alert_type) if alert_type != "全部" else overview.to_dict("records")
fdf = to_df(filtered)
view_cols = ["product_id", "name", "category", "stock", "safety_stock", "purchase_price",
             "inventory_value", "sold_30d", "days_of_cover", "stock_status", "expiry_date"]
if not show_empty(fdf):
    styled_table(fdf[[c for c in view_cols if c in fdf.columns]], status_col="stock_status")

st.subheader("🔄 库存周转分析（近 90 天）")
turn = to_df(inv.get_inventory_turnover(90))
if not turn.empty:
    styled_table(turn[["product_id", "name", "stock", "sold_qty", "cogs",
                       "avg_inventory", "turnover_times", "turnover_days"]].head(30))
    st.plotly_chart(turnover_bar(turn, "库存周转天数（越大周转越慢）"),
                    use_container_width=True, config=CHART_CONFIG)
    st.caption("说明：平均库存 ≈ 当前库存 + 区间销量 / 2，为简化近似算法，适合演示与横向对比。")

st.subheader("📜 库存流水")
c1, c2, c3 = st.columns(3)
pid_filter = c1.selectbox("商品", ["全部"] + [o[1] for o in product_options()],
                          format_func=lambda x: "全部" if x == "全部" else x.split(" - ")[0])
type_filter = c2.selectbox("变动类型", ["全部", "采购入库", "销售出库", "退货入库", "手工调整", "采购撤销"])
date_filter = c3.date_input("起始日期")
logs = to_df(inv.get_inventory_logs(
    pid_filter, type_filter, date_filter.isoformat() if date_filter else None,
))
styled_table(logs)

with st.expander("🛠️ 手工调整库存（管理员）", expanded=False):
    if require_admin(role):
        pmap = dict(product_options())
        adj_pid = st.selectbox("选择商品", [o[1] for o in product_options()],
                               format_func=lambda x: pmap.get(x, x), key="adj_pid")
        change = st.number_input("调整数量（正数入库 / 负数出库）", value=0, step=1)
        reason = st.text_input("调整原因")
        if st.button("提交调整", type="primary"):
            ok, msg = inv.adjust_stock(adj_pid, change, "管理员", reason)
            (st.success if ok else st.error)(msg)
            st.rerun()

st.subheader("📁 导出预警清单")
d1, d2, d3 = st.columns(3)
with d1:
    download_button(to_df(inv.get_alerts("低库存")), "低库存清单.csv", "导出低库存清单")
with d2:
    download_button(to_df(inv.get_alerts("临期")), "临期商品清单.csv", "导出临期清单")
with d3:
    download_button(to_df(inv.get_alerts("过期")), "过期商品清单.csv", "导出过期清单")
