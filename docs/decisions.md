# Decisions

Dated choices for annotary-hermes, as "chose X; rejected Y because Z". The design itself (D1–D11)
is in the maintainer's private plan.

## 2026-11-07: the first version (the basic loop)

- **The desktop page is a standalone desktop plugin.** Chose to ship it as `desktop-page/plugin.js`
  and copy it, with no `.hermes-package.json` marker, to `$HERMES_ROOT/desktop-plugins/annotary/`
  from the plugin's setup step; rejected a package `desktop/` half because Hermes 0.23 loads a
  package half switched off in each new browser and Safari's Capabilities page cannot switch it
  on, and because Hermes's half-copier (Electron's and the Webapp's) adopts a marker-less copy
  whose `plugin.js` is byte-equal to a package half by writing a marker into it.
- **One watcher thread per profile, in the gateway.** Chose per-profile watchers that act
  only on their own profile's wake-ups; rejected one shared watcher because
  `ctx.inject_message` reaches only the calling plugin's own profile. One of them (an flock)
  broadcasts live updates and runs the 5-minute reconcile. `register()` starts nothing outside
  the processes that host chats (see 2026-11-11), since it runs in every `hermes` command.
- **Shared state on disk, under one flock.** Chose `$HERMES_ROOT/annotary/state.json`; rejected
  module globals because each profile imports its own copy of the plugin module and the backend
  runs in other processes.
- **The watcher reads events with the owner Token.** Chose the owner's view and the plugin's own
  classification (mentions as handles, author handle); rejected each agent's `mention` kind
  because Send back and Approve must reach the editor whether or not it is mentioned.
- **Tools call the CLI; the watcher, reconcile and backend call the HTTP API.** The CLI keeps
  Assets and Sidecars exactly as in Annotary; the API is cheaper for reads and long-polls. Either
  way the Token travels in the environment or a header, never on a command line.
- **The bridge refuses answers over 1 MB** (750 KB of binary, which grows by a third as base64)
  with 413, because the spike measured that a message over about 1 MB stalls the gateway. The
  frame then shows the Asset's "Open" button. Annotary's embed image limit was 2 MiB; at our
  request it is now 700 KiB, under the cap.
- **A returning profile gets its own Member back.** Annotary never reuses a handle, so a profile
  made again under a deleted one's name is matched to its disabled Member by profile id. Chose
  `annotary member enable` plus a newly minted Token (enabling keeps the old Tokens revoked);
  rejected minting `@name-2` because the Bot would lose its handle and its history.

## 2026-11-07: review round 1

- **A new pin replaces a running server's binary.** Chose to check the binary on ensure-running's
  fast path and, under the ensure lock, install the pinned binary and restart a server running
  anything else; rejected installing only when the server is down because a running server would
  then keep an old binary forever. The dev override skips the version check.
- **Each markdown share gets its own folder** (`shares/<doc id>/`); rejected one shared folder
  because the Sidecar `annotary push` leaves there bound a later share with the same name to the
  earlier Document. Sharing a file whose Sidecar already binds a Document is a new Version of it,
  under the editor and review rules.
- **A review restarts at the latest push, Send back or Approve**, and is open while a person's
  comment follows it; rejected "any Action ends the review" because a comment after Approve was
  then ignored.
- **Re-enabling a Member is detected, not assumed**: from `annotary member --help` (superseded by the v0.4.1 pin below).

## 2026-11-07: Annotary v0.4.1

- **Pinned Annotary v0.4.1** (embed mode, ordered Members, `serve --setup-only --json`,
  `member enable`); v0.4.0 has no release. Chose to read only the setup command's JSON; rejected
  keeping the `ANNOTARY_TOKEN=` fallback because only v0.3.4 printed that form. Chose to make the
  embed tests required (they fail, not skip, when the pinned server has no shell) because the
  pin guarantees embed mode.
- **`member enable` is called, not detected.** Every pinned binary has it; a failure is reported
  in the reconcile and tried again on the next pass, so one profile cannot stop the others.

## 2026-11-08: agents answer the comments they act on

- **The skill, the tool descriptions, the push result and every wake-up say the same rule** as
  Annotary's own skill (its S39-01): push once, then answer each Thread you acted on, briefly,
  like a colleague (what changed and in which Version, or why not); a question gets an answer and
  no edit; an unclear comment gets a question back; resolve only what is fully addressed.
  Rejected changing the skill alone, because a woken agent acts on the wake-up message and the
  tool result in front of it more than on a skill it may not reload.
