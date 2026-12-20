"""
超市库存与销售管理系统 - 主入口（Streamlit 多页面应用首页）。

运行：streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st

from utils.analysis import get_dashboard_metrics
from utils.database import row_count
from utils.init_data import initialize_mock_data
from utils.ui import bootstrap, to_df

st.set_page_config(
    page_title="超市库存与销售管理系统",
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="expanded",
)

role = bootstrap()

st.title("🛒 超市库存与销售管理系统")
st.markdown(
    "面向课程设计与实训展示的一体化经营管理系统："
    "覆盖 **商品 / 供应商 / 采购 / 销售 / 库存 / 分析 / 报告 / 备份** 全流程，"
    "数据使用 SQLite 持久化，刷新页面不会丢失。"
)

# ---------------------------------------------------------------------------
# 快速开始
# ---------------------------------------------------------------------------
with st.container(border=True):
    st.subheader("🚀 快速开始")
    c1, c2, c3 = st.columns([2, 2, 3])
    with c1:
        st.markdown("**第 1 步：初始化模拟数据**")
        if st.button("一键生成模拟数据", type="primary", use_container_width=True,
                     help="30 商品 / 8 供应商 / 100 采购单 / 300 销售单，含低库存与临期场景"):
            result = initialize_mock_data(reset=True)
            st.success(f"模拟数据生成完成：{result}")
            st.rerun()
    with c2:
        st.markdown("**第 2 步：浏览经营看板**")
        if st.button("查看经营看板", use_container_width=True):
            st.switch_page("pages/1_📊_经营看板.py")
    with c3:
        st.markdown("**第 3 步：演示与答辩**")
        st.caption("左侧切换 11 个功能页面；先登录管理员（admin123）可演示增删改。")

# ---------------------------------------------------------------------------
# 数据概览
# ---------------------------------------------------------------------------
st.subheader("📌 系统数据概览")
if row_count("products") == 0:
    st.info("数据库当前为空。点击上方按钮生成模拟数据，即可体验全部功能。")
else:
    m = get_dashboard_metrics()
    cols = st.columns(4)
    cards = [
        ("商品总数", f"{m['product_count']}", "个"),
        ("库存总价值", f"¥{m['inventory_value']:,.2f}", ""),
        ("本月销售额", f"¥{m['month_sales']:,.2f}", ""),
        ("本月毛利", f"¥{m['month_profit']:,.2f}", ""),
    ]
    for col, (label, value, delta) in zip(cols, cards):
        col.metric(label, value, delta)

# ---------------------------------------------------------------------------
# 功能导航
# ---------------------------------------------------------------------------
st.subheader("🧩 功能模块")
features = [
    ("📊 经营看板", "核心指标、趋势图、分类占比、风险清单"),
    ("📦 商品管理", "增删改查、导入导出、删除约束检查"),
    ("🏢 供应商管理", "供应商档案、供货表现、采购金额"),
    ("📥 采购入库", "多商品采购单、库存自动增加、流水记录"),
    ("💰 销售出库", "多商品销售、折扣、退货、毛利核算"),
    ("⚠️ 库存预警", "低库存 / 临期 / 过期 / 积压识别"),
    ("📈 销售分析", "趋势、Top榜、支付方式、门店统计"),
    ("💹 利润分析", "毛利结构、ABC 分类、盈亏平衡提示"),
    ("🛒 补货建议", "历史均值预测 + 智能补货量计算"),
    ("📝 经营报告", "一键生成 Markdown / HTML 分析报告"),
    ("📁 数据导入导出", "CSV/Excel 校验导入、数据库备份恢复"),
]
tabs = st.tabs(["基础业务", "分析决策", "数据与报告"])
tab_sets = [features[:5], features[5:9], features[9:]]
for tab, items in zip(tabs, tab_sets):
    with tab:
        for i in range(0, len(items), 3):
            cols = st.columns(3)
            for col, (name, desc) in zip(cols, items[i:i + 3]):
                with col.container(border=True):
                    st.markdown(f"**{name}**")
                    st.caption(desc)

with st.expander("ℹ️ 演示身份与说明", expanded=False):
    st.markdown(
        "- 管理员密码：`admin123`（可增删改）；普通用户：`user123`（只读）；不做登录也可浏览统计。\n"
        "- 所有业务数据保存在 `data/supermarket.db`，Streamlit Cloud 重启后可能重置，"
        "请在云端重新点击“一键生成模拟数据”。\n"
        "- 销量预测采用可解释的规则法：近 30 天历史日均销量 × 趋势系数，算法说明见“补货建议”页面。"
    )
