import { DndContext, useDraggable, useDroppable } from "@dnd-kit/core";
import type { DragEndEvent } from "@dnd-kit/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type { FormEvent } from "react";
import { Button } from "./components/ui/button";
import { api, candidateName } from "./api";
import type { Application, Candidate, Requirement, Stage, Vacancy } from "./api";

interface Match { candidate: Candidate; score: number;
  requirements: (Requirement & { status: string; evidence: string | null })[] }

export function Jobs({initialJob, openCandidate}: {initialJob?: string; openCandidate: (id: string) => void}) {
  const [jobId, setJobId] = useState(initialJob || "");
  const [view, setView] = useState<"pipeline" | "matches">("pipeline");
  const [editing, setEditing] = useState(false);
  const jobs = useQuery({queryKey: ["jobs"], queryFn: () => api<Vacancy[]>("/jobs")});
  const job = jobs.data?.find((item) => item.id === jobId);

  if (editing) return <JobForm job={job} close={() => setEditing(false)} done={(id) => {
    void jobs.refetch();
    setJobId(id);
    setEditing(false);
  }} />;
  if (job) return <>
    <button onClick={() => setJobId("")}>Back to jobs</button>
    <header className="page-heading"><div><h2>{job.title}</h2><p>{job.location || job.status}</p></div>
      <button onClick={() => setEditing(true)}>Edit job</button></header>
    <div className="tabs"><button aria-pressed={view === "pipeline"} onClick={() => setView("pipeline")}>Pipeline</button>
      <button aria-pressed={view === "matches"} onClick={() => setView("matches")}>Candidate matches</button></div>
    {view === "pipeline" ? <Pipeline job={job} openCandidate={openCandidate} /> : <Matches job={job} openCandidate={openCandidate} />}
  </>;

  return <>
    <header className="page-heading"><div><h2>Job openings</h2><p>Manage vacancies and review their pipelines.</p></div>
      <Button onClick={() => setEditing(true)}>New job</Button></header>
    <section className="panel">
      {jobs.isPending && <p role="status">Loading jobs…</p>}
      {jobs.isError && <p role="alert">{jobs.error.message}</p>}
      {jobs.data?.length === 0 && <p className="empty">Create a job to start tracking candidates.</p>}
      {jobs.data?.map((item) => <div className="list-row" key={item.id}>
        <div><button className="link" onClick={() => setJobId(item.id)}>{item.title}</button>
          <p className="subtle">{item.location || "Location pending"}</p></div>
        <span className="count">{item.status.replace("_", " ")}</span>
      </div>)}
    </section>
  </>;
}

function JobForm({job, close, done}: {job?: Vacancy; close: () => void; done: (id: string) => void}) {
  const [feedback, setFeedback] = useState("");
  const [pending, setPending] = useState(false);
  const [description, setDescription] = useState(job?.description || "");
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    const requirements = (["required","preferred"] as const).flatMap((section) => String(data[section])
      .split("\n").map((text) => text.trim()).filter(Boolean).map((text) => ({text, mandatory: section === "required"})));
    delete data.required;
    delete data.preferred;
    setPending(true);
    try {
      const saved = await api<Vacancy>(job ? "/jobs/" + job.id : "/jobs", {
        method: job ? "PUT" : "POST", body: JSON.stringify({...data, deadline: data.deadline || null, requirements}),
      });
      done(saved.id);
    } catch (error) { setFeedback((error as Error).message); }
    finally { setPending(false); }
  }

  return <>
    <header className="page-heading"><h2>{job ? "Edit job" : "New job"}</h2></header>
    <form className="panel" onSubmit={(event) => void save(event)}>
      <div className="form-grid">
        <label>Title<input name="title" required defaultValue={job?.title} /></label>
        <label>Location<input name="location" defaultValue={job?.location ?? ""} /></label>
        <label>Status<select name="status" defaultValue={job?.status || "active"}>
          <option value="active">Active</option><option value="on_hold">On hold</option>
          <option value="closed">Closed</option><option value="archived">Archived</option>
        </select></label>
        {(["pay_rate","shift","contract_duration","deadline","client","facility"] as const).map((field) =>
          <label key={field}>{field.replaceAll("_"," ")}<input name={field}
            type={field === "deadline" ? "date" : "text"}
            defaultValue={(job as (Vacancy & Partial<Record<typeof field,string>>) | undefined)?.[field] ?? ""} /></label>)}
      </div>
      <label>Job description<textarea name="description" rows={6} value={description}
        onChange={(event) => setDescription(event.target.value)} /></label>
      <label>Load a text job description<input type="file" accept=".txt,.md"
        onChange={(event) => { const file = event.target.files?.[0]; if (file) void file.text().then(setDescription); }} /></label>
      <div className="form-grid">
        <label>Mandatory qualifications<textarea name="required" rows={4} placeholder="One per line"
          defaultValue={job?.requirements.filter((rule) => rule.mandatory).map((rule) => rule.text).join("\n")} /></label>
        <label>Preferred qualifications<textarea name="preferred" rows={4} placeholder="One per line"
          defaultValue={job?.requirements.filter((rule) => !rule.mandatory).map((rule) => rule.text).join("\n")} /></label>
      </div>
      <div className="tabs"><Button disabled={pending}>Save job</Button>
        <button type="button" onClick={close}>Cancel</button></div>
      {feedback && <p role="alert">{feedback}</p>}
    </form>
  </>;
}