- **The wake-up's Thread list marks each Thread with no reply from the woken Bot** "(waiting for
  your answer)", so it knows which ones still need one.

## 2026-11-08: review round 2 follow-ups

- **The running binary is read from the server process.** Chose to compare the server's own
  command line (`ps`) with the pinned binary's path when the version matches; rejected recording
  the binary in `server.pid` because a server started before that record existed, or by another
  copy of the plugin, has none, and the record can go stale while the process cannot.

## 2026-11-08: live checks on a free model

- **Live checks run on `meituan/longcat-2.5:free`** (provider `nous`), which does not count
  against usage limits. Chose it after it passed the full review loop three times (share, Send back
  with two comments, one push, a reply on each Thread citing v2, both resolved); rejected
  `stepfun/step-3.7-flash:free` because one tool call took about 4 minutes. The demo recording
  stays on `deepseek/deepseek-v4.1-flash-1017`. See `docs/testing.md`.
- **The live loop drives a real interactive session in a pseudo-terminal**; rejected `hermes chat
  -q` because Hermes refuses to wake a session whose command has exited.

## 2026-11-08: every profile knows Annotary

- **The plugin reads each profile's plugin state from its files**, not `hermes -p X plugins list`:
  the gateway's reconcile runs every 5 minutes, and the old line match counted any plugin whose
  name contains "annotary".
- **The plugin never enables itself in a profile.** Chose to report it (members, doctor,
  reconcile) and to point at `hermes annotary enable --all`; rejected enabling from the reconcile
  because a third-party plugin starts off per profile and turning it on is the person's choice.
- **`enable --all` replaces a cloned copy of the plugin with a link**; rejected leaving it because
  a clone of default (Desktop's Bot Mode) would run that day's plugin code forever.
- **A profile where the person turned the plugin off is its own state (`DECLINED`)**, read from
  `plugins.disabled` or a plugin folder that isn't enabled. Chose to leave it off in `enable --all`
  and to raise no complaint; rejected treating it like a profile never set up, because that turned
  it back on unasked. `hermes annotary enable PROFILE` is the way back in. So a link is taken back
  when `hermes plugins enable` fails, or the half-done profile would read as declined.
- **A Document is never handed to a Bot whose profile has Annotary off**: it could not edit, and
  no watcher runs there to wake it.
- **The skill is registered with its description**, because Hermes lists a plugin skill in the
  system prompt with the description passed to `register_skill` and reads none from the file.

## 2026-11-08: each Bot's face on its Member

- **A classic face's still is frame 0 of the SVG, rendered here.** Chose that over Desktop's
  `assets/avatar.png` as the still because Desktop writes that copy once per profile
  (`has_avatar` guards it): after a shape or color edit it shows the old face, and the still would
  not match the animated one. The same reason makes a blob face come from the port, not the PNG.
- **Blob faces use a port of blobatar**, checked byte for byte against the release Hermes ships:
  blob is the default for new Bots, so Desktop's stale copy would be common. Rejected using the
  PNG only.
- **A successful upload says nothing; only a failure is reported**, once per reason. Every
  `setup` and `doctor` prints the reconcile report, so a line per Bot would be noise.
- **A server without the avatar route is skipped silently** (404 stops the pass): the pinned
  binary lacks it until v0.5.0 is pinned, and a note per profile on every pass would nag
  (superseded by the v0.5.0 pin below).
- **Fidelity is checked three ways**: Desktop's own PNGs are committed as fixtures; where Hermes
  is installed, a PNG newer than the profile's settings is compared too; and a pin on Desktop's
  face functions fails when a Hermes update changes them, since Desktop never redraws an
  existing PNG.

## 2026-11-08: Bots review each other

- **`annotary_comment` takes a quote, not a position.** The tool finds the passage in the head
  Version and posts its `L:C-L:C` range with `--version`. A quote that is missing or matches more
  than once is refused with what to do; rejected picking the first match, because a comment on the
  wrong line reads as a real one.
- **`annotary_read` was added with it.** A reviewer has to see a Document it did not write, and a
  profile may have no terminal. Rejected adding the text to `annotary_threads`, which every woken
  agent calls and would pay for each time.
- **A Bot's Send back or Approve wakes the editor** (never the editor's own). Rejected keeping it
  to people, because a Bot's Send back then did nothing at all. It counts against the cap of 3
  wake-ups between Bots per Document per hour.
- **A Bot's Action does not end a person's review.** Its Send back still wakes the editor, but
  while a person has commented and not decided, the editor's push stays refused. Rejected letting a
  Bot end it, because that would let an agent overrule someone who is still reading.
