# `data/launch.json`: the fields

`data/launch.json` is the one place a launch command comes from:
[`scripts/leg-cmd.sh`](../scripts/leg-cmd.sh) renders it, `scripts/roster.py`
reads the effort rules from it, and `scripts/lint.py` holds the skills' prose
to it. The file's own `_comment` says why it exists; this page says what each
key means, because until 0.6.50 the only way to learn that was to read
`leg-cmd.sh`.

The file is a JSON object whose keys are the adapters (`claude`, `codex`,
`agy`, `opencode`, `grok`, `cursor` -- the same set as `data/families.json`
and the `skills/` tree, which lint checks three ways). Keys starting with `_`
are comments.

## Per adapter

| key | meaning |
|---|---|
| `cli` | The executable `leg-cmd.sh` puts first on the command line. A role may override it with its own `cli` (codex review runs `codex`, codex implement runs the companion through `node`). |
| `verified` | Free text: when and how the adapter's rows were probed. Printed as a `#` comment above every rendered command, so a lead sees "transcribed, not probed" before trusting it. |
| `effort` | How this adapter takes a reasoning-effort setting. See the table below. |
| `role` | One object per role, `review` and `implement`. See below. |
| `gotchas` | Strings printed as `# gotcha` lines on stderr with every render. Adapter-wide: a gotcha has no role field, so some are review facts printed under an implement launch, and the render says so. |
| `not_flags` | Flags this CLI does not have (e.g. cursor `--effort`). `leg-cmd.sh` names them on stderr when the effort applies, so a lead does not invent one. |
| `add_dir_flag` | The flag that grants the leg an extra readable directory (`cursor --add-dir`). `--add-dir` on `leg-cmd.sh` is refused for an adapter without it, never dropped. |
| `add_dir_verified` / `add_dir_note` | When the flag was probed, or (for an adapter without one) what to do instead. The note is the refusal's message. |
| `model_prefix` / `model_prefix_note` | The SUGGESTED provider segment for a bare model id (`opencode/`). `leg-cmd.sh` requires SOME provider segment and offers this one; the note records why it is not "the required prefix". |

## `timeout`

A wall-clock cap on the paid command, in minutes. It is a POLICY value, not a CLI fact (the 2026-09-08 pass removed an
invented agy timeout; agy's real one is its own `--print-timeout`, in the argv), and its job is to end a leg that is
really hung, so every number is generous. [`scripts/leg-cmd.sh`](../scripts/leg-cmd.sh) puts
[`scripts/with-timeout.py`](../scripts/with-timeout.py) in front of the CLI -- after the framing builder and the
lockdown check, which are not paid and not capped.

| key | meaning |
|---|---|
| `review` / `implement` | The adapter's default per role, in minutes. Both required (`lint.py` checks). `null` means no cap, and then `no_cap.<role>` must say why: codex `implement` is the companion's `task --background`, which returns as soon as the job is accepted, so a cap on it would stop nothing (the wait is `scripts/await-codex-job.sh`; its deadline stops waiting, it does not cancel the job). The render says `# timeout: none (no cap on ...)`, so nobody believes one is running. |
| `overrides` | A list, **first match wins**. `model` is an `fnmatch` glob on the id exactly as given to `--model` (so `*-xhigh*` must come before `*-high*`); `effort` (optional) must equal the `--effort` value, for adapters that take effort as a flag; `role` (optional) limits it to one role; `minutes`; `why` is required and records the measurement behind the number. |
| `note` | Free text. |

`leg-cmd.sh --timeout <minutes>` beats all of it for one launch (fractions are fine; `inf`, `nan`, a negative, and a value
that underflows to 0 or overflows when converted to seconds are refused -- one validator, `with-timeout.py`'s `parse_minutes`,
serves the flag and the wrapper); `--timeout 0` emits no cap and says so on stderr. A leg that left the process group
(`setsid`) is found through its parent links and stopped with the rest; a signal aimed at the wrapper stops the leg and exits 128+N. The render prints `# timeout: N min (<where it came from>)` so a lead sees the number before launching.

A launch stopped by the cap exits 124 and prints that it was the wrapper's limit, **not** a verdict that the leg was
hung: `cursor-agent --output-format json` writes nothing until it finishes, so a long healthy run looks exactly like
this. The starting numbers come from the calibration journals and the 2026-11-06 grok-4.7-high review (28 min on a
12K-line file); raise one when a healthy leg is stopped, and write the `why`.

## `effort`

| key | meaning |
|---|---|
| `mechanism` | `model_suffix` -- the effort is part of the model string (`gemini-4-neon-high`), and `--effort` is refused; `flag` -- a dedicated flag; `config_only` -- no per-call control (no shipped adapter since 0.6.28; `roster.py config-effort` still serves one); `none` -- the suite passes no effort for the role, its CLI default applies. |
| `flag` | The flag a `flag` mechanism uses (`--effort`, `--variant`). |
| `flag_by_role` | A role whose flag is spelled differently (codex review: `model_reasoning_effort`, passed as `-c model_reasoning_effort=<e>`). |
| `applies_to_role` | Scopes the mechanism to ONE role. The adapter's other roles follow their own `argv`: an `{EFFORT}` placeholder there means a flag, none means the role takes no effort (claude used it from 0.6.35 to 0.6.55, while its implement took no effort; no shipped adapter since). |
| `examples` | Effort spellings known to work on this adapter. `roster.py` uses them to spell a tier a triage floor asks for, and refuses to invent one that is not here or in the roster. |
| `closed` | `true`: `examples` is the CLI's whole vocabulary, and `roster.py check`, `set`, `plan` and `leg-cmd.sh` refuse any other effort, on every role that takes the flag (`roster.effort_word_refusal`). For a CLI that does not refuse an unknown value itself -- claude since 0.6.56: it warns on stderr, runs at its default and exits 0 -- this is the only place a typo is caught. Absent: the vocabulary is open and any word passes (opencode's are the provider's, grok's differ per model). |
| `note` / `implement_note` | Free text printed with the render; `implement_note` is shown for the role outside `applies_to_role`. |
| `migration_hint` | Per role, what a roster written before this role took an effort should set. `roster.py check` prints it when the leg has none. |
| `config_key` / `config_file` | For `config_only`: the key and file the effort is read from on THIS machine. |

