import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { lazy, Suspense, useState } from "react";
import { AddAccount } from "./AddAccount";
import { Candidates } from "./Candidates";
import { Jobs } from "./Jobs";
import { Reports } from "./Reports";
import { api, candidateName } from "./api";
import type { Candidate } from "./api";

const StageChart = lazy(() => import("./StageChart"));

interface Account { email: string; role: "admin" | "recruiter" }
interface Snapshot { total_candidates: number; active_jobs: number;
  stages: Record<string, number>; recent: Candidate[];
  upcoming_interviews: {at:string; candidate_id:string; name:string|null; job:string}[] }
type Page = "Overview" | "Candidates" | "Job openings" | "Reports" | "Administration";

export function Workspace({account, logout, pending}: {account: Account; logout: () => void; pending: boolean}) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: false } } }));
  return <QueryClientProvider client={client}><Shell account={account} logout={logout} pending={pending} /></QueryClientProvider>;
}

function Shell({account, logout, pending}: {account: Account; logout: () => void; pending: boolean}) {
  const [page, setPage] = useState<Page>("Overview");
  const [candidate, setCandidate] = useState<string>();
  const [search, setSearch] = useState("");
  const [theme, setTheme] = useState(() => localStorage.getItem("ats-theme") || "light");
  const [searchRound, setSearchRound] = useState(0);
  function openCandidate(id?: string) {
    setPage("Candidates");
    setCandidate(id);
  }
  const options: Page[] = account.role === "admin"
    ? ["Overview", "Candidates", "Job openings", "Reports", "Administration"] : ["Overview", "Candidates", "Job openings", "Reports"];
  return <div className="workspace" data-theme={theme}>
    <aside className="sidebar"><div className="brand"><span aria-hidden="true">R</span> Recruiting ATS</div>
      <nav aria-label="Main navigation">{options.map((item, index) =>
        <button key={item} aria-current={page === item ? "page" : undefined} onClick={() => {
          setPage(item); setCandidate(undefined); setSearch("");
        }}><span aria-hidden="true">{["◈","◎","▤","▧","⚙"][index]}</span>{item}</button>)}</nav>
      <div className="identity"><span>{account.email}</span><div>
        <button onClick={() => {
          const next = theme === "light" ? "dark" : "light";
          setTheme(next); localStorage.setItem("ats-theme",next);
        }}>{theme === "light" ? "Dark mode" : "Light mode"}</button>
        <button disabled={pending} onClick={logout}>Sign out</button>
      </div></div>
    </aside>
    <div className="workspace-main">
      <header className="topbar"><form className="search-row" onSubmit={(event) => {
        event.preventDefault();
        const q = String(new FormData(event.currentTarget).get("q") || "");
        setSearch(q); setSearchRound((value) => value + 1); openCandidate();
      }}><input name="q" aria-label="Global search" placeholder="Search candidates…" /><button>Search</button></form>
        <span className="subtle">{account.role === "admin" ? "Administrator" : "Recruiter"}</span></header>
      <div className="page-content">
        <p className="session-label">Signed in as {account.email}</p>
        {page === "Overview" && <Overview openCandidate={openCandidate} />}
        {page === "Candidates" && <Candidates key={searchRound} initialQuery={search}
          selectedId={candidate} openCandidate={openCandidate} canDelete={account.role === "admin"} />}
        {page === "Job openings" && <Jobs openCandidate={openCandidate} />}
        {page === "Reports" && <Reports />}
        {page === "Administration" && <><header className="page-heading"><h2>Administration</h2></header>
          <div className="panel"><AddAccount /></div><ImportStatus /><PrivacySettings /><AuditLog /></>}
      </div>
    </div>
  </div>;
}

