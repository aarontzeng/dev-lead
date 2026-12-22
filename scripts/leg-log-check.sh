#!/usr/bin/env bash
# Decide whether a finished leg's log holds a REVIEW, before anyone reads it
# as a verdict. Exit 0 = a report is there; exit 1 = the leg failed and must be
# reported as a missing leg, never as "no findings".
#
# Why: an opencode leg whose read was refused headless ends with the refusal
# and nothing else, and one that hits its timeout ends with nothing at all. In
# both cases the lead's own wrapper appended "exit=0" (or 124), so the output
# file LOOKED like a completed run. Measured 2026-09-22 by a peer
# session: twice on one change (a read outside the cwd refused) and once on
# another (+3601 lines, 20-minute timeout, no output).
#
# POSITIVE evidence, not subtraction. The first version stripped known noise
# and counted what was left; three review legs then built error dumps it
# passed and real reviews it failed, one shape after another (2026-09-22).
# A failure has no fixed shape; a dev-lead review does: every brief requires a
# per-claim verdict word. So a log passes only when its report text carries
# one. An error dump never says HOLDS; a real review that quotes an error
# still does.
#
# Usage: leg-log-check.sh <adapter> <log-file> [--expect <regex>]
#   cursor-implement and agy-implement check the JSON handoff, not review verdict vocabulary.
#   --expect  what a delivered report must contain (Python regex, multiline).
#             Default: the verdict vocabulary dev-lead briefs demand, plus
#             codex adversarial-review's "Verdict:" line. Pass your own when a
#             brief asks for a different format.
#
# Also: cursor --output-format json is read through its `result` field (one
# launch can write TWO objects -- cursor-runtime.md, 2026-09-04 -- so every
# object is parsed); a known refusal shape (opencode's auto-reject, agy's
# "permission check failed") names the cause when no verdict followed it, and
# is only a WARNING when one did. A report whose last line is not the "Verdict:" line that review-prompt.py asks for gets a
# WARNING too: one claim answered before a time cap passes this check.
set -euo pipefail

