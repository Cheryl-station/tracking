---
name: tracking-event-validator
description: 当用户需要校验埋点、事件上报、前端 analytics、客户端/服务端行为日志、数据库落库数据时使用。该 Skill 指导 Codex 使用 Mitmproxy + Python 工具链，将埋点需求规则、实际上报日志和数据库落库记录做两段式自动比对，并生成 HTML/CSV 报告。
---

# 埋点事件自动校验 Skill

这个 Skill 用于处理埋点/事件上报校验场景，不限定 SDK。适用范围包括：

- App SDK 埋点
- Web 前端 analytics
- 小程序埋点
- 服务端事件上报
- 业务行为日志上报
- 数据库落库一致性校验

## 核心链路

始终按下面这条链路理解和解释：

```text
埋点需求规则
→ 实际上报日志
→ 数据库落库数据
→ 自动校验报告
```

## 核心设计：三端链路、两段式比对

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
   - 字段值是否符合枚举、正则、固定值
   - 是否重复上报、多上报、少上报

2. **实际上报日志 vs 数据库落库数据**
   - 数据库是否成功落库
   - 是否存在落库延迟
   - 落库字段是否完整
   - 字段映射是否正确
   - 数据库值和上报值是否一致
   - 是否重复落库

如果第一段失败，通常归为上报侧问题；如果第一段通过但第二段失败，通常归为服务端接收、清洗、消息队列或入库链路问题。

## 工具形态

默认将该项目描述为：

**基于 Mitmproxy + Python 的埋点事件自动校验工具包。**

不要默认说成完整平台，除非用户明确要求平台化。

包含脚本：

- `scripts/mitm_addon.py`：Mitmproxy 抓包插件，捕获匹配的埋点/事件上报请求。
- `scripts/validate_events.py`：核心校验脚本，执行规则校验和可选落库校验。
- `scripts/db_check.py`：数据库落库查询辅助，支持 SQLite 和可选 MySQL。
- `scripts/report.py`：生成 HTML/CSV 报告。

## 常用命令

运行示例校验：

```bash
python3 scripts/validate_events.py \
  --spec examples/tracking_spec.json \
  --events examples/captured_events.jsonl \
  --out /tmp/tracking_validation.json
```

生成报告：

```bash
python3 scripts/report.py \
  --result /tmp/tracking_validation.json \
  --html /tmp/tracking_report.html \
  --csv /tmp/tracking_report.csv
```

启动 Mitmproxy 抓包：

```bash
mitmproxy -s scripts/mitm_addon.py \
  --set tracking_spec=examples/tracking_spec.json \
  --set tracking_out=captured_events.jsonl
```

## 输出说明

不要只说“控制台输出”。

正确说法：

- 控制台用于实时调试。
- HTML/CSV 报告用于测试人员查看、复盘和交付。

报告应包含：

- 事件名
- 触发动作
- 校验阶段
- 校验结果
- 失败字段
- 预期规则
- 实际上报值
- 数据库落库值
- 失败原因

## 效率提升说法

当解释为什么能把几周的埋点专项压缩到几天时，不要说测试范围减少了。

要说清楚：重复人工动作被自动化了：

- 人工抓包筛选
- 人工复制字段
- 人工查数据库
- 人工字段比对
- 人工整理 Excel
- 修复后重复回归

测试人员仍然需要按业务场景触发操作，或接入已有 UI 自动化触发。工具自动完成抓包、解析、规则校验、查库、比对和报告输出。

## 安全边界

不要默认声称：

- 已经能全自动操作客户端
- 已经是完整平台
- 数据库落库一定实时

推荐说法：

- 测试人员手工或通过已有自动化触发业务场景。
- 工具负责自动抓包、解析、校验、查库、比对和报告输出。
- 对异步落库使用时间窗口和短轮询，避免一次查不到就误判。

## 推荐回答结构

当用户让你生成面试回答或说明文档时，按这个顺序组织：

1. 背景痛点
2. 工具是什么
3. 三端链路、两段式比对
4. 测试人员怎么使用
5. 报告怎么看
6. 如何定位问题归属
7. 为什么提效
8. 一句话总结

