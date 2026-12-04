"""The agent tools, independent of Hermes: each takes the calling profile and session.

They run the bundled CLI (argv only, no shell, the profile's Token in the environment), so
Assets and Sidecars behave as in Annotary. Every result is a JSON-ready dict.
"""

from __future__ import annotations

import base64
import functools
import json
import logging
import re
import secrets
import shutil
import stat
import tempfile
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

from . import accounts, docs, enablement, paths, rules, server, state, webapp

log = logging.getLogger("annotary_hermes")
CARD = '::annotary{{doc="{doc}"}}'
#: A Document id or any Name annotary_share can make (punctuation and non-ASCII letters too).
DOC_RE = re.compile(r"^[^\x00-\x1f\x7f]{1,200}$")
READ_MAX_CHARS = 200_000  # what one tool result may hand the model
#: Labels of a Question asked with annotary_comment (annotary's `thread new --ask`: 2 to 6).
ASK_MIN, ASK_MAX, ASK_LABEL_MAX = 2, 6, 80
#: Drawings saved for annotary_markup: the newest MARKUP_KEEP files, none older than MARKUP_TTL.
MARKUP_KEEP, MARKUP_TTL = 40, 7 * 86400
#: Images one annotary_markup result hands the model; every saved path is still named.
MARKUP_IMAGES_MAX = 4
#: Bytes of PNG one result inlines, per image and in all (docs/decisions.md); a larger one is named only.
MARKUP_IMAGE_BYTES, MARKUP_TOTAL_BYTES = 1 << 20, 2 << 20
MARKUP_NAME_RE = re.compile(r"t\d+(?:\.\d+)?\.png")
DOC_ID_RE = re.compile(r"[a-z0-9]{1,16}")
FILLED_RE = re.compile(r"^(\d+) answers? written into the decisions table", re.M)
#: How annotary (v0.8.0) starts each warning about the decisions table, a second one included.
TABLE_WARNING = ("decisions table", "a second decisions table")
TABLE_FIX = ("Annotary skipped or questioned these decisions table rows, so the person cannot answer them. "
             "Each cell holds keys only: Decision a bare key (D1), Options the option ids (A, B), e.g. "
             "`| D1 | A, B | |`; put the wording in the text (`D1. Where it runs`, `A. The existing box`). "
             "Fix the table and push it again with annotary_push_version.")


@dataclass
class Caller:
    profile: str
    session_key: str = ""
    surface: str = ""
    cwd: str = ""
    injection_allowed: bool = False
    host: str = docs.GATEWAY  # the Hermes process this call runs in (docs.GATEWAY or docs.DESKTOP)


class ToolError(Exception):
    pass


def _prepare(c: Caller, root: Path | None = None) -> str:
    """Server up, Members current, this profile's Token. Also notes the calling session."""
    server.ensure_running(root)
    try:
        accounts.reconcile_if_due(root)
    except server.ServerError:
        pass
    tok = accounts.token_for(c.profile, root)
    if not tok:
        accounts.reconcile(root)
        tok = accounts.token_for(c.profile, root)
    if not tok:
        raise ToolError(f"profile {c.profile} has no Annotary Member; run `hermes annotary doctor`")
    docs.note_session(c.profile, c.session_key, c.surface, c.host, root)
    return tok


def _cli_json(tok: str, args: list[str], root: Path | None, **kw):
    cut = args.index("--") if "--" in args else len(args)  # options go before `--`, values after it
    r = server.run_cli(tok, [*args[:cut], "--json", *args[cut:]], root=root, **kw)
    if r.returncode != 0:
        raise ToolError((r.stderr.strip() or r.stdout.strip())[-600:] or f"annotary {args[0]} failed ({r.returncode})")
    out = r.stdout.strip()
    try:
        return json.loads(out) if out else {}
    except ValueError:
        return [json.loads(line) for line in out.splitlines() if line.strip()]


def _table_warnings(pushed: dict) -> dict:
    """The push's warnings about its decisions table (`push --json` `warnings[]`), for the model to fix."""
    warns = [w for w in pushed.get("warnings") or [] if isinstance(w, str) and w.startswith(TABLE_WARNING)]
    return {"table_warnings": warns, "table_fix": TABLE_FIX} if warns else {}


