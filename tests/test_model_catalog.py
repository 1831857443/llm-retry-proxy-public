import unittest
from types import SimpleNamespace
from unittest.mock import patch

from starlette.requests import Request

from retry_proxy.api import create_handlers
from retry_proxy.key_pool import KeyEntry, KeyPool


def _request(authorization=""):
    headers = []
    if authorization:
        headers.append((b"authorization", authorization.encode("ascii")))
    return Request({
        "type": "http", "method": "GET", "path": "/v1/models",
        "headers": headers, "query_string": b"", "server": ("test", 80),
    })


class ModelCatalogTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.config = SimpleNamespace(proxy_api_key="gateway-secret", provider="default")
        self.sn_api = KeyPool([], "provider_e")
        self.sn_api.entries = [KeyEntry(
            "sn-key", "sn",
            routing_capabilities={
                "model_patterns": ["gpt-6.1-sol", "gpt-5.6-sol", "gpt-*"] ,
                "rejected_models": ["gpt-5.6-sol"],
            },
        )]
        self.provider_a = KeyPool([], "provider_a")
        self.provider_a.entries = [KeyEntry(
            "provider_a-key", "provider_a",
            routing_capabilities={
                "model_patterns": ["deepseek-v4.1-flash", "gpt-6.1-sol"],
            },
        )]
        self.catalog = create_handlers(None, None)[-2]

    async def test_catalog_merges_exact_models_deduplicates_and_omits_patterns(self):
        with patch("retry_proxy.api.settings", self.config), \
                patch("retry_proxy.config.settings", self.config), \
                patch("retry_proxy.api.KEY_POOLS", {
                    "https://provider_e.test": self.sn_api,
                    "https://provider_a.test": self.provider_a,
                }):
            response = await self.catalog(_request("Bearer gateway-secret"))

        self.assertEqual(response["object"], "list")
        self.assertEqual(response["data"], [
            {"id": "deepseek-v4.1-flash", "object": "model", "owned_by": "provider_a"},
            {"id": "gpt-6.1-sol", "object": "model", "owned_by": "provider_e"},
        ])

    async def test_catalog_rejects_missing_or_wrong_gateway_key(self):
        with patch("retry_proxy.api.settings", self.config), \
                patch("retry_proxy.config.settings", self.config), \
                patch("retry_proxy.api.KEY_POOLS", {}):
            missing = await self.catalog(_request())
            wrong = await self.catalog(_request("Bearer wrong"))

        self.assertEqual(missing.status_code, 401)
        self.assertEqual(wrong.status_code, 401)
        self.assertEqual(missing.headers["www-authenticate"], "Bearer")


if __name__ == "__main__":
    unittest.main()
