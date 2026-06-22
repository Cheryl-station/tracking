# 示例

运行示例校验：

```bash
cd opensource/sdk-tracking-validator

python3 scripts/validate_events.py \
  --spec examples/tracking_spec.json \
  --events examples/captured_events.jsonl \
  --out /tmp/sdk_tracking_validation.json

python3 scripts/report.py \
  --result /tmp/sdk_tracking_validation.json \
  --html /tmp/sdk_tracking_report.html \
  --csv /tmp/sdk_tracking_report.csv
```

示例数据里故意放了一个失败项：

```text
add_cart: missing required field cart_id
```

这个例子用于展示报告如何识别“实际上报缺字段”这类第一阶段问题。
