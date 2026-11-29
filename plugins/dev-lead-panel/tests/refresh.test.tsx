import { expect, mock, test } from 'claude-code/testing'

const PANE = {
  plugin: 'dev-lead-panel',
  component: 'Pane',
  requestId: 'dev-lead-panel',
  props: {
    title: 'Quota',
    isFocused: false,
    bodyColumns: 40,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 60 },
    view: {},
  },
} as const

const snapshot = (at: string, used: number, five?: number) =>
  JSON.stringify({
    generated_at: at,
    records: [
      {
        source: 'codex',
        family: 'GPT',
        freshness: 'fresh',
        windows: [
          ...(five === undefined ? [] : [{ kind: 'five_hour', used_pct: five, resets_at: '2030-01-01T00:00:00Z' }]),
          { kind: 'weekly', used_pct: used, resets_at: '2030-01-01T00:00:00Z' },
        ],
      },
    ],
  })

const ok = (stdout: string) => ({ value: { exitCode: 0, stdout, stderr: '' } })

// The engine beneath the plugin: session, pane, ListAgents, environment, and
// process.run answered per script. `quota` decides each quota-snapshot call.
const world = (
  on: any,
  quota: (n: number) => Promise<unknown> | unknown,
  agentsText = 'This session is me [abc123] — x\n',
  quotaTaken = false,
) => {
  const clock = mock.clock(on)
  mock.env(on, { HOME: '/home/t', PATH: '/usr/bin' })
  let calls = 0
  let listAgents = 0
  let opened = 0
  on('command.register', () => {
    if (quotaTaken) throw new Error('"/quota" refused: the plugin quota-panel registered it already')
    return { value: { command: 'quota' } }
  })
  on('ui.open', () => {
    opened++
    return { value: { isPlaced: true } }
  })
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  on('tool.call', (_: unknown, e: any) => {
    if (e.tool === 'ListAgents') listAgents++
    return { result: {}, text: agentsText }
  })
  on('process.run', (_: unknown, e: any) => {
    const argv = e.argv.join(' ')
    if (argv.includes('quota-snapshot.py')) return quota(++calls)
    return ok(JSON.stringify({ legs: [] }))
  })
  return { clock, quotaCalls: () => calls, listAgents: () => listAgents, opened: () => opened }
}

test('a slow older quota refresh never overwrites a newer one', async ($, on) => {
  // Run 1 answers 11% after 100 s (inside its 150 s timeout); any later run answers 77% at once.
  const w = world(on, async n => {
    if (n === 1) {
      await w.clock.sleep(100_000)
      return ok(snapshot('2030-01-01T00:01:00Z', 11))
    }
    return ok(snapshot('2030-01-01T00:02:00Z', 77))
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  // At 110 s run 1 has landed and no later tick has come since the 60 s one.
  await w.clock.advance(110_000)

  // Whatever is shown must come from the run that started last.
  const want = w.quotaCalls() === 1 ? /11%/ : /77%/
  const stale = w.quotaCalls() === 1 ? /77%/ : /11%/
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: want })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: stale })).toBeUndefined()
  await ui.unmount()
})

