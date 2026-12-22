#!/usr/bin/env python3
"""Repo invariant linter — zero dependencies, run: python3 scripts/lint.py

Every check here guards against a failure this repo has ACTUALLY shipped
(or a reviewer actually caught), not a hypothetical:

  structure     a family missing its runtime reference (codex shipped without one)
  frontmatter   a SKILL.md whose name/dir disagree would break skill loading
  manifest      plugin.json must stay valid JSON with the required keys
  version       plugin.json's version is the ONLY version a consumer sees, and
                nine commits shipped past v0.1.0 with it unchanged -- a new
                install requirement and a behavior change in all four review
                skills, handed to installed users under the version they had
  published     `git describe` is reachability-based, so two clones working in
                parallel each saw their own tags, both bumped to the same
                version, and both linted green -- this asks origin instead
  moved         Releases are batched, so a version is no longer tagged the
                moment it exists -- and a version-keyed plugin cache would hold
                two different trees under one untagged version without a word:
                master's content must not change unless its version does
  links         a placeholder link (https://github.com/ with no repo) shipped once
  paths         a skill runs with the TARGET repo as cwd, so a bare `scripts/…`
                or `docs/…` points at the user's project: freeze-target.sh
                shipped as `scripts/freeze-target.sh` and exited 127 everywhere
                except this repo, where the cwd happened to hide it
  fences        unbalanced ``` renders half a file as code
  mermaid       `;` ends a statement in a sequenceDiagram/classDiagram, so a
                semicolon in message text renders the whole diagram as an
                error box -- docs/workflow.md shipped two
  var-order     $RUN_DIR was used 12 lines before its mktemp, in two skills
  tracked       an environment-global gitignore silently ate templates/AGENTS.md
  sentinel      a skill's prose once allowed same-family review, contradicting
                the suite's headline rule
  frozen        every review skill must state the frozen-target rule, in the
                SAME words -- the four shipped four different ones ("or
                implementation worktree" / "whenever possible" / "preferred"
                / silence) while all four used $REVIEW_TARGET_DIR without
                ever saying where it comes from
  delegates     review findings must keep Grok MCP calls denied and write
                delegates must use the fail-closed remote-ref checker, not a
                raw diff that merely reports a changed snapshot
  audit         Cursor delegate output must preserve its request identity, and
                agy's displayed Gemini model tier must match its effort flag
  families      data/families.json must stay consistent with the skills on
                disk, and a multi-family adapter must SAY so where a lead
                reads it (agy serving both Gemini and Claude is exactly the
                fact that makes adapter != family)
  skill-rules   the lead skill's rule sentences (data/skill-rules.json) stay
                in the file, and the file stays within the byte budget
                recorded there. A text guard is a tripwire for a reviewer,
                not a proof that a rule's meaning survived: read the diff.
                A changed must_contain must still contain the base wording,
                or the id is listed as reworded; a removed id must be listed
                as retired. Fences, comments, strikethrough and hidden
                details do not count as the rule.
"""
import errno
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

from _common import declared_version, read_manifest, run_git, semver as _semver

ROOT = Path(__file__).resolve().parents[1]
FAMILIES = ("claude", "codex", "agy", "opencode", "grok", "cursor")
ERRORS = []
#: Things a check could NOT decide. Not failures -- but "all checks passed" is a
#: lie when a check guarded nothing, and silence is how that lie gets believed.
NOTES = []


def err(path, msg):
    ERRORS.append(f"{path}: {msg}")


def note(msg):
    NOTES.append(msg)


def md_files():
    return sorted(
        p for p in ROOT.rglob("*.md")
        if ".git" not in p.parts
    )


def rel(p):
    return p.relative_to(ROOT)


# ---- structure: 4 families x 2 roles + runtime reference + orchestrator ----
def check_structure():
    for fam in FAMILIES:
        for required in (
            ROOT / "skills" / f"{fam}-implement" / "SKILL.md",
            ROOT / "skills" / f"{fam}-adversarial-review" / "SKILL.md",
            ROOT / "skills" / f"{fam}-adversarial-review" / "references" / f"{fam}-runtime.md",
        ):
            if not required.is_file():
                err(rel(required), "missing (breaks the 4-family x 2-role symmetry)")
    if not (ROOT / "skills" / "dev-lead" / "SKILL.md").is_file():
        err("skills/dev-lead/SKILL.md", "missing orchestrator skill")


# ---- frontmatter: name matches directory, description present ----
def check_frontmatter():
    for skill_md in sorted(ROOT.glob("skills/*/SKILL.md")):
        text = skill_md.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            err(rel(skill_md), "no frontmatter block")
            continue
        head = text.split("---", 2)[1]
        m = re.search(r"^name:\s*(\S+)\s*$", head, re.M)
        if not m:
            err(rel(skill_md), "frontmatter has no name:")
        elif m.group(1) != skill_md.parent.name:
            err(rel(skill_md), f"frontmatter name '{m.group(1)}' != directory '{skill_md.parent.name}'")
        if not re.search(r"^description:\s*\S", head, re.M):
            err(rel(skill_md), "frontmatter has no description:")


# ---- manifest ----
def check_manifest():
    manifest, data, problem = read_manifest(ROOT)
    if problem:
        err(".claude-plugin/plugin.json", problem)
        return
    for key in ("name", "description", "version"):
        if not data.get(key):
            err(rel(manifest), f"missing/empty '{key}'")

    # the explicit skills list must match the skills on disk, both ways --
    # listing them buys determinism, and this check is what stops the list
    # silently drifting when a skill is added or renamed
    listed = {s.rstrip("/").split("/")[-1] for s in data.get("skills", [])}
    on_disk = {p.parent.name for p in ROOT.glob("skills/*/SKILL.md")}
    for missing in sorted(on_disk - listed):
        err(rel(manifest), f"skill '{missing}' exists on disk but is not in the skills list")
    for phantom in sorted(listed - on_disk):
        err(rel(manifest), f"skills list names '{phantom}', which has no skills/{phantom}/SKILL.md")

    # marketplace manifest: this repo is its own marketplace
    mkt = ROOT / ".claude-plugin" / "marketplace.json"
    if not mkt.is_file():
        err(".claude-plugin/marketplace.json", "missing (the repo is its own marketplace)")
        return
    try:
        mdata = json.loads(mkt.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        err(rel(mkt), f"invalid JSON: {e}")
        return
    for key in ("name", "owner", "description", "plugins"):
        if not mdata.get(key):
            err(rel(mkt), f"missing/empty '{key}'")
    names = {p.get("name") for p in mdata.get("plugins", [])}
    if data.get("name") and data["name"] not in names:
        err(rel(mkt), f"does not list this repo's own plugin '{data['name']}' "
                      f"(lists {sorted(n for n in names if n)}) — "
                      "`claude plugin install <name>@<marketplace>` would fail")


# ---- version: the manifest's version is the only one a consumer sees ----
# Measured failure: nine commits landed after v0.1.0 -- among them the
# DEV_LEAD_ROOT install requirement and one rewritten review-target rule in all
# four review skills -- while plugin.json still said 0.1.0. This repo is its own
# marketplace, so `claude plugin marketplace update` hands those changes to an
# installed user under the version they already have. Nothing else in the tree
# carries a version, so nothing else could have noticed.
#
# Two rules. They fail differently and neither subsumes the other:
#   1. HEAD carries vX.Y.Z  ->  the manifest IN THAT TAG'S TREE must say
#      exactly X.Y.Z. Guards the mechanical slip of tagging a release without
#      bumping, in both directions (a manifest AHEAD of its own tag passes
#      rule 2 and is still a mislabeled release). Read from the tag rather
#      than the working copy, or the bump rule 2 demands on the very next
#      commit gets reported as mislabeling the tag it is moving away from.
#   2. HEAD is past the newest reachable v* tag  ->  plugin.json must be
#      strictly greater than it. This is the drift above, and rule 1 is blind
#      to it: across those nine commits HEAD carried no tag at all.
#
# Rule 2 costs one edit per release cycle -- the first commit after a tag must
# choose the next version. That choice is the point.
#
# Both rules need tags in the tree, and a tagless clone makes them pass
# VACUOUSLY: `git describe` finding nothing leaves nothing to report, so the
# check goes green having guarded nothing. CI's checkout runs at fetch-depth: 0
# for exactly this reason (.github/workflows/ci.yml) -- revert that to the
# default shallow fetch and this check keeps passing while it stops working.
#
# CI is covered. A LOCAL run is not, and that is where it was measured biting:
# 2026-08-15, an agent ran this lint twice in a marketplace clone whose tags had
# never been fetched, read "all checks passed" both times, and committed two
# changes past v0.3.2 with the manifest still declaring 0.3.2. One `git fetch`
# later the same tree failed the same check. The paragraph above had predicted
# it exactly -- prose in the source does not reach whoever is reading stdout.
#
# So a tagless run stays a PASS (a fresh clone is not a defect, and the tagless
# case is deliberately not an error), but it no longer stays SILENT: it emits a
# note saying which rule went unchecked and what to run. The distinction being
# preserved is "this check did not fail" versus "this check did not happen".
def _git(*args):
    """stdout, or None when git fails — no tags, no repo, a shallow clone."""
    p = run_git(ROOT, *args, text=True)
    return p.stdout.strip() if p.returncode == 0 else None


def check_version():
    manifest, data, declared, version = declared_version(ROOT)
    if data is None:
        return                                  # check_manifest() reported it
    if version is None:
        err(rel(manifest), f"version '{declared}' is not X.Y.Z — the tag "
                           "comparison below and any consumer's own version "
                           "compare both need semver")
        return

    tagged = [t for t in (_git("tag", "--points-at", "HEAD") or "").splitlines()
              if t.startswith("v") and _semver(t[1:])]
    if tagged:
        for tag in tagged:
            # what that release DECLARES lives in the tag's tree; the working
            # copy has legitimately moved on by the time anyone reads it
            blob = _git("show", f"{tag}:.claude-plugin/plugin.json")
            if blob is None:
                err(rel(manifest), f"tag '{tag}' carries no plugin.json — "
                                   "nothing in that release declares what it is")
                continue
            try:
                shipped = json.loads(blob).get("version")
            except json.JSONDecodeError:
                err(rel(manifest), f"tag '{tag}' carries an unparseable plugin.json")
                continue
            if _semver(shipped) != _semver(tag[1:]):
                err(rel(manifest),
                    f"tag '{tag}' ships a manifest declaring '{shipped}' — "
                    "that release is labelled as something it is not")
        return                                  # rule 2 does not apply to a tag

    released = _git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*")
    if not released:
        note("version: no v* tag is reachable from HEAD, so the "
             "'manifest must be ahead of the last release' rule was NOT "
             "checked -- this run guarded nothing. A shallow or tag-less "
             "clone looks identical to a genuinely untagged repo. "
             "`git fetch --tags` and re-run before trusting a green here.")
        return
    previous = _semver(released[1:])
    if previous and version <= previous:
        err(rel(manifest),
            f"version '{declared}' is not ahead of released tag '{released}', "
            "and this commit is past it — `marketplace update` would hand these "
            "changes to an installed user under the version they already have")



# ---- published: the bump must not reuse a version already released ----
#
# check_version()'s rule 2 asks "is the manifest ahead of the last release I can
# SEE", and `git describe` answers by REACHABILITY. That is the wrong question in
# a repo two sessions work in at once: a version another clone tagged and pushed
# on a disjoint line of work is not reachable from this HEAD, so describe never
# mentions it and the bump looks clean in both clones at once.
#
# MEASURED, 2026-09-04: two clones each walked 0.3.38 -> 0.3.39 -> 0.3.40 against
# their own reachable tags. Both were green. The second push was rejected on every
# tag it tried to create, and two tags had already been created against commits a
# rebase then made unreachable. `fetch-depth: 0` does not help -- those tags were
# fetched and still unreachable; reachability was never the problem.
#
# This asks the remote instead. It needs network, so an unreachable remote is a
# note(), not an err() -- the same honesty the tagless-clone path above uses.
REMOTE_TIMEOUT_S = 10


def _published_max():
    """(version, tag) of the highest v* tag on origin.

    None means UNKNOWN, not "none published" -- callers must not read it as an
    all-clear. Distinguishing the two is the whole point of the note() below.
    """
    try:
        p = run_git(ROOT, "ls-remote", "--tags", "--refs", "origin", "v*",
                    text=True, timeout=REMOTE_TIMEOUT_S)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if p.returncode != 0:
        return None
    best = None
    for line in p.stdout.splitlines():
        parts = line.split("refs/tags/")
        if len(parts) != 2:
            continue
        tag = parts[1].strip()
        version = _semver(tag[1:]) if tag.startswith("v") else None
        if version and (best is None or version > best[0]):
            best = (version, tag)
    return best


def _tag_on_origin_points_at_head(declared):
    """True if origin's v<declared> resolves to the commit at HEAD.

    False also means UNKNOWN here -- offline, no origin, or a slow remote all
    return False, which only costs a spurious error on a release commit whose
    remote cannot be read. That is the safe direction: the check it guards is
    the one that stops two trees shipping under one version.
    """
    head = _git("rev-parse", "HEAD")
    if not head:
        return False
    ref = "refs/tags/v" + declared
    try:
        # BOTH patterns. A pattern filters the peeled line out too, and
        # for an ANNOTATED tag the unpeeled line carries the tag OBJECT's
        # sha, which can never equal a commit -- so asking for the plain
        # ref alone makes this function answer False for every annotated
        # tag, i.e. for every release this repo cuts.
        p = run_git(ROOT, "ls-remote", "--tags", "origin", ref, ref + "^{}",
                    text=True, timeout=REMOTE_TIMEOUT_S)
    except (subprocess.TimeoutExpired, OSError):
        return False
    if p.returncode != 0:
        return False
    for line in p.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) != 2:
            continue
        sha, name = parts[0].strip(), parts[1].strip()
        # an annotated tag prints the tag OBJECT and the peeled commit; only
        # the peeled line can equal HEAD, and a lightweight tag prints one line
        # that already is the commit
        if name in (ref, ref + "^{}") and sha == head:
            return True
    return False


