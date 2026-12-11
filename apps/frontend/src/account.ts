/** Plain helpers for the account panels (kept apart from the components so fast refresh works). */
import type { Me } from "./types"

const REF_KEY = "lf.ref"

/** The friend's code from an invite link (?ref=...), remembered until this browser signs up. */
export function rememberInvite() {
  try {
    const code = new URLSearchParams(location.search).get("ref")?.trim().toLowerCase() ?? ""
    if (/^[a-f0-9]{10}$/.test(code)) localStorage.setItem(REF_KEY, code)
  } catch {
    /* storage blocked: the invite just doesn't count */
  }
}

export function inviteCode(): string {
  try {
    return localStorage.getItem(REF_KEY) ?? ""
  } catch {
    return ""
  }
}

/** "3 of 3 free reports left today", plus any extra credits. */
export function creditsLine(me: Me): string {
  const c = me.credits
  if (!c) return ""
  const when = c.period === "day" ? "today" : "this month"
  const free = `${c.free} of ${c.free_total} free ${c.free_total === 1 ? "report" : "reports"} left ${when}`
  return c.extra > 0 ? `${free}, plus ${c.extra} extra` : free
}
