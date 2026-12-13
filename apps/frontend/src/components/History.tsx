import { useEffect, useState } from "react"
import { isNative, saveBlob as download } from "../native"
import { historySupported, listReports, removeReport, reportFile, type HistoryItem } from "../history"

/** Reports this account made on this device. They're stored here, locked, and nowhere else. */
export function History({ owner, historyKey, version }: { owner: string; historyKey: string; version: number }) {
  const [items, setItems] = useState<HistoryItem[]>([])
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!historySupported()) return
    let live = true
    listReports(owner, historyKey)
      .then((list) => live && setItems(list))
      .catch(() => {
        if (live) setError("Couldn’t open the reports saved on this device.")
      })
    return () => {
      live = false
    }
  }, [owner, historyKey, version])

  const save = async (item: HistoryItem, kind: "docx" | "pdf") => {
    setError("")
    setBusy(true)
    try {
      await download(await reportFile(owner, historyKey, item.id, kind), kind === "pdf" ? item.pdfName : item.docxName)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function remove(item: HistoryItem) {
    if (!window.confirm("Remove this report from this device? This can’t be undone.")) return
    setError("")
    setBusy(true)
    try {
      await removeReport(owner, item.id)
      setItems((list) => list.filter((x) => x.id !== item.id))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="step history" aria-labelledby="history-title">
      <h2 id="history-title" tabIndex={-1}>Your reports</h2>
      <p className="hint">{!historySupported() ? "Report history is unavailable on this device." : items.length
        ? "Saved on this device and locked to your account."
        : "Finished reports will appear here."}</p>
      <ul className="history__list">
        {items.map((item) => (
          <li key={item.id}>
            <span className="history__what">
              <b>{item.title || "Lab report"}</b>
              <small>
                {[item.subject, new Date(item.ts).toLocaleDateString()].filter(Boolean).join(" · ")}
              </small>
            </span>
            <span className="history__get">
              <button type="button" className="link" disabled={busy} onClick={() => void save(item, "docx")}>
                {isNative() ? "Share Word" : "Word"}
              </button>
              {item.pdfName && (
                <button type="button" className="link" disabled={busy} onClick={() => void save(item, "pdf")}>
                  {isNative() ? "Share PDF" : "PDF"}
                </button>
              )}
              <button type="button" className="link link--muted" aria-label={`Remove ${item.title || "report"} from this device`}
                disabled={busy} onClick={() => void remove(item)}>
                Remove
              </button>
            </span>
          </li>
        ))}
      </ul>
      {error && <p className="alert" role="alert">{error}</p>}
    </section>
  )
}