## `role.<review|implement>`

| key | meaning |
|---|---|
| `argv` | The command line after `cli`, as tokens. Placeholders are substituted; a token starting with `$RUN_DIR/` is emitted double-quoted so the shell expands it; everything the caller supplied is single-quoted (the output is meant for `eval`). |
| `prompt_delivery` | How the brief reaches the leg: `argv` -- a `{PROMPT}` token becomes `"$(cat "$RUN_DIR/<brief>")"`; `stdin` -- `< "$RUN_DIR/<brief>"` is appended; `prompt_file` -- a `{PROMPT_FILE}` token takes `--prompt-file`'s value. The brief is `prompt.md` for review (the lens) and `task.md` for implement, the names the skills write. |
| `prompt_frame` | A builder script under `scripts/` (`review-prompt.py`) that wraps the lens in this adapter's adversarial framing first. The render becomes `builder < brief > framed-prompt.md && <leg reads the framed prompt>`; `--base` and `--target` are required. |
| `requires_lockdown` | `true` when the adapter's read-only boundary is a config file in the target (opencode's `opencode.json`). The render starts with `check-opencode-lockdown.py <target> <evidence-dir> &&`, so a target without the ordered wildcard deny and restricted read, edit, external_directory and bash rules stops the paid run before it starts. Merged external configuration is not checked. |
| `isolated_home` | `true` when the leg must run without the user's config layer (opencode review). The render creates `$RUN_DIR/opencode-home`, has `check-opencode-lockdown.py --home` refuse one that holds a file, and launches with `HOME` and `XDG_CONFIG_HOME` inside it; XDG data, cache and state stay the caller's, for auth and the model cache. `leg-cmd.sh` refuses the key without `requires_lockdown`, `prompt_frame` and `--standalone` in `argv`. |
| `prompt_evidence` | `true` when the leg cannot run git (agy and opencode review): the builder also materializes the diff and base-side files under `$RUN_DIR/evidence`, which agy gets through a second `--add-dir` and opencode through its exact external_directory rule. |
| `allow_bash` | Shell commands the role's permission mode does not cover (claude implement: `acceptEdits` runs none headless, measured 2026-10-01). `flag` is the CLI's allow-list flag (`--allowedTools`), `default` the command prefixes always allowed (`git status`, `git diff`, `git log`), `verified` the probe. Each `--allow-bash <prefix>` on `leg-cmd.sh` adds one `<flag> 'Bash(<prefix>:*)'` entry after the defaults, at the end of the argv; the option is refused for a role without this key, and a blank (empty or whitespace-only) prefix, one with a newline, or one containing `*`, `(` or `)` (permission-rule syntax: `'*'` would match every command) is refused. The list is not a sandbox: `git diff` and `git log` can write a file with `--output`, and the test command the lead allows runs code the delegate wrote, which can do anything the account can (a push included; the post-run refs tripwire detects a branch push, not a Gerrit refs/for push), so the boundary is the task prompt plus the lead's own verification, not the worktree. |
| `cli` | Overrides the adapter's `cli` for this role. |
| `verified` | When and how this role's row was probed. Believe review rows; re-check an implement row against its skill before trusting it (the file's `_comment` records why). |

On Windows an argv-delivered brief is one argument of the process command line. CreateProcess allows 32767 characters for that whole line, so `leg-cmd.sh` refuses an argv brief over 30000 bytes before the paid command starts (the byte count is at least the character count, which keeps 30000 bytes under that character limit). A brief past the limit dies with `Argument list too long` and the wrapper can still exit 0, so an empty report reads as a clean leg — a 59 KB prompt did this on 2026-11-06. The emitted `&&` chain measures `prompt.md` or `task.md` beside the empty-brief guard when the role is unframed, and measures `framed-prompt.md` between the framing builder and the CLI when the role is framed, because the framed prompt is the argument and it is larger than the lens. The refusal names the size and the 30000-byte limit, says that Windows passes the prompt as one command-line argument and that the limit is about 32 KB, and tells the lead to shorten the brief or put the bulk in a file inside the target and tell the leg to read it. The guard is emitted only on Windows, and only for `prompt_delivery: argv`.

### Placeholders in `argv`

| token | filled from |
|---|---|
| `{MODEL}` | `--model` (required) |
| `{EFFORT}` | `--effort`; its presence is what makes a role a `flag` role outside `applies_to_role` |
| `{TARGET}` | `--target`: the frozen review directory, or the worktree |
| `{BASE}` | `--base`: the merge-base the review span starts at |
| `{PROMPT}` | the brief, by `prompt_delivery` |
| `{PROMPT_FILE}` | `--prompt-file` (grok) |

A placeholder whose option was not given is refused with the FLAG's name
(`missing required value(s): target (pass --target)`), never left in the
command; an option the template has no slot for is refused too. Every
refusal is measured -- the file's `_comment` and `leg-cmd.sh`'s header keep
the dates.