def check_version_not_published():
    manifest, data, declared, version = declared_version(ROOT)
    if data is None or version is None:
        return                                  # check_manifest() / check_version() reported it

    # The release commit itself declares the version being released, and by the
    # time this runs that tag exists. Flagging it would make the check unable to
    # pass on the one commit it is actually about -- the same carve-out
    # check_version()'s rule 1 makes, for the same reason.
    #
    # The carve-out has to ask the SAME SOURCE the check asks. Asking only the
    # LOCAL tag list is what broke it in production: an --atomic push publishes
    # master and the tag together, GitHub starts a run for each, and the
    # branch-push run's checkout can lack the tag the check then reads off
    # origin -- so the carve-out missed and the release commit reddened its own
    # CI. MEASURED 2026-09-07, on the v0.4.9 push; reproduced from a bare origin
    # in test_lint_published_version.
    #
    # Both paths additionally require the manifest to be the COMMITTED one. A
    # tag pointing at HEAD says what that commit ships; it says nothing about an
    # edited working copy, and "two different trees under one version" is
    # exactly what an uncommitted bump is.
    manifest_is_committed = not _git("status", "--porcelain", "--",
                                     str(manifest.relative_to(ROOT)))
    if manifest_is_committed:
        on_head = {t for t in (_git("tag", "--points-at", "HEAD") or "").splitlines()}
        if f"v{declared}" in on_head or _tag_on_origin_points_at_head(declared):
            return

    published = _published_max()
    if published is None:
        note("published-version: could not read origin's tags, so the "
             "'this version is not already released' rule was NOT checked -- "
             "this run guarded nothing. Offline, no `origin`, or a slow remote "
             "all look identical here. `git ls-remote --tags origin` and re-run "
             "before trusting a green.")
        return

    highest, tag = published
    if version < highest:
        err(rel(manifest),
            f"version '{declared}' is BEHIND published tag '{tag}' -- another "
            "clone has already released past this. Fetch and rebase before "
            "bumping; a tag you push from here will collide.")
    elif version == highest:
        err(rel(manifest),
            f"version '{declared}' is already published as tag '{tag}'. Two "
            "different trees would ship under one version, and the tag push "
            "will be rejected. Bump past it.")

# ---- moved: master must not change content under a version it already shows ----
#
# The plugin cache is keyed by VERSION (docs/methodology.md, "A release does not
# reach a reader until their CACHE moves"), and this repo is its own marketplace:
# whatever master holds is what `claude plugin marketplace update` installs, tag
# or no tag. What a reader needs is therefore not "the manifest is ahead of the
# last RELEASE" but "master never shows two different trees under one version"
# -- a cache that already holds 0.6.15 never refetches 0.6.15.
#
# Until 2026-09-17 every commit was tagged and released, and check_version()'s
# rule 2 (ahead of the newest tag) enforced that by accident: each commit's own
# tag became the bar for the next one. Releases are batched now -- README,
# "Versions and releases" -- so two untagged commits can both sit above the last
# tag at the SAME version and rule 2 passes both. This compares against the
# master a reader may already have installed instead. CI sets LINT_BASE per
# event (ci.yml): a PR's base, a push to master's `before`, a tag's own commit (a
# tag is not a change to master), and origin/master for any other push; a local
# run uses origin/master. The check is per
# PUSH, not per commit: what a reader can install is master's tip, so commits
# landing together in one push never exist on their own anywhere a cache reads.
#
# The working tree is compared, not HEAD: an uncommitted edit to a tracked file
# is exactly what the next commit publishes, and a local run before committing is
# where catching it is cheapest. An UNTRACKED file is not in `git diff`, so a new
# file is caught once it is committed, not before -- which CI always sees.
LINT_BASE_ENV = "LINT_BASE"


def check_version_moves_with_content():
    manifest, data, declared, version = declared_version(ROOT)
    if data is None or version is None:
        return                                  # check_manifest() / check_version() reported it

    base = os.environ.get(LINT_BASE_ENV, "").strip()
    if base and set(base) == {"0"}:
        # GitHub's `before` for a push that CREATES the ref. ci.yml passes
        # `before` only for master, so this is the push that creates master:
        # there is no earlier published tree to hold it against.
        note(f"moved: {LINT_BASE_ENV} is the all-zero sha (the push that "
             "creates master), so the 'content changes only with the version' "
             "rule was NOT checked -- there is no earlier published tree here.")
        return
    label = base or "origin/master"
    base_sha = _git("rev-parse", "--verify", "--quiet", f"{label}^{{commit}}")
    if not base_sha:
        if base:
            # CI named a base and it is gone: in practice a force-push rewrote
            # published master, which is the one way to put a new tree under a
            # version readers already hold without this check ever seeing both.
            err(rel(manifest),
                f"{LINT_BASE_ENV}='{base}' does not resolve -- CI names the master a "
                "reader could already have installed, and it is gone. A force-push "
                "to master rewrites what readers hold under their version; do not "
                "force-push master.")
            return
        note(f"moved: cannot resolve '{label}', so the 'content changes only "
             "with the version' rule was NOT checked -- this run guarded "
             "nothing. `git fetch origin` and re-run.")
        return

    diff = run_git(ROOT, "diff", "--quiet", base_sha, "--", text=True)
    if diff.returncode == 0:
        return                                  # same tree as published: nothing moved
    if diff.returncode != 1:
        note(f"moved: `git diff {label}` failed ({diff.stderr.strip()[:120]}), so "
             "the 'content changes only with the version' rule was NOT checked.")
        return

    blob = _git("show", f"{base_sha}:.claude-plugin/plugin.json")
    try:
        raw = json.loads(blob).get("version") if blob else None
    except (json.JSONDecodeError, AttributeError):
        raw = None
    published = _semver(raw)                    # None for a non-string, too
    if published is None:
        note(f"moved: '{label}' carries no readable X.Y.Z plugin.json, so the "
             "'content changes only with the version' rule was NOT checked.")
        return
    if version <= published:
        shown = ".".join(str(n) for n in published)
        err(rel(manifest),
            f"the tree differs from {label}, which already shows version "
            f"'{shown}', but plugin.json declares '{declared}' -- a reader whose "
            "cache holds that version never refetches it, so this content "
            "would never reach them. Bump the patch in this change.")


# ---- links: relative links resolve; no accidental placeholders ----
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
PLACEHOLDERS = ("](https://github.com/)", "<you>", "TODO", "FIXME")


def check_links():
    for md in md_files():
        text = md.read_text(encoding="utf-8")
        for bad in PLACEHOLDERS:
            if bad in text:
                line = text[: text.index(bad)].count("\n") + 1
                err(rel(md), f"line {line}: placeholder '{bad}' left in")
        for m in LINK_RE.finditer(text):
            target = m.group(1)
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            resolved = (md.parent / target.split("#")[0]).resolve()
            if not resolved.exists():
                line = text[: m.start()].count("\n") + 1
                err(rel(md), f"line {line}: relative link '{target}' does not resolve")


