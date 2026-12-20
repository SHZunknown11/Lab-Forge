import { useState } from "react"
import { deleteAccount } from "../api"
import { removeAllReports } from "../history"
import type { Me } from "../types"

/** Delete the signed-in account: asks once more, then removes it from the server and this device. */
export function DeleteAccount({ me, onDeleted }: { me: Me; onDeleted: () => void }) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  if (!me.user) return null
  const email = me.user.email
  const extra = me.credits?.extra ?? 0

  const remove = async () => {
    setBusy(true)
    setError("")
    try {
      await deleteAccount()
      await removeAllReports(email).catch(() => undefined) // storage blocked: there was nothing to remove
      onDeleted()
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  if (!asking) {
    return (
      <button type="button" className="link link--muted" onClick={() => setAsking(true)}>
        Delete my account
      </button>
    )
  }
  return (
    <div className="account__delete" role="group" aria-label="Delete your account">
      <p>
        <b>Delete the account for {email}?</b> This removes your account, your reports on our server, and the details
        and reports saved on this device{extra > 0 ? `, and the ${extra} extra ${extra === 1 ? "report" : "reports"} you have left` : ""}.
        It can't be undone.
      </p>
      <div className="row">
        <button type="button" className="btn btn--danger" disabled={busy} onClick={() => void remove()}>
          {busy ? "Deleting…" : "Delete my account"}
        </button>
        <button type="button" className="btn btn--quiet" disabled={busy} autoFocus onClick={() => setAsking(false)}>
          Keep it
        </button>
      </div>
      {error && <p className="alert" role="alert">{error}</p>}
    </div>
  )
}
