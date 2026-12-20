"""
智能经营报告生成模块。

报告中所有数字均来自数据库实时聚合，不使用硬编码；
支持导出 Markdown 与 HTML 两种格式。
"""

from __future__ import annotations

import html
import re
from datetime import date

from utils import analysis
from utils.database import query


def _money(value) -> str:
    return f"¥{float(value or 0):,.2f}"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return "_暂无数据_"
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def generate_report(
    date_from: str | None = None,
    date_to: str | None = None,
    category: str = "全部",
    supplier_id: str = "全部",
    store: str = "全部",
) -> str:
    """根据当前筛选条件生成经营分析报告（Markdown）。"""
    filters = dict(date_from=date_from, date_to=date_to, category=category,
                   supplier_id=supplier_id, store=store)
    m = analysis.get_dashboard_metrics(**filters)
    summary = analysis.get_profit_summary(**filters)
    top = analysis.get_top_products(10, date_from, date_to, category, supplier_id, store)
    slow = analysis.get_slow_products(30)
    low_margin = analysis.get_low_margin_products(date_from, date_to, category, supplier_id, store)
    alerts = [r for r in analysis_result_alerts() if r["stock_status"] in
              ("低库存", "临期", "过期", "库存异常")]
    replenish = analysis_replenish()

    period = f"{date_from or '最早'} 至 {date_to or date.today().isoformat()}"
    scope = f"分类：{category}；供应商：{supplier_id}；门店：{store}"

    lines = [
        "# 超市经营分析报告",
        "",
        f"> 生成时间：{date.today().isoformat()}　|　统计区间：{period}",
        f"> 筛选范围：{scope}",
        "",
        "## 一、销售概况",
        "",
        f"- 统计期内销售额：**{_money(m['period_sales'])}**，销售数量：**{m['period_qty']}** 件，"
        f"有效订单：**{m['order_count']}** 单。",
        f"- 今日销售额：**{_money(m['today_sales'])}**；本月销售额：**{_money(m['month_sales'])}**。",
        f"- 在售商品总数：**{m['product_count']}** 个，库存总价值：**{_money(m['inventory_value'])}**。",
        "",
        "## 二、利润概况",
        "",
        f"- 销售成本：{_money(summary['cost_amount'])}，毛利：**{_money(summary['profit'])}**，"
        f"毛利率：**{summary['margin_rate']:.2%}**。",
        f"- 本月毛利：{_money(m['month_profit'])}；累计折扣让利：{_money(summary['discount_amount'])}。",
        "",
        "## 三、热销商品 Top 10",
        "",
        _table(
            ["商品", "销量", "销售额", "毛利"],
            [[r["name"], int(r["sales_qty"]), _money(r["sales_amount"]), _money(r["profit"])] for r in top],
        ),
        "",
        "## 四、滞销商品（近 30 天无销量）",
        "",
        _table(
            ["商品", "分类", "当前库存", "库存占用"],
            [[r["name"], r["category"], int(r["stock"]),
              _money(float(r["stock"]) * float(r["purchase_price"] or 0))] for r in slow[:10]],
        ),
        "",
        "## 五、库存风险",
        "",
        f"- 低库存商品：**{m['low_stock_count']}** 个；滞销商品：**{m['slow_moving_count']}** 个。",
        _table(
            ["商品", "库存", "安全库存", "状态"],
            [[r["name"], int(r["stock"]), int(r["safety_stock"] or 0), r["stock_status"]]
             for r in alerts[:15]],
        ),
        "",
        "## 六、补货建议（近 7 天预测）",
        "",
        "> 算法：近 30 天历史日均销量 × 趋势系数作为预测需求；"
        "建议补货量 = 预测需求 + 安全库存 - 当前库存。",
        "",
        _table(
            ["商品", "预测需求", "安全库存", "当前库存", "建议补货", "紧急度"],
            [[r["name"], r["predicted_qty"], r["safety_stock"], r["stock"],
              r["suggest_qty"], r["urgency"]] for r in replenish[:15]],
        ),
        "",
        "## 七、经营改进建议",
        "",
    ]

    loss_items = [r for r in low_margin if r["profit"] < 0]
    if loss_items:
        lines.append(f"1. 有 **{len(loss_items)}** 个商品处于亏损状态，"
                     f"其中 {loss_items[0]['name']} 毛利为 {_money(loss_items[0]['profit'])}，"
                     "建议复核进价与折扣策略，必要时下架或调价。")
    else:
        lines.append("1. 当前筛选范围内未发现亏损商品，可继续保持现有定价策略。")
    if m["low_stock_count"] > 0:
        lines.append(f"2. {m['low_stock_count']} 个商品低于安全库存，"
                     "建议按上表补货量发起采购，优先处理“紧急/高”等级商品。")
    if slow:
        lines.append(f"3. {len(slow)} 个商品近 30 天无销量，占用库存资金，"
                     "建议促销清仓或暂停采购。")
    if summary["margin_rate"] < 0.2:
        lines.append("4. 整体毛利率低于 20%，建议优化商品结构、提高高毛利商品占比，"
                     "并控制折扣力度。")
    else:
        lines.append("4. 整体毛利率处于健康区间，可考虑扩大高毛利商品陈列面积。")
    lines.append("5. 建议每周复核临期与过期商品，结合销量预测动态调整订货周期，降低损耗。")

    return "\n".join(lines)


