# Grok/xAI Upstream Example

Configure Grok as an optional OpenAI-compatible upstream through environment variables:

```bash
UPSTREAM_URL=https://api.x.ai/v1
UPSTREAM_API_KEY=
PROVIDER=grok
```

For multi-upstream routing, add Grok as one provider in the same priority and failover policy used for other OpenAI-compatible upstreams. Keep model compatibility filtering explicit so unsupported models are skipped before retry.

Public demos should use mock upstreams and placeholder keys. Log provider name, status class, latency, and retry count; do not log prompts, keys, or full request bodies.
