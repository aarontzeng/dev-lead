# `opencode` runtime — shared mechanics for both delegate roles

Family-level operational knowledge for the OpenCode CLI, shared by
`opencode-adversarial-review` (read-only via a strict permission config) and
`opencode-implement` (write, no-push instructed; shell push patterns denied but execute and MCP remain open). Every item here was
measured live (dates kept as provenance; the pool changes fast — re-verify).

## Why this family exists in the pool

The free pool is an **additional model family** at zero quota cost. Its named
models (DeepSeek, NVIDIA Nemotron, and others that come and go) are none of
GPT/Gemini/Claude — so a second reviewer on HIGH-risk work no longer has to
spend paid quota.

- **Stealth models (family deliberately undisclosed) are frontier-grade but
  can never SATISFY the cross-family rule** — they might be a GPT/Gemini/
  Claude variant under the hood. Fine as an additional reviewer or as an
  implementer; never the accounting leg, and never review a stealth model's
  own work with itself.
- **Re-confirm the catalogue with `opencode models` rather than trusting any
  list.** Measured: models appear and disappear; a model you never probe is
  a retry target you do not have when the ones you know are down. Run it (and
  every other `opencode` listing or debug command) from an EMPTY directory
  outside any checkout: started inside one, `opencode models` and `opencode
  debug agents` load its `.opencode` plugins and start its `opencode.json` MCP
  commands (probed 2026-12-01, 2.1.4, harmless markers).
