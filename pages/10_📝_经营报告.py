"""智能经营报告：基于当前筛选条件动态生成 Markdown / HTML 报告。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from utils.report_generator import (
    generate_report, get_report_filename, markdown_to_html,
)
from utils.ui import bootstrap, common_filters

st.set_page_config(page_title="经营报告", page_icon="📝", layout="wide")
bootstrap()
st.title("📝 智能经营报告")

st.markdown(
    "报告内容全部来自数据库实时聚合：销售概况、利润概况、热销/滞销商品、"
    "库存风险、补货建议与经营改进建议。筛选条件会同步影响报告中的数字。"
)
f = common_filters("report")

if st.button("生成经营分析报告", type="primary"):
    st.session_state.report_md = generate_report(**f)
    st.success("报告已生成")

md = st.session_state.get("report_md", "")
if md:
    tabs = st.tabs(["📄 Markdown 预览", "🌐 HTML 预览", "📥 导出"])
    with tabs[0]:
        st.markdown(md)
    with tabs[1]:
        st.components.v1.html(markdown_to_html(md), height=900, scrolling=True)
    with tabs[2]:
        st.download_button("下载 Markdown 报告", data=md.encode("utf-8"),
                           file_name=get_report_filename("md"), mime="text/markdown",
                           use_container_width=True)
        html = markdown_to_html(md)
        st.download_button("下载 HTML 报告", data=html.encode("utf-8"),
                           file_name=get_report_filename("html"), mime="text/html",
                           use_container_width=True)
else:
    st.info("点击上方按钮生成报告。")
