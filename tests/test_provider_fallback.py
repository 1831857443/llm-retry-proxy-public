import asyncio
import json
import time
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from starlette.requests import Request

from retry_proxy.api import create_handlers
from retry_proxy.config import settings
from retry_proxy.key_pool import KeyEntry, KeyPool
from retry_proxy.routes import NoCompatibleUpstream, RouteRegistry
from retry_proxy.sse2ws import ResponsesWSBridge


def _pool(provider, models=("gpt-6.1-sol",), families=("responses",)):
    pool = KeyPool([], provider)
    pool.entries = [KeyEntry(
        provider + "-test-key", provider,
        routing_capabilities={
            "endpoint_families": families,
            "model_patterns": models,
            "model_list_known": True,
        },
    )]
    pool.finalize_entries()
    return pool


def _fixtures(model_routes="gpt-*;codex-*|provider_e;ht,deepseek-*|provider_a"):
    registry = RouteRegistry(SimpleNamespace(
        extra_upstreams="", upstream_url="https://provider_a.test", provider="provider_a",
        model_routes=model_routes,
    ))
    for provider in ("provider_e", "ht", "provider_a"):
        registry.register(provider, "/" + provider, "https://" + provider + ".test", provider)
    pools = {
        "https://provider_e.test": _pool("provider_e"),
        "https://ht.test": _pool("ht"),
        "https://provider_a.test": _pool("provider_a", ("deepseek-v4.1-flash",)),
    }
    return registry, pools


class ProviderFallbackRouteTests(unittest.TestCase):
    def setUp(self):
        self.registry, self.pools = _fixtures()

    def route(self, model="gpt-6.1-sol", path="responses"):
        return self.registry.match(path, model, pools=self.pools,
                                   endpoint_family="responses")

    def test_enabled_primary_is_preferred(self):
        self.assertEqual(self.route()[:2], ("https://provider_e.test", "provider_e"))

    def test_candidate_check_does_not_create_scheduler_views(self):
        self.assertEqual(self.route()[1], "provider_e")
        for pool in self.pools.values():
            self.assertEqual(pool.views(), [])

        view = self.pools["https://provider_e.test"].for_request(
            "gpt-6.1-sol", "responses", "responses",
        )
        self.assertEqual(view.pick().label, "provider_e")

    def test_disabled_primary_switches_to_backup_and_reenable_restores_primary(self):
        primary = self.pools["https://provider_e.test"]
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        self.assertEqual(self.route()[:2], ("https://ht.test", "ht"))
        self.pools["https://provider_e.test"] = primary
        self.assertEqual(self.route()[:2], ("https://provider_e.test", "provider_e"))

    def test_missing_primary_pool_uses_registered_backup(self):
        del self.pools["https://provider_e.test"]
        self.assertEqual(self.route()[:2], ("https://ht.test", "ht"))

    def test_incompatible_primary_model_uses_backup(self):
        self.pools["https://provider_e.test"] = _pool("provider_e", ("gpt-5.5",))
        self.assertEqual(self.route()[:2], ("https://ht.test", "ht"))

    def test_incompatible_primary_endpoint_uses_backup(self):
        self.pools["https://provider_e.test"] = _pool("provider_e", families=("chat",))
        self.assertEqual(self.route()[:2], ("https://ht.test", "ht"))

    def test_exhausted_candidates_do_not_route_gpt_to_default_provider_a(self):
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        self.pools["https://ht.test"] = KeyPool([], "ht")
        self.assertEqual(self.route()[:2], ("https://provider_e.test", "provider_e"))

    def test_explicit_prefix_does_not_switch_providers(self):
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        self.assertEqual(self.route(path="provider_e/responses"),
                         ("https://provider_e.test", "provider_e", "responses"))

    def test_deepseek_stays_on_provider_a(self):
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        self.assertEqual(self.route("deepseek-v4.1-flash")[:2],
                         ("https://provider_a.test", "provider_a"))

    def test_passthrough_keeps_primary_without_pool_access(self):
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        self.assertEqual(self.registry.match("responses", "gpt-6.1-sol")[:2],
                         ("https://provider_e.test", "provider_e"))