def _check_doc(doc: str) -> str:
    doc = (doc or "").strip()
    if not doc or not DOC_RE.match(doc) or doc.startswith("-"):
        raise ToolError("doc must be a Document id or Name")
    return doc


def _pending(c: Caller, root: Path | None) -> list[dict]:
    """Wake-ups this profile missed while waking was off: shown once, then cleared."""
    def work(st: dict) -> list:
        return st["pending"].pop(c.profile, [])
    return [{**w, "by": server.person_handle(w.get("by") or "", root)} if isinstance(w, dict) else w
            for w in state.update(work, root)]


def _with_pending(fn):
    """Every tool's answer carries the wake-ups this profile missed while waking was off, once."""
    @functools.wraps(fn)
    def run(c: Caller, *args, root: Path | None = None, **kwargs):
        out = fn(c, *args, root=root, **kwargs)
        pend = _pending(c, root)
        if pend and isinstance(out, dict) and out.get("_multimodal") is True:  # Hermes reads only its parts
            note = "missed_wakeups: " + json.dumps(pend, default=str)
            out["content"].append({"type": "text", "text": note})
            out["text_summary"] += "\n" + note
        elif pend and isinstance(out, dict):
            out["missed_wakeups"] = pend
        return out
    return run


PAGE_OFF = ("If the person says the card shows as plain text, or the link opens Hermes's home page "
            "instead of the Document, the Annotary page is off in that browser (Hermes starts it off in "
            "each new browser): tell them to turn on the Desktop switch on Annotary's card in Capabilities → Plugins.")


def links(doc: str) -> dict:
    """`webapp` is the full web address (it survives Hermes's sign-in), present only when
    `webapp.public_url` is set: never a bare route, which agents completed with a wrong origin."""
    q = urllib.parse.urlencode({"doc": doc})
    out = {"desktop": f"hermes://open/annotary?{q}"}
    url = webapp.doc_url(doc)
    if url:
        out["webapp"] = url
    return out


def _present(c: Caller, doc_id: str) -> dict:
    lk = links(doc_id)
    web = ("give links.webapp exactly as it is" if "webapp" in lk else
           "there is no web link, because webapp.public_url is not set; say so")
    out = {"links": lk}
    # Native Desktop and the Webapp both report the surface "desktop"; both draw the card.
    if c.surface == "desktop":
        out["card"] = CARD.format(doc=doc_id)
        out["show_card"] = ("Put the card line on a paragraph of its own in your reply; Hermes draws it, and its "
                            f"Open button shows the Document. If the person asks for a link, {web}; never build "
                            f"a link yourself. {PAGE_OFF}")
    else:
        out["show_link"] = (f"For a browser or a phone, {web}; never build a link yourself. links.desktop "
                            f"opens the Hermes Desktop app. {PAGE_OFF}")
    return out


#: First-share setup: what the person does once so Annotary works for them (see _setup_steps).
PAGE_SETUP = ("Annotary's page has not been switched on anywhere yet, so the card shows as plain text and "
              "the Document cannot open. In the Webapp: open Capabilities → Plugins and turn on the Desktop "
              "switch on Annotary's card (once in each new browser; Hermes Desktop turns it on by itself). Then reload.")
NAME_SETUP = ("Annotary shows the person as @{handle} until they give a name. Ask what name it should show "
              "for them, then call annotary_set_name with it. If they would rather not, leave it.")
WAKE_SETUP = ("Send back, Approve and @mentions on a Document wake this chat only once the person allows it; "
              "until then they show as notifications, and you see them on your next Annotary tool call. Ask "
              "whether they want that. If yes: `hermes annotary wake on` in a terminal (run it, or ask them to).")
PROFILES_SETUP = ("Annotary is not installed, or is a different copy than the default profile's, in "
                  "profile(s) {profiles}: those Bots cannot edit or be woken. Fix: in Capabilities → Plugins, Install here (or update) Annotary for "
                  "each, then restart the gateway (the status menu at the bottom left → Restart gateway); or in a "
                  "terminal outside this "
                  "chat, `hermes annotary enable --all`.")


