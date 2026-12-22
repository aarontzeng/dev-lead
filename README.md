<div align="center">

# dev-lead

**Cross-family delegation & adversarial review for CLI coding agents**
*Independence of training, not just of context.*

[![ci](https://github.com/aarontzeng/dev-lead/actions/workflows/ci.yml/badge.svg)](https://github.com/aarontzeng/dev-lead/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/tag/aarontzeng/dev-lead?label=release&color=2563eb)](https://github.com/aarontzeng/dev-lead/releases)
[![skills](https://img.shields.io/badge/skills-14-8A2BE2)](#whats-in-the-box)
[![adapters](https://img.shields.io/badge/adapters-6-0d9488)](#whats-in-the-box)
[![Claude Code plugin](https://img.shields.io/badge/Claude_Code-plugin-d97706)](#install)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

One agent leads. Others implement. **No change ever merges reviewed only by
its own model family** — and nothing a delegate says about its own work is
taken on trust.

A second *context* of your own model is a fresh look. A second *family* is a
different set of blind spots.

</div>

---

Checkout configuration guard: at execution time, `leg-cmd.sh` checks the
directory the CLI runs in (`--target` where the command hands it over or changes
into it, otherwise the caller's current directory; `--add-dir` directories are
not checked) and every parent up to the filesystem root, skipping the user's home
directory itself. Cursor checks `.cursor/hooks.json` and Claude
settings files with hooks; Codex checks `.codex/`; OpenCode checks `.opencode/`,
`.claude/skills/`, `.agents/skills/`, `opencode.jsonc`, and `opencode.json`. Empty directory trees are allowed, but
files and symlinks in the config directories are refused. OpenCode JSON must be
regular, at most 1 MiB, contain no `{env:` or `{file:` substitution, and contain
only `$schema` and `permission` as top-level keys. Cursor settings must be
regular, at most 1 MiB, parseable JSON without a `hooks` key. This is not a
general sandbox. For a trusted checkout, render again with
`--allow-checkout-config` to omit this check. OpenCode review's separate lockdown
check still applies. Claude review uses `--setting-sources user`; agy and grok
legs have no checkout check (agy was not probed).

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "ui-sans-serif, system-ui, sans-serif", "fontSize": "16px", "primaryTextColor": "#1f2937", "lineColor": "#64748b", "clusterBkg": "#f8fafc", "clusterBorder": "#cbd5e1"}, "flowchart": {"nodeSpacing": 40, "rankSpacing": 60, "padding": 12}}}%%
flowchart TB
    LEAD["🎛️ <b>dev-lead — the lead</b><br/>intake · dispatch · bounded rounds<br/>verifies everything itself · holds the merge gate"]

    subgraph ONE["Single-family adapters — the CLI is the family"]
        direction LR
        C["<b>claude</b><br/>implement · adv-review<br/><i>Claude</i>"]
        X["<b>codex</b><br/>implement · adv-review<br/><i>GPT</i>"]
        G["<b>grok</b><br/>implement · adv-review<br/><i>Grok</i>"]
    end

    subgraph MANY["Multi-family adapters — the pinned model decides the family"]
        direction LR
        A["<b>agy</b><br/>implement · adv-review<br/><i>Gemini · Claude</i>"]
        U["<b>cursor</b><br/>implement · adv-review<br/><i>GPT · Claude · Grok · Kimi</i>"]
        O["<b>opencode</b><br/>implement · adv-review<br/><i>muse-spark · Nemotron · …</i>"]
    end

    LEAD --> ONE
    LEAD --> MANY

    classDef lead fill:#fef3c7,stroke:#d97706,stroke-width:3px,color:#78350f
    classDef claude fill:#fde8d8,stroke:#ea580c,stroke-width:2px,color:#7c2d12
    classDef gpt fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    classDef grok fill:#e5e7eb,stroke:#374151,stroke-width:2px,color:#111827
    classDef gemini fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef multi fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
    classDef free fill:#ccfbf1,stroke:#0d9488,stroke-width:2px,color:#134e4a
    class LEAD lead
    class C claude
    class X gpt
    class G grok
    class A gemini
    class U multi
    class O free
```

> [!IMPORTANT]
> **Adapters are not families.** The six boxes are *runtime adapters* —
> which CLI you drive. The cross-family rule is accounted in *model
> families* — whose training produced the output — and one adapter can serve
> several: agy exposes both Gemini and Claude pools; cursor pins whichever
> model you name; opencode serves muse-spark, Nemotron, and stealth models
> whose family is undisclosed. Every dispatch records the **adapter**, the
> **model actually served** (some adapters silently substitute — the runtime
> files show how to verify), and that model's **family**. The family column
> is the one the review rule reads; [`data/families.json`](data/families.json)
> is the machine-readable version the linter checks the docs against.

## In one minute

```bash
claude plugin marketplace add aarontzeng/dev-lead
claude plugin install dev-lead@dev-lead
```

Then, inside Claude Code, hand the lead a bounded task and say who does what:

```text
/dev-lead Implement the settings-page consolidation (roadmap item A).
          Delegate to codex gpt-5.6-terra; review with agy and opencode.
```

What happens next is the diagram below: the lead premise-checks the task
against the code, pins a base commit, dispatches into an isolated worktree,
re-runs the suite itself, watches every new regression test fail before it
passes, sends the frozen diff to reviewers from *other* families with
*different* briefs, verifies each finding against the code, and stops at the
merge gate: you approve the verdict and the diff, the lead merges, pushes,
and reports the resulting ref — or, with `merge_gate.mode = lead` in the
roster, a fully green verdict is its own approval and the lead lands it and
reports what qualified. Anything not green goes to you either way.

| Measured, not asserted | |
|---|---|
| **≈0 % overlap** | between the principal findings of parallel reviewers given *different briefs* (sequences / challenge / consistency / staleness) — extra legs pay only when the brief changes |
| **1 → 17 routes** | what one demand — "give the exact command and how many results it returned" — did to a single leg's enumeration on the same question |
| **3 readers missed, 1 executor found** | a cross-tenant leak that three reading legs (two of them frontier models) passed and the one executing leg reproduced in one round |
| **3 → 8 · 4 → 7 · 7 → 9** | known defects found once the suite's adversarial frame replaced a leg's previous brief — three known-answer targets, three runs per arm: Gemini 3.8 Flash (agy) and muse-spark 1.3 (opencode) against their plain brief, gpt-6-luna (codex) against the companion's own review prompt (of 21). The cost: Gemini's false positives rose 2 → 5 and its runs took 10–15 % longer |

## Why

Every coding model has blind spots, and a reviewer that shares the author's
training shares the author's blind spots. A second context lacks the author's
context bias; it does not lack the author's training. The API this family
habitually misremembers, the concurrency pattern it always believes is safe,
the error path it never imagines — a new context changes none of them.

So the rule is structural, not advisory:

| Principle | In practice |
|---|---|
| 🚫 **No self-family review** | GPT implemented → Gemini, Claude, or a named free-pool model reviews. HIGH-risk work takes **two** reviewers from two other families |
| 🔒 **Machine-enforced boundaries** | Read-only permission configs, sandboxes, and allow-lists — not "please don't edit anything" |
| 🧪 **Nothing trusted on self-report** | The lead re-runs tests itself, mutation-proofs every new regression test, and verifies every review finding before acting |
| 🙋 **A person approves the result; the lead lands it** | The verdict and the diff get a human yes — then merging and pushing are the lead's to do, in that run, without a second ask. Configurable (`merge_gate.mode`): `lead` makes a fully green verdict its own approval; anything not green still comes to you. Delegates never push |

OpenCode's project-file check does not verify merged user, parent, agent or managed configuration. Its read restrictions also do not prevent grep from exposing secrets in the target; see the [review skill](skills/opencode-adversarial-review/SKILL.md) before using it.

## If you already fan out in-process

Claude Code has a first-class in-process multi-agent mode: one script spawns
many subagents — parallel fan-out, pipelines, judge panels, adversarial
verify, loop-until-dry — each with its own context, brief and tool set. It is
good at scale, and most of [docs/methodology.md](docs/methodology.md) applies
to it unchanged. This suite is the same genus: deterministic fan-out, one
brief per leg, verify-don't-trust, a lead that synthesises and holds the gate.
It is a different species.

|  | In-process fan-out | dev-lead |
|---|---|---|
| **Each leg has its own** | context, brief, tool set, working directory | context, brief, tool set, working directory — **and training** |
| **Cost per leg** | seconds, inside one process | an external CLI process; 3–15 min is normal, and one measured round ran 176–874 s per leg |
| **Boundary** | the host's permission model, one policy for every leg | per adapter, machine-enforced where the runtime supports it — and labelled *instruction level* where it does not |
| **Preamble** | one is correct for every leg, by construction | one **per family**, or legs die silently (below) |
| **What survives the run** | the script | 14 skills, 6 adapters, six dated runtime references, a calibration journal, [`data/families.json`](data/families.json), and a CI check that fails the build if the pairing sentence stops appearing in any review skill |

The left column describes another product from its own documentation; nothing
in this repo measures it. Every cell on the right is cited in the files above.

**The experiment that would settle the first row has not been run here.** No
round in this repo puts four legs of ONE family against the same frozen target
and the same posed items, so every measurement varies family and process
together. What the repo can offer instead is the mechanism, in the research
pilot's own words: *a fan-out whose members search the same way multiplies
confidence without adding detection.* Measured four separate times, every one
on the lead's own instruments, and every miss was caught not by a second look
but by a method that fails differently.

The price is real and cuts the honest way. 2026-09-07: a lead wrote one
preamble for a four-leg round and copied it into all four briefs. It carried
one family's proven operating condition, which is wrong for the others. **agy**
auto-denies an unlisted shell command in headless mode and died in about ninety
seconds having read nothing. One preamble per family, or the leg is not slow —
it is gone.

## If you already prompt another pane

A terminal workspace manager for agents (herdr) lets one agent type into
another agent's interactive session, wait for it to settle, and read the screen back. That is a real
second family, one command away, and you can watch it think. It is the right
tool for a quick second opinion. It is not a review leg.

|  | Prompting an interactive pane | dev-lead leg |
|---|---|---|
| **Time to first answer** | one command; seconds for a small question | freeze, brief, launch; minutes |
| **A person in the loop** | watches, interrupts and redirects mid-run | reads the result |
| **What the reviewer reads** | the live working tree, including edits made while it reads | a frozen copy at one commit ([`freeze-target.sh`](scripts/freeze-target.sh)), bracketed before and after ([`verify-target.sh`](scripts/verify-target.sh)) |
| **Read-only** | a sentence in the prompt; the session keeps whatever write access it was started with | per adapter, machine-enforced where the runtime supports it |
| **Which model answered** | whatever the pane's picker was last set to, by whoever set it | an explicit `--model` on the launch ([`leg-cmd.sh`](scripts/leg-cmd.sh)), checked against [`data/families.json`](data/families.json) |
| **Context** | everything that pane was asked before | a new session per leg, one brief |
| **Evidence afterwards** | a screen that scrolls away | a log, checked for a run that never started or returned nothing ([`leg-log-check.sh`](scripts/leg-log-check.sh)) |

The left column is what one lead observed driving codex and agy panes through
herdr 0.9.5 on 2026-11-18: both answered, one returned a usable two-finding
review of a small commit in 22 seconds. Nothing in this repo measures whether
a pane finds more or fewer defects than a leg on the same target; the
difference claimed here is what can be shown afterwards, not what was found.

So use both, for different things. A pane is where a hunch gets a second
family's glance while a person watches. A leg is what the gate counts: the
round's report has to say which family read which commit under which boundary,
and a pane cannot say any of the three.

## How a run flows

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "ui-sans-serif, system-ui, sans-serif", "fontSize": "16px", "primaryTextColor": "#1f2937", "lineColor": "#64748b", "clusterBkg": "#f8fafc", "clusterBorder": "#cbd5e1"}, "flowchart": {"nodeSpacing": 48, "rankSpacing": 56, "padding": 14, "htmlLabels": true}}}%%
flowchart TB
    subgraph RUN["One run — each arrow is a gate the work has to earn"]
        direction LR
        T["📋 <b>Task</b>"]
        P0["<b>Phase 0 · Intake</b><br/>premise-check against the code<br/>risk class decides who implements"]
        P1["<b>Phase 1 · Dispatch</b><br/>BASE pinned to a SHA<br/>delegate in an isolated worktree"]
        P2["<b>Phase 2 · Rounds, 3 at most</b><br/>delegate implements → lead re-runs the suite,<br/>mutation-proofs new tests → cross-family review<br/>→ verified findings quoted back as the next round"]
        T --> P0 --> P1 --> P2
    end

    subgraph END["How a run ends"]
        direction LR
        M["<b>Phase 3 · Merge gate</b><br/>verdict + diff presented<br/>a person approves the result<br/>(merge_gate.mode=lead: a green verdict approves itself)"]
        F[["🚀 <b>Merge & push</b><br/>the lead, in the same run<br/>then reports the ref"]]
        H["🛑 <b>Report and hold</b><br/>round cap, fix churn, or a survivor<br/>worktree preserved — no merge"]
        M --> F
    end

    P2 -->|"no verified HIGH findings"| M
    P2 -.->|"a stop condition fired"| H

    classDef task fill:#f1f5f9,stroke:#64748b,stroke-width:2px,color:#1f2937
    classDef intake fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    classDef dispatch fill:#ccfbf1,stroke:#0d9488,stroke-width:2px,color:#134e4a
    classDef rounds fill:#fef3c7,stroke:#d97706,stroke-width:2.5px,color:#78350f
    classDef gate fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
    classDef push fill:#dcfce7,stroke:#16a34a,stroke-width:2.5px,color:#14532d
    classDef hold fill:#ffe4e6,stroke:#e11d48,stroke-width:2px,color:#881337
    class T task
    class P0 intake
    class P1 dispatch
    class P2 rounds
    class M gate
    class F push
    class H hold
```

Each arrow hides a gate that has to be *earned* — a premise checked against
the code rather than trusted, a suite the lead re-ran itself, a regression
test watched failing before it was allowed to pass.
**[docs/workflow.md](docs/workflow.md)** expands this into the full phase
diagram, a round-by-round sequence, what each phase owes the next, and the
six adapters side by side (including how each one really enforces no-push —
one of them only by accident). The launch mechanics themselves live in
`data/launch.json`, whose fields are explained in
[docs/launch-json.md](docs/launch-json.md).

## What's in the box

| Skill | Role |
|---|---|
| `dev-lead` | The orchestration layer: intake → dispatch → bounded review rounds → merge gate |
| `config` | View and change the leg roster (model and effort per adapter, role, round) and the merge gate: whether a fully green verdict lands itself (`lead`) or waits for the person (`user`, default) |
| `claude-implement` / `claude-adversarial-review` | Claude Code as a headless delegate (`claude -p`) |
| `codex-implement` / `codex-adversarial-review` | OpenAI Codex: implement via its Claude Code companion plugin, review via `codex exec` with the suite's adversarial framing (the companion as fallback) |
| `agy-implement` / `agy-adversarial-review` | Google Antigravity CLI (Gemini + a separate Claude pool) |
| `opencode-implement` / `opencode-adversarial-review` | OpenCode's free pool (muse-spark, Nemotron, …) — zero quota cost |
| `grok-implement` / `grok-adversarial-review` | xAI's Grok Build CLI — a paid pool, tier peer of codex/agy, and a sixth accounting family (integrated 2026-08-13; no field-proven round yet) |
| `cursor-implement` / `cursor-adversarial-review` | Cursor's CLI (`cursor-agent`) — one paid adapter serving GPT, Claude, Grok, Kimi, Gemini, Meta, GLM, Composer, and auto; the pinned model decides the family (integrated 2026-08-13; field-proven as a standing review leg since 2026-09) |

Each family also carries a **runtime reference**
(`skills/<family>-adversarial-review/references/<family>-runtime.md`) holding
its operational mechanics: permission traps, silent failure modes, auth
diagnosis, model catalogues. Every item in those files was paid for with a
real incident, and each is dated so you can judge freshness.

### Triage rules

Alongside `scripts/roster.py`, `scripts/triage.py` validates machine-local
`triage.json` rules, patrols Gerrit changes, and suggests a risk floor for
planned paths. `change` speaks only Gerrit (`ssh ... gerrit query`); there is
no GitHub or GitLab reader. `gerrit`, `clones` and `gateways` are read only by
`change`, so a rules file used for `scope` alone may leave them out.
`gateways` maps a project to a group name that only the `order` rules read,
to rank changes. Its path globs treat `**` as
crossing `/`, while `*` and `?` do not; a pattern with no `/` matches only the
basename.
`triage.py init` writes `templates/triage.example.json` as a starting point:
lenses for common source, test, CI/container, build, dependency, infrastructure,
migration, auth/security/crypto, billing, notification, documentation and configuration
files, and example triggers that raise a change to HIGH for part of SKILL.md's
HIGH list -- auth/security/crypto, migration, billing/payments and notification
paths, and added lines that look like a credential, a concurrency primitive, a
destructive command, a CI write permission or secret, or a root/piped-installer
container, each for the file kinds its rule names. `risk_default` stays MEDIUM,
so any change gets two review legs until you lower it. Trim it to the
ecosystems you use, extend the triggers to your languages, and add your own
partial-failure paths; `unmatched_files` names what it does not cover.
For a merge-commit patch set, its content delta is compared with the first
parent, matching Gerrit's displayed diff.
`change --as-of-ps N` deliberately excludes your own vote and messages on
patch set N, reproducing the decision you faced before reviewing it.
A `carry-over` (no legs) needs EVERY patch set since your last vote to be
trivial (`TRIVIAL_REBASE`, `NO_CODE_CHANGE`, `NO_CHANGE`), not only the
current one: a REWORK between your vote and a trivial current patch set is a
rework. When your last vote was negative and the current patch set no longer
carries it -- any new patch set can drop a hold, a rework or a rebase the
label's copy rule does not carry a -1 across -- `flags` says so whatever the
delta (the legs still follow the content: a trivial rebase wants a new vote,
not a new review), and adds that the change is SUBMITTABLE when every submit
record is OK or FORCED (never in an `--as-of-ps` replay, whose records are
today's).
`change` only reads a clone, except to fetch a patch set it lacks. That fetch
runs with `--no-write-fetch-head` (git 2.29 or later), so `FETCH_HEAD` is left
alone, and with `--refmap=`, so a configured fetch refspec (one that maps
`refs/changes/*`, say) stores no ref; `--no-tags` and `--no-recurse-submodules`
keep tags and submodules out. The only thing it adds to a clone is objects:
no refs, no `FETCH_HEAD`, no index or working tree. A person's own working
clone can therefore serve as the triage clone.

For a frozen local review, use the committed range rather than a planned path:

```bash
python3 scripts/triage.py scope --base "$BASE" --target "$FROZEN_DIR"
```

It resolves both commits, refuses modified or staged tracked files, evaluates
added-line triggers, and writes `triage-records/<HEAD>.json` beside the local
`triage.json`. The JSON names the exact `head`, `base`, files, lenses,
`review_legs`, `unmatched_files`, and `min_review_legs`; an `unmatched_files`
entry means no lens or trigger covers it, so fix the local rules. The older
`scope --files …` form remains useful for planning but writes no record.
`change` also writes a record for its current patch-set revision, and since
0.6.56 that record names its `base` too: the full sha of the commit the patch
set's diff is taken against (the first parent of a merge), or null for a root
patch set and for a change triage skipped.

A fix round of the lead's own change is sized by the fix, not by the range
(since 0.6.58):

```bash
python3 scripts/triage.py scope --base "$BASE" --target "$FROZEN_DIR" \
  --fix-of "$REVIEWED_HEAD" [--fix-tested '<which tests, which mutations>'] \
  [--blocker '<the finding>']
```

`--fix-of` names the head the previous round reviewed, whose record must
exist. The delta between the two reviewed patches decides `min_review_legs`:
documentation only (`.md`, `.markdown`, `.rst`, `.adoc`, but not an agent
instruction file: `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `QUANTA.md`,
`SKILL.md` and their variants such as `AGENTS.override.md`, any
`*instructions*` or `*prompt*` file, and anything under `.claude/`,
`.clinerules/`, `.codex/`, `.continue/`, `.cursor/`, `.gemini/`, `.windsurf/`,
`agents/`, `commands/`, `prompts/` or `skills/` -- best effort, erring toward
legs; `.github/` is not on that list, since its README and issue templates are
documents and its agent files are caught by name; an optional `wording_globs` list
in `triage.json` replaces this default) or a message-only change is `wording`, no leg; a delta within
`small_delta_lines` with `--fix-tested` evidence is `tested`, one leg;
anything else -- a binary, mode or move change included -- keeps the range's
minimum, and a delta a trigger raises to HIGH takes at least HIGH's. The
evidence and blocker are the lead's statements, recorded and reported, not
checked. The record gains a `fix` block (`of`, `root`, `round`, `rung`, `why`,
`delta_files`, `delta_lines`, `delta_text_lines`, `evidence`, `blocker`, `range_min_review_legs`; `delta_lines` is the behaviour lines the small-delta rule is held against and `delta_text_lines` the explanation not counted since 0.6.66: blank lines and comment-only lines of Python and C-like files (Jenkinsfile* is read as Groovy; read with a tokenizer and a scanner, in the file at the line's own revision), Python docstrings and the lines of documentation files; strings, a shebang, a comment a tool reads, a line right after a backslash continuation, a docstring read at run time, every other kind and anything unreadable (a scan that gives up included) count whole, and so does `change`'s own-read decision -- see the SKILL's fix-round paragraph);
`round-check` reports its `of`, `root`, `round`, `rung`, `why`, `evidence` and
`blocker`, and `leg-cmd.sh` prints the round and rung. From the third fix round on, a
`full` rung is refused without `--blocker`: after two fix rounds, non-blockers
are fixed under the lower rungs or recorded as known limits. `--fix-of` must
name the head of the latest round recorded since the first reviewed head
(`root`): an older head is refused, since the count would restart. A head
amended before its review keeps its record, and removing that record is how
to say it was never reviewed. `scope` without `--fix-of`, and `change`,
refuse to replace a fix-round record of the same head. A triage record (a
file named for a commit, 40 lowercase hex digits) that the count cannot read
as one -- undecodable, not an object, a fix block that is not an object or
has no root -- refuses every change's count, since its change cannot be
told; one of this change with a round that is not a positive integer refuses
this change's. A records directory that cannot be listed refuses too. The
error names the file: repair it, or remove it if that head was never
reviewed. Other files in the directory are left alone.

A first round can be sized too: the optional `small_first_round` (`lines`, `test_globs`, `never_globs`) gives a `scope --base/--target` round one leg when MEDIUM comes only from `risk_default`, no path matches `never_globs`, a kept path matching `test_globs` gains a behaviour line, the behaviour lines fit `lines`, and nothing is binary, mode or move. Its later fix rounds keep that one leg only while the whole range still passes the rule; absent, or with `--files`, nothing changes.

Every `leg-cmd.sh <adapter> review` launch checks the HEAD it will actually
review: `--target`'s HEAD, or the caller's cwd when that adapter has no
`{TARGET}` slot. `--head <rev>` is an assertion resolved in that same
directory and must equal its HEAD; cursor-type adapters therefore launch from
inside the frozen worktree. When a record carries a `base` (a `scope` record
always, a `change` record since 0.6.56), a launch carrying `--base` must
resolve to that same commit too (only the adapters whose template has a
`{BASE}` slot take `--base`: agy, codex and opencode review; the others
assert `--head` and refuse `--base`). It refuses missing rules, an
absent record, or a mismatched base with the command to make a new record.
MEDIUM's minimum is two legs (take the second reviewer anyway), lowered only
by a `--fix-of` record as above; going below it otherwise requires the owner's word through
`--no-triage '<reason>'`, which is appended to `triage-records/skips.jsonl`,
never silently ignored. Once all logs return, check the recorded requirement
with:

```bash
python3 scripts/triage.py round-check --head "$REVIEW_HEAD" --target "$FROZEN_DIR" \
  --leg codex="$RUN_DIR/codex.log" --leg cursor:Grok="$RUN_DIR/cursor.json" \
  --expect 'APPROVE|REQUEST CHANGES'
```

`adapter:family=log` declares the family of the model that actually ran (one
the adapter serves in `data/families.json`; families are declared, never
guessed from a model name). Without it the record's roster family is used, and
a leg whose family is still unknown does not count.
`--expect` supplies the verdict regex required by that round's brief. It
accepts only delivered logs, counts distinct known families that can satisfy the
cross-family rule (not `unknown` or `Composer`), refuses one log given twice
(same file or same bytes), and reports
recorded skips.

An optional `effort` table sets a minimum review effort per risk floor and
lens class (`{"MEDIUM": {"mechanical": "medium", "judgment": {"default":
"high", "codex": "xhigh"}}, ...}`; `check` requires every cell). A cell
names an abstract tier -- low, medium, high, xhigh, max -- and a patch set
with lenses of both classes takes the higher cell. A cell may instead be
`{"default": tier, "<adapter>": tier}`, raising one adapter without the
others -- an effort a model has been measured to benefit from need not be
pushed onto adapters that were not. `change` then adds `effort` and
`effort_in` to each review leg, and `effort_source` (roster, table, or
table-override when an adapter's override raised it) to every leg whose
adapter's REVIEW role has an effort at all (a role outside an adapter's
`applies_to_role` follows its own argv: without an `{EFFORT}` placeholder it
carries `effort_in: "none"` and nothing else). The table only raises: a leg whose roster effort is already
at or above the floor keeps it. A tier is spelled per adapter from `data/launch.json`: a
flag word or a model variant (codex review takes it per call since 0.6.28, claude review since 0.6.35). A word or variant is
emitted only when it is known to exist -- the roster's own or one of
launch.json's `effort.examples`, taking the next higher known tier across a
gap -- otherwise the leg keeps its launch and carries `effort_unmet`.
claude's vocabulary is closed (`closed: true`, 0.6.56): its CLI only warns
about an unknown `--effort` and runs at its default, so `roster.py` and
`leg-cmd.sh` refuse any word outside `low`, `medium`, `high`, `xhigh`, `max`
-- on review, which accepted any word before, and on implement, which takes
`--effort` since 0.6.56. An
adapter whose effort lives in a config file (none ships since 0.6.28) would
carry `config_mismatch` instead; nothing edits a config. Without the table,
legs carry no effort fields.

The lead role is portable: all six CLIs can read the same skills directory,
so a Codex or Gemini lead can follow the same playbook and delegate to
Claude via `claude-implement`.

## The discipline

The full version is [docs/methodology.md](docs/methodology.md). The parts
people most often get wrong:

1. **Freeze the review target.** Review a committed SHA in a directory
   nothing else touches. The base of a topic branch is the **merge-base**,
   never the target branch name — and `git diff A..B` is *not* merge-base
   semantics (`git log A..B` is; use `git diff A...B` or pin `$BASE`).
2. **Evidence gates with unguessable anchors.** A reviewer that "found
   nothing" and a reviewer that never opened the file produce identical
   output. Require per file: line count *and* the verbatim last line; per
   claim: `file:line` plus the quoted code. `NOT REACHED` is an acceptable
   verdict; `HOLDS` without a quote is not.
3. **Bounded properties.** An unbounded claim ("handles any input") can
   never converge — every round legitimately finds one more case, forever.
   Declare the approximation's scope in the code and review against the
   boundary.
4. **Mutation-proof regression tests.** A new test that passes proves
   nothing until you've watched it *fail* against the un-fixed code. The
   catalogue of ways this goes subtly wrong lives in `dev-lead` Phase 2 —
   stale binaries, combined reverts, tests that pass for the wrong reason.
5. **Ask what the tests do not enumerate** — in those words. It reliably
   produces the highest-value review output: the state-space regions no
   test covers, and the tests that pass for the wrong reason.
6. **Give parallel reviewers different briefs, not just different models.**
   Sequences, challenge ("is this the right approach at all"), consistency,
   staleness — measured on real rounds, differently-briefed legs' findings
   overlap near zero percent.
7. **Measure the review frame per leg; do not assume it.** The suite's
   adversarial frame asks for the strongest reasons NOT to merge and a
   HOLDS/BROKEN answer per claim with the quoted code. It is the default on
   the three legs where it measured better: agy (Gemini 3.8 Flash, 3 → 8
   known defects), opencode (muse-spark 1.3, 4 → 7) and codex (gpt-6-luna,
   7 → 9 of 21 against the companion prompt it replaced; on one target also
   7 real findings beyond the known answers to the companion's 1, at equal
   false positives, slower on a large target). The other two keep
   their own brief: on cursor's grok-4.7 it was inside the noise and slower
   (11 → 12), so it is optional there; on claude it lost two hits
   (17 → 15 of 18) and ran ~25 % slower. Re-measure when the model changes
   ([methodology §2](docs/methodology.md#2-roles-and-briefs-diversity-beyond-the-model)).

## Install

**As a Claude Code plugin** — this repo is its own marketplace:

```bash
claude plugin marketplace add aarontzeng/dev-lead
claude plugin install dev-lead@dev-lead
```

Skills then load namespaced (`dev-lead:codex-implement`,
`dev-lead:dev-lead`, …). A later version takes both commands, in this order,
and a new session; the second one alone answers "already at the latest version":

```bash
claude plugin marketplace update dev-lead
claude plugin update dev-lead@dev-lead
```

**Or symlink the skills** (no plugin machinery):

```bash
git clone https://github.com/aarontzeng/dev-lead ~/dev-lead
ln -s ~/dev-lead/skills/* ~/.claude/skills/
```

> [!NOTE]
> Keep the clone **and** export `DEV_LEAD_ROOT=~/dev-lead`. The skills
> resolve their own tree — the `scripts/` helpers and the `docs/` they cite
> — from the plugin cache by default, and a bare `skills/*` symlink leaves
> no cache entry to find. `DEV_LEAD_ROOT` is the override for exactly this
> install. (It is also why the skills never spell a suite path relative to
> the cwd: a skill runs with the *target* repo as cwd, so `scripts/…` would
> resolve against whatever project you are working on.)

**To try it without installing**: `claude --plugin-dir /path/to/dev-lead`
loads a local checkout for one session — set `DEV_LEAD_ROOT` to that same
path, because a `--plugin-dir` session leaves no cache entry for the
`scripts/` helpers to resolve against.

**For the other CLIs** — point each CLI's skills/context location at the
same tree; the exact path is version-dependent (Codex has documented
`$HOME/.agents/skills` as its skill location, with symlinked folders
supported; older setups used `~/.codex/skills`; check your CLI's current
docs):

```bash
ln -s ~/.claude/skills "$HOME/.agents/skills"            # codex (verify per your version)
ln -s ~/.claude/skills ~/.gemini/antigravity-cli/skills  # agy
```

Or skip symlinks entirely: drop [templates/AGENTS.md](templates/AGENTS.md)
into your project root (see Portability below).

**Optional side pane (Claude Code only)**: `claude plugin install dev-lead-panel@dev-lead`
adds a pane with each delegate CLI's quota windows, the peer Claude sessions and the
dev-lead legs running now. It is a separate plugin so that installing it is the opt-in;
options and details in [plugins/dev-lead-panel](plugins/dev-lead-panel/README.md).

### Your leg roster

Which model each CLI runs, per role and round, lives in a machine-local
`roster.json`, not in the install. Start one from the template:

```bash
DEV_LEAD=${DEV_LEAD_ROOT:-$(ls -d "$HOME"/.claude/plugins/cache/dev-lead/dev-lead/* 2>/dev/null | sort -V | tail -1)}
if [ -x "$DEV_LEAD/scripts/roster.py" ]; then "$DEV_LEAD/scripts/roster.py" init
else echo "dev-lead not found: set DEV_LEAD_ROOT to your checkout"; fi
```

`init` copies [`templates/roster.example.json`](templates/roster.example.json)
to the path that `roster.py path` prints first. It will not replace an
existing file, or a symlink (even a dangling one), without `--force`; with
`--force` a symlinked roster keeps its link and its target is replaced. The
template's model ids are examples that ran on the maintainer's accounts; a
model id belongs to *your* account and pool, so check each one against your
CLI's model list. `/dev-lead:config` probes a new model with one real call
before writing it; `roster.py set` writes and checks the file against
`data/families.json` and `data/launch.json` but calls no model.
`roster.py check` validates the file at any time.

### Prerequisites

You need at least **two families** installed for the cross-family rule to
mean anything. Each family's runtime reference lists its one-time setup
(permission allow-lists, config schemas). The suite assumes two standing
rules — adopt them in your own agent instructions if you don't have them:

- **Delegates never push.** They commit locally and report the hash; the
  lead pushes only after the result is approved — by a person, or by a fully
  green verdict where you configured `merge_gate.mode = lead` — and only to the
  ref your project's contract names (a review ref, a topic branch, or the
  target branch where that is allowed).
- **No AI-authorship trailers** in commit messages (adjust to your team's
  policy).

### A session reads the skill text it loaded, not the version you installed

Skill bodies are injected into a session when it starts and stay frozen there,
so upgrading the plugin mid-session changes nothing a running lead can see.
Measured 2026-09-15: a session was working from the 0.4.11 skill text while
0.5.3 was installed, and `scripts/leg-cmd.sh` arrived in 0.5.2 — so that lead
could not have known the script existed, and went on composing launch commands
by hand, which is the exact failure the script was added to end.

There is no fix inside the plugin: it cannot reach into a session that already
loaded it. What works is a pointer in the account's own persistent memory
("launch commands come from `scripts/leg-cmd.sh`"), which is re-read every
session and survives the freeze. Start a fresh session after upgrading if you
want the new text, and treat a long-running session's idea of this suite as
dated.

## Portability

| Tier | Agents | What you get |
|---|---|---|
| 🥇 **First-class** | Claude Code | Plugin install, automatic skill discovery and invocation. Works out of the box |
| 🥈 **Supported, field-proven** | codex, agy, opencode, any shell-capable CLI | The SKILL.md files are plain Markdown and every mechanism is bash/git. A codex-led run has completed the full workflow end-to-end. Enter via symlink or [templates/AGENTS.md](templates/AGENTS.md) |
| 🥉 **Methodology only** | Copilot and other IDE-embedded agents (Cursor's IDE side lands here too — its CLI is a full adapter above) | [docs/methodology.md](docs/methodology.md) and [docs/calibration-journal.md](docs/calibration-journal.md) as rules-file reading material. The workflow's core motion — background delegates, 5–40 min waits, worktree orchestration — is not an IDE agent's interaction shape, and this suite deliberately does not contort itself to change that |

> [!NOTE]
> Tier-2 caveat: codex review runs the codex CLI directly (`codex exec` with
> the suite's framing) everywhere; codex implement drives codex through its
> **Claude Code companion plugin** by default (job tracking, `task --write`).
> On a machine without Claude Code, use the **raw-CLI fallback** documented in
> [codex-runtime.md](skills/codex-adversarial-review/references/codex-runtime.md)
> — same workflow, honestly-listed reduced guarantees.

## Research briefs — fanning out a question instead of a change

The suite's third role, beside implement and review. A lead splits a problem
into falsifiable questions, dispatches them through the *existing* review
adapters (there is no `*-research` skill and there should not be — the runtime
adapter is the expensive part and it is role-independent), verifies every
returned fact, and writes the plan itself. Legs return facts with citations;
legs never write plan prose.

[docs/research-briefs.md](docs/research-briefs.md) is 23 rules, each one a
measurement with the failure that produced it attached. The two that cost the
most to learn:

- **Demand a completeness argument you can re-run** — "give the exact command
  and the number of results it returned", not "say what search establishes
  this". Measured: that single demand, not the question's phrasing, turned a
  one-route answer into a seventeen-route enumeration from the same leg on the
  same question. It makes an answer *checkable*, not checked — the pilot's best
  enumeration still carried a false completeness claim, self-rated 1.0.
- **Ask whether the leg can execute.** Three reading legs, two of them frontier
  models, missed a cross-tenant content leak that the one executing leg
  reproduced in a single round.

Most of the rules are about the lead's own instruments rather than the
delegates', which was not the expected shape.

## The calibration journal

The model tables in these skills ship with *structure*, not *your numbers*.
Which model is best at which role changes with every release, every quota
tier, and every codebase.
[docs/calibration-journal.md](docs/calibration-journal.md) describes the
practice this suite is really about: measure your own delegates, date every
entry, and never conclude from n=1 — free pools are flaky by design, and
single observations cannot distinguish a broken model from a congested
queue from your own prompt bug.

## Provenance & contributing

Extracted from a working multi-CLI setup where this workflow shipped real
production changes through implement → cross-family review →
mutation-proofed merge cycles. Dates on measured claims are when they were
observed; treat anything version-pinned (CLI flags, sandbox behavior, model
catalogues) as a snapshot to re-verify, not gospel.

**Pull requests with *measured* corrections — what you observed, when, on
what version — are the most valuable kind.**

CI is `python3 scripts/lint.py` (stdlib only — run it locally before a PR).
Each check guards an invariant this repo has actually shipped a violation
of; the script's docstring names which. If you add an invariant, add its
check, and mutation-test it: break the invariant, watch the check fire,
restore.

### Versions and releases

Two different things, on two different clocks:

- **A version moves with every change to master.** The plugin cache is keyed
  by version (`~/.claude/plugins/cache/dev-lead/dev-lead/<version>/`), and this
  repo is its own marketplace, so a change that does not bump the patch never
  reaches anyone who already holds that version. `scripts/lint.py`'s `moved`
  check refuses a tree that differs from published master without a version
  change -- per push, since master's tip is all a reader can install. The
  version is how a fix *ships*. Three consequences: a revert bumps too (it is a
  new tree); a branch or PR must sit above master's version before it merges,
  so rebase it first; and master is never force-pushed, because that is the one
  way to change what readers hold under their version -- CI fails the run.
- **A GitHub Release is a batch, and it is rare.** It announces a set of
  versions, and its notes cover every version since the previous Release. Cut
  one when:
  - how the suite runs has changed and a reader must act or will notice:
    `scripts/`, `data/launch.json`, a skill's *procedure* (not its wording), a
    new or removed skill -- the same day, because the version has already
    shipped it to anyone who updates;
  - or roughly a week of smaller changes is waiting;
  - or a fix to something that breaks a run needs announcing now.

  Wording, calibration-journal rows and doc-only changes ship through the
  version alone and wait for the next Release. Draft the notes from the range:
  `git log --format='- %s' "$(git describe --tags --abbrev=0)"..HEAD`, then say
  what changed for a reader, not just what the commits were.

Why this is written down: the first 38 days shipped 78 Releases (2026-08-10 to
09-16), up to ten in a day; 0.6.0 through 0.6.14 were one commit each, mostly a
skill's or `docs/methodology.md`'s wording. A Releases page that moves daily
announces nothing. For comparison, measured 2026-09-17:
[cmux](https://github.com/manaflow-ai/cmux) at v0.64.25 has 59 Releases, keeps
its day-to-day builds on rolling `nightly` and `rc` pre-releases, and its
v0.64.24 Release bundled 20 PRs. Versions stay fine-grained here because the
cache needs them; Releases do not have to.

## License

[MIT](LICENSE)
