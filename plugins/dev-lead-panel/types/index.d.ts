/** usedPct null: nothing to draw. idle: agy's 3p 5h window, taken to be not running */
export type QuotaWindow = {
  kind: string
  usedPct: number | null
  idle: boolean
  resetsAt: string
  unsure: boolean
  /** null: no pace to show */
  burn: QuotaBurn | null
}
/** percent per hour; measured: from readings of this session, else the window's average. outAt '' : lasts to the reset */
export type QuotaBurn = { perHour: number; measured: boolean; outAt: string }
export type QuotaRow = {
  source: string
  family: string
  freshness: string
  /** quota-snapshot's read_status: 'ok', 'missing' (no cache file at all), or why it could not be read */
  status: string
  /** the record's first problem, shown under a row that is not fresh */
  problem: string
  /** the read after the last good one failed; '' when it did not */
  failed: string
  /** a cache source with no cache file at all (setup can fix it; a missing codex binary is not this) */
  noCache: boolean
  windows: QuotaWindow[]
}
export type QuotaView = { rows: QuotaRow[]; at: string; error: string }
export type AgentRow = { name: string; kind: string; status: string }
export type LegRow = { adapter: string; role: string; model: string; effort: string; secs: number; dir: string }
export type LegsView = { rows: LegRow[]; error: string }
export type AgentsView = { self: string; rows: AgentRow[]; at: string; error: string }

declare module 'claude-code' {
  interface PluginState {
    'dev-lead-panel': { view: Shaped<QuotaView>; agents: Shaped<AgentsView>; legs: Shaped<LegsView> }
  }
}