def _setup_steps(c: Caller, root: Path | None) -> list[str]:
    """Setup the person still needs, said on a share. The page step until any browser or Desktop
    has loaded the page; the others once per profile, so a "no" is not asked again."""
    behind = [pid for pid, m in state.load(root)["members"].items()
              if not m.get("disabled") and enablement.plugin_state(pid, root) in (enablement.OFF, enablement.COPY)]

    def once(st: dict, key: str) -> bool:
        asked = st.setdefault(key, {})
        if asked.get(c.profile):
            return False
        asked[c.profile] = True
        return True

    def work(st: dict) -> list[str]:
        steps = [] if st.get("page_seen_at") else [PAGE_SETUP]
        if not server.owner_named(root) and once(st, "name_asked"):
            steps.append(NAME_SETUP.format(handle=server.owner_handle(root)))
        # Its own key: "hinted" is an earlier build's one-time hint, which upgraded installs already have.
        if not c.injection_allowed and once(st, "wake_asked"):
            steps.append(WAKE_SETUP)
        told = st.setdefault("profiles_told", {}).setdefault(c.profile, [])
        new = sorted(set(behind) - set(told))  # per reported profile: one cloned later is told too
        if new:
            told.extend(new)
            steps.append(PROFILES_SETUP.format(profiles=", ".join(new)))
        return steps
    return state.update(work, root)


def record_page_seen(root: Path | None = None) -> None:
    """The page registered somewhere (Desktop, or a browser where it is switched on)."""
    def work(st: dict) -> None:
        st["page_seen_at"] = time.time()
    state.update(work, root)


def _stem(name: str) -> str:
    """A file stem for *name*. Annotary names a new Document after its file's stem, verbatim, so
    only what a file name cannot hold is replaced."""
    stem = re.sub(r"[/\\\x00-\x1f\x7f]+", "-", " ".join((name or "").split())).strip(" .-")[:80].strip(" .-")
    return stem or "document"


def _write(p: Path, markdown: str) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(markdown if markdown.endswith("\n") else markdown + "\n", encoding="utf-8")
    return p


def _doc_share_file(c: Caller, doc_id: str, name: str, root: Path | None) -> Path:
    """A Document's own Markdown file: ``shares/<doc id>/<name>.md``, so its Sidecar binds only it."""
    return paths.shares_dir(c.profile, root) / doc_id / f"{_stem(name)}.md"


def _sidecar_doc(file: Path) -> str | None:
    """The Document a file's Sidecar (``<name>.annotary`` beside it) binds it to, if any."""
    try:
        return str(json.loads(file.with_suffix(".annotary").read_text(encoding="utf-8")).get("id") or "") or None
    except (OSError, ValueError, AttributeError):
        return None


def _resolve_path(c: Caller, path: str) -> Path:
    p = Path(path).expanduser()
    if not p.is_absolute():
        p = Path(c.cwd or ".") / p
    p = p.resolve()
    if p.suffix.lower() not in (".md", ".markdown"):
        raise ToolError("path must be a Markdown file (.md)")
    if not p.is_file():
        raise ToolError(f"no file at {p}")
    return p


@_with_pending
def share(c: Caller, *, path: str = "", markdown: str = "", name: str = "", message: str = "",
          root: Path | None = None) -> dict:
    tok = _prepare(c, root)
    if bool(path) == bool(markdown):
        raise ToolError("give exactly one of path or markdown")
    staging = None
    if markdown:
        # A fresh folder per share: a Sidecar from an earlier share must never bind this one.
        title = name or (markdown.lstrip("# ").splitlines() or ["document"])[0]
        staging = paths.shares_dir(c.profile, root) / f".new-{secrets.token_hex(6)}"
        file = _write(staging / f"{_stem(title)}.md", markdown)
    else:
        file = _resolve_path(c, path)
        bound = _sidecar_doc(file)
        if bound:
            # The file already belongs to a Document: this is a new Version of it, under the same
            # rules as annotary_push_version (editor only, never mid-review), and its editor stays.
            out = push_version.__wrapped__(c, doc=bound, path=str(file), message=message, root=root)
            if not out.get("refused"):
                out["note"] = f"{file.name} is already the Document {bound}: this pushed a new Version of it."
            return out
    try:
        pushed = _cli_json(tok, ["push", f"--message={message or 'shared from Hermes'}", "--", file.name], root, cwd=file.parent)
    except ToolError:
        if staging:
            shutil.rmtree(staging, ignore_errors=True)
        raise
    doc_id = pushed["id"]
    if staging:
        final = paths.shares_dir(c.profile, root) / doc_id
        if final.exists():
            shutil.rmtree(final)
        staging.rename(final)
        file = final / file.name
    docs.record_share(doc_id, name=pushed.get("name", ""), profile=c.profile, session_key=c.session_key,
                      surface=c.surface, path=str(file), host=c.host, root=root)
    table = _table_warnings(pushed)
    wait = "Wait for the person's review. Do not push again until they Send back or Approve."
    out = {"id": doc_id, "name": pushed.get("name"), "version": pushed.get("version"),
           "editor": f"@{accounts.handle_of(c.profile, root)}", **_present(c, doc_id), **table,
           "next": ("First fix the decisions table and push it once with annotary_push_version (table_fix). "
                    "Then wait for the person's review: no other push until they Send back or Approve.")
           if table else wait}
    try:
        steps = _setup_steps(c, root)
    except Exception as e:  # noqa: BLE001 — the share happened; a retry would make a duplicate Document
        log.warning("annotary: setup steps failed: %s", e)
        steps = []
    if steps:
        out["setup_first"] = steps
        out["setup_how"] = ("Start your reply with these setup steps for the person, in plain words, before "
                            "the card. Annotary works for them once they are done.")
    return out


