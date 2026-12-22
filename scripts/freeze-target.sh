#!/usr/bin/env bash
# Create a frozen, detached review checkout at an exact SHA: a git worktree by
# default, a self-contained clone with --clone.
#
# Why this is a script and not a snippet in a skill: the freeze is the one
# place where a copy-paste error destroys work rather than merely misleading
# (a `git checkout` on the wrong tree, a worktree created from a moving
# branch name, a "frozen" directory something else is still writing to).
# Both measured bugs in this repo's own shell fragments were in this class.
#
# Usage:  freeze-target.sh <repo-dir> <committish> <dest-dir> [--clone] [--opencode-lockdown] [--evidence-dir <absolute-dir>]
# Prints: the resolved 40-char SHA on stdout (capture it as REVIEW_HEAD)
#
# --opencode-lockdown: also write the opencode review leg's read-only
# opencode.json (the shape check-opencode-lockdown.py accepts, from the
# opencode-adversarial-review skill) at the target root and make it read-only,
# so the lead stops copying it in by hand every round (a peer, 2026-10-30).
# It is untracked scaffolding: declare it to verify-target.sh. A commit that
# tracks opencode.json, opencode.jsonc or .opencode is refused -- writing over a
# tracked file mutates the reviewed tree (use the skill's bracket recipe).
#
# --evidence-dir: with --opencode-lockdown, allow only this absolute literal
# evidence directory for external reads; omit it for a deny-only scaffold.
#
# --clone: for a reader that can see only the frozen directory. A worktree's
# .git is a one-line pointer file into the main repo's .git/worktrees/, outside
# that directory; agy 1.4.2 runs git sandboxed inside --add-dir, so every git
# call in the review fails with "not a git repository: <main>/.git/worktrees/<n>"
# (measured 2026-10-18, same probe on a clone worked). The clone's .git is a real
# directory inside the target: `git clone --local --no-hardlinks` copies the
# objects (no alternates pointing back out, and no inode shared with the repo,
# so a later chmod -R a-w on the target cannot reach it). Teardown is rm -rf
# (chmod -R u+w first if the target was made read-only), not `worktree remove`.
set -euo pipefail

here=$(cd -- "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}" 2>/dev/null || echo "${BASH_SOURCE[0]}")")" && pwd)
. "$here/lib.sh"
# resolved up front, before anything is created, so it cannot fail past cleanup
[ -x "$here/renorm-only.sh" ] || die "cannot find renorm-only.sh next to ${BASH_SOURCE[0]}"

usage="usage: freeze-target.sh <repo-dir> <committish> <dest-dir> [--clone] [--opencode-lockdown] [--evidence-dir <absolute-dir>]"
mode=worktree
lockdown=0
evidence=
[ $# -ge 3 ] || die "$usage"
repo=$1; committish=$2; dest=$3
shift 3
while [ $# -gt 0 ]; do
  opt=$1; shift
  case "$opt" in
    --clone) [ "$mode" = worktree ] || die "--clone given twice; $usage"; mode=clone ;;
    --opencode-lockdown) [ "$lockdown" = 0 ] || die "--opencode-lockdown given twice; $usage"; lockdown=1 ;;
    --evidence-dir) [ -z "$evidence" ] || die "--evidence-dir given twice"; [ $# -gt 0 ] && [ -n "$1" ] || die "--evidence-dir needs a path"; evidence=$1; shift ;;
    *) die "unknown option '$opt'; $usage" ;;
  esac
