"""
公共 UI 组件：权限演示、筛选栏、状态标签、DataFrame 导出等。

所有页面统一调用本模块，保证交互风格与筛选口径一致。
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from utils.database import init_db, row_count
from utils.product_service import get_categories
from utils.supplier_service import supplier_options

ADMIN_PASSWORD = "admin123"
USER_PASSWORD = "user123"
STORES = ["全部", "总店", "城东分店", "城西分店"]


def bootstrap() -> str:
    """页面初始化：建库 + 侧边栏权限演示，返回当前角色。"""
    init_db()
    if "role" not in st.session_state:
        st.session_state.role = "访客"
    if "cart" not in st.session_state:
        st.session_state.cart = []
    if "so_cart" not in st.session_state:
        st.session_state.so_cart = []

    with st.sidebar:
        st.title("🛒 超市管理系统")
        st.caption("库存 · 销售 · 利润 · 决策")
        st.divider()
        st.markdown("### 🔐 演示权限")
        role = st.session_state.role
        if role == "管理员":
            st.success("当前身份：管理员（可增删改）")
            if st.button("退出登录", use_container_width=True):
                st.session_state.role = "访客"
                st.rerun()
        else:
            st.info("当前身份：访客 / 普通用户（只读）")
            pwd = st.text_input("演示密码", type="password", key="demo_pwd",
                                help="管理员 admin123；普通用户 user123")
            col1, col2 = st.columns(2)
            if col1.button("登录", use_container_width=True):
                if pwd == ADMIN_PASSWORD:
                    st.session_state.role = "管理员"
                    st.success("管理员登录成功")
                    st.rerun()
                elif pwd == USER_PASSWORD:
                    st.session_state.role = "普通用户"
                    st.success("普通用户登录成功")
                    st.rerun()
                else:
                    st.error("密码错误")
            if col2.button("游客模式", use_container_width=True):
                st.session_state.role = "访客"
                st.rerun()
        st.divider()
        st.caption(f"商品 {row_count('products')} · 采购 {row_count('purchase_orders')} · 销售 {row_count('sales_orders')}")
        st.caption("提示：首次使用请先到“数据导入导出”一键初始化模拟数据。")
    return st.session_state.role


def can_edit(role: str) -> bool:
    """管理员可增删改，其他角色只读。"""
    return role == "管理员"


def require_admin(role: str) -> bool:
    """在页面上显示权限提示；返回是否有写权限。"""
    if can_edit(role):
        return True
    st.warning("🔒 当前为只读模式。请在左侧输入管理员密码 admin123 后执行增删改操作。")
    return False


def to_df(rows: list[dict]) -> pd.DataFrame:
    """将 list[dict] 转为 DataFrame，空数据也返回带列的空表。"""
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def badge(text: str, status: str) -> str:
    """返回带颜色的 HTML 标签，用于表格中的状态列。"""
    colors = {
        "低库存": ("#fff3cd", "#856404"), "紧急": ("#f8d7da", "#842029"),
        "高": ("#f8d7da", "#842029"), "中": ("#fff3cd", "#856404"),
        "正常": ("#d1e7dd", "#0f5132"), "在售": ("#d1e7dd", "#0f5132"),
        "合作中": ("#d1e7dd", "#0f5132"), "已完成": ("#d1e7dd", "#0f5132"),
        "临期": ("#fff3cd", "#856404"), "过期": ("#f8d7da", "#842029"),
        "停用": ("#e2e3e5", "#414665"), "终止合作": ("#e2e3e5", "#414665"),
        "已退货": ("#e2e3e5", "#414665"), "亏损": ("#f8d7da", "#842029"),
        "低毛利": ("#fff3cd", "#856404"), "高库存": ("#cff4fc", "#055160"),
        "库存异常": ("#f8d7da", "#842029"), "优秀": ("#d1e7dd", "#0f5132"),
        "良好": ("#cff4fc", "#055160"), "一般": ("#fff3cd", "#856404"),
    }
    bg, fg = colors.get(status, ("#eef2f7", "#334155"))
    return (f"<span style='background:{bg};color:{fg};padding:2px 8px;border-radius:10px;"
            f"font-size:12px;white-space:nowrap'>{text}</span>")


def common_filters(prefix: str = "main", with_category: bool = True,
                   with_supplier: bool = True, with_store: bool = True) -> dict:
    """统一筛选栏：日期范围、分类、供应商、门店。结果存入 session_state。"""
    today = date.today()
    default_from = today - timedelta(days=90)
    with st.expander("🔎 筛选条件", expanded=False):
        c1, c2 = st.columns(2)
        date_from = c1.date_input("开始日期", value=default_from, key=f"{prefix}_from")
        date_to = c2.date_input("结束日期", value=today, key=f"{prefix}_to")
        c3, c4, c5 = st.columns(3)
        category = "全部"
        supplier_id = "全部"
        store = "全部"
        if with_category:
            category = c3.selectbox("商品分类", ["全部"] + get_categories(), key=f"{prefix}_cat")
        if with_supplier:
            opts = supplier_options()
            supplier_id = c4.selectbox(
                "供应商", ["全部"] + [o[1] for o in opts],
                format_func=lambda x: "全部" if x == "全部" else dict(opts).get(x, x),
                key=f"{prefix}_sup")
        if with_store:
            store = c5.selectbox("门店", STORES, key=f"{prefix}_store")
    filters = {
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "category": category,
        "supplier_id": supplier_id,
        "store": store,
    }
    st.session_state[f"{prefix}_filters"] = filters
    return filters


def show_empty(df: pd.DataFrame, message: str = "暂无数据，请先初始化模拟数据或调整筛选条件。") -> bool:
    if df is None or df.empty:
        st.info(message)
        return True
    return False


def download_button(df: pd.DataFrame, filename: str, label: str = "导出 CSV") -> None:
    """提供 UTF-8 BOM 的 CSV 下载，Excel 打开中文不乱码。"""
    if df is None or df.empty:
        st.info("没有可导出的数据")
        return
    data = df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(label, data=data, file_name=filename, mime="text/csv",
                       use_container_width=True)


def styled_table(df: pd.DataFrame, status_col: str | None = None, height: int = 420) -> None:
    """展示带状态色标签的表格。"""
    if show_empty(df):
        return
    view = df.copy()
    if status_col and status_col in view.columns:
        view[status_col] = view[status_col].apply(
            lambda v: badge(str(v), str(v))
        )
    st.markdown(view.to_html(escape=False, index=False), unsafe_allow_html=True)
    st.caption(f"共 {len(view)} 条记录")
