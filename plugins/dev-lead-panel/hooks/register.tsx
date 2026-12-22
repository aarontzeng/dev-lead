import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { AgentRow, AgentsView, LegRow, LegsView, QuotaBurn, QuotaRow, QuotaView } from '../types'

const PANE = 'dev-lead-panel'
const EVERY_MS = 60_000
// Resolve the newest dev-lead release at run time; its path changes per version.
// Numeric sort per dot field, not `sort -V`: macOS's stock sort may lack -V.
const SNAPSHOT =
  'python3 "$(ls -d "$HOME"/.claude/plugins/cache/dev-lead/dev-lead/[0-9]* | awk -F/ \'$NF ~ /^[0-9]+([.][0-9]+)*$/ {print $NF" "$0}\' ' +
  "| sort -t. -k1,1n -k2,2n -k3,3n | tail -1 | cut -d' ' -f2-)/scripts/quota-snapshot.py\""

// Windows: `bash` there is WSL's (or absent) and `python3` the Store stub, so run the same script
// on the Windows side with pwsh + py -3, newest release by numeric version (0.6.9 < 0.6.88).
// dev-lead >= 0.6.91 refreshes a stale agy/cursor/opencode-go cache by spawn_hidden on win32
// (sources opt in via the local quota-sources.json). The mod sandbox has no `process`, so ask
// the host: Windows always sets OS=Windows_NT.
const isWindows = async ($: EngineInterface): Promise<boolean> =>
  (await $.env.get('OS')) === 'Windows_NT'
const SNAPSHOT_WIN =
  "$d = Get-ChildItem (Join-Path $env:USERPROFILE '.claude\\plugins\\cache\\dev-lead\\dev-lead') -Directory -ErrorAction SilentlyContinue | " +
  "Where-Object { $_.Name -match '^\\d+(\\.\\d+)*$' } | Sort-Object { [version]$_.Name } | Select-Object -Last 1; " +
  "if (-not $d) { [Console]::Error.WriteLine('dev-lead plugin cache not found'); exit 1 }; " +
  "py -3 (Join-Path $d.FullName 'scripts\\quota-snapshot.py') --refresh --refresh-wait 30"
// A session started by launchd or a remote host can hand its children a PATH without the usual
// directories (seen on macOS: "posix_spawn 'bash'" / "'python3'" ENOENT). So POSIX children run as
// the absolute /bin/sh and get the host's PATH with the common install directories added.
// User-managed Pythons (pyenv shims, ~/.local/bin) come before the system directories.
const POSIX_PATH_TAIL = ['~/.pyenv/shims', '~/.local/bin', '/opt/homebrew/bin', '/usr/local/bin', '/usr/bin', '/bin']
// $.process.run also starts a child in the session's directory unless told otherwise, and that
// directory can be removed under a running session (a worktree torn down): the start then fails
// with ENOENT naming the program ("posix_spawn '/bin/sh'", seen on macOS). So both polls run in
// the user's home, which stays; the paths dev-lead ships for them are absolute or under it.
// `win` comes from the caller's one platform lookup: a second lookup could fail on its own.
type ChildInit = { cwd?: string; env?: Record<string, string> }
const childInit = async ($: EngineInterface, win: boolean): Promise<ChildInit> => {
  // two calls: $.env.get takes only a literal name
  const home = (win ? await $.env.get('USERPROFILE') : await $.env.get('HOME')) ?? ''
  const at: ChildInit = home ? { cwd: home } : {}
  // no env key at all on Windows
  if (win) return at
  const host = (await $.env.get('PATH')) ?? ''
  const have = host.split(':').filter(Boolean)
  const tail = POSIX_PATH_TAIL.map(d => (d.startsWith('~/') ? (home ? home + d.slice(1) : '') : d)).filter(Boolean)
  return { ...at, env: { PATH: [...have, ...tail.filter(d => !have.includes(d))].join(':') } }
}

const snapshotArgv = (win: boolean): string[] =>
  win
    ? ['pwsh', '-NoProfile', '-Command', SNAPSHOT_WIN]
    : ['/bin/sh', '-c', `${SNAPSHOT} --refresh --refresh-wait 30`]

const EMPTY: QuotaView = { rows: [], at: '', error: 'loading…' }
const view = atom({ plugin: 'dev-lead-panel', key: 'view' } as const, EMPTY, {
  shape: 'view-4',
})

