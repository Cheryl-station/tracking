# Tracking Event Validator

一个基于 **Mitmproxy + Python** 的埋点事件自动校验工具，用于把：

```text
埋点需求规则
→ 客户端/前端/服务端实际上报日志
→ 数据库落库数据
```

串成自动化校验链路，减少人工抓包、查库、对字段和整理报告的重复工作。

> 说明：这个工具不限定 SDK 埋点，也可以用于 App、Web、小程序、服务端事件、前端 analytics、业务日志上报等场景。只要能通过 HTTP/HTTPS 抓到上报请求，并能定义字段规则，就可以接入。

## 核心思路

工具采用 **三端链路、两段式比对**。

三端：

1. **埋点需求规则**：说明应该上报什么。
2. **实际上报日志**：说明客户端、前端或服务端实际发了什么。
3. **数据库落库数据**：说明服务端最终保存了什么。

两段式比对：

1. **需求规则 vs 实际上报日志**
   - 事件是否触发
   - 事件名是否正确
   - 必填字段是否缺失
   - 字段类型是否正确
   - 字段值是否符合枚举、正则或固定值
   - 是否重复上报、多上报、少上报

2. **实际上报日志 vs 数据库落库数据**
   - 是否成功落库
   - 是否存在落库延迟
   - 落库字段是否完整
   - 字段映射是否正确
   - 落库值和上报值是否一致
   - 是否重复落库

如果第一段失败，一般说明问题在上报侧；如果第一段通过但第二段失败，一般说明问题在服务端接收、清洗、消息队列或入库链路。

## 功能特性

- 基于 Mitmproxy 捕获埋点/事件上报请求。
- 支持按 host、path、method、event 字段过滤请求。
- 支持解析 JSON Body、Form Body 和 Query 参数。
- 支持校验必填字段、字段类型、枚举值、正则、固定值。
- 支持从 CSV 埋点需求文档生成规则配置，并允许自定义列名映射。
- 支持识别未上报、重复上报、字段缺失、字段值错误。
- 支持可选数据库落库校验。
- 当前内置 SQLite，安装 `pymysql` 后可支持 MySQL。
- 支持输出 HTML 和 CSV 报告。
- 提供 Codex Skill，可让 Codex 辅助生成规则、解释报告和扩展脚本。

## 目录结构

```text
tracking-event-validator/
├── SKILL.md                         # Codex Skill 说明
├── README.md                        # 中文说明
├── requirements.txt                 # 可选依赖
├── scripts/
│   ├── mitm_addon.py                # Mitmproxy 抓包插件
│   ├── spec_from_csv.py             # CSV 埋点需求文档转规则
│   ├── validate_events.py           # 核心校验脚本
│   ├── db_check.py                  # 数据库落库查询
│   ├── report.py                    # HTML/CSV 报告生成
│   └── common.py
├── examples/
│   ├── tracking_spec.json           # 示例埋点规则
│   ├── tracking_spec.csv            # 示例埋点需求文档
│   ├── captured_events.jsonl        # 示例上报日志
│   └── db_config.sqlite.json        # SQLite 示例配置
└── references/
    └── spec_schema.md               # 规则格式说明
```

## 安装依赖

如果只跑示例校验，不需要安装额外依赖。

如果需要 Mitmproxy 抓包或 MySQL 查询，可以安装：

```bash
pip install -r requirements.txt
```

## 快速开始

进入工具目录：

```bash
cd opensource/tracking-event-validator
```

运行示例校验：

```bash
python3 scripts/validate_events.py \
  --spec examples/tracking_spec.json \
  --events examples/captured_events.jsonl \
  --out /tmp/tracking_validation.json
```

如果你的埋点需求是 CSV，可以先生成规则：

