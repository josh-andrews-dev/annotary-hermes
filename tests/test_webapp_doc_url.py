"""Regression test for #75: webapp.doc_url() and tools.links() return a Webapp link even when webapp.enabled is false or host/port is rejected"""

import sys
import types

from annotary_hermes import tools, webapp


def test_doc_url_respects_disabled_and_rejected_webapp(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    for conf in (
        {"enabled": False, "public_url": "https://agent.example.test"},
        {"enabled": True, "port": 0, "public_url": "https://agent.example.test"},
        {"enabled": True, "host": "192.0.2.10", "public_url": "https://agent.example.test"},
    ):
        mod = types.ModuleType("hermes_cli.config")
        mod.load_config_readonly = lambda _c=conf: {"webapp": _c}
        monkeypatch.setitem(sys.modules, "hermes_cli", types.ModuleType("hermes_cli"))
        monkeypatch.setitem(sys.modules, "hermes_cli.config", mod)
        assert webapp.doc_url("nveriy5x") is None, conf
        assert "webapp" not in tools.links("nveriy5x"), conf