usage() { echo "usage: leg-log-check.sh <adapter> <log-file> [--expect <regex>]" >&2; exit 2; }
[ $# -eq 2 ] || [ $# -eq 4 ] || usage
adapter=$1; log=$2; expect=""
if [ $# -eq 4 ]; then
  { [ "$3" = "--expect" ] && [ -n "$4" ]; } || usage
  expect=$4
fi

fail() { echo "leg-log-check: FAILED ($adapter): $*" >&2; exit 1; }

[ -f "$log" ] || fail "no log at $log"
[ -s "$log" ] || fail "the log is empty -- the leg produced nothing"

ADAPTER="$adapter" LOG="$log" EXPECT="$expect" HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)" python3 -c 'import sys; sys.path.pop(0); exec(sys.stdin.buffer.read())' <<'PY'
import json, os, re, shlex, sys

adapter, log = os.environ["ADAPTER"], os.environ["LOG"]
# A verdict word counts only in VERDICT POSITION: at the start of a line or
# right after markup/punctuation (`**HOLDS**`, `## Claim 1 -- HOLDS`,
# `**Status**: **BROKEN**`, `Status: HOLDS`, `| HOLDS |`, `[HOLDS]`,
# `**A. FIXED.**`) -- not after an arbitrary label (`Error: BROKEN pipe`; codex,
# 2026-09-22; only Status/Verdict/Result labels count) and not inside a sentence, where an error
# message can carry it ("review stream BROKEN before ..."; codex re-review,
# 2026-09-22). Still a heuristic, and stated as one: it catches a leg that
# delivered no verdicts, not every error that happens to look like one.
expect = os.environ.get("EXPECT") or (
    r"(?:^[ \t*#>|-]*(?:\w{1,3}[.)])?|[*#|(\[\u2014\u2013]|--|-\s)[ \t*]*"
    r"(HOLDS|BROKEN|NOT[ _-]REACHED|NOT FIXED|FIXED)\b"
    r"|^[ \t*#>|-]*(?:Status|Verdict|Result)\**:[ \t*]*(HOLDS|BROKEN|NOT[ _-]REACHED|NOT FIXED|FIXED)\b"
    r"|^\s*Verdict:\s*(approve|needs-attention)\b")
try:
    verdict = re.compile(expect, re.M)
except re.error as e:
    sys.stderr.write("leg-log-check: --expect is not a valid regex: %s\n" % e)
    sys.exit(2)

raw = open(log, encoding="utf-8", errors="replace").read()
text = re.sub(r"\x1b\[[0-9;]*m", "", raw)
reports = [text]

def fail(why):
    sys.stderr.write("leg-log-check: FAILED (%s): %s\n" % (adapter, why))
    sys.exit(1)

# cursor: the report is the `result` of a JSON object. Decode every object in
# the stream (there may be two, possibly after a banner line); no object with
# a result means no review, whatever else the stream says.
if adapter in ("cursor", "cursor-implement"):
    if adapter == "cursor-implement" and "Hook blocked with message" in text:
        # the hook text can sit in errorMessage, in `result`, or beside the JSON: any of them means the
        # run's tool calls were blocked, and an empty diff after it is not a finished no-op
        fail("Cursor reported blocked tool calls (Hook blocked with message)")
    dec, i, results = json.JSONDecoder(), 0, []
    while True:
        j = text.find("{", i)
        if j < 0:
            break
        try:
            obj, end = dec.raw_decode(text, j)
        except ValueError:
            i = j + 1
            continue
        # A SUCCESSFUL result object only: cursor-runtime.md says certify on
        # `result` AND `request_id`, and the CLI marks success itself -- an
        # error can arrive in a result-shaped object too.
        if (isinstance(obj, dict) and isinstance(obj.get("result"), str)
                and obj.get("request_id") and obj.get("is_error") is not True
                and obj.get("subtype") == "success"):
            results.append(obj["result"])
        i = end
    if not results:
        fail("no successful JSON result object (result + request_id, not is_error) -- the leg did not deliver a report")
    if adapter == "cursor-implement":
        print("leg-log-check: OK (cursor-implement): successful JSON result")
        sys.exit(0)
    if len(results) > 1:
        sys.stderr.write("leg-log-check: WARNING (cursor): %d result objects -- a duplicate "
                         "dispatch; reading all of them\n" % len(results))
    # all of them: the longest is not necessarily the one carrying the verdicts
    text = "\n".join(results)
    reports = results

# agy implement, `--output-format json`: a run whose tool call was denied still ends with status SUCCESS and exit 0,
# with an empty answer or with whatever it said last ("Waiting for the subagent.", 2026-12-22: 50k tokens, no edit).
# `denied_actions` is the only trace, and the run did not do what it set out to do.
if adapter == "agy-implement":
    dec, i, results = json.JSONDecoder(), 0, []
    while (j := text.find("{", i)) >= 0:
        try:
            obj, i = dec.raw_decode(text, j)
        except ValueError:
            i = j + 1
            continue
        if isinstance(obj, dict) and "status" in obj and "response" in obj:
            results.append(obj)
    if not results:
        fail("no JSON result object (status + response) -- run it with --output-format json; the leg did not deliver a report")
    for obj in results:
        denied = obj.get("denied_actions")
        if denied:
            names = sorted({str(d.get("action") if isinstance(d, dict) else d) for d in denied} if isinstance(denied, list)
                           else {str(denied)})
            fail("a tool call was denied (%s), whatever the status says -- edits made before it may be on disk: read the "
                 "diff, then allow the tool or change the brief and rerun" % ", ".join(names))
        if obj["status"] != "SUCCESS":
            fail("the result's status is %r" % (obj["status"],))
        if not isinstance(obj["response"], str) or not obj["response"].strip():
            fail("the answer is empty: the leg did not deliver a report")
    print("leg-log-check: OK (agy-implement): an answer and no denied tool call; the diff is still the evidence")
    sys.exit(0)

# Known refusal shapes, matched as the whole lines the CLIs write, so a review
# that merely mentions the words is not one.
REFUSAL = {
    "opencode": (r"^Error: The user rejected permission to use this specific tool call",
                 r"permission requested: .*; auto-rejecting\s*$"),
    # agy 1.4.2 writes the second line to STDERR when a headless run had a tool call
    # auto-denied: the whole answer is then empty (response "", status SUCCESS,
    # exit 0), so this line is the only trace in a log captured with 2>&1.
    "agy": (r"^permission check failed for (command|unsandboxed)",
            r"^jetski: no output produced"),
}
refused = None
for pat in REFUSAL.get(adapter, ()):
    m = re.search(pat, text, re.M)
    if m:
        refused = m.group(0)[:100]
        break

# opencode's --print-logs writes `timestamp=... level=INFO ... message=loop
# session.id=<id> step=<n>` on every turn of the tool loop, and the session
# survives the process. A leg killed by a time cap mid-read (a peer session's GLM
# legs, 2026-10-21: 26 steps of file reads at a 600-s timeout(1), rc 124) can be
# asked for what it read. The log alone does not prove a time cap -- a provider
# error, a refusal or a hang can follow the same line, in forms no pattern list
# covers -- so the message states only the last step and leaves the cause to the
# lead's exit code and the log's tail (codex review of 0.6.75, two rounds).
LOOP = re.compile(r"^timestamp=\S+ level=\w+ .*\bmessage=loop session\.id=(ses_[A-Za-z0-9]+) step=(\d+)\s*$", re.M)
loops = list(LOOP.finditer(text)) if adapter == "opencode" else []

# An opencode review leg must not have run with a user config layer: attached to the shared background service, or
# with the real HOME, its MCP servers connect (with their credentials) and its plugins and skills load, whatever the
# lock-down file says (2026-12-11, three hosts). --print-logs names both; leg-cmd.sh's isolated launch shows neither.
# What it catches: a log line whose message begins with "mcp" (an isolated leg logs none), and a watched config directory named
# `.config/opencode` that is not THIS run's home (`opencode-home` beside the log, as leg-cmd.sh lays it out). Not
# recognised: a user layer under a custom XDG_CONFIG_HOME, or an MCP event logged under another message name. Fail-closed the other way: a report that quotes a whole log line of either kind
# at the start of a line fails too (as quoted loop lines do) -- the lead reads the log and reruns or keeps it.
if adapter == "opencode":
    if re.search(r'^timestamp=\S+ level=\w+ .*\bmessage="?mcp\b', text, re.M | re.I):
        fail("the leg logged MCP activity: it ran with a user config layer (the shared service or the real HOME); "
             "its servers ran with their credentials -- rerun through leg-cmd.sh, which launches "
             "--standalone under an empty HOME")
    import importlib.util
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("lockdown", os.path.join(os.environ["HERE"],
                                                                           "check-opencode-lockdown.py"))
    lockdown = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lockdown)
    home_dir = os.path.join(os.path.dirname(os.path.abspath(log)), "opencode-home")
    # the value of path=: quoted, or up to ANY later ` key=` or the end of the line -- a directory name may hold a
    # space, and ` team=` as well, so an unquoted value has no certain end and every possible one is looked at
    watched = []
    for line in text.splitlines():
        for m in re.finditer(r'\bpath=("[^"]*"|.*)', line) if line.startswith("timestamp=") else ():
            value = m.group(1)
            ends = [] if value.startswith('"') else [k.start() for k in re.finditer(r"\s+\w+=", value)]
            watched += [value[:end].strip().strip('"') for end in ends + [len(value)]]
    user_cfg = [p for p in watched if lockdown.is_opencode_config(p) and not lockdown.inside(p, home_dir)]
    if user_cfg:
        fail("the leg watched a user config directory (%s): it ran with a user config layer -- rerun through "
             "leg-cmd.sh, which launches --standalone under an empty HOME" % user_cfg[0])
    # check-opencode-lockdown.py --home saw an empty HOME before the prompt was built; a file written there between
    # that check and the launch is loaded as the user's config. The leg itself leaves only empty directories, so the
    # same check afterwards names it (a writer that also removed its file again is not seen).
    if os.path.lexists(home_dir):
        why = lockdown.home_problem(home_dir)
        if why:
            fail("the leg's isolated HOME is not empty after the run (%s): it may have been loaded as a user "
                 "config layer -- rerun with a new $RUN_DIR" % why)