class AutomaticProviderRouteTests(unittest.TestCase):
    def setUp(self):
        self.registry, self.pools = _fixtures("gpt-*;codex-*|*,deepseek-*|provider_a,*|*")
        self.pools["https://provider_e.test"].route_priority = 10
        self.pools["https://ht.test"].route_priority = 20

    def route(self, model="gpt-6.1-sol", path="responses"):
        return self.registry.match(path, model, pools=self.pools,
                                   endpoint_family="responses")

    def disable_primary_pools(self):
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        self.pools["https://ht.test"] = KeyPool([], "ht")

    def add_upstream(self, provider, prefix=None, **kwargs):
        url = "https://" + provider + ".test"
        self.registry.register(provider, prefix or "/" + provider, url, provider)
        self.pools[url] = _pool(provider, **kwargs)
        return self.pools[url]

    def test_new_upstream_is_discovered_without_editing_model_rules(self):
        self.assertEqual(self.route()[1], "provider_e")
        self.disable_primary_pools()
        with self.assertRaises(NoCompatibleUpstream):
            self.route()
        self.add_upstream("new")
        self.assertEqual(self.route()[1], "new")

    def test_auto_routing_uses_live_priority_and_participation(self):
        new = self.add_upstream("new")
        self.assertEqual(self.route()[1], "provider_e")
        new.route_priority = 5
        self.assertEqual(self.route()[1], "new")
        new.auto_route_enabled = False
        self.assertEqual(self.route()[1], "provider_e")
        self.assertEqual(self.route(path="new/responses")[1], "new")

    def test_equal_priority_follows_add_order_not_prefix_length(self):
        self.disable_primary_pools()
        self.add_upstream("first", "/a")
        self.add_upstream("later", "/very-long-prefix")
        self.assertEqual(self.route()[1], "first")

    def test_auto_routing_requires_declared_model_and_endpoint(self):
        self.disable_primary_pools()
        self.add_upstream("wrong-model", models=("gpt-5.5",))
        self.add_upstream("wrong-protocol", families=("chat",))
        self.add_upstream("unknown")
        self.pools["https://unknown.test"] = KeyPool([("unknown-test-key", "unknown")])
        self.add_upstream("disabled")
        self.pools["https://disabled.test"] = KeyPool([], "disabled")
        with self.assertRaises(NoCompatibleUpstream):
            self.route()
        self.add_upstream("compatible")
        self.assertEqual(self.route()[1], "compatible")

    def test_manual_model_rules_can_declare_automatic_compatibility(self):
        self.disable_primary_pools()
        pool = self.add_upstream("manual")
        pool.entries = [KeyEntry("manual-test-key", "manual", models=("gpt-*",))]
        self.assertEqual(self.route()[1], "manual")

    def test_pinned_deepseek_does_not_escape_into_catch_all(self):
        alternate = self.add_upstream("other", models=("deepseek-v4.1-flash",))
        alternate.route_priority = 0
        self.assertEqual(self.route("deepseek-v4.1-flash")[1], "provider_a")
        self.pools["https://provider_a.test"] = KeyPool([], "provider_a")
        self.assertEqual(self.route("deepseek-v4.1-flash")[1], "provider_a")

    def test_new_model_uses_generic_automatic_rule(self):
        self.add_upstream("new-model", models=("other-model",))
        self.assertEqual(self.route("other-model")[1], "new-model")

    def test_unregistered_pools_are_not_automatic_targets(self):
        self.disable_primary_pools()
        self.pools["https://unregistered.test"] = _pool("unregistered")
        with self.assertRaises(NoCompatibleUpstream):
            self.route()


class _RoutingCaptured(Exception):
    pass


class ProviderFallbackRequestTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.registry, self.pools = _fixtures()
        self.config = replace(settings, proxy_api_key="gateway-test-key", dlp_mode="off")
        self.service = SimpleNamespace(request=AsyncMock(side_effect=_RoutingCaptured))
        self.proxy = create_handlers(self.service, SimpleNamespace())[-1]
        for target, value in (
            ("retry_proxy.api.settings", self.config),
            ("retry_proxy.config.settings", self.config),
            ("retry_proxy.sse2ws.settings", self.config),
            ("retry_proxy.api.KEY_POOLS", self.pools),
            ("retry_proxy.sse2ws.KEY_POOLS", self.pools),
            ("retry_proxy.routes.route_registry", self.registry),
        ):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def request(self, credential="gateway-test-key"):
        body = json.dumps({"model": "gpt-6.1-sol", "input": "test", "stream": True}).encode()
        delivered = False

        async def receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            await asyncio.Future()

        return Request({
            "type": "http", "method": "POST", "path": "/responses",
            "headers": [(b"content-type", b"application/json"),
                        (b"authorization", ("Bearer " + credential).encode())],
            "query_string": b"", "server": ("test", 80), "client": ("127.0.0.1", 1),
        }, receive=receive)

    async def assert_http_provider(self, provider):
        with self.assertRaises(_RoutingCaptured):
            await self.proxy("responses", self.request())
        args = self.service.request.await_args.args
        self.assertEqual(args[1], "https://" + provider + ".test/responses")
        self.assertEqual(args[5], provider)
        self.assertEqual(args[6], "gpt-6.1-sol")
        self.assertEqual(args[7].entries[0].key, provider + "-test-key")

    async def test_http_rechecks_disabled_keys_on_each_request(self):
        await self.assert_http_provider("provider_e")
        primary = self.pools["https://provider_e.test"]
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        await self.assert_http_provider("ht")
        self.pools["https://provider_e.test"] = primary
        await self.assert_http_provider("provider_e")

    async def test_http_wrong_credential_cannot_use_backup_keys(self):
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        with self.assertRaises(_RoutingCaptured):
            await self.proxy("responses", self.request("wrong-key"))
        args = self.service.request.await_args.args
        self.assertEqual(args[5], "provider_e")
        self.assertIsNone(args[7])

    async def test_http_no_enabled_candidates_returns_403_without_sending(self):
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        self.pools["https://ht.test"] = KeyPool([], "ht")
        response = await self.proxy("responses", self.request())
        self.assertEqual(response.status_code, 403)
        self.service.request.assert_not_awaited()

    def enable_automatic_rules(self):
        automatic, _ = _fixtures("gpt-*;codex-*|*,deepseek-*|provider_a,*|*")
        self.registry._model_routes = automatic._model_routes
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        self.pools["https://ht.test"] = KeyPool([], "ht")

    def add_future_provider(self):
        self.registry.register("future", "/future", "https://future.test", "future")
        self.pools["https://future.test"] = _pool("future")

    async def test_http_new_provider_receives_unprefixed_request(self):
        self.enable_automatic_rules()
        self.add_future_provider()
        await self.assert_http_provider("future")

    async def test_http_automatic_route_without_candidates_returns_clear_error(self):
        self.enable_automatic_rules()
        response = await self.proxy("responses", self.request())
        self.assertEqual(response.status_code, 403)
        self.assertEqual(json.loads(response.body)["error"]["reason"],
                         "no_enabled_matching_upstream")
        self.service.request.assert_not_awaited()

    def bridge(self):
        bridge = ResponsesWSBridge(
            SimpleNamespace(headers={"authorization": "Bearer gateway-test-key"}),
            "responses", self.service, SimpleNamespace(),
        )
        bridge.remaining = "responses"
        bridge.pool_credential_ok = True
        return bridge

    async def assert_ws_provider(self, bridge, provider):
        with self.assertRaises(_RoutingCaptured):
            await bridge._run_turn_inner(
                {"model": "gpt-6.1-sol", "input": [{"role": "user", "content": "test"}]},
                1, time.time(),
            )
        args = self.service.request.await_args.args
        self.assertEqual(args[1], "https://" + provider + ".test/responses")
        self.assertEqual(args[5], provider)
        self.assertEqual(args[7].entries[0].key, provider + "-test-key")

    async def test_websocket_rechecks_disabled_keys_on_each_turn(self):
        bridge = self.bridge()
        await self.assert_ws_provider(bridge, "provider_e")
        primary = self.pools["https://provider_e.test"]
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        await self.assert_ws_provider(bridge, "ht")
        self.pools["https://provider_e.test"] = primary
        await self.assert_ws_provider(bridge, "provider_e")

    async def test_websocket_no_enabled_candidates_closes_without_sending(self):
        self.pools["https://provider_e.test"] = KeyPool([], "provider_e")
        self.pools["https://ht.test"] = KeyPool([], "ht")
        bridge = self.bridge()
        bridge._safe_close_error = AsyncMock()
        result = await bridge._run_turn_inner(
            {"model": "gpt-6.1-sol", "input": [{"role": "user", "content": "test"}]},
            1, time.time(),
        )
        self.assertFalse(result)
        self.assertEqual(bridge._safe_close_error.await_args.args[0], 403)
        self.service.request.assert_not_awaited()

    async def test_websocket_new_provider_receives_turn(self):
        self.enable_automatic_rules()
        self.add_future_provider()
        await self.assert_ws_provider(self.bridge(), "future")

    async def test_websocket_automatic_route_without_candidates_closes(self):
        self.enable_automatic_rules()
        bridge = self.bridge()
        bridge._safe_close_error = AsyncMock()
        self.assertFalse(await bridge._run_turn_inner(
            {"model": "gpt-6.1-sol", "input": []}, 1, time.time(),
        ))
        self.assertEqual(bridge._safe_close_error.await_args.args[1],
                         "key_pool_no_compatible_route")
        self.service.request.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
