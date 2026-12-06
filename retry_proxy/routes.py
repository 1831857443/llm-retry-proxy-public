import re

from .config import logger, settings

EXCLUDE_PATHS = {"favicon.ico", "robots.txt", "sitemap.xml", "manifest.json", "site.webmanifest", "browserconfig.xml"}


class NoCompatibleUpstream(ValueError):
    """No enabled, registered pool can serve an automatic model route."""

# 版本段：v1、v2、v12…（大小写不敏感）；用于下游版本优先的叠加消除
_VERSION_LEADING = re.compile(r"^v\d+(?:/|$)", re.IGNORECASE)
_VERSION_TRAILING = re.compile(r"/v\d+$", re.IGNORECASE)


def build_proxy_url(upstream_url, remaining):
    """拼接转发 URL，下游版本优先避免 /v1/v1 叠加。

    上游基地址以 /vN 结尾（如 https://…/go/v1）且下游路径以 /vN 开头时，
    移除上游基地址的版本段、保留下游版本，避免转发为 https://…/go/v1/v1/…；
    无叠加时保持既有拼接行为不变。
    """
    if not remaining:
        return upstream_url
    base = upstream_url.rstrip("/")
    if _VERSION_LEADING.match(remaining) and _VERSION_TRAILING.search(base):
        base = base[: base.rfind("/")]
    return f"{base}/{remaining}"


def is_excluded_path(path: str) -> bool:
    return path.lstrip("/").lower() in EXCLUDE_PATHS


def normalize_route_prefix(prefix: str) -> str:
    value = (prefix or "").strip()
    if not value:
        return ""
    if "://" in value or any(char.isspace() or char in "?#|," for char in value):
        raise ValueError("代理前缀只能是路径，例如 /provider_c")
    value = "/" + value.strip("/")
    if value == "/":
        return ""
    return value


