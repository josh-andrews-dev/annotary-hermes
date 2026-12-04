"""Regression test for #77: bridge.request() crashes with unhandled ValueError/AttributeError on malformed headers instead of returning 400"""

from annotary_hermes import bridge


def test_bridge_request_rejects_malformed_headers_with_400(hermes):
    r1 = bridge.request({"method": "GET", "path": "/", "headers": {"Accept": "text/html\r\nX-Foo: bar"}})
    assert r1["status"] == 400
    r2 = bridge.request({"method": "GET", "path": "/", "headers": ["Accept"]})
    assert r2["status"] == 400


def test_bridge_request_rejects_bool_non_dict_and_non_latin1_headers(hermes):
    for headers in ({"Accept": True}, [], "", 0, False, {"Accept": "text/html; ☃"}, {"Accept": "a\x00b"}):
        assert bridge.request({"method": "GET", "path": "/", "headers": headers})["status"] == 400, headers


def test_bridge_request_forwards_legal_headers(hermes):
    for headers in (None, {}, {"X-Annotary-Part": 1}, {"Accept": "text/html;\tq=1, café"}, {"X-Other": True}):
        assert bridge.request({"method": "GET", "path": "/", "headers": headers})["status"] != 400, headers
