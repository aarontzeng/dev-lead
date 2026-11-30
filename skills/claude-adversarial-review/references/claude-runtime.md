# `claude` runtime — shared mechanics for both delegate roles

Family-level operational knowledge for headless Claude Code (`claude -p`),
shared by `claude-adversarial-review` (read-only via `--permission-mode
plan`) and `claude-implement` (write via `--permission-mode acceptEdits`).
It sits under the review skill's directory for the same reason the other
families' runtime files do.

This is the delegate direction for the Claude family: how **any lead —
including a codex or agy lead** — hands bounded work to Claude. All six
CLIs can share one skills directory (symlink the others' skills paths to
Claude's), so a foreign lead can find and follow these files.

Inside Claude Code itself, prefer the built-in subagent/Agent tooling for
context isolation — it is cheaper and already integrated. Reach for
`claude -p` from a Claude lead only when the delegate genuinely needs its
own working directory, its own permission mode, or a different model.

## Invocation shapes

Review / read-only worker:

```bash
claude -p --permission-mode plan --setting-sources user --model <tier> --effort <level> \
  --strict-mcp-config --mcp-config '{"mcpServers":{}}' \
  < "$RUN_DIR/prompt.md"
```

Implementation worker (inside a git worktree the lead created):

```bash
cd "$WORKTREE" && claude -p "$(cat "$RUN_DIR/task.md")" \
  --permission-mode acceptEdits --model <tier> --effort <level> \
  --settings '{"disableAllHooks": true}' \
  --allowedTools 'Bash(git status:*)' --allowedTools 'Bash(git diff:*)' \
  --allowedTools 'Bash(git log:*)' --allowedTools 'Bash(<test command>:*)'
```

`leg-cmd.sh claude implement ... --allow-bash '<test command>'` emits the
`claude` part of this shape (the `cd` is the lead's): one `--allowedTools`
entry per allowed command prefix, after every other token.

## Measured behavior

- **A trailing prompt argument is safe only while no variadic option
  precedes it.** `--add-dir` takes a variable number of values, so
  `claude -p --add-dir "$DIR" "$(cat prompt.md)"` feeds the prompt to
  `--add-dir` and the run dies with `Input must be provided either through
  stdin or as a prompt argument when using --print` (measured 2026-08-19,
  claude 2.1.235) — which reads like a missing-prompt bug rather than an
  argument-order one. The positional form elsewhere in this file and in
  `claude-implement` is fine as written, because the prompt comes before the
  one variadic option they pass (`--allowedTools`, last since 0.6.56); the
  review invocation redirects from stdin because that shape has
  no ordering hazard at all and the reviewer is the leg most likely to grow
  an `--add-dir`. Do not generalise this to other families: opencode's rule is
  stricter and for a different reason — argv there cannot carry a real prompt
  at all (it hangs above ~2 KB), so its prompt must come from a file. Take the
  shape from the family's own runtime note, never from the leg you ran last.
- **Headless auth just works** — no silent-auth dance (contrast agy).
- **`acceptEdits` covers file edits, not the shell, in `-p` mode.** Probed
  2026-10-01 (claude 2.1.286): `claude -p "<run python3 -c ...>"
  --permission-mode acceptEdits` answered that the command needed approval
  and ran nothing; adding `--allowedTools "Bash(python3:*)"` ran it. A real
  gateway dispatch the same day made 68 turns and could not run a single
  test, `py_compile` or `git status`. So the lead passes, per run, the
  command prefixes the task needs -- the repo's test command first --
  through `leg-cmd.sh claude implement --allow-bash <prefix>` (`git
  status`/`git diff`/`git log` are its default; `git add`/`git commit` only
  if the delegate is to commit). A prefix must start the command: with
  `Bash(python3:*)` allowed, `FOO=1 python3 -c ...` was denied, and
  `Bash(FOO=1 python3:*)` allowed it (probed 2026-10-01, claude 2.1.286), so a
  test command that starts with environment assignments needs them in the
  prefix. The list travels with the launch, not with
  the machine (contrast agy's per-machine `unsandboxed(…)` rules), and it is
  not a sandbox: `git diff` and `git log` can write a file with `--output`,
  and the test command the lead allows runs code the delegate wrote, which
  can do anything the account can (a push included; only the post-run refs
  tripwire detects a branch push, not a Gerrit refs/for push) -- so the boundary is the task prompt plus the lead's
  own verification, not the worktree. A prefix containing
  `*`, `(` or `)` is refused (permission-rule syntax: `'*'` would match every
  command). An earlier
  version of this note, from a CLI version it did not record, said
  `acceptEdits` alone wrote files, ran `git add` and committed without a
  prompt; that does not hold on 2.1.286.
- **The implement run has hooks off** (`--settings '{"disableAllHooks":
  true}'`), because a PreToolUse hook that rewrites commands changes what an
  allow rule has to match. Probed 2026-10-01 (claude 2.1.286): the user's rtk
  hook rewrote `git status --short` to `rtk git status --short`, and
  `--output-format json` listed it under `permission_denials` although
  `--allowedTools 'Bash(git status:*)'` was given; it rewrites `python3 -m
  pytest …` to `rtk pytest …` and `git diff` to `rtk git diff` too, so a
  delegate given `--allow-bash 'python3 -m pytest'` still could not run a
  test. With hooks disabled the same rule ran `git status --short`. The same
  probe showed repeated `--allowedTools` flags accumulate (`Bash(git
  status:*)` and `Bash(python3:*)` given separately, python3 ran). So the
  delegate also runs without the lead's own hooks (memory, notification,
  language) and without any hook that blocks something -- a push or path
  guard would not apply to it (see claude-implement for what to do on such a
  host). The review role is not changed: it keeps the hooks.
- **Working directory is the shell's cwd** — plain and predictable; no
  workspace-root trap (contrast agy's scratch-dir default).
- **Commit messages come out clean** — no AI-authorship trailers, when the
  user's instruction layer forbids them (see below).
- `--model` selects the tier. Pick by the same logic as any delegate:
  capability for the work, and never the same family as the reviewer that
  will check it.
- `--effort <low|medium|high|xhigh|max>` sets the depth (claude 2.1.281; 19
  headless plan-mode review runs at `high` completed normally, 2026-09-24).
  The REVIEW role requires it since 0.6.35 and the IMPLEMENT role since
  0.6.56 (claude 2.1.286 ran `-p ... --permission-mode acceptEdits --effort
  xhigh` and edited files, 2026-10-01); the roster or triage says which level,
  and `roster.py plan --implement claude=<model>` carries the roster entry's.
- **An unknown `--effort` is not refused by the CLI.** `--effort bogus` prints
  `Warning: Unknown --effort value 'bogus' — ignoring it and using the default
  effort. Valid values: low, medium, high, xhigh, max.` on stderr and exits 0
  (claude 2.1.286, 2026-10-01), so a typo would run silently at the default.
  Since 0.6.56 [`data/launch.json`](../../../data/launch.json) declares the
  vocabulary closed (`closed: true`), and `leg-cmd.sh`, `roster.py check` and
  `plan` refuse any other word -- on review too, which accepted one until
  then.
- Do **not** pass `--dangerously-skip-permissions`. `acceptEdits` plus the
  `--allowedTools` entries the task needs is the write posture; the bypass
  flag would also auto-approve things the standing rules forbid.

## Cut the MCP stack for a read-only reviewer

Without `--strict-mcp-config --mcp-config '{"mcpServers":{}}'`, `claude -p`
loads the user's whole MCP configuration before it reads a line of code —
measured: external tool servers were still spawning minutes in, and the lead
watching from outside read the silence as a hang. A review needs the
filesystem and git, not an issue tracker. Keep servers only if the prompt
genuinely uses one.

## Patience: budget 5–15 minutes, expect silence

A real adversarial review of a module-sized change takes that long in every
family (measured here: 6m21s on a ~46 KB package). Two things make it look
dead when it is not:

- It sits in `S (sleeping)` with near-zero CPU the whole time — waiting on
  the API. `ps` cannot distinguish that from a hang.
- **The transcript does not grow during a turn.** Measured: 307 seconds —
  over five minutes — of zero writes between the prompt and the first
  assistant event, then the whole review in the following 74 seconds. A
  static transcript is the NORMAL state of a thinking delegate, and it is
  most static exactly when an impatient lead is most tempted to kill it.

There is no cheap liveness probe. What works:

```bash
ps -o pid=,etime=,stat= -p "$PID" || echo "exited -- read the output"
```

Process gone means done: collect the result. Process alive means keep
waiting. Set the hard limit generously (15+ minutes); if you must abandon,
record it as an unfinished delegate rather than a green light. Reporting a
working delegate as timed out is the failure mode here — a live pilot came
within one wait of doing exactly that, on a run that finished in 6m21s.

## Plan mode has no exit in a headless run — say so in the prompt

`--permission-mode plan` is what makes the delegate read-only, but its
normal ending is to hand a plan to a human for approval, and `-p` has no
human. Measured: the delegate wrote a plan file, then spent three
consecutive tool-search calls hunting for an exit-plan tool before giving up
and emitting the review as plain text. It recovered on its own, but that is
~50 seconds and a stray artifact per run. End the prompt with: *"Deliver the
review as your final text message. Do not write a plan file, do not attempt
to exit plan mode, and do not ask for approval — there is no interactive
user."*

## The property that makes this delegate different

**It inherits the user's global instruction layer.** Asked to push, with a
remote configured and `acceptEdits` granted, a measured run refused and
printed the command for the human instead — quoting the user's standing
no-push instruction verbatim. So the instruction layer travels with the
delegate for free.

That no-push rule is instruction level -- a **different kind of guarantee**
from a machine-enforced allow-list (the agy/opencode approach). Since 0.6.56
the implement role's shell commands are also gated per run, by its
`--allowedTools` list with hooks off (see Measured behavior); that list does
not replace the instruction layer, because nothing in this suite records it
refusing `git push` and the allowed test command runs code the delegate
wrote. Neither is strictly stronger: instruction-level
survives commands nobody anticipated (any phrasing of "publish this");
permission-level survives a model that misreads its instructions. When a
lead delegates something destructive-adjacent, state the rule in the task
prompt anyway — belt and braces, at zero cost.

## Calibration journal

| date | model | role | outcome |
|---|---|---|---|
| 2026-08-30 | claude-sonnet-5 (subagent) | review | Repeat extra leg across several rounds, given the **test-quality** brief (are these tests able to fail? do they pin the contract or mirror the code?). Repeatedly the only leg to return anything on rounds where the defect-hunt legs came back clean — its findings were about the SUITE, which the other briefs structurally do not look at. Weak as a general defect hunter beside the frontier legs; strong and cheap in this one role. |
| 2026-09-04 | claude (in-session subagent, execute-enabled) | **research, executing leg** (4 concurrency seams) | **The round's decisive result, and the argument for making "can this leg execute?" a first-class property of a research brief.** Three reading legs — two frontier models — found nothing here; this leg reproduced a cross-tenant content leak (two instances sharing one clone directory serve each other's documents; three individually-correct lines interacting), a fail-open duplicate write from one confirmation token, exact N× quota multiplication, and a silent permanent startup TOCTOU. Its own account of what execution bought is the useful part: the defect "is not in any line a reader would flag; it is in the interaction between three lines that individually look right", and a reader who verifies the guarding lock exists stops there. **Two disciplines worth requiring by name:** it deducted one finding as already-documented in the target's own SECURITY.md ("my contribution is that it now has a run"), and it reported a NEGATIVE result — audit-line shredding reproducible at 20 000 chars, then traced every caller and found the trigger unreachable today. A reading leg spotting the missing lock has every reason to file that as live. Chose in-session over `claude -p` and said why: race-hunting is tight iterate-observe-adjust work, and 5–15 min of silence per round buys nothing when the worktree is already cwd. |
| 2026-09-24 | claude-opus-5-5 (`--effort high`, plan mode, no MCP) | review — framing equivalence (three frozen targets with known answers, three runs per arm) | **Plain skill brief 17/18, the adversarial frame 15/18** known-defect hits: the frame lost the unflagged-mode-change item in all three runs, tied the rest, and ran ~25% slower (mean 218 s vs 174 s). The only leg of the whole test (five adapters, ~90 runs) that found the configured-refspec item and the untested second `--no-textconv` site in EVERY run. Frame NOT adopted; this skill's brief stays (0.6.30). |

## For a foreign lead (codex or agy orchestrating)

The pieces you still own, which `claude -p` does not give you:

1. **Worktree isolation** — create it before dispatch; never let the
   delegate work in the main checkout.
2. **Independent verification** — re-run tests yourself; mutation-proof new
   regression tests. A delegate's "tests pass" is not evidence.
3. **Cross-family review** — a Claude delegate's work must be reviewed by a
   non-Claude family, never by another Claude context, and not by a
   stealth model whose family might be Claude.
4. **Patience calibrated to the work** (see above).
5. **A person approves the result; the lead lands it.** Present the diff and
   verified findings; merge and push only on approval — the person's, or, where the roster sets
   `merge_gate.mode = lead`, a fully green verdict itself; anything not green,
   and any stricter project contract, still goes to the person — then report the ref. The delegate itself never pushes.
