import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type { FormEvent } from "react";
import { CandidateActivity } from "./CandidateActivity";
import { api, candidateName } from "./api";
import type { Candidate, Vacancy } from "./api";

interface CandidatePage { items: Candidate[]; total: number; page: number }
interface CandidateDetail extends Candidate {
  industry_origin: string | null;
  profile: Record<string, unknown>;
  sources: { id: string; web_url: string | null }[];
}
interface SavedSearch { id: string; name: string; query: string; filters: Record<string, string> }

export function Candidates({ initialQuery, selectedId, openCandidate, canDelete }: {
  initialQuery: string;
  selectedId?: string;
  openCandidate: (id?: string) => void;
  canDelete: boolean;
}) {
  const [query, setQuery] = useState(initialQuery);
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [page, setPage] = useState(1);
  const [saveName, setSaveName] = useState("");
  const [feedback, setFeedback] = useState("");
  const [interpreted, setInterpreted] = useState("");
  const [saving, setSaving] = useState(false);
  const search = new URLSearchParams({ q: query, page: String(page), ...filters });
  const result = useQuery({ queryKey: ["candidates", search.toString()],
    queryFn: () => api<CandidatePage>("/candidates?" + search) });
  const saved = useQuery({ queryKey: ["savedSearches"], queryFn: () => api<SavedSearch[]>("/searches") });

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    const { q, ...criteria } = values;
    setFeedback("");
    setPage(1);
    setFilters(Object.fromEntries(Object.entries(criteria).filter(([, value]) => value)));
    setQuery(q);
  }

  async function save() {
    setSaving(true);
    try {
      await api<SavedSearch>("/searches", {
        method: "POST", body: JSON.stringify({ name: saveName, query, filters }),
      });
      setSaveName("");
      setFeedback("Search saved.");
      await saved.refetch();
    } catch (error) {
      setFeedback((error as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function interpret(form: HTMLFormElement | null) {
    const text = form ? String(new FormData(form).get("q") || "") : query;
    if (!text.trim()) return;
    try {
      const result = await api<{ query: string; filters: Record<string, string> }>("/searches/interpret", {
        method: "POST", body: JSON.stringify({ text }),
      });
      setInterpreted(result.query);
      setQuery(result.query);
      setFilters(result.filters);
      setPage(1);
    } catch (error) {
      setFeedback((error as Error).message);
    }
  }

  if (selectedId) return <CandidateProfile id={selectedId} canDelete={canDelete} back={() => openCandidate()} />;

  return <>
    <header className="page-heading"><div><h2>Candidates</h2><p>Search and review your recruitment database.</p></div>
      <span className="count">{result.data ? result.data.total.toLocaleString() : "—"} candidates</span></header>
    <section className="panel">
      <form className="search-row" onSubmit={(event) => {
        event.preventDefault();
        void api<{candidate_id:string}>("/candidates/upload",{
          method:"POST",body:new FormData(event.currentTarget),
        }).then((uploaded) => { void result.refetch(); openCandidate(uploaded.candidate_id); })
          .catch((error:Error) => setFeedback(error.message));
      }}>
        <input name="file" type="file" aria-label="Resume file" required
          accept=".pdf,.doc,.docx,.png,.jpg,.jpeg,.tif,.tiff" />
        <button type="submit">Upload resume</button>
      </form>
      <form key={JSON.stringify(filters) + query} onSubmit={(event) => void submit(event)}>
        <div className="search-row">
          <input aria-label="Candidate search" name="q" placeholder={'Try "Acute Care" AND Epic'} defaultValue={query} />
          <button className="primary">Search</button>
          <button type="button" onClick={(event) => void interpret(event.currentTarget.form)}>Interpret query</button>
        </div>
        {interpreted && <p className="subtle">Interpreted query is ready to edit in the search field.</p>}
        <details open={Object.keys(filters).length > 0}>
          <summary>Advanced filters</summary>
          <div className="form-grid">
            {[["industry","Industry"],["profession","Profession"],["specialty","Specialty"],["city","City"],["state","State"],
              ["min_experience","Minimum years"],["skill","Skill"],["license","License"],["certification","Certification"]]
              .map(([key,label]) => <label key={key}>{label}<input name={key} defaultValue={filters[key]}
                list={key === "industry" ? "ats-industries" : undefined}
                type={key === "min_experience" ? "number" : "text"} /></label>)}
            <datalist id="ats-industries">{["Healthcare", "IT", "Non-IT", "Unverified"].map(
              item => <option key={item} value={item} />
            )}</datalist>
            <label>Search mode<select name="mode" defaultValue={filters.mode || "keyword"}>
              <option value="keyword">Keyword and Boolean</option><option value="hybrid">Keyword and semantic</option>
            </select></label>
            <label>Sort<select name="sort" defaultValue={filters.sort || "newest"}>
              <option value="newest">Newest</option><option value="name">Name</option>
              <option value="experience">Experience</option>
            </select></label>
          </div>
        </details>
      </form>
      <div className="search-row">
        <select aria-label="Load saved search" value="" onChange={(event) => {
          const item = saved.data?.find((value) => value.id === event.target.value);
          if (item) { setQuery(item.query); setFilters(item.filters); setPage(1); }
        }}><option value="">Saved searches</option>
          {saved.data?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
        <input aria-label="Saved search name" placeholder="Name this search" value={saveName}
          onChange={(event) => setSaveName(event.target.value)} />
        <button type="button" disabled={!saveName.trim() || saving} onClick={() => void save()}>Save search</button>
      </div>
      {feedback && <p role="status">{feedback}</p>}
    </section>
    <section className="panel">
      {result.isPending && <p role="status">Loading candidates…</p>}
      {result.isError && <p role="alert">{result.error.message}</p>}
      {result.data?.items.length === 0 && <p className="empty">No candidates match this search.</p>}
      {result.data && result.data.items.length > 0 && <>
        <div className="table-wrap"><table><thead><tr><th>Name</th><th>Industry</th><th>Profession</th><th>Specialty</th><th>Location</th><th>Experience</th></tr></thead>
          <tbody>{result.data.items.map((candidate) => <tr key={candidate.id}>
            <td><button className="link" type="button" onClick={() => openCandidate(candidate.id)}>{candidateName(candidate)}</button></td>
            <td>{candidate.industry || "Unverified"}</td><td>{candidate.profession || "Needs review"}</td><td>{candidate.specialty || "—"}</td>
            <td>{[candidate.city,candidate.state].filter(Boolean).join(", ") || "—"}</td>
            <td>{candidate.years_experience == null ? "—" : candidate.years_experience + " years"}</td>
          </tr>)}</tbody></table></div>
        <div className="pagination">
          <button disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
          <span>Page {page}</span><button disabled={page * 25 >= result.data.total}
            onClick={() => setPage(page + 1)}>Next</button>
        </div>
      </>}
    </section>
  </>;
}

function resumeLines(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((line): line is string =>
    typeof line === "string" && line.trim().length > 0) : [];
}

function fieldLabel(field: string) {
  const words = field.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

const dateRange = /^(?:[A-Za-z]{3,9}\s+)?(?:19|20)\d{2}\s*(?:to|[-\u2013\u2014])/i;

function experienceLineStyle(lines: string[], index: number) {
  if (dateRange.test(lines[index])) return "resume-date";
  const compactHeading = lines[index].length < 75 && !/[.!?]$/.test(lines[index]);
  if (compactHeading && dateRange.test(lines[index + 2] ?? "") &&
      /\s[-\u2013\u2014]\s|,\s*[A-Z]{2}\b/.test(lines[index + 1])) return "resume-role";
  return undefined;
}

function ResumeSections({profile}: {profile: Record<string, unknown>}) {
  const sections = [
    ["employment", "Work experience"], ["education", "Education"], ["skills", "Skills"],
    ["licenses", "Licenses"], ["certifications", "Certifications"], ["software", "Software"],
  ].map(([key, title]) => ({key, title, lines: resumeLines(profile[key])}))
    .filter(section => section.lines.length);
  return sections.length ? sections.map(({key,title,lines}) => <section className="resume-section" key={key}>
    <h3>{title}</h3>
    {key === "employment" || key === "education"
      ? lines.map((line,i) => <p key={i} className={key === "employment" ? experienceLineStyle(lines,i) : undefined}>{line}</p>)
      : <ul className="resume-terms">{lines.map((line,i) => <li key={i}>{line}</li>)}</ul>}
  </section>) : <p className="resume-section subtle">No structured resume sections are available. Check the extracted text below.</p>;
}

function CandidateProfile({id, back, canDelete}: {id: string; back: () => void; canDelete: boolean}) {
  const detail = useQuery({queryKey: ["candidate",id], queryFn: () => api<CandidateDetail>("/candidates/" + id)});
  const jobs = useQuery({queryKey: ["jobs"], queryFn: () => api<Vacancy[]>("/jobs")});
  const [feedback, setFeedback] = useState("");
  const [editing, setEditing] = useState(false);
  const [jobId, setJobId] = useState("");
  const [showText, setShowText] = useState(false);
  const fullText = useQuery({
    queryKey: ["candidateResumeText", id], enabled: showText,
    queryFn: () => api<{sources: {id:string; text: string | null}[]}>(
      "/candidates/" + id + "?include_resume_text=true"),
  });
  const candidate = detail.data;
  if (!candidate) return <><button type="button" onClick={back}>Back to candidates</button>
    <p role="status">{detail.isError ? detail.error.message : "Loading candidate…"}</p></>;

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await api<Candidate>("/candidates/" + id, {
        method:"PATCH", body:JSON.stringify(Object.fromEntries(
          Array.from(new FormData(event.currentTarget)).filter(([key,value]) =>
            value !== (candidate?.[key as keyof Candidate] ?? ""))
        )),
      });
      setEditing(false);
      await detail.refetch();
    } catch (error) { setFeedback((error as Error).message); }
  }

  async function removeCandidate() {
    if (!window.confirm("Permanently delete this candidate and their recruitment history from the ATS?")) return;
    try {
      await api("/candidates/" + id, {method:"DELETE"});
      back();
    } catch (error) { setFeedback((error as Error).message); }
  }

  async function addToJob() {
    try {
      await api("/jobs/" + jobId + "/applications", {
        method:"POST", body:JSON.stringify({candidate_id:id}),
      });
      setFeedback("Candidate added to the job.");
    } catch (error) { setFeedback((error as Error).message); }
  }

  const location = [candidate.city, candidate.state].filter(Boolean).join(", ");
  const review = resumeLines(candidate.profile.uncertain).filter(key =>
    key !== "uncertain" && key !== "industry_origin");
  return <div className="candidate-document">
    <div className="resume-toolbar"><button type="button" onClick={back}>Back to candidates</button>
      <button type="button" onClick={() => setEditing(!editing)}>{editing ? "Cancel" : "Edit profile"}</button></div>
    {editing && <form className="panel" onSubmit={save}><h3>Edit candidate</h3>
      <div className="form-grid">{(["name","email","phone","city","state","industry","profession","specialty"] as const)
        .map(field => <label key={field}>{fieldLabel(field)}<input name={field} defaultValue={candidate[field] ?? ""}/></label>)}</div>
      <button className="primary">Save changes</button>
    </form>}
    <div className="resume-layout"><article className="resume-paper" aria-label="Candidate resume">
      <header className="resume-masthead"><h2>{candidateName(candidate)}</h2>
        {candidate.profession && <p className="resume-title">{candidate.profession}</p>}
        <address>{location && <span>{location}</span>}
          {candidate.email && <a href={"mailto:"+candidate.email}>{candidate.email}</a>}
          {candidate.phone && <a href={"tel:"+candidate.phone}>{candidate.phone.replace(/^(\d{3})(\d{3})(\d{4})$/, "($1) $2-$3")}</a>}
        </address>
        {candidate.years_experience != null && <p>{candidate.years_experience} years of experience</p>}
      </header>
      <ResumeSections profile={candidate.profile} />
      <details className="resume-original" onToggle={event => setShowText(event.currentTarget.open)}>
        <summary>Full extracted resume text</summary>
        {showText && (fullText.isPending ? <p>Loading resume text...</p> :
          fullText.isError ? <p role="alert">{fullText.error.message}</p> :
          fullText.data.sources.some(source => source.text) ? fullText.data.sources.filter(source => source.text).map((source,i,all) =>
            <section key={source.id}>{all.length > 1 && <h4>Document {i+1}</h4>}<pre>{source.text}</pre></section>)
          : <p>No extracted text is available for this candidate.</p>)}
      </details>
      {candidate.sources.filter(source => source.web_url?.startsWith("https://")).map((source,i,all) =>
        <p key={source.id}><a href={source.web_url!} target="_blank" rel="noreferrer">Open original resume{all.length > 1 && " "+(i+1)}</a></p>)}
    </article><aside aria-label="Recruiter tools">
      <section className="panel"><h3>Recruiter review</h3>
        <p>{[candidate.industry || "Unverified", candidate.profession || "Needs review", candidate.specialty].filter(Boolean).join(" \u00b7 ")}</p>
        {candidate.industry_origin && <p className="subtle">Industry source: {candidate.industry_origin}</p>}
        {typeof candidate.profile.previous_industry === "string" && <p>Industry history: {candidate.profile.previous_industry}</p>}
        {review.length > 0 && <details><summary>Fields to verify ({review.length})</summary>
          <ul className="review-fields">{review.map(key => <li key={key}>{fieldLabel(key)}</li>)}</ul></details>}
      </section><section className="panel"><h3>Recruitment actions</h3>
      <div className="search-row">
        <select aria-label="Job opening" value={jobId} onChange={(event) => setJobId(event.target.value)}><option value="">Select a job</option>
          {jobs.data?.map((job) => <option key={job.id} value={job.id}>{job.title}</option>)}</select>
        <button disabled={!jobId} onClick={() => void addToJob()}>Add to pipeline</button>
      </div>
      {canDelete && <button onClick={() => void removeCandidate()}>Delete candidate</button>}
      {feedback && <p role="status">{feedback}</p>}
    </section>
    </aside></div>
    <CandidateActivity id={id} />
  </div>;
}
