# Development notes

- Keep provider examples generic. Do not commit real keys, account pools, local paths, production domains, or request logs.
- Run `python3 -m compileall -q main.py retry_proxy tests` and `python3 -m unittest discover -s tests -v` before release.
- Update `NOTICE.md` when upstream attribution or third-party dependencies change.
- Treat `.env*.example` files as public templates: variable names and placeholder values only.
