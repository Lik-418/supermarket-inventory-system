# 🛒 超市库存与销售管理系统

一个基于 **Python + Streamlit + pandas + Plotly + SQLite** 的完整 Web 应用，面向课程设计、实训展示与答辩演示。系统覆盖商品、供应商、采购入库、销售出库、库存预警、销售分析、利润分析、智能补货、经营报告和数据备份的全流程，既体现数据库增删改查，也体现数据分析与业务决策。

---

## 一、项目亮点

1. **11 个功能页面**：经营看板、商品管理、供应商管理、采购入库、销售出库、库存预警、销售分析、利润分析、补货建议、经营报告、数据导入导出。
2. **SQLite 持久化**：所有业务数据保存在 `data/supermarket.db`，刷新页面不丢失；支持一键备份与恢复。
3. **一键模拟数据**：30 个商品、8 个供应商、100 条采购单、300 条销售单，并内置低库存、临期、过期、滞销、高库存、停用、退货等演示场景。
4. **多商品单据**：采购单与销售单均支持一次录入多个商品明细，自动计算金额、成本、毛利与毛利率。
5. **完整业务闭环**：采购入库增加库存、销售出库扣减库存、退货恢复库存并冲减收入、库存流水全程可追溯。
6. **可视化分析**：Plotly 折线图、柱状图、饼图、横向条形图、气泡图、周转图，支持悬浮提示、缩放、图例切换与图片下载。
7. **智能决策**：库存周转分析、ABC 分类、热销/滞销识别、可解释的规则法销量预测与补货建议。
8. **演示友好**：`st.metric` 指标卡、`st.tabs` 分组、`st.columns` 布局、`st.expander` 折叠、`st.data_editor` 可编辑表格、彩色状态标签。
9. **演示权限**：管理员 `admin123` 可增删改；普通用户 `user123` 及访客只读。
10. **工程规范**：数据库操作独立封装、SQL 全部参数化、空值与异常保护、操作日志、价格历史、客户消费统计。

---

## 二、技术架构

| 层次 | 技术 | 说明 |
|---|---|---|
| 表现层 | Streamlit 多页面 | `app.py` + `pages/*.py`，中文界面 |
| 图表层 | Plotly Express / Graph Objects | 交互式图表，支持导出 PNG |
| 数据层 | pandas | 表格处理、筛选、聚合展示 |
| 持久层 | SQLite 3（`sqlite3` 标准库） | 单文件数据库，WAL 模式，线程锁保护 |
| 业务层 | `utils/*_service.py` | 商品/供应商/采购/销售/库存服务，参数化 SQL |
| 分析层 | `analysis.py` / `forecast.py` / `report_generator.py` | 统计、预测、报告生成 |

目录结构：

```text
supermarket_inventory_system/
├── app.py                          # 首页入口
├── requirements.txt                # 依赖清单
├── README.md                       # 本项目说明
├── .streamlit/
│   └── config.toml                 # 主题与端口配置
├── pages/
│   ├── 1_📊_经营看板.py
│   ├── 2_📦_商品管理.py
│   ├── 3_🏢_供应商管理.py
│   ├── 4_📥_采购入库.py
│   ├── 5_💰_销售出库.py
│   ├── 6_⚠️_库存预警.py
│   ├── 7_📈_销售分析.py
│   ├── 8_💹_利润分析.py
│   ├── 9_🛒_补货建议.py
│   ├── 10_📝_经营报告.py
│   └── 11_📁_数据导入导出.py
├── utils/
│   ├── database.py                 # 连接/建表/索引/通用查询/操作日志
│   ├── init_data.py                # 一键模拟数据
│   ├── product_service.py          # 商品服务
│   ├── supplier_service.py         # 供应商服务
│   ├── purchase_service.py         # 采购服务
│   ├── sales_service.py            # 销售服务
│   ├── inventory_service.py        # 库存服务
│   ├── analysis.py                 # 统计分析
│   ├── visualization.py            # Plotly 图表
│   ├── forecast.py                 # 规则法销量预测
│   ├── report_generator.py         # 智能报告
│   └── ui.py                       # 公共 UI 组件与权限演示
└── data/
    └── supermarket.db              # 运行后自动生成
```

---

## 三、数据库说明

