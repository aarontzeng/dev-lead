#!/usr/bin/env bash
# Emit the exact launch command for one delegate leg.
#
# Why this is a script and not another paragraph: every launch fact it prints
# was already written down in the matching SKILL.md or references/*-runtime.md,
# and leads composed launch commands from recall anyway -- five wrong launches
# in one measured session (2026-09-08), each contradicted by a line already in
# this repo. Telling the lead to read the runtime file is what was already
# being done. So the command comes out of data/launch.json instead.
#
# Usage:
#   leg-cmd.sh <adapter> <role> --model <model> [--effort <e>] [--target <dir>]
#              [--base <ref>] [--prompt-file <f>] [--run-dir <dir>]
#              [--add-dir <dir> ...] [--timeout <minutes>] [--allow-bash <prefix> ...]
#              [--head <rev>] [--no-triage <reason>] [--check] [--allow-checkout-config]
#
# Not every option applies to every adapter, and one that does not is REFUSED,
# never dropped: --target/--base/--prompt-file only where the adapter's template
# has that slot (--prompt-file: grok; the others read the brief under $RUN_DIR,
# so give them --run-dir), --add-dir only where data/launch.json names the
# adapter's add_dir_flag (cursor), --allow-bash only where the role names
# allow_bash (claude implement).
#
# The brief's name follows the role, matching what the skills write: a review
# leg reads "$RUN_DIR/prompt.md" (the lens), an implement leg "$RUN_DIR/task.md".
# Until 0.6.46 both read prompt.md while every implement skill wrote task.md,
# so a composed implement launch failed its own brief guard.
#
# Prints the command on stdout and the adapter's gotchas on stderr, so
#   eval "$(leg-cmd.sh agy review --model gemini-4-neon-medium --target "$T")"
# stays usable while the warnings still reach a human.
set -euo pipefail

