"""
数据库模块：负责 SQLite 连接、建表、索引、通用增删改查与操作日志。

设计要点：
1. 不使用本机绝对路径，数据库路径基于当前文件位置推导，保证项目可移植。
2. 所有 SQL 均使用参数化查询，避免 SQL 注入。
3. 使用线程锁保护全局连接，适应 Streamlit 的多线程请求模型。
4. 业务模块只依赖本文件，不直接拼接连接字符串。
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

# ---------------------------------------------------------------------------
# 路径配置（可移植：基于文件位置，而非 C 盘绝对路径）
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "supermarket.db"

_LOCK = threading.RLock()
_CONNECTION: sqlite3.Connection | None = None


def now_str() -> str:
    """返回统一的当前时间字符串，便于日志排序。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_connection() -> sqlite3.Connection:
    """获取全局共享连接（相当于 st.cache_resource 的连接缓存效果）。"""
    global _CONNECTION
    with _LOCK:
        if _CONNECTION is None:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            _CONNECTION = sqlite3.connect(
                str(DB_PATH), check_same_thread=False, timeout=30
            )
            _CONNECTION.row_factory = sqlite3.Row
            _CONNECTION.execute("PRAGMA journal_mode=WAL")
            _CONNECTION.execute("PRAGMA foreign_keys=ON")
            _CONNECTION.commit()
        return _CONNECTION


def close_connection() -> None:
    """关闭全局连接（测试或重建数据库时使用）。"""
    global _CONNECTION
    with _LOCK:
        if _CONNECTION is not None:
            _CONNECTION.close()
            _CONNECTION = None


# ---------------------------------------------------------------------------
# 建表脚本
# ---------------------------------------------------------------------------
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id   TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    contact_person TEXT,
    phone         TEXT,
    address       TEXT,
    payment_method TEXT,
    status        TEXT DEFAULT '合作中',
    remark        TEXT
);

CREATE TABLE IF NOT EXISTS products (
    product_id      TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    category        TEXT,
    spec            TEXT,
    unit            TEXT,
    supplier_id     TEXT,
    purchase_price  REAL NOT NULL DEFAULT 0,
    sale_price      REAL NOT NULL DEFAULT 0,
    stock           INTEGER NOT NULL DEFAULT 0,
    safety_stock    INTEGER NOT NULL DEFAULT 0,
    shelf_life_days INTEGER,
    production_date TEXT,
    inbound_date    TEXT,
    status          TEXT DEFAULT '在售',
    remark          TEXT,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    order_id      TEXT PRIMARY KEY,
    supplier_id   TEXT,
    purchase_date TEXT,
    operator      TEXT,
    total_amount  REAL DEFAULT 0,
    status        TEXT DEFAULT '已完成',
    remark        TEXT,
    create_time   TEXT
);

CREATE TABLE IF NOT EXISTS purchase_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   TEXT NOT NULL,
    product_id TEXT NOT NULL,
    quantity   INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    subtotal   REAL NOT NULL,
    FOREIGN KEY (order_id) REFERENCES purchase_orders(order_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE IF NOT EXISTS sales_orders (
    order_id        TEXT PRIMARY KEY,
    sale_date       TEXT,
    cashier         TEXT,
    payment_method  TEXT,
    discount_amount REAL DEFAULT 0,
    total_amount    REAL DEFAULT 0,
    cost_amount     REAL DEFAULT 0,
    profit          REAL DEFAULT 0,
    status          TEXT DEFAULT '正常',
    remark          TEXT,
    create_time     TEXT,
    customer_id     TEXT,
    store           TEXT DEFAULT '总店'
);

CREATE TABLE IF NOT EXISTS sales_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id    TEXT NOT NULL,
    product_id  TEXT NOT NULL,
    quantity    INTEGER NOT NULL,
    unit_price  REAL NOT NULL,
    discount    REAL DEFAULT 1,
    subtotal    REAL NOT NULL,
    cost_price  REAL NOT NULL,
    profit      REAL NOT NULL,
    FOREIGN KEY (order_id) REFERENCES sales_orders(order_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);

CREATE TABLE IF NOT EXISTS inventory_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id      TEXT,
    change_type     TEXT,
    change_quantity INTEGER,
    before_stock    INTEGER,
    after_stock     INTEGER,
    related_order_id TEXT,
    operator        TEXT,
    change_time     TEXT,
    remark          TEXT
);

CREATE TABLE IF NOT EXISTS operation_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    module     TEXT,
    action     TEXT,
    detail     TEXT,
    operator   TEXT,
    op_time    TEXT
);

