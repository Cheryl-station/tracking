---
name: tracking-event-validator
description: 当用户需要读取埋点需求文档、生成可配置埋点规则、用 Mitmproxy 抓取实际上报日志、校验上报字段、连接数据库校验落库字段，并生成 HTML/CSV 报告时使用。适用于 App SDK、Web、小程序、服务端事件、业务日志等埋点/事件上报校验场景。
---

# 埋点事件自动校验

这个 Skill 指导 Codex 使用当前工具包完成埋点/事件上报校验。它不是面试话术 Skill，而是一个实际工具工作流。

目标链路：

```text
埋点需求文档
→ 规则配置 tracking_spec.json
→ Mitmproxy 抓取实际上报日志 captured_events.jsonl
→ 需求规则 vs 实际上报日志
→ 实际上报日志 vs 数据库落库字段
→ HTML/CSV 报告
```

## 可处理的输入

常见输入包括：

- 埋点需求文档：CSV、手工整理后的 JSON，或用户贴出的字段表。
- 实际上报日志：Mitmproxy 捕获的 HTTP/HTTPS 请求，保存为 JSONL。
- 数据库配置：SQLite 或 MySQL 连接信息。
- 字段映射：上报字段名和数据库字段名不一致时，通过配置映射。

## 工具文件

- `scripts/spec_from_csv.py`：把 CSV 埋点需求文档转换成 `tracking_spec.json`。
- `scripts/mitm_addon.py`：Mitmproxy 插件，抓取匹配的埋点/事件上报请求。
- `scripts/validate_events.py`：核心校验脚本，执行两段式比对。
- `scripts/db_check.py`：数据库落库查询辅助，支持 SQLite 和可选 MySQL。
- `scripts/report.py`：生成 HTML/CSV 报告。
- `references/spec_schema.md`：规则配置格式说明。

## 工作流

### 1. 读取埋点需求文档并生成规则

如果需求文档已整理成 CSV，使用：

```bash
python3 scripts/spec_from_csv.py \
  --csv examples/tracking_spec.csv \
  --out tracking_spec.json \
  --capture-host track.example.com \
  --capture-path /collect
```

默认 CSV 字段：

```text
event_name, trigger, field_name, type, required, enum, regex, equals,
db_table, db_field, identity
```

不同团队的埋点文档列名可能不同，可以用 `--column-map` 自定义列名映射：

```bash
python3 scripts/spec_from_csv.py \
  --csv product_tracking_doc.csv \
  --out tracking_spec.json \
  --column-map '{"event_name":"事件名","trigger":"触发动作","field_name":"字段名","type":"字段类型","required":"是否必填","db_field":"数仓字段"}'
```

如果用户给的是 Excel，优先建议另存为 CSV；需要原生 Excel 支持时再扩展脚本。

### 2. 配置抓包规则

`tracking_spec.json` 的 `capture` 用于定义 Mitmproxy 抓哪些请求：

```json
{
  "capture": {
    "host_contains": ["track.example.com"],
    "path_contains": ["/collect"],
    "methods": ["GET", "POST"],
    "event_field": "event_name"
  }
}
```

这些字段都应该允许用户按项目修改。

### 3. 抓取实际上报日志

启动 Mitmproxy：

```bash
mitmproxy -s scripts/mitm_addon.py \
  --set tracking_spec=tracking_spec.json \
  --set tracking_out=captured_events.jsonl
```

然后让手机、模拟器、浏览器或服务请求走 Mitmproxy 代理。测试人员触发业务行为后，脚本会把匹配的上报请求写到 `captured_events.jsonl`。

### 4. 配置数据库连接

SQLite 示例：

```json
{
  "type": "sqlite",
  "path": "examples/tracking_demo.sqlite"
}
```

MySQL 示例：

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

不要把真实密码提交到公开仓库。开源示例只能放假数据或模板。

### 5. 配置上报字段和落库字段映射

同一个字段在上报日志和数据库里经常名字不同，必须通过规则配置映射：

```json
{
  "event_name": "product_click",
  "identity_fields": ["event_name", "user_id", "product_id"],
  "db": {
    "enabled": true,
    "table": "event_log",
    "field_mapping": {
      "event_name": "event_name",
      "user_id": "uid",
      "product_id": "sku_id",
      "page_id": "page_code",
      "timestamp": "event_time"
    }
  }
}
```

`identity_fields` 用于定位数据库中的对应记录。优先使用 `trace_id`，没有时用 `event_name + user_id + device_id + 时间窗口 + 业务字段`。

### 6. 执行两段式校验

不查数据库，只校验需求规则和实际上报：

```bash
python3 scripts/validate_events.py \
  --spec tracking_spec.json \
  --events captured_events.jsonl \
  --out validation_result.json
```

带数据库落库校验：

```bash
python3 scripts/validate_events.py \
  --spec tracking_spec.json \
  --events captured_events.jsonl \
  --db-config db_config.json \
  --db-timeout 10 \
  --out validation_result.json
```

校验逻辑：

1. 先校验 **需求规则 vs 实际上报日志**。
2. 只有该事件的上报字段通过后，才继续校验 **实际上报日志 vs 数据库落库字段**。
3. 数据库查询支持短轮询，避免异步落库导致误判。

### 7. 生成报告

```bash
python3 scripts/report.py \
  --result validation_result.json \
  --html tracking_report.html \
  --csv tracking_report.csv
```

报告应展示：

- 事件名
- 触发动作
- 校验阶段
- 校验结果
- 失败字段
- 预期规则
- 实际上报值
- 数据库落库值
- 失败原因

## 配置原则

不同业务的埋点差异很大，以下内容必须保持可配置：

- 埋点接口 host/path/method
- 事件名字段，如 `event_name`、`event`、`eventId`
- 上报字段类型、必填、枚举、正则、固定值
- 事件唯一匹配字段 `identity_fields`
- 数据库类型和连接方式
- 数据库表名
- 上报字段到数据库字段的映射 `field_mapping`
- 落库等待时间 `--db-timeout`

## 处理规则

当第一阶段失败：

- 客户端/前端/服务端实际上报不符合需求。
- 报告标记为 `spec_vs_client`。
- 不强制继续查数据库，避免错误数据污染第二阶段判断。

当第一阶段通过、第二阶段失败：

- 上报侧基本正确。
- 问题可能在接收、清洗、消息队列、字段映射或入库链路。
- 报告标记为 `client_vs_db`。

## 输出要求

控制台只用于调试，最终结果必须生成 HTML/CSV 报告。不要让用户只靠控制台判断。