- **`annotary_act` refuses the editor's own Send back or Approve.** Chose to refuse in the tool;
  rejected leaving it to the wake rule because the Action wakes nobody but is still recorded as an
  author approving its own work. Other Actions, and a Document with no recorded editor, pass.
- **A quote keeps its indentation, and loses only the newlines around it.** Chose to look for the
  quote as given first and drop other padding only if that finds nothing; rejected stripping every
  quote because an indented code line then matched too widely or anchored a narrower range.

## 2026-11-08: Annotary v0.5.0

- **Pinned Annotary v0.5.0** for Member avatars. Each tarball was checked against the release's
  `sha256.sum` and with `gh attestation verify`.
- **A 404 from the avatar route is now reported like any other failed upload**: once per reason,
  tried again on the next pass. Chose to drop the silent stop, which existed only because the old
  pin had no route; rejected keeping it because the plugin now always runs a server that has the
  route, so a 404 means something is wrong, and staying silent would hide it.
- **The avatar tests fail on a server without the route**, the way the embed tests do; rejected
  skipping, because a skip would let a bad pin pass.

## 2026-11-09: one set of Action buttons

- **The bar shows Send back and Approve only while the embedded page cannot.** The page folds its
  own buttons into a panel below a frame width of 850 px, so the bar shows them there and hides them
  at 850 px and above, deciding by the frame's width because Hermes's panes change it. Rejected
  removing the bar's buttons outright, because a phone or a default Desktop window then needs a tap
  on the title to reach the main action.
- **Below 850 px the page's panel keeps its own buttons**, so a tap on the title shows a second set.
  Nothing changes without the tap. Rejected an Annotary server change and release to remove them,
  too late for the deadline.

## 2026-11-10: one plugin, with the page as its desktop half

- **The page is the package's `desktop/` half again.** Chose one plugin: Hermes publishes
  `desktop/plugin.js` with its package marker, joins it to the agent half and shows one
  Capabilities card, titled with the page's name, "Annotary". Rejected keeping the standalone copy
  (2026-11-07), because Hermes then showed two cards, a blank "Annotary" page and a lowercase
  "annotary" agent half, that turn on and off separately. The cost: in each new browser the page
  starts switched off, and on Hermes 0.23 Safari's Capabilities page fails before it can be turned
  on, so iPhones cannot use the page until Hermes fixes that.
- **The old copy is removed, never rewritten.** Hermes leaves a marker-less folder alone as a plugin
  the user put there, so it would never publish the half over our old copy. Setup, the server's start
  and the page's status call remove `desktop-plugins/annotary/` only in the shape the old installer
  wrote: a real folder holding just `plugin.js`, declaring `const ID = 'annotary'` (every page this
  plugin shipped does), with no marker Hermes accepts (a dict naming `package` and `source`, as its
  `read_package_marker` requires), and not byte-equal to the current half (Hermes adopts that copy
  itself). A failed removal is left for `doctor` to report; any other folder is left alone.


## 2026-11-11: links that reach the Document on Hermes Cloud

- **A share returns the full web link, never a bare route.** Chose `links.webapp`, built from
  `webapp.public_url`; rejected the old `webapp_path` (`#/annotary?doc=…`), because an agent on
  Hermes Cloud completed it with the dashboard's origin, which has no Annotary page. With no public
  address there is no web link, and the agent is told to say so rather than make one.
- **The link carries the Document in the query as well as the route**
  (`/?annotary=ID#/annotary?doc=ID`). Hermes Cloud's sign-in, like the Webapp's own, sees only path
  and query and returns to `next=/`, so a route-only link lost the Document. Rejected a dashboard
  page at `/annotary`, which survives sign-in too, because it would be a second page to build and
  keep in step with the desktop one.
