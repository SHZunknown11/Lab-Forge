import { useState } from "react"
import { inAndroidApp } from "../account"
import { buyPack } from "../pay"
import type { Me, Meta } from "../types"

/** More reports for a signed-in student: buy a pack, or invite a classmate. */
export function AccountExtras({ me, pay, onChange }: { me: Me; pay: Meta["pay"]; onChange: (me: Me) => void }) {
  const [busy, setBusy] = useState("")
  const [error, setError] = useState("")
  const [copied, setCopied] = useState(false)
  const invite = me.referral?.enabled ? me.referral : null
  // Google Play doesn't allow outside payments for digital goods in an app, so the Android app
  // offers invites (and rewarded ads) but no packs.
  const canBuy = pay.enabled && !inAndroidApp()
  if (!me.user || (!canBuy && !invite)) return null

  const buy = async (id: string) => {
    setBusy(id)
    setError("")
    try {
      const paid = await buyPack(id)
      if (paid) onChange(paid)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy("")
    }
  }

  const link = invite ? `${location.origin}/?ref=${invite.code}` : ""
  const pitch = invite
    ? `I make my lab reports with LabForge: it writes the code, runs it and gives you the Word and PDF file. ` +
      `Sign up with my link and you get ${invite.welcome === 1 ? "an extra report" : `${invite.welcome} extra reports`}: ${link}`
    : ""

  return (
    <section className="account account--more" aria-label="Get more reports">
      {canBuy && (
        <div className="account__block">
          <h2>Buy reports</h2>
          <div className="packs">
            {pay.packs.map((p) => (
              <button key={p.id} type="button" className="btn btn--secondary" disabled={!!busy} onClick={() => void buy(p.id)}>
                {busy === p.id ? "Opening…" : `${p.reports} reports for ₹${p.price}`}
              </button>
            ))}
          </div>
          <p className="hint">Paid with UPI, card or net banking through Razorpay. Bought reports don't expire.</p>
        </div>
      )}
      {invite && (
        <div className="account__block">
          <h2>Invite a classmate</h2>
          <p className="hint">
            You get {invite.reward} {invite.reward === 1 ? "report" : "reports"} when a classmate signs up with your
            link and writes their first report.
            {invite.joined + invite.waiting > 0 &&
              ` So far: ${invite.joined} joined${invite.waiting ? `, ${invite.waiting} signed up but haven't written one yet` : ""}.`}
          </p>
          <div className="row">
            <a className="btn btn--secondary" href={`https://wa.me/?text=${encodeURIComponent(pitch)}`} target="_blank"
              rel="noopener noreferrer">
              Share on WhatsApp
            </a>
            <button type="button" className="link" onClick={() => {
              void navigator.clipboard?.writeText(link).then(() => {
                setCopied(true)
                setTimeout(() => setCopied(false), 2000)
              })
            }}>
              {copied ? "Copied" : "Copy my link"}
            </button>
          </div>
        </div>
      )}
      {error && <p className="alert" role="alert">{error}</p>}
    </section>
  )
}