# ---- paths: a suite path must resolve from the SUITE's tree, not the cwd ----
# The skills are read from wherever the suite is installed (plugin cache, a
# clone) while cwd is the repo being worked on. `scripts/freeze-target.sh`
# therefore resolves against the TARGET and exits 127 — which drops the lead
# into the hand-rolled freeze that the same paragraph warns about. Bash call
# sites go through "$DEV_LEAD"; prose uses a relative link, whose target
# check_links() then proves resolvable.
SUITE_DIRS = ("scripts", "docs", "data", "templates")
# `./` and `../` prefixes are consumed BY the match rather than blocked by the
# lookbehind: `./scripts/freeze-target.sh` resolves against the cwd exactly
# like the bare form.
BARE_SUITE_RE = re.compile(
    r"(?<![\w/$.\-])(?:\.{1,2}/)*(?:" + "|".join(SUITE_DIRS) + r")/[\w./\-]+"
)
# Deliberately matches only what check_links() can VALIDATE — its LINK_RE
# target class excludes whitespace too. A wider mask here would hide a
# multiline or titled link from this check while check_links still skipped it,
# leaving that link checked by nobody.
MD_LINK_RE = re.compile(r"\[[^\]]*\]\([^)\s]*\)")
DEV_LEAD_RESOLVER = "plugins/cache/dev-lead/dev-lead/*"


def bare_suite_paths(text):
    """(line, token) for each cwd-relative suite path outside a valid link.

    Declared boundaries, so a reader checks declared-vs-actual rather than
    declared-vs-infinite: this cannot tell a suite path from a same-named path
    in the TARGET repo (spell those `"$TARGET/scripts/…"`), it does not mask a
    link label containing nested brackets, and it knows only SUITE_DIRS.
    """
    # a link's target belongs to check_links(); its LABEL may legitimately
    # spell the bare path. Blank links out, preserving line numbering.
    prose = MD_LINK_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    return [(prose[: m.start()].count("\n") + 1, m.group(0))
            for m in BARE_SUITE_RE.finditer(prose)]


def check_paths():
    for md in sorted(ROOT.glob("skills/**/*.md")):
        text = md.read_text(encoding="utf-8")
        for line, token in bare_suite_paths(text):
            err(rel(md), f"line {line}: '{token}' resolves against the "
                         "TARGET repo's cwd, not the suite — use "
                         '"$DEV_LEAD/…" in bash, a relative link in prose')
        if "$DEV_LEAD" in text and DEV_LEAD_RESOLVER not in text:
            err(rel(md), "uses $DEV_LEAD but never resolves it — every call "
                         "site degrades to /scripts/… and fails")


# ---- fences ----
def check_fences():
    for md in md_files():
        opens = sum(
            1 for line in md.read_text(encoding="utf-8").splitlines()
            if line.startswith("```")
        )
        if opens % 2:
            err(rel(md), f"odd number of ``` fence lines ({opens})")


# ---- mermaid: a semicolon in message text kills the render ----
# `;` is a STATEMENT SEPARATOR in mermaid, so `A->>B: foo; bar` parses as a
# message plus the garbage statement `bar`, and GitHub renders the whole block
# as an error box. Nothing warns: the markdown is valid, the fence is balanced,
# and the file reads fine in an editor. Measured with mermaid's own parser --
# two occurrences shipped in docs/workflow.md's round-level diagram.
#
# Scope, declared so a reader checks declared-vs-actual rather than
# declared-vs-infinite. AFFECTED, measured against mermaid's parser:
# `sequenceDiagram` messages and notes, and `classDiagram` relation labels
# (`A --> B : text`). NOT affected, also measured: flowchart/graph labels and
# edge labels (quoted, so `;` is literal) and `stateDiagram-v2` transitions,
# which accept `;` in a label that looks identical to a class relation. That
# last one is why the header, not the line shape, decides scope.
#
# This is not a mermaid parser; it knows this one trap. A diagram type added
# to mermaid later is outside what has been measured -- re-probe before
# assuming silence here means safety.
MERMAID_SCOPED = ("sequenceDiagram", "classDiagram")
MERMAID_MSG_RE = re.compile(
    r"^\s*(?:\w+\s*(?:-|=)+[->x)|]*\s*\w+"
    r"|Note\s+(?:over|left of|right of)\s+[^:]+)\s*:(.*)$"
)


def mermaid_risky_messages(text):
    """(line, message_text) for each line whose `;` would break the diagram.

    Only inside a ```mermaid fence whose header is one of MERMAID_SCOPED --
    the same arrow-and-colon shape is harmless in a stateDiagram.
    """
    out, inside, scoped = [], False, False
    for i, line in enumerate(text.splitlines(), 1):
        if line.startswith("```mermaid"):
            inside, scoped = True, False
            continue
        if line.startswith("```"):
            inside, scoped = False, False
            continue
        if not inside:
            continue
        stripped = line.strip()
        if not scoped:
            # the header is the FIRST non-blank line of the block; anything
            # else means this block declared some other diagram type
            if stripped:
                scoped = stripped.startswith(MERMAID_SCOPED)
                if not scoped:
                    inside = False      # wrong type -- skip the rest of it
            continue
        m = MERMAID_MSG_RE.match(line)
        if m:
            out.append((i, m.group(1)))
    return out


def check_mermaid():
    for md in md_files():
        for line, msg in mermaid_risky_messages(md.read_text(encoding="utf-8")):
            if ";" in msg:
                err(rel(md), f"line {line}: ';' in a mermaid message ends the "
                             "statement — the whole diagram renders as an "
                             "error box. Use a comma or a dash")


# ---- var-order: a $VAR used before the file's own assignment of it ----
ASSIGN_RE = re.compile(r"^\s*(?:export\s+)?([A-Z][A-Z0-9_]{2,})=(?!=)")
USE_RE = re.compile(r"\$\{?([A-Z][A-Z0-9_]{2,})\}?")


def bash_blocks(text):
    """Yield (file_line_number, line_text) for lines inside ```bash fences."""
    inside = False
    for i, line in enumerate(text.splitlines(), 1):
        if line.startswith("```bash"):
            inside = True
            continue
        if line.startswith("```"):
            inside = False
            continue
        if inside:
            yield i, line


def check_var_order():
    for md in md_files():
        text = md.read_text(encoding="utf-8")
        first_assign, first_use = {}, {}
        for lineno, line in bash_blocks(text):
            m = ASSIGN_RE.match(line)
            if m:
                first_assign.setdefault(m.group(1), lineno)
            for m in USE_RE.finditer(line):
                # an assignment line may legitimately use other vars; the
                # var being assigned on this line is not a "use"
                if ASSIGN_RE.match(line) and ASSIGN_RE.match(line).group(1) == m.group(1) \
                        and line.index(m.group(0)) <= line.index("="):
                    continue
                first_use.setdefault(m.group(1), lineno)
        for var, use_line in first_use.items():
            # only vars this file ITSELF assigns — a never-assigned var is a
            # documented external (e.g. $SCRIPT resolved per the runtime file)
            if var in first_assign and use_line < first_assign[var]:
                err(rel(md),
                    f"line {use_line}: ${var} used before its assignment on "
                    f"line {first_assign[var]} — a reader following top-to-bottom fails here")


# ---- helper-arg: a helper call site naming the wrong target-directory var ----
# Measured, in three rounds, and each round the check was wrong in a way that
# made it look right:
#   1. the tracked-config flow called `verify-target.sh "$DIR"` inside a
#      markdown TABLE. check_var_order reads only ```bash fences AND skips
#      never-assigned vars as documented externals, so both of its rules looked
#      away. This check was added for that.
#   2. it required whitespace immediately after `.sh`, so it missed
#      `"$DEV_LEAD/scripts/verify-target.sh" "$DIR"` -- the repo's own canonical
#      form. It fired on the one instance already fixed and nothing else.
#   3. it listed snapshot-refs.sh, whose syntax is `snapshot-refs.sh save <dir>
#      <outfile>`: the subcommand sits where the pattern wants the variable, so
#      it matched 0 of 12 call sites while advertising coverage of them. Its
#      <dir> is $WORKTREE -- an implement worktree, not a frozen review target
#      -- so this check has no business validating it at all. Removed rather
#      than taught to parse it.
# The through-line: a guard that reports success while inspecting nothing.
#
# The `"?` after `.sh` is load-bearing (round 2 above).
HELPER_CALL_RE = re.compile(
    r"(freeze-target\.sh|verify-target\.sh)\"?\s+\"?\$\{?([A-Z][A-Z0-9_]{2,})\}?")

# The permitted name is a function of the file's ROLE, not a global allowlist.
# Two names exist because two roles do: the LEAD creates the directory and
# passes it to freeze-target.sh ($FROZEN_DIR); the LEG receives it already
# frozen ($REVIEW_TARGET_DIR). An allowlist accepting both everywhere -- which
# is what this check shipped as -- green-lights $FROZEN_DIR inside a review
# skill that never defines it, which is the exact defect the check exists for.
# Deriving the name from the file instead is circular: skills/dev-lead names
# $FROZEN_DIR only AT the call sites, so the file would always agree with
# itself.
LEAD_SKILL = "skills/dev-lead/SKILL.md"
LEAD_DIR_VAR = "FROZEN_DIR"
LEG_DIR_VAR = "REVIEW_TARGET_DIR"


def check_helper_args():
    for md in md_files():
        # str(): rel() returns a PosixPath, and PosixPath == str is always
        # False — the first version of this line compared them directly, so
        # every file silently got the LEG name. lint caught it on the next run.
        want = LEAD_DIR_VAR if str(rel(md)) == LEAD_SKILL else LEG_DIR_VAR
        for lineno, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
            for helper, var in HELPER_CALL_RE.findall(line):
                if helper == "freeze-target.sh":
                    continue          # freeze takes the SOURCE repo, not the frozen dir
                if var != want:
                    err(rel(md),
                        f"line {lineno}: {helper} called with ${var} — in this file "
                        f"the frozen review target is ${want}")