@_with_pending
def threads(c: Caller, *, doc: str, open_only: bool = True, root: Path | None = None) -> dict:
    tok = _prepare(c, root)
    head = docs.resolve_id(_check_doc(doc), tok, root)
    has_table = bool(head.pop("questions", None))  # the line below says it shorter
    rows = docs.read_threads(tok, head["id"], open_only=open_only)
    line = docs.questions_line(tok, head["id"], root) if has_table or any("question" in t for t in rows) else ""
    docs.add_answers(rows, docs.parse_answers(line))
    entry = docs.info(head["id"], root) or {}
    editor = entry.get("editor")
    out = {"doc": head, "editor": f"@{accounts.handle_of(editor, root)}" if editor else None,
           "you_are_editor": editor == c.profile, "threads": rows}
    if line:
        out["questions"] = f"{line} {docs.QUESTIONS_LEGEND}"
    if any(t.get("markup") or any(r.get("markup") for r in t["replies"]) for t in rows):
        out["markup"] = "A Thread or reply with markup: true holds a drawing: see it with annotary_markup."
    return out


def _head_text(tok: str, doc: str, root: Path | None, *, as_pushed: bool = True) -> tuple[dict, str, int]:
    """The head Version's header, its Markdown and how many Answers `pull` wrote into its
    decisions table: none *as_pushed* (the Version's bytes, which anchors count in), else the
    text `pull` hands back, the head's Answers in the `Decided` cells."""
    head = docs.resolve_id(doc, tok, root)
    with tempfile.TemporaryDirectory() as out:
        r = server.run_cli(tok, ["pull", head["id"], "--version", str(head["version"]), "--out", out,
                                 *(["--as-pushed"] if as_pushed else [])], root=root)
        if r.returncode != 0:
            raise ToolError(r.stderr.strip()[-600:] or f"could not read {doc}")
        filled = FILLED_RE.search(r.stderr or "")
        return head, next(Path(out).glob("*.md")).read_bytes().decode("utf-8"), int(filled.group(1)) if filled else 0


def _quoted_passage(text: str, quote: str) -> str:
    """What *quote* points at: newlines around it are never part of it, indentation is, and other
    padding goes only when the quote is not in the text with it."""
    exact = quote.strip("\r\n")
    return exact if exact in text else quote.strip()


def _find_quote(text: str, quote: str) -> tuple[str, str]:
    """The ``L:C-L:C`` anchor of *quote* in *text* (lines from 1, columns from 0 in code points,
    half-open), and "", or "" and why it cannot be anchored."""
    hits, at = [], text.find(quote)
    while at >= 0:
        hits.append(at)
        at = text.find(quote, at + 1)
    if len(hits) > 1:
        return "", (f"That quote appears {len(hits)} times in this Version. Quote a longer passage, "
                    "so it matches exactly one place.")
    if not hits:
        same_words = " ".join(quote.split()).lower() in " ".join(text.split()).lower()
        return "", (("The words are there, but with different spacing or capitals. " if same_words else
                     "That quote is not in this Version. ")
                    + "Copy the passage exactly from annotary_read's text, Markdown included.")

    def where(i: int) -> str:
        return f"{text.count(chr(10), 0, i) + 1}:{i - (text.rfind(chr(10), 0, i) + 1)}"

    return f"{where(hits[0])}-{where(hits[0] + len(quote))}", ""