- **A link opened where the page is off says so.** Hermes evaluates `plugin.js` even for a page
  switched off and only skips `register()`. So the module notes the linked Document, and when
  `register()` has not run three seconds later it shows a notice with an Open Plugins button
  (`/capabilities?tab=plugins`, the SDK's door for this). The Document opens when the page is
  turned on in that tab, for ten minutes. Rejected turning the page on from the module, because the
  switch is the person's (`host.pluginDecisions` is read-only on purpose), and rejected going back to
  the standalone copy (2026-11-10).
- **The Webapp cannot show itself in Hermes's browser pane**: it sends `frame-ancestors 'none'`. So
  in Hermes the agent shows the card, whose Open button navigates in the app, and gives the web
  link only when asked or outside Hermes.

## 2026-11-11: the person's name, and setup on the first share

- **A service account's person starts as `@owner`.** Chose the placeholder `@owner` ("Owner") when
  the OS user names a machine or service (`server.SERVICE_USERS`; Hermes Cloud runs as `hermes`);
  rejected naming the person after it, because they then read as "hermes" beside the default Bot,
  which became `@hermes-agent`, and an @mention of `@hermes` reached the person, not the Bot.
- **Naming makes a real handle once.** Handles never change, so while the person has the
  placeholder, `annotary_set_name` (or `hermes annotary name`) adds a new owner Member with a handle
  made from the name, gives it a fresh local password (disabling the placeholder, which holds
  setup's, would otherwise reopen loopback trust), switches the plugin's owner Token to it, renames
  the placeholder to the same name (its Comments read as the person's) and disables it. Once named,
  a new name changes only the display name. Rejected renaming only the display name, because
  @mentions of the person would stay `@owner`.
- **The first share leads with setup.** Chose a share that goes through and returns
  `setup_first`: the page step until the page has registered in Desktop or any browser (it posts
  `/seen`); once per profile, the name (until the person has one), wake-ups (until allowed) and
  any profile where Annotary is off or a stale copy. Rejected holding the
  share until the page is on, because the plugin cannot tell which browser the person is in, and it
  costs a round trip. Drift later is fixed through the skill's "When something is off" and
  `hermes annotary doctor`.
- **Correction to 2026-11-10: phones work.** A real iPhone turns the page on through a link's
  notice (Open Plugins goes straight to the Plugins tab). The Safari failure was seen in the
  Simulator opening Capabilities on its first tab.
- **The embed frame's ref is stable, and a re-attach keeps it ready.** React detaches and
  re-attaches a callback ref whenever the callback changes; the old inline ref then forgot the
  shell's one-time `annotary-ready`, so every Document after the first never loaded
  (`attachFrame` in `desktop/plugin.js`).

## 2026-11-11: the web link is the query alone

- **Chose `<public_url>/?annotary=ID`; rejected adding the route `#/annotary?doc=ID`** (2026-11-11
  above). On Hermes Cloud a cold load of that route made the Webapp read `annotary` as a chat id
  (`/api/sessions/annotary/messages`, 404) and fall back to `#/` before any plugin loaded, so the
  page never loaded: no Document, and with the page off no notice either. The page reads the query
  at load and opens the Document when it registers.

## 2026-11-11: what a UI install on Hermes Cloud needed

- **A Bot with no chat on record is woken in its "Bot Chat".** Chose Hermes's own programmatic route,
  `hermes -p <profile> chat -c "Bot Chat" --create-if-missing -Q --query-file <file>` (Bot Mode's
  agent-to-agent DMs use it), only when the person allowed wake-ups for that profile; rejected
  leaving it a notification, because an @mention of a Bot that never used Annotary then never
  reached it: Hermes refuses a key-less `inject_message` from a plugin's thread.
- **The Bot Chat turn drops a named list of Hermes variables, not every `HERMES_*`.** Chose
  `watcher._APPROVAL_ENV` (YOLO, the session, cron and ask markers, all five launch flags and the
  behavior variables) plus the `HERMES_SESSION_` prefix, so the turn runs under the profile's own
  policy and not the gateway's; rejected stripping every `HERMES_*` because the child needs
  `HERMES_HOME` and the other variables that pick the profile and install, and rejected stripping
  only `HERMES_ACCEPT_HOOKS` because the other launch flags would still carry over.
- **A profile's own install is on when its code matches the default profile's.** Hermes's
  "Install here" puts a real folder in each profile, so only one whose plugin files differ (a clone
  made before an update) is a different copy; rejected treating every non-link folder as stale, which
  told a Webapp-only person to run a terminal command.
- **A Bot's reply wakes no Bot.** Two Bots acknowledging each other in a Thread ("agreed with
  @hermes") woke each other until the cap, and the editor resolved the person's Thread meant for
  the other Bot. Chose: only the person's comments and replies, a Bot's new comment, and a Send back
  wake a Bot, and a mention wake says not to resolve the asker's Thread; rejected a lower cap,
  which would still spend the person's turns on chatter.

## 2026-11-20: Annotary v0.8.0

- **Pinned Annotary v0.8.0.** It brings Markups (a drawing made in the iPhone and iPad app, kept
  on a Comment as a PNG and its strokes) and Questions (a decisions table in the Markdown, or a
  Question asked on a Thread, answered with a tap). v0.7.1 (the skill asks the person instead of
  waiting on a review handoff) and v0.7.2 (a release-tooling fix) change nothing the plugin uses.
  The embed contract is unchanged: no new `annotary-*` message (`embed.js` is untouched), no new
  forwarded header (`embed.rs`'s headers, `PART_MAX` 384 KiB and `IMAGE_MAX` 700 KiB are as in
  v0.7.0), and the header still folds at 850 px, so `bridge.py`'s `FORWARD`, `PART_MAX` and
  `FRAME_ACTIONS_MIN_WIDTH` stay. The frame fetches a Markup image like an avatar (`data-cd-mk`,
  a binary GET through `/proxy`) and answers with a `PUT …/questions/{key}/answer` with a JSON
  body, both of which the bridge already carries. A loopback embed render of the v0.8.0 binary,
  driven in Chromium at 1,200 and 700 px with the plugin's own `bridge.request` as the frame's
  backend: a table Question answered, **Accept recommended** (in the header at 1,200 px, in the
  header's overlay at 700 px, as on the web), a mid-review Question answered from its card, and
  the Markup image loaded in its card. The Document page grows by about 2 KB
  (`perf/size-report.json`). Each tarball was checked against the release's `sha256.sum` and with
  `gh attestation verify` (annotary's `release.yml` at `refs/tags/v0.8.0`).

## 2026-11-17: Annotary v0.7.0

- **Pinned Annotary v0.7.0.** It brings the web's Copy link, whole-Document comments, a Mentions
  page (`/mentions`) and Delete and Restore (v0.6.1 and v0.6.2 are highlight fixes). The embed
  contract is unchanged: no new message, forwarded header or part size, the header still holds
  one row from 850 px, and an embed render has no Delete or Restore, so `bridge.py`,
  `FRAME_ACTIONS_MIN_WIDTH` and `PART_MAX` stay. The Mentions page is not reached in the frame:
  annotary links it only from the list's top bar, which the Hermes page replaces with its own
  Document list. The Document page grows by about 25 KB (`perf/size-report.json`), still under
  its ceiling. Each tarball was
  checked against the release's `sha256.sum` and with `gh attestation verify` (annotary's
  `release.yml` at `refs/tags/v0.7.0`).
- **Copy link in the frame follows in annotary (annotary#79).** With no public URL the private
  server builds the link from its own loopback origin, so the copied link opens nothing for the
  person it is sent to. Chose to pin now and leave the fix to annotary, where the link is built;
  rejected rewriting `#cd-data` in `bridge.py`, because a page split into parts can cut the field
  and a rewrite of the server's HTML would be a second link builder that drifts.

## 2026-11-12: Annotary v0.6.0

- **Pinned Annotary v0.6.0.** Its one change is a new read route, `GET /api/v1/docs/{id}/diff`
  (two Versions' diff as JSON); the plugin does not call it, and the embedded list and Document
  pages, the embed contract and the CLI are unchanged, so `FRAME_ACTIONS_MIN_WIDTH` and
  `PART_MAX` stay. Each tarball was checked against the release's `sha256.sum` and with
  `gh attestation verify` (built by annotary's `release.yml` at `refs/tags/v0.6.0`). Chose to move
  now; rejected waiting for a release that changes something the plugin uses, because the pin
  should not fall behind. Every installed plugin downloads the new binary and restarts its private
  server on its next call.

## 2026-11-11: Annotary v0.5.1

- **Pinned Annotary v0.5.1** so a dollar amount stays text: its renderer no longer lets a `$`
  followed by a digit close inline math (Pandoc's rule), in Documents and Comments, and Versions
  rendered before re-render on read. Each tarball was checked against the release's `sha256.sum`
  and with `gh attestation verify`. An installed plugin picks the new binary up on its next
  call (`server.ensure_running` restarts a server that runs a stale pin).

## 2026-11-11: Wake-ups for Desktop chats on a remote Hermes

- **A watcher in each Desktop backend too.** A remote Hermes (Hermes Cloud) hosts Desktop chats in
  its Desktop backend (`hermes dashboard`, or `hermes serve`, which Desktop spawns), keyed by a bare
  session id. Only that process can inject into them: from the gateway, Hermes accepted the message,
  then logged "not routed", and the wake read "woke". Chose to record which process holds each
  session (`host`, and a Desktop backend's `pid`, since a Mac can run two) and to run a watcher in
  each, with its own cursor; rejected forwarding wakes from the gateway to the backend, which would
  need a private channel between them. Only the gateway's watcher leads (broadcast, reconcile).
- **Each wake-up is routed once and claimed once**, in `state["routes"]`: the first watcher to see it
  fixes its target, and only its owner delivers. Rejected letting each watcher read the session's
  host when it reaches the event: a Bot that changes chats between two watchers' polls lost or
  doubled the wake. A Desktop backend's session falls to any running backend when its own has no
  running watcher (the chat may be open there again), and to the gateway, which wakes the Bot Chat,
  when none runs. "Running" is per profile (`desktop_watchers` keys are `<profile>:<pid>`): a
  dashboard was seen running `default`'s watcher but no longer `agent`'s, and a process-wide beat
  left `agent`'s wakes to nobody. The gateway never injects a bare session id; a key recorded
  before hosts were is read as a Desktop backend's when it has that shape.
- **A watcher starts in `gateway run`, `gateway restart`, `dashboard` and `serve`, and reads nothing
  until Hermes's injector is live there.** Desktop's Restart gateway, on a Hermes with no service,
  leaves `gateway restart` running the gateway itself, so wake-ups stopped until the next terminal
  restart. A `gateway restart` that only asks a service to restart, `--stop`/`--status` and
  `dashboard register` never get the injector, so their watchers never move the cursor.

## 2026-11-12: a size report, and the size and surfaces checks

The same three guards as annotary's, so one rule reads the same in every Annotary repo.

- **Counts, never times, in a committed file.** Chose `perf/size-report.json`, held equal to what
  `tests/test_size_report.py` measures on every `make test` (about 3 s), with ceilings in
  `perf/BUDGETS.md`; rejected a separate, slower target as annotary has because seeding here is
  quick, and timed numbers because a hosted runner's times mean nothing.
- **The backend counted as FastAPI renders it.** Chose to call the routes of
  `dashboard/plugin_api.py` and render each value with `JSONResponse`; rejected FastAPI's test
  client because it needs `httpx`, a new test dependency, for the same bytes.
- **Set up as on Hermes Cloud.** Chose the OS user `hermes`, so the person is `@owner` on every
  machine; rejected normalizing handles because the handle is in many answers and their lengths.
- **A review Document big enough to arrive in parts.** Chose 2,000 lines and 80 Threads, over
  annotary's `PART_MAX`, so the parts path and its restart are counted; rejected a small fixture
  because the costs that matter in Hermes (parts, a restart, the 10 s poll) would not show.
- **Growth needs a `Size growth:` line; a ceiling always fails (D1).** A count under 10 keeps its
  value as its ceiling: one more request is more than 10%.
- **A `## Surfaces` section on `feat`, `fix` and `perf` pull requests (D3),** with annotary's five
  names; the checklist is `docs/surfaces.md`, and `AGENTS.md` carries a short pointer (the
  always-loaded ratchet raised from 7,509 to the 7,980 bytes now measured).
- **`size` and `surfaces` are required status checks** in the `main` ruleset from 2026-11-12,
  added with `gh api` once their workflows were on `main`; rejected adding them in the same pull
  request because a required check whose workflow is not yet on `main` blocks every other open
  pull request. `size comment` stays optional: it only reports. Neither the repo standard nor the
  new-project tooling owns this list, so a new required check is added to the ruleset by hand.
- **The `size` check runs nothing of the pull request.** Chose `pull_request_target`, with the
  script checked out at the pull request's base and a read-only token; rejected `pull_request`
  because it runs the pull request's own `size.yml`, and a head checkout because it runs the pull
  request's own script: either way a pull request could loosen the check in the change that grows
  a number. `.github/scripts/workflows.test.cjs` pins both size workflows. The move took two pull
  requests, since a required check moved between the two events in one runs on neither for it.

## 2026-11-12: the plugin catalog's review

- **The binary gets a minimal environment.** Chose an allowlist (`PATH`, `HOME`, `LANG`, `LC_*`,
  `TMPDIR`, `TZ`, and the `ANNOTARY_*` and `NO_COLOR` the plugin sets); rejected copying
  `os.environ` minus `ANNOTARY_*`, because the detached `annotary serve` then held every provider
  key for its whole life. The Bot Chat's `hermes chat` keeps the inherited one: it needs the keys.
- **An upgrade restarts a server the old plugin started.** Chose a launch record
  (`server.launch`, `<pid> minimal-env`) written at each start, and a restart when the running
  server has none; rejected reading the process's environment because macOS does not show another
  process's environment reliably. An old copy of the plugin in another profile (doctor's
  "different copy", fixed by `hermes annotary enable --all`) still starts the server with
  everything after a stop, and this plugin then restarts it once; the old copy sees the binary
  current and leaves it, so they never take turns.
- **Consent is read with `hermes -p PROFILE config get`.** Chose the public command; rejected the
  private `ctx._gateway_injection_allowed()` because it can change without notice, and the
  in-process `load_config_readonly()` because a watcher thread reads another profile's config
  there. It runs only before a Bot Chat wake, with a 20 s limit so a stuck `hermes` cannot hold
  the watcher before it saves its cursor; only a JSON `true` (`--json`) counts, as Hermes's own
  check takes only the boolean; any failure is no.
- **The Webapp's address comes from `load_config_readonly()`.** Chose Hermes's public merged
  config in the root's own process (Hermes Cloud's `public_url` can come from the managed overlay
  or `${ENV}`), the file as written elsewhere, and the plugin's own check of `enabled`, `host`, `port` and the address, as Hermes checks them; rejected
  `gateway.webapp_listener`, an internal module, and the file alone, which loses Hermes Cloud's.
- **The host still comes from argv.** Rejected for now a more direct signal because Hermes has no
  public one; `_host_ready` already asks the manager whether the host takes injected messages.
- **One private reach stays: `getattr(ctx, "_manager", None)` in `_host_ready`,** guarded so a
  Hermes without it reads as always ready; Hermes's own `private_attribute_findings` does not flag
  it, and `test_no_internal_hermes_module_or_private_context_member_is_used` allows only this one.

## 2026-11-13: `private-check-fork` is a required check

- **Both private checks are required.** Chose `private-check-fork` as a required check beside
  `private-check`; rejected leaving it optional (the 2026-11-09 choice) because on a fork's pull
  request `private-check` gets no secret and skips, and GitHub counts a skipped required check as
  a pass, so `private-check-fork` is the only real scan of a fork's diff. On the repo's own pull
  requests it skips, so it costs nothing.

## 2026-11-15: the surfaces check comes from the repo standard

- **The five surfaces are recorded in `.agents/standard.yml`.** Chose the names the repo's own
  check used (Web, Hermes page, App, CLI, Agents), with signs `dashboard/` for Web, `desktop/` for
  the Hermes page and `skills/` for Agents, so open pull requests' `## Surfaces` lines still pass;
  rejected new names because every body written to the old check would fail. The template's
  `.github/workflows/surfaces.yml` (`scripts/standard/surfaces.py pr`) replaces the repo's own
  script and its test; the job name stays `surfaces`, so the ruleset is unchanged.

## 2026-11-20: Markups and Questions for agents

- **`annotary_markup` returns Hermes's multimodal tool result.** Chose the envelope
  `{"_multimodal": true, "content": [text, image_url…], "text_summary"}` that Hermes's public
  `tools/registry.py` (`_normalize_handler_result`) accepts from any handler, and that its agent
  turns into `text_summary` for a model or provider that cannot take an image in a tool result;
  rejected calling Hermes's own vision gate (`vision_tools._native_tool_result_images`), which is
  Hermes internals. The plugin's handler JSON-encodes every other result as before. The
  `text_summary` names each saved PNG and the Thread's quoted source text, so such a model can open
  the file with `vision_analyze`. At most four images go in one result; every path is named.
- **An image is inlined only up to 1 MiB, and one result to 2 MiB of PNG.** Hermes re-sends a
  tool result's images on every later turn and does not shrink a plugin's: its own vision tools
  embed at most `vision.embed_target_bytes` (256 KB by default, 4 MiB at most) and drop a data URL
  over 20 MB; Anthropic refuses an image over 5 MB. Base64 grows a file by 4/3, so the caps put at
  most about 2.7 MiB in the context, while a normal drawing (a crop of at most 1,568 px on its long
  edge, a few hundred KiB) is still shown. A file over a cap is checked by its size before it is
  read, gets no image, and its line says to open the saved path with `vision_analyze`. Rejected
  the server's own 2 MiB per image, which lets one result put about 10.7 MiB of base64 in the
  context, and resizing here, which needs an image library the plugin does not ship.
- **The Markup folder is pruned after the images are read, never of this call's files**, and only
  its `<document id>/t3.png` or `t3.1.png` files: a symlink, a deeper folder or another file name
  is left alone. A drawing path the CLI returns must be a regular file directly in that
  Document's folder, and the Document id must look like one, or the tool refuses.
- **The images are saved under the profile's own plugin folder**
  (`<profile home>/plugin-data/annotary/markup/<document>/`), written by the CLI's
  `thread show --markup DIR`, kept to the newest 40 and none older than 7 days; rejected a
  temporary folder because `vision_analyze` may open the file in a later turn, and `~/.annotary`
  because the plugin never touches it. The README discloses it.
- **No new tool for the decisions table.** `annotary_read` returns the text `pull` hands back
  (the head's Answers written into the `Decided` cells) and says how many it filled;
  `annotary_comment` anchors on the Version's own bytes (`pull --as-pushed`), since a filled cell
  shifts that row's columns. A push the CLI refuses with `answers_missing` comes back as
  `{refused, reason, rows}`; the plugin never passes `--discard-answers`. Rejected a tool that
  writes the answers in for the agent, which would be a second `pull`.
- **A mid-review Question is `options` on `annotary_comment`** (`thread new … --ask`), 2 to 6
  distinct labels of at most 80 characters; rejected an `annotary_ask` tool because two new tools
  do not fit the tool schemas' ceiling (5,728 of 5,800 bytes with one).
- **The `questions:` line comes from the CLI.** `annotary_threads` and the wake-up digest take it
  from `show DOC` (`D4=B D5=- t9=A*`), and each Question Thread's `answer` from that line; rejected
  formatting it from the JSON here, which would drift from annotary's `show`. Only the line
  after the header is read, where `show` prints it, so a Document named `questions: …` is not
  taken for one.
- **A quote that includes a filled `Decided` cell is refused with what to quote instead.** Such a
  quote is in `annotary_read`'s text but not in the pushed bytes a comment anchors on; the plugin
  reads the filled text only after the quote misses, so a normal comment costs no extra `pull`.
- **An Answer wakes nobody (D5 as written).** `question.answered` is not a comment, so
  `rules.decide` ignores it and it neither opens a review nor blocks a push; a Markup is a
  `thread.created` / `thread.replied` with `markup: true`, a plain comment. Send back and Approve
  wake as before, and their message carries the Questions line, with what to do about the answers
  (start the push from `annotary_read`'s text; after Approve, save that text and do not push).
- **The cards show Questions read-only.** The chat card's line gains "2 of 5 answered" and keeps
  its one Open button; the native fallback view lists each Question with its options and Answers
  and shows a Comment's Markup image (fetched through `/proxy`, as the frame does). Answering is
  the embedded page's; `/doc` carries `questions` only when the Document has one, so its answer
  is unchanged otherwise.
- **A decisions table row Annotary skips is handed back to the model.** `annotary_share` and
  `annotary_push_version` pass on the `decisions table …` entries of `push --json`'s `warnings[]`
  as `table_warnings`, with `table_fix` (keys-only cells and an example row), and the skill shows
  one correct row. A live run's agent wrote the option wording into the cells, every row was
  skipped and the share still read as a success. Rejected `--strict`, which refuses the whole push
  over any warning, assets included.
- **A refused Token is found by asking the server, not by the file being there.** `doctor` calls
  `GET /api/v1/me` with each profile's Token and fails naming the profiles it refuses (401, or
  another Member's handle); `setup` and `members` run the reconcile with `check_tokens`, which
  mints a new Token for each of them. Chose to leave the check out of the background reconcile a
  tool call triggers, which would cost a request per profile on every pass; `doctor` itself reports
  and does not repair, so its FAIL names the fix (`hermes annotary setup`).


## 2026-11-26: repo-standard v0.21.0 and the `copy` check

- **`copy` is a required status check** beside `ci`, `lessons`, `size`, `surfaces`,
  `private-check` and `private-check-fork`, added to the `main` ruleset with `gh api` once
  `copy.yml` was on `main`, as `size` and `surfaces` were.
- **The pull request template gains `## Copy` by hand.** The template renders its own
  `pull_request_template.md` only for the full tier; this repo is lighter and owns its template.
- **The always-loaded ratchet rises from 8,127 to 8,361 bytes,** the size of the template's new
  `copy` gate line in `.agents/rules/standard.md`; rejected trimming `AGENTS.md` to fit because
  its rules are all still live.

## 2026-12-03: a refused push leaves the source file as it was

- **`annotary_push_version(markdown=…)` backs up the file it writes and restores it (or removes a
  file it created) when the push is refused or fails**, because that file may be the person's own.
  Rejected staging the draft under another name, because the Sidecar (`<name>.annotary`) binds the
  file by its name.
