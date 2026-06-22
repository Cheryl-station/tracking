# 埋点规则格式说明

第一版使用 JSON，避免强制依赖 YAML 解析库。

如果埋点需求是 CSV，可以使用 `scripts/spec_from_csv.py` 转换成 JSON 规则。不同团队文档列名不同，通过 `--column-map` 自定义。

顶层字段：

```json
{
  "capture": {
    "host_contains": ["track.example.com"],
    "path_contains": ["/collect"],
    "methods": ["GET", "POST"],
    "event_field": "event_name"
  },
  "events": []
}
```

每个事件：

```json
{
  "event_name": "product_click",
  "trigger": "Click product card",
  "required_fields": ["user_id", "product_id", "page_id", "timestamp"],
  "field_rules": {
    "user_id": {"type": "string", "required": true},
    "timestamp": {"type": "number", "required": true},
    "page_id": {"type": "string", "enum": ["home", "search", "detail"]},
    "product_id": {"type": "string", "regex": "^sku_\\d+$"}
  },
  "identity_fields": ["event_name", "user_id", "product_id"],
  "db": {
    "enabled": false,
    "table": "event_log",
    "field_mapping": {
      "event_name": "event_name",
      "user_id": "user_id",
      "product_id": "product_id",
      "page_id": "page_id"
    }
  }
}
```

支持的字段规则：

- `type`：`string`、`number`、`integer`、`boolean`、`object`、`array`
- `required`：是否必填
- `enum`：允许值列表
- `regex`：正则表达式
- `equals`：固定期望值
- `allow_empty`：是否允许空值