@_with_pending
def read(c: Caller, *, doc: str, root: Path | None = None) -> dict:
    tok = _prepare(c, root)
    head, text, filled = _head_text(tok, _check_doc(doc), root, as_pushed=False)
    editor = (docs.info(head["id"], root) or {}).get("editor")
    out = {"doc": head["id"], "name": head.get("name"), "version": head["version"],
           "editor": f"@{accounts.handle_of(editor, root)}" if editor else None,
           "you_are_editor": editor == c.profile, "text": text[:READ_MAX_CHARS],
           **({"truncated": True} if len(text) > READ_MAX_CHARS else {})}
    if filled:
        out["answers_filled"] = filled
        out["answers_note"] = (f"{filled} answer(s) the person gave in Annotary are written into the Decided cells "
                               "of this text. Keep them when you push (start from this text): a push that drops "
                               "one is refused.")
    return out


@_with_pending
def comment(c: Caller, *, doc: str, quote: str, body: str, version: int = 0, options: list | None = None,
            root: Path | None = None) -> dict:
    tok = _prepare(c, root)
    doc = _check_doc(doc)
    quote = quote or ""
    if not quote.strip():
        raise ToolError("quote is empty: give the exact passage this comment is about")
    if not (body or "").strip():
        raise ToolError("body is empty")
    asks = _ask_labels(options)
    head, text, _ = _head_text(tok, doc, root)
    doc_id, head_version = head["id"], head["version"]

    def refused(reason: str) -> dict:
        return {"refused": True, "reason": reason, "doc": doc_id, "version": head_version}

    moved = "Read it again with annotary_read, then comment on what it says now."
    if version and int(version) != head_version:
        return refused(f"You read Version {version}, but this Document is now at Version {head_version}. {moved}")
    passage = _quoted_passage(text, quote)
    anchor, why = _find_quote(text, passage)
    if not anchor:
        if passage not in text and _in_filled_text(tok, doc_id, quote, root):
            why = ("That quote includes an Answer filled into a Decided cell, which is not in the pushed Version "
                   "yet. Quote the Decision or Options cells, or the decision's prose, instead.")
        return refused(why)
    ask = [a for label in asks for a in ("--ask", label)]
    r = server.run_cli(tok, ["thread", "new", doc_id, anchor, "-m", "-", "--version", str(head_version), *ask,
                             "--json"], root=root, stdin=body)
    if r.returncode == 5:  # the CLI's own refusal: head moved after the text above was read
        return refused(f"This Document changed while you were commenting. {moved}")
    if r.returncode != 0:
        raise ToolError(r.stderr.strip()[-600:] or f"annotary thread new failed ({r.returncode})")
    out = {**json.loads(r.stdout), "doc": doc_id, "version": head_version}
    if asks:
        out["asked"] = (f"A Question with {len(asks)} options: the person answers with a tap. An answer wakes "
                        "nobody; annotary_threads shows it (question, answer).")
    return out


def _in_filled_text(tok: str, doc_id: str, quote: str, root: Path | None) -> bool:
    """Whether *quote* is in the head as annotary_read shows it, the Answers in its Decided cells."""
    _, filled_text, filled = _head_text(tok, doc_id, root, as_pushed=False)
    return bool(filled) and _quoted_passage(filled_text, quote) in filled_text


def _ask_labels(options) -> list[str]:
    """annotary_comment's options: 2 to 6 short, distinct labels, or none."""
    if not options:
        return []
    if not isinstance(options, list) or not all(isinstance(o, str) for o in options):
        raise ToolError("options must be a list of short labels")
    labels = [" ".join(o.split()) for o in options]
    if not ASK_MIN <= len(labels) <= ASK_MAX:
        raise ToolError(f"options takes {ASK_MIN} to {ASK_MAX} labels, not {len(labels)}")
    if any(not lb or len(lb) > ASK_LABEL_MAX or lb.startswith("-") for lb in labels):
        raise ToolError(f"each option is a short label (1 to {ASK_LABEL_MAX} characters, not starting with -)")
    if len({lb.lower() for lb in labels}) != len(labels):
        raise ToolError("the options must differ")
    return labels


