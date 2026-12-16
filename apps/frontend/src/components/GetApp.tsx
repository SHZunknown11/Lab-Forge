import { useRef, useState } from "react"
import { ANDROID_APP_URL, devicePlatform, runningAsApp, type Platform } from "../device"

function AndroidSteps({ started }: { started: boolean }) {
  return (
    <>
      {started && <p>Your download has started: <b>labforge-android.apk</b>.</p>}
      <ol>
        <li>Open the file from the notification or your Downloads.</li>
        <li>If Android asks, allow installing apps from this browser.</li>
        <li>Tap <b>Install</b>, then <b>Open</b>.</li>
      </ol>
      <p>
        <a className="btn btn--secondary" href={ANDROID_APP_URL}>
          {started ? "Download again" : "Download for Android"}
        </a>
      </p>
    </>
  )
}

function IosSteps() {
  return (
    <ol>
      <li>Open this page in <b>Safari</b>.</li>
      <li>Tap the <b>Share</b> button (the square with an arrow).</li>
      <li>Choose <b>Add to Home Screen</b>, then <b>Add</b>.</li>
    </ol>
  )
}

const TITLES: Record<Platform, string> = {
  android: "Install LabForge on your phone",
  ios: "Add LabForge to your Home Screen",
  other: "Get LabForge on your phone",
}

/**
 * "Download the app". Android phones get the app file straight away (plus how to install it);
 * iPhones and iPads get the Add to Home Screen steps, as iOS only installs apps from the App
 * Store; computers see both. Hidden where LabForge already runs as an app.
 */
export function GetApp() {
  const dialog = useRef<HTMLDialogElement>(null)
  const [platform] = useState(devicePlatform)
  const [started, setStarted] = useState(false)
  if (runningAsApp()) return null

  const open = () => {
    if (platform === "android") {
      location.href = ANDROID_APP_URL
      setStarted(true)
    }
    dialog.current?.showModal()
  }

  return (
    <>
      <button type="button" className="getapp" onClick={open}>
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
          <rect x="6" y="2" width="12" height="20" rx="2.5" fill="none" stroke="currentColor" strokeWidth="2" />
          <path d="M12 7v7m-3-3 3 3 3-3" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
            strokeLinejoin="round" />
        </svg>
        Download the app
      </button>
      <dialog ref={dialog} className="getapp__dialog" aria-labelledby="getapp-title"
        onClick={(e) => e.target === dialog.current && dialog.current?.close()}>
        <div className="getapp__body">
          <h2 id="getapp-title">{TITLES[platform]}</h2>
          {platform === "android" && <AndroidSteps started={started} />}
          {platform === "ios" && (
            <>
              <IosSteps />
              <p className="hint">LabForge then opens full screen from your Home Screen, like an app.</p>
            </>
          )}
          {platform === "other" && (
            <>
              <p className="hint">Open this site on your phone and tap Download the app there, or:</p>
              <h3>Android</h3>
              <AndroidSteps started={false} />
              <h3>iPhone and iPad</h3>
              <IosSteps />
            </>
          )}
          <form method="dialog">
            <button type="submit" className="btn btn--quiet btn--wide">Close</button>
          </form>
        </div>
      </dialog>
    </>
  )
}
