"""
模拟数据初始化模块。

一键生成：8 个供应商、30 个商品、100 条采购单、300 条销售单，
并人为构造低库存、临期、过期、滞销、停用、退货等演示场景。
随机数使用固定种子，保证每次初始化结果一致，便于答辩复现。
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from utils.database import (
    drop_all_tables,
    execute,
    execute_many,
    init_db,
    log_operation,
    now_str,
    query,
)

SEED = 20260320

# 特殊演示场景（商品编号）
LOW_STOCK_IDS = {"P0003", "P0009", "P0015"}
NEAR_EXPIRY_IDS = {"P0005", "P0021"}
EXPIRED_IDS = {"P0007", "P0027"}
SLOW_MOVING_IDS = {"P0012", "P0018", "P0025"}
DISABLED_IDS = {"P0028"}

SUPPLIERS = [
    ("S0001", "华东食品配送有限公司", "张伟", "13800000001", "上海市浦东新区食品路 88 号", "月结 30 天"),
    ("S0002", "百润饮品供应链", "李娜", "13800000002", "杭州市滨江区饮料街 12 号", "货到付款"),
    ("S0003", "千家惠日化批发", "王强", "13800000003", "广州市白云区日化大道 36 号", "月结 15 天"),
    ("S0004", "鲜达生鲜直供", "刘敏", "13800000004", "深圳市南山区农产品市场 A 区", "周结"),
    ("S0005", "北方面粉粮油集团", "陈刚", "13800000005", "郑州市金水区粮油路 5 号", "月结 60 天"),
    ("S0006", "优品零食贸易", "杨丽", "13800000006", "成都市武侯区零食巷 21 号", "预付 30%"),
    ("S0007", "恒信调味品厂", "赵磊", "13800000007", "佛山市顺德区调味工业区 9 号", "月结 30 天"),
    ("S0008", "绿源农产品合作社", "孙芳", "13800000008", "苏州市吴中区农业园 18 号", "货到付款"),
]

PRODUCT_SEED = [
    ("P0001", "矿泉水 500ml", "饮料", "500ml/瓶", "瓶", 365),
    ("P0002", "碳酸饮料 330ml", "饮料", "330ml/罐", "罐", 365),
    ("P0003", "鲜榨橙汁 1L", "饮料", "1L/瓶", "瓶", 90),
    ("P0004", "绿茶 500ml", "饮料", "500ml/瓶", "瓶", 365),
    ("P0005", "瓶装咖啡 250ml", "饮料", "250ml/瓶", "瓶", 180),
    ("P0006", "原味薯片 100g", "零食", "100g/袋", "袋", 180),
    ("P0007", "苏打饼干 200g", "零食", "200g/盒", "盒", 180),
    ("P0008", "牛奶巧克力 80g", "零食", "80g/块", "块", 365),
    ("P0009", "混合坚果 150g", "零食", "150g/袋", "袋", 240),
    ("P0010", "果冻布丁 120g", "零食", "120g/杯", "杯", 150),
    ("P0011", "东北大米 5kg", "粮油", "5kg/袋", "袋", 365),
    ("P0012", "高筋面粉 2.5kg", "粮油", "2.5kg/袋", "袋", 365),
    ("P0013", "食用调和油 5L", "粮油", "5L/桶", "桶", 540),
    ("P0014", "鸡蛋挂面 1kg", "粮油", "1kg/把", "把", 365),
    ("P0015", "杂粮礼盒 2kg", "粮油", "2kg/盒", "盒", 365),
    ("P0016", "抽纸 3 包装", "日用", "3 包/提", "提", 1095),
    ("P0017", "洗衣液 2L", "日用", "2L/瓶", "瓶", 1095),
    ("P0018", "洗发水 500ml", "日用", "500ml/瓶", "瓶", 1095),
    ("P0019", "双支牙膏", "日用", "2 支/盒", "盒", 1095),
    ("P0020", "加厚垃圾袋", "日用", "100 只/卷", "卷", 1095),
    ("P0021", "巴氏鲜牛奶 1L", "生鲜", "1L/盒", "盒", 7),
    ("P0022", "鲜鸡蛋 10 枚", "生鲜", "10 枚/盒", "盒", 20),
    ("P0023", "香蕉 1kg", "生鲜", "1kg/份", "份", 7),
    ("P0024", "红富士苹果 1kg", "生鲜", "1kg/份", "份", 30),
    ("P0025", "新鲜青菜 500g", "生鲜", "500g/份", "份", 5),
    ("P0026", "加碘食盐 500g", "调味品", "500g/袋", "袋", 540),
    ("P0027", "生抽酱油 500ml", "调味品", "500ml/瓶", "瓶", 540),
    ("P0028", "香醋 500ml", "调味品", "500ml/瓶", "瓶", 540),
    ("P0029", "白砂糖 500g", "调味品", "500g/袋", "袋", 540),
    ("P0030", "辣椒酱 200g", "调味品", "200g/瓶", "瓶", 365),
]

CUSTOMER_NAMES = ["王先生", "李女士", "张先生", "刘女士", "陈先生", "杨女士", "赵先生", "黄女士", "周先生", "吴女士"]
OPERATORS = ["张伟", "李娜", "王强"]
CASHIERS = ["刘洋", "陈静", "赵敏", "孙浩"]
PAYMENTS = ["现金", "微信", "支付宝", "银行卡", "会员卡"]
STORES = ["总店", "城东分店", "城西分店"]


def _d(day: date) -> str:
    return day.isoformat()


def initialize_mock_data(reset: bool = True) -> dict[str, int]:
    """
    初始化模拟数据。

    参数 reset=True 时先清空并重建所有表，保证数量统计准确；
    返回各表生成数量，便于页面展示初始化结果。
    """
    rng = random.Random(SEED)
    today = date.today()

    if reset:
        drop_all_tables()
    init_db()

    # 若已有数据则跳过，避免重复插入
    if query("SELECT COUNT(*) AS n FROM products")[0]["n"] > 0:
        return {"message": "已存在数据，跳过初始化"}

    # ---------------- 供应商 ----------------
    supplier_rows = [
        (sid, name, contact, phone, addr, payment, "合作中", "模拟数据")
        for sid, name, contact, phone, addr, payment in SUPPLIERS
    ]
    execute_many(
        "INSERT INTO suppliers(supplier_id,name,contact_person,phone,address,payment_method,status,remark) "
        "VALUES (?,?,?,?,?,?,?,?)", supplier_rows
    )

    # ---------------- 商品 ----------------
    product_rows = []
    for idx, (pid, name, category, spec, unit, shelf) in enumerate(PRODUCT_SEED):
        supplier_id = f"S{(idx % 8) + 1:04d}"
        purchase_price = round(rng.uniform(2.0, 48.0), 2)
        sale_price = round(purchase_price * rng.uniform(1.15, 1.65), 2)
        stock = rng.randint(25, 140)
        safety_stock = rng.randint(10, 40)
        # 生鲜保质期短，生产日期更接近今天
        max_age = max(1, int(shelf * 0.4))
        production_date = _d(today - timedelta(days=rng.randint(0, max_age)))
        inbound_date = _d(today - timedelta(days=rng.randint(0, 60)))
        status = "停用" if pid in DISABLED_IDS else "在售"
        remark = "演示商品"
        product_rows.append((
            pid, name, category, spec, unit, supplier_id, purchase_price, sale_price,
            stock, safety_stock, shelf, production_date, inbound_date, status, remark,
        ))
    execute_many(
        "INSERT INTO products(product_id,name,category,spec,unit,supplier_id,purchase_price,sale_price,"
        "stock,safety_stock,shelf_life_days,production_date,inbound_date,status,remark) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", product_rows
    )

    # ---------------- 客户 ----------------
    customer_rows = [
        (f"C{i:04d}", CUSTOMER_NAMES[i - 1], f"1390000{i:04d}",
         "会员" if i % 3 == 0 else "普通", "模拟客户")
        for i in range(1, 11)
    ]
    execute_many(
        "INSERT INTO customers(customer_id,name,phone,level,remark) VALUES (?,?,?,?,?)",
        customer_rows
    )

    product_ids = [p[0] for p in PRODUCT_SEED]
    sellable_ids = [p for p in product_ids if p not in SLOW_MOVING_IDS and p not in DISABLED_IDS]

    # ---------------- 采购入库 100 单 ----------------
    po_rows, pi_rows, inv_rows, price_rows = [], [], [], []
    for i in range(1, 101):
        order_id = f"PO{i:04d}"
        supplier_id = SUPPLIERS[rng.randrange(8)][0]
        purchase_date = _d(today - timedelta(days=rng.randint(0, 180)))
        operator = OPERATORS[rng.randrange(len(OPERATORS))]
        cand = [pid for pid in product_ids if _supplier_of(pid) == supplier_id]
        if not cand:
            cand = product_ids
        items = rng.sample(cand, k=min(len(cand), rng.randint(1, 3)))
        total = 0.0
        for pid in items:
            prod = query("SELECT purchase_price,stock FROM products WHERE product_id=?", (pid,))[0]
            qty = rng.randint(10, 120)
            unit_price = round(float(prod["purchase_price"]) * rng.uniform(0.92, 1.08), 2)
            subtotal = round(qty * unit_price, 2)
            total += subtotal
            before = int(prod["stock"])
            after = before + qty
            execute("UPDATE products SET stock=?, purchase_price=?, inbound_date=? WHERE product_id=?",
                    (after, unit_price, purchase_date, pid))
            pi_rows.append((order_id, pid, qty, unit_price, subtotal))
            inv_rows.append((pid, "采购入库", qty, before, after, order_id, operator,
                             f"{purchase_date} 10:00:00", "模拟采购入库"))
            if abs(unit_price - float(prod["purchase_price"])) > 0.001:
                price_rows.append((pid, float(prod["purchase_price"]), unit_price, None, None,
                                   f"{purchase_date} 10:00:00", operator))
        po_rows.append((order_id, supplier_id, purchase_date, operator, round(total, 2),
                        "已完成", "模拟采购单", f"{purchase_date} 10:00:00"))

    execute_many(
        "INSERT INTO purchase_orders(order_id,supplier_id,purchase_date,operator,total_amount,status,remark,create_time) "
        "VALUES (?,?,?,?,?,?,?,?)", po_rows
    )
    execute_many(
        "INSERT INTO purchase_items(order_id,product_id,quantity,unit_price,subtotal) VALUES (?,?,?,?,?)",
        pi_rows
    )

    # ---------------- 销售出库 300 单 ----------------
    so_rows, si_rows = [], []
    for i in range(1, 301):
        order_id = f"SO{i:04d}"
        sale_date = _d(today - timedelta(days=rng.randint(0, 90)))
        cashier = CASHIERS[rng.randrange(len(CASHIERS))]
        payment = PAYMENTS[rng.randrange(len(PAYMENTS))]
        customer_id = f"C{rng.randint(1, 10):04d}" if rng.random() < 0.45 else None
        items = rng.sample(sellable_ids, k=min(len(sellable_ids), rng.randint(1, 4)))
        total_amount = 0.0
        cost_amount = 0.0
        discount_amount = 0.0
        profit = 0.0
        for pid in items:
            prod = query("SELECT purchase_price,sale_price,stock FROM products WHERE product_id=?", (pid,))[0]
            available = int(prod["stock"])
            if available < 1:
                continue
            qty = rng.randint(1, min(8, available))
            unit_price = float(prod["sale_price"])
            discount = rng.choice([1.0, 1.0, 0.95, 0.9, 0.85])
            subtotal = round(qty * unit_price * discount, 2)
            cost_price = float(prod["purchase_price"])
            item_cost = round(qty * cost_price, 2)
            item_profit = round(subtotal - item_cost, 2)
            total_amount += subtotal
            cost_amount += item_cost
            discount_amount += round(qty * unit_price * (1 - discount), 2)
            profit += item_profit
            before = available
            after = before - qty
            execute("UPDATE products SET stock=? WHERE product_id=?", (after, pid))
            si_rows.append((order_id, pid, qty, unit_price, discount, subtotal, cost_price, item_profit))
            inv_rows.append((pid, "销售出库", -qty, before, after, order_id, cashier,
                             f"{sale_date} 15:30:00", "模拟销售出库"))
        so_rows.append((order_id, sale_date, cashier, payment, round(discount_amount, 2),
                        round(total_amount, 2), round(cost_amount, 2), round(profit, 2),
                        "正常", "模拟销售单", f"{sale_date} 15:30:00", customer_id,
                        STORES[rng.randrange(len(STORES))]))

    execute_many(
        "INSERT INTO sales_orders(order_id,sale_date,cashier,payment_method,discount_amount,total_amount,"
        "cost_amount,profit,status,remark,create_time,customer_id,store) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", so_rows
    )
    execute_many(
        "INSERT INTO sales_items(order_id,product_id,quantity,unit_price,discount,subtotal,cost_price,profit) "
        "VALUES (?,?,?,?,?,?,?,?)", si_rows
    )
    execute_many(
        "INSERT INTO inventory_logs(product_id,change_type,change_quantity,before_stock,after_stock,"
        "related_order_id,operator,change_time,remark) VALUES (?,?,?,?,?,?,?,?,?)", inv_rows
    )
    if price_rows:
        execute_many(
            "INSERT INTO price_history(product_id,old_purchase,new_purchase,old_sale,new_sale,change_time,operator) "
            "VALUES (?,?,?,?,?,?,?)", price_rows
        )

    # ---------------- 退货演示：8 单 ----------------
    recent_orders = query(
        "SELECT order_id FROM sales_orders WHERE status='正常' ORDER BY sale_date DESC LIMIT 40"
    )
    for row in rng.sample(recent_orders, k=min(8, len(recent_orders))):
        oid = row["order_id"]
        for item in query("SELECT product_id,quantity FROM sales_items WHERE order_id=?", (oid,)):
            prod = query("SELECT stock FROM products WHERE product_id=?", (item["product_id"],))[0]
            before = int(prod["stock"])
            after = before + int(item["quantity"])
            execute("UPDATE products SET stock=? WHERE product_id=?", (after, item["product_id"]))
            execute(
                "INSERT INTO inventory_logs(product_id,change_type,change_quantity,before_stock,after_stock,"
                "related_order_id,operator,change_time,remark) VALUES (?,?,?,?,?,?,?,?,?)",
                (item["product_id"], "退货入库", int(item["quantity"]), before, after,
                 oid, "系统", now_str(), "模拟退货，冲减销售额"),
            )
        execute("UPDATE sales_orders SET status='已退货', remark=? WHERE order_id=?",
                ("模拟退货：销售额与利润已冲减", oid))

    # ---------------- 构造特殊库存 / 效期场景 ----------------
    for pid in LOW_STOCK_IDS:
        safety = query("SELECT safety_stock FROM products WHERE product_id=?", (pid,))[0]["safety_stock"]
        execute("UPDATE products SET stock=? WHERE product_id=?", (rng.randint(1, max(1, int(safety) // 3)), pid))
    for pid in NEAR_EXPIRY_IDS:
        shelf = int(query("SELECT shelf_life_days FROM products WHERE product_id=?", (pid,))[0]["shelf_life_days"])
        execute("UPDATE products SET production_date=? WHERE product_id=?",
                (_d(today - timedelta(days=max(1, shelf - 4))), pid))
    for pid in EXPIRED_IDS:
        shelf = int(query("SELECT shelf_life_days FROM products WHERE product_id=?", (pid,))[0]["shelf_life_days"])
        execute("UPDATE products SET production_date=? WHERE product_id=?",
                (_d(today - timedelta(days=shelf + 12)), pid))
    # 高库存积压商品
    execute("UPDATE products SET stock=? WHERE product_id=?", (rng.randint(300, 500), "P0016"))
    # 负数库存异常演示（用于校验提示）
    execute("UPDATE products SET stock=? WHERE product_id=?", (0, "P0030"))

    log_operation("系统", "初始化模拟数据", "重置并生成 30 商品/8 供应商/100 采购/300 销售", "管理员")

    return {
        "products": 30,
        "suppliers": 8,
        "purchase_orders": 100,
        "sales_orders": 300,
        "sales_items": len(si_rows),
        "inventory_logs": len(inv_rows),
    }


def _supplier_of(product_id: str) -> str:
    """根据商品编号推导其供应商编号（与商品生成规则一致）。"""
    idx = int(product_id[1:]) - 1
    return f"S{(idx % 8) + 1:04d}"