@_with_pending
def reply(c: Caller, *, doc: str, thread: str, text: str, resolve: bool = False,
          root: Path | None = None) -> dict:
    tok = _prepare(c, root)
    doc = _check_doc(doc)
    if not re.fullmatch(r"t\d+", thread or ""):
        raise ToolError("thread must be a Thread id like t3")
    if not (text or "").strip():
        raise ToolError("text is empty")
    args = ["thread", "reply", doc, thread, "-m", "-", *(["--resolve"] if resolve else [])]
    return _cli_json(tok, args, root, stdin=text)


@_with_pending
def push_version(c: Caller, *, doc: str, path: str = "", markdown: str = "", message: str = "",
                 review_over: bool = False, root: Path | None = None) -> dict:
    tok = _prepare(c, root)
    doc = _check_doc(doc)
    head = docs.resolve_id(doc, tok, root)
    doc_id = head["id"]
    entry = docs.info(doc_id, root)
    if entry is None:  # shared outside this plugin: the first agent to push becomes its editor
        entry = docs.set_editor(doc_id, c.profile, session_key=c.session_key, host=c.host, root=root)
    editor = entry.get("editor")
    refusal = rules.push_refusal(
        profile=c.profile, editor=editor, editor_handle=accounts.handle_of(editor, root) if editor else None,
        review_is_open=docs.review_is_open(doc_id, root), review_over=review_over)
    if refusal:
        return {"refused": True, "reason": refusal, "doc": doc_id}
    if bool(path) == bool(markdown):
        if not path and not markdown and entry.get("path"):
            raise ToolError("give path or markdown: the new content of the Document")
        raise ToolError("give exactly one of path or markdown")
    if markdown:
        known = Path(entry["path"]) if entry.get("path") else None
        if not known or _sidecar_doc(known) not in (None, doc_id):
            known = _doc_share_file(c, doc_id, head.get("name") or doc_id, root)
        before = known.read_bytes() if known.is_file() else None
        file = _write(known, markdown)
    else:
        file = _resolve_path(c, path)
    pushed_ok = False
    try:
        r = server.run_cli(tok, ["push", "--doc", doc_id, f"--message={message or 'update'}", "--json", "--", file.name],
                           root=root, cwd=file.parent)
        missing = _answers_missing(r)
        if missing is not None:
            return {"refused": True, "doc": doc_id, "rows": missing, "reason": (
                "The person answered Questions in Annotary, and this content drops their answers from the "
                "decisions table. Put each row of `rows` in (text is the row as it must read; row is its line), "
                "or start from annotary_read's text, which has them, then push again.")}
        if r.returncode != 0:
            raise ToolError((r.stderr.strip() or r.stdout.strip())[-600:] or f"annotary push failed ({r.returncode})")
        pushed_ok = True
    finally:
        if markdown and not pushed_ok:  # the file may be the person's own: a failed push leaves it as it was
            if before is None:
                file.unlink(missing_ok=True)
            else:
                file.write_bytes(before)
    pushed = json.loads(r.stdout)
    if c.session_key:
        def work(st: dict) -> None:
            st["docs"].setdefault(doc_id, {}).update(session_key=c.session_key, **docs.where(c.host))
            st["docs"][doc_id]["path"] = str(file)
        state.update(work, root)
    table = _table_warnings(pushed)
    rest = [w for w in pushed.pop("warnings", None) or [] if w not in table.get("table_warnings", ())]
    return {**pushed, **({"warnings": rest} if rest else {}), **_present(c, doc_id), **table,
            "next": _answer_next(pushed.get("version"))}


def _answers_missing(r) -> list[dict] | None:
    """The rows a refused push must put back (annotary's 409 `answers_missing`), else None."""
    if r.returncode != 5:
        return None
    for line in reversed((r.stderr or "").strip().splitlines()):
        try:
            err = json.loads(line)
        except ValueError:
            continue
        if isinstance(err, dict) and err.get("error") == "answers_missing":
            return [{k: m.get(k) for k in ("key", "row", "text")} for m in err.get("missing") or []]
        return None
    return None


