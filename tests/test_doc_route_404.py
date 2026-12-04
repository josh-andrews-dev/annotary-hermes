"""Regression test for #74: GET /api/plugins/annotary/doc raises unhandled ServerError (HTTP 500) instead of HTTP 404 for a missing Document"""

import asyncio
import importlib.util

import pytest
from conftest import ROOT
from fastapi import HTTPException


def test_doc_route_returns_http_404_not_unhandled_server_error(hermes):
    spec = importlib.util.spec_from_file_location("annotary_repro_doc", ROOT / "dashboard" / "plugin_api.py")
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(api.doc("aaaaaaaa"))
    assert exc.value.status_code == 404


def test_doc_route_returns_http_502_when_the_server_is_unreachable(hermes, monkeypatch):
    spec = importlib.util.spec_from_file_location("annotary_repro_doc_502", ROOT / "dashboard" / "plugin_api.py")
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    monkeypatch.setattr(api, "_owner", lambda: "token")
    monkeypatch.setenv("ANNOTARY_HERMES_PORT", "1")
    for call in (lambda: api.doc("aaaaaaaa"), api.docs):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(call())
        assert exc.value.status_code == 502