```bash
python3 scripts/spec_from_csv.py \
  --csv examples/tracking_spec.csv \
  --out /tmp/tracking_spec_from_csv.json \
  --capture-host track.example.com \
  --capture-path /collect \
  --column-map '{"event_name":"事件名","trigger":"触发动作","field_name":"字段名","type":"字段类型","required":"是否必填","enum":"枚举","regex":"正则","equals":"固定值","db_table":"数据库表","db_field":"数据库字段","identity":"是否匹配键"}'
```

不同团队的埋点文档列名不一样，可以通过 `--column-map` 自定义映射。

生成 HTML/CSV 报告：

```bash
python3 scripts/report.py \
  --result /tmp/tracking_validation.json \
  --html /tmp/tracking_report.html \
  --csv /tmp/tracking_report.csv
```

示例数据里故意放了一个失败项：

```text
add_cart 缺少必填字段 cart_id
```

报告会展示：

- 事件名
- 触发动作
- 校验阶段
- 校验结果
- 失败字段
- 预期规则
- 实际上报值
- 数据库落库值
- 失败原因

## 使用 Mitmproxy 抓包

启动 Mitmproxy：

```bash
mitmproxy -s scripts/mitm_addon.py \
  --set tracking_spec=examples/tracking_spec.json \
  --set tracking_out=captured_events.jsonl
```

然后让手机、模拟器、浏览器或被测服务的请求走 Mitmproxy 代理。

测试人员按照埋点规则对应的业务场景执行操作，比如：

```text
进入首页
点击商品
加入购物车
提交订单
支付成功
```

工具会自动捕获匹配的上报请求并写入 `captured_events.jsonl`。

随后运行校验和报告生成命令即可。

## 埋点规则示例

```json
{
  "event_name": "product_click",
  "trigger": "点击商品卡片",
  "required_fields": ["event_name", "user_id", "product_id", "page_id", "timestamp"],
  "field_rules": {
    "event_name": {"type": "string", "equals": "product_click"},
    "user_id": {"type": "string", "required": true},
    "product_id": {"type": "string", "regex": "^sku_\\d+$"},
    "page_id": {"type": "string", "enum": ["home", "search", "detail"]},
    "timestamp": {"type": "number", "required": true}
  }
}
```

完整规则格式见：

```text
references/spec_schema.md
```

## 数据库连接配置

SQLite：

```json
{
  "type": "sqlite",
  "path": "examples/tracking_demo.sqlite"
}
```

MySQL：

```json
{
  "type": "mysql",
  "host": "127.0.0.1",
  "port": 3306,
  "user": "root",
  "password": "password",
  "database": "tracking",
  "charset": "utf8mb4"
}
```

带落库校验执行：

```bash
python3 scripts/validate_events.py \
  --spec tracking_spec.json \
  --events captured_events.jsonl \
  --db-config db_config.json \
  --db-timeout 10 \
  --out validation_result.json
```

数据库字段名和上报字段名不一致时，在事件规则里配置 `db.field_mapping`。

## 为什么能提升效率

传统人工流程通常是：

```text
看埋点文档
→ 手工触发客户端行为
→ 手工抓包找请求
→ 手工复制字段
→ 手工查数据库
→ 手工对字段
→ 手工整理 Excel
→ 修复后重复回归
```

这个工具把重复动作自动化：

```text
自动抓包
→ 自动解析上报字段
→ 自动匹配规则
→ 自动校验字段
→ 自动查库
→ 自动比对落库
→ 自动输出报告
```

测试人员主要关注：

```text
按场景触发 + 看报告失败项 + 跟进异常链路
```

## 当前定位

这是一个 MVP 工具包，不是完整测试平台。

当前重点解决：

- 抓包
- 规则校验
- 落库比对
- 报告输出

后续可以继续扩展：

- 支持 Excel 埋点文档导入
- 支持 YAML 规则
- 支持 ClickHouse / PostgreSQL
- 支持 JUnit XML 报告，方便 CI 接入
- 支持 Web 可视化报告
- 支持 Codex 根据埋点文档生成规则配置