def _answer_next(version) -> str:
    v = f"v{version}" if version else "this Version"
    return (f"Now answer each Thread you acted on with annotary_reply, briefly: what changed in {v} "
            f"(\"Done in {v}: …\"), or why not. A question gets an answer, an unclear comment a question "
            "back. resolve=true only on a Thread you fully addressed.")


@_with_pending
def handoff(c: Caller, *, doc: str, to: str, root: Path | None = None) -> dict:
    tok = _prepare(c, root)
    doc_id = docs.resolve_id(_check_doc(doc), tok, root)["id"]
    target = (to or "").lstrip("@").strip()
    active = accounts.active_handles(root)
    pid = active.get(target) or (target if target in active.values() else None)
    if not pid:
        raise ToolError(f"@{target} is not an active Bot of this Hermes install")
    if not enablement.has_annotary(enablement.plugin_state(pid, root)):
        raise ToolError(f"@{target} has no Annotary tools: Annotary is off in that profile, so it could "
                        f"not edit. The person can turn it on with `{enablement.turn_on(pid)}`.")
    entry = docs.info(doc_id, root) or {}
    if entry.get("editor") and entry["editor"] != c.profile:
        raise ToolError(f"only the editor (@{accounts.handle_of(entry['editor'], root)}) can hand off this Document")
    docs.set_editor(doc_id, pid, root=root)
    return {"doc": doc_id, "editor": f"@{accounts.handle_of(pid, root)}"}


@_with_pending
def act(c: Caller, *, doc: str, action: str, root: Path | None = None) -> dict:
    tok = _prepare(c, root)
    doc = _check_doc(doc)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", action or ""):
        raise ToolError("action must be an Action id such as approve or send-back")
    if action in rules.REVIEW_ACTIONS:
        doc_id = docs.resolve_id(doc, tok, root)["id"]  # doc may be a Name; the record is by id
        refusal = rules.review_refusal(profile=c.profile, editor=(docs.info(doc_id, root) or {}).get("editor"))
        if refusal:
            return {"refused": True, "reason": refusal, "doc": doc_id}
    return _cli_json(tok, ["act", doc, action], root)


@_with_pending
def list_docs(c: Caller, *, root: Path | None = None) -> dict:
    tok = _prepare(c, root)
    rows = _cli_json(tok, ["list"], root)
    st = state.load(root)
    for row in rows if isinstance(rows, list) else []:
        editor = st["docs"].get(row.get("id"), {}).get("editor")
        if editor:
            row["editor"] = "@" + st["members"].get(editor, {}).get("handle", editor)
            row["you_are_editor"] = editor == c.profile
    me = accounts.person(root)
    return {"you": f"@{accounts.handle_of(c.profile, root)}",
            "person": {"handle": f"@{me['handle']}", "name": me["name"], "named": me["named"]},
            "documents": rows}


@_with_pending
def set_name(c: Caller, *, name: str, root: Path | None = None) -> dict:
    """The person's name, as they gave it in chat."""
    _prepare(c, root)
    try:
        out = accounts.name_person(name, root)
    except ValueError as e:
        raise ToolError(str(e)) from None
    said = f"The person is now @{out['handle']}, shown as {out['name']}."
    if out.get("changed_handle"):
        said += f" Their placeholder @{out['was']} is retired: @mention them as @{out['handle']}."
    elif not server.slug(out["name"]):
        said += " Their handle stays, because a handle is made from Latin letters and digits."
    return {**{k: out[k] for k in ("handle", "name")}, "said": said}


def _entries(folder: Path) -> list[Path]:
    try:
        return list(folder.iterdir())
    except (FileNotFoundError, NotADirectoryError):
        return []


def _markup_dirs(folder: Path) -> list[Path]:
    """The Markup folder's doc-id folders: real directories only, never a symlink."""
    return [d for d in _entries(folder) if DOC_ID_RE.fullmatch(d.name) and not d.is_symlink() and d.is_dir()]


