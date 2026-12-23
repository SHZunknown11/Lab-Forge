import { useCallback, useEffect, useState } from "react"

/** The owner's view of sessions that went wrong (with the code that failed) and of accounts. */

interface FlagRow {
  id: string
  ts: number
  email: string
  job: string
  kind: "draft" | "run"
  reason: string
}

interface FlagTask {
  title: string
  language: string
  status: string
  note: string
  stdin: string
  output: string
  problem: string
  edited: boolean
  files: { name: string; code: string }[]
}

interface FlagDetail extends FlagRow {
  sheet?: string
  subject?: string
  language?: string
  title?: string
  error?: string
  ip?: string
  cached?: boolean
  tasks: FlagTask[]
}

interface UserRow {
  email: string
  created: number
  last_login: number
  ip: string
  blocked: boolean
  reports: number
  credits: { free: number; free_total: number; extra: number; left: number }
}

async function ask<T>(token: string, url: string, init: RequestInit = {}): Promise<T> {
  const r = await fetch(url, {
    ...init,
    headers: { "X-Admin-Token": token, ...(init.body ? { "Content-Type": "application/json" } : {}) },
  })
  if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? `Error ${r.status}`)
  return r.json() as Promise<T>
}

const when = (ts: number) => new Date(ts * 1000).toLocaleString()

export function Flags({ token, initialQuery = "" }: { token: string; initialQuery?: string }) {
  const [rows, setRows] = useState<FlagRow[] | null>(null)
  const [keep, setKeep] = useState(30)
  const [open, setOpen] = useState<FlagDetail | null>(null)
  const [query, setQuery] = useState(initialQuery)
  const [error, setError] = useState("")

  const load = useCallback(() => {
    ask<{ flags: FlagRow[]; keep_days: number }>(token, "/api/admin/flags?days=90")
      .then((d) => {
        setError("")
        setRows(d.flags)
        setKeep(d.keep_days)
      })
      .catch((e: Error) => setError(e.message))
  }, [token])
  useEffect(load, [load])

  const show = (row: FlagRow) => {
    if (open?.id === row.id) return setOpen(null)
    ask<FlagDetail>(token, `/api/admin/flags/${encodeURIComponent(row.id)}`)
      .then(setOpen)
      .catch((e: Error) => setError(e.message))
  }

  const remove = (row: FlagRow) => {
    if (!window.confirm("Delete this saved session?")) return
    ask(token, `/api/admin/flags/${encodeURIComponent(row.id)}`, { method: "DELETE" })
      .then(() => {
        setOpen(null)
        setRows((list) => (list ?? []).filter((x) => x.id !== row.id))
      })
      .catch((e: Error) => setError(e.message))
  }

  const q = query.trim().toLowerCase()
  const shown = (rows ?? []).filter((r) => !q || [r.email, r.reason, r.job].some((v) => v.toLowerCase().includes(q)))

  return (
    <>
      <div className="admin__bar">
        <input type="search" placeholder="Search email, language, error, job" value={query} aria-label="Search"
          onChange={(e) => setQuery(e.target.value)} />
        <button className="btn btn--quiet" onClick={load}>Refresh</button>
      </div>
      <p className="admin__stats">
        <b>{rows?.length ?? 0}</b> sessions with a problem. Each is kept for {keep} days.
      </p>
      {error && <p className="alert">{error}</p>}
      <ul className="admin__list">
        {shown.map((r) => (
          <li key={r.id} className="admin__item admin__item--issue">
            <button className="admin__row" onClick={() => show(r)} aria-expanded={open?.id === r.id}>
              <span className="admin__when" title={when(r.ts)}>{new Date(r.ts * 1000).toLocaleDateString()}</span>
              <span className="admin__who">{r.email || <i>Not signed in</i>}</span>
              <span className="admin__what">
                {r.reason}
                <small>{r.kind === "run" ? "Run again by the student" : "While writing the report"}</small>
              </span>
            </button>
            {open?.id === r.id && (
              <div className="admin__detail">
                {open.error && <p className="alert">{open.error}</p>}
                {open.tasks.map((t, i) => (
                  <div key={i} className={`admin__task admin__task--${t.status}`}>
                    <div className="admin__taskhead">
                      <b>{t.title || `Task ${i + 1}`}</b>
                      <span>{t.language}</span>
                      <span>{t.status}{t.edited ? " (student's own code)" : ""}</span>
                    </div>
                    {t.note && <p>{t.note}</p>}
                    {t.problem && (
                      <details>
                        <summary>Problem</summary>
                        <pre>{t.problem}</pre>
                      </details>
                    )}
                    {t.files.map((f) => (
                      <details key={f.name} open={t.status !== "passed"}>
                        <summary>{f.name}</summary>
                        <pre className="admin__code">{f.code}</pre>
                      </details>
                    ))}
                    {t.stdin && (
                      <details>
                        <summary>Input</summary>
                        <pre>{t.stdin}</pre>
                      </details>
                    )}
                    {t.output && <pre className="admin__code">{t.output}</pre>}
                  </div>
                ))}
                <dl className="admin__meta">
                  <dt>Email</dt>
                  <dd>{open.email || "—"}</dd>
                  <dt>Time</dt>
                  <dd>{when(open.ts)}</dd>
                  <dt>Subject</dt>
                  <dd>{open.subject || "—"}</dd>
                  <dt>IP</dt>
                  <dd>{open.ip || "—"}</dd>
                  <dt>Job</dt>
                  <dd className="mono">{open.job}</dd>
                </dl>
                {open.sheet && (
                  <details>
                    <summary>Sheet text</summary>
                    <pre className="admin__code">{open.sheet}</pre>
                  </details>
                )}
                <button className="btn btn--quiet" onClick={() => remove(r)}>Delete this saved session</button>
              </div>
            )}
          </li>
        ))}
      </ul>
      {rows && shown.length === 0 && <p className="hint admin__empty">Nothing here yet.</p>}
    </>
  )
}

