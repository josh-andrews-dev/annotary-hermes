"""Regression test for #73: GET /api/plugins/annotary/shell does not call ensure_running() and returns HTTP 501 when the server is stopped"""

import asyncio
import importlib.util

from conftest import ROOT
from annotary_hermes import server


def test_shell_route_starts_stopped_server(hermes):
    spec = importlib.util.spec_from_file_location("annotary_repro_shell", ROOT / "dashboard" / "plugin_api.py")
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    server.stop()
    res = asyncio.run(api.shell())
    assert "annotary-ready" in res["html"]
