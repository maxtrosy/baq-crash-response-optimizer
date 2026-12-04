"""Ingestion parser and deterministic idempotency tests."""

import httpx

from baq.ingest.socrata import fetch_pages, record_hash


def test_hash_is_order_independent() -> None:
    assert record_hash({"a": 1, "b": 2}) == record_hash({"b": 2, "a": 1})


def test_fetch_pages_uses_offset_and_stops() -> None:
    calls: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(dict(request.url.params))
        if request.url.params.get("$offset") == "0":
            return httpx.Response(200, json=[{"id": 1}, {"id": 2}])
        return httpx.Response(200, json=[])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        rows = fetch_pages(client, page_size=2)
    assert rows == [{"id": 1}, {"id": 2}]
    assert [call["$offset"] for call in calls] == ["0", "2"]