test('quota refreshes do not pile up while one is still running', async ($, on) => {
  const w = world(on, async n => {
    if (n === 1) await w.clock.sleep(130_000)
    return ok(snapshot('2030-01-01T00:01:00Z', 5))
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  // Ticks at 60 s and 120 s fall inside run 1 and are skipped.
  await w.clock.advance(125_000)
  expect(w.quotaCalls()).toBe(1)
})

test('a fresh window at or above the alert is red, below it is not', { options: { quota_alert_pct: 90 } }, async ($, on) => {
  const w = world(on, () => ok(snapshot('2030-01-01T00:01:00Z', 95, 50)))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const high = await ui.find({ type: 'Text', text: /95%/ })
  const low = await ui.find({ type: 'Text', text: /50%/ })
  expect(high).toBeDefined()
  expect(low).toBeDefined()
  expect(high?.props.color).toBe('red')
  expect(low?.props.color).toBeUndefined()
  await ui.unmount()
})

test('no alert set: a 95% window is not red', async ($, on) => {
  const w = world(on, () => ok(snapshot('2030-01-01T00:01:00Z', 95)))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const row = await ui.find({ type: 'Text', text: /95%/ })
  expect(row).toBeDefined()
  expect(row?.props.color).toBeUndefined()
  await ui.unmount()
})

test('show_agents false never calls ListAgents (start, clock, /quota)', { options: { show_agents: false } }, async ($, on) => {
  const w = world(on, () => ok(snapshot('2030-01-01T00:01:00Z', 5)))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.advance(61_000)
  await $.command.run({ command: 'quota', args: '' } as any)
  expect(w.listAgents()).toBe(0)
})

test('show_agents default polls ListAgents', async ($, on) => {
  const w = world(on, () => ok(snapshot('2030-01-01T00:01:00Z', 5)))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const atStart = w.listAgents()
  expect(atStart).toBeGreaterThan(0)
  // The 15 s clock keeps polling after the first call.
  await w.clock.advance(31_000)
  expect(w.listAgents()).toBeGreaterThan(atStart)
})

test('/quota during a running refresh starts no second run and says so', async ($, on) => {
  const w = world(on, async n => {
    if (n === 1) await w.clock.sleep(100_000)
    return ok(snapshot('2030-01-01T00:01:00Z', 5))
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const res: any = await $.command.run({ command: 'quota', args: '' } as any)
  expect(w.quotaCalls()).toBe(1)
  expect(String(res?.text)).toMatch(/already running/)
})

test('a long session status stays on the name row', async ($, on) => {
  const text =
    'This session is me [abc123] — x\n' +
    '  Tech-Chef [0a79fa]  ·  Remote Control  ·  requires_action\n' +
    '  Some-Very-Long-Session-Name [0b79fa]  ·  Remote Control  ·  waiting_for_permission\n'
  const w = world(on, () => ok(snapshot('2030-01-01T00:01:00Z', 5)), text)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const all = await ui.findAll({ type: 'Text' })
  const rows = all.filter(t => /Tech-Chef|Some-Very/.test(t.text))
  expect(rows).toHaveLength(2)
  for (const r of rows) {
    // glyph + space + 18-column name + space + status: the status part is at most 9 columns.
    expect(r.text.length).toBeLessThanOrEqual(2 + 18 + 1 + 9)
  }
  expect(rows[0]?.text).toMatch(/action/)
  await ui.unmount()
})

test('status words are coloured by what they ask of you', async ($, on) => {
  const text =
    'This session is me [abc123] — x\n' +
    '  Runner [0a0001]  ·  Remote Control  ·  running\n' +
    '  Sleeper [0a0002]  ·  Remote Control  ·  idle\n' +
    '  Asker [0a0003]  ·  Remote Control  ·  requires_action\n' +
    '  Odd [0a0004]  ·  Remote Control  ·  stopping\n'
  const w = world(on, () => ok(snapshot('2030-01-01T00:01:00Z', 5)), text)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const word = async (re: RegExp) => {
    const t = await ui.find({ type: 'Text', text: re })
    expect(t).toBeDefined()
    return t?.props ?? {}
  }
  const running = await word(/^ running$/)
  expect(running.color).toBe('green')
  const idle = await word(/^ idle$/)
  expect(idle.color).toBeUndefined()
  expect(idle.dimColor).toBe(true)
  const action = await word(/^ action$/)
  expect(action.color).toBe('yellow')
  expect(action.bold).toBe(true)
  const odd = await word(/^ stopping$/)
  expect(odd.color).toBe('yellow')
  expect(odd.bold).toBeFalsy()
  await ui.unmount()
})

test('the pane still opens and polls when /quota is already taken', async ($, on) => {
  // Another plugin (the old quota-panel mod) owns /quota: registering it throws.
  const w = world(on, () => ok(snapshot('2030-01-01T00:01:00Z', 42)), undefined, true)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  expect(w.opened()).toBeGreaterThan(0)
  expect(w.quotaCalls()).toBe(1)
  expect(w.listAgents()).toBeGreaterThan(0)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /42%/ })).toBeDefined()
  await ui.unmount()
})

test('a source with no cache says NO DATA and how to set it up; an old one says STALE and why', async ($, on) => {
  const rec = (source: string, freshness: string, read_status: string, problems: string[]) =>
    ({ source, family: 'X', freshness, read_status, problems, windows: [] })
  const w = world(on, () => ok(JSON.stringify({
    generated_at: '2030-01-01T00:01:00Z',
    records: [
      // a failed refresh is listed first, the missing cache after it: still NO DATA
      rec('claude', 'unknown', 'missing', ['claude refresh failed: quota-fetch.py did not rewrite the cache within 0.5 s',
                                           'cache file does not exist']),
      rec('cursor', 'stale', 'ok', ['cursor refresh failed: quota-fetch.py did not rewrite the cache within 30 s']),
    ],
  })))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /NO DATA/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /run \/dev-lead:quota-setup/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /STALE/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /cursor refresh failed/ })).toBeDefined()
  // a missing cache is not also called STALE
  const claudeHead = await ui.find({ type: 'Text', text: /claude/ })
  expect(JSON.stringify(claudeHead?.props ?? {})).not.toMatch(/STALE/)
  await ui.unmount()
})

