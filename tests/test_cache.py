"""TTL cache tests — TTL is driven by a fake clock, never real sleeping."""

from __future__ import annotations

from conftest import FakeClock, InMemoryTransport, make_client

from argos import BlocklistCache
from argos.ports.outbound.transport import TransportResponse


class TestBlocklistCache:
    def test_miss_then_hit(self):
        clock = FakeClock()
        cache = BlocklistCache(10.0, clock)
        assert cache.get("ip:1.1.1.1") is None
        cache.set("ip:1.1.1.1", True, "bad")
        assert cache.get("ip:1.1.1.1") == (True, "bad")

    def test_expires_at_ttl_boundary(self):
        clock = FakeClock()
        cache = BlocklistCache(10.0, clock)
        cache.set("k", True, "r")
        clock.advance(9.999)
        assert cache.get("k") is not None
        clock.advance(0.001)
        assert cache.get("k") is None

    def test_per_entry_ttl_override(self):
        clock = FakeClock()
        cache = BlocklistCache(60.0, clock)
        cache.set("short", True, "r", ttl=1.0)
        clock.advance(2)
        assert cache.get("short") is None

    def test_clear(self):
        cache = BlocklistCache(10.0, FakeClock())
        cache.set("k", False, "")
        assert len(cache) == 1
        cache.clear()
        assert cache.get("k") is None

    def test_bounded_eviction(self):
        cache = BlocklistCache(60.0, FakeClock(), max_entries=2)
        cache.set("a", True, "")
        cache.set("b", True, "")
        cache.set("c", True, "")
        assert len(cache) == 2
        assert cache.get("a") is None
        assert cache.get("c") is not None


class TestClientCacheIntegration:
    def test_second_lookup_is_served_from_cache(self):
        t = InMemoryTransport(
            {
                "/api/v1/admin/blocklist/ip/check": TransportResponse(
                    200, '{"blocked": true, "reason": "test"}'
                )
            }
        )
        client = make_client(t, blocklist_cache_ttl=60.0)
        assert client.is_blocked("1.2.3.4") == (True, "test")
        assert client.is_blocked("1.2.3.4") == (True, "test")
        assert t.calls_to("/ip/check") == 1

    def test_cache_expires_and_refetches(self):
        clock = FakeClock()
        t = InMemoryTransport(
            {"/api/v1/admin/blocklist/ip/check": TransportResponse(200, '{"blocked": false}')}
        )
        client = make_client(t, clock=clock, blocklist_cache_ttl=5.0)
        client.is_blocked("1.2.3.4")
        clock.advance(6)
        client.is_blocked("1.2.3.4")
        assert t.calls_to("/ip/check") == 2

    def test_user_and_ip_cache_keys_are_distinct(self):
        t = InMemoryTransport(
            {
                "/ip/check": TransportResponse(200, '{"blocked": true, "reason": "ip"}'),
                "/user/check": TransportResponse(200, '{"blocked": false}'),
            }
        )
        client = make_client(t)
        assert client.is_blocked("1.1.1.1") == (True, "ip")
        assert client.is_user_blocked("1.1.1.1") == (False, "")
        assert t.calls_to("/ip/check") == 1
        assert t.calls_to("/user/check") == 1