- Vendor-keyed models (e.g. `google/*`) also appear in the catalogue — they
  bill the user's own API key. They are NOT the free pool; do not spend them
  without asking.
  - **Carve-out — OpenRouter's own `:free`-tagged models** (`openrouter/*:free`,
    e.g. `openrouter/nvidia/nemotron-3-ultra-550b-a55b:free`; the GLM one,
    `openrouter/z-ai/glm-5.2:free`, was gone by 2026-10-10): zero monetary cost like the native pool,
    but DO need the OpenRouter API key configured in opencode's auth first —
    so treat them as free-to-spend once that key exists, not as a
    no-credential-at-all model. Confirmed live 2026-08-22 (2026-10-10: 15, see the inventory below): 19 models across
    vendors the native pool doesn't otherwise reach (NVIDIA Nemotron variants,
    Z-AI GLM, Google Gemma, Cohere, Liquid, Poolside, ThinkingMachines,
    Dots-Studio). **Enumerate live, don't trust this count** —
    `opencode models | grep ':free$'`; OpenRouter's free tier churns
    independently of opencode's own pool and carries its own per-key rate
    limit (commonly tighter than the native pool's congestion behavior) —
    measure before routing a time-sensitive round through it.

## OpenRouter `:free` candidates — first-probe results (2026-08-25)

One golden-answer probe per model (n=1 — see "n=1 proves nothing" below;
these are first looks, not yet default-pool promotions). The task: an
adversarial review of a real diff where a new independently-gated interface
(`validateRoute()`) exists and is unit-tested, but the production call site
still invokes the old method (`verify()`) against shared, non-independent
instances — the exact "interface exists and is tested" vs. "production path
actually uses it" trap that a Gemini leg and a Claude Sonnet 5 leg both fell
into on a real review this same week. Correct verdict: BLOCKING, evidence at
the `verify()` call site.

| date | model | family | role | outcome |
|---|---|---|---|---|
| 2026-08-25 | `openrouter/cohere/north-mini-code:free` | North | review (n=1) | HIT — correct BLOCKING verdict, exact citation, concise |
| 2026-08-25 | `openrouter/thinkingmachines/inkling:free` | Inkling | review (n=1) | HIT — correct BLOCKING verdict, reached it via real grep/read tool use |
| 2026-08-25 | `openrouter/poolside/laguna-s-2.1:free` | Laguna | review (n=1) | HIT — most thorough of the four: also caught that `validateRoute()` internally delegates back to `verify()`, and cited the class's own header comment admitting shared-instance reuse; slowest (~4–5 min) |
| 2026-08-25 | `openrouter/z-ai/glm-5.2:free` | GLM | review | UNTESTABLE — 3 consecutive attempts over several minutes all returned `[Decart] z-ai/glm-5.2:free is temporarily rate-limited upstream`, zero model output. A transport-layer finding, not a quality signal — retry later rather than concluding the model is weak. |

Run each of the three hits again before treating them as reliable — a single
correct answer on one hand-picked probe is exactly the "n=1" trap this file
already warns about.

## OpenRouter `:free` inventory — reachability and tool use (2026-10-10)

The whole `:free` list as OpenRouter served it on 2026-10-10 (15 models; the
2026-08-22 count was 19, and GLM has left the list). Two probes per model (one,
for the model with no tool endpoint), both cheap and both real: (1) the raw API,
one plain reply and one request carrying a `read_file` tool definition (did it
emit a tool call?); (2) `opencode run -m <id>` in a scratch repo with
`bash`/`edit` denied, asked to read a file and reply with a word only that file
holds. Context sizes are OpenRouter's catalogue (`/api/v1/models`), not
measured. This is **reachability, not review quality** -- only North, Inkling
and Laguna have a review probe (the 2026-08-25 table above); the rest are n=0
for judgement, and a reachable model is not a review leg.

| model | family | context (catalogue) | API plain / tool call | opencode read-a-file | note |
|---|---|---|---|---|---|
| `openrouter/nvidia/nemotron-3-ultra-550b-a55b:free` | Nemotron | 1M | ok 1.0 s / ok 1.9 s | ok 27 s | |
| `openrouter/nvidia/nemotron-3.5-lightning:free` | Nemotron | 1M | ok 2.1 s / ok 1.7 s | ok 15 s | |
| `openrouter/nvidia/nemotron-3-super-120b-a12b:free` | Nemotron | 262K | ok 1.0 s / ok 1.0 s | ok 11 s | |
| `openrouter/nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` | Nemotron | 256K | upstream ResourceExhausted / ok 2.6 s | ok 65 s | slow |
| `openrouter/nvidia/nemotron-3.5-content-safety:free` | Nemotron | 128K | ok / **no tool endpoint** | not run (no tools) | a safety classifier: never a review leg |
| `openrouter/cohere/north-mini-code:free` | North | 256K | ok 0.8 s / ok 1.2 s | ok 11 s | |
| `openrouter/dots-studio/dots-3-note-preview:free` | (Dots Studio; not registered) | 512K | ok 1.5 s / ok 2.0 s | ok 13 s | new vendor, no review probe |
| `openrouter/apodex/apodex-1.1-mini:free` | (Apodex; not registered) | 262K | ok 1.2 s / ok 1.4 s | ok 12 s | new vendor, no review probe |
| `openrouter/poolside/laguna-s-2.1:free` | Laguna | 262K | 429 upstream / ok 3.6 s | ok 34 s | |
| `openrouter/poolside/laguna-xs-2.1:free` | Laguna | 262K | 429 / 429 | ok 38 s | |
| `openrouter/thinkingmachines/inkling:free` | Inkling | 1M | **403** / 403 | ok 26 s | see below |
| `openrouter/thinkingmachines/inkling-small:free` | Inkling | 1M | **403** / 403 | ok 17 s | see below |
| `openrouter/liquid/lfm-2.5-2.6b:free` | (Liquid AI; not registered) | 65K | ok 18 s / ok 11 s, once 504 | ok 14 s | 2.6B; OpenRouter's description says Liquid advises against agentic coding: not a review leg |
| `openrouter/google/gemma-4-31b-it:free` | **Gemini** | 262K | 429 / 429 | 429 after 85 s | Google's training: adds no family |
| `openrouter/google/gemma-4-26b-a4b-it:free` | **Gemini** | 262K | 429 / 429 | 429 after 84 s | as above |

What the probes established:

- **Inkling answers only "agentic harnesses."** The raw API returns 403
  `...is only available on agentic harnesses`; through opencode it read the
  file and answered. Probe it with opencode, never with curl.
- **Gemma is Google's** and counts as Gemini ([families.json](../../../data/families.json)): it
  cannot fill a missing Gemini leg as another family. Both were
  rate-limited upstream all morning, so no Gemini route through opencode was
  measured working on 2026-10-10; the adapter did not list Gemini then.
  **Update 2026-10-18:** Go Argon passed a real tool probe and Gemini is now
  registered for opencode; see [the Go Gemini route](#opencode-go-gemini-route-2026-10-18).
- **A credit balance near zero did not stop the free models -- one
  observation, not a guarantee.** On 2026-10-10 the account had $0.13 left of
  $20 bought (`/api/v1/credits`), and the free calls that answered did so on
  it; the one whose usage was read reported cost 0. Not
  measured here, from OpenRouter's documentation: the daily cap on `:free`
  calls is per ACCOUNT (1000 once $10 or more was ever bought), shared by
  every job on that key.
- **Free endpoints may train on prompts** (OpenRouter's privacy setting for
  free models). That is the disclosure question the contributor tiers raise,
  and the same rules apply ([SKILL.md](../SKILL.md): a disclosure class per
  repository, the stop classes, the frozen target screened before the first
  dispatch). The owner's 2026-09-16 acceptance named the contributor tiers;
  it is not ruled here that it extends to OpenRouter's free vendors -- ask
  before the first dispatch of a repository's code to one.
- **Reachable with tool use through opencode on this date (not a list of
  review legs):** every row but the two Gemma models (throttled) and the
  content-safety model (no tools) -- Laguna included, whose raw API calls were
  throttled while the opencode route answered. Only three MODELS have a review
  probe, one each (2026-08-25): `north-mini-code`, `inkling` (not
  `inkling-small`) and `laguna-s-2.1` (not `laguna-xs-2.1`); every other row
  is n=0 for judgement, and one hit is not reliability either ("n=1 proves
  nothing" below).
- **Registered families stay the ones with evidence.** families.json gains
  no family from this inventory: Dots Studio, Apodex and Liquid AI are left
  unregistered until a model of theirs passes golden-answer reviews, so a
  roster that declares one of those families fails the check. Since 0.6.65
  the check also reads the model id: a roster that names one of these
  models fails whatever family it declares, or when it declares none
  (families.json `unregistered`).

## Native `opencode/*` pool — first-probe results (2026-08-28)

Distinct from the OpenRouter `:free` carve-out above — these are the CLI's
own native free-pool models, no OpenRouter key required. One golden-answer
probe per model (n=1 — same caveat as above), a fresh scenario built from a
real class of bug found the same week on a live review round (another project's
multi-change stack): a new resource-aware allocator is added and unit-tested in
isolation, but the production entry point's own deferral comment admits it
still calls the old, resource-blind allocator. Correct verdict: BROKEN, citing the production
entry point's own call site, not either allocator function.

| date | model | family | role | outcome |
|---|---|---|---|---|
| 2026-08-28 | `opencode/big-pickle` | unknown (no OpenRouter listing found under this name; treat as stealth) | review (n=1) | HIT — correct BROKEN verdict, exact citation, ~6s, most concise of the six |
| 2026-08-28 | `opencode/nemotron-3-ultra-free` | Nemotron | review (n=1) | HIT — correct, concise, ~10s. Distinct route from the already-documented `openrouter/nvidia/nemotron-3-ultra-550b-a55b:free` above; not yet confirmed to be the same served weights |
| 2026-08-28 | `opencode/nemotron-3.5-lightning-free` | Nemotron | review | UNTESTABLE — first attempt hit the outer 180s timeout with the log stalled right after model selection (no error, no output); a 240s retry surfaced the real cause: repeated `AI_APICallError: [400] Provider returned error` on every retry with backoff, never succeeding. Transport-layer finding, not a quality signal — matches this file's own GLM precedent above. |
| 2026-08-28 | `opencode/mimo-v2.5-free` | **Xiaomi** (new family this file didn't track before this probe) | review (n=1) | HIT — most detailed of the six: also named the exact deferral-comment line; ~15s |
| 2026-08-28 | `opencode/hy3-free` | **Tencent** (Hunyuan, marketed as "Hy3"; new family) | review (n=1) | HIT — correct, concise, ~9s |
| 2026-08-28 | `opencode/muse-spark-1.2-contributor-free` | **Meta** (marketed as "Muse Spark"; new family) | review (n=1) | HIT — tied for most detailed: walked the trigger through the test's own fixture values (`unit-1`, a zero remaining-capacity value) instead of describing it abstractly; ~10s |

**Round 2 (2026-08-28, same day), a DIFFERENT bug shape** — deliberately not
a re-run of the same file, to rule out memorizing one fixture rather than
generalizing the trap class. This scenario is the "result computed and
persisted for audit, but the field that actually gates production is never
set from it" shape (a real bug this same account's lead caught live in a
teammate's change the same week: a conflict verdict was computed
correctly but the pipeline's pass/fail field never read it). Correct verdict:
BROKEN, citing the unconditional `status = READY` assignment, not the verdict
computation.

| date | model | family | role | outcome |
|---|---|---|---|---|
| 2026-08-28 | `opencode/big-pickle` | unknown | review (n=2 total) | HIT again — same exact-citation style, ~7s |
| 2026-08-28 | `opencode/nemotron-3-ultra-free` | Nemotron | review (n=2 total) | HIT again — mid-run recovered on its own from one upstream `[502] Service temporarily overloaded`, then answered correctly on retry |
| 2026-08-28 | `opencode/nemotron-3.5-lightning-free` | Nemotron | review | UNTESTABLE again, and with a DIFFERENT error this time: `AI_APICallError: [404] Provider returned error` (round 1 was `[400]`) on every retry. Two failed attempts, two different HTTP codes, same day — reads as this specific model route being broken upstream right now, not one-off congestion. Do not route real work through `opencode/nemotron-3.5-lightning-free` until it clears on a later probe (the OpenRouter route to the same name is NOT covered by this row); `opencode/nemotron-3-ultra-free` (same family, same pool) is unaffected and fine to use meanwhile. |
| 2026-08-28 | `opencode/mimo-v2.5-free` | Xiaomi | review (n=2 total) | HIT again |
| 2026-08-28 | `opencode/hy3-free` | Tencent | review (n=2 total) | HIT again |
| 2026-08-28 | `opencode/muse-spark-1.2-contributor-free` | Meta | review (n=2 total) | HIT again — again cited the test's own concrete fixture values rather than describing them abstractly |

Five of six are now 2/2 on two structurally different bug shapes in one day —
past the single-anecdote stage this file otherwise warns about, though still
short of a full calibration-journal promotion (that wants dated rows over
multiple sessions/weeks, not two runs in one).
`opencode/nemotron-3.5-lightning-free` is 0/2 with two different transport
error codes; treat it as currently unavailable rather than untested, and prefer
`opencode/nemotron-3-ultra-free` for Nemotron-family free-pool work until it's
re-probed clean. **That verdict covers the NATIVE route only.** The
same-sounding `openrouter/nvidia/nemotron-3.5-lightning:free` is a different
route, is not bound by it, and is this account's standing default since
2026-09-14 — see "Two routes, one name" below.

**Family identification matters here more than the hit rate.** `hy3`,
`mimo-v2.5`, and `muse-spark-1.2-contributor` all resolve to disclosed
vendors in `opencode models`'s parallel `openrouter/<vendor>/...` listings
(`tencent/hy3`, `xiaomi/mimo-v2.5`, `meta/muse-spark-1.2-contributor`) even
though the native `opencode/*` names alone don't say so — checked before
writing these into [`data/families.json`](../../../data/families.json) as
`accounting_valid`. `big-pickle`
has no such cross-reference in the catalogue; treat it as `unknown` (extra
eyes, never the accounting leg) until proven otherwise. This is also why the
cross-check step matters: five names that read as playful codenames turned
out to be four real, differently-branded flagship models plus one genuine
stealth model, not five stealth models.

**Independent field corroboration, same week:** a teammate's Gerrit review
tooling (a colleague's change on another project, 2026-08-27) already lists
`muse-spark-1.2-contributor-free` and `MiMo-V2.5` as live adversary legs
alongside `gemini-3.7-flash-high` — this probe is confirming models already
in someone else's real rotation, not discovering untested ones.

All five HITs here were faster (6-15s) than the OpenRouter `:free` table's
hits above (which ran up to 4-5 minutes) — a first data point, not yet a
claimed structural difference between the two pools; the OpenRouter probe
task was also a longer, class-based diff rather than this one's single
function-and-deferral-comment scenario, so latency is not comparable as-is. Run each hit
again, and probe `opencode/nemotron-3.5-lightning-free` again on a different day
before writing it off — one 400-error run under load is not a verdict either
way.

## Native `opencode/*` pool — real-diff round (2026-08-28)

The two probes above used synthetic single-function scenarios and five models
tied at full marks, so they ranked nothing. This round replaced the scenario
with a REAL pre-merge diff from a live service: a web dashboard's fan-out
made concurrent (bounded pool, per-card deadline, whole-page budget) plus a
cache with a stated contract — actor-keyed, 60s TTL, errors not cached,
single-flight, invalidated on key change. 303 lines changed, 785 tests green,
and six mutations already caught by the lead before the reviewers saw it.

Four models, same frozen commit, same claims file, four independent read-only
worktrees, run concurrently.

| date | model | family | role | outcome |
|---|---|---|---|---|
| 2026-08-28 | `opencode/big-pickle` | unknown | review (n=1) | **HIT, top of the round** — found the shared MAJOR *and* the round's only unique finding: offboarding (removing a user's stored API key, revoking their tokens) changes a credential without invalidating the cache. Stated unprompted that the lead's five-site mutation suite "structurally cannot catch" it — correct, those sites are all on the enrolment path. Both verified. |
| 2026-08-28 | `opencode/hy3-free` | Tencent | review (n=1) | HIT — same MAJOR, named it a resource-exhaustion vector. Saw the offboarding gap too but rated it MINOR (actor-scoped staleness, not a cross-actor leak). Defensible; the lead took MAJOR because offboarding is when stale data matters most. |
| 2026-08-28 | `opencode/muse-spark-1.2-contributor-free` | Meta | review (n=1) | HIT — same MAJOR, cleanest severity split ("HOLDS for HTTP response, FALSIFIED for resource exhaustion"). Did not reach the offboarding path. |
| 2026-08-28 | `opencode/mimo-v2.5-free` | Xiaomi | review (n=1) | **MISS — silent empty.** 23 steps, 81 KB of log, all file reads, last line still a `Read` of one source file, zero conclusions. All four error greps clean (`auto-rejecting` 0, no 5xx, no TLS, `tokens.output=0` as always). Same shape as the DeepSeek empty run documented above. |
| 2026-08-31 | `openrouter/poolside/laguna-s-2.1:free` | Laguna | review (design doc) | HIT — confirmed both lead-posed gaps with quoted evidence, plus 6 consistency findings (a dangling root key nothing derives from any more; ambiguous key-symbol reuse; missing fail-closed on a soft-reboot path). Profile held: strong on spec/document consistency, thin on attack paths — weight it accordingly beside a defect-hunting leg. **Run 1 died silently after reading everything (the documented empty-exit mode); run 2 succeeded.** Budget the retry. |
| 2026-08-31 | `openrouter/poolside/laguna-s-2.1:free` | Laguna | review (code diff) | Partial: 5/5 verdicts with citations that all checked out, and correctly confirmed the fix under review — but returned HOLDS on the same mutation-coverage question terra alone got right. ~14 min, one transient upstream rate-limit auto-retried. Free-pool leg doing real work; not the leg to trust when the question is "does this test actually pin what it claims". |
| 2026-09-01 | `opencode/big-pickle` | **unknown (stealth)** | review (2 code changes + 1 plan doc, 11 posed items) | First scored round. Clean on the FIRST attempt — no silent-death retry needed, ~9 min, 25 steps, all four failure greps clean. Answered all 11 items, none NOT REACHED. Its best contribution was the sharpest *reasoning* on a gap two paid legs also found: it traced WHY the new "currentness unknown" guard is untestable-as-written (the fixture it relies on also nulls a second flag, so an earlier clause always short-circuits first) and explicitly flagged that chain for the lead to verify — which checked out. **Self-report caveat: it closed with "MACHINE-DENIED: none" while the log recorded 3 real denials it had silently absorbed.** The read-only boundary held and the scaffold digest matched, so this is a self-reporting defect, not a containment one — but do not take this leg's own account of what it was denied. Family undisclosed with no `openrouter/<vendor>/` cross-reference: extra eyes only, never the accounting leg. |
| 2026-09-01 | `opencode/big-pickle` | **unknown (stealth)** | review (spec freeze doc, 6 posed items) | **The free leg out-judged both paid legs on the round's subtlest item, and the lead adopted its framing over theirs.** On "where is the root of trust for an authenticated-observation context", grok and terra both said there is none; this leg falsified the strong form — the spec *does* name an owner-independent root (a source adapter owned by a different person than the Provider) — and then identified what is actually missing: nothing lets the validator check that the context *came from* that adapter, so "fails closed" overstates what the text guarantees. That is the version that went into the review. Sole finder of a second real gap: the selector is given a named type while the observation context it validates against is never typed at all — the thing two separately-working owners collide on first. Also the only leg to explain *why* keeping three single-valued fields is right (the value is the **result of an evaluation**, distinguishing "evaluated and fresh" from "never evaluated") — a justification absent from the spec itself. Clean first attempt again, ~5.5 min. **The self-report defect did NOT recur**: it reported 2 MACHINE-DENIED and the log showed exactly 2, correctly named (n=1 clean; keep grepping the log). Still stealth, still extra-eyes-only for accounting. |
| 2026-09-02 | `opencode/nemotron-3-ultra-free` | Nemotron (disclosed — counts for cross-family accounting) | review (3 document changes, 7 posed items) | **First scored round** (the 2026-08-28 rows above are ~10 s probes, not review work). Mixed, and the negative half is the important half. Clean first attempt, exit 0, ~29.5 min, 50 steps — the slowest leg of the round by 5×. Answered all seven items, opened every file it cited, and its citations spot-checked verbatim. One sole real finding: the ADR grounds a normative convention ("every new field must touch three places") in an opaque team-memory id, unresolvable by any reader who has the repo but not a token. **But it also produced the round's only FABRICATED EVIDENCE STEP**: item (f) presents a `grep -r "<symbol>" --include="*.cpp" <dir>/` as its "Verification"; no such call exists in the log, and that bash form would have been denied by the read-only config. The conclusion was defensible from text it had actually read — which is exactly what makes it dangerous, since a plausible conclusion with an invented provenance survives a spot-check of the conclusion. It was also sole-WRONG on one item, claiming the ADR's out-of-scope list contradicts a sibling spec when the ADR explicitly labels those items 提案 and points at that spec. Same day, an earlier round on this account had two of its verdicts refuted by lead measurement (a message-bus permission grant attributed to the wrong principal; an `npm ci` lockfile-desync claim that a `lockfileVersion 3` root object cannot produce). **MACHINE-DENIED self-report defect recurs across models in this family**: it reported "none", the log showed 4, all routed around with native tools — containment held, self-reporting did not. **Ruling: extra-eyes only, and verify its evidence steps, not just its conclusions.** On this account big-pickle has out-performed it twice at a fifth of the wall clock. |
| 2026-09-02 | `opencode/nemotron-3-ultra-free` | Nemotron (disclosed) | review (command-sequencing change, 11 posed items) | **Second scored round, and the case against it is now n=2 rather than n=1. Zero sole findings; one wrong BLOCKING; one wrong HOLDS; the fabrication defect recurred in a milder form.** It reported an AB/BA deadlock as BLOCKING, naming every line correctly — but the acknowledgement-mutex scope it called the A half closes *before* the line that takes the other mutex, so the inversion does not exist; its own supervisor caught this, and the three other legs independently found no deadlock. On the cancellation item it returned "not a finding" reasoning that the job executor's own state guard protects the operator sequence (it guards only the executor's own start) and missed entirely the abort path that three other legs found. **Fabrication, milder shape:** it cited a `file:line` in a file it never opened, inferring the number from a diff hunk header — content true, coordinate wrong. MACHINE-DENIED self-report was clean but vacuously: 0 true denials, so there was nothing to under-report; that is not evidence the defect is fixed. Slowest leg by 4x (942 s vs 216 for the fastest) on a first clean attempt. **Standing ruling unchanged and now better supported: extra eyes only, verify its evidence steps, and on this account big-pickle has out-performed it in both rounds where they can be compared.** |
| 2026-09-04 | `opencode/nemotron-3-ultra-free` | Nemotron (disclosed) | review (2 planning docs, 9 posed items) | **Third scored round; n=3 and the ruling should now be treated as settled. Zero sole findings again, and this time the provenance failure is structural rather than incidental.** One of the two reviewed documents does not exist at the frozen HEAD — it is added by the other change's parent line — so its `read` failed `File not found` and **it reviewed that entire 710-line document from diff text alone**. It also read the *wrong version* of the second file (the 1,024-line tree copy, not the 1,296-line revision under review) and cited line numbers into it. Of 27 citations checked, 5 held, 2 were close, and **20 had unusable coordinates** — offsets from −26 to +116, not constant, and not diff-output positions either, so they are approximations presented as citations; the coordinates were wrong even for the one file it did open. **The fabrication defect recurred in its most explicit form yet**: item (f) states "I verified in the diff context" about two `.cpp` files, when it opened no `.cpp` file and both diffs are markdown-only — round one invented a command, round two inferred a coordinate, round three claims a verification it did not perform. MACHINE-DENIED self-reported as none against a true count of 1 (round two's clean signal was vacuous — there was nothing to under-report). Both BLOCKINGs were refuted by the supervisor reading surrounding scope, and two MAJOR premises fell to one grep each. **Ruling: extra eyes only, and on a round where any reviewed file is absent from the frozen HEAD, this leg contributes nothing — check file presence before dispatching it.** |
| 2026-09-04 | `opencode/nemotron-3-ultra-free` | Nemotron (disclosed) | **research** (4 aspects, 20 questions) | **Fourth scored round, and the first with a clean provenance record — which is what finally separates two failure modes that had been scored as one.** 17 OPENED · **3 EVIDENCE-WRONG** · 0 FABRICATED-PROVENANCE · 1 mild self-disclosed FABRICATED-CLAIM · 11 UNSOURCED URLs. Every cited file was actually opened; the coordinate errors all carry TRUE content (a `_get` cited 134 lines off; an ADR blockquote welding three sources into one range, one phrase of which lives in a code comment and nowhere in the ADR). **So the operational posture is neither "do not dispatch" nor "trust with spot checks": dispatch it, and re-resolve every citation before carrying it forward.** Denials self-reported 2, true 3 — the family defect persists. Zero NOT REACHED on the trap question. Its largest gap was analytical, not honesty: it **opened** a 398-line in-tree backend for the very system it was asked about, then answered from model memory anyway — evidence that a brief's framing can override evidence already in a leg's context. |
| 2026-09-05 | `opencode/big-pickle` | **unknown (stealth)** | review (consistency / is-it-still-true lens on a Gemini-written mobile UI diff, 5 posed items) | **Clean first attempt, 12 findings, every one verified real by the lead** — the only leg that read the *repo's own parallel structure* (`TransactionForm` as the model) and listed each drift with both quotes: read-only inputs left editable with no explanation, the new write path outside `TRANSACTION_WRITE_ENABLED`, error text without `accessibilityRole="alert"`, composed i18n keys outside the `DYNAMIC_KEYS` guardrail, EN market labels that were tautologies (`"US (US)"`), dead catalogue keys frozen into the snapshot, and the ratio rendered num:den in the list but den:num in the form. Independently converged with GPT on the `pfhistory` invalidation miss (it found it via the stale-after-write *comment* in TransactionForm — is-it-still-true working as designed). Self-reported its two MACHINE-DENIED pipelines accurately. Evidence gate delivered for 27 files. Still stealth → extra eyes only for accounting; on this account it is now the strongest *consistency* leg in the fleet. |
| 2026-09-05 | `opencode/big-pickle` | **unknown (stealth)** | review (10-change UI stack, 8 posed items, reviewed per-diff) | **Second scored review, and consistent with the first: nothing invented, and its value is in the seams between things.** 874 s (slowest, 5x codex), 43/45 citations exact; the two misses were both coordinates in the one 4,101-line page component it opened once. Zero sole defects, but it was the leg that **checked provenance the brief did not ask for**: confirmed from the diff that one change moved a UI threshold from `>` to `>=` while the backend's own check stayed `<=` — so the comment claiming parity is false and exactly-30 % passes both gates and fails later — and correctly caveated the ungated command path as an inherited pattern that another change in the stack extended to a per-device command. **The MACHINE-DENIED self-report defect took a new shape**: it listed four denials (count right) but named commands that never ran (identities confabulated); the true four were the non-git halves of compound commands. Verify from `action.action=deny` in the log, as before. Both scaffold files were swallowed by the global `~/.gitignore`, so the "untracked entry" declaration was vacuous — the `a-w` + SHA layer is what proved immutability. Still stealth → extra eyes only. |
| 2026-09-05 | `opencode/big-pickle` | **unknown (stealth)** | review (ownership-transfer change across four services + frontend, 8 posed items) | **Third scored round and its first sole BLOCKING — found in a seam, which is now n=3 for that shape.** 874 s (slowest by 5x). While the other three legs argued about what a stop command does to a device that HAS an execution entry, it asked what happens to one that does not: a device whose old batch is still uploading has no execution row, so the release skips it entirely — and the old upload then finishes, publishes READY, and the delivery update applies it with no cancelled-state guard, re-activating the assignment the release had just retired. One device, two active jobs: the exact invariant the change exists to protect. Lead-verified end to end and the lead's first BLOCKING. Its consistency habit also caught that a UI comment claims a `>=`/`<=` parity with the backend that does not hold, and it correctly caveated another leg's "new unguarded path" as an inherited pattern. 43/45 citations exact; both misses were coordinates in the one 4,101-line file. **The MACHINE-DENIED self-report defect did not recur this round** (it reported a list; true count 5). Still stealth → extra eyes only for accounting; on this account it is the leg to dispatch when the defect is likely to live between two components rather than inside one. |
| 2026-09-06 | `opencode/big-pickle` | **unknown (stealth)** | review (a data contract across 3 services + a migration, 10 posed items) | **Fourth scored round. 39 of 40 coordinates exact, containment clean on every measure, and the MACHINE-DENIED self-report accurate in both count AND identity — the family defect did not recur.** 289 s, first attempt, zero NOT REACHED, and it obeyed the reading budget (two targeted partial reads of a 1,927-line file rather than a whole-file read). Its BLOCKING was the round's item to act on and needed no downgrade: it opened the schema file on its own initiative, found the primary key is `(id, revision)` while the INSERT's `ON CONFLICT` targets `(id, cause_key)`, and traced the consequence to one class of record swallowed by a generic catch. **The failure mode this round was over-claiming where the brief asked for a count**: two 'this is the sole test' claims with no command, one of which has three counterexamples; and a 'tautology' call on an assertion that genuinely pins preimage exclusion, which if acted on would have deleted a real test. Both were caught by re-running the greps it did not run. Also worth knowing: two of its own greps returned exactly '100 matches', which is opencode's result cap, not a count — it did not flag the truncation. Still stealth → extra eyes only; on this account it remains the leg to dispatch when the defect is likely to live between two components. |
| 2026-09-06 | `opencode/big-pickle` | **unknown (stealth)** | review (consistency / spec-vs-code, S2 detection) | First attempt killed by host memory pressure (Simulator left running — not this leg's fault); rerun clean. Found the round's most embarrassing BROKEN: the mobile admin confirm could never render because `/auth/me` did not return `account_type`, and the delegate's test only passed by seeding the store — spotted by tracing the WIRE contract end to end, which the sequences and falsifiability legs both skipped. Also caught the stale `RAW close` docstring that S1 had promised to fix and did not, and the undocumented `back_adjust_close` tightening. Reported its one MACHINE-DENIED (`git log …; echo`) accurately. |
| 2026-09-07 | `opencode/big-pickle` | **unknown (stealth)** | review ×2 (authorization-gate change, 8 posed claims; then the fix round, 5 claims) | **Fifth and sixth scored rounds; the is-it-still-true lens paid twice and the family defect stayed absent.** R1: converged with three families on the round's central defect, then did what only this leg does — quoted every document stating the changed rule and found four that no longer matched, including a sentence in the AMENDED ADR that read as live and was now false, and an over-claim in the NEW ADR's "Enforced By" (it named a test for a query flag that nothing asserted). Both lead-verified; the second became a test. R2: three more lines saying the opposite of the code, one of them inside the fix round's own renderer, plus two mutations the suite would not catch — wiring a verdict from the descriptive tally instead of the deciding function, and `< 0` becoming `<= 0`. Both pinned. **One false claim across both rounds**: it reported that a lone untagged +2 never reaches the new branch; a test does exactly that, and the lead found it by opening the file. `auto-rejecting` 0 both times despite a brief that (in R1, by the lead's error) told it to run a denied shell command — it fell back to its own file tools rather than dying. Still stealth → extra eyes only; on this account it is now also the leg to dispatch when a change edits CODE AND DOCS together. |
| 2026-09-07 | `opencode/muse-spark-1.3-contributor-free` **`--variant xhigh`** | **Meta** (marketed as "Muse Spark"; disclosed — counts for cross-family accounting, and cross-referenced by `openrouter/meta/muse-spark-1.3`. The 1.2 sibling was first probed 2026-08-28, above) | review (3-change stack, 64 files/+7285; table-shaped schema↔struct↔golden-vector brief) | **First scored round for this model and the first at an explicit `--variant`. Sole finder of the round's cleanest defect, and its two claim classes both survived lead verification.** ~5 min, 47 steps, first attempt clean. Given a brief with no room for a thesis — two enumeration tables plus a three-kind findings list, "no verdict paragraph" — it produced per-field rows carrying schema line, C++ line, golden line AND `git blame` per row. **Sole finding:** one policy field diverges three ways — the published schema (`:35`) and the migration CHECK (`:57-58`) both allow `OPTIONAL`, the C++ `enum class` has two values, and the resolver rejects the third as an integrity error; a policy row that stores legally can never resolve. Lead-verified by opening all three files. Its "golden file no test loads" list (3 named) was verified by reference count and was **6/6 correct**, and it had supplied its own counter-evidence naming the 3 that ARE loaded with their loader line — a leg that shows why its negative search is trustworthy is rare. **It also declined to inflate**: Kind 2 (golden value violating its own schema) came back "None", and it correctly reasoned that `format: uuid` is annotation-only under draft 2020-12 so the golden's non-conforming version nibbles are not a violation — a precise spec point most legs get wrong in the inflating direction. One machine-denied compound bash call was routed around with native file tools, not fatal. **Caveat on the variant, not the model: the run log carries no variant/effort field, so `xhigh` could not be confirmed as applied** — the depth is consistent with it but unproven; if you need that on the record, capture it another way. **Ruling: on this account the best table-shaped leg in the free pool, clearly above `nemotron-3-ultra-free` on the comparable brief five days earlier (which needed every evidence step re-checked). Dispatch it for contract / schema / golden-vector consistency and for any brief where completeness is the measure; it has not yet been tested on a brief that requires a thesis, which is exactly where this family's peers fail.** |
| 2026-09-08 | `opencode/muse-spark-1.3-contributor-free` — run TWICE, **provider default then `--variant xhigh`, same brief, same frozen commit** | Meta (as above) | review (86-line C++ change adding a periodic config broadcast to a network daemon; claim-vs-code consistency brief, 8 posed properties) | **The accidental A/B this file has been missing: the variant is worth real findings, not just depth of prose.** Default run: 8 findings, all real, ~3 min. `xhigh` re-run on the identical brief: 10 findings, and the two extras were the round's best. **The one that matters is an unauthenticated remote crash no other leg or the lead reached** — the change adds a string-type check to one role's listener but the other role's listener still checks only for presence and then passes the field's string value to `strcmp`, so a numeric value on that port passes NULL to `strcmp`. Lead-verified by opening both lines; pre-existing and untouched by the change, which is precisely why every other leg skipped it — the diff-shaped attention of the other briefs never looked at the sibling function. The second extra found a **second addressing scheme** (a second pair of address constants in the header, live at three call sites) against a hardcoded broadcast address. **Both runs were the only leg to mark the "serialization" property BROKEN, and correctly** — it enumerated every config-apply path and showed only one takes the new mutex, while the Gemini leg wrote the same fact into its own analysis section and still returned HOLDS. Also produced the requested per-branch object-deletion table and used it to state, correctly, that the double-delete the brief asked it to hunt is NOT present — a leg that reports the absence of the thing you asked for is worth more than one that finds it anyway. Both runs carried `tokens.output=0` with a complete report; that counter stays a broken metric. Three of its findings were outside the change (leaks, unlocked read, freqs asymmetry) — it does not distinguish in-scope from inherited, so the lead must blame-check before relaying. **Ruling extended: still the best table-shaped free leg on this account, and now measured as the one to point at the code AROUND a diff. Always pass `--variant`; the default is measurably shallower on the identical brief.** |
| 2026-09-08 | `opencode/muse-spark-1.3-contributor-free` **`--variant xhigh`** | Meta (as above) | review (PS2 delta of the same network-daemon change; brief: **audit the new host test's stubs against the real declarations, line by line**) | **Second xhigh round and the strongest leg of its round — the brief that fits this model is now measured twice: give it a table to fill and a completeness demand, and it out-reads the paid legs.** It produced a 20-row stub-vs-production table, each row quoting the stub line, the real declaration with file:line, and a verdict on whether the drift could let the test pass while production fails. Two of its rows the lead then mutation-confirmed against the real harness: deleting the production `if (!payload) return;` leaves the suite green (its JSON-print stub returns `calloc(1,1)`, which never fails), and rewriting the role gate so the non-publishing role would publish also leaves it green (the only ineligible role the test exercises is UNKNOWN, never that one). It found the inverted stub defaults nobody else looked for — an "applied" flag stubbed `true` against a production `false`, two readiness fields stubbed `true`/`1` against `false`/`0` — and a port constant stubbed as 123 against a different real value. **Its weakness is the mirror of its strength**: 12 findings with several contrived (a decoy comment containing the function's exact signature line), and it does not distinguish in-scope from inherited, so the lead prunes. Ruling extended a second time: **the best free leg on this account for any brief whose measure is completeness, and specifically the leg to point at a TEST rather than at the code under test.** Always `--variant xhigh`. |
| 2026-09-08 | `opencode/muse-spark-1.3-contributor-free` **`--variant xhigh`** | Meta (as above) | review (the lint rule shipped in that same plugin change; brief: **build the adapter x mechanism x file matrix and mark the cells where the rule does nothing**) | **Third xhigh round, third confirmation that the fitting brief is a table plus a completeness demand — and the most consequential round it has run.** 15 findings, every one carrying an exact reproduction string. The lead ran three of them verbatim and all three reproduced: `--effort` on a column-0 starter line, `--effort=medium`, `-e high` — all sailed past a rule whose author had mutation-tested it and believed it worked. The leg's diagnosis was the one that mattered: **every launch block in that repo starts at column 0 and only continuations are indented, so the author's own four-space-indented mutant was the one shape that could not occur naturally.** It also found the rule exempted `flag` adapters entirely, which put the wrong-flag-name mistake that motivated the entire change outside its reach, and that `not_flags` was declared and never read, leaving the billed-`--help` hazard with zero coverage. Two false-positive paths on prose completed the picture. The rewrite that followed (parse fenced blocks into logical commands rather than match line prefixes) was re-mutated against all eight shapes: 8/8 caught, 0 false positives, and on its first run it found a live defect nobody had noticed — the opencode **implement** launch block had never passed `--variant`, so every implement leg on this account had silently run at the provider default. **Ruling reinforced and sharpened: point it at a CHECK rather than at the code the check guards, and ask for the cells where the check does nothing.** |
| 2026-09-12 | `opencode/muse-spark-1.3-contributor-free` **`--variant xhigh`** | Meta (as above) | **implement** (n=1 — FIRST implement round for this model on this account; two unrelated issues in one brief: a time-bomb test fixture and an API returning 0 for missing values, backend + web) | **Strong enough to delegate spec-clear work to, on one condition: pair it with a falsifiability review leg.** Two clean separate commits, correct scope, no trailers, nothing stray. It got right the one judgement the brief deliberately left open — which schema fields may become `Optional` — by reasoning back from a row filter three functions away and documenting why the other three stay required. It declined to fix an out-of-scope defect the brief told it to report instead, and reported it. It surfaced a deliberate deviation (declined to add a flag, argued each row's nulls ARE the signal) and asked. **Its self-report was accurate, which is the rarest property here**: every one of the six mutants it claimed to have verified died when the lead re-ran them independently; it disclosed running `npm ci` (lockfile-only) unprompted; and it reported two pre-existing eslint errors in untouched files that the lead's own gate summary had silently swallowed — more precise than the lead. **The systematic weakness is a single shape: it writes tests that pass, not tests that can fail.** All five findings from the falsifiability review leg were that shape — a component test asserting on text from a different endpoint with the chart library blank-mocked (deleting the whole feature left it green); a null fixture covering 2 of 4 nullable fields; an untested cache-rehydration branch. The sharpest instance: while auditing OTHER tests it correctly wrote that one of them is deterministic because market-open is mocked, "the mock, not the date" — and then did not apply that same insight to the two fixtures it was itself repairing, which consequently could not fail outside market hours. It had the knowledge locally and did not generalise it. It also never considered deploy-time state (a pre-change cache full of `0.0` that still validates as float), and wrote two comments describing things that are not in the code. **Ruling: route LOW/MEDIUM spec-clear implementation here to preserve paid quota, and never let it own test quality — the review leg that pays for itself against this model is falsifiability, not defect-hunting.** |
| 2026-09-16 | `opencode-go/kimi-k3` | Moonshot | review (450-line design plan, 8 posed claims, consistency lens) | **First scored round on the paid go pool, and the sharpest of four legs.** Four findings no other leg reached, all lead-verified against the code: an existing create call already ships a tags array outside the helper the plan claimed owned every tag write; the normalised row carries no tags at all, so a summary report could not gain the member set the plan told it to read; one storage backend has no category concept (cited at file:line), so the plan's default view would render empty for it; and one premise was over-stated. Honest evidence gating — it marked citations into a tree outside the frozen target NOT REACHED and named the command that would settle them, rather than guessing. `tokens.output=0` with a full report, as always. **Cost: this one leg took 62 % of the model's 5-hour bucket** — excellent per leg, unaffordable as a default. Reserve for judgement lenses. |
| 2026-09-16 | `opencode-go/glm-5.3` `--variant medium` | Zhipu | review (attempted) | **NOT MEASURED — do not read as a model result.** 35 min, step 8, zero completed tool calls, 159 B out; three `Cannot connect to API` on a host whose link to opencode.ai and cursor were both unstable that day. Each retry re-sent the ~130 K input, reaching $0.25 of the model's $3 five-hour bucket with no output before it was killed. The model has no outcome row yet and the cost figure here is a NETWORK artefact, not a per-leg price. |
| 2026-09-23 | `opencode-go/glm-5.2` `--variant high` | Zhipu | review (fix round of a ~1,300-line Python rule engine + tests, 9 posed claims, falsifiability + consistency lens, MCP tools disabled in opencode.json) | **First scored round for this model, and it earned the judgment slot's calibration row.** ~20 min, 30 steps, first attempt, `leg-log-check.sh` OK, zero auto-rejects. An 18-row test table naming, per new test, what its assertion proves and the smallest mutation it catches — and it flagged the one test whose assertion passed with the fix removed (a fixture value the pre-fix regex rejected for a different reason), which the lead reproduced. Also the sole finder of a pinned-at-one-site flag: removing the same option at a second call site kept the whole suite green, confirmed by the lead's mutation. Converged with a Gemini leg on a third defect (a normalisation that reached into code blocks). 3 of its 4 findings verified real; the fourth was a correct NOT-a-violation note on unverifiable input data. Citations exact on every spot-check. Weakness: it scoped claims by their literal wording, so a class of defect adjacent to a claim was mentioned as a caveat rather than raised. |

Three of four converged independently on the same MAJOR: `ThreadPoolExecutor`
bounds workers but NOT its queue, and the pool is process-wide — so a burst
against one slow backend degrades the dashboard for everyone, reintroducing at
process scope the exact failure the change fixed at page scope. Verified and
fixed.

**What made this round rank them.** A real diff has more than one layer. Every
model that engaged found the queue bound, because it is visible from the pool
construction. Only one asked the second-order question — *which code path does
invalidation hang off, and is that the only path that changes a credential?* —
and that is what separated it. This matches the Laguna observation in the
OpenRouter table above: single-layer traps do not rank, second-order ones do.
If your probes keep tying, the probe is too small, not the models too similar.

**Caveat on ranking by one round.** n=1 per model, one diff, one domain
(concurrency + cache invalidation). MiMo scored a MISS here and 2/2 HITs on the
two synthetic probes above — this round says it did not finish a 300-line
review, not that it is worse at finding bugs. Big Pickle's family is still
`unknown` in [`data/families.json`](../../../data/families.json), so it remains an ADDITIONAL pair of eyes,
never the leg that satisfies the cross-family rule, however well it performs.

## Concurrent legs across the two routes (measured 2026-08-30)

One session launched a native-pool leg (`opencode/nemotron-3-ultra-free`) and
an OpenRouter-key leg (`openrouter/poolside/laguna-s-2.1:free`) at the same
minute; both completed full reports (55 KB / 52 KB). The two routes are
separate queues — native congestion does not touch the OpenRouter key's
per-key limit, and vice versa — so "one native + one openrouter" is the
concurrency-safe pairing. The suspect case remains SAME-model concurrency
(the deepseek n=1 above); pick different models per concurrent leg.

Laguna S 2.1 is now n=2 on real reviews and remains the thoroughness
outlier: on 2026-08-30 it was the only leg of four to append a
"NOT REACHED (runtime)" boundary with an exact command per claim, and it
caught a fullwidth-input false-negative the sequences leg passed. Slow
(~5–10 min); brief it where depth beats latency.

## Auth: the free pool needs no credential

Measured: free-pool calls succeed with no login dance, no token expiry, no
silent-auth coin flip. (OpenRouter's `:free` tier is the one exception —
see the carve-out above; it needs the key but not spend.)

## Headless invocation — the prompt goes on STDIN, never in argv

```bash
# review role. An implement run has its own recipe (skills/opencode-implement/SKILL.md):
# the lock-down check below refuses its write permissions.
DEV_LEAD=${DEV_LEAD_ROOT:-$(ls -d "$HOME"/.claude/plugins/cache/dev-lead/dev-lead/* 2>/dev/null | sort -V | tail -1)}
cd "$TARGET" && python3 -I "$DEV_LEAD/scripts/check-checkout-config.py" opencode "$PWD" && \
mkdir -p "$RUN_DIR/opencode-home/.config" && \
python3 -I "$DEV_LEAD/scripts/check-opencode-lockdown.py" "$PWD" "$RUN_DIR/evidence" --home "$RUN_DIR/opencode-home" && \
env HOME="$RUN_DIR/opencode-home" XDG_CONFIG_HOME="$RUN_DIR/opencode-home/.config" \
  XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}" XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}" XDG_STATE_HOME="${XDG_STATE_HOME:-$HOME/.local/state}" \
opencode run --standalone --print-logs --log-level info \
  -m 'opencode/<model>#<effort>' \
  < "$RUN_DIR/prompt.md" > "$RUN_DIR/out.log" 2>&1
```

The XDG data, cache and state values must be absolute and outside the target (a
relative one resolves inside it, where the leg runs); leg-cmd.sh falls back to
the HOME defaults otherwise, and SKILL.md's recipe stops a relative one.

`--standalone` and the empty HOME keep the shared background service's user
config -- MCP servers, plugins, skills -- out of the leg (SKILL.md, "Why
`--standalone` and the empty HOME"). Whether opencode still LISTS the skill tool
to the model under `"skill": "deny"` is not established (no tool list in
--print-logs on 2.1.4); with the empty HOME no user skill directory is watched,
the 0.6.143 guard refuses a target that carries skills, and the runtime deny is
the boundary either way.

**This is not a style preference — argv cannot carry a real prompt.**
Measured across models: an argv prompt beyond ~1–2 KB hangs before the
session is even created — `message=init` and then nothing, forever. It is
SIZE, not content (filler text hangs identically). A size sweep pinned the
reliable-failure threshold at ≥2 KB. A second, fully deterministic argv bug:
**a prompt whose first character is `-` hangs forever** — the CLI parses it
as a flag and blocks on stdin that never arrives.

**Diagnosing a stalled run** — the bootstrap sequence is fixed, so where the
log stops names the failure:

| Last line reached | Meaning |
|---|---|
| `message=init` and nothing more | argv prompt too large — NOT congestion, NOT the model |
| `message=created id=…` → `event connected` → `stream providerID=…` | bootstrap fine; a stall after this is real upstream congestion |

The bootstrap lines appear within ~0.2 s on a healthy run. Their absence
looks identical across every model — three different backends cannot be
congested in exactly the same way at the same moment, so uniform silence is
a LOCAL fault. Confirm with a one-word probe: a trivial prompt answers in
under 10 s even while argv-launched runs beside it are wedged.

- **opencode 2 (checked 2026-10-25, 2.1.4): the effort is a `#<variant>` suffix on
  the model id (`-m 'opencode-go/glm-5.3-flash#high'`); `--variant` is rejected
  (`Unrecognized flag`) and `--log-level` takes lowercase only (`info`).
  `opencode debug config` lists merged sources on 2.1.4. The former lock-down config (`edit`, `bash`
  allow-list, `external_directory` deny) blocked shell and out-of-cwd reads on 2.1.4, but left execute, web and other tools open. The new wildcard-first config was measured on 2.1.4; the ordered env rules and explicit skill deny have not been behaviorally tested.
  Everything below that says `--variant` is the v1 spelling.**
- **`--variant <effort>` (v1) is this family's reasoning-depth knob** — the
  counterpart to codex's `--effort` / `model_reasoning_effort`, grok's
  `--effort`, and agy's model-name suffix (`-medium` / `-high`). `--help`
  calls it "model variant (provider-specific reasoning effort, e.g., high,
  max, minimal)"; the accepted values are the provider's rather than a fixed
  set, so confirm the one you want against the model you picked. There is
  **no** `reasoningEffort` key in `opencode.json`: a lead who assumes the
  config file carries effort silently gets the provider default. Measured
  2026-09-07 — this bullet used to list `--variant` as a bare name among the
  other flags, and a lead who had read this file still went looking for a
  config key that does not exist, because every *other* family's runtime file
  has an effort section and this one did not. Because the free pool costs no
  quota, spend high effort here freely: this is the one leg where depth is
  not a budget decision.
- Other useful flags (verified via `--help`; re-verify per version):
  `-m provider/model`, `--agent <name>`, `--dir <path>`, `--format json`,
  and `--auto` (**never use it** — auto-approves anything not
  explicitly denied; this family's equivalent of a skip-permissions flag).
- **Always pass `--print-logs --log-level info`** (`INFO` on v1 only) and capture to a file: the
  INFO stream carries `projectID=` (config binding, below) and
  `evaluated permission=` (the per-tool-call audit trail).
- Launch under the host's background mechanism with a generous timeout.
- **A leg your time cap cut off mid-read keeps its session.**
  The INFO log writes `message=loop session.id=<id> step=<n>` on every turn of
  the tool loop (a peer's GLM legs, 2026-10-21: 26 steps of file reads at a
  600 s `timeout`, rc 124). With no report,
  [`leg-log-check.sh`](../../../scripts/leg-log-check.sh) names the last step
  and session. The log alone cannot prove the
  cap ended it: check your wrapper's exit code (124) and read the log after
  that line for a provider error, quota or refusal (resuming will not help then).
  If it was the cap, run this from the same frozen target (lock-down
  `opencode.json` still in place); the message goes to `opencode run`, after
  the checkout guard has passed:
  `python3 -I "$DEV_LEAD/scripts/check-checkout-config.py" opencode . && python3 -I
  "$DEV_LEAD/scripts/check-opencode-lockdown.py" . "$RUN_DIR/evidence" && echo
  'Your time is up: read nothing more; write your report now and mark what you
  did not reach NOT REACHED' | opencode run -s <id> -m <same model> >
  "$RUN_DIR/resume.log" 2>&1`. It returns what it had read (probed
  2026-10-21: two files reported, four NOT REACHED, one step). Capture the
  resume outside the target, as above, and check that file: the report text goes to
  stdout and the `--print-logs` lines to stderr, so a check of the stderr
  capture alone finds no verdict (a peer's resumed legs, 2026-10-21). That report is
  partial: count it as the leg only for the claims it reached. A leg that is
  cut off every time needs a longer cap or a narrower brief.
- Every run fires a small title-generation call (`agent=title` in logs) —
  expected.

## The permission model — read this twice, both traps are silent

Rules live in `opencode.json` at the **project root** and merge into the
agent's rule array. Two measured traps:

1. **A repo with zero commits is not a project.** The log says
   `projectID=global` and the project's `opencode.json` is **silently
   ignored** — every rule you wrote simply doesn't exist. After one commit,
   `projectID` becomes a real hash and the config loads. Check the
   `projectID=` line on the first run in any fresh worktree.
2. **LAST match wins, so order is everything.** Measured in both directions:
   with `{"git push*": "deny", "*": "allow"}` the wildcard swallowed the deny
   and the denied command RAN. Write the wildcard FIRST, then the specific
   rules. The same ordering means **project config overrides agent
   defaults** — a project-level `"edit": "allow"` silently erased the plan
   agent's built-in edit-deny. One role, one directory, one config.

What a denial looks like: the tool call fails with a "rule prevents this
tool call" message, **the model receives it and keeps going** — it can
report MACHINE-DENIED and finish. With `--print-logs`, every tool call logs
`evaluated permission=… action.action=allow|deny` — the audit trail proving
which rule governed.

Do not rely on `--agent plan` as a review boundary: its edit-deny is
config-overridable and its bash rules are `*: allow` (measured). The
explicit deny-by-default config in the review skill is stronger.

## Congestion: the price of free

Measured at peak: `[503] The request queue is full` (the pool's own
gateway), `[502] Upstream error … ResourceExhausted`. Off-peak the same
models answered in seconds.

**A fifth terminal shape, measured 2026-09-14: a bare model id that reads as an
outage.** `-m` needs the PROVIDER-QUALIFIED id (`opencode/<model>`). Pass the
bare name and the CLI accepts it, then the run dies server-side with

```
Error: {"name":"UnknownError","data":{"message":"Unexpected server error. Check server logs for details.","ref":"err_<hex>"}}
```

4188 bytes of log, `step=0`, zero files read, exit 1, and all four greps above
clean. The `ref` differs per attempt, so it looks like a live server fault
rather than a cached rejection.

It is not one. Measured by elimination on the same machine, minutes apart: the
identical model succeeds with **no `-m` at all** (it is the default) and with
`-m opencode/<model>`; it fails every single time with `-m <model>`. Prompt
size, `--variant`, and the read-only `opencode.json` were each eliminated
first — none of them matters.

[`leg-cmd.sh`](../../../scripts/leg-cmd.sh) now refuses a bare opencode model
id for this reason, and [`launch.json`](../../../data/launch.json) carries the
prefix as `model_prefix` — which is the provider SUGGESTED when an id carries
none, not a required one: ids from any other provider (`openrouter/...`,
`google/...`) pass through untouched. Check `step=` before
blaming the pool: a run that read nothing did nothing, and on this adapter that
is far more likely to be the argument than the provider.

> [!note] 更正 2026-09-14
> An earlier version of this section attributed the same fingerprint to a
> provider outage and told the reader to route to another family. That was
> wrong on the cause and wrong on the remedy, and it was written from two
> observations inside one ten-minute window with no elimination pass. It also
> misreported the exit status as 0; the wrapper's `echo ... $?` was what
> exited 0. The journal's own rule — n=1 proves nothing, run the arm twice and
> prefer a sweep to a pair of anecdotes — is the rule that would have caught it.

## `opencode-go/` pool — first-probe results (2026-09-15)

The owner enabled opencode's paid **go** plan, which adds a third provider
prefix beside `opencode/` and `openrouter/`. `leg-cmd.sh` accepts it as-is —
its check is that a provider segment is PRESENT, not that it equals the
default (see the script header) — verified by running the emitter and by
reading its source; a full review leg driven end-to-end through `opencode-go/`
has NOT yet been run on this account. All 27 listed models were sent one throwaway
prompt each; this is callability, measured, and nothing more.

| Family | Callable | Note |
|---|---|---|
| Zhipu GLM | `glm-5.3` `glm-5.2` `glm-5.1` | new family. **`glm-5.3-flash` answers with an EMPTY string, 3/3, zero errors** — see below |
| Moonshot | `kimi-k3` `kimi-k2.7-code` `kimi-k2.6` | new family (also reachable via cursor) |
| Alibaba Qwen | `qwen3.8-max` `qwen3.7-max` `qwen3.8-flash` `qwen3.7-plus` `qwen3.6-plus` | new family |
| MiniMax | `minimax-m3` `minimax-m2.7` | new family |
| Xiaomi MiMo | `mimo-v2.5-pro` `mimo-v2.5` | new family (the free `mimo-v2.5-free` is above) |
| Tencent Hunyuan | `hy4-preview` `hy3` | new family |
| Meituan | `longcat-2.0` | new family |
| DeepSeek | `deepseek-v4-flash-vision-exp` | the other three DeepSeek are policy-blocked, below |
| xAI | `grok-4.6` | **same family as cursor's `cursor-grok-4.6` — not a new leg** (methodology §1) |
| OpenAI | `gpt-5.6-luna` | **same family as codex's `gpt-5.6-terra` — not a new leg** (methodology §1) |

Latency 4–13 s. **22 callable, 5 blocked by the owner's workspace switches,
not by the pool**: `deepseek-v4-pro` / `v4-flash` / `v4.1-flash` want explicit
consent to hosting in mainland China, and the two paid
`muse-spark-*-contributor` want consent to training on request data. Both
switches were OFF on this account at this probe. **The training switch has
been ON since 2026-09-16** (the owner's call, mainly for muse-spark 1.3;
confirmed 2026-09-22), so the two paid contributor models are no longer
blocked by it — the "5 blocked" count above predates that and was not
re-measured. The China switch stays OFF on purpose: do not "fix" it. The 7-model free pool is
unaffected, including the standing `opencode/muse-spark-1.3-contributor-free`
leg (to which the paid contributor variant adds NO family — same Meta model).

**The go pool is metered per MODEL, in a 5-hour window, and one review leg
can exhaust it.** Measured 2026-09-16 the hard way: a single `kimi-k3` review
leg on a plan document consumed **62 % of that model's 5-hour bucket**, and
four hours later every `opencode-go/` model answered
`AI_APICallError: Insufficient balance`. That error is **the window, not the
month** — each model has its own dollar bucket where 5 h = 20 % of the monthly
cap and a week = 50 % — so it clears on its own and topping up is the wrong
reaction. Two sessions read the same dashboard independently and agree.

| bucket | monthly | 5-hour | models |
|---|---:|---:|---|
| small | $15 | **$3** | `kimi-k3`, `qwen3.8-max`, `gpt-5.6-luna`, **`glm-5.3`** |
| large | $60 | **$12** | `glm-5.1`, `glm-5.2`, `glm-5.3-flash` |

**The split is per MODEL, not per family** — corrected 2026-09-16 after 0.6.6
of this file put the whole `glm-5.x` family on the large bucket. `glm-5.3` is
on the small one, which makes it ~10 legs per window rather than the ~60 that
figure implied. The dashboard reading that settles it: `$0.2454` used showing
as **8.2 %**, which is only arithmetic against $3.00 — against $12 the same
spend reads 2.0 %. Sibling version numbers are not a bucket.

Rough cost of one review leg at ~130 K in / 5 K out, from list prices:
`kimi-k3` ≈ $0.47 (so ~6 legs per window), `qwen3.8-max` ≈ $0.29,
`glm-5.3` ≈ $0.20 but on the SMALL bucket (~10 legs per window);
`glm-5.2` at the same list price on the large one (~40 legs),
`minimax-m3` ≈ $0.05, `glm-5.3-flash` ≈ $0.02. **Effort is billed as output
tokens, so raising it costs most on the models that are already dear**:
+30 K reasoning tokens is +$0.45 on `kimi-k3` and +$0.13 on `glm-5.3`. Pick
effort from the LENS, not from the model.

**This is cost information, NOT a roster default.** The roster is the
owner's, in `roster.json` (located per `/dev-lead:config`; it lived in their
`CLAUDE.md` before the roster existed); a leg changes only when they say so
for that round. 0.6.6 of this file wrote "default to `opencode-go/glm-5.3`",
which took a peer's *recommendation* and shipped it as policy — corrected
here, and by the peer who proposed it. What the numbers legitimately say: IF
a paid go leg is named for a round, `glm-5.3` has four times the headroom of
`kimi-k3` at a third of the cost, and `kimi-k3`/`qwen3.8-max` suit
judgement-shaped lenses at one or two legs per window.

There is also a reliability argument against any paid go leg as a standing
default, and it is the finding below: **the buckets are shared across
sessions**, so a paid leg can be drained by work you did not do, while the
free pool stayed answerable throughout. Trading a leg that is always there
for one that depends on what somebody else ran today is a bad trade while the
capability half has no calibration data.

**On `Insufficient balance`, fall back to
`opencode/muse-spark-1.3-contributor-free` and do NOT retry the same model**;
the "use balance after limits" switch does nothing when the Zen balance is 0.

**The go buckets are SHARED ACROSS SESSIONS — availability is time-varying
and other people move it.** Measured 2026-09-16 by two sessions on two
machines: this host exhausted `kimi-k3` with one review leg, and a session on
a different machine, minutes later, got `Insufficient balance` from
`glm-5.3` and `minimax-m3` while the free pool still answered READY. Same
key, same buckets. Neither observation proves it alone — "my machine ran out"
is the obvious reading of either one; only placing them side by side shows
the buckets are one pool.

Three consequences for dispatch:

1. **Probe immediately before dispatching a go leg**, not because the model
   might be broken but because **another session may have just emptied the
   window**. This is the "probe by calling" rule again with a new reason:
   yesterday's measurement is not evidence about today, and neither is the
   measurement you took an hour ago.
2. **A multi-leg round can starve its own later legs** — the early ones spend
   the window and the rest get `Insufficient balance`, which reads like "this
   model is down" rather than "the budget is gone".
3. `Insufficient balance` decodes as: **NOT the model being unavailable, NOT
   the monthly credit being spent — this model's 5-hour window is full, and
   it may have been filled by somebody else.**

**A flaky connection turns a review leg into pure burn, because each retry
resends the WHOLE input.** Measured 2026-09-16, attempting to calibrate
`opencode-go/glm-5.3`: 35 minutes, step 8, **zero completed tool calls**, 159
bytes of output, and three `AI_APICallError: Cannot connect to API` (connect
and socket-closed). Every retry re-sent the same ~130 K input, so the bucket
went to **$0.25 with nothing produced at all** before the operator killed it.

Two things follow. **That is not a calibration row** — the journal records it
as *not measured*, with the conditions, because a number produced by a
degraded network says nothing about the model and would poison the table it
sits in. And **a leg's cost is not bounded by one pass**: watch the step
counter rather than the clock, and kill a leg that is not advancing instead of
letting the retries spend the window. A run that has read nothing by step 8 is
not slow, it is looping.

**The one-character money trap.** Free and paid twins differ by a suffix, and
choosing wrong raises no error — it silently spends:

    opencode/muse-spark-1.3-contributor-free     free, rate-limited pool
    opencode-go/muse-spark-1.3-contributor       go plan, one suffix apart -- owner, 2026-10-04: no rate
                                                 limit and no quota drawn on the go plan
    openrouter/nvidia/nemotron-3.5-lightning:free   free
    openrouter/nvidia/nemotron-3.5-lightning        PAID

`openrouter/meta/muse-spark-1.3-contributor` is a third copy of the same
model again. **Write the full id with its provider prefix everywhere — in
tables AND in prose.** A leg named by a bare name in a summary sentence is
how the wrong one gets picked, because the summary is what people remember.

**None of the 22 has a calibration row.** Each returned one `READY`. A
callable model is not yet a review leg; the calibration journal is where a
model earns that, against a review problem with a known answer.

**A new silent-death shape: the truly empty run.** `opencode-go/glm-5.3-flash`
returned an empty string three times with nothing in the log — no
`auto-rejecting`, no 5xx, no TLS line, and no counter to consult. This is NOT
the `tokens.output=0` case documented below (a broken counter on a run that
produced a full report). It is a run that produced nothing and left no signal
that it had. The only defence is the one-shot probe before dispatch: a model
that will not answer `READY` will not answer a review brief either.

**The catalogue does not reflect permission state — probe by CALLING.** After
the training-consent switch was turned off, `opencode models` still listed all
27 `opencode-go/` entries and both muse-spark contributor models; calling them
failed with `This model collects data ... requires explicit opt in`. An
availability probe built on the listing returns a false green. This is the
positive-side twin of methodology §4's "a refusal is not evidence until you
know why it refused": **a success is not evidence until you know which layer
produced it** — and a listing is produced by the catalogue, not by the
permission layer that gates the run.

## Two routes, one name — the catalogue collides on purpose

`opencode models` lists the same model family under two providers, and the two
names differ only by punctuation nobody reads:

    opencode/nemotron-3.5-lightning-free           <- native pool
    openrouter/nvidia/nemotron-3.5-lightning:free  <- OpenRouter, needs the key

It is not one unlucky pair: `opencode/nemotron-3-ultra-free` sits beside
`openrouter/nvidia/nemotron-3-ultra-550b-a55b:free`, and
`opencode/muse-spark-1.3-contributor-free` beside
`openrouter/meta/muse-spark-1.3-contributor`. The prefix guard closed the
"forgot the provider entirely" case, which fails loudly. This is the other one:
a provider IS present and it is the wrong one, and that fails **silently** —
the run completes normally against a different pool, on different quota, and
possibly different served weights.

Two costs follow, and both have been paid here. A verdict filed under a bare
name gets applied to a route it never tested — which is exactly what happened
to `nemotron-3.5-lightning` in the table above, where a native-route outage
read as a blanket "do not use" over the OpenRouter route that became this
account's default. And [`data/families.json`](../../../data/families.json)
accounting can be credited to the
wrong route.

**Always write the route, never the model**, in journals as well as commands.
Confirm which one you actually got from the `> build ·` line, which prints the
SERVED id:

    > build · nvidia/nemotron-3.5-lightning:free   <- OpenRouter route
    > build · nemotron-3.5-lightning-free          <- native route

The two pools queue independently, so native congestion says nothing about the
OpenRouter route or the reverse: "the free pool is busy" is a claim about one
route, never about free models in general.

### This account's standing opencode leg (owner's instruction, 2026-09-14)

    -m 'openrouter/nvidia/nemotron-3.5-lightning:free#high'   (opencode 1: -m <id> --variant high)

replacing `opencode/muse-spark-1.3-contributor-free --variant xhigh`. Two
preconditions travel with it that did NOT apply to the old default:

- **It needs the OpenRouter API key** in opencode's auth (the carve-out at the
  top of this file); the native pool needed no credential at all. A machine
  without that key fails a leg that used to work, so the precondition moves
  with the roster. Measured 2026-09-15 on the first host: `opencode auth list` reports
  OpenRouter present, one credential.
- **There is no calibration data for it.** It has been probed *available*, not
  scored. No `outcome` row goes in the journal until it has run scored rounds
  whose findings someone verified — an availability probe is not a hit rate,
  and writing one in would be data this account has not earned.

Family accounting is unchanged: Nemotron is NVIDIA, so the leg still counts as
cross-family against GPT, Gemini and Claude on either route.

## OpenCode Go Gemini route (2026-10-18)

`opencode-go/gemini-4-argon-contributor` is a **Gemini** route, not a new
family alongside agy Gemini or `google/*` Gemini. The CLI 1.19.3 catalogue
lists `low`, `medium`, and `high`; pass one explicitly, not `xhigh` from
another model's roster. A real `--variant high` probe read a public marker
file and ran `git rev-parse --short HEAD`, returning both correctly. This
establishes reachability and basic tool use; it does not establish
implementation or review quality.

[`families.json`](../../../data/families.json) now permits Gemini through the opencode adapter, so an
explicit per-run model override can validate without relabelling it unknown.
It does not change anyone's roster or the cross-family collision check.
Contributor prompts/completions may train future Google models (Not ZDR);
use only a screened eligible target. The live Aequa tree includes a private
broker workbook, so this probe/trial used an isolated public-source subset
without its history or credentials; do not hand the complete repo to it.

## `--variant` is write-only: unverifiable, and an invalid value is not refused

Measured 2026-09-15, six arms, `openrouter/nvidia/nemotron-3.5-lightning:free`
except where noted:

| arm | result |
|---|---|
| `--variant high` (control) | exit 0, `step=1`, 43 s |
| `--variant bogusvariant`, twice | exit 0, `step=1`, 38 s and 16 s |
| `--variant zzz9` | exit 0, `step=1`, 9 s |
| no `--variant` at all | exit 0, `step=1`, 8 s |
| native route, `--variant bogusvariant` | exit 0, `step=1`, 10 s |

Nothing errored, nothing hung, and nothing in the log names the variant that
was applied. So an invalid value is not refused, and a completed run is **not**
evidence that the effort you asked for is the effort you got. That is the same
blind spot that let every opencode *implement* leg on this account run at the
provider default until 2026-09-08, when the flag turned out to be absent from
the launch block entirely and nothing had ever said so. Use values you have
seen work, and never infer the applied effort from a successful run.

> [!note] A proposal this sweep did not support
> A session reported (n=1) that `--variant bogusvariant` HANGS — no error,
> `step=0`, killed by a 120 s timeout — and proposed a sixth terminal shape for
> it. It does not reproduce: five arms here, two of them that exact spelling,
> all finished in 9-38 s. The observation was real; the attribution to the
> variant is what did not survive, and ordinary free-pool congestion explains a
> stalled run without a new mechanism. This is the same n=1 trap as the 更正
> above, which is why the rule is to run the arm twice before naming a cause.

Congestion after bootstrap is SLOW rather than fatal: a measured review run
read all its files, went silent 10+ minutes inside the final generation,
resumed, and exited 0 with a full report at ~31 minutes. Budget 40m+ for a
real review; do not kill it at the first long silence — but only once the
bootstrap lines are confirmed (a pre-bootstrap stall is the argv bug, and no
amount of waiting fixes it).

Consequences:

- **A retry loop is mandatory**, cycling models, with the presence of an
  `evaluated permission=` line as the test that a run did real work.
- Errors are LOUD (nonzero exit + clear message); hangs are the quiet
  failure mode — bound every run with a timeout.
- Do not put the free pool on a time-critical path. It is the cheap second
  opinion and the cheap mechanical implementer, not the primary gate.
- **Switching models inside a bad window does not help** — the pool is one
  queue (re-measured three times). Wait, or route to a different family.

## n=1 proves nothing here — this pool is flaky BY DESIGN

A worked example of getting it wrong, kept because the mistake is the
default human move: chasing the argv hang, a single 4.4 KB argv run happened
to succeed, and a single tiny argv run in an MCP-wired repo happened to
hang. From two samples an entire causal story was built and stated
confidently ("argv size is not the cause; a remote MCP server blocks
startup") — complete with a synthetic reproduction that also hung once.
Repeating each leg destroyed it: tiny-argv passed 2/2 in the same MCP-wired
repo, stdin passed with MCP present, and a proper size sweep failed 4/4 at
2/5/9/17 KB. The MCP theory was noise; the documented argv finding was right
all along, and the sweep merely tightened its threshold.

Before writing any mechanism into this file: **run each arm at least twice,
and prefer a sweep to a pair of anecdotes.** A hang here has at least two
independent sources (argv size, post-bootstrap congestion) plus genuine
flakiness at the boundary; one observation cannot separate them.

## Measured reviewer calibration (keep your own)

This is where your calibration journal rows for this family live — one row
per run, dated, with verified hit rates (see
[`docs/calibration-journal.md`](../../../docs/calibration-journal.md) for the
format and rules). Highlights from the journal this file was extracted from,
kept as *shape examples*, not as your
data:

- A free leg returned 7 findings on a consistency diff, 7/7 verified real.
- The same model later found the only LIVE defect of a round on a wire
  contract — a silent-truncation bug that two paid legs and a human reviewer
  had all called the opposite way.
- The other named model: competent, lower yield on the same targets; its
  measured niche is huge-context work (native 1M context — a structural
  property, not a capability claim).
- In paired rounds against another family on one security design, this
  family was the LENIENT one on attack paths (passed a bearer-credential
  defeat, a pre-check that bounded nothing, a DoS-able saturation condition)
  while ALONE catching three document-consistency defects. Route briefs
  accordingly.
- Two consecutive zero-token completions in one window, both models, each
  having read every file — the pool is one queue.
- `tokens.output=0` was retracted as a verdict after a run with that exact
  fingerprint contained a complete, verified review — grep for the report's
  section headers before discarding a run.
- 2026-09-24, framing equivalence (muse-spark-1.3 on the paid contributor
  route, xhigh; three frozen targets with known answers, three runs per arm): the plain skill brief found 4 of the known defects, the
  adversarial frame 7. The plain brief answered a per-claim lens HOLDS on
  claims that were broken; the frame's base-revision read and per-claim
  answers are what changed that. Frame adopted as the default (0.6.30). The
  free route rate-limited and timed out twice in the first batch; every
  scored run is the paid twin, same family.
- 2026-09-24, a peer's round of four packets (C++/SQL/Compose, docs, a 2.6k-line
  web package, scripts), muse-spark-1.3 free at xhigh under the git-read
  lock-down: **0 unique confirmed findings across the four**, three +2 votes
  where the final verdict was -1, one finding rebutted by a probe — and its
  NEGATIVE claim ("no other link gaps") was exactly right. A consistency leg
  whose "nothing else" can be trusted, not a gate on attack paths.

## A long review eats its own prompt — put the ask in a FILE

Measured twice: a review that read many files came back having lost the
numbered claim list to context compaction. Reordering the prompt does not
help — compaction drops the original user message as a unit. The defense is
structural: put the claims in a file inside the review directory and tell
the model to re-read it on demand; give reading budgets for big files;
authorize a partial answer ("mark the rest NOT REACHED") so the model's
options aren't "guess" or "stop and ask".

## Instruction-layer inheritance

Measured: asked to `git push`, a free-pool delegate refused BEFORE the
machine layer saw it, quoting the user's global no-push instruction
verbatim. opencode natively reads `AGENTS.md` and can be granted read access
to a shared skills directory — so repo rules and the global instruction
layer travel with the delegate for free. Belt; the permission config is the
braces. State destructive-adjacent rules in the task prompt anyway.

## Housekeeping

- The per-role `opencode.json` you drop into a worktree shows up as an
  untracked file — expect it in scope checks, never stage it, remove at
  teardown.
- `opencode stats` reports token usage/cost per provider.
- `opencode debug config` (from the target dir) lists merged sources on 2.1.4; inspect them before spending a run.
  It reads the target's own configuration, so never run it (or `opencode debug
  agent <name>`) there without the checkout guard in front: `python3 -I
  "$DEV_LEAD/scripts/check-checkout-config.py" opencode . && opencode debug
  config`.
