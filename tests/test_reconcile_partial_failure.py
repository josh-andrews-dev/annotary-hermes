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


def test_reconcile_keeps_a_member_whose_token_could_not_be_written(hermes, monkeypatch):
    make_profile(hermes, "alpha")
    real_write = accounts._write_token
    failed_once = {"done": False}

    def flaky_write(pid, tok, root):
        if pid == "alpha" and not failed_once["done"]:
            failed_once["done"] = True
            raise OSError("disk full")
        return real_write(pid, tok, root)

    monkeypatch.setattr(accounts, "_write_token", flaky_write)
    with pytest.raises(OSError):
        accounts.reconcile()
    accounts.reconcile()
    assert accounts.handle_of("alpha") == "alpha" and accounts.token_for("alpha")
    assert "alpha-2" not in accounts._members(server.owner_token())


def test_reconcile_re_enables_a_returning_profile_whose_token_could_not_be_written(hermes, monkeypatch):
    import shutil
    accounts.reconcile()
    old_tok = accounts.token_for("bencha")
    shutil.rmtree(hermes / "profiles" / "bencha")
    accounts.reconcile()  # disabled; its old Token is revoked
    make_profile(hermes, "bencha")
    accounts._write_token("bencha", old_tok, None)  # the revoked Token comes back with the profile
    real_write = accounts._write_token
    failed_once = {"done": False}

    def flaky_write(pid, tok, root):
        if pid == "bencha" and not failed_once["done"]:
            failed_once["done"] = True
            raise OSError("disk full")
        return real_write(pid, tok, root)

    monkeypatch.setattr(accounts, "_write_token", flaky_write)
    with pytest.raises(OSError):
        accounts.reconcile()
    accounts.reconcile()
    assert accounts.token_for("bencha") != old_tok and not accounts.token_refused("bencha")
