"""商品管理：增删改查、筛选、批量编辑、导入导出与删除约束检查。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from utils import product_service as ps
from utils.supplier_service import supplier_options
from utils.ui import bootstrap, download_button, require_admin, show_empty, styled_table, to_df

st.set_page_config(page_title="商品管理", page_icon="📦", layout="wide")
role = bootstrap()
st.title("📦 商品管理")

# ---------------- 筛选 ----------------
with st.expander("🔎 商品筛选", expanded=True):
    c1, c2, c3 = st.columns(3)
    keyword = c1.text_input("名称 / 编号 / 规格")
    categories = c2.selectbox("分类", ["全部"] + ps.get_categories(), key="p_cat")
    opts = supplier_options()
    supplier_id = c3.selectbox(
        "供应商", ["全部"] + [o[1] for o in opts],
        format_func=lambda x: "全部" if x == "全部" else dict(opts).get(x, x), key="p_sup")

c4, c5, c6, c7 = st.columns(4)
stock_status = c4.selectbox(
    "库存 / 效期状态", ["全部", "低库存", "正常", "高库存", "临期", "过期", "库存异常", "停用"])
min_price = c5.number_input("最低售价", min_value=0.0, value=0.0)
max_price = c6.number_input("最高售价", min_value=0.0, value=0.0)
min_margin = c7.number_input("最低毛利率(%)", min_value=0.0, value=0.0)

rows = ps.list_products(
    keyword, categories, supplier_id, stock_status,
    min_price or None, max_price or None, min_margin or None,
)
df = to_df(rows)
st.caption(f"共查询到 {len(df)} 个商品")

# ---------------- 可编辑表格 ----------------
st.subheader("📝 商品列表（可编辑）")
if not show_empty(df):
    editable_cols = ["name", "category", "spec", "unit", "purchase_price",
                     "sale_price", "stock", "safety_stock", "status", "remark"]
    view = df[["product_id"] + editable_cols].copy()
    disabled = [c for c in view.columns if c != "product_id"] if not require_admin(role) else ["product_id"]
    edited = st.data_editor(
        view, use_container_width=True, hide_index=True, disabled=disabled,
        column_config={
            "product_id": "商品编号", "name": "商品名称", "category": "分类",
            "spec": "规格", "unit": "单位", "purchase_price": "进价",
            "sale_price": "售价", "stock": "库存", "safety_stock": "安全库存",
            "status": st.column_config.SelectboxColumn("状态", options=["在售", "停用"]),
            "remark": "备注",
        }, key="product_editor",
    )
    if can := require_admin(role):
        if st.button("保存表格修改", type="primary"):
            changed = 0
            for _, r in edited.iterrows():
                payload = {c: r[c] for c in editable_cols}
                ok, msg = ps.update_product(r["product_id"], payload)
                if ok:
                    changed += 1
                else:
                    st.toast(f"{r['product_id']}: {msg}", icon="⚠️")
            st.success(f"已保存 {changed} 个商品的修改")
            st.rerun()

# ---------------- 新增商品 ----------------
with st.expander("➕ 新增商品", expanded=False):
    if require_admin(role):
        with st.form("add_product_form"):
            c1, c2, c3 = st.columns(3)
            pid = c1.text_input("商品编号 *")
            name = c2.text_input("商品名称 *")
            category = c3.selectbox("分类", ps.get_categories() or ["未分类"])
            c4, c5, c6 = st.columns(3)
            spec = c4.text_input("规格")
            unit = c5.text_input("单位", "瓶")
            sup = c6.selectbox("供应商", [""] + [o[1] for o in opts])
            c7, c8, c9 = st.columns(3)
            pp = c7.number_input("进价", min_value=0.0, step=0.1)
            sp = c8.number_input("售价", min_value=0.0, step=0.1)
            stock = c9.number_input("当前库存", min_value=0, step=1)
            c10, c11, c12 = st.columns(3)
            safety = c10.number_input("安全库存", min_value=0, step=1)
            shelf = c11.number_input("保质期(天)", min_value=1, value=365)
            pdate = c12.date_input("生产日期")
            idate = st.date_input("入库时间")
            status = st.selectbox("商品状态", ["在售", "停用"])
            remark = st.text_input("备注")
            if st.form_submit_button("添加商品", type="primary"):
                ok, msg = ps.add_product({
                    "product_id": pid, "name": name, "category": category, "spec": spec,
                    "unit": unit, "supplier_id": sup, "purchase_price": pp, "sale_price": sp,
                    "stock": stock, "safety_stock": safety, "shelf_life_days": shelf,
                    "production_date": pdate.isoformat(), "inbound_date": idate.isoformat(),
                    "status": status, "remark": remark,
                })
                (st.success if ok else st.error)(msg)
                if ok:
                    st.rerun()

# ---------------- 删除 / 停用 ----------------
with st.expander("🗑️ 删除或停用商品", expanded=False):
    if require_admin(role) and not df.empty:
        choice = st.selectbox("选择商品", options=df["product_id"].tolist(),
                              format_func=lambda x: f"{x} - {df.loc[df['product_id']==x,'name'].iloc[0]}")
        c1, c2 = st.columns(2)
        if c1.button("设为停用", use_container_width=True):
            ok, msg = ps.set_product_status(choice, "停用")
            (st.success if ok else st.error)(msg)
            st.rerun()
        if c2.button("物理删除", use_container_width=True):
            st.session_state["confirm_delete_pid"] = choice
        if st.session_state.get("confirm_delete_pid") == choice:
            st.warning(f"确认删除商品 {choice}？此操作不可恢复。")
            if st.button("✅ 确认删除", type="primary"):
                ok, msg = ps.delete_product(choice)
                (st.success if ok else st.error)(msg)
                st.session_state.pop("confirm_delete_pid", None)
                st.rerun()

# ---------------- 导入导出 ----------------
st.subheader("📁 导入与导出")
ic1, ic2 = st.columns(2)
with ic1:
    up = st.file_uploader("上传商品 CSV / Excel", type=["csv", "xlsx"], key="p_upload")
    if up is not None and require_admin(role):
        try:
            upload_df = pd.read_csv(up) if up.name.endswith(".csv") else pd.read_excel(up)
            st.caption(f"已读取 {len(upload_df)} 行，必填列：product_id, name, category, purchase_price, sale_price, stock, safety_stock")
            if st.button("校验并导入", type="primary"):
                ok, errors = ps.import_products(upload_df.to_dict("records"))
                st.success(f"成功导入 {ok} 行")
                for e in errors[:20]:
                    st.error(e)
                if ok:
                    st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"文件解析失败：{exc}")
with ic2:
    download_button(df, "商品数据.csv", "导出商品数据 CSV")