function Pipeline({job,openCandidate}: {job: Vacancy; openCandidate: (id: string) => void}) {
  const stages = useQuery({queryKey: ["pipeline",job.id], queryFn: () => api<Stage[]>("/jobs/" + job.id + "/pipeline")});
  const [feedback,setFeedback] = useState("");
  async function move(application: string, stage: string) {
    try {
      await api("/jobs/" + job.id + "/applications/" + application,
        {method:"PATCH", body:JSON.stringify({stage_id:stage})});
      await stages.refetch();
    } catch (error) { setFeedback((error as Error).message); }
  }
  function dragEnded(event: DragEndEvent) {
    if (event.over) void move(String(event.active.id),String(event.over.id));
  }
  async function addStage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    try {
      await api("/jobs/" + job.id + "/stages",
        {method:"POST", body:JSON.stringify(Object.fromEntries(new FormData(form)))});
      form.reset();
      await stages.refetch();
    } catch (error) { setFeedback((error as Error).message); }
  }
  return <section>
    <form className="search-row" onSubmit={(event) => void addStage(event)}>
      <input aria-label="New stage name" name="name" maxLength={120} placeholder="New stage name" required />
      <button>Add stage</button>
    </form>
    {feedback && <p role="alert">{feedback}</p>}
    {stages.isPending && <p role="status">Loading pipeline…</p>}
    {stages.isError && <p role="alert">{stages.error.message}</p>}
    <DndContext onDragEnd={dragEnded}><div className="board">
      {stages.data?.map((stage) => <PipelineColumn key={stage.id} stage={stage}>
        {stage.applications.map((application) => <PipelineCard key={application.id} application={application}
          openCandidate={openCandidate} stages={stages.data ?? []} current={stage.id} move={move} jobId={job.id} refresh={() => stages.refetch()} />)}
      </PipelineColumn>)}</div></DndContext>
  </section>;
}

function PipelineColumn({stage, children}: {stage: Stage; children: React.ReactNode}) {
  const drop = useDroppable({id:stage.id});
  return <section ref={drop.setNodeRef} className={"stage" + (drop.isOver ? " stage-target" : "")}>
    <header><h3>{stage.name}</h3><span>{stage.applications.length}</span></header>{children}
    {!stage.applications.length && <p className="subtle">No candidates</p>}
  </section>;
}

function PipelineCard({application, openCandidate, stages, current, move, jobId, refresh}: {
  application: Application; openCandidate: (id: string) => void; stages: Stage[];
  current: string; move: (id: string, stage: string) => Promise<void>;
  jobId: string; refresh: () => Promise<unknown>;
}) {
  const drag = useDraggable({id:application.id});
  const offset = drag.transform;
  const [feedback,setFeedback] = useState("");
  async function schedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const date = String(new FormData(event.currentTarget).get("when") || "");
    try {
      await api("/jobs/" + jobId + "/applications/" + application.id + "/interview",{
        method:"PATCH",body:JSON.stringify({interview_at: date ? new Date(date).toISOString() : null}),
      });
      setFeedback("Interview updated.");
      await refresh();
    } catch (error) { setFeedback((error as Error).message); }
  }
  return <div ref={drag.setNodeRef} className="stage-card" style={offset
    ? {transform:`translate(${offset.x}px, ${offset.y}px)`,position:"relative",zIndex:2} : undefined}>
    <button className="link" onClick={() => openCandidate(application.candidate.id)}>{candidateName(application.candidate)}</button>
    <button type="button" className="drag" {...drag.listeners} {...drag.attributes} aria-label="Drag candidate">⠿</button>
    <p className="subtle">{application.candidate.specialty || application.candidate.profession}</p>
    <select aria-label={"Stage for " + candidateName(application.candidate)} value={current}
      onChange={(event) => void move(application.id,event.target.value)}>
      {stages.map((stage) => <option key={stage.id} value={stage.id}>{stage.name}</option>)}</select>
    <details className="interview-card"><summary>Interview</summary>
      {application.interview_at && <p>{new Date(application.interview_at).toLocaleString()}</p>}
      <form onSubmit={(event) => void schedule(event)}>
        <label>Date and time<input type="datetime-local" name="when" /></label>
        <button type="submit">Save interview</button>
        {feedback && <p role="status">{feedback}</p>}
      </form>
    </details>
  </div>;
}