# ---- tracked: files a contributor's global gitignore might silently eat ----
def check_tracked():
    listed = run_git(ROOT, "ls-files", text=True)
    listed.check_returncode()
    out = listed.stdout.splitlines()
    for must in ("templates/AGENTS.md", ".claude-plugin/plugin.json",
                 ".github/workflows/ci.yml", "data/families.json",
                 "scripts/freeze-target.sh", "scripts/verify-target.sh",
                 "scripts/snapshot-refs.sh",
                 # every helper sources or imports these two
                 "scripts/lib.sh", "scripts/_common.py"):
        if must not in out:
            err(must, "not tracked by git (a global gitignore may have silently eaten it)")
    # a helper that lost its +x bit is a helper the skills' call sites cannot run
    for sh in sorted((ROOT / "scripts").glob("*.sh")):
        if not sh.stat().st_mode & 0o111:
            err(rel(sh), "not executable (skills call it directly)")


# ---- sentinel: the headline rule must survive edits in every implement skill ----
CROSS_FAMILY_RE = re.compile(r"cross-family|different (model )?famil", re.I)


def check_sentinels():
    for fam in FAMILIES:
        impl = ROOT / "skills" / f"{fam}-implement" / "SKILL.md"
        if impl.is_file() and not CROSS_FAMILY_RE.search(impl.read_text(encoding="utf-8")):
            err(rel(impl), "no cross-family review requirement stated — the headline rule is gone")
        for role in ("implement", "adversarial-review"):
            skill = ROOT / "skills" / f"{fam}-{role}" / "SKILL.md"
            if skill.is_file() and f"{fam}-runtime.md" not in skill.read_text(encoding="utf-8"):
                err(rel(skill), f"never points at its runtime reference ({fam}-runtime.md)")


# ---- pairing: the prohibition itself, in the skill that has to obey it ----
# check_sentinels above asks whether an IMPLEMENT skill mentions cross-family
# review at all.  That is a phrase-presence test, and this file already records
# (check_frozen_target, below) that a presence test cannot see drift.
#
# Measured 2026-09-12, by the codex leg reviewing this repo: the sentinel
# inspected only implement skills, so THREE of six REVIEW skills stated no
# prohibition at all.  They used the words "cross-family" while explaining
# their own accounting, which is exactly what a presence test cannot tell from
# stating the rule -- a reader could finish claude-, opencode- or
# cursor-adversarial-review without ever learning it.  Every review skill's
# description says it can be invoked directly, so that reader is real; this is
# the same shape as the frozen-target defect, one section over.
#
# The reviewer is the role the rule constrains, so the review skill is where
# the sentence has to survive.  Emphasis and line wrapping are normalised away
# (agy bolds it and wraps mid-sentence).  Surrounding prose stays free, so a
# family can still add what is true of itself: grok names Grok-on-Grok, cursor
# reads the served model's family rather than the adapter's.
PAIRING_RULE = ("the reviewer must come from a different model family "
                "than whatever implemented the change")


# Emphasis is DELETED, not spaced out.  Measured 2026-09-12 by the codex leg
# reviewing this check: replacing "*" with a space made `the*reviewer`
# normalise to `the reviewer`, so a single asterisk inside a word forged the
# sentence.  Deleting instead yields `thereviewer`, which does not match, while
# every real emphasis form still does -- **whole sentence**, the **reviewer**,
# and agy's bolded rule wrapped across two lines.
#
# WHAT THIS DELIBERATELY DOES NOT DO, and why it stopped trying.  A second fix
# round stripped fenced blocks and inline spans first, so a rule quoted as a
# code SAMPLE would not count as a rule STATED.  Two regexes cannot decide that
# question, and the same leg broke them three ways in one round: an unclosed
# fence (CommonMark runs it to EOF; `.*?` never matches), a four-backtick fence
# wrapping a triple one, and a double-backtick span whose delimiters the
# single-backtick pattern ate as two empty spans.  Worse than any bypass, that
# pattern also paired an ESCAPED tick with a later unmatched one and deleted the
# compliant sentence between them -- a correct skill failing CI, which is how a
# linter gets switched off.
#
# lint.py is stdlib-only, so a real CommonMark parser is not on the table, and
# methodology.md's bounded-properties rule says an unbounded claim never
# converges: every round legitimately finds one more case.  The property is
# bounded here instead.  This asks whether the sentence APPEARS, ignoring
# emphasis and wrapping.  A skill whose only statement of the rule sits inside a
# code sample passes -- an accepted gap, not an oversight; it was a constructed
# counterfeit, never an observed edit, and the defect this check exists for
# (three review skills stating no prohibition at all) is caught either way.
# Do not re-add regex code-stripping: it costs a false-alarm class to close a
# hypothetical one.


def normalised_prose(text):
    """Markdown with emphasis removed and whitespace collapsed, so the rule
    survives a re-wrap or a bolding.  Code is NOT stripped -- see above."""
    return " ".join(text.replace("*", "").split())


def check_pairing_rule():
    for fam in FAMILIES:
        skill = ROOT / "skills" / f"{fam}-adversarial-review" / "SKILL.md"
        if not skill.is_file():
            continue                      # already reported by check_structure
        if PAIRING_RULE not in normalised_prose(
                skill.read_text(encoding="utf-8")):
            err(rel(skill), "does not state the pairing rule -- a directly "
                            "invoked review leg would never learn that "
                            f"{PAIRING_RULE}")


# ---- leaf: the paragraph that stops a subagent ending its turn on a wait ----
# Same shape as check_pairing_rule and for the same reason, one rule over. A
# review leg dispatched as a subagent is a LEAF: nothing wakes it when the
# delegate finishes, so a turn ended on "waiting for the notification" abandons
# the round. dev-lead/SKILL.md records the measured cost, and says outright to
# carry the paragraph into the prompt rather than assume the skills reach a leaf.
#
# It was in four of six on 2026-09-13 -- claude and grok carried only the launch
# half -- and the split is drift, not design: `claude -p` and `grok
# --prompt-file` are foreground CLIs exactly like `agy -p`, which carries it.
#
# The full sentence, not the phrase "You are a leaf". docs/workflow.md states
# the bar: compare the texts rather than detect the phrase, because they shipped
# with four different formulations once. Prose after it stays family-specific --
# each names its own CLI.
LEAF_RULE = ('Running this leg as a subagent? You are a leaf — block, '
             'do not "wait".')


def check_leaf_rule():
    for fam in FAMILIES:
        skill = ROOT / "skills" / f"{fam}-adversarial-review" / "SKILL.md"
        if not skill.is_file():
            continue                      # already reported by check_structure
        if LEAF_RULE not in normalised_prose(skill.read_text(encoding="utf-8")):
            err(rel(skill), "does not carry the leaf paragraph -- a review leg "
                            "dispatched as a subagent would end its turn waiting "
                            "for a notification that never comes")


# ---- frozen: one review-target rule, identically worded in all four ----
# Measured failure: the four review skills were written in one commit with
# four different formulations of the same rule, and the tested helpers
# (freeze-target.sh / verify-target.sh) arrived later and were wired into the
# ORCHESTRATOR only. Every review skill's description says it can be invoked
# directly -- so a direct invoker read "run from the target repository or
# implementation worktree", never learned about freezing, and used
# $REVIEW_TARGET_DIR which no review skill defines.
#
# The rule text is compared, not merely detected: a sentinel that only asks
# "is the phrase present" cannot see three of four skills drifting.
FROZEN_HEADING = "## Establish an immutable review target"
FROZEN_END = "was frozen at."


def frozen_target_block(text):
    """The shared rule: FROZEN_HEADING through the FROZEN_END sentence.

    Family-specific text may follow it; only the shared prefix is compared,
    so a skill can still say something true about its own runtime.
    Returns None when the section or its terminator is absent.
    """
    start = text.find(FROZEN_HEADING)
    if start < 0:
        return None
    end = text.find(FROZEN_END, start)
    if end < 0:
        return None
    return text[start:end + len(FROZEN_END)]


def check_frozen_target():
    blocks = {}
    for fam in FAMILIES:
        skill = ROOT / "skills" / f"{fam}-adversarial-review" / "SKILL.md"
        if not skill.is_file():
            continue                      # already reported by check_structure
        block = frozen_target_block(skill.read_text(encoding="utf-8"))
        if block is None:
            err(rel(skill), f"no '{FROZEN_HEADING}' section ending in "
                            f"'{FROZEN_END}' — a directly-invoked review skill "
                            "would never learn to freeze its target")
        else:
            blocks[fam] = block
    if len(blocks) < 2:
        return
    ref = sorted(blocks)[0]
    for fam in sorted(blocks):
        if blocks[fam] != blocks[ref]:
            err(f"skills/{fam}-adversarial-review/SKILL.md",
                f"its frozen-target rule differs from {ref}'s — that divergence "
                "is exactly how the suite ended up with four different rules")


# ---- delegates: operational safety rules found by a real review ----
# These are deliberately exact command fragments.  They are not broad prose
# sentinels: each is the machine-enforced form that makes the intended
# boundary real when a lead copies the launch or handoff block.
DELEGATE_GUARDRAILS = {
    "skills/grok-adversarial-review/SKILL.md": {
        "required": ("--deny 'MCPTool(*)'",),
        "forbidden": (),
    },
    "skills/grok-implement/SKILL.md": {
        "required": (
            '"$DEV_LEAD/scripts/snapshot-refs.sh" check "$WORKTREE" '
            '"$RUN_DIR/remote-refs.before" || exit 1',
        ),
        "forbidden": ("remote-refs.after",),
    },
    "skills/cursor-implement/SKILL.md": {
        "required": (
            '"$DEV_LEAD/scripts/snapshot-refs.sh" check "$WORKTREE" '
            '"$RUN_DIR/remote-refs.before" || exit 1',
            '"$DEV_LEAD/scripts/leg-log-check.sh" cursor-implement "$RUN_DIR/impl.json" || exit 1',
        ),
        "forbidden": ("remote-refs.after",),
    },
    # Added 2026-09-13. These two shipped with NO tripwire at all -- and they
    # are the two workflow.md rates weakest ("Instruction level only. No machine
    # allow-list" for claude; "same as claude ... nothing in this suite has
    # measured the sandbox refusing git push" for codex). The obligation was
    # already unconditional in Phase 1; only the enforcement was missing.
    "skills/claude-implement/SKILL.md": {
        "required": (
            '"$DEV_LEAD/scripts/snapshot-refs.sh" check "$WORKTREE" '
            '"$RUN_DIR/remote-refs.before" || exit 1',
        ),
        "forbidden": ("remote-refs.after",),
    },
    "skills/codex-implement/SKILL.md": {
        "required": (
            '"$DEV_LEAD/scripts/snapshot-refs.sh" check "$WORKTREE" '
            '"$RUN_DIR/remote-refs.before" || exit 1',
        ),
        "forbidden": ("remote-refs.after",),
    },
    # Added 2026-09-25. These two ran the check without `|| exit 1`, so a
    # detected push printed its delta and the handoff carried on -- the one
    # shape the other four say never to drop.
    "skills/agy-implement/SKILL.md": {
        "required": (
            '"$DEV_LEAD/scripts/snapshot-refs.sh" check "$WORKTREE" '
            '"$RUN_DIR/remote-refs.before" || exit 1',
            '"$DEV_LEAD/scripts/leg-log-check.sh" agy-implement "$RUN_DIR/impl.json" || exit 1',
            # the launch's own lines: the check reads the JSON, and stderr must not run into it
            '    --output-format json \\\n    --print-timeout 20m0s > "$RUN_DIR/impl.json" 2> "$RUN_DIR/impl.err"\n',
        ),
        "forbidden": ("remote-refs.after",),
    },
    "skills/opencode-implement/SKILL.md": {
        "required": (
            '"$DEV_LEAD/scripts/snapshot-refs.sh" check "$WORKTREE" '
            '"$RUN_DIR/remote-refs.before" || exit 1',
        ),
        "forbidden": ("remote-refs.after",),
    },
}


