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

const APP_KEY = "lf.android-app"

/**
 * Note when the page is running inside the Android app (apps/android). The app opens
 * /?app=android, and Chrome reports an android-app:// referrer on its first load. The mark is kept
 * in sessionStorage: the app's tab has its own, so the same student's ordinary Chrome tabs aren't
 * affected. The ?app= marker is then taken out of the address so shared links stay clean.
 */
export function rememberAppLaunch() {
  try {
    const params = new URLSearchParams(location.search)
    const fromApp = params.get("app") === "android" || document.referrer.startsWith("android-app://")
    if (fromApp) sessionStorage.setItem(APP_KEY, "1")
    if (params.has("app")) {
      params.delete("app")
      const query = params.toString()
      history.replaceState(history.state, "", location.pathname + (query ? `?${query}` : "") + location.hash)
    }
  } catch {
    /* storage blocked: treated as the website */
  }
}

/** Inside the Android app, where Google Play's rules apply: no outside payments for report packs. */
export function inAndroidApp(): boolean {
  try {
    return sessionStorage.getItem(APP_KEY) === "1"
  } catch {
    return false
  }
}