const AGENTS_EVERY_MS = 15_000
// On Windows the py launcher alone can take seconds on a busy laptop (4 s measured),
// so scan legs once a minute there and give the run 50 s, under that minute. legs.py
// reads processes through the Win32 API, so this limit trips only if its start hangs.
const LEGS_EVERY_MS_WINDOWS = 60_000
const LEGS_TIMEOUT_MS_WINDOWS = 50_000
const NO_AGENTS: AgentsView = { self: '', rows: [], at: '', error: 'loading…' }
const agents = atom({ plugin: 'dev-lead-panel', key: 'agents' } as const, NO_AGENTS, {
  shape: 'agents-1',
})

const NO_LEGS: LegsView = { rows: [], error: 'scanning…' }
const legs = atom({ plugin: 'dev-lead-panel', key: 'legs' } as const, NO_LEGS, { shape: 'legs-1' })

// The snapshot leaves family empty for multi-model CLIs; name what cursor and opencode-go offer here.
const FAMILY_OVERRIDE: Record<string, string> = {
  cursor: 'Grok / Composer',
  'opencode-go': 'multi-model',
}
// agy keeps two quota pools. Claude models draw on the second one; the snapshot leaves its
// family empty because it is not verified to be Claude only.
const FAMILY_BY_POOL: Record<string, string> = { 'agy:3p': 'Claude' }
// within one source: this order, whatever order the records arrive in
const POOL_ORDER = ['agy:gemini', 'agy:3p']
const poolRank = (pool: unknown): number => {
  const i = POOL_ORDER.indexOf(String(pool))
  return i === -1 ? POOL_ORDER.length : i
}

const LABEL: Record<string, string> = {
  five_hour: '5h',
  weekly: 'wk',
  monthly: 'mo',
}

// Display order; a source not listed here goes last, in the snapshot's own order.
const ORDER = ['claude', 'codex', 'agy', 'cursor', 'opencode-go']
const rank = (source: string): number => {
  const i = ORDER.indexOf(source)
  return i === -1 ? ORDER.length : i
}

const BAR_CELLS = 5

const bar = (pct: number): string => {
  const filled = Math.max(0, Math.min(BAR_CELLS, Math.round((pct / 100) * BAR_CELLS)))
  return '█'.repeat(filled) + '░'.repeat(BAR_CELLS - filled)
}

const hhmm = (iso: string): string => {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '--:--'
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getHours())}:${p(d.getMinutes())}`
}

// Reset moment: bare HH:MM only when it falls on today's date, else MM/DD HH:MM.
const resetLabel = (iso: string): string => {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '--:--'
  const now = new Date()
  const sameDay =
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate()
  if (sameDay) return hhmm(iso)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getMonth() + 1)}/${p(d.getDate())} ${hhmm(iso)}`
}

// A window without a percentage, or whose reset is the zero time (agy writes 1970 for a pool it
// has no figures for, with the pool shown as untouched), has nothing to draw: 0% would read as free.
const zeroReset = (w: any): boolean => new Date(String(w.resets_at)).getFullYear() < 2000
const hasReading = (w: any): boolean => typeof w.used_pct === 'number' && !zeroReset(w)

// agy's 3p pool also wrote its 5h window that way after the window had run out with no further
// call. Believed only in a fresh record beside a weekly window the snapshot calls available and
// that has a readable reset: with both zeroed agy may just have no figures.
const isIdle = (r: any, w: any): boolean =>
  r.pool_id === 'agy:3p' && r.freshness === 'fresh'
  && w.kind === 'five_hour' && w.used_pct === 0 && zeroReset(w)
  && r.windows.some((o: any) => o.kind === 'weekly' && o.limit_state === 'available'
    && new Date(String(o.resets_at)).getFullYear() >= 2000)

// How fast a window is being used, in percent per hour, and when it is used up at that pace.
// Measured over the readings of the last hour (5h window) or six (weekly, monthly), once they span a
// sixth of that. Percentages can be whole numbers, so a change under five points needs half of it.
// Until then the average since the window began, marked "~". The readings live in memory only.
const HOUR_MS = 3_600_000
const RESET_SHIFT_MS = 600_000
type Reading = { t: number; pct: number; reset: number }
const readings = new Map<string, Reading[]>()