class RouteRegistry:
    """Combines immutable environment routes with persisted runtime routes."""

    def __init__(self, config=settings):
        self.config = config
        self._environment = self._build_environment_routes()
        self._model_routes = self._build_model_routes()
        self._managed = {}
        self.routes = []
        self._refresh()

    def _build_environment_routes(self):
        routes = []
        raw_entries = self.config.extra_upstreams.strip()
        for entry in raw_entries.split(",") if raw_entries else []:
            parts = entry.strip().split("|")
            if len(parts) < 2 or not parts[0].strip() or not parts[1].strip():
                logger.warning(f"EXTRA_UPSTREAMS 条目格式错误，跳过: {entry!r}（应为 prefix|url|provider）")
                continue
            try:
                prefix = normalize_route_prefix(parts[0])
            except ValueError as exc:
                logger.warning(f"EXTRA_UPSTREAMS 条目格式错误，跳过: {entry!r}（{exc}）")
                continue
            if not prefix:
                logger.warning(f"EXTRA_UPSTREAMS 不支持默认路由，跳过: {entry!r}")
                continue
            url = parts[1].strip().rstrip("/")
            provider = parts[2].strip() if len(parts) >= 3 and parts[2].strip() else prefix.lstrip("/")
            routes.append((prefix, url, provider, True))
        return routes

    def _build_model_routes(self):
        routes = []
        raw = getattr(self.config, "model_routes", "") or ""
        for entry in raw.split(","):
            parts = [item.strip() for item in entry.split("|")]
            if len(parts) < 2 or not parts[0] or not parts[1]:
                continue
            patterns = tuple(pattern.strip().lower() for pattern in parts[0].split(";") if pattern.strip())
            providers = tuple(provider.strip() for provider in parts[1].split(";")
                              if provider.strip())
            if patterns and providers:
                routes.append((patterns, providers))
        return routes

    def _refresh(self):
        environment = {route[0]: route for route in self._environment}
        managed = [
            route for route in self._managed.values()
            if route[0] not in environment or route[2] == environment[route[0]][2]
        ]
        overridden = {route[0] for route in managed}
        extras = managed + [route for route in self._environment if route[0] not in overridden]
        extras.sort(key=lambda route: len(route[0]), reverse=True)
        self.routes[:] = extras + [("", self.config.upstream_url, self.config.provider, False)]

    def environment_upstream(self, prefix: str, upstream_url: str, provider: str = "") -> str:
        """Resolve the runtime upstream when a sync source reuses an env route."""
        prefix = normalize_route_prefix(prefix)
        upstream_url = (upstream_url or "").strip().rstrip("/")
        environment = next((route for route in self._environment if route[0] == prefix), None)
        if environment is None or environment[1] == upstream_url:
            return upstream_url
        if (provider or "").strip() == environment[2]:
            return upstream_url
        raise ValueError(f"代理前缀 {prefix} 已由 EXTRA_UPSTREAMS 配置为 {environment[1]}")

    def validate(self, source_id: str, prefix: str, upstream_url: str, provider: str = ""):
        prefix = normalize_route_prefix(prefix)
        if not prefix:
            return prefix
        self.environment_upstream(prefix, upstream_url, provider)
        conflict = next(
            ((sid, route) for sid, route in self._managed.items()
             if sid != source_id and route[0] == prefix),
            None,
        )
        if conflict is not None:
            _, route = conflict
            owner = route[2] or "未命名号池"
            upstream = route[1] or "未知上游"
            raise ValueError(
                f"代理前缀 {prefix} 已被其他号池连接使用：号池 {owner} "
                f"（上游：{upstream}）；"
                f"请为当前号池填写独立前缀，例如 /provider_e"
            )
        return prefix

    def register(self, source_id: str, prefix: str, upstream_url: str, provider: str):
        prefix = self.validate(source_id, prefix, upstream_url, provider)
        if not prefix:
            self.unregister(source_id)
            return ""
        upstream_url = (upstream_url or "").strip().rstrip("/")
        self._managed[source_id] = (prefix, upstream_url, (provider or prefix.lstrip("/")).strip(), True)
        self._refresh()
        return prefix

    def unregister(self, source_id: str):
        if self._managed.pop(source_id, None) is not None:
            self._refresh()

    def clear_managed(self):
        if self._managed:
            self._managed.clear()
            self._refresh()

    def environment_prefix_for_url(self, upstream_url: str) -> str:
        upstream_url = (upstream_url or "").strip().rstrip("/")
        route = next((route for route in self._environment if route[1] == upstream_url), None)
        return route[0] if route else ""

    def has_route_for_url(self, upstream_url: str) -> bool:
        """Return whether an upstream is reachable through the current route table."""
        upstream_url = (upstream_url or "").strip().rstrip("/")
        return any(route[1].rstrip("/") == upstream_url for route in self.routes)

    def model_route_summary(self):
        return [{"models": list(patterns), "providers": list(providers)}
                for patterns, providers in self._model_routes]

    def _ordered_upstreams(self):
        """Use registration order for provider selection, independent of prefix length."""
        active = {(route[1], route[2]) for route in self.routes}
        seen = set()
        for route in self._environment + list(self._managed.values()) + [
                ("", self.config.upstream_url, self.config.provider, False)]:
            if (route[1], route[2]) in active and route[1] not in seen:
                seen.add(route[1])
                yield route

    def match(self, path: str, model: str = "", *, pools=None,
              endpoint_family: str = "", model_scope: str = ""):
        fallback = None
        for prefix, upstream_url, provider, strip in self.routes:
            if not prefix:
                fallback = (upstream_url, provider, path)
                continue
            path_prefix = prefix.lstrip("/")
            if path == path_prefix or path.startswith(path_prefix + "/"):
                remaining = path[len(path_prefix):].lstrip("/") if strip else path
                return upstream_url, provider, remaining
        model = (model or "").strip().lower()
        first_model_route = None
        automatic_route = False
        visited = set()
        if model:
            import fnmatch
            for patterns, target_providers in self._model_routes:
                if not any(fnmatch.fnmatchcase(model, pattern) for pattern in patterns):
                    continue
                for target_provider in target_providers:
                    if target_provider == "*":
                        if pools is None:
                            continue
                        automatic_route = True
                        targets = sorted(
                            self._ordered_upstreams(),
                            key=lambda route: getattr(pools.get(route[1]), "route_priority", 100),
                        )
                        for target in targets:
                            if target[1] in visited:
                                continue
                            visited.add(target[1])
                            pool = pools.get(target[1])
                            if pool is not None and pool.has_automatic_candidates(
                                    model, path, endpoint_family, model_scope):
                                return target[1], target[2], path
                        continue
                    target = next((route for route in self._ordered_upstreams()
                                   if route[2].lower() == target_provider.lower()), None)
                    if target is None:
                        continue
                    visited.add(target[1])
                    candidate = (target[1], target[2], path)
                    if first_model_route is None:
                        first_model_route = candidate
                    if pools is not None:
                        pool = pools.get(target[1])
                        if pool is None or not pool.has_request_candidates(
                                model, path, endpoint_family, model_scope):
                            continue
                    return candidate
                # The first matching model rule is authoritative, including a
                # pinned provider. A later catch-all must not override it.
                break
        if automatic_route:
            raise NoCompatibleUpstream("No enabled upstream supports this model and endpoint")
        # Keep an exhausted model route scoped to its configured providers;
        # sending it to the default could leak a GPT request into another pool.
        if first_model_route is not None:
            return first_model_route
        return fallback or (self.config.upstream_url, self.config.provider, path)


route_registry = RouteRegistry()
ROUTES = route_registry.routes


def build_routes():
    return list(RouteRegistry(settings).routes)


def match_route(path: str, model: str = "", *, pools=None,
                endpoint_family: str = "", model_scope: str = ""):
    return route_registry.match(path, model, pools=pools,
                                endpoint_family=endpoint_family, model_scope=model_scope)