| 表名 | 主要字段 | 用途 |
|---|---|---|
| `suppliers` | supplier_id, name, contact_person, phone, address, payment_method, status, remark | 供应商档案 |
| `products` | product_id, name, category, spec, unit, supplier_id, purchase_price, sale_price, stock, safety_stock, shelf_life_days, production_date, inbound_date, status, remark | 商品主数据 |
| `purchase_orders` | order_id, supplier_id, purchase_date, operator, total_amount, status, remark, create_time | 采购单头 |
| `purchase_items` | id, order_id, product_id, quantity, unit_price, subtotal | 采购明细 |
| `sales_orders` | order_id, sale_date, cashier, payment_method, discount_amount, total_amount, cost_amount, profit, status, remark, create_time, customer_id, store | 销售单头 |
| `sales_items` | id, order_id, product_id, quantity, unit_price, discount, subtotal, cost_price, profit | 销售明细 |
| `inventory_logs` | id, product_id, change_type, change_quantity, before_stock, after_stock, related_order_id, operator, change_time, remark | 库存流水 |
| `operation_logs` | id, module, action, detail, operator, op_time | 操作日志（加分项） |
| `price_history` | id, product_id, old_purchase, new_purchase, old_sale, new_sale, change_time, operator | 价格变化记录（加分项） |
| `customers` | customer_id, name, phone, level, remark | 客户消费统计（加分项） |

已为商品编号、供应商编号、订单编号、日期、常用查询字段建立索引。日期统一使用 `YYYY-MM-DD` 文本格式，便于范围查询。

---

## 四、本地运行步骤

1. 安装 Python 3.9+（推荐 3.10 / 3.11 / 3.13）。
2. 进入项目目录并创建虚拟环境（可选）：

```bash
cd supermarket_inventory_system
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate
```

3. 安装依赖：

```bash
pip install -r requirements.txt
```

4. 启动应用：

```bash
streamlit run app.py
```

5. 浏览器打开 <http://localhost:8501>，在“数据导入导出”页面点击 **一键初始化模拟数据**，或在首页点击 **一键生成模拟数据**。
6. 在左侧输入管理员密码 `admin123` 解锁增删改；普通用户密码 `user123` 只读。

---

## 五、GitHub 上传步骤

