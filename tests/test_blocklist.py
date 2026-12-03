"""Blocklist management + access-check tests."""

from __future__ import annotations

from conftest import ENV_ID, InMemoryTransport, make_client

from argos import ArgosAPIError, BlockStatus
from argos.ports.outbound.transport import TransportResponse


class TestAccessChecks:
    def test_check_access_aggregates_ip_and_user(self):
        t = InMemoryTransport(
            {
                "/ip/check": TransportResponse(200, '{"blocked": true, "reason": "ip"}'),
                "/user/check": TransportResponse(200, '{"blocked": true, "reason": "user"}'),
            }
        )
        client = make_client(t)
        status = client.check_access(ip="1.2.3.4", user_id="u1")
        assert isinstance(status, BlockStatus)
        assert status.blocked and status.ip_blocked and status.user_blocked
        assert status.block_reason == "ip; user"

    def test_check_access_allow(self):
        client = make_client(InMemoryTransport())
        status = client.check_access(ip="1.2.3.4")
        assert status == BlockStatus()

    def test_transport_error_fails_open(self):
        t = InMemoryTransport({"/ip/check": TransportResponse(500, "boom")})
        client = make_client(t)
        assert client.is_blocked("1.2.3.4") == (False, "")

    def test_non_json_response_fails_open(self):
        t = InMemoryTransport({"/ip/check": TransportResponse(200, "nope")})
        client = make_client(t)
        assert client.is_blocked("1.2.3.4") == (False, "")


class TestBlocklistManagement:
    def test_block_ip_posts_and_populates_cache(self):
        t = InMemoryTransport(
            {
                "/api/v1/admin/blocklist": TransportResponse(
                    200, '{"id":"b1","type":"ip","value":"1.2.3.4","reason":"spam"}'
                )
            }
        )
        client = make_client(t)
        entry = client.block_ip("1.2.3.4", ENV_ID, "spam")
        assert entry.id == "b1"
        assert t.sent[-1].body == {
            "type": "ip",
            "value": "1.2.3.4",
            "environment_id": ENV_ID,
            "reason": "spam",
        }
        # No extra access-check request: the local cache answers.
        assert client.is_blocked("1.2.3.4") == (True, "spam")
        assert t.calls_to("/ip/check") == 0

    def test_block_user_populates_user_cache(self):
        client = make_client(
            InMemoryTransport(
                {"/api/v1/admin/blocklist": TransportResponse(200, '{"id":"b2","type":"user"}')}
            )
        )
        client.block_user("u1", ENV_ID)
        assert client.is_user_blocked("u1")[0] is True

    def test_unblock_clears_cache(self):
        t = InMemoryTransport()
        client = make_client(t)
        client.block_ip("1.2.3.4", ENV_ID)
        assert client.is_blocked("1.2.3.4")[0] is True
        client.unblock("b1")
        assert t.sent[-1].method == "DELETE"
        assert t.sent[-1].endpoint == "/api/v1/admin/blocklist/b1"
        # Cache was cleared, so the next check hits the stub (allow).
        assert client.is_blocked("1.2.3.4") == (False, "")

    def test_list_blocklist(self):
        t = InMemoryTransport(
            {
                "/api/v1/admin/blocklist": TransportResponse(
                    200, '[{"id":"b1","type":"ip","value":"1.2.3.4"}]'
                )
            }
        )
        client = make_client(t)
        entries = client.get_blocklist()
        assert len(entries) == 1 and entries[0].is_ip

    def test_list_non_list_response_is_empty(self):
        client = make_client(
            InMemoryTransport({"/api/v1/admin/blocklist": TransportResponse(200, "{}")})
        )
        assert client.get_blocklist() == []

    def test_block_propagates_api_error(self):
        client = make_client(
            InMemoryTransport({"/api/v1/admin/blocklist": TransportResponse(500, "boom")})
        )
        try:
            client.block_ip("1.2.3.4", ENV_ID)
        except ArgosAPIError as exc:
            assert exc.status_code == 500
        else:  # pragma: no cover
            raise AssertionError("expected ArgosAPIError")
