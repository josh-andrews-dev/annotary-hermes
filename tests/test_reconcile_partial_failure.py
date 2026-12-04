"""Regression test for #76: accounts.reconcile() orphans Members and creates duplicate @handle-2 accounts if a later profile fails mid-pass"""

import pytest
from conftest import make_profile

from annotary_hermes import accounts, server


def test_reconcile_partial_failure_must_not_orphan_members(hermes, monkeypatch):
    make_profile(hermes, "alpha")
    make_profile(hermes, "zeta")
    real_add = accounts._add_member
    failed_once = {"done": False}

    def flaky_add(owner_tok, handle, name, root):
        if handle == "zeta" and not failed_once["done"]:
            failed_once["done"] = True
            raise server.ServerError("transient failure on zeta")
        return real_add(owner_tok, handle, name, root)

    monkeypatch.setattr(accounts, "_add_member", flaky_add)
    with pytest.raises(server.ServerError):
        accounts.reconcile()
    accounts.reconcile()
    assert accounts.handle_of("alpha") == "alpha"
    remote = accounts._members(server.owner_token())
    assert "alpha-2" not in remote
