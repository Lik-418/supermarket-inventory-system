"""
可视化模块：基于 Plotly 的图表生成函数。

所有图表默认支持悬浮提示、缩放、图例切换；页面通过 st.plotly_chart 的
config 参数开启“下载图片”按钮。
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

PALETTE = px.colors.qualitative.Plotly
LAYOUT = dict(
    template="plotly_white",
    hovermode="x unified",
    margin=dict(l=40, r=30, t=50, b=40),
    font=dict(size=12),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)


def _finish(fig, title: str, height: int = 360):
    fig.update_layout(title=title, height=height, **LAYOUT)
    return fig


def line_trend(df: pd.DataFrame, x: str, y_cols: list[str], title: str) -> go.Figure:
    """多指标趋势折线图。"""
    fig = go.Figure()
    for col in y_cols:
        fig.add_trace(go.Scatter(
            x=df[x], y=df[col], mode="lines+markers", name=col,
            hovertemplate=f"{col}: %{{y:,.2f}}<extra></extra>",
        ))
    fig.update_xaxes(title_text=x)
    fig.update_yaxes(title_text="数值")
    return _finish(fig, title)


def bar_chart(
    df: pd.DataFrame, x: str, y: str, title: str,
    horizontal: bool = False, color: str | None = None,
) -> go.Figure:
    """柱状图 / 横向条形图。"""
    if horizontal:
        fig = px.bar(df, x=y, y=x, orientation="h", color=color or y,
                     text=y, color_continuous_scale="Blues")
        fig.update_traces(texttemplate="%{text:,.2f}", textposition="outside")
    else:
        fig = px.bar(df, x=x, y=y, color=color, text=y)
        fig.update_traces(texttemplate="%{text:,.2f}", textposition="outside")
    return _finish(fig, title, 380)


def pie_chart(df: pd.DataFrame, names: str, values: str, title: str) -> go.Figure:
    """占比饼图（环形）。"""
    fig = px.pie(df, names=names, values=values, hole=0.42,
                 color_discrete_sequence=PALETTE)
    fig.update_traces(textinfo="percent+label", hovertemplate="%{label}: %{value:,.2f} (%{percent})")
    fig.update_layout(template="plotly_white", height=380,
                      margin=dict(l=40, r=30, t=50, b=40), font=dict(size=12))
    return fig


def top_bar(df: pd.DataFrame, name_col: str, value_col: str, title: str) -> go.Figure:
    """热销 / 滞销 Top 横向条形图，自动按数值升序排列以便阅读。"""
    plot_df = df.sort_values(value_col).tail(15)
    fig = px.bar(plot_df, x=value_col, y=name_col, orientation="h",
                 color=value_col, color_continuous_scale="Teal")
    fig.update_traces(hovertemplate="%{y}: %{x:,.2f}<extra></extra>")
    return _finish(fig, title, 420)


def margin_distribution(df: pd.DataFrame, name_col: str, margin_col: str, title: str) -> go.Figure:
    """毛利率分布柱状图，负值用红色标示。"""
    plot_df = df.sort_values(margin_col)
    colors = ["#d62728" if v < 0 else "#1f77b4" for v in plot_df[margin_col]]
    fig = go.Figure(go.Bar(
        x=plot_df[name_col], y=plot_df[margin_col], marker_color=colors,
        hovertemplate="%{x}: %{y:.2%}<extra></extra>",
    ))
    fig.update_yaxes(tickformat=".0%", title_text="毛利率")
    return _finish(fig, title, 380)


def profit_scatter(df: pd.DataFrame, title: str) -> go.Figure:
    """销量 vs 毛利气泡图，用于识别高销量低利润商品。"""
    fig = px.scatter(
        df, x="sales_qty", y="profit", size="sales_amount", color="margin_rate",
        hover_name="name", text="name", color_continuous_scale="RdYlGn",
        labels={"sales_qty": "销售数量", "profit": "毛利", "margin_rate": "毛利率"},
    )
    fig.update_traces(textposition="top center", marker=dict(opacity=0.75))
    return _finish(fig, title, 420)


def turnover_bar(df: pd.DataFrame, title: str) -> go.Figure:
    """库存周转天数柱状图（天数越小周转越快）。"""
    plot_df = df.dropna(subset=["turnover_days"]).sort_values("turnover_days", ascending=False).tail(15)
    fig = px.bar(plot_df, x="name", y="turnover_days", color="turnover_times",
                 color_continuous_scale="Viridis")
    fig.update_yaxes(title_text="周转天数")
    return _finish(fig, title, 400)


def forecast_chart(history: pd.DataFrame, predicted: pd.DataFrame, title: str) -> go.Figure:
    """历史销量与预测需求对比图。"""
    fig = go.Figure()
    if not history.empty:
        fig.add_trace(go.Bar(x=history["period"], y=history["qty"], name="历史销量",
                             marker_color="#1f77b4"))
    if not predicted.empty:
        fig.add_trace(go.Bar(x=predicted["period"], y=predicted["qty"], name="预测需求",
                             marker_color="#ff7f0e"))
    fig.update_yaxes(title_text="销量")
    return _finish(fig, title, 360)


CHART_CONFIG = {
    "displayModeBar": True,
    "displaylogo": False,
    "toImageButtonOptions": {"format": "png", "scale": 2, "filename": "chart"},
    "modeBarButtonsToAdd": ["toggleSpikelines"],
}