def check_delegate_guardrails():
    for name, rules in DELEGATE_GUARDRAILS.items():
        path = ROOT / name
        if not path.is_file():
            continue                          # check_structure() reports it
        text = path.read_text(encoding="utf-8")
        for required in rules["required"]:
            if required not in text:
                err(rel(path), f"missing required delegate guardrail: {required}")
        for forbidden in rules["forbidden"]:
            if forbidden in text:
                err(rel(path), f"unsafe delegate handoff still contains: {forbidden}")


# ---- delegate audit trails: preserve identity and valid Gemini tier pairs ----
CURSOR_AUDIT_OUTPUTS = {
    "skills/cursor-adversarial-review/SKILL.md": "review",
    "skills/cursor-implement/SKILL.md": "impl",
}
AGY_ROLE_SKILLS = (
    "skills/agy-adversarial-review/SKILL.md",
    "skills/agy-implement/SKILL.md",
)
AGY_MODEL_RE = re.compile(
    r"^AGY_MODEL=gemini-[A-Za-z0-9._-]+-(?:low|medium|high)$",
    re.M,
)


def check_delegate_audit_trails():
    for name, stem in CURSOR_AUDIT_OUTPUTS.items():
        path = ROOT / name
        if not path.is_file():
            continue                          # check_structure() reports it
        text = path.read_text(encoding="utf-8")
        required = (
            "--output-format json",
            f'> "$RUN_DIR/{stem}.json" 2> "$RUN_DIR/{stem}.err"',
            "request_id",
        )
        for fragment in required:
            if fragment not in text:
                err(rel(path), f"missing required audit trail: {fragment}")
        if "--output-format text" in text:
            err(rel(path), "text output drops request_id; use JSON audit output")

    for name in AGY_ROLE_SKILLS:
        path = ROOT / name
        if not path.is_file():
            continue                          # check_structure() reports it
        text = path.read_text(encoding="utf-8")
        code = "\n".join(line for _, line in bash_blocks(text))
        if AGY_MODEL_RE.search(code) is None:
            err(rel(path), "missing AGY_MODEL=gemini-...-<tier> declaration")
        if '--model "$AGY_MODEL"' not in code:
            err(rel(path), 'does not use its declared model: --model "$AGY_MODEL"')
        if "AGY_EFFORT" in code or "--effort" in code:
            err(rel(path), "--effort/AGY_EFFORT is redundant — the model suffix IS the effort (fad0ef0)")


# ---- launch: the prose must not contradict data/launch.json ----
def _check_timeout_block(path, name, spec):
    """data/launch.json `timeout` (0.6.126): a wall-clock cap per role, and overrides that name the measurement
    behind each number. An unreadable cap fails at launch time, in the middle of a round -- so it fails here."""
    import importlib.util
    _spec = importlib.util.spec_from_file_location("dev_lead_with_timeout", Path(__file__).resolve().parent / "with-timeout.py")
    _wt = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_wt)

    def positive(v):
        # the wrapper's own validator: a number lint passes must be one the wrapper will run
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            return False
        try:
            return _wt.parse_minutes(repr(v)) > 0
        except ValueError:
            return False
    t = spec.get("timeout")
    if not isinstance(t, dict):
        err(rel(path), f"adapter '{name}' has no 'timeout' object (leg-cmd.sh wraps every paid leg in a cap)")
        return
    roles = spec.get("role", {})
    no_cap = t.get("no_cap", {})
    for role in roles:
        if role in t and t[role] is None:
            # a launcher that returns before the work ends has nothing to cap -- but the reason must be written down
            if not (isinstance(no_cap, dict) and isinstance(no_cap.get(role), str) and no_cap[role].strip()):
                err(rel(path), f"adapter '{name}' timeout.{role} is null (no cap) but timeout.no_cap.{role} gives no reason")
        elif not positive(t.get(role)):
            err(rel(path), f"adapter '{name}' timeout.{role} must be a positive number of minutes (or null with a no_cap reason), got {t.get(role)!r}")
    overrides = t.get("overrides", [])
    if not isinstance(overrides, list):
        err(rel(path), f"adapter '{name}' timeout.overrides must be a list")
        return
    for i, o in enumerate(overrides):
        where = f"adapter '{name}' timeout.overrides[{i}]"
        if not isinstance(o, dict):
            err(rel(path), f"{where} must be an object")
            continue
        if not (isinstance(o.get("model"), str) and o["model"]):
            err(rel(path), f"{where} needs a non-empty 'model' glob")
        if not positive(o.get("minutes")):
            err(rel(path), f"{where} needs 'minutes' as a positive number, got {o.get('minutes')!r}")
        if not (isinstance(o.get("why"), str) and o["why"].strip()):
            err(rel(path), f"{where} needs a 'why': the measurement behind the number")
        if "role" in o and o["role"] not in roles:
            err(rel(path), f"{where} names role {o['role']!r}, which '{name}' does not have")
        if "effort" in o and not (isinstance(o["effort"], str) and o["effort"]):
            err(rel(path), f"{where} 'effort' must be a non-empty string")


def check_launch():
    """Hold the skills' launch prose to the declared launch mechanics.

    Measured 2026-09-08: five wrong launch commands in one session, every one
    contradicted by a line already in this repo. The lead had been told, in
    each leg's opening section, to read the runtime file first. Another
    paragraph does not fix that, so the launch command now comes out of
    data/launch.json via scripts/leg-cmd.sh -- and this rule keeps the prose
    from drifting away from that file underneath it.
    """
    path = ROOT / "data" / "launch.json"
    if not path.is_file():
        err("data/launch.json", "missing (launch mechanics scripts/leg-cmd.sh reads)")
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        err(rel(path), f"invalid JSON: {e}")
        return

    declared = {k for k in data if not k.startswith("_")}

    # 1. the same adapter set as the accounting model -- a family you can
    #    dispatch must be a family you can compose a launch command for
    if declared != set(FAMILIES):
        err(rel(path), f"adapters {sorted(declared)} != skills on disk {sorted(FAMILIES)}")

    for name in sorted(declared & set(FAMILIES)):
        spec = data[name]
        for field in ("cli", "role", "effort", "verified"):
            if field not in spec:
                err(rel(path), f"adapter '{name}' has no '{field}'")
        _check_timeout_block(path, name, spec)
        eff = spec.get("effort", {})
        mech = eff.get("mechanism")
        if mech not in ("model_suffix", "flag", "config_only", "none"):
            err(rel(path), f"adapter '{name}' has unknown effort mechanism {mech!r}")
        if mech == "flag" and not eff.get("flag"):
            err(rel(path), f"adapter '{name}' declares a flag mechanism but names no flag")
        only = eff.get("applies_to_role")
        if only is not None and only not in spec.get("role", {}):
            err(rel(path), f"adapter '{name}' scopes its effort to role {only!r}, which it does not have")

        # 2. the drift-catcher, rewritten 2026-09-08 after a four-leg review
        #    demonstrated the first version caught only the ONE shape its
        #    author had mutation-tested against. Measured slips: `--effort` on
        #    the column-0 starter line (which is how EVERY launch block in this
        #    repo starts), `--effort=medium`, `-e high`, tab indents; plus two
        #    false positives on prose that merely mentions the flag, and total
        #    exemption for `flag` adapters -- so the wrong-flag-name mistake
        #    that motivated the whole change was outside its reach.
        #
        #    So: parse fenced blocks into logical commands and inspect the
        #    invocation, instead of pattern-matching lines. Prose cannot false
        #    positive because prose is not in a fence.
        for skill in sorted((ROOT / "skills").glob(f"{name}-*/SKILL.md")):
            role = "implement" if skill.parent.name.endswith("-implement") else "review"
            # A shipped skill with no launch row is a skill the mandated
            # composition path cannot serve: dev-lead requires every launch to be
            # composed with leg-cmd.sh, and leg-cmd exits 1 on a missing role.
            # Measured 2026-09-13: grok-implement shipped that way, so grok could
            # not be used as an implementer through the only sanctioned path.
            if role not in spec.get("role", {}):
                err(rel(skill), f"ships as a {role} leg but data/launch.json has no "
                                f"{name} role.{role} — `leg-cmd.sh {name} {role}` "
                                "exits 1, and dev-lead mandates that path")
            # A role may run a different CLI (codex review is `codex exec` while
            # codex implement stays on the companion), so detect by the role's.
            role_cli = (spec.get("role", {}).get(role) or {}).get("cli", spec["cli"])
            for lineno, cmdline in _launch_commands(skill, role_cli.split()[0]):
                _check_effort_spelling(skill, lineno, cmdline, name, role, eff,
                                       (spec.get("role", {}).get(role) or {}).get("argv"))
            # The adapter's other CLI in this role's skill is a documented
            # fallback (codex review's companion `adversarial-review`), and that
            # path has no effort flag: one there is parsed as prompt text.
            if role_cli.split()[0] != spec["cli"].split()[0]:
                for lineno, cmdline in _launch_commands(skill, spec["cli"].split()[0]):
                    if _EFFORT_TOKEN.search(cmdline):
                        err(f"{rel(skill)}:{lineno}",
                            f"the {name} {role} fallback launch passes --effort/-e, but that "
                            f"path has no effort flag -- it is parsed as prompt text")


