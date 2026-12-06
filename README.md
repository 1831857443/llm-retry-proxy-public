# llm-retry-proxy

A local LLM gateway for multi-upstream routing. It provides model compatibility filtering, priority scheduling, failover retries, key-pool management, and Chinese admin pages for status, logs, and settings.

The public version is designed to run with mock upstreams in tests. Real provider keys are supplied through environment variables and are never committed.

## Features

- Multi-upstream routing with priority groups
- Model compatibility filtering before dispatch
- Retry and failover handling
- Key-pool management with sanitized example configuration
- Chinese admin pages for status, logs, and settings
- Mock upstream tests for repeatable verification

## Quick start

```bash
cp .env.example .env
python3 -m pip install -r requirements.txt
python3 main.py
```

Set `UPSTREAM_URL`, `UPSTREAM_API_KEY`, `PROXY_API_KEY`, and `ADMIN_PASSWORD` in `.env` before exposing the service. The example configuration binds to `127.0.0.1` by default; put a reverse proxy and access controls in front of it before any network exposure.

## Grok/xAI

Grok can be configured as an optional OpenAI-compatible upstream. See `GROK_EXAMPLE.md`.

## Tests

```bash
python3 -m compileall -q main.py retry_proxy tests
python3 -m unittest discover -s tests -v
```

## Documentation

- `docs/configuration.md`
- `docs/routing.md`
- `docs/key-pool.md`
- `docs/deployment.md`
- `docs/logging-and-dlp.md`

## Attribution

This repository is based on an MIT-licensed upstream project and keeps the original copyright notice in `LICENSE`. See `NOTICE.md` for attribution and change notes.

## Privacy

Do not commit real keys, account pools, local paths, production domains, request logs, or sync state files. Use example files with placeholder values only.