def analysis_result_alerts() -> list[dict]:
    """延迟导入，避免模块循环引用。"""
    from utils.inventory_service import get_alerts
    return get_alerts("全部")


def analysis_replenish() -> list[dict]:
    from utils.inventory_service import get_replenishment_suggestions
    return get_replenishment_suggestions(7, 30)


def markdown_to_html(md: str) -> str:
    """轻量 Markdown → HTML 转换，仅覆盖报告使用的语法。"""
    out: list[str] = []
    in_table = False
    for raw in md.splitlines():
        line = raw.strip()
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if not in_table:
                out.append("<table>")
                in_table = True
                out.append("<tr>" + "".join(f"<th>{html.escape(c)}</th>" for c in cells) + "</tr>")
            else:
                out.append("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table>")
            in_table = False
        if line.startswith("### "):
            out.append(f"<h3>{html.escape(line[4:])}</h3>")
        elif line.startswith("## "):
            out.append(f"<h2>{html.escape(line[3:])}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("> "):
            out.append(f"<blockquote>{html.escape(line[2:])}</blockquote>")
        elif line.startswith("- "):
            out.append(f"<li>{_inline(line[2:])}</li>")
        elif re.match(r"^\d+\. ", line):
            out.append(f"<li>{_inline(re.sub(r'^\d+\. ', '', line))}</li>")
        elif line:
            out.append(f"<p>{_inline(line)}</p>")
    if in_table:
        out.append("</table>")
    css = """
    body{font-family:-apple-system,'Microsoft YaHei',sans-serif;color:#262730;
         max-width:960px;margin:32px auto;padding:0 24px;line-height:1.7}
    h1{color:#1F6FB4;border-bottom:3px solid #1F6FB4;padding-bottom:8px}
    h2{color:#1F6FB4;margin-top:28px;border-left:4px solid #1F6FB4;padding-left:10px}
    table{border-collapse:collapse;width:100%;margin:12px 0;font-size:14px}
    th,td{border:1px solid #d9e2ec;padding:8px 10px;text-align:left}
    th{background:#F2F6FB}
    blockquote{background:#F2F6FB;border-left:4px solid #1F6FB4;margin:8px 0;padding:8px 12px}
    li{margin:4px 0}
    """
    return ("<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>"
            f"<title>超市经营分析报告</title><style>{css}</style></head><body>"
            + "\n".join(out) + "</body></html>")


def _inline(text: str) -> str:
    """处理行内 **加粗** 与反引号。"""
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`(.+?)`", r"<code>\1</code>", escaped)
    return escaped


def get_report_filename(ext: str = "md") -> str:
    return f"超市经营分析报告_{date.today().isoformat()}.{ext}"
