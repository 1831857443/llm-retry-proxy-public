# 多上游路由

[返回 README](../README.md)

通过 `EXTRA_UPSTREAMS` 可在同一个代理实例内同时转发多个上游端点，按**请求路径前缀**分流。匹配前缀的请求会**去掉前缀**后转发到对应上游；未匹配任何前缀的请求走默认 `UPSTREAM_URL`。

## 配置格式

```
EXTRA_UPSTREAMS=prefix|url|provider,prefix|url|provider,...
```

- `prefix`：请求路径前缀（如 `/anthropic`），不带前导斜杠也行
- `url`：对应上游地址（不要带尾斜杠）
- `provider`：写入日志的供应商标签，用于统计面板区分；留空则取 `prefix` 去掉斜杠

多组用逗号分隔，**长前缀优先匹配**（避免短前缀误吞）。

## 示例

默认上游是讯飞星火 MaaS（OpenAI 兼容），同时需要转发一个 Anthropic 端点：

```env
UPSTREAM_URL=https://provider-d.example.com/v2
PROVIDER=provider_d
EXTRA_UPSTREAMS=/anthropic|https://provider-d.example.com/anthropic|provider_d
```

| 客户端请求 | 匹配路由 | 实际转发到 |
|---|---|---|
| `POST /chat/completions` | 默认 | `https://.../v2/chat/completions` |
| `POST /anthropic/v1/messages` | `/anthropic` | `https://.../anthropic/v1/messages` |

> 前缀 `/anthropic` 被去掉，剩余路径 `v1/messages` 拼接到上游 `.../anthropic` 之后。鉴权头（如 `x-api-key`、`anthropic-version`）原样透传，对客户端完全透明。

### 多组路由

```env
EXTRA_UPSTREAMS=/anthropic|https://api.anthropic.com|anthropic,/gemini|https://generativelanguage.googleapis.com|gemini
```

统计面板的“按供应商”表格会按 `provider` 标签分别统计各上游的可用率/重试次数；“按路径”表格则按原始请求路径（含前缀）聚合。

## 路由与号池能力的关系

未指定服务商路径前缀时，可以用 `MODEL_ROUTES` 按模型指定固定服务商或自动发现：

```env
MODEL_ROUTES=gpt-*;codex-*|*,deepseek-*|provider_a,*|*
```

模型通配符之间、同一规则的候选服务商之间均用分号分隔，不同规则用逗号分隔。第一条匹配模型的规则生效，后面的通用规则不会覆盖固定规则。`*` 表示在已登记路由和号池中自动寻找兼容上游，按号池页面的“上游优先级”从小到大排列，相同优先级按添加顺序。页面可关闭某上游“参与自动入口选号”；新上游默认为参与、优先级 100。设置热更新并持久保存，日常新增、停用、重新启用或调整优先级不需要重启网关。

自动发现同时要求已启用 Key、声明支持该模型、端点能力兼容以及手工分组规则匹配。同步得到的模型列表或手工填写的模型通配符可声明支持的模型；没有模型声明的通用 Key 不会成为自动候选，避免误投 GPT 请求。候选服务商必须已经通过 `EXTRA_UPSTREAMS` 或号池管理页登记了唯一路由前缀。只建立登录连接、没有同步到模型能力和 Key 时不参与。

上例中，GPT/Codex 使用页面优先级；本部署设置 Provider E=10、Provider F=20、新增上游默认=100。Provider E 的兼容 Key 全部停用后，下一次请求选择 Provider F；两者都停用后，会自动选择后续新增的兼容上游。重新启用优先级更高的上游后，下一次请求恢复使用它。Example model rules can pin a model family to one provider：即使后来增加了另一个 DeepSeek 上游，该规则仍然只选择 ProviderA。其它模型使用最后一条自动规则。

仍支持有序的明确名单，如 `gpt-*|provider_e;ht;*`（先明确候选，再自动发现）或 `deepseek-*|provider_a`（固定）。自动发现需要合法的网关号池凭据；普通透传请求不使用本地号池 Key。

此切换发生在发出上游请求前：已启用 Key 的上游错误、限流及冷却仍按该池现有机制处理，不会在重试中跨服务商。已经开始的响应保持原路由；没有自动候选 Key 时返回 Provider FTP 403 和 `key_pool_no_compatible_route`，不会把请求发送给默认上游。使用 `/provider_e` 等显式服务商前缀时始终遵循该前缀；普通透传请求保留原有路由行为。

多上游路由先按原始请求路径确定唯一上游并去除代理前缀，随后号池才根据剩余路径和模型筛选兼容 Key。例如 `/anthropic/v1/messages` 先命中 `/anthropic` 上游，号池看到的端点是 `v1/messages`。重试期间不会切换到其它 `EXTRA_UPSTREAMS` 上游。

在线同步池带有结构化能力时，Chat、Responses、Messages、Images、Embeddings、Audio 和 Gemini 原生端点只会进入兼容分组。识别到端点但没有兼容分组时返回 403，不会回落到同一池的其它平台；跨上游或跨协议 fallback 仍需通过显式路由与客户端策略配置。
