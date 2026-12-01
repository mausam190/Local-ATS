import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type { FormEvent } from "react";
import { api } from "./api";

interface ActivityView {
  notes: {id:string; body:string; due_at:string|null; created_at:string}[];
  events: {id:string; kind:string; created_at:string}[];
}

export function CandidateActivity({id}: {id:string}) {
  const activity = useQuery({queryKey:["activity",id],
    queryFn:() => api<ActivityView>("/candidates/" + id + "/activity")});
  const [error,setError] = useState("");
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    const due = String(fields.get("due_at") || "");
    try {
      await api("/candidates/" + id + "/notes", {method:"POST",
        body:JSON.stringify({body:fields.get("body"),due_at:due ? new Date(due).toISOString() : null})});
      form.reset(); setError(""); await activity.refetch();
    } catch (error) { setError((error as Error).message); }
  }
  return <>
    <section className="panel"><h3>Notes and reminders</h3>
      <form onSubmit={(event) => void submit(event)}>
        <label>Note<textarea name="body" rows={3} required maxLength={10000} /></label>
        <label>Reminder date<input type="datetime-local" name="due_at" /></label>
        <button type="submit">Add note</button>
      </form>
      {error && <p role="alert">{error}</p>}
      {activity.isError && <p role="alert">{activity.error.message}</p>}
      {activity.data?.notes.map((note) => <article key={note.id} className="list-row">
        <p>{note.body}</p>{note.due_at && <time dateTime={note.due_at}>{new Date(note.due_at).toLocaleString()}</time>}
      </article>)}
    </section>
    <section className="panel"><h3>Activity</h3>
      {activity.data?.events.map((event) => <div className="list-row" key={event.id}>
        <span>{event.kind.replaceAll("_"," ")}</span>
        <time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time>
      </div>)}
      {activity.data?.events.length === 0 && <p className="empty">No activity yet.</p>}
    </section>
  </>;
}
