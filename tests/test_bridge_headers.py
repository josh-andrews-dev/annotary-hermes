"""Regression test for #77: bridge.request() crashes with unhandled ValueError/AttributeError on malformed headers instead of returning 400"""

from annotary_hermes import bridge


def test_bridge_request_rejects_malformed_headers_with_400(hermes):
    r1 = bridge.request({"method": "GET", "path": "/", "headers": {"Accept": "text/html\r\nX-Foo: bar"}})
    assert r1["status"] == 400
    r2 = bridge.request({"method": "GET", "path": "/", "headers": ["Accept"]})
    assert r2["status"] == 400
