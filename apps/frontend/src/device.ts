import { inAndroidApp } from "./account"

export type Platform = "android" | "ios" | "other"

/** Where the website's "Download the app" button sends Android phones (the server redirects it). */
export const ANDROID_APP_URL = "/download/android"

/** Which phone this is, for the "Download the app" button. iPadOS reports itself as a Mac. */
export function devicePlatform(): Platform {
  const ua = navigator.userAgent
  if (/android/i.test(ua)) return "android"
  if (/iPhone|iPad|iPod/i.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return "ios"
  return "other"
}

/** Already the app: the Android app, or the site added to a home screen. */
export function runningAsApp(): boolean {
  try {
    return inAndroidApp() || matchMedia("(display-mode: standalone)").matches ||
      (navigator as Navigator & { standalone?: boolean }).standalone === true
  } catch {
    return false
  }
}