hits = len(verdict.findall(text))
if not hits:
    if refused:
        fail("a tool call was refused (%r) and no verdict followed -- usually a read "
             "outside what the leg may read; put the brief and context where it can "
             "and rerun" % refused)
    if loops:
        # the resume runs the leg again: the same XDG data/cache/state rule as leg-cmd.sh (absolute caller values, else
        # the HOME defaults); the recipe itself refuses one inside the target it runs from ($PWD), as leg-cmd does
        xdg = {v: (os.environ[v] if os.path.isabs(os.environ.get(v) or "") else os.path.join(os.path.expanduser("~"), d))
               for v, d in (("XDG_DATA_HOME", ".local/share"), ("XDG_CACHE_HOME", ".cache"),
                            ("XDG_STATE_HOME", ".local/state"))}
        last = loops[-1]
        session, step = last.group(1), last.group(2)
        fail("no verdict; the last tool-loop line is step %s of session %s. Read the log "
             "after that line first: a provider error, quota or refusal there means resuming "
             "will not help. If YOUR time cap ended the leg (timeout(1) exits 124) mid-read, "
             "what it read can be kept: from the "
             "SAME target directory (its opencode.json still in place) run `python3 -I "
             "%s opencode . && mkdir -p %s && python3 -I %s . %s --home %s && "
             "for d in %s; do case \"$d/\" in \"$PWD\"/*) echo \"resume: $d is inside the target\" >&2; "
             "exit 1;; esac; done && echo 'Your time is up: read nothing more. Write your "
             "report now from what you have read; mark every claim you did not reach NOT REACHED.' | "
             "env HOME=%s XDG_CONFIG_HOME=%s %s opencode run --standalone --print-logs --log-level info -s %s "
             "-m <the same model> > %s 2>&1` "
             "(the leg's isolated HOME again: no user config layer; the report goes to stdout, "
             "--print-logs to stderr: check the file that holds BOTH) -- a partial report: its "
             "NOT REACHED claims are unreviewed. Otherwise rerun with a longer cap or a "
             "narrower brief" % (step, session, shlex.quote(os.path.join(os.environ["HERE"], "check-checkout-config.py")),
                shlex.quote(os.path.join(os.path.dirname(os.path.abspath(log)), "opencode-home", ".config")),
                shlex.quote(os.path.join(os.environ["HERE"], "check-opencode-lockdown.py")),
                shlex.quote(os.path.join(os.path.dirname(os.path.abspath(log)), "evidence")),
                shlex.quote(os.path.join(os.path.dirname(os.path.abspath(log)), "opencode-home")),
                " ".join(shlex.quote(p) for p in xdg.values()),
                shlex.quote(os.path.join(os.path.dirname(os.path.abspath(log)), "opencode-home")),
                shlex.quote(os.path.join(os.path.dirname(os.path.abspath(log)), "opencode-home", ".config")),
                " ".join("%s=%s" % (v, shlex.quote(p)) for v, p in xdg.items()), session,
                shlex.quote(os.path.join(os.path.dirname(os.path.abspath(log)), "resume.log"))))
    fail("no verdict in the output (expected /%s/) -- the leg did not deliver a "
         "review; an error or an empty run looks exactly like this" % expect)