const burnOf = (r: any, w: any, now: number): QuotaBurn | null => {
  const t = Date.parse(r.source_updated_at ?? r.observed_at)
  const reset = Date.parse(w.resets_at)
  if (r.freshness !== 'fresh' || w.limit_state === 'unknown' || !hasReading(w) || Number.isNaN(t) || Number.isNaN(reset)) return null
  const pct = Number(w.used_pct)
  const minutes = Number(w.duration_minutes)
  const back = (w.kind === 'five_hour' ? 1 : 6) * HOUR_MS
  const key = [r.source, r.pool_id, r.family, w.kind, minutes].join('|')
  const old = readings.get(key) ?? []
  const newest = old[old.length - 1]
  if (newest && t < newest.t) return null            // another writer's older cache: not the figure measured last
  // Another reset or a figure that fell is another window, and its readings say nothing about this one.
  // A provider may move either a little.
  const list = [
    ...(newest && newest.pct > pct + 1 ? [] : old)
      .filter(s => s.t >= t - back && Math.abs(s.reset - reset) <= RESET_SHIFT_MS),
    { t, pct, reset },
  ]
  readings.set(key, list)
  const first = list[0]!
  const span = t - first.t
  const measured = span >= back / 6 && (pct - first.pct >= 5 || span >= back / 2)
  const age = minutes > 0 ? t - (reset - minutes * 60_000) : 0      // 0: the length is not known
  if (!measured && age < back / 6) return null
  const perHour = measured ? (pct - first.pct) / (span / HOUR_MS) : pct / (age / HOUR_MS)
  const out = t + ((100 - pct) / perHour) * HOUR_MS
  if (!(perHour > 0) || out <= now) return null      // used up, or an old reading whose forecast has passed
  return { perHour, measured, outAt: out < reset ? new Date(out).toISOString() : '' }
}

const burnLabel = (b: QuotaBurn): string =>
  `${b.measured ? '' : '~'}${b.perHour < 0.1 ? '<0.1' : b.perHour.toFixed(1)}%/h · `
  + (b.outAt === '' ? 'lasts to reset' : `out ${resetLabel(b.outAt)}`)

// --refresh only starts a CLI whose cache is older than its TTL, so a 60 s poll
// wakes agy and cursor at most about every 5 minutes and opencode-go about every
// 15. opencode-go needs opencode 2 with dev-lead's go-usage plugin and
// "refresh": "tmux_spawn" in the host's quota-sources.json; the snapshot then
// starts `opencode --standalone`, whose plugin rewrites usage.json in about 5 s.
// A poll that never settles is replaced after this many skipped timer ticks.
const STALL_TICKS = 4

// One refresh at a time, like the agents and legs polls below: a run can take up
// to 150 s against a 60 s clock, and an older answer must not land over a newer one.
let quotaBusy = false
let quotaSkipped = 0
let quotaSeq = 0
// Resolves false when a run was already going and this call started none.
const refresh = async ($: EngineInterface, tick = false): Promise<boolean> => {
  if (quotaBusy && (!tick || ++quotaSkipped < STALL_TICKS)) return false
  quotaSkipped = 0
  const seq = ++quotaSeq
  quotaBusy = true
  try {
    const win = await isWindows($)
    const run = await $.process.run(snapshotArgv(win), { timeoutMs: 150_000, ...(await childInit($, win)) })
    if (run.exitCode !== 0) throw new Error(run.stderr.slice(0, 120) || `exit ${run.exitCode}`)
    const now = await $.clock.now()
    if (seq !== quotaSeq) return true                // overtaken: its figures are not kept either; nothing awaits from here
    const data = JSON.parse(run.stdout)
    const rows: QuotaRow[] = [...(data.records ?? [])]
      .sort((x: any, y: any) => rank(String(x.source)) - rank(String(y.source))
        || (x.source === y.source ? poolRank(x.pool_id) - poolRank(y.pool_id) : 0))
      .map((r: any) => ({
      source: String(r.source),
      family: r.family
        ? String(r.family)
        : (FAMILY_BY_POOL[String(r.pool_id)] ?? FAMILY_OVERRIDE[String(r.source)] ?? '?'),
      freshness: String(r.freshness),
      status: String(r.read_status ?? ''),
      problem: Array.isArray(r.problems) && r.problems.length ? String(r.problems[0]) : '',
      failed: String((Array.isArray(r.problems) ? r.problems : [])
        .find((p: unknown) => /^latest read attempt failed/.test(String(p))) ?? ''),
      // any of its problems, not the first: a failed refresh is listed before the missing cache
      noCache: r.read_status === 'missing'
        && Array.isArray(r.problems) && r.problems.some((p: unknown) => /cache file does not exist/.test(String(p))),
      windows: (r.windows ?? []).map((w: any) => ({
        kind: String(w.kind),
        usedPct: hasReading(w) ? Number(w.used_pct) : null,
        idle: isIdle(r, w),
        resetsAt: String(w.resets_at),
        // the snapshot could not vouch for the number (an ended or unreadable reset, a bad status)
        unsure: w.limit_state === 'unknown',
        burn: burnOf(r, w, now),
      })),
    }))
    if (seq !== quotaSeq) return true
    await update($, view, () => ({ rows, at: hhmm(data.generated_at), error: '' }))
  } catch (err) {
    if (seq !== quotaSeq) return true
    const msg = err instanceof Error ? err.message : String(err)
    await update($, view, old => ({ ...old, error: msg.slice(0, 120) }))
  } finally {
    if (seq === quotaSeq) quotaBusy = false
  }
  return true
}