function Matches({job,openCandidate}: {job: Vacancy; openCandidate: (id: string) => void}) {
  const matches = useQuery({queryKey:["matches",job.id], queryFn: () => api<Match[]>("/jobs/" + job.id + "/matches")});
  return <section className="panel"><h3>Match evidence</h3>
    {matches.isPending && <p role="status">Reviewing candidate evidence…</p>}
    {matches.isError && <p role="alert">{matches.error.message}</p>}
    {matches.data?.length === 0 && <p className="empty">No supported matches were found.</p>}
    {matches.data?.map((match) => <details key={match.candidate.id}>
      <summary>{candidateName(match.candidate)} · Score {match.score}</summary>
      <button className="link" onClick={() => openCandidate(match.candidate.id)}>Open profile</button>
      <ul>{match.requirements.map((rule,index) => <li key={index}>
        <strong>{rule.text}</strong> · {rule.mandatory ? "Mandatory" : "Preferred"} · {rule.status}
        {rule.evidence && <blockquote>{rule.evidence}</blockquote>}
      </li>)}</ul>
      <ScreenCandidate jobId={job.id} candidateId={match.candidate.id} />
    </details>)}
  </section>;
}


interface Screening {
  findings: {kind:string; evidence:string[]}[];
  questions: {question:string; strong:string; weak:string}[];
  summary: {supported:string[]; verify:string[]};
}

function ScreenCandidate({jobId,candidateId}: {jobId:string; candidateId:string}) {
  const [open,setOpen] = useState(false);
  const [feedback,setFeedback] = useState("");
  const screening = useQuery({queryKey:["screen",jobId,candidateId],
    queryFn:() => api<Screening>("/jobs/" + jobId + "/screen/" + candidateId), enabled:open});

  async function override(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await api("/jobs/" + jobId + "/matches/" + candidateId + "/override",{
        method:"POST",body:JSON.stringify(Object.fromEntries(new FormData(event.currentTarget))),
      });
      setFeedback("Override recorded.");
    } catch (error) { setFeedback((error as Error).message); }
  }

  return <div>
    <button onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Hide screening" : "Open screening"}</button>
    {open && <div className="screening">
      {screening.isPending && <p role="status">Loading resume audit…</p>}
      {screening.isError && <p role="alert">{screening.error.message}</p>}
      {screening.data && <>
        <h4>Resume audit</h4>
        {screening.data.findings.length === 0 && <p>No timeline or evidence flags were found.</p>}
        <ul>{screening.data.findings.map((finding,index) => <li key={index}>
          {finding.kind}<blockquote>{finding.evidence.join(" · ")}</blockquote></li>)}</ul>
        <h4>Screening questions</h4>
        {screening.data.questions.map((question,index) => <details key={index}>
          <summary>{question.question}</summary>
          <p><strong>Strong answer</strong> {question.strong}</p>
          <p><strong>Weak answer</strong> {question.weak}</p>
        </details>)}
        <h4>Submission summary</h4>
        <p>Supported qualifications {screening.data.summary.supported.join(", ") || "None documented"}</p>
        <p>Verify with candidate {screening.data.summary.verify.join(", ") || "No outstanding items"}</p>
      </>}
      <form onSubmit={(event) => void override(event)}>
        <div className="form-grid">
          <label>Recruiter assessment<select name="assessment">
            <option value="recommended">Recommended</option><option value="hold">Hold for review</option>
            <option value="not_recommended">Not recommended</option>
          </select></label>
          <label>Reason<input name="reason" required maxLength={2000} /></label>
        </div>
        <button type="submit">Record override</button>
        {feedback && <p role="status">{feedback}</p>}
      </form>
    </div>}
  </div>;
}
