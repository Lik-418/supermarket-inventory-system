"""供应商管理：档案维护、供货表现、采购金额统计与导入导出。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from utils import supplier_service as ss
from utils.ui import bootstrap, download_button, require_admin, show_empty, styled_table

st.set_page_config(page_title="供应商管理", page_icon="🏢", layout="wide")
role = bootstrap()
st.title("🏢 供应商管理")

c1, c2 = st.columns([2, 1])
keyword = c1.text_input("搜索编号 / 名称 / 联系人")
status = c2.selectbox("合作状态", ["全部", "合作中", "终止合作"])
rows = ss.list_suppliers(keyword, status)
df = pd.DataFrame(rows)
st.caption(f"共 {len(df)} 个供应商")

if not show_empty(df):
    styled_table(df[[
        "supplier_id", "name", "contact_person", "phone", "payment_method",
        "product_count", "purchase_amount", "last_purchase_date", "performance", "status",
    ]], status_col="performance")

with st.expander("➕ 新增供应商", expanded=False):
    if require_admin(role):
        with st.form("add_supplier"):
            a, b, c = st.columns(3)
            sid = a.text_input("供应商编号 *")
            name = b.text_input("供应商名称 *")
            contact = c.text_input("联系人")
            d, e, f = st.columns(3)
            phone = d.text_input("电话")
            addr = e.text_input("地址")
            pay = f.selectbox("付款方式", ["月结 30 天", "月结 15 天", "货到付款", "预付 30%", "周结"])
            st_status = st.selectbox("合作状态", ["合作中", "终止合作"])
            remark = st.text_input("备注")
            if st.form_submit_button("添加", type="primary"):
                ok, msg = ss.add_supplier({
                    "supplier_id": sid, "name": name, "contact_person": contact, "phone": phone,
                    "address": addr, "payment_method": pay, "status": st_status, "remark": remark,
                })
                (st.success if ok else st.error)(msg)
                if ok:
                    st.rerun()

with st.expander("✏️ 编辑 / 删除 / 状态变更", expanded=False):
    if require_admin(role) and not df.empty:
        sid = st.selectbox("选择供应商", df["supplier_id"].tolist())
        old = ss.get_supplier(sid)
        with st.form("edit_supplier"):
            a, b = st.columns(2)
            name = a.text_input("名称", old["name"] or "")
            contact = b.text_input("联系人", old["contact_person"] or "")
            phone = a.text_input("电话", old["phone"] or "")
            addr = b.text_input("地址", old["address"] or "")
            pay = a.text_input("付款方式", old["payment_method"] or "")
            stt = b.selectbox("合作状态", ["合作中", "终止合作"],
                              index=0 if old["status"] == "合作中" else 1)
            if st.form_submit_button("保存修改", type="primary"):
                ok, msg = ss.update_supplier(sid, {
                    "name": name, "contact_person": contact, "phone": phone,
                    "address": addr, "payment_method": pay, "status": stt,
                })
                (st.success if ok else st.error)(msg)
                if ok:
                    st.rerun()
        x, y = st.columns(2)
        if x.button("终止合作", use_container_width=True):
            ok, msg = ss.set_supplier_status(sid, "终止合作")
            (st.success if ok else st.error)(msg)
            st.rerun()
        if y.button("删除供应商", use_container_width=True):
            ok, msg = ss.delete_supplier(sid)
            (st.success if ok else st.error)(msg)
            st.rerun()

st.subheader("📁 导入与导出")
ic1, ic2 = st.columns(2)
with ic1:
    up = st.file_uploader("上传供应商 CSV / Excel", type=["csv", "xlsx"])
    if up is not None and require_admin(role):
        try:
            udf = pd.read_csv(up) if up.name.endswith(".csv") else pd.read_excel(up)
            if st.button("校验并导入供应商", type="primary"):
                ok, errors = ss.import_suppliers(udf.to_dict("records"))
                st.success(f"成功导入 {ok} 行")
                for e in errors[:20]:
                    st.error(e)
                if ok:
                    st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"文件解析失败：{exc}")
with ic2:
    download_button(df, "供应商数据.csv", "导出供应商数据 CSV")