// ListAgents prints "This session is NAME [ref] — …" and one
// "  NAME [ref]  ·  kind  ·  status" line per peer.
// One poll of each kind at a time: a slow run must not overlap the next tick
// or land its older answer after a newer one.
// Takeover counts skipped ticks, not wall time, so a clock set back cannot stall it.
let agentsBusy = false
let agentsSkipped = 0
let agentsSeq = 0
let legsOnWindows = false
let legsTicks = 0
let legsBusy = false
let legsSkipped = 0
let legsSeq = 0

const pollAgents = async ($: EngineInterface, tick = false) => {
  // A ListAgents call that never settles must not block polling for good:
  // after four skipped ticks a fresh poll starts, and only the newest may write.
  // Only timer ticks count toward a takeover, so repeated /quota cannot starve a live poll.
  if (agentsBusy && (!tick || ++agentsSkipped < STALL_TICKS)) return
  agentsSkipped = 0
  const seq = ++agentsSeq
  agentsBusy = true
  try {
    const text = (await $.tool.call({ tool: 'ListAgents' })).text ?? ''
    const self = /This session is (.+?) \[/.exec(text)?.[1] ?? ''
    const rows: AgentRow[] = []
    for (const line of text.split('\n')) {
      const m = /^\s+(.+?) \[[0-9a-f]+\]\s+·\s+(.+?)\s+·\s+(\S.*?)\s*$/.exec(line)
      if (m) rows.push({ name: m[1] ?? "", kind: m[2] ?? "", status: m[3] ?? "" })
    }
    if (seq !== agentsSeq) return
    await update($, agents, () => ({ self, rows, at: hhmm(new Date().toISOString()) || '', error: '' }))
  } catch (err) {
    if (seq !== agentsSeq) return
    const msg = err instanceof Error ? err.message : String(err)
    await update($, agents, old => ({ ...old, error: msg.slice(0, 120) }))
  } finally {
    if (seq === agentsSeq) agentsBusy = false
  }
}

// scripts/legs.py scans this user's processes for dev-lead legs and prints only
// adapter, role, model, effort, age and the working directory's name.
const pollLegs = async ($: EngineInterface, tick = false) => {
  // Same takeover as the agents poll: a run that never settles is replaced after four skipped ticks.
  if (legsBusy && (!tick || ++legsSkipped < STALL_TICKS)) return
  legsSkipped = 0
  const seq = ++legsSeq
  legsBusy = true
  try {
    const script = `${$.plugin.root}/scripts/legs.py`
    const win = await isWindows($)
    const argv = win ? ['py', '-3', script] : ['/bin/sh', '-c', 'exec python3 "$0"', script]
    const run = await $.process.run(argv, {
      timeoutMs: win ? LEGS_TIMEOUT_MS_WINDOWS : 30_000,
      ...(await childInit($, win)),
    })
    if (run.exitCode !== 0) throw new Error(run.stderr.slice(0, 120) || `exit ${run.exitCode}`)
    const rows: LegRow[] = (JSON.parse(run.stdout).legs ?? []).map((r: any) => ({
      adapter: String(r.adapter),
      role: String(r.role ?? ''),
      model: String(r.model ?? ''),
      effort: String(r.effort ?? ''),
      secs: Number(r.secs) || 0,
      dir: String(r.dir ?? ''),
    }))
    if (seq !== legsSeq) return
    await update($, legs, () => ({ rows, error: '' }))
  } catch (err) {
    if (seq !== legsSeq) return
    const msg = err instanceof Error ? err.message : String(err)
    // The runtime's own abort text names the command, not the step: say it was the launch.
    const shown = /aborted: still running/.test(msg) ? "legs.py did not return before the pane's limit (py launcher)" : msg
    await update($, legs, old => ({ ...old, error: shown.slice(0, 120) }))
  } finally {
    if (seq === legsSeq) legsBusy = false
  }
}

const age = (secs: number): string =>
  secs < 60 ? `${secs}s` : secs < 3600 ? `${Math.floor(secs / 60)}m` : `${Math.floor(secs / 3600)}h${String(Math.floor((secs % 3600) / 60)).padStart(2, '0')}`

const NAME_W = 18
const clip = (s: string): string => (s.length > NAME_W ? s.slice(0, NAME_W - 1) + '…' : s.padEnd(NAME_W))

// The status shares the name's row; a long one (requires_action) wrapped onto a
// line of its own in a narrow pane. Known long words get a short label, any
// other is cut to STATUS_W columns.
const STATUS_W = 9
const STATUS_LABEL: Record<string, string> = { requires_action: 'action', waiting_for_permission: 'waiting' }
const shortStatus = (w: string): string => {
  const s = STATUS_LABEL[w] ?? w
  return s.length > STATUS_W ? s.slice(0, STATUS_W - 1) + '…' : s
}

// userConfig: quota_alert_pct (0 = no mark; a threshold is the user's own rule, never dev-lead's)
// and show_agents (false skips the ListAgents poll and its section).
type Options = { quota_alert_pct?: number; show_agents?: boolean }

export const register: Register = (on, options) => {
  const opts = (options ?? {}) as Options
  const raw = Number(opts.quota_alert_pct ?? 0)
  const alertPct = Number.isFinite(raw) && raw > 0 && raw <= 100 ? raw : 0
  const showAgents = opts.show_agents !== false
  on('session.start', async ($, e, next) => {
    // Another plugin may own /quota already (seen: the old quota-panel mod still
    // loaded beside this one). Losing the command must not lose the pane and its polls.
    try {
      await $.command.register({
        name: 'quota',
        description: 'Open the quota pane and refresh it now',
      })
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err)
      // Not awaited: a failing write here must not skip the rest of the hook either.
      void update($, view, old => ({ ...old, error: `/quota not registered: ${msg}`.slice(0, 120) })).catch(() => {})
    }
    void $.ui.open({ id: PANE, title: 'Quota' })
    void refresh($)
    $.clock.every(EVERY_MS, () => { void refresh($, true) })
    if (showAgents) {
      void pollAgents($)
      $.clock.every(AGENTS_EVERY_MS, () => pollAgents($, true))
    }
    void pollLegs($)
    // The legs clock is registered now at 15 s; once the platform lookup says
    // Windows, three ticks in four are skipped. A lookup that fails or never
    // answers leaves the 15 s scan, and never holds up session.start.
    void isWindows($).then(win => { legsOnWindows = win }, () => {})
    $.clock.every(AGENTS_EVERY_MS, () => {
      if (legsOnWindows && ++legsTicks % (LEGS_EVERY_MS_WINDOWS / AGENTS_EVERY_MS) !== 0) return
      return pollLegs($, true)
    })

    return next(e)
  })

  on('command.run', { command: 'quota' }, async $ => {
    await $.ui.open({ id: PANE, title: 'Quota' })
    const [started] = await Promise.all([refresh($), ...(showAgents ? [pollAgents($)] : []), pollLegs($)])

    return {
      text: started
        ? 'Quota pane refreshed.'
        : 'A quota refresh was already running; the pane updates when it finishes.',
    }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text } = $.ui.resolve(e)
    const v = await read($, view)
    const a = await read($, agents)
    const l = await read($, legs)

    return (
      <Box flexDirection="column">
        <Text dimColor>
          {v.at ? `snapshot ${v.at}` : 'no data'}
          {alertPct > 0 ? ` · alert ${alertPct}%` : ''}
        </Text>
        {v.error !== '' && <Text color="red">{v.error}</Text>}
        {v.rows.map(r => {
          const stale = r.freshness !== 'fresh'
          // "no cache at all" is a setup problem, not old data: say so, and how to fix it
          // (a missing codex binary is also 'missing', and setup cannot fix that: it shows its own problem)
          const missing = r.noCache
          // a failed read is said first: under a reading that is still fresh too, and before any other problem of an old one
          const hint = missing ? 'no cache on this host: run /dev-lead:quota-setup' : r.failed || (stale ? r.problem : '')
          return (
            <Box flexDirection="column" marginTop={1}>
              <Text bold dimColor={stale}>
                {r.source} <Text dimColor>({r.family}){missing ? ' NO DATA' : stale ? ' STALE' : ''}</Text>
              </Text>
              {hint !== '' && <Text dimColor>{hint.length > 60 ? hint.slice(0, 59) + '…' : hint}</Text>}
              {r.windows.map(w => w.usedPct === null ? (
                <Text dimColor>
                  {(LABEL[w.kind] ?? w.kind).padEnd(3)}{w.idle ? 'idle' : 'no reading'}
                </Text>
              ) : (
                <Box flexDirection="column">
                  <Text
                    dimColor={stale || w.unsure}
                    color={!stale && !w.unsure && alertPct > 0 && w.usedPct >= alertPct ? 'red' : undefined}
                  >
                    {(LABEL[w.kind] ?? w.kind).padEnd(3)}
                    {bar(w.usedPct)} {String(Math.round(w.usedPct)).padStart(3)}%
                    <Text dimColor> ↻ {resetLabel(w.resetsAt)}{w.unsure ? ' ?' : ''}</Text>
                  </Text>
                  {w.burn !== null && <Text dimColor>{'   '}{burnLabel(w.burn)}</Text>}
                </Box>
              ))}
            </Box>
          )
        })}
        {showAgents && <Box flexDirection="column" marginTop={1}>
          <Text bold>
            agents <Text dimColor>{a.at ? `· ${a.at}` : ''}</Text>
          </Text>
          {a.error !== '' && <Text color="red">{a.error}</Text>}
          {a.self !== '' && (
            <Text>
              <Text color="#FF8C00">◆</Text> {clip(a.self)}<Text dimColor> self</Text>
            </Text>
          )}
          {a.rows.map(r => {
            // A local session reads "busy · started 6m ago"; keep the first word, shorten the rest.
            const [word = '', ...rest] = r.status.split(/\s+·\s+/)
            const age = /(\d+[smhd])/.exec(rest.join(' '))?.[1] ?? ''
            const active = word === 'running' || word === 'busy'
            const idle = word === 'idle'
            const local = r.kind !== 'Remote Control' && r.kind !== 'cloud'
            // Same-machine sessions are background work: a yellow diamond, never the remote green.
            const glyph = local ? '◆' : active ? '●' : idle ? '○' : '◌'
            const tint = local ? 'yellow' : active ? 'green' : idle ? undefined : 'yellow'
            // The status word: a session waiting on you is bold yellow, running green,
            // idle dim, anything else plain yellow.
            const asks = word === 'requires_action' || word === 'waiting_for_permission'
            const statusTint = asks ? 'yellow' : active ? 'green' : idle ? undefined : 'yellow'
            return (
              <Text dimColor={idle}>
                <Text color={tint}>{glyph}</Text>{' '}
                {clip(r.name)}
                <Text color={statusTint} bold={asks} dimColor={idle}>
                  {' '}
                  {shortStatus(word)}
                </Text>
                <Text dimColor>
                  {age !== '' ? ` ${age}` : ''}
                  {r.kind === 'cloud' ? ' ☁' : ''}
                </Text>
              </Text>
            )
          })}
        </Box>}
        <Box flexDirection="column" marginTop={1}>
          <Text bold>dev-lead legs</Text>
          {l.error !== '' && <Text color={l.error === 'scanning…' ? undefined : 'red'} dimColor={l.error === 'scanning…'}>{l.error}</Text>}
          {l.error === '' && l.rows.length === 0 && <Text dimColor>none running</Text>}
          {l.rows.map(r => (
            <Box flexDirection="column">
              <Text>
                <Text color="magenta">▸</Text> {r.adapter}
                {r.role !== '' ? <Text dimColor> {r.role}</Text> : null}
                <Text dimColor> · {age(r.secs)}</Text>
              </Text>
              {r.model !== '' && (
                <Text dimColor>
                  {'  '}
                  {r.model}
                  {r.effort !== '' ? ` #${r.effort}` : ''}
                </Text>
              )}
              {r.dir !== '' && <Text dimColor>{'  '}{r.dir}</Text>}
            </Box>
          ))}
        </Box>
      </Box>
    )
  })
}
