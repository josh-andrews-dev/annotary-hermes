"""Regression test for #72: tools._check_doc rejects valid Document Names containing punctuation or non-ASCII characters"""

from annotary_hermes import accounts, tools


def test_check_doc_accepts_document_names_created_by_share(hermes):
    accounts.reconcile()
    c = tools.Caller("coder")
    for name in ("Q4 Plan: Migration (v1)", "Café Menu"):
        shared = tools.share(c, markdown=f"# {name}\n\nBody.\n", name=name)
        rd = tools.read(c, doc=shared["name"])
        assert rd["doc"] == shared["id"]


def test_check_doc_still_refuses_what_is_not_a_name():
    import pytest
    for bad in ("", "  ", "-rf", "a\nb", "a\x00b", "x" * 201):
        with pytest.raises(tools.ToolError):
            tools._check_doc(bad)