def _check_codex_exec_stdin():
    """Every `codex exec` launch in a fenced block of a codex skill or reference closes or feeds its stdin.

    `codex exec` with an argv prompt reads "additional input" from stdin when stdin is not a terminal, and with
    stdin left open (a host background task, Git Bash on Windows) it prints `Reading additional input from
    stdin...` and waits forever: measured 2026-09-07 (a review) and again on Windows (an implement run that sat
    ~45 minutes). A redirect from a file feeds it (`-- - < framed-prompt.md`) or closes it (`< /dev/null`); a
    launch with neither is the hang, whatever the role, whatever the platform's shell."""
    for md in sorted((ROOT / "skills").glob("codex-*/**/*.md")):      # SKILL.md and references/ alike
        for lineno, cmdline in _launch_commands(md, "codex"):
            if cmdline.lstrip().startswith("#"):
                continue                                              # a fenced comment is not a launch
            # one logical line can chain several launches: judge each command on its own
            #   (a single `&` backgrounds the command before it, so it separates too: `2>&1` and `&>` do not)
            for command in re.split(r"&&|\|\||;|(?<![>&])&(?![>&\d])", cmdline):
                stages = command.split("|")
                for n, stage in enumerate(stages):
                    if not re.search(r"(?:^|[\s(])codex\s+exec\b", stage):
                        continue
                    if n > 0:
                        continue                                      # a pipe feeds (and ends) its stdin
                    # a file on stdin (not a `<placeholder>` of the recipe: `-m <model>`, `< <prompt file>`), or a
                    # heredoc / here-string / process substitution
                    if re.search(r"(?:^|\s)\d?<(?![<(])\s*(?!\w[\w-]*>)(?!<)\S", stage) \
                            or re.search(r"<<|<\(", stage):
                        continue
                    err(f"{rel(md)}:{lineno}",
                        "`codex exec` launch with no stdin redirect: with stdin left open it prints 'Reading "
                        "additional input from stdin...' and waits forever -- add `< /dev/null` (argv prompt) "
                        "or feed the prompt file (`-- - < framed-prompt.md`)")


_EFFORT_TOKEN = re.compile(r"(?:^|\s)(--effort|-e)(?:[=\s]|$)")
_DEPTH_FLAGS = ("--effort", "-e", "--variant")


def _launch_commands(path, cli):
    """Yield (lineno, joined command) for each launch of `cli` in a fenced block.

    Only fenced blocks: a sentence in prose that mentions a flag is not a
    launch and must not be flagged. Backslash continuations are joined, so a
    flag on any physical line of the invocation is seen.
    """
    out, in_fence, buf, start = [], False, None, 0
    for i, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if raw.lstrip().startswith("```"):
            in_fence = not in_fence
            if not in_fence and buf is not None:
                out.append((start, " ".join(buf))); buf = None
            continue
        if not in_fence:
            continue
        line = raw.strip()
        if buf is not None:
            buf.append(line.rstrip("\\").strip())
            if not line.endswith("\\"):
                out.append((start, " ".join(buf))); buf = None
            continue
        # A leg-cmd.sh call COMPOSES a launch; its --effort is leg-cmd's own
        # argument, spelled the same for every adapter, not the CLI's flag.
        if re.search(r"leg-cmd\.sh[\"']?\s+[\w-]+\s+(?:review|implement)\b", line) \
                and not re.match(rf"^(?:\S*/)?{re.escape(cli)}\s", line):
            continue
        # a launch starts with the CLI name, or `node .../<cli>` style wrappers
        if re.match(rf"^(?:\S*/)?{re.escape(cli)}\b", line) or f" {cli} " in f" {line} ":
            start, buf = i, [line.rstrip("\\").strip()]
            if not line.endswith("\\"):
                out.append((start, " ".join(buf))); buf = None
    if buf is not None:
        out.append((start, " ".join(buf)))
    return out


def _check_effort_spelling(skill, lineno, cmdline, adapter, role, eff, argv=None):
    import roster as _roster   # the one copy of the per-role rule
    mech = _roster.mechanism_for_role(eff, role, argv) if eff.get("mechanism") else None
    has_effort_flag = bool(_EFFORT_TOKEN.search(cmdline))

    if mech in ("model_suffix", "none"):
        if has_effort_flag:
            err(f"{rel(skill)}:{lineno}",
                f"launch passes --effort/-e, but {adapter} uses effort mechanism "
                f"'{mech}' -- run scripts/leg-cmd.sh for the right spelling")
    elif mech == "config_only":
        if has_effort_flag:
            err(f"{rel(skill)}:{lineno}",
                f"launch passes --effort, but {adapter}'s {role} path has no effort "
                f"flag at all (it reads {eff.get('config_key')} from "
                f"{eff.get('config_file')})")
    elif mech == "flag":
        # codex's knob differs by role: `task --effort` to implement, `codex exec
        # -c model_reasoning_effort=` to review (0.6.28).
        # An argv-decided role outside applies_to_role names no flag of its own;
        # `--effort` is the default leg-cmd.sh reports too.
        want = (eff.get("flag_by_role") or {}).get(role, eff.get("flag", "--effort"))
        # The wrong-flag-name mistake, and it is not "the right knob is
        # missing" -- a command carrying BOTH its own knob and a neighbouring
        # family's is just as wrong, and that is the shape a lead produces
        # when copying between legs. So: any depth flag that is not this
        # adapter's own is an error, present alongside the right one or not.
        for other in _DEPTH_FLAGS:
            if other == want:
                continue
            if re.search(rf"(?:^|\s){re.escape(other)}(?:[=\s]|$)", cmdline):
                err(f"{rel(skill)}:{lineno}",
                    f"launch passes '{other}', but {adapter}'s depth knob is "
                    f"'{want}' -- the wrong-flag-name mistake")
        if want == "-m":
            # opencode 2: the effort is a #suffix on -m's value, so the flag alone
            # (always present) proves nothing.
            ok = re.search(r"(?:^|\s)-m\s+['\"]?[^\s'\"]*#", cmdline)
        else:
            ok = want and re.search(rf"(?:^|[\s\"']){re.escape(want)}(?:[=\s]|$)", cmdline)
        if want and not ok:
            err(f"{rel(skill)}:{lineno}",
                f"launch omits '{want}'; {adapter} silently takes the provider "
                f"default without it")


# ---- families: the accounting model must match what is on disk ----
def check_families():
    path = ROOT / "data" / "families.json"
    if not path.is_file():
        err("data/families.json", "missing (the cross-family accounting model)")
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        err(rel(path), f"invalid JSON: {e}")
        return

    adapters = data.get("adapters", {})
    families = data.get("families", {})

    # 1. the declared adapters ARE the families on disk — three-way agreement
    #    between this file, lint.py's own tuple, and the skills tree
    if set(adapters) != set(FAMILIES):
        err(rel(path), f"adapters {sorted(adapters)} != skills on disk {sorted(FAMILIES)}")

    # 2. every family an adapter claims to serve must be declared
    for name, spec in adapters.items():
        served = spec.get("serves") or []
        if not served:
            err(rel(path), f"adapter '{name}' serves nothing")
        for fam in served:
            if fam not in families:
                err(rel(path), f"adapter '{name}' serves undeclared family '{fam}'")

    # 3. every declared family must be reachable through some adapter
    reachable = {f for spec in adapters.values() for f in (spec.get("serves") or [])}
    for fam in families:
        if fam not in reachable:
            err(rel(path), f"family '{fam}' is declared but no adapter serves it")

    # 4. the un-accountable case must exist and be marked — if every family
    #    is accounting_valid, the stealth-model hazard has been edited away
    invalid = [f for f, spec in families.items() if not spec.get("accounting_valid", True)]
    if not invalid:
        err(rel(path), "no family is marked accounting_valid:false — the "
                       "stealth-model hazard is missing from the model")
    for fam in invalid:
        if not families[fam].get("why"):
            err(rel(path), f"family '{fam}' is accounting-invalid without a 'why'")

    # 5. a multi-family adapter must SAY so where a lead actually reads it,
    #    or the adapter/family distinction is invisible at the point of use
    for name, spec in adapters.items():
        served = spec.get("serves") or []
        if len(served) < 2:
            continue
        runtime = ROOT / "skills" / f"{name}-adversarial-review" / "references" / f"{name}-runtime.md"
        if not runtime.is_file():
            continue  # already reported by check_structure
        text = runtime.read_text(encoding="utf-8")
        missing = [f for f in served if f != "unknown" and f.lower() not in text.lower()]
        if missing:
            err(rel(runtime),
                f"adapter serves {served} but its runtime file never names {missing} — "
                "a lead reading only this file cannot account the family correctly")


# ---- skill-rules: a trim must not drop a rule or grow the lead skill ----
#
# A text guard is a tripwire for a reviewer, not a proof that a rule's meaning
# survived. Read the diff. Collapsing whitespace lets a wrapped clause be
# anchored whole, but only runs of ASCII space, tab, CR and LF — a
# non-breaking space does not stand in for an ordinary one. The match ignores
# fenced code, HTML comments, strikethrough and `<details hidden>`, so a rule
# quoted as an example is not the rule. `in_fence: true` is the opposite: the
# needle is a command that lives in a fence, and it is matched there only.
#
# Against the base revision, an id's must_contain may change only when the new
# wording still contains the old, or the id is listed in that skill's
# `reworded` map with a non-empty reason. An id may disappear only when it is
# listed in `retired` with a non-empty reason. max_bytes may not rise. A
# reworded or retired id that is not in the base is an error, and a retired
# id that is still present is an error. Neither map makes a hollowed sentence
# honest by itself; it makes the change visible in the manifest diff.
#
# MIN_LEAD_SKILL_RULES is a floor, not the inventory. The guard was added with
# 120 clauses and the review fixes took it well past that, so 100 is the line
# below which the manifest has been hollowed out: one surviving rule, or the
# lead entry swapped for another file, would otherwise still be a nonempty
# list. The exact ids live in data/skill-rules.json and may grow; retiring
# one does not lower this floor. MIN_MUST_CONTAIN is the same kind of line
# for a single anchor: below it the needle is a prefix, not a clause.
LEAD_SKILL_RULES = "skills/dev-lead/SKILL.md"
MIN_LEAD_SKILL_RULES = 100
MUST_CONTAIN_MAX = 400
MIN_MUST_CONTAIN = 24
# Not `\s`: that matches a non-breaking space and the other Unicode spaces,
# so a command whose gaps were swapped for U+00A0 still looked intact.
_RULE_WS = re.compile(r"[ \t\r\n]+")
# `C:\x` and `C:/x` are absolute on Windows. On Linux Path does not treat a
# drive prefix as absolute, so the prefix is rejected by name.
_DRIVE_ABS = re.compile(r"^[A-Za-z]:")
_DETAILS_OPEN = re.compile(r"<details\b[^>]*\bhidden\b[^>]*>", re.IGNORECASE)
_DETAILS_CLOSE = re.compile(r"</details\s*>", re.IGNORECASE)