if refused:
    sys.stderr.write("leg-log-check: WARNING (%s): a tool call was refused (%r); the "
                     "review was written without it -- check what it could not read\n"
                     % (adapter, refused))
# review-prompt.py asks for this line last, so without it the report may end in the middle (a time cap, a quota). Only
# a warning: a brief written by hand may ask for another ending. Last means the last line with a word in it that is not
# the wrapper's exit status or opencode's own log (2>&1 puts both after the report); Markdown around it is allowed.
AFTER = re.compile(r"(?:exit|rc)\s*[=:]\s*\d+\s*$|timestamp=\S+ ", re.I)
CLOSING = re.compile(r"[\W_]*(?:\d{1,3}[.)][\W_]*)?Verdict[*_`]*:[\W_]*(approve|needs-attention)\b", re.I)
def closed(report):
    said = [l for l in report.splitlines() if re.search(r"[^\W_]", l) and not AFTER.match(l)]
    return bool(said) and bool(CLOSING.match(said[-1]))
if not os.environ.get("EXPECT") and not all(closed(t) for t in reports):
    sys.stderr.write("leg-log-check: WARNING (%s): no closing 'Verdict: approve / needs-attention' line: the report may "
                     "be cut -- check the leg's exit code and count the claims it answers\n" % adapter)
print("leg-log-check: OK (%s): %d verdict mark(s)" % (adapter, hits))
PY