# A refused launch still prints a command, one that fails. Callers run the
# output (`eval "$(leg-cmd.sh ...)"`, or `> cmd.sh` then `bash cmd.sh`), and an
# empty output ran as a success: a peer's launcher recorded rc=0 and an empty
# review.log for a leg that never started (2026-10-30). `false` rather than
# `exit`, for the same reason as the brief guard below: an `exit` inside eval
# would kill an interactive caller's shell. Installed first, so a failure
# before parsing (no lib.sh, no launch data) is covered too; --help exits 0.
trap 'rc=$?; [ "$rc" -eq 0 ] || echo "{ echo '\''leg-cmd: the launch was refused (see the message above); no leg ran'\'' >&2; false; }"' EXIT
# Nothing from the current directory, which may be the checkout under review, is run or imported while composing: an empty or
# relative PATH entry means that directory, and PYTHONPATH often names it (a sitecustomize.py there runs at every start).
unset PYTHONPATH
clean_path=$(IFS=:; set -f; for d in $PATH; do case $d in (/*) printf '%s:' "$d" ;; esac; done)
clean_path=${clean_path%:}
if [ -z "$clean_path" ]; then      # an empty PATH means the current directory to bash
  echo "leg-cmd: PATH has no absolute entry: nothing can be composed safely in the checkout under review" >&2
  exit 1
fi
path_line=''                       # set when PATH is unsafe: the launch then runs in a subshell that starts with it
case ":$PATH:" in
  ":$clean_path:") ;;
  *) echo "leg-cmd: WARNING: PATH has an empty or relative entry. The printed command runs in the checkout under review, where" \
       "that entry finds programs of the checkout first: the command sets PATH without it. Remove it from your own PATH too." >&2
     PATH=$clean_path
     path_line=$(printf 'export PATH=%q' "$clean_path") ;;
esac
here=$(cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}" 2>/dev/null || echo "${BASH_SOURCE[0]}")")" && pwd)
. "$here/lib.sh"
HERE=$here
DATA="${DEV_LEAD_LAUNCH:-$HERE/../data/launch.json}"   # override: test seam only
[ -z "${DEV_LEAD_LAUNCH:-}" ] || echo "leg-cmd: launch data overridden by DEV_LEAD_LAUNCH=$DATA" >&2
[ -f "$DATA" ] || die "cannot find data/launch.json at $DATA"

case "${1:-}" in
  -h|--help)
    # The table is computed from data/launch.json, so it cannot drift from what the
    # launcher really accepts: each option below is refused where the adapter lacks it.
    DATA="$DATA" python3 -c 'import sys; sys.path.pop(0); exec(sys.stdin.buffer.read())' <<'PY'
import json, os
d = json.load(open(os.environ["DATA"], encoding="utf-8"))   # launch.json is UTF-8; Windows defaults to the code page (cp950)
print("leg-cmd.sh <adapter> <role> --model <model> [--effort <e>] [options]   (header of this script has the full usage)\n")
print("%-9s %-10s %-8s %-6s %-14s %-9s %s" % ("adapter", "role", "--target", "--base", "--prompt-file", "--add-dir", "brief / working directory"))
for a, spec in d.items():
    if a.startswith("_"):
        continue
    for role, r in spec["role"].items():
        t = " ".join(r["argv"])
        framed = bool(r.get("prompt_frame"))
        tgt = "yes" if "{TARGET}" in t or framed else "-"
        base = "yes" if "{BASE}" in t or framed else "-"
        pf = "yes" if "{PROMPT_FILE}" in t else "-"
        add = "yes" if spec.get("add_dir_flag") else "-"
        brief = ("--prompt-file" if pf == "yes" else "$RUN_DIR/%s (--run-dir)" % ("task.md" if role == "implement" else "prompt.md"))
        where = ("--target is handed to the CLI" if "{TARGET}" in t
                 else "the command cd's into --target" if tgt == "yes"
                 else "runs in the CALLER's cwd: cd into the target first")
        print("%-9s %-10s %-8s %-6s %-14s %-9s %s; %s" % (a, role, tgt, base, pf, add, brief, where))
print("\nAn option marked '-' is REFUSED for that adapter, never dropped. agy review refuses a git worktree target: freeze with freeze-target.sh --clone.")
print("OpenCode review needs a lock-down config: create RUN_DIR first, then freeze once with --opencode-lockdown --evidence-dir <RUN_DIR/evidence>. A deny-only scaffold cannot launch a review.")
print("--allow-checkout-config omits the checkout configuration check; use only for a checkout the lead trusts.")
print("Fix rounds: put points already rebutted or recorded as known limits in $RUN_DIR/rebutted.md beside the brief; framed legs get them under a do-not-re-raise instruction.")
PY
    exit 0 ;;
esac
[ $# -ge 2 ] || die "usage: leg-cmd.sh <adapter> <role> --model <model> [--effort <e>] [--target <dir>] [--base <ref>] [--prompt-file <f>] [--run-dir <dir>] [--add-dir <dir> ...] [--timeout <minutes>] [--allow-bash <prefix> ...] [--head <rev>] [--no-triage <reason>] [--check] [--allow-checkout-config]  (each option only where the adapter takes it; see the header of this script)"
ADAPTER=$1; ROLE=$2; shift 2

MODEL=""; EFFORT=""; TARGET=""; BASE=""; PROMPT_FILE=""; RUN_DIR_ARG=""; HEAD=""; NO_TRIAGE=""; HEAD_GIVEN=0; NO_TRIAGE_GIVEN=0; CHECK=0; ADD_DIRS=""; ALLOW_BASH=""; ALLOW_CONFIG=0; TIMEOUT=""; TIMEOUT_GIVEN=0
# Every value option checks its value is there before `shift 2`: under
# `set -e`, `shift 2` with one argument left exits 1 with NO message, so a
# trailing `--model` used to end the script silently (found 2026-09-25).
needs_value() { [ $# -ge 2 ] || die "$1 needs a value"; }
while [ $# -gt 0 ]; do
  case "$1" in
    --model)       needs_value "$@"; MODEL=$2; shift 2 ;;
    --effort)      needs_value "$@"; EFFORT=$2; shift 2 ;;
    --target)      needs_value "$@"; TARGET=$2; shift 2 ;;
    --base)        needs_value "$@"; BASE=$2; shift 2 ;;
    --prompt-file) needs_value "$@"; PROMPT_FILE=$2; shift 2 ;;
    --run-dir)     needs_value "$@"; RUN_DIR_ARG=$2; shift 2 ;;
    --head)        needs_value "$@"; HEAD=$2; HEAD_GIVEN=1; shift 2 ;;
    --no-triage)   needs_value "$@"; NO_TRIAGE=$2; NO_TRIAGE_GIVEN=1; shift 2 ;;
    --timeout)     needs_value "$@"; TIMEOUT=$2; TIMEOUT_GIVEN=1; shift 2 ;;
    --add-dir)     [ -n "${2:-}" ] || die "--add-dir needs a directory"
                   case "$2" in -*) die "--add-dir: '$2' starts with '-' and would read as a flag; use ./$2" ;; esac
                   case "$2" in *$'\n'*) die "--add-dir: a directory name may not contain a newline" ;; esac
                   ADD_DIRS="$ADD_DIRS$2"$'\n'; shift 2 ;;
    --allow-bash)  needs_value "$@"
                   case "$2" in *[![:space:]]*) ;; *) die "--allow-bash needs a non-empty command prefix" ;; esac
                   case "$2" in *$'\n'*) die "--allow-bash: a command prefix may not contain a newline" ;; esac
                   # Permission-rule syntax, not command text: inside Bash(<prefix>:*)
                   # a '*' widens the rule (`--allow-bash '*'` matched every command,
                   # found by a review leg 2026-10-01) and a parenthesis ends it.
                   for c in '*' '(' ')'; do
                     case "$2" in *"$c"*) die "--allow-bash: a command prefix may not contain '$c' (permission-rule syntax in Bash(<prefix>:*)); name the literal command" ;; esac
                   done
                   ALLOW_BASH="$ALLOW_BASH$2"$'\n'; shift 2 ;;
    --allow-checkout-config) ALLOW_CONFIG=1; shift ;;
    --check)       CHECK=1; shift ;;
    *) die "unknown option: $1" ;;
  esac
done
[ -n "$MODEL" ] || die "--model is required (there is no safe default; the model IS the cross-family accounting decision)"

# Git Bash would rewrite the paths in PATH_LINE for the Windows Python; bash runs that line, so it stays as it is.
ADAPTER="$ADAPTER" ROLE="$ROLE" MODEL="$MODEL" EFFORT="$EFFORT" TARGET="$TARGET" \
BASE="$BASE" PROMPT_FILE="$PROMPT_FILE" RUN_DIR_ARG="$RUN_DIR_ARG" HEAD="$HEAD" NO_TRIAGE="$NO_TRIAGE" \
HEAD_GIVEN="$HEAD_GIVEN" NO_TRIAGE_GIVEN="$NO_TRIAGE_GIVEN" TIMEOUT="$TIMEOUT" TIMEOUT_GIVEN="$TIMEOUT_GIVEN" \
MSYS2_ENV_CONV_EXCL="PATH_LINE${MSYS2_ENV_CONV_EXCL:+;$MSYS2_ENV_CONV_EXCL}" PATH_LINE="$path_line" \
CHECK="$CHECK" ALLOW_CONFIG="$ALLOW_CONFIG" DATA="$DATA" ADD_DIRS="$ADD_DIRS" ALLOW_BASH="$ALLOW_BASH" HERE="$HERE" python3 -c 'import sys; sys.path.pop(0); exec(sys.stdin.buffer.read())' <<'PY'
import json, os, re, shlex, sys

# One absolute --target for everything below: the gate reads HEAD with
# `git -C`, while the emitted command `cd`s (or passes -C) -- a relative path
# would be re-resolved by the caller's shell (CDPATH, another cwd, `cd -`) and
# could land in a tree other than the one the triage record was checked for.
if os.environ.get("TARGET"):
    os.environ["TARGET"] = os.path.abspath(os.environ["TARGET"])
d = json.load(open(os.environ["DATA"], encoding="utf-8"))   # launch.json is UTF-8; Windows defaults to the code page (cp950)
a, role = os.environ["ADAPTER"], os.environ["ROLE"]
if a not in d or a.startswith("_"):
    sys.exit("leg-cmd: unknown adapter %r (have: %s)"
             % (a, ", ".join(k for k in d if not k.startswith("_"))))
spec = d[a]
if role not in spec["role"]:
    sys.exit("leg-cmd: adapter %r has no role %r (have: %s)"
             % (a, role, ", ".join(spec["role"])))

eff = spec["effort"]
# The mechanism that governs THIS role -- roster.py's rule, imported rather
# than copied (applies_to_role scopes it; another role follows its argv).
import importlib.util as _ilu_m
_rspec = _ilu_m.spec_from_file_location("dev_lead_roster_mech", os.path.join(os.environ["HERE"], "roster.py"))
_rmod = _ilu_m.module_from_spec(_rspec)
_rspec.loader.exec_module(_rmod)
mech = _rmod.mechanism_for_role(eff, role, spec["role"][role].get("argv"))
effort = os.environ.get("EFFORT", "")

# The whole point: refuse the spellings that were actually got wrong. The
# DECISION is roster.py's effort_flag_refusal (one copy, since 0.6.49; the
# if/elif here used to mirror it and the docstring said so); what this script
# adds is the hint that gets the caller to the right spelling. An
# unrecognised mechanism is refused too: the guardrails did not run, so the
# command below would be unvalidated.
reason = _rmod.effort_flag_refusal(a, role, effort)
if reason:
    hints = {
        "model_suffix": ".\n  drop --effort and use one of: %s" % ", ".join(eff.get("examples", [])),
        "config_only": ".\n  it reads %s from %s -- read that file and REPORT the value, do not assert one."
                       % (eff.get("config_key"), eff.get("config_file")),
        "flag": " (it becomes %s); examples: %s"
                % (eff.get("flag_hint") or (eff.get("flag_by_role") or {}).get(role, eff.get("flag", "--effort")),
                   ", ".join(eff.get("examples", []))),
        "none": " (its CLI default applies; see data/launch.json); --model selects the tier",
    }
    if mech == "flag" and effort:
        # A word outside a closed vocabulary (0.6.56): the refusal already
        # names every word the CLI accepts.
        sys.exit("leg-cmd: %s" % reason)
    sys.exit("leg-cmd: %s%s" % (reason, hints.get(mech, " -- refusing to emit an unvalidated command")))

# A model id whose provider prefix is missing is accepted by the CLI and then
# fails SERVER-side -- `UnknownError: Unexpected server error`, step=0, nothing
# read. That is indistinguishable from an outage, and it cost a live 4-leg round
# on 2026-09-14: the leg was declared dead, retried, declared a pool outage,
# substituted with another family, and written up in the journal as a provider
# failure. The identical model worked with no -m at all (it was the default).
#
# What this checks is that a provider is PRESENT, not that it is the default
# one. The first version tested `startswith(model_prefix)`, which treated
# `opencode/` as the ONLY legal provider -- so it refused every id from every
# other provider the same CLI serves (measured 2026-09-15: `opencode models`
# lists 369 openrouter ids, 38 google, 7 opencode -- the guard rejected 98% of
# the catalogue), and it told the caller to fix it by PREPENDING, which yields
# `opencode/openrouter/nvidia/...` -- an id that exists nowhere. Following that
# advice cost three launches and produced exactly the `UnknownError` this guard
# was written to prevent: it manufactured an instance of the failure it exists
# to remove. It also blocked this account's own standing default
# (`openrouter/nvidia/nemotron-3.5-lightning:free`, set 2026-09-14) one day
# after that default was chosen. model_prefix is now only the provider
# SUGGESTED when the id carries no provider at all.
prefix = spec.get("model_prefix")
_m = os.environ["MODEL"]
if prefix and ("/" not in _m or not all(_m.split("/"))):
    _why = ("it has no provider segment" if "/" not in _m
            else "it has an EMPTY path segment (%r)" % _m)
    sys.exit("leg-cmd: %s needs a provider-qualified model id "
             "(<provider>/<model>).\n"
             "  you passed %r -- %s.\n"
             "  e.g. %r, or any id `%s models` lists; ids from other providers "
             "(openrouter/..., google/...) are passed through unchanged.\n"
             "  a bare name is accepted by the CLI and fails server-side as "
             "UnknownError with step=0, which reads like an outage, not like a "
             "bad argument."
             % (a, _m, _why, prefix + _m, spec["cli"]))

r = spec["role"][role]
BRIEF = '"$RUN_DIR/%s"' % ("task.md" if role == "implement" else "prompt.md")
BRIEF_ARG = '"$(cat %s)"' % BRIEF
class Owned(str):
    """A token the TEMPLATE wrote, by provenance and not by value: a caller's --model that happens to spell one is plain text."""
subst = {"{MODEL}": os.environ["MODEL"], "{EFFORT}": effort,
         "{TARGET}": os.environ.get("TARGET", ""), "{BASE}": os.environ.get("BASE", ""),
         "{PROMPT_FILE}": os.environ.get("PROMPT_FILE", "")}
argv, missing = [], set()
for tok in r["argv"]:
    if tok == "{PROMPT}":
        argv.append(Owned(BRIEF_ARG) if r["prompt_delivery"] == "argv" else tok)
        continue
    if tok.startswith("$RUN_DIR/") and not any(k in tok for k in subst):
        argv.append(Owned(tok))
        continue
    for k, v in subst.items():
        if k in tok:
            if not v:
                # The accepted spelling is the FLAG, not the placeholder key:
                # {PROMPT_FILE} -> --prompt-file. Telling the caller to pass
                # --prompt_file earned them "unknown option: --prompt_file" on
                # the very next line, and the failure path is where a wrong
                # instruction costs the most.
                missing.add(k.strip("{}").lower().replace("_", "-"))
            tok = tok.replace(k, v)
    argv.append(tok)
if missing:
    sys.exit("leg-cmd: missing required value(s): %s (pass --%s)"
             % (", ".join(sorted(missing)), " --".join(sorted(missing))))

# A value the caller supplied that this template never consumes is dropped
# silently, and the caller then believes it took effect. For --target that is a
# freeze-discipline hole: the emitted command runs in the lead's cwd, not the
# frozen worktree the lead thinks they pinned.
template = " ".join(r["argv"])
if r.get("prompt_frame"):
    # The framing builder consumes the base and reads HEAD from the target.
    template += " {BASE} {TARGET}"
    lacking = [f for f in ("base", "target") if not os.environ.get(f.upper())]
    if lacking:
        sys.exit("leg-cmd: %s/%s frames its brief with the base revision and the "
                 "frozen target -- pass %s" % (a, role, " ".join("--" + f for f in lacking)))
    # The framed prompt and the review are written under RUN_DIR; inside the
    # frozen target they would dirty the tree the review is certified against.
    _rd, _tg = os.environ.get("RUN_DIR_ARG", ""), os.environ.get("TARGET", "")
    if _rd and _tg:
        _rd, _tg = os.path.realpath(_rd), os.path.realpath(_tg)
        if _rd == _tg or _rd.startswith(_tg.rstrip(os.sep) + os.sep):
            sys.exit("leg-cmd: --run-dir %s is inside --target %s; the review would "
                     "write into the frozen tree -- use a run directory outside it" % (_rd, _tg))
# agy runs git sandboxed and can see only the --add-dir trees. A git WORKTREE target has
# a one-line `.git` pointer file into the main repo's .git/worktrees/, outside them, so
# every git call of the review fails with "not a git repository" (agy 1.4.2, measured
# 2026-10-18) and the leg reviews without its history -- or, once a read is denied,
# returns nothing. A self-contained clone is what it can read.
if a == "agy" and role == "review" and os.environ.get("TARGET") \
        and os.path.isfile(os.path.join(os.environ["TARGET"], ".git")):
    sys.exit("leg-cmd: --target %s is a git worktree (its .git is a pointer file outside "
             "the directories agy may read), so agy cannot run git there.\n"
             "  freeze a self-contained clone instead: "
             "%s <repo> <sha> <dest> --clone"
             % (os.environ["TARGET"], os.path.join(os.environ["HERE"], "freeze-target.sh")))
for flag, ph in (("target", "{TARGET}"), ("base", "{BASE}"),
                 ("prompt-file", "{PROMPT_FILE}")):
    val = os.environ.get(flag.replace("-", "_").upper(), "")
    if val and ph not in template:
        if flag == "prompt-file":
            brief = "$RUN_DIR/%s" % ("task.md" if role == "implement" else "prompt.md")
            sys.exit("leg-cmd: --prompt-file was given but %s/%s has no %s in its template, "
                     "so it would be silently dropped.\n"
                     "  this adapter reads its brief from %s; pass --run-dir."
                     % (a, role, ph, brief))
        sys.exit("leg-cmd: --%s was given but %s/%s has no %s in its template, "
                 "so it would be silently dropped.\n"
                 "  this adapter runs in the CALLER's cwd -- cd into the frozen "
                 "worktree yourself and assert HEAD before launching."
                 % (flag, a, role, ph))

# Same rule as the loop above, different shape: --run-dir has no placeholder to
# look for, because it is consumed only when the brief actually travels through
# $RUN_DIR. An adapter whose prompt_delivery is "prompt_file" reads its brief
# from --prompt-file, so a --run-dir passed there is precisely the silent drop
# that loop exists to refuse. Found by a review leg 2026-09-15, and the shape is
# worth naming: the rule was already here, and the new flag simply was not added
# to it -- the same sibling-miss that put this whole change in review.
if os.environ.get("RUN_DIR_ARG") and r["prompt_delivery"] == "prompt_file":
    sys.exit("leg-cmd: --run-dir was given but %s/%s reads its brief from "
             "--prompt-file, so RUN_DIR would be silently dropped.\n"
             "  give this adapter the brief with --prompt-file instead."
             % (a, role))

# Context outside the target (a peer session, 2026-09-22): a brief that points a
# leg at design docs or a sibling repo needs that directory readable. cursor
# takes `--add-dir` (probed 2026-09-22 in `--mode ask`: a file there was read);
# an adapter without an add_dir_flag REFUSES rather than dropping the value --
# for opencode that matters most, because a read outside its cwd is
# auto-rejected headless when external_directory is left at `ask` (the
# review config denies it, which returns an error instead) and the leg then
# ends with empty output, looking like a clean run. Inserted before the prompt, after every flag the template sets.
add_dirs = [x for x in os.environ.get("ADD_DIRS", "").split("\n") if x]
if add_dirs:
    flag = spec.get("add_dir_flag")
    if not flag:
        sys.exit("leg-cmd: --add-dir was given but %s has no add-dir flag in "
                 "data/launch.json, so it would be silently dropped.\n  %s"
                 % (a, spec.get("add_dir_note",
                                "put the context inside the directory the leg runs in.")))
    at = next((i for i, t in enumerate(argv) if isinstance(t, Owned) and t == BRIEF_ARG), len(argv))
    extra = []
    for d_ in add_dirs:
        extra += [flag, d_]
    argv[at:at] = extra

# Shell commands a write delegate's permission mode does not cover. claude
# implement, measured 2026-10-01 (2.1.286): acceptEdits in -p mode ran no shell
# at all -- not a test, not py_compile, not git status -- because nothing can
# answer its approval prompt. Each --allow-bash prefix becomes one
# `--allowedTools "Bash(<prefix>:*)"` entry after the role's defaults (git
# status/diff/log -- not a sandbox: diff and log write a file with --output).
# A role without allow_bash REFUSES the option rather than dropping it, and
# there is deliberately no "allow every command" spelling (a prefix with '*',
# '(' or ')' is refused above). Appended after every other token:
# --allowedTools takes several values, so a prompt placed after it would be
# read as one more tool.
allow_bash = [x for x in os.environ.get("ALLOW_BASH", "").split("\n") if x]
bash_spec = r.get("allow_bash")
if allow_bash and not bash_spec:
    sys.exit("leg-cmd: --allow-bash was given but %s/%s has no allow_bash in data/launch.json, "
             "so it would be silently dropped" % (a, role))
if bash_spec:
    for prefix in dict.fromkeys(list(bash_spec.get("default") or []) + allow_bash):
        argv += [bash_spec["flag"], "Bash(%s:*)" % prefix]

# Quote EVERYTHING the caller supplied. The output is documented for
# `eval "$(leg-cmd.sh ...)"`, so a token carrying a backtick, $(), ; or |
# is executed by the caller -- and quoting only tokens that contain a SPACE
# lets every one of those through. Measured 2026-09-08 on this very script:
# `--model 'x`+chr(96)+'id'+chr(96)+'y'` rendered unquoted.
# The two exceptions are strings this script emits itself and means as shell.
# A template token under $RUN_DIR (codex review's -o file) is ours too, and must
# expand: single-quoting it would write to a file literally named $RUN_DIR/...
# Only a token the TEMPLATE wrote (not one built from --model, --effort, --target ...) may expand: a model id such as
# '$RUN_DIR/$(cmd)' used to reach the caller's eval as a command substitution.
def _emit(t):
    if isinstance(t, Owned):
        if t.startswith("$RUN_DIR/") and "'" not in t and '"' not in t:
            return '"%s"' % t
        return t
    return shlex.quote(t)
# A framed leg reads the FRAMED prompt where the bare brief would go. Swapped here, on the TOKEN the template wrote, and not
# by a text replace over the finished command: that replace also rewrote any caller text (a --model, a --target path)
# that happened to contain the same characters.
if r.get("prompt_frame") and r["prompt_delivery"] == "argv":
    argv = [Owned('"$(cat "$RUN_DIR/framed-prompt.md")"') if (isinstance(t, Owned) and t == BRIEF_ARG) else t for t in argv]
cli = r.get("cli", spec["cli"])
cmd = cli + " " + " ".join(_emit(t) for t in argv)
if r.get("isolated_home"):
    # opencode review (launch.json gotchas, 2026-12-11): a run that attaches to the shared background service takes
    # the user's config -- MCP servers with their credentials, plugins, skills -- whatever its own environment says.
    # --standalone starts a private server, and HOME / XDG_CONFIG_HOME on an empty directory give it no user layer;
    # data, cache and state stay the caller's so auth and the model cache still work. The check before the run
    # (check-opencode-lockdown.py --home) refuses a home that holds anything.
    if not (r.get("requires_lockdown") and r.get("prompt_frame")):
        sys.exit("leg-cmd: %s %s is isolated_home without the lock-down check that creates and checks the home "
                 "(requires_lockdown with prompt_frame; data/launch.json)" % (a, role))
    if "--standalone" not in r["argv"]:
        sys.exit("leg-cmd: %s %s must run --standalone (data/launch.json): attached to the background service it "
                 "takes the user's config, MCP servers included" % (a, role))
    _home = os.path.expanduser("~")
    # an absolute value outside the target only: a relative one would resolve inside the frozen target, where the leg
    # runs, and so would one that points into it (auth read from, and cache written into, the tree under review); the
    # XDG spec ignores relative values too. Anything else falls back to the default under HOME.
    _tgt = os.path.realpath(os.environ.get("TARGET") or "/nonexistent-target") + os.sep

    def _xdg(v, d):
        val = os.environ.get(v) or ""
        if os.path.isabs(val) and not (os.path.realpath(val) + os.sep).startswith(_tgt):
            return val
        return os.path.join(_home, d)
    _real = {v: _xdg(v, d) for v, d in
             (("XDG_DATA_HOME", ".local/share"), ("XDG_CACHE_HOME", ".cache"), ("XDG_STATE_HOME", ".local/state"))}
    cmd = ('env HOME="$RUN_DIR/opencode-home" XDG_CONFIG_HOME="$RUN_DIR/opencode-home/.config" '
           + " ".join("%s=%s" % (v, shlex.quote(p)) for v, p in _real.items()) + " " + cmd)
# Windows: a CLI installed as a .cmd/.bat shim runs through cmd.exe, which ends an argument at its
# first newline -- an argv-delivered prompt reached cursor as one line and the run billed like a full
# leg (a peer, 2026-10-31: 33k in / 4k out for a non-review). The .ps1 shim beside it, run by pwsh,
# keeps the prompt whole, so that is what is emitted; with no .ps1 or no pwsh the launch is refused.
# Windows only (a Windows or MSYS/Git-Bash Python): elsewhere a stray .cmd on PATH is never what
# the shell runs. DEV_LEAD_LEG_WINDOWS=1 is a test seam, like DEV_LEAD_LAUNCH.
_seam = os.environ.get("DEV_LEAD_LEG_WINDOWS")
windows = (_seam == "1" if _seam in ("0", "1")
           else sys.platform in ("win32", "cygwin", "msys") or bool(os.environ.get("MSYSTEM")))
# Windows refuses a command line past 32767 UTF-16 units ("Argument list too long"; a 59 KB prompt, 2026-11-06) while the wrapper
# still exited 0. scripts/argv-size.py measures what is really sent -- UTF-16 units after the argument quoting, plus the rest of the
# command -- so a Chinese brief is not refused for its UTF-8 bytes and a quote-dense one is not passed on its raw size.
_WIN_MARGIN = 1500    # units for what the shell variables in the command expand to (RUN_DIR, TARGET ...)

def _win_argv_brief_guard(shell_path, rest_of_command):
    # One link in the emitted && chain. shell_path is a shell word this script already quoted. The { } is a single command,
    # and a non-zero exit (too long, or unreadable) stops the chain before the paid CLI.
    return ('{ python3 -I %s %s %d || false; }'
            % (shlex.quote(os.path.join(os.environ["HERE"], "argv-size.py")), shell_path,
               len(rest_of_command.encode("utf-16-le")) // 2 + _WIN_MARGIN))
if windows and r["prompt_delivery"] == "argv" and re.fullmatch(r"[A-Za-z0-9._-]+", cli):
    # not shutil.which: on Windows it looks in the current directory first, and a cursor leg is composed IN the
    # checkout under review, where a planted cursor-agent.cmd or pwsh.exe would be what the lead then runs
    if os.environ["HERE"] not in sys.path:
        sys.path.insert(0, os.environ["HERE"])
    from _common import windows_which
    found = windows_which(cli, plain=True)
    shim = None
    if found:
        low = found.lower()
        if low.endswith((".cmd", ".bat")):
            shim = found
        elif not os.path.splitext(found)[1]:
            # an extensionless sh wrapper beside a .cmd (an npm-style install) may hand the prompt to that
            # .cmd; a real .exe the shell runs directly is left alone
            shim = next((found + e for e in (".cmd", ".bat") if os.path.isfile(found + e)), None)
    if shim:
        found = shim
        ps1 = os.path.splitext(found)[0] + ".ps1"
        pwsh = windows_which("pwsh", plain=True)
        if not (os.path.isfile(ps1) and pwsh):
            sys.exit("leg-cmd: %s resolves to %s, and cmd.exe cuts an argument at its first newline, so the "
                     "multi-line prompt would arrive as one line (and still be billed); install PowerShell 7 "
                     "(pwsh) and keep the %s shim beside it, which this launcher then uses instead"
                     % (cli, found, os.path.basename(ps1)))
        pwsh = shlex.quote(pwsh.replace("\\", "/"))
        cmd = "%s -NoProfile -NonInteractive -File %s %s" % (
            pwsh, shlex.quote(ps1), " ".join(_emit(t) for t in argv))
    if a == "cursor":
        if shim:
            # a .cmd/.ps1 shim already goes through pwsh: the wrapper clears SHELL and MSYSTEM first
            cmd = "%s -NoProfile -NonInteractive -File %s %s %s" % (
                pwsh, shlex.quote(os.path.join(os.environ["HERE"], "cursor-windows.ps1")),
                shlex.quote(ps1), " ".join(_emit(t) for t in argv))
        else:
            # an extensionless sh file or an .exe is run by Git Bash itself; pwsh cannot run a sh script
            cmd = "env -u SHELL -u MSYSTEM " + cmd
# A wall-clock cap on the PAID command (not on the framing builder or the lockdown check before it): the number
# comes from data/launch.json (adapter default per role, then the first matching override), --timeout beats it for
# one launch and --timeout 0 emits no cap. with-timeout.py rather than coreutils `timeout`: macOS has none, the
# whole process tree must die, and a bare rc=124 beside an empty log is what read as a hung leg on 2026-11-06.
def _fmt_min(v):
    return ("%d" % v) if float(v).is_integer() else ("%g" % v)
def _resolve_timeout():
    import fnmatch
    # one validator for the flag, the wrapper and the data file, so none of them can disagree about what a number of minutes is
    import importlib.util as _ilu_t
    _tspec = _ilu_t.spec_from_file_location("dev_lead_with_timeout", os.path.join(os.environ["HERE"], "with-timeout.py"))
    _tmod = _ilu_t.module_from_spec(_tspec)
    _tspec.loader.exec_module(_tmod)
    def _data_minutes(value, where):
        try:
            v = _tmod.parse_minutes(str(value))
        except ValueError as exc:
            sys.exit("leg-cmd: data/launch.json %s is not a usable cap: %s" % (where, exc))
        if v == 0:
            sys.exit("leg-cmd: data/launch.json %s is 0; write null (with a no_cap reason) for no cap" % where)
        return v
    if os.environ.get("TIMEOUT_GIVEN") == "1":
        raw = os.environ.get("TIMEOUT", "")
        try:
            v = _tmod.parse_minutes(raw)
        except ValueError as exc:
            sys.exit("leg-cmd: --timeout (0 for no cap): %s" % exc)
        return (None, "--timeout 0: no cap") if v == 0 else (v, "--timeout %s" % _fmt_min(v))
    t = spec.get("timeout")
    if not t:
        return None, "data/launch.json declares no timeout for %s" % a
    for o in t.get("overrides") or []:
        if o.get("role") and o["role"] != role:
            continue
        if not fnmatch.fnmatchcase(os.environ["MODEL"], o["model"]):
            continue
        if o.get("effort") and o["effort"] != effort:
            continue
        return _data_minutes(o["minutes"], "%s timeout override %s" % (a, o["model"])), "data/launch.json %s timeout override %s%s (%s)" % (
            a, o["model"], (" effort " + o["effort"]) if o.get("effort") else "", o.get("why", "no reason recorded"))
    if t.get(role) is None:
        # a launcher that returns before the work ends (codex implement: `task --background`) has nothing a wall-clock
        # cap could stop; the lint rule requires the reason, and it is printed so nobody believes a cap is running.
        # (After the overrides, so a model-specific cap someone adds still applies.)
        return None, "no cap on %s %s: %s" % (a, role, (t.get("no_cap") or {}).get(role, "data/launch.json sets none"))
    return _data_minutes(t[role], "%s timeout.%s" % (a, role)), "data/launch.json %s %s default" % (a, role)
_mins, _src = _resolve_timeout()
if _mins:
    cmd = "python3 -I %s %s --label %s --source %s -- %s" % (
        shlex.quote(os.path.join(os.environ["HERE"], "with-timeout.py")), _fmt_min(_mins),
        shlex.quote("%s %s %s" % (a, role, os.environ["MODEL"])), shlex.quote(_src), cmd)
    print("# timeout: %s min (%s); raise it for this launch with --timeout <minutes>, 0 for none" % (_fmt_min(_mins), _src),
          file=sys.stderr)
else:
    print("# timeout: none (%s)" % _src, file=sys.stderr)

frame = r.get("prompt_frame")
if r.get("requires_lockdown") and not frame:
    sys.exit("leg-cmd: %s/%s sets requires_lockdown without prompt_frame; the check rides on the framed command, "
             "so this launch would run unchecked" % (a, role))
if frame:
    # The brief is a LENS: wrap it in this adapter's framing first, then hand
    # the leg the FRAMED prompt, the same way it would have read the brief. The
    # builder refuses an empty lens, an unknown placeholder or an unreadable
    # HEAD, and the && stops the paid run.
    # Points settled in earlier rounds ride along when the lead wrote them
    # (review-prompt.py ignores a missing file).
    builder = "python3 -I %s --adapter %s --base %s --target %s --rebutted \"$RUN_DIR/rebutted.md\"" % (
        shlex.quote(os.path.join(os.environ["HERE"], frame)), shlex.quote(a),
        shlex.quote(os.environ.get("BASE", "")), shlex.quote(os.environ.get("TARGET", "")))
    if r.get("prompt_evidence"):
        # A leg that cannot run git reads the diff and the base-side files the
        # builder materializes here -- under RUN_DIR, never in the frozen tree.
        builder += ' --evidence "$RUN_DIR/evidence"'
    if r["prompt_delivery"] != "argv":
        cmd += ' < "$RUN_DIR/framed-prompt.md"'
    if "{TARGET}" not in " ".join(r["argv"]):
        # The leg runs in its cwd (opencode). The frame names BASE..HEAD of the
        # --target, so the leg must run THERE, not wherever the lead happens to
        # be: a subshell, so the caller's own cwd is left alone under eval.
        cmd = "( cd %s && %s )" % (shlex.quote(os.environ.get("TARGET", "")), cmd)
    # Windows passes an argv brief as one command-line argument and refuses the
    # launch past ~32 KB (`Argument list too long`, a 59 KB prompt, 2026-11-06),
    # while the wrapper still exits 0. The framed prompt is the argument, and it
    # is larger than the lens, so measure framed-prompt.md AFTER the builder
    # writes it -- between the builder and the CLI, not on the lens.
    if windows and r["prompt_delivery"] == "argv":
        cmd = '%s < %s > "$RUN_DIR/framed-prompt.md" && %s && %s' % (
            builder, BRIEF, _win_argv_brief_guard('"$RUN_DIR/framed-prompt.md"', cmd), cmd)
    else:
        cmd = '%s < %s > "$RUN_DIR/framed-prompt.md" && %s' % (builder, BRIEF, cmd)
    if r.get("requires_lockdown"):
        # opencode's read-only boundary is a file in the target, not a mode; a launch
        # without it runs as the build agent (edit and bash open). Checked when the
        # command RUNS, in the tree the leg will use, and a failure stops the paid run.
        cmd = "python3 -I %s %s%s && %s" % (
            shlex.quote(os.path.join(os.environ["HERE"], "check-opencode-lockdown.py")),
            shlex.quote(os.environ.get("TARGET", "")) + (' "$RUN_DIR/evidence"' if r.get("prompt_evidence") else ""),
            ' --home "$RUN_DIR/opencode-home"' if r.get("isolated_home") else "", cmd)
        if r.get("isolated_home"):
            cmd = 'mkdir -p "$RUN_DIR/opencode-home/.config" && ' + cmd
elif r["prompt_delivery"] == "stdin":
    cmd += ' < %s' % BRIEF


# Review launches must be tied to a triage record for the exact commit. The
# lookup is deliberately here, after every existing argument refusal and just
# before output: an invalid launch must keep its established diagnostic.
def _triage_gate():
    head_given = os.environ.get("HEAD_GIVEN") == "1"
    skip_given = os.environ.get("NO_TRIAGE_GIVEN") == "1"
    if role != "review":
        if head_given or skip_given:
            bad = "--head" if head_given else "--no-triage"
            sys.exit("leg-cmd: %s is only valid for the review role" % bad)
        return
    if skip_given:
        reason = os.environ.get("NO_TRIAGE", "")
        if not reason.strip() or reason.startswith("-"):
            sys.exit("leg-cmd: --no-triage needs a non-empty reason that does not start with '-'")

    import importlib.util as _ilu_triage
    from datetime import datetime, timezone
    from pathlib import Path

    here = os.environ["HERE"]
    if here not in sys.path:
        sys.path.insert(0, here)
    spec = _ilu_triage.spec_from_file_location("dev_lead_triage_gate", os.path.join(here, "triage.py"))
    triage = _ilu_triage.module_from_spec(spec)
    spec.loader.exec_module(triage)
    # A target-owning adapter reviews its target; every other adapter reviews
    # the caller's cwd. --head is an assertion about that same directory, not
    # a substitute commit identity that could authorize another worktree.
    repo = Path(os.environ.get("TARGET") or os.getcwd())
    try:
        head = triage._git(repo, "rev-parse", "--verify", "HEAD").strip()
    except triage.InputError:
        sys.exit("leg-cmd: cannot read the reviewed HEAD in %s; cd into the frozen worktree "
                 "(adapters without --target run in the caller's cwd) or pass --target where this adapter takes it"
                 % repo)
    if head_given:
        try:
            asserted = triage._git(repo, "rev-parse", "--verify",
                                   os.environ.get("HEAD", "") + "^{commit}").strip()
        except triage.InputError:
            sys.exit("leg-cmd: cannot resolve --head %r in %s" % (os.environ.get("HEAD", ""), repo))
        if asserted != head:
            sys.exit("leg-cmd: --head assertion %s does not match reviewed HEAD %s in %s"
                     % (asserted, head, repo))
    print("# triage checked HEAD %s" % head, file=sys.stderr)

    if skip_given:
        skip = {"sha": head, "adapter": a, "model": os.environ["MODEL"], "role": role,
                "reason": os.environ["NO_TRIAGE"],
                "recorded_at": datetime.now(timezone.utc).isoformat()}
        destination = triage.records_path() / "skips.jsonl"
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(skip, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            sys.exit("leg-cmd: cannot record --no-triage at %s: %s" % (destination, exc))
        print("# triage SKIPPED for %s: %s" % (head, skip["reason"]), file=sys.stderr)
        return

    rules_path = triage.triage_path()
    if not rules_path.is_file():
        sys.exit("leg-cmd: triage rules file is missing: %s\n"
                 "  run triage.py init (then edit it), then triage.py scope --base <base> --target <frozen dir>, "
                 "or --no-triage '<reason>'" % rules_path)
    record_path = triage.records_path() / (head + ".json")
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit("leg-cmd: no triage record for %s\n"
                 "  run triage.py scope --base <base> --target <frozen dir> (or triage.py change <number>), "
                 "or --no-triage '<reason>'; going below the triage suggestion needs the owner's word and the reason is recorded."
                 % head)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        sys.exit("leg-cmd: cannot read triage record %s: %s" % (record_path, exc))
    if not isinstance(record, dict):
        sys.exit("leg-cmd: triage record %s must be a JSON object" % record_path)
    required = ("risk_floor", "min_review_legs", "lenses", "recorded_at")
    missing_record = [key for key in required if key not in record]
    if missing_record:
        sys.exit("leg-cmd: triage record %s lacks %s" % (record_path, ", ".join(missing_record)))
    record_base = record.get("base")
    # null: a change record with no parent commit to compare against (a root
    # patch set, or a skip that never computed one) -- like a record without
    # the key, which is what change records were until 0.6.56.
    if record_base is not None and not (isinstance(record_base, str) and len(record_base) == 40
                                 and all(c in "0123456789abcdef" for c in record_base)):
        sys.exit("leg-cmd: triage record %s has a malformed base %r; re-run triage" % (record_path, record_base))
    launch_base = os.environ.get("BASE", "")
    if launch_base and record_base:
        try:
            resolved_base = triage._git(repo, "rev-parse", "--verify", launch_base + "^{commit}").strip()
        except triage.InputError:
            sys.exit("leg-cmd: cannot resolve --base %r in %s" % (launch_base, repo))
        if resolved_base != record_base:
            # a fix-round record is replaced only by a scope that names its --fix-of again
            record_fix = record.get("fix") if isinstance(record.get("fix"), dict) else {}
            if record.get("mode") == "change":
                # a Gerrit change's record is remade the way it was made: a WIP change
                # triaged with --include-wip, or one replayed --as-of-ps, keeps that flag
                number = record.get("change")
                if not re.fullmatch(r"[0-9]+", str(number or "")):      # ASCII, as triage.py change takes it
                    sys.exit("leg-cmd: triage record %s is a change record without its change number, and its "
                             "base %s does not match launch base %s; run triage.py change with the Gerrit "
                             "change's number" % (record_path, record_base, resolved_base))
                remake = "triage.py change " + shlex.quote(str(number))
                if record.get("wip") and not record.get("skip"):
                    remake += " --include-wip"
                rules = record.get("rules") if isinstance(record.get("rules"), dict) else {}
                if rules.get("as_of_patch_set") is not None:
                    remake += " --as-of-ps " + shlex.quote(str(rules["as_of_patch_set"]))
                sys.exit("leg-cmd: triage record base %s does not match launch base %s in %s; run %s"
                         % (record_base, resolved_base, repo, remake))
            again = ""
            if record_fix.get("of"):
                again = " --fix-of=" + shlex.quote(str(record_fix["of"]))
                for flag, key in (("--fix-tested", "evidence"), ("--blocker", "blocker")):
                    if isinstance(record_fix.get(key), str) and record_fix[key]:
                        # --flag=value: a value that starts with '-' is not taken for an option
                        again += " %s=%s" % (flag, shlex.quote(record_fix[key]))
            sys.exit("leg-cmd: triage record base %s does not match launch base %s in %s; run "
                     "triage.py scope --base %s --target %s%s"
                     % (record_base, resolved_base, repo, shlex.quote(resolved_base), shlex.quote(str(repo)), again))
    lens_entries = record["lenses"] if isinstance(record.get("lenses"), list) else []
    lenses = ", ".join(str(item.get("name")) for item in lens_entries if isinstance(item, dict)) or "(none)"
    fix = record.get("fix") if isinstance(record.get("fix"), dict) else None
    if fix:
        lenses += " fix=round %s %s" % (fix.get("round"), fix.get("rung"))
    print("# triage %s risk=%s min_review_legs=%s lenses=%s recorded_at=%s"
          % (head[:12], record["risk_floor"], record["min_review_legs"], lenses, record["recorded_at"]),
          file=sys.stderr)
    try:
        current, raw, path = triage.load_config(rules_path)
    except triage.InputError as exc:
        print("# triage WARNING: cannot compare current rules (%s); re-run triage" % exc, file=sys.stderr)
        return
    rules = record.get("rules")
    if (rules.get("sha256") if isinstance(rules, dict) else None) != triage.rules_identity(current, raw, path)["sha256"]:
        print("# triage WARNING: rules changed since this record; re-run triage", file=sys.stderr)


_triage_gate()

w = sys.stderr
print("# adapter %s / role %s   (data/launch.json, verified %s)" % (a, role, spec["verified"]), file=w)
# The effort block is ADAPTER-scoped but may describe ONE role: an adapter
# that declares applies_to_role carries an implement_note for its other role
# (pre-0.6.28 codex was the first; claude did the same from 0.6.35 to 0.6.55,
# while its implement took no effort). Printing the review note under implement
# told the caller the opposite of the command beneath it. This `applies` test
# is display-only; the launch decision above goes through
# roster.mechanism_for_role.
applies = role == eff.get("applies_to_role", role)
# A config_only adapter's effort comes from a file on THIS machine, so the
# roster can only declare it. Print what is actually in force, or the lead
# reads the roster and believes a number the run will not use (measured on a
# peer's machine 2026-09-23: roster medium, config high, a round ran high).
# The reader is roster.py's, imported rather than copied: two parsers of one
# file drift, and a review leg broke both copies the day they were written.
if eff["mechanism"] == "config_only" and applies:
    import importlib.util as _ilu
    _spec = _ilu.spec_from_file_location(
        "dev_lead_roster", os.path.join(os.environ["HERE"], "roster.py"))
    _roster = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_roster)
    _key = eff.get("config_key", "")
    _cfg = eff.get("config_file", "")
    _in_force = _roster.read_config_value(_cfg, _key)
    print("# effort IN FORCE on this machine: %s (%s %s) -- the roster can only "
          "declare it; to pin one per call use `codex exec -c %s=<effort>` "
          "(references/codex-runtime.md); to change the machine, /dev-lead:config "
          "offers `roster.py config-effort` on your explicit yes, with a backup."
          % (_in_force or "not set", os.path.expanduser(_cfg), _key, _key), file=w)
note = eff.get("note", "") if applies else eff.get("implement_note", eff.get("note", ""))
print("# effort: %s -- %s" % (mech, note.split(".")[0]), file=w)
if bash_spec and not allow_bash:
    print("# no --allow-bash: the delegate may run only %s -- pass the repo's test command "
          "(e.g. --allow-bash 'python3 -m pytest') or it cannot run a single test"
          % ", ".join(bash_spec.get("default") or []), file=w)
# ADAPTER-wide, and said so: gotchas carry no role field in launch.json, so
# some are review-path facts printed under an implement launch. Labelling
# the scope costs a word; giving them a role costs a data-model change.
for g in spec.get("gotchas", []):
    print("# gotcha (adapter-wide, may not apply to this role): %s" % g, file=w)
if spec.get("not_flags") and applies:
    # Gated on the same accessor: codex's not_flags are review-path facts
    # ("--help" is prompt text to `adversarial-review`, "--effort" to the review
    # path), and printing them under implement contradicted the emitted argv.
    print("# NOT flags on this path (they are parsed as prompt text): %s"
          % " ".join(spec["not_flags"]), file=w)

# The emitted command reads the brief from a path the CALLER owns, and the four
# adapters fail differently when it is empty or missing: agy says `error: empty
# prompt` and cursor `No prompt provided`, both loud; opencode's redirect dies
# before an output file exists, which reads as a path bug; and codex RUNS
# ANYWAY -- its review path has --base/--scope branch to work from, so an empty
# brief returns a plausible general review carrying none of the lens the lead
# asked for. That last one is the expensive shape: a leg that looks like it
# worked is the false green the four-leg method exists to prevent. One assertion
# in front of the command blocks all four mechanically.
#
# Chained with && rather than `exit 1` on purpose: this output is documented for
# `eval "$(leg-cmd.sh ...)"`, and an `exit` inside eval kills the caller's shell
# unconditionally. The chain does not.
#
# Stated exactly, because two review legs caught the author over-claiming it
# (2026-09-15): a blocked brief yields status 1 without exiting, so an ordinary
# interactive shell survives -- but a caller running under `set -e` DOES abort,
# since `eval` is a simple command and errexit sees its non-zero status. (The
# exemption errexit grants to && / || lists does not apply here: it protects the
# list when it is written inline, not an eval whose status is the list's.) That
# is deliberate and correct: in a script, stopping is what a missing brief
# should do. What `exit 1` would have added is killing the shell of the
# interactive caller too, and that is the case this chain exists to avoid.
delivery = r["prompt_delivery"]
brief = shlex.quote(os.environ["PROMPT_FILE"]) if delivery == "prompt_file" else BRIEF

pre = []
if windows:
    # The leg runs in the checkout under review, and Windows looks for a program there before PATH. This variable (read by
    # cmd.exe, CreateProcess and node) ends that for the CLI and everything it starts: `git` above all.
    pre.append("export NoDefaultCurrentDirectoryInExePath=1")
if delivery != "prompt_file":
    run_dir = os.environ.get("RUN_DIR_ARG", "")
    if run_dir:
        # Absolute, because a framed leg that runs in its own cwd reads
        # "$RUN_DIR/framed-prompt.md" after a `cd` into the target.
        pre.append("export RUN_DIR=%s" % shlex.quote(os.path.abspath(run_dir)))
    else:
        # Measured 2026-09-14: a prefix assignment LOOKS right and is not.
        print("# RUN_DIR must be exported on its own line before this command. "
              "A prefix assignment (`RUN_DIR=/p cmd \"$(cat \"$RUN_DIR/...\")\"`) "
              "expands the argument BEFORE the assignment takes effect, so the "
              "leg reads /<brief> and the failure looks like a path bug in "
              "this script. Pass --run-dir to have the export emitted for you.",
              file=w)
# An UNSET RUN_DIR makes the assertion read `test -s /prompt.md`, which passes
# if that file happens to exist -- the leg then reads the wrong brief and the
# assertion has certified it. Named by a review leg, 2026-09-15. So require the
# variable itself, not only the file.
if delivery == "prompt_file":
    guard, why = "test -s %s" % brief, "brief is empty or missing:"
else:
    guard = 'test -n "$RUN_DIR" && test -s %s' % brief
    why = "RUN_DIR unset, or brief empty/missing:"
# In a subshell with the guards: under eval the caller's own PATH stays as it is. The exports above stay outside, the
# caller reads $RUN_DIR afterwards; the closing parenthesis is on the last line, which stays the launch.
path_line = os.environ.get("PATH_LINE")
if path_line:
    pre.append("( " + path_line)
pre.append("%s || { echo 'leg-cmd: %s' %s >&2; false; } &&" % (guard, why, brief))
if os.environ.get("ALLOW_CONFIG") == "1" and a not in ("cursor", "codex", "opencode"):
    sys.exit("leg-cmd: %s does not take --allow-checkout-config: it has no checkout configuration check" % a)
if a in ("cursor", "codex", "opencode") and os.environ.get("ALLOW_CONFIG") != "1":
    directory = os.environ.get("TARGET") if ("{TARGET}" in " ".join(r["argv"]) or r.get("prompt_frame")) else None
    pre.append("python3 -I %s %s %s &&" % (
        shlex.quote(os.path.join(os.environ["HERE"], "check-checkout-config.py")),
        shlex.quote(a), shlex.quote(directory) if directory else '"$PWD"'))
# Same Windows limit, for an argv brief that IS the lens (prompt.md, or task.md
# for implement). A framed argv role is measured above, on framed-prompt.md.
if windows and delivery == "argv" and not frame:
    pre.append(_win_argv_brief_guard(BRIEF, cmd) + " &&")
print("\n".join(pre))
print(cmd + " )" if path_line else cmd)

if os.environ.get("CHECK") == "1":
    print("# --check: verify the model string yourself, e.g. "
          "`cursor-agent models`, `opencode models`, `agy models` -- from an empty directory: "
          "inside a checkout `opencode models` runs that checkout's plugins", file=w)
PY