CREATE TABLE IF NOT EXISTS price_history (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id     TEXT,
    old_purchase   REAL,
    new_purchase   REAL,
    old_sale       REAL,
    new_sale       REAL,
    change_time    TEXT,
    operator       TEXT
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    name        TEXT,
    phone       TEXT,
    level       TEXT DEFAULT '普通',
    remark      TEXT
);

-- 常用查询字段索引
CREATE INDEX IF NOT EXISTS idx_products_category  ON products(category);
CREATE INDEX IF NOT EXISTS idx_products_supplier  ON products(supplier_id);
CREATE INDEX IF NOT EXISTS idx_products_name      ON products(name);
CREATE INDEX IF NOT EXISTS idx_products_stock     ON products(stock);
CREATE INDEX IF NOT EXISTS idx_suppliers_name     ON suppliers(name);
CREATE INDEX IF NOT EXISTS idx_po_date            ON purchase_orders(purchase_date);
CREATE INDEX IF NOT EXISTS idx_po_supplier        ON purchase_orders(supplier_id);
CREATE INDEX IF NOT EXISTS idx_pi_order           ON purchase_items(order_id);
CREATE INDEX IF NOT EXISTS idx_pi_product         ON purchase_items(product_id);
CREATE INDEX IF NOT EXISTS idx_so_date            ON sales_orders(sale_date);
CREATE INDEX IF NOT EXISTS idx_so_status          ON sales_orders(status);
CREATE INDEX IF NOT EXISTS idx_so_cashier         ON sales_orders(cashier);
CREATE INDEX IF NOT EXISTS idx_si_order           ON sales_items(order_id);
CREATE INDEX IF NOT EXISTS idx_si_product         ON sales_items(product_id);
CREATE INDEX IF NOT EXISTS idx_log_product        ON inventory_logs(product_id);
CREATE INDEX IF NOT EXISTS idx_log_time           ON inventory_logs(change_time);
CREATE INDEX IF NOT EXISTS idx_oplog_time         ON operation_logs(op_time);
CREATE INDEX IF NOT EXISTS idx_price_product      ON price_history(product_id);
"""


def init_db() -> None:
    """创建全部数据表与索引（幂等，可重复调用）。"""
    conn = get_connection()
    with _LOCK:
        conn.executescript(SCHEMA_SQL)
        conn.commit()


def drop_all_tables() -> None:
    """删除全部业务表（仅供模拟数据重置使用）。"""
    conn = get_connection()
    tables = [
        "sales_items", "sales_orders", "purchase_items", "purchase_orders",
        "inventory_logs", "operation_logs", "price_history",
        "products", "customers", "suppliers",
    ]
    with _LOCK:
        conn.execute("PRAGMA foreign_keys=OFF")
        for table in tables:
            conn.execute(f"DROP TABLE IF EXISTS {table}")
        conn.commit()
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")


# ---------------------------------------------------------------------------
# 通用查询接口（全部参数化）
# ---------------------------------------------------------------------------
def query(sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    """执行查询并返回字典列表。"""
    conn = get_connection()
    with _LOCK:
        cur = conn.execute(sql, tuple(params))
        return [dict(row) for row in cur.fetchall()]


def query_one(sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
    """执行查询并返回第一行字典，无结果返回 None。"""
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
    """执行单条写操作并立即提交，返回游标。"""
    conn = get_connection()
    with _LOCK:
        cur = conn.execute(sql, tuple(params))
        conn.commit()
        return cur


def execute_many(sql: str, seq: Iterable[Iterable[Any]]) -> None:
    """批量执行写操作并一次性提交。"""
    conn = get_connection()
    with _LOCK:
        conn.executemany(sql, [tuple(row) for row in seq])
        conn.commit()


@contextmanager
def transaction():
    """事务上下文：内部异常自动回滚。"""
    conn = get_connection()
    with _LOCK:
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def log_operation(module: str, action: str, detail: str, operator: str = "系统") -> None:
    """记录操作日志，方便答辩演示与审计。"""
    execute(
        "INSERT INTO operation_logs(module, action, detail, operator, op_time) "
        "VALUES (?, ?, ?, ?, ?)",
        (module, action, detail, operator, now_str()),
    )


def table_exists(name: str) -> bool:
    """判断数据表是否存在。"""
    row = query_one(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    )
    return row is not None


def row_count(table: str) -> int:
    """安全统计表行数（表名来自代码内部白名单，非用户输入）。"""
    allowed = {
        "products", "suppliers", "purchase_orders", "purchase_items",
        "sales_orders", "sales_items", "inventory_logs", "operation_logs",
        "price_history", "customers",
    }
    if table not in allowed:
        return 0
    row = query_one(f"SELECT COUNT(*) AS n FROM {table}")
    return int(row["n"]) if row else 0
