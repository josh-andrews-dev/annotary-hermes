"""Regression test for #71: annotary_share and annotary_push_version fail when message or filename starts with a hyphen"""

from annotary_hermes import accounts, tools


def test_leading_hyphen_message_and_filename(hermes, tmp_path):
    accounts.reconcile()
    c = tools.Caller("coder", cwd=str(tmp_path))
    shared = tools.share(c, markdown="# Plan\n\nBody.\n", name="HyphenMsg", message="- initial draft")
    assert shared["version"] == 1
    pushed = tools.push_version(c, doc=shared["id"], markdown="# Plan\n\nUpdated.\n", message="- fix typo")
    assert pushed["version"] == 2
    dash_file = tmp_path / "-draft.md"
    dash_file.write_text("# Draft\n\nHi.\n", encoding="utf-8")
    shared_file = tools.share(c, path="-draft.md")
    assert shared_file["version"] == 1


def test_leading_hyphen_display_names_reach_the_member(hermes):
    from conftest import make_profile

    from annotary_hermes import server
    home = make_profile(hermes, "dash", "display_name: -Dash Bot\n")
    accounts.reconcile()
    assert accounts._members(server.owner_token())["dash"]["name"] == "-Dash Bot"
    (home / "profile.yaml").write_text("display_name: -Renamed\n")
    accounts.reconcile()
    assert accounts._members(server.owner_token())["dash"]["name"] == "-Renamed"
