"""Regression test for #70: annotary_push_version(markdown=...) overwrites the original .md file on disk even when the push is refused"""

from annotary_hermes import accounts, server, tools


def test_refused_push_version_must_not_clobber_source_file(hermes, tmp_path):
    accounts.reconcile()
    plan_v1 = (
        "# Host plan\n\n"
        "| Decision | Options | Recommended | Decided |\n"
        "|---|---|---|---|\n"
        "| D1 | A, B | A | |\n"
    )
    src = tmp_path / "plan.md"
    src.write_text(plan_v1, encoding="utf-8")
    doc_id = tools.share(tools.Caller("coder", cwd=str(tmp_path)), path="plan.md")["id"]
    r = server.run_cli(server.owner_token(), ["answer", doc_id, "D1", "B"])
    assert r.returncode == 0, r.stderr

    rejected_draft = plan_v1 + "\nUpdated draft that forgot the Decided cell.\n"
    out = tools.push_version(tools.Caller("coder"), doc=doc_id, markdown=rejected_draft, review_over=True)
    assert out.get("refused") is True and "rows" in out
    assert src.read_text(encoding="utf-8") == plan_v1