interface GapRow {
  key: string
  kind: "language" | "library" | "service" | "window" | "runner"
  label: string
  reports: number
  students: number
  subjects: string[]
  first: number
  last: number
  job: string
}

const GAP_KIND: Record<string, string> = {
  language: "Language",
  library: "Library",
  service: "Server",
  window: "Needs a window",
  runner: "Runner",
}

/** What LabForge couldn't do for students, grouped, most reports first: the list of what to add next. */
export function Gaps({ token, onOpen }: { token: string; onOpen: (job: string) => void }) {
  const [rows, setRows] = useState<GapRow[] | null>(null)
  const [info, setInfo] = useState({ alert_at: 3, notify: "" })
  const [error, setError] = useState("")

  const load = useCallback(() => {
    ask<{ gaps: GapRow[]; alert_at: number; notify: string }>(token, "/api/admin/gaps?days=180")
      .then((d) => {
        setError("")
        setRows(d.gaps)
        setInfo({ alert_at: d.alert_at, notify: d.notify })
      })
      .catch((e: Error) => setError(e.message))
  }, [token])
  useEffect(load, [load])

  const resolve = (g: GapRow) => {
    if (!window.confirm(`Mark "${g.label}" as dealt with? Its count starts again from zero.`)) return
    ask(token, "/api/admin/gaps/resolve", { method: "POST", body: JSON.stringify({ key: g.key }) })
      .then(load)
      .catch((e: Error) => setError(e.message))
  }

  return (
    <>
      <div className="admin__bar">
        <button className="btn btn--quiet" onClick={load}>Refresh</button>
      </div>
      <p className="admin__stats">
        <b>{rows?.length ?? 0}</b> things LabForge couldn't do.{" "}
        {info.notify === "not set up"
          ? "Alerts aren't set up (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID, or LABFORGE_OWNER_EMAIL)."
          : `You get one alert by ${info.notify} when ${info.alert_at} reports have hit the same gap.`}
      </p>
      {error && <p className="alert">{error}</p>}
      <table className="admin__users">
        <thead>
          <tr>
            <th>What was missing</th>
            <th>Kind</th>
            <th>Reports</th>
            <th>Students</th>
            <th>Subjects</th>
            <th>Last seen</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {(rows ?? []).map((g) => (
            <tr key={g.key}>
              <td><b>{g.label}</b></td>
              <td>{GAP_KIND[g.kind] ?? g.kind}</td>
              <td className={g.reports >= info.alert_at ? "admin__bad" : ""}>{g.reports}</td>
              <td>{g.students || "—"}</td>
              <td>{g.subjects.join(", ") || "—"}</td>
              <td>{when(g.last)}</td>
              <td>
                <button className="link" onClick={() => onOpen(g.job)}>Latest session</button>{" "}
                <button className="link link--muted" onClick={() => resolve(g)}>Dealt with</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows && rows.length === 0 && <p className="hint admin__empty">Nothing missing so far.</p>}
    </>
  )
}

/** What the server is running, and the last lines it printed: the app's own log, no shell needed. */
export function Server({ token }: { token: string }) {
  const [status, setStatus] = useState<Record<string, unknown> | null>(null)
  const [lines, setLines] = useState<string[]>([])
  const [word, setWord] = useState("")
  const [error, setError] = useState("")

  const load = useCallback(() => {
    ask<Record<string, unknown>>(token, "/api/admin/status")
      .then((d) => {
        setError("")
        setStatus(d)
      })
      .catch((e: Error) => setError(e.message))
    ask<{ lines: string[] }>(token, `/api/admin/serverlog?count=80&word=${encodeURIComponent(word)}`)
      .then((d) => setLines(d.lines))
      .catch((e: Error) => setError(e.message))
  }, [token, word])
  useEffect(load, [load])

  const show = (v: unknown) => (Array.isArray(v) ? v.join(", ") : typeof v === "object" && v ? Object.entries(v)
    .map(([k, x]) => `${k}${x === false ? " (no)" : ""}`).join(", ") : String(v))

  return (
    <>
      <div className="admin__bar">
        <input type="search" placeholder="Filter the log, e.g. ai, mail, runner" value={word} aria-label="Filter"
          onChange={(e) => setWord(e.target.value)} />
        <button className="btn btn--quiet" onClick={load}>Refresh</button>
      </div>
      {error && <p className="alert">{error}</p>}
      {status && (
        <dl className="admin__meta">
          {["providers", "runtimes", "exec_backend", "database", "mail", "owner_alerts", "telegram_bot", "payments",
            "login_required"].filter((k) => k in status).map((k) => (
            <div key={k} style={{ display: "contents" }}>
              <dt>{k.replace(/_/g, " ")}</dt>
              <dd>{show(status[k])}</dd>
            </div>
          ))}
        </dl>
      )}
      <pre className="admin__code admin__log">{lines.length ? lines.join("\n") : "Nothing logged yet."}</pre>
    </>
  )
}

interface SubjectRow {
  key: string
  name: string
  code: string
  status: "pending" | "approved" | "hidden"
  uses: number
  ts: number
}

/** Subjects students typed. Approved ones appear in everyone's subject list. */
export function Subjects({ token }: { token: string }) {
  const [rows, setRows] = useState<SubjectRow[] | null>(null)
  const [error, setError] = useState("")

  const load = useCallback(() => {
    ask<{ subjects: SubjectRow[] }>(token, "/api/admin/subjects")
      .then((d) => {
        setError("")
        setRows(d.subjects)
      })
      .catch((e: Error) => setError(e.message))
  }, [token])
  useEffect(load, [load])

  const edit = (body: Record<string, unknown>) =>
    ask(token, "/api/admin/subjects", { method: "POST", body: JSON.stringify(body) })
      .then(load)
      .catch((e: Error) => setError(e.message))

  const rename = (s: SubjectRow) => {
    const name = window.prompt("Subject name as students should see it:", s.name)
    if (name === null) return
    const code = window.prompt("Subject code:", s.code)
    if (code === null) return
    void edit({ key: s.key, name, code })
  }

  const waiting = rows?.filter((s) => s.status === "pending").length ?? 0

  return (
    <>
      <p className="admin__stats">
        <b>{rows?.length ?? 0}</b> subjects typed by students · <b className={waiting ? "admin__bad" : ""}>{waiting}</b>{" "}
        waiting. Approved ones show up in everyone's subject list.
      </p>
      {error && <p className="alert">{error}</p>}
      <table className="admin__users">
        <thead>
          <tr>
            <th>Subject</th>
            <th>Code</th>
            <th>Reports</th>
            <th>Status</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {(rows ?? []).map((s) => (
            <tr key={s.key}>
              <td>{s.name}</td>
              <td className="mono">{s.code || "—"}</td>
              <td>{s.uses}</td>
              <td>{s.status === "approved" ? "Approved" : s.status === "hidden" ? "Hidden" : "Waiting"}</td>
              <td>
                {s.status !== "approved" && (
                  <button className="link" onClick={() => void edit({ key: s.key, status: "approved" })}>Approve</button>
                )}{" "}
                {s.status !== "hidden" && (
                  <button className="link link--muted" onClick={() => void edit({ key: s.key, status: "hidden" })}>Hide</button>
                )}{" "}
                <button className="link link--muted" onClick={() => rename(s)}>Edit</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows && rows.length === 0 && <p className="hint admin__empty">No subjects yet.</p>}
    </>
  )
}

interface Summary {
  days: number
  accounts: number
  new_accounts: number
  active_accounts: number
  reports: number
  ad_reports: number
  referrals: number
  orders: number
  revenue: number
  failed_sessions: number
  subjects_waiting: number
}

export function Users({ token }: { token: string }) {
  const [rows, setRows] = useState<UserRow[] | null>(null)
  const [week, setWeek] = useState<Summary | null>(null)
  const [query, setQuery] = useState("")
  const [error, setError] = useState("")

  const load = useCallback(() => {
    ask<{ users: UserRow[] }>(token, "/api/admin/users")
      .then((d) => {
        setError("")
        setRows(d.users)
      })
      .catch((e: Error) => setError(e.message))
    ask<Summary>(token, "/api/admin/summary?days=7")
      .then(setWeek)
      .catch(() => setWeek(null))
  }, [token])
  useEffect(load, [load])

  const act = (url: string, body: unknown) =>
    ask(token, url, { method: "POST", body: JSON.stringify(body) })
      .then(load)
      .catch((e: Error) => setError(e.message))

  const grant = (u: UserRow) => {
    const typed = window.prompt(`Extra reports for ${u.email} (a negative number takes them back):`, "5")
    const amount = Number(typed)
    if (typed === null || !Number.isInteger(amount) || amount === 0) return
    void act("/api/admin/credits", { email: u.email, amount })
  }

  const remove = (u: UserRow) => {
    if (!window.confirm(`Delete the account ${u.email} and everything linked to it? This can't be undone.`)) return
    void act("/api/admin/delete-account", { email: u.email })
  }

  const q = query.trim().toLowerCase()
  const shown = (rows ?? []).filter((u) => !q || u.email.includes(q))

  return (
    <>
      <div className="admin__bar">
        <input type="search" placeholder="Search email" value={query} aria-label="Search"
          onChange={(e) => setQuery(e.target.value)} />
        <button className="btn btn--quiet" onClick={load}>Refresh</button>
      </div>
      <p className="admin__stats">
        <b>{rows?.length ?? 0}</b> accounts · <b>{rows?.reduce((n, u) => n + u.reports, 0) ?? 0}</b> reports written
      </p>
      {week && (
        <p className="admin__stats">
          Last 7 days: <b>{week.reports}</b> reports by <b>{week.active_accounts}</b> students ·{" "}
          <b>{week.new_accounts}</b> new accounts · <b>{week.ad_reports}</b> reports from ads · <b>{week.orders}</b>{" "}
          packs sold (₹{week.revenue}) · <b>{week.referrals}</b> referrals ·{" "}
          <b className={week.failed_sessions ? "admin__bad" : ""}>{week.failed_sessions}</b> sessions with a problem
        </p>
      )}
      {error && <p className="alert">{error}</p>}
      <table className="admin__users">
        <thead>
          <tr>
            <th>Email</th>
            <th>Reports</th>
            <th>Left</th>
            <th>Last sign-in</th>
            <th>IP code</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {shown.map((u) => (
            <tr key={u.email}>
              <td>{u.email}{u.blocked && <b className="admin__bad"> (blocked)</b>}</td>
              <td>{u.reports}</td>
              <td>{u.credits.free} free{u.credits.extra ? ` + ${u.credits.extra}` : ""}</td>
              <td>{when(u.last_login)}</td>
              <td className="mono">{u.ip || "—"}</td>
              <td>
                <button className="link" onClick={() => grant(u)}>Give reports</button>{" "}
                <button className="link link--muted"
                  onClick={() => void act("/api/admin/block", { email: u.email, blocked: !u.blocked })}>
                  {u.blocked ? "Unblock" : "Block"}
                </button>{" "}
                <button className="link link--muted" onClick={() => remove(u)}>Delete</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows && shown.length === 0 && <p className="hint admin__empty">Nobody has signed in yet.</p>}
    </>
  )
}