function ImportStatus() {
  const status = useQuery({queryKey:["imports"],queryFn:() => api<Record<string,number>>("/imports/status"),refetchInterval:5000});
  const sources = useQuery({queryKey:["importSources"],queryFn:() =>
    api<{key:string;pilot_limit:number;pilot_jobs:number;bulk_approved:boolean;ready:boolean;folder:string|null;counts:Record<string,number>;candidates:{name:string|null;email:string|null;phone:string|null;location:string;industry:string|null;profession:string|null;specialty:string|null;licenses:string[];years:number|null;uncertain:string[]}[]}[]>("/imports/sources"),refetchInterval:5000});
  const failures = useQuery({queryKey:["importFailures"],queryFn:() =>
    api<{id:string;document:string;error:string}[]>("/imports/failures"),refetchInterval:5000});
  const [message,setMessage] = useState("");
  const [pending,setPending] = useState(false);

  async function action(path:string, success:string) {
    setPending(true);
    try {
      await api(path,{method:"POST"});
      setMessage(success);
      await Promise.all([status.refetch(), sources.refetch(), failures.refetch()]);
    } catch (error) { setMessage((error as Error).message); }
    finally { setPending(false); }
  }

  return <section className="panel"><h3>Resume processing</h3>
    {status.isPending && <p role="status">Checking import progress?</p>}
    {status.isError && <p role="alert">{status.error.message}</p>}
    {status.data && Object.keys(status.data).length === 0 && <p className="empty">No resume processing jobs yet.</p>}
    {status.data && <dl>{Object.entries(status.data).map(([key,value]) =>
      <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>}
    {sources.data?.map((source) => <div className="list-row" key={source.key}>
      <div><strong>Source {source.key.slice(0,8)}</strong>
        <p>{source.bulk_approved ? "Bulk import approved" : `Pilot limit ${source.pilot_limit}`}</p></div>
      {!source.bulk_approved && <button disabled={pending || !source.ready} onClick={() => {
        if (window.confirm("Approve full import for this source after reviewing the authorized pilot?")) {
          void action("/imports/sources/" + source.key + "/approve", "Bulk import approved.");
        }
      }}>Run full import</button>}
      <div><label>Processed {source.folder && (" in " + source.folder)}
        <progress value={(source.counts.done ?? 0)+(source.counts.failed ?? 0)}
          max={Math.max(1,Object.values(source.counts).reduce((a,b)=>a+b,0))}/></label>
        <p>{source.counts.done ?? 0} parsed, {source.counts.failed ?? 0} failed</p>
        {!!source.candidates.length && <details><summary>Pilot candidates ({source.candidates.length})</summary>
        <div style={{overflowX:"auto"}}><table><thead><tr>{["Name","Email","Phone","Location","Industry","Profession","Specialty","Licenses","Years","Needs verification"].map(t=><th key={t}>{t}</th>)}</tr></thead>
        <tbody>{source.candidates.map((c,i)=><tr key={i}>{[c.name,c.email,c.phone,c.location,c.industry,c.profession ?? "Needs review",c.specialty,c.licenses.join(", "),c.years,c.uncertain.join(", ")].map((v,j)=><td key={j}>{v ?? "Unverified"}</td>)}</tr>)}</tbody></table></div></details>}
      </div>
    </div>)}
    {failures.data?.map((item) => <div className="list-row" key={item.id}>
      <div><strong>{item.document}</strong><p>{item.error}</p></div>
      <button disabled={pending} onClick={() => void action("/imports/failures/" + item.id + "/retry",
        "Document queued for retry.")}>Retry</button>
    </div>)}
    {message && <p role="status">{message}</p>}
  </section>;
}

function AuditLog() {
  const audit = useQuery({queryKey:["audit"],queryFn:() =>
    api<{id:string;action:string;occurred_at:number}[]>("/settings/audit")});
  return <section className="panel"><h3>Audit log</h3>
    {audit.isError && <p role="alert">{audit.error.message}</p>}
    {audit.data?.slice(0,25).map((event) => <div className="list-row" key={event.id}>
      <span>{event.action.replaceAll("_"," ")}</span>
      <time>{new Date(event.occurred_at * 1000).toLocaleString()}</time>
    </div>)}
  </section>;
}

function Overview({openCandidate}: {openCandidate:(id?: string) => void}) {
  const snapshot = useQuery({queryKey:["overview"], queryFn:() => api<Snapshot>("/dashboard")});
  const data = snapshot.data;
  const metrics = [
    {label:"Total candidates",value:data?.total_candidates,icon:"◎"},
    {label:"Active jobs",value:data?.active_jobs,icon:"▤"},
    {label:"Interviews scheduled",value:data?.stages["Interview scheduled"] ?? (data ? 0 : undefined),icon:"◷"},
    {label:"Placements",value:data?.stages.Placed ?? (data ? 0 : undefined),icon:"✓"},
  ];
  const chart = Object.entries(data?.stages ?? {}).map(([stage,count]) => ({stage,count}));
  return <>
    <header className="page-heading"><div><h2>Recruitment overview</h2><p>See what is moving across your team’s jobs.</p></div></header>
    {snapshot.isError && <p role="alert">{snapshot.error.message}</p>}
    <div className="metrics">{metrics.map((metric) => <section key={metric.label} className="metric">
      <span aria-hidden="true">{metric.icon}</span><h3>{metric.label}</h3><strong>{metric.value?.toLocaleString() ?? "—"}</strong>
    </section>)}</div>
    <section className="panel"><h3>Upcoming interviews</h3>
      {data?.upcoming_interviews.map((item) => <div className="list-row" key={item.at + item.candidate_id}>
        <div><button className="link" onClick={() => openCandidate(item.candidate_id)}>{item.name || "Name pending"}</button>
          <p className="subtle">{item.job}</p></div>
        <time dateTime={item.at}>{new Date(item.at).toLocaleString()}</time>
      </div>)}
      {data?.upcoming_interviews.length === 0 && <p className="empty">No interviews scheduled.</p>}
    </section>
    <div className="overview-grid">
      <section className="panel"><h3>Pipeline activity</h3>
        {chart.length ? <Suspense fallback={<p role="status">Loading stage chart...</p>}>
          <StageChart data={chart} />
        </Suspense> : <p className="empty">{snapshot.isPending ? "Loading pipeline…" : "No candidate movement to show yet."}</p>}
      </section>
      <section className="panel"><h3>Recently added</h3>
        {data?.recent.map((item) => <div className="list-row" key={item.id}>
          <button className="link" onClick={() => openCandidate(item.id)}>{candidateName(item)}</button>
          <span className="subtle">{item.profession || "Uncategorized"}</span>
        </div>)}
        {data?.recent.length === 0 && <p className="empty">No candidates have been added yet.</p>}
      </section>
    </div>
  </>;
}


function PrivacySettings() {
  const settings = useQuery({queryKey:["privacy"],queryFn:() =>
    api<{allow_external_resume_ai:boolean}>("/settings/privacy")});
  const [error,setError] = useState("");
  const [saving,setSaving] = useState(false);
  async function update(value:boolean) {
    setSaving(true);
    try {
      await api("/settings/privacy",{method:"PUT",body:JSON.stringify({allow_external_resume_ai:value})});
      setError(""); await settings.refetch();
    } catch (error) { setError((error as Error).message); }
    finally { setSaving(false); }
  }
  return <section className="panel"><h3>Model privacy</h3>
    <p>With external processing enabled, configured external models receive only allowlisted
      professional terms. Names, email addresses, phone numbers and street addresses stay local.</p>
    <button disabled={!settings.data || saving} aria-pressed={settings.data?.allow_external_resume_ai || false}
      onClick={() => void update(!settings.data?.allow_external_resume_ai)}>
      {settings.data?.allow_external_resume_ai ? "Disable external resume processing" : "Enable external resume processing"}
    </button>
    {error && <p role="alert">{error}</p>}
    {settings.isError && <p role="alert">{settings.error.message}</p>}
  </section>;
}