def _prune(folder: Path, now: float, keep: frozenset = frozenset()) -> None:
    """Keep the Markup folder bounded: the newest MARKUP_KEEP drawings, none older than MARKUP_TTL.
    *keep* (``(doc_id, name)`` pairs, this call's drawings) is never removed and counts first."""
    found = []
    for d in _markup_dirs(folder):
        for p in _entries(d):
            if not MARKUP_NAME_RE.fullmatch(p.name) or (d.name, p.name) in keep:
                continue
            try:
                st = p.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISREG(st.st_mode):
                found.append((st.st_mtime, p))
    found.sort(key=lambda f: f[0], reverse=True)
    for i, (mtime, p) in enumerate(found, start=len(keep)):
        if i >= MARKUP_KEEP or now - mtime > MARKUP_TTL:
            p.unlink(missing_ok=True)
    for d in _markup_dirs(folder):
        try:
            d.rmdir()
        except OSError:  # not empty, or gone already
            pass


def _saved_drawing(out_dir: Path, path) -> Path:
    """The file `thread show --markup` says it wrote: a regular file named like t3.png or t3.1.png
    directly in *out_dir*, never a symlink."""
    p = Path(str(path))
    if (not MARKUP_NAME_RE.fullmatch(p.name) or p.is_symlink() or not p.is_file()
            or p.resolve().parent != out_dir.resolve()):
        raise ToolError(f"annotary gave an unexpected drawing path: {p.name}")
    return p


@_with_pending
def markup(c: Caller, *, doc: str, thread: str, root: Path | None = None) -> dict:
    """A Thread's drawings, as Hermes's multimodal tool result: the images, and the text they cover.

    The images are saved under the profile's own plugin folder, so a model that cannot take images
    in a tool result can still open them (``text_summary`` names each path)."""
    tok = _prepare(c, root)
    doc = _check_doc(doc)
    if not re.fullmatch(r"t\d+", thread or ""):
        raise ToolError("thread must be a Thread id like t3")
    doc_id = str(docs.resolve_id(doc, tok, root)["id"])
    if not DOC_ID_RE.fullmatch(doc_id):
        raise ToolError(f"annotary gave an unexpected Document id: {doc_id[:40]!r}")
    folder = paths.markup_dir(c.profile, root)
    out_dir = folder / doc_id
    if out_dir.is_symlink():
        raise ToolError(f"{out_dir} is a symlink: remove it, then ask again")
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = _cli_json(tok, ["thread", "show", doc_id, thread, "--markup", str(out_dir)], root)
    t = rows[0] if isinstance(rows, list) and rows else rows
    comments = [t, *[r for r in t.get("replies") or [] if not r.get("deleted")]]
    drawn = [(cm, _saved_drawing(out_dir, cm["markup"]["path"])) for cm in comments
             if (cm.get("markup") or {}).get("path")]
    if not drawn:
        _prune(folder, time.time())
        return {"doc": doc_id, "thread": thread, "markup": None, "note": f"{thread} holds no drawing."}
    tried = [p for _, p in drawn[-MARKUP_IMAGES_MAX:]]
    shown, budget = set(), MARKUP_TOTAL_BYTES
    for p in tried:
        size = p.lstat().st_size
        if size <= min(MARKUP_IMAGE_BYTES, budget):
            shown.add(p)
            budget -= size
    orig = ((t.get("anchor") or {}).get("original") or {})
    where = f'the source text "{orig["exact"]}"' if orig.get("exact") else "the whole Document"
    lines = [f"Drawings on {thread} of {doc_id}, over {where} (the drawing is on that text, as the person saw it):"]
    images = []
    for cm, p in drawn:
        m = cm["markup"]
        body = " ".join(str(cm.get("body") or "").split())
        big = p in tried and p not in shown
        lines.append(f"- {cm['id']} by @{server.person_handle(cm.get('author') or '')}: {m.get('width')}x{m.get('height')} "
                     f"px image saved at {p}" + (f'; its note: "{body}"' if body else "")
                     + ("; too large to show here: open it with vision_analyze" if big else ""))
        if p in shown:
            images.append({"type": "image_url", "image_url": {
                "url": "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")}})
    _prune(folder, time.time(), frozenset((doc_id, p.name) for _, p in drawn))
    text = "\n".join(lines)
    return {"_multimodal": True, "content": [{"type": "text", "text": text}, *images],
            "text_summary": text + "\nIf you cannot see the image here, open each saved file with vision_analyze."}