def _norm_rule_text(text):
    """Collapse runs of space, tab, CR and LF to one space.

    Wrapped indentation and a CRLF checkout still match the same clause.
    A non-breaking space is not in the class, so it does not match an ASCII
    space. Uniqueness is counted on this text, not on the raw file.
    """
    return _RULE_WS.sub(" ", text).strip()


def _lf_bytes(blob):
    """The budget is the LF file. A Windows autocrlf checkout must not fail it."""
    return blob.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _relative_skill_path(name):
    """False for a non-string, an empty path, an absolute path, or `..`."""
    if not isinstance(name, str) or not name:
        return False
    if name.startswith(("/", "\\")) or _DRIVE_ABS.match(name):
        return False
    if ".." in Path(name).parts:
        return False
    return True


def _fence_mark(line):
    """(char, length, rest) when `line` is a ``` or ~~~ fence line, else None.

    CommonMark: up to three leading spaces, then a run of at least three
    backticks or tildes. A tab is not that indent.
    """
    if line.startswith("\t"):
        return None
    indent = 0
    while indent < len(line) and line[indent] == " ":
        indent += 1
        if indent > 3:
            return None
    if indent >= len(line) or line[indent] not in "`~":
        return None
    ch = line[indent]
    end = indent
    while end < len(line) and line[end] == ch:
        end += 1
    if end - indent < 3:
        return None
    return ch, end - indent, line[end:]


def _mask_skill_regions(text):
    """(visible, fenced, problems) for one skill file.

    `visible` is the file with fenced blocks, HTML comments, `<details hidden>`
    and `~~strikethrough~~` replaced by a NUL, so a needle cannot join across
    a region that was masked out. `fenced` is only the inside of the fences.
    An unclosed `<!--` masks through EOF and is an error. An unclosed fence
    is an error. An unclosed strikethrough or `<details hidden>` masks through
    EOF: the hidden rules then fail as missing, which is the tripwire.
    """
    visible = []
    fenced = []
    problems = []

    def emit_visible(chunk):
        if not chunk:
            return
        visible.append(chunk)
        if not fenced or fenced[-1] != "\x00":
            fenced.append("\x00")

    def emit_mask():
        if not visible or visible[-1] != "\x00":
            visible.append("\x00")
        if not fenced or fenced[-1] != "\x00":
            fenced.append("\x00")

    def emit_fence(chunk):
        if not chunk:
            return
        fenced.append(chunk)
        if not visible or visible[-1] != "\x00":
            visible.append("\x00")

    state = "prose"
    fence_ch, fence_len = "", 0
    i, n = 0, len(text)
    while i < n:
        if state == "fence":
            nl = text.find("\n", i)
            line = text[i:] if nl == -1 else text[i:nl]
            marker_line = line[:-1] if line.endswith("\r") else line
            mark = _fence_mark(marker_line)
            if (mark and mark[0] == fence_ch and mark[1] >= fence_len
                    and mark[2].strip() == ""):
                emit_mask()
                state = "prose"
            else:
                emit_fence(line)
                if nl != -1:
                    emit_fence("\n")
            i = n if nl == -1 else nl + 1
            continue
        if state == "comment":
            end = text.find("-->", i)
            if end == -1:
                emit_mask()
                i = n
                continue
            emit_mask()
            i = end + 3
            state = "prose"
            continue
        if state == "details":
            close = _DETAILS_CLOSE.search(text, i)
            if not close:
                emit_mask()
                i = n
                continue
            emit_mask()
            i = close.end()
            state = "prose"
            continue
        if state == "strike":
            end = text.find("~~", i)
            if end == -1:
                emit_mask()
                i = n
                continue
            emit_mask()
            i = end + 2
            state = "prose"
            continue

        line_start = i == 0 or text[i - 1] == "\n"
        nl = text.find("\n", i)
        limit = n if nl == -1 else nl
        if line_start:
            line = text[i:] if nl == -1 else text[i:nl]
            marker_line = line[:-1] if line.endswith("\r") else line
            mark = _fence_mark(marker_line)
            if mark:
                fence_ch, fence_len = mark[0], mark[1]
                state = "fence"
                emit_mask()
                i = n if nl == -1 else nl + 1
                continue

        comment_at = text.find("<!--", i, limit)
        strike_at = text.find("~~", i, limit)
        details = _DETAILS_OPEN.search(text, i, limit)
        candidates = []
        if comment_at != -1:
            candidates.append((comment_at, "comment"))
        if strike_at != -1:
            candidates.append((strike_at, "strike"))
        if details:
            candidates.append((details.start(), "details"))
        if not candidates:
            emit_visible(text[i:limit])
            if nl == -1:
                i = n
            else:
                emit_visible("\n")
                i = nl + 1
            continue
        pos, kind = min(candidates)
        emit_visible(text[i:pos])
        if kind == "comment":
            i = pos + 4
            state = "comment"
        elif kind == "strike":
            i = pos + 2
            state = "strike"
        else:
            i = details.end()
            state = "details"
    if state == "comment":
        problems.append("unclosed HTML comment masks the rest of the file")
    if state == "fence":
        problems.append("unbalanced fence")
    return "".join(visible), "".join(fenced), problems


def _skill_rules_skip(why):
    note(f"skill-rules baseline comparison skipped: {why}")


def _skill_rules_base():
    """(label, skills) from the base revision, or None when comparison does not run.

    The base is the one check_version_moves_with_content uses. LINT_BASE set
    to the all-zero sha is the push that creates master: a note, there is no
    earlier tree. Any other LINT_BASE that does not resolve is an error — CI
    named a base and it is gone. The default origin/master being unavailable,
    or a resolved base that has no data/skill-rules.json, is a note, never
    silence. The file is new in the commit that adds the guard, and a run
    that guarded nothing has to say so.
    """
    base = os.environ.get(LINT_BASE_ENV, "").strip()
    if base and set(base) == {"0"}:
        _skill_rules_skip(
            f"{LINT_BASE_ENV} is the all-zero sha (the push that creates master)")
        return None
    label = base or "origin/master"
    try:
        base_sha = _git("rev-parse", "--verify", "--quiet", f"{label}^{{commit}}")
        blob = _git("show", f"{base_sha}:data/skill-rules.json") if base_sha else None
    except OSError as e:
        why = f"git failed ({e})"
        if base:
            err("data/skill-rules.json",
                f"{LINT_BASE_ENV}='{base}' does not resolve, so the skill-rules "
                f"baseline comparison was NOT checked -- {why}")
        else:
            _skill_rules_skip(why)
        return None
    if not base_sha:
        why = f"cannot resolve '{label}'"
        if base:
            err("data/skill-rules.json",
                f"{LINT_BASE_ENV}='{base}' does not resolve, so the skill-rules "
                f"baseline comparison was NOT checked -- {why}")
        else:
            _skill_rules_skip(why)
        return None
    if not blob:
        _skill_rules_skip(f"{label} has no data/skill-rules.json")
        return None
    try:
        data = json.loads(blob)
    except RecursionError:
        err("data/skill-rules.json",
            "base skill-rules.json is invalid JSON: nested too deeply")
        return None
    except json.JSONDecodeError as e:
        err("data/skill-rules.json", f"base skill-rules.json is invalid JSON: {e}")
        return None
    except ValueError as e:
        err("data/skill-rules.json", f"base skill-rules.json is invalid JSON: {e}")
        return None
    skills = data.get("skills") if isinstance(data, dict) else None
    if not isinstance(skills, dict):
        err("data/skill-rules.json", 'base skill-rules.json has no "skills" object')
        return None
    return label, skills


def _reason_map(spec, key, name):
    """`reworded` or `retired`: id to a non-empty reason. Shape errors are reported."""
    if not isinstance(spec, dict) or key not in spec:
        return {}
    raw = spec.get(key)
    if not isinstance(raw, dict):
        err(name, f"{key} is not an object")
        return {}
    out = {}
    for rid, reason in raw.items():
        if not isinstance(rid, str) or not rid:
            err(name, f"{key} has a key that is not a rule id")
            continue
        if not isinstance(reason, str) or reason.strip() == "":
            err(name, f"{key} {rid}: reason is empty")
            continue
        out[rid] = reason.strip()
    return out


def _index_rules(rules):
    """(ids, id -> normalised must_contain) for the well-formed rules in the list."""
    ids, needles = set(), {}
    if not isinstance(rules, list):
        return ids, needles
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        rid = rule.get("id")
        if not isinstance(rid, str) or not rid or rid in ids:
            continue
        ids.add(rid)
        needle = rule.get("must_contain")
        if isinstance(needle, str):
            needles[rid] = _norm_rule_text(needle)
    return ids, needles