1. 注册并登录 [GitHub](https://github.com)，点击 **New repository** 创建公开仓库，例如 `supermarket-inventory-system`。
2. 不要勾选 README / .gitignore（本地已准备好），点击 **Create repository**。
3. 在本地项目目录打开终端，执行：

```bash
git init
git add .
git commit -m "Initial commit: supermarket inventory system"
git branch -M main
git remote add origin https://github.com/你的用户名/supermarket-inventory-system.git
git push -u origin main
```

4. 确认仓库根目录包含 `app.py` 和 `requirements.txt`，`pages/` 与 `utils/` 目录完整上传。
5. 建议创建 `.gitignore`（可选）：

```text
.venv/
__pycache__/
*.pyc
data/supermarket.db
data/*.db-wal
data/*.db-shm
```

> 注意：若忽略 `data/supermarket.db`，云端首次运行会自动建空库，需点击“一键生成模拟数据”。这正好符合 Streamlit Cloud 的临时文件系统特性。

---

## 六、Streamlit Community Cloud 部署步骤

1. 打开 [Streamlit Community Cloud](https://share.streamlit.io/) 并用 GitHub 账号登录。
2. 点击 **New app**，按如下填写：

| 配置项 | 填写内容 |
|---|---|
| Repository | `你的用户名/supermarket-inventory-system` |
| Branch | `main` |
| Main file path | `app.py` |

3. 展开 **Advanced settings**，可按需配置 Python 版本（推荐 3.11 / 3.13）。本项目无需环境变量；若在代码中读取密钥，可在 **Secrets** 中以 TOML 格式配置，通过 `st.secrets["KEY"]` 访问。
4. 点击 **Deploy**，等待依赖安装完成。
5. 部署成功后获得域名，格式为：

```text
https://你的用户名-supermarket-inventory-system.streamlit.app
```

例如：<https://supermarket-inventory-system.streamlit.app>

6. 首次打开云端应用后，到“数据导入导出”页面点击 **一键初始化模拟数据** 即可看到完整演示效果。

---

## 七、答辩演示流程（约 8 分钟）

1. **首页（30 秒）**：介绍项目定位、技术栈、11 个模块；点击“一键生成模拟数据”。
2. **经营看板（1 分钟）**：展示指标卡、趋势折线图、分类柱状图与饼图；切换日期/分类/供应商/门店筛选，说明数据联动。
3. **商品管理（1 分钟）**：演示条件查询、`st.data_editor` 批量修改、新增商品；演示删除有关联记录的商品被拦截并建议“停用”。
4. **采购入库（1 分钟）**：添加一个供应商的多商品采购单，确认后展示库存增加、采购流水自动写入。
5. **销售出库（1.5 分钟）**：多商品下单，设置折扣，观察销售额/成本/毛利自动计算；对已有订单办理退货，展示库存恢复与销售额冲减。
6. **库存预警（1 分钟）**：筛选低库存、临期、过期、高库存，展示彩色状态标签与库存周转分析。
7. **销售分析 + 利润分析（1 分钟）**：展示热销 Top10、滞销排行、毛利率分布、支付方式占比、ABC 分类与盈亏平衡计算。
8. **补货建议（30 秒）**：讲解规则预测算法（历史日均 × 趋势系数），展示补货量与紧急度。
9. **经营报告（30 秒）**：现场生成 Markdown/HTML 报告，强调所有数字均来自数据库。
10. **数据导入导出（30 秒）**：导出 CSV、备份数据库，展示操作日志与价格历史。

---

## 八、常见问题与解决方法

| 问题 | 原因 | 解决方法 |
|---|---|---|
| 云端重启后数据消失 | Streamlit Cloud 除源码外为临时文件系统 | 属于正常现象；进入应用后点击“一键初始化模拟数据”即可恢复 |
| 中文文件名页面打不开 | 文件名编码或 emoji 支持问题 | 保持 UTF-8 编码；本项目的 `pages/` 文件名已验证可用；不要手动重命名 |
| 上传 CSV 中文乱码 | Excel 默认 ANSI 编码 | 导出时用 UTF-8 BOM；本项目下载按钮已使用 `utf-8-sig` |
| 上传 Excel 报错 | 缺少 openpyxl | `requirements.txt` 已包含 `openpyxl`，云端会自动安装 |
| 删除商品失败 | 存在采购/销售/库存流水关联 | 按提示改为“停用”，保证历史数据完整 |
| 销售提示库存不足 | 库存已被其他订单占用 | 先到采购入库补充库存，或减少销售数量 |
| 日期格式错误 | 非 `YYYY-MM-DD` 格式 | 统一使用 `2026-12-20` 格式；界面日期选择器会自动生成 |
| 负数库存 | 手工调整或导入数据异常 | 系统已拦截；可在商品管理中修正库存为 ≥0 |
| 利润率除以零 | 销售额为 0 | 代码中已做保护，统一返回 0 |
| 权限不足无法修改 | 当前为访客/普通用户 | 在侧边栏输入 `admin123` 切换为管理员 |
| 本地端口被占用 | 8501 已被占用 | `streamlit run app.py --server.port 8502` |
| 依赖安装失败 | 网络或 Python 版本过旧 | 使用 Python 3.10+，执行 `pip install -U pip` 后重试 |

---

## 九、算法与业务规则说明

- **销售额** = 数量 × 单价 × 折扣率；**成本** = 数量 × 采购价；**毛利** = 销售额 − 成本；**毛利率** = 毛利 / 销售额。
- **退货**：恢复对应商品库存，订单状态改为“已退货”，统计时从正常销售中剔除，实现销售额与利润冲减。
- **库存预警**：库存 < 安全库存 → 低库存；库存 > 安全库存 × 3 → 高库存；按生产日期 + 保质期判断临期（15 天内）与过期。
- **销量预测**：近 N 天历史日均销量 × 趋势系数（0.7~1.3），趋势由窗口期前后半段销量对比得出。
- **补货量** = 预测需求 + 安全库存 − 当前库存（不小于 0）。
- **ABC 分类**：按销售额降序累计占比，≤70% 为 A 类，≤90% 为 B 类，其余为 C 类。
- **库存周转**：周转次数 = 区间销售成本 / 平均库存；平均库存 ≈ 当前库存 + 区间销量 / 2（简化近似，适合演示）。