done
[ -z "$evidence" ] || [ "$lockdown" = 1 ] || die "--evidence-dir requires --opencode-lockdown"
if [ -n "$evidence" ]; then
  # macOS TMPDIR ends in a slash, so "$TMPDIR/x" holds "//"
  while [[ $evidence == *//* ]]; do evidence=${evidence//\/\//\/}; done
  while [ "${evidence%/}" != "$evidence" ]; do evidence=${evidence%/}; done
  [ -n "$evidence" ] || die "--evidence-dir must name a non-root absolute directory"
  python3 -c 'import sys; sys.path.pop(0); exec(sys.stdin.buffer.read())' "$here" "$evidence" <<'PYCODE' || die "--evidence-dir must be an absolute literal path accepted by the lockdown checker"
import sys
sys.path.insert(0, sys.argv[1])
import importlib.util
spec = importlib.util.spec_from_file_location("lockdown", sys.argv[1] + "/check-opencode-lockdown.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
p = sys.argv[2]
sys.exit(0 if m._literal_path(p + "/*") else 1)
PYCODE
fi

require_git_repo "$repo" "repo dir"

# Resolve BEFORE creating anything: a branch name resolves now and may move
# later, which is exactly what a frozen target must not depend on.
sha=$(git -C "$repo" rev-parse --verify "${committish}^{commit}" 2>/dev/null) \
  || die "cannot resolve '$committish' to a commit in $repo"

# Absolutise the destination BEFORE the guard below touches it. `git -C "$repo"
# worktree add` resolves a relative path against $repo, while every other line
# here resolves it against the caller's cwd -- so a relative dest planted the
# worktree INSIDE the target repository and left it dirty ("?? frozen/"), while
# the guard below checked an unrelated path in the cwd and passed. Reproduced
# 2026-09-13: cwd empty, repo carrying an orphan detached worktree, and git's
# own "fatal:" surfacing with no freeze-target: prefix.
case "$dest" in
  /*) ;;
  # Git Bash: C:/x and C:\x are absolute there (elsewhere "C:" is an ordinary directory name)
  [A-Za-z]:[/\\]*) if command -v cygpath >/dev/null 2>&1; then dest=$(cygpath -u -- "$dest"); else dest=$PWD/$dest; fi ;;
  *)  dest=$PWD/$dest ;;
esac

[ -e "$dest" ] && die "destination already exists: $dest (refusing to touch it)"

# A refusal from here on must not leave the checkout behind it: the caller got
# a non-zero exit and no SHA, so nothing will ever clean it up, and the next
# freeze to the same path dies on "already exists". Measured 2026-09-22 (a peer
# session, on an SDK repository). Every command after a SUCCESSFUL creation
# that can fail is guarded with `|| refuse` -- a bare failure under `set -e`
# exits WITHOUT cleaning up (found by two review legs, 2026-09-22). Only after
# the creation succeeded is the checkout provably ours (clone mode: the mkdir above;
# worktree mode: a successful add): a failed creation may be failing BECAUSE something
# else holds that path (a concurrent freeze, a stale registration), so it dies without
# touching it.
refuse() {
  if [ "$mode" = clone ]; then
    rm -rf -- "$dest" >/dev/null 2>&1 || true
    die "$* (the clone was removed again)"
  fi
  git -C "$repo" worktree remove --force --force "$dest" >/dev/null 2>&1 || true
  die "$* (the worktree was removed again)"
}

if [ "$mode" = clone ]; then
  # `mkdir` (the leaf, no -p) is atomic: it succeeds only for a path this run creates, which is
  # what makes the rm -rf in refuse() safe. The -e guard above is the early, friendly refusal;
  # on its own it is check-then-act (a concurrent freeze to the same path passes it too).
  mkdir -p -- "$(dirname -- "$dest")" && mkdir -- "$dest" \
    || die "cannot create $dest (nothing was removed: the path may belong to someone else)"
  # git removes a directory it created itself when interrupted, but leaves one that already
  # existed, so the interrupted freeze would leave an empty target and the retry would say
  # "already exists" (measured with SIGINT mid-clone). Same cleanup as any other refusal.
  trap 'refuse "interrupted by a signal"' INT TERM HUP
  # --template= and core.hooksPath off: the user's init.templateDir / global hooks must not run
  # in, or write into, a tree whose point is to be exactly the commit.
  git clone --quiet --template= --local --no-hardlinks --no-checkout -- "$repo" "$dest" >/dev/null \
    || refuse "git clone failed"
  # A local clone copies every object of the source, reachable from a ref or not, so a
  # commit no ref reaches (a detached HEAD's) is in it too. It also copies the source's
  # alternates link, which would point the clone's object reads back OUT of the target:
  # not self-contained, so refused.
  [ ! -e "$dest/.git/objects/info/alternates" ] \
    || refuse "$repo borrows its objects from another repository (objects/info/alternates), so the clone would read outside itself; run 'git repack -a -d' there first"
  git -C "$dest" -c core.hooksPath=/dev/null checkout --quiet --detach "$sha" \
    || refuse "cannot check out $sha in the clone"
else
  # --detach: no branch, so nothing can advance this worktree under the reviewer.
  # no hooks: a post-checkout hook would run with the reviewed tree as its directory
  git -c core.hooksPath=/dev/null -C "$repo" worktree add --detach "$dest" "$sha" >/dev/null \
    || die "git worktree add failed (nothing was removed: the path may belong to someone else)"
  # Ours from here: an interruption (mid lock-down write, say) removes it, as in clone mode.
  trap 'refuse "interrupted by a signal"' INT TERM HUP
fi

# Verify what we created rather than assuming it: cheap, and the whole point.
actual=$(git -C "$dest" rev-parse HEAD 2>/dev/null) \
  || refuse "cannot read HEAD of the new $mode"
[ "$actual" = "$sha" ] || refuse "created $mode is at $actual, expected $sha"

# Line-ending renormalization is not a change to what a reviewer reads: those
# files hold the commit's exact bytes (renorm-only.sh checks that, byte for
# byte, mode included). Everything else still refuses.
# core.quotePath=false: renorm-only.sh lists raw paths, so a non-ASCII name
# must arrive raw here too or it can never match (and stays dirty).
status=$(git -C "$dest" -c core.quotePath=false status --porcelain=v1 2>/dev/null) \
  || refuse "git status failed in the new $mode"
dirty=$(printf '%s\n' "$status" | "$here/renorm-only.sh" --filter "$dest") \
  || refuse "could not check the $mode for line-ending-only changes"
[ -z "$dirty" ] \
  || refuse "freshly created $mode is not clean -- refusing to call it frozen:
$dirty"
if [ "$lockdown" = 1 ]; then
  tracked=$(git -C "$dest" ls-files -- opencode.json opencode.jsonc .opencode 2>/dev/null) \
    || refuse "cannot list tracked files in the new $mode"
  [ -z "$tracked" ] \
    || refuse "--opencode-lockdown: the commit tracks $(echo $tracked); writing the lock-down over it would change the reviewed tree -- freeze without the flag and follow the opencode-adversarial-review bracket recipe"
  cat > "$dest/opencode.json" <<'JSON' || refuse "cannot write opencode.json"
{
  "$schema": "https://opencode.ai/config.json",
  "permission": {
    "*": "deny",
    "read": {"*": "allow", "*.env": "deny", "*.env.*": "deny", "*.env.example": "allow"},
    "grep": "allow",
    "glob": "allow",
    "list": "allow",
    "skill": "deny",
    "bash": "deny",
    "edit": "deny",
    "external_directory": "deny"
  }
}
JSON
  if [ -n "$evidence" ]; then
    python3 -c 'import sys; sys.path.pop(0); exec(sys.stdin.buffer.read())' "$dest/opencode.json" "$evidence" <<'PYCODE' || refuse "cannot write evidence permission"
import json, sys
path, evidence = sys.argv[1:]
with open(path, encoding="utf-8") as f:
    cfg = json.load(f)
cfg["permission"]["external_directory"] = {"*": "deny", evidence + "/*": "allow"}
with open(path, "w", encoding="utf-8") as f:
    json.dump(cfg, f, indent=2)
    f.write("\n")
PYCODE
  fi
  # Keep the scaffold read-only during the run.
  chmod a-w "$dest/opencode.json" || refuse "cannot make opencode.json read-only"
  python3 "$here/check-opencode-lockdown.py" "$dest" ${evidence:+"$evidence"} >/dev/null \
    || refuse "the written opencode.json does not pass check-opencode-lockdown.py"
fi
trap - INT TERM HUP
# From here on only output remains. SIGPIPE ignored so a closed stdout or
# stderr is an EPIPE error the lines below handle, not a silent kill that
# skips cleanup (review, 2026-09-22).
trap '' PIPE

# Informational only, so best-effort: a failure writing it must not exit past
# the cleanup guarantee above.
if [ -n "$status" ]; then
  { echo "freeze-target: NOTE -- files shown as modified only by line-ending renormalization (bytes identical to the commit); verify-target.sh excuses exactly these:"
    "$here/renorm-only.sh" "$dest" | sed 's/^/  /'
  } >&2 || true
fi

if [ "$lockdown" = 1 ]; then
  { echo "freeze-target: wrote the read-only opencode.json lock-down; declare it: verify-target.sh $dest $sha opencode.json"
  } >&2 || true
fi

# The SHA is the result: a caller that cannot receive it has no frozen target,
# so failing to write it cleans up too.
printf '%s\n' "$sha" || refuse "could not write the SHA to stdout"