def _hold_skill_rules_to_base(skills):
    """Ids, their wording, and max_bytes, against the base.

    A missing id is a drop unless `retired` names it with a reason. A changed
    must_contain must still contain the base wording unless `reworded` names
    it with a reason. An id in either map that the base does not have is an
    error, and so is a retired id that is still in the rules. The shape of
    both maps, and a retired id that is still present, are checked even when
    the base comparison itself is skipped.
    """
    found = _skill_rules_base()
    label, base_skills = found if found else (None, {})
    current = {}
    for name, spec in skills.items():
        if not isinstance(name, str) or not isinstance(spec, dict):
            continue
        reworded = _reason_map(spec, "reworded", name)
        retired = _reason_map(spec, "retired", name)
        cur_ids, cur_needles = _index_rules(spec.get("rules"))
        for rid in retired:
            if rid in cur_ids:
                err(name, f"retired {rid}: still present")
        current[name] = (reworded, retired, cur_ids, cur_needles)
    if label is None:
        return
    seen_base = set()
    for name, base_spec in base_skills.items():
        if not isinstance(name, str) or not isinstance(base_spec, dict):
            continue
        seen_base.add(name)
        base_ids, base_needles = _index_rules(base_spec.get("rules"))
        base_reworded = _reason_map(base_spec, "reworded", name)
        base_retired = _reason_map(base_spec, "retired", name)
        reworded, retired, cur_ids, cur_needles = current.get(
            name, ({}, {}, set(), {}))
        # A transition record is valid for the change that makes it AND stays valid, unchanged, in the commits after it
        # (the committed tree is its own next base: a landed retirement must not turn the next lint red). It never
        # licenses a second change: an id retired in the base may be listed again with the same reason; a reworded id
        # whose wording changed AGAIN needs a NEW reason.
        for rid in reworded:
            if rid not in base_ids:
                err(name, f"reworded {rid}: not a rule id in {label}")
            elif (cur_needles.get(rid) == base_needles.get(rid)
                    and reworded[rid] != base_reworded.get(rid)):
                err(name, f"reworded {rid}: the wording is unchanged from {label}; remove the entry")
            elif (cur_needles.get(rid) != base_needles.get(rid)
                    and reworded[rid] == base_reworded.get(rid)):
                err(name, f"reworded {rid}: the wording changed again; give a NEW reason (the reason in {label} was for the earlier change)")
        for rid in retired:
            if rid not in base_ids and rid not in base_retired:
                err(name, f"retired {rid}: not a rule id in {label}")
        for rid in base_ids:
            if rid not in cur_ids:
                if rid not in retired:
                    err(name, f"rule {rid}: dropped compared with {label}")
                continue
            old = base_needles.get(rid)
            new = cur_needles.get(rid)
            if not isinstance(old, str) or old == "" or not isinstance(new, str):
                continue
            if new != old and old not in new and rid not in reworded:
                err(name, f"rule {rid}: must_contain no longer contains the "
                          f"wording in {label}; list it in \"reworded\" with a reason")
        cur = skills.get(name)
        base_max = base_spec.get("max_bytes")
        if isinstance(base_max, bool) or not isinstance(base_max, int):
            continue
        cur_max = cur.get("max_bytes") if isinstance(cur, dict) else None
        if isinstance(cur_max, bool) or not isinstance(cur_max, int):
            continue
        if cur_max > base_max:
            err(name, f"max_bytes {cur_max} is above the {base_max} in {label}")
    for name, (reworded, retired, _ids, _needles) in current.items():
        if name in seen_base:
            continue
        for rid in reworded:
            err(name, f"reworded {rid}: not a rule id in {label}")
        for rid in retired:
            err(name, f"retired {rid}: not a rule id in {label}")


def check_skill_rules():
    """The sentences in data/skill-rules.json stay, and the file does not grow.

    Item 6 moves incident narrative out of the lead skill. A rule that moves
    with it is a rule the lead may not read. Each must_contain is a clause of
    at least 24 characters, compared after space/tab/CR/LF are collapsed,
    unique outside fences, comments, strikethrough and hidden details — or,
    with in_fence, unique inside the fences. max_bytes is a budget a later
    trim lowers, so the file may only shrink.

    A text guard is a tripwire for a reviewer, not a proof that a rule's
    meaning survived.
    """
    try:
        _check_skill_rules()
    except RecursionError:
        err("data/skill-rules.json", "invalid JSON: nested too deeply")
    except ValueError as e:
        err("data/skill-rules.json", f"invalid JSON: {e}")
    except OSError as e:
        err("data/skill-rules.json", f"unreadable: {e}")


def _check_skill_rules():
    path = ROOT / "data" / "skill-rules.json"
    # stat() rather than is_file(), as in the per-skill check below: from 3.14
    # is_file() answers False for an unsearchable data/ (EACCES) too.
    try:
        st = path.stat()
    except FileNotFoundError:
        st = None
    except OSError as e:
        if e.errno != errno.ENOTDIR:
            err(rel(path), f"unreadable: {e}")
            return
        st = None
    if st is None or not stat.S_ISREG(st.st_mode):
        err("data/skill-rules.json", "missing (rule sentences a trim must not drop)")
        return
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        err(rel(path), f"invalid JSON: {e}")
        return
    except OSError as e:
        err(rel(path), f"unreadable: {e}")
        return
    try:
        data = json.loads(raw)
    except RecursionError:
        err(rel(path), "invalid JSON: nested too deeply")
        return
    except json.JSONDecodeError as e:
        err(rel(path), f"invalid JSON: {e}")
        return
    except ValueError as e:
        # A multi-thousand-digit integer trips the int-string limit inside the
        # decoder and raises ValueError, not JSONDecodeError. It is still a
        # bad manifest, and it must not take the rest of the run down with it.
        err(rel(path), f"invalid JSON: {e}")
        return
    skills = data.get("skills") if isinstance(data, dict) else None
    if not isinstance(skills, dict) or not skills:
        err(rel(path), 'has no "skills" object')
        return
    if LEAD_SKILL_RULES not in skills:
        err(LEAD_SKILL_RULES, "required (the lead skill's rules)")
    _hold_skill_rules_to_base(skills)

    for name, spec in skills.items():
        if not _relative_skill_path(name):
            err(rel(path), f"{name!r} is not a path inside the repo")
            continue
        if not isinstance(spec, dict):
            err(rel(path), f"{name}: skill entry is not an object")
            continue
        rules = spec.get("rules")
        if not isinstance(rules, list):
            err(rel(path), f"{name}: rules is not a list")
            if name == LEAD_SKILL_RULES:
                err(name, f"has 0 rules, fewer than the {MIN_LEAD_SKILL_RULES}-rule floor")
            continue
        if name == LEAD_SKILL_RULES and len(rules) < MIN_LEAD_SKILL_RULES:
            err(name, f"has {len(rules)} rules, fewer than the "
                      f"{MIN_LEAD_SKILL_RULES}-rule floor")
        if not rules:
            err(rel(path), f"{name}: rules is empty")
            continue
        max_bytes = spec.get("max_bytes")
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
            err(rel(path), f"{name}: max_bytes is missing or not an integer")
            continue
        skill = ROOT / name
        # resolve() follows symlinks. A lexical path inside the repo can still
        # name a file outside it; that file is not this skill.
        try:
            resolved = skill.resolve()
            resolved.relative_to(ROOT.resolve())
        except (OSError, RuntimeError) as e:
            # RuntimeError: a symlink loop, on Python before 3.13.
            err(name, f"unreadable: {e}")
            continue
        except ValueError:
            err(name, "resolves outside the repo")
            continue
        # stat() rather than is_file(): from Python 3.14 is_file() answers
        # False for ANY OSError, so a name the OS refuses (ENAMETOOLONG) would
        # be reported as missing instead of unreadable.
        try:
            st = skill.stat()
        except FileNotFoundError:
            err(name, "missing (named in data/skill-rules.json)")
            continue
        except OSError as e:
            if e.errno == errno.ENOTDIR:
                err(name, "missing (named in data/skill-rules.json)")
            else:
                err(name, f"unreadable: {e}")
            continue
        if not stat.S_ISREG(st.st_mode):
            err(name, "missing (named in data/skill-rules.json)")
            continue
        try:
            blob = skill.read_bytes()
        except OSError as e:
            err(name, f"unreadable: {e}")
            continue
        size = len(_lf_bytes(blob))
        if size > max_bytes:
            err(name, f"is {size} bytes, over the {max_bytes}-byte budget")
        try:
            # Match the raw text. `\r` is whitespace in _norm_rule_text, so a
            # CRLF checkout still contains the clause. Fences, comments,
            # strikethrough and hidden details are masked first: a sentence
            # that survives only as an example is not the rule.
            text = blob.decode("utf-8")
        except UnicodeDecodeError as e:
            err(name, f"not utf-8: {e}")
            continue
        visible, fenced, problems = _mask_skill_regions(text)
        for problem in problems:
            err(name, problem)
        norm_visible = _norm_rule_text(visible)
        norm_fenced = _norm_rule_text(fenced)
        seen = set()
        seen_needles = {}
        for rule in rules:
            if not isinstance(rule, dict):
                err(rel(path), f"{name}: a rule is not an object")
                continue
            rid = rule.get("id")
            if not isinstance(rid, str) or not rid:
                err(rel(path), f"{name}: a rule has no id")
                continue
            if rid in seen:
                err(name, f"rule {rid}: duplicated id")
                continue
            seen.add(rid)
            in_fence = False
            if "in_fence" in rule:
                in_fence = rule.get("in_fence")
                if not isinstance(in_fence, bool):
                    err(name, f"rule {rid}: in_fence is not a boolean")
                    continue
            needle = rule.get("must_contain")
            if not isinstance(needle, str):
                err(name, f"rule {rid}: must_contain is missing")
                continue
            needle = _norm_rule_text(needle)
            if needle == "":
                err(name, f"rule {rid}: must_contain is empty")
                continue
            if len(needle) < MIN_MUST_CONTAIN:
                err(name, f"rule {rid}: must_contain is {len(needle)} characters, "
                          f"under the {MIN_MUST_CONTAIN}-character minimum")
                continue
            if len(needle) > MUST_CONTAIN_MAX:
                err(name, f"rule {rid}: must_contain is {len(needle)} characters, "
                          f"over the {MUST_CONTAIN_MAX}-character limit")
                continue
            other = seen_needles.get(needle)
            if other is not None:
                err(name, f"rule {rid}: must_contain duplicates rule {other}")
                continue
            seen_needles[needle] = rid
            count = (norm_fenced if in_fence else norm_visible).count(needle)
            if count == 0:
                err(name, f"rule {rid}: must_contain is missing")
            elif count != 1:
                err(name, f"rule {rid}: must_contain is not unique ({count} times)")


#: Every check main() runs, as objects -- so a test can ask whether a check is
#: RUN, not merely whether its name appears somewhere in main()'s source.
def check_codex_exec_stdin():
    _check_codex_exec_stdin()


CHECKS = (check_structure, check_frontmatter, check_manifest,
          check_version, check_version_not_published,
          check_version_moves_with_content,
          check_links, check_paths, check_fences, check_mermaid,
          check_var_order,
          check_tracked, check_helper_args, check_sentinels, check_pairing_rule, check_leaf_rule,
          check_frozen_target,
          check_delegate_guardrails,
          check_delegate_audit_trails,
          check_families, check_launch, check_codex_exec_stdin, check_skill_rules)


def main():
    for check in CHECKS:
        check()
    if NOTES:
        # Before the verdict, not after: a note that scrolls past the word
        # "passed" is a note nobody reads.
        print(f"lint: {len(NOTES)} check(s) could not be decided:\n")
        for n in NOTES:
            print(f"  {n}")
        print()
    if ERRORS:
        print(f"FAIL — {len(ERRORS)} problem(s):\n")
        for e in ERRORS:
            print(f"  {e}")
        sys.exit(1)
    if NOTES:
        print("lint: no failures, but see the undecided check(s) above")
    else:
        print("lint: all checks passed")


if __name__ == "__main__":
    main()