test('a missing codex binary shows its own problem, not the quota-setup hint', async ($, on) => {
  const w = world(on, () => ok(JSON.stringify({
    generated_at: '2030-01-01T00:01:00Z',
    records: [{ source: 'codex', family: 'GPT', freshness: 'unknown', read_status: 'missing',
                problems: ['codex binary not found'], windows: [] }],
  })))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /codex binary not found/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /quota-setup/ })).toBeUndefined()
  await ui.unmount()
})

// A session's directory can be removed under it (a worktree torn down): a child started there
// fails with ENOENT naming the program. So every poll, the first as much as a timed one, starts
// its child in the home directory.
const initsSeen = async ($: any, on: any, env: Record<string, string>) => {
  const clock = mock.clock(on)
  mock.env(on, env)
  const calls = { quota: 0, legs: 0 }
  // the distinct (cwd, PATH) pairs each kind of poll was started with, over all its calls
  const seen = { quota: new Set<string>(), legs: new Set<string>() }
  on('command.register', () => ({ value: { command: 'quota' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  on('tool.call', () => ({ result: {}, text: 'This session is me [abc123] — x\n' }))
  on('process.run', (_: unknown, e: any) => {
    const kind = e.argv.join(' ').includes('quota-snapshot.py') ? 'quota' : 'legs'
    const init = e.init ?? {}
    calls[kind]++
    seen[kind].add(JSON.stringify([
      'cwd' in init ? init.cwd : 'no cwd',
      'env' in init ? init.env.PATH : 'no env',
    ]))
    return ok(kind === 'quota' ? snapshot('2030-01-01T00:01:00Z', 5) : JSON.stringify({ legs: [] }))
  })
  await $.session.start({ cwd: '/gone', surface: 'terminal', isInteractive: true })
  await clock.advance(61_000)
  // the first poll and at least one timed one
  expect(calls.quota >= 2 && calls.legs >= 2).toBe(true)
  return { quota: [...seen.quota].map(x => JSON.parse(x)), legs: [...seen.legs].map(x => JSON.parse(x)) }
}

const both = (pair: [string, string]) => ({ quota: [pair], legs: [pair] })

test('on macOS and Linux every poll runs in HOME with the widened PATH', async ($, on) => {
  const seen = await initsSeen($, on, { HOME: '/home/t', PATH: '/usr/bin' })
  const path = '/usr/bin:/home/t/.pyenv/shims:/home/t/.local/bin:/opt/homebrew/bin:/usr/local/bin:/bin'
  expect(seen).toEqual(both(['/home/t', path]))
})

test('on Windows every poll runs in USERPROFILE and sets no env', async ($, on) => {
  const seen = await initsSeen($, on, { OS: 'Windows_NT', USERPROFILE: 'C:\\Users\\t' })
  expect(seen).toEqual(both(['C:\\Users\\t', 'no env']))
})

test('with no home variable the polls set no cwd', async ($, on) => {
  const seen = await initsSeen($, on, { PATH: '/usr/bin' })
  expect(seen).toEqual(both(['no cwd', '/usr/bin:/opt/homebrew/bin:/usr/local/bin:/bin']))
})

const agyPools = () => {
  const window = (kind: string, used: number | null, resets: string | null) => ({ kind, used_pct: used, resets_at: resets })
  return JSON.stringify({
    generated_at: '2030-01-01T00:01:00Z',
    records: [
      {
        source: 'agy', pool_id: 'agy:gemini', family: 'Gemini', freshness: 'fresh',
        windows: [window('five_hour', 11, '2030-01-01T00:00:00Z'), window('weekly', 12, '2030-01-07T00:00:00Z')],
      },
      {
        source: 'agy', pool_id: 'agy:3p', family: null, freshness: 'fresh',
        windows: [window('five_hour', 33, '2030-01-01T00:00:00Z'), window('weekly', 44, '2030-01-07T00:00:00Z')],
      },
    ],
  })
}

test('agy shows its two pools as two blocks, Gemini first and then Claude, each with its own windows', async ($, on) => {
  // the records arrive second pool first: the order on screen is the pane's, not the snapshot's
  const doc = JSON.parse(agyPools())
  doc.records.reverse()
  const w = world(on, () => ok(JSON.stringify(doc)))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const drawn = (await ui.findAll({ type: 'Text', text: /\S/ })).map((t: any) => String(t.text))
  const at = (pattern: RegExp) => drawn.findIndex((text: string) => pattern.test(text))
  const order = [/^agy \(Gemini\)/, /^5h .* 11%/, /^wk .* 12%/, /^agy \(Claude\)/, /^5h .* 33%/, /^wk .* 44%/].map(at)
  expect(order.every((i: number) => i >= 0)).toBe(true)
  expect(JSON.stringify([...order].sort((x, y) => x - y))).toBe(JSON.stringify(order))
  await ui.unmount()
})

test('pool order applies within one source only, and an unlisted pool goes after the listed ones', async ($, on) => {
  const rec = (source: string, pool_id: string | undefined, used: number) => ({
    source, pool_id, family: source, freshness: 'fresh',
    windows: [{ kind: 'weekly', used_pct: used, resets_at: '2030-01-07T00:00:00Z' }],
  })
  const w = world(on, () => ok(JSON.stringify({
    generated_at: '2030-01-01T00:01:00Z',
    records: [rec('agy', undefined, 51), rec('agy', 'agy:gemini', 52),
              rec('vendor-a', 'agy:3p', 61), rec('vendor-b', 'agy:gemini', 62)],
  })))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const drawn = (await ui.findAll({ type: 'Text', text: /\S/ })).map((t: any) => String(t.text))
  const order = [/^wk .* 52%/, /^wk .* 51%/, /^wk .* 61%/, /^wk .* 62%/].map(p => drawn.findIndex((t: string) => p.test(t)))
  expect(order.every((i: number) => i >= 0)).toBe(true)
  expect(JSON.stringify([...order].sort((x, y) => x - y))).toBe(JSON.stringify(order))
  await ui.unmount()
})

test('a window the snapshot calls unknown is marked and never red', { options: { quota_alert_pct: 50 } }, async ($, on) => {
  const doc = JSON.parse(agyPools())
  doc.records = [doc.records[1]]
  doc.records[0].windows[0] = { kind: 'five_hour', used_pct: 77, resets_at: '2029-01-01T00:00:00Z', limit_state: 'unknown' }
  doc.records[0].windows[1] = { kind: 'weekly', used_pct: 88, resets_at: '2030-01-07T00:00:00Z', limit_state: 'available' }
  const w = world(on, () => ok(JSON.stringify(doc)))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const unsure = await ui.find({ type: 'Text', text: /^5h .* 77%.*\?/ })
  const sure = await ui.find({ type: 'Text', text: /^wk .* 88%/ })
  expect(unsure).toBeDefined()
  expect((unsure as any).props.color).toBeUndefined()
  expect((unsure as any).props.dimColor).toBe(true)
  expect((sure as any).props.color).toBe('red')
  expect(String((sure as any).text)).not.toMatch(/\?/)
  await ui.unmount()
})

test('a window with no percent or a 1970 reset says no reading, never 0% free', { options: { quota_alert_pct: 90 } }, async ($, on) => {
  const w = world(on, () => ok(JSON.stringify({
    generated_at: '2030-01-01T00:01:00Z',
    records: [{
      source: 'agy', pool_id: 'agy:3p', family: null, freshness: 'fresh',
      windows: [
        { kind: 'five_hour', used_pct: 0, resets_at: '1970-01-01T00:00:00Z' },
        { kind: 'weekly', used_pct: null, resets_at: null },
      ],
    }],
  })))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const none = await ui.find({ type: 'Text', text: /^5h\s+no reading/ })
  expect(none).toBeDefined()
  expect((none as any).props.color).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /wk\s+no reading/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /░\s+0%/ })).toBeUndefined()   // no empty bar reading 0%
  expect(await ui.find({ type: 'Text', text: /01\/01 / })).toBeUndefined()
  await ui.unmount()
})

test('an agy 5h window at zero use with a 1970 reset reads idle only in a fresh 3p pool beside a real weekly', async ($, on) => {
  const zero = (used: number) => ({ kind: 'five_hour', used_pct: used, resets_at: '1970-01-01T00:00:00Z', limit_state: 'unknown' })
  const week = (resets: string | null, limit_state: string) => ({ kind: 'weekly', used_pct: 2, resets_at: resets, limit_state })
  const live = week('2030-01-07T00:00:00Z', 'available')
  const rec = (pool_id: string, freshness: string, ...windows: object[]) =>
    ({ source: 'agy', pool_id, family: pool_id, freshness, windows })
  const w = world(on, () => ok(JSON.stringify({
    generated_at: '2030-01-01T00:01:00Z',
    records: [
      rec('agy:3p', 'fresh', zero(0), live),
      // each of these stays "no reading"
      rec('agy:3p', 'stale', zero(0), live),
      rec('agy:3p', 'fresh', zero(0), week('1970-01-01T00:00:00Z', 'unknown')),
      rec('agy:3p', 'fresh', zero(0), week('2029-01-01T00:00:00Z', 'unknown')),
      rec('agy:3p', 'fresh', zero(0), week(null, 'available')),
      rec('agy:3p', 'fresh', zero(40), live),
      rec('agy:3p', 'fresh', zero(0), week('2030-01-07T00:00:00Z', 'exhausted')),
      rec('agy:3p', 'fresh', zero(0), { ...live, kind: 'monthly' }),
      rec('agy:gemini', 'fresh', zero(0), live),   // drawn first: pool order
    ],
  })))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const drawn = (await ui.findAll({ type: 'Text', text: /^5h/ })).map((t: any) => String(t.text).trim())
  const no = '5h no reading'
  // in screen order, so a label on the wrong row fails
  expect(JSON.stringify(drawn)).toBe(JSON.stringify([no, '5h idle', no, no, no, no, no, no, no]))
  expect(await ui.find({ type: 'Text', text: /░\s+0%/ })).toBeUndefined()
  await ui.unmount()
})

test('only the five hour window can read idle', async ($, on) => {
  const w = world(on, () => ok(JSON.stringify({
    generated_at: '2030-01-01T00:01:00Z',
    records: [{
      source: 'agy', pool_id: 'agy:3p', family: null, freshness: 'fresh',
      windows: [
        { kind: 'weekly', used_pct: 3, resets_at: '2030-01-07T00:00:00Z', limit_state: 'available' },
        { kind: 'monthly', used_pct: 0, resets_at: '1970-01-01T00:00:00Z', limit_state: 'unknown' },
      ],
    }],
  })))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await w.clock.settle()
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /no reading/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /idle/ })).toBeUndefined()
  await ui.unmount()
})
