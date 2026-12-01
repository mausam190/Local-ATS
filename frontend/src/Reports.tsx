import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

interface Report {
  candidates: number;
  jobs: {job_id:string; title:string; status:string; applications:number; time_to_fill_days:number|null}[];
  milestones: Record<string, number>;
  conversion: Record<string, number | null>;
  recruiter_activity: Record<string, number>;
}

export function Reports() {
  const report = useQuery({queryKey:["reports"], queryFn:() => api<Report>("/reports")});
  const data = report.data;
  return <>
    <header className="page-heading"><div><h2>Recruitment reports</h2>
      <p>Review pipeline milestones and job progress.</p></div>
      <div className="tabs"><a href="/api/reports/export?format=csv">Download CSV</a>
        <a href="/api/reports/export?format=xlsx">Download Excel</a></div></header>
    {report.isPending && <p role="status">Loading reports…</p>}
    {report.isError && <p role="alert">{report.error.message}</p>}
    {data && <>
      <div className="metrics">{Object.entries(data.milestones).map(([name,count]) =>
        <section key={name} className="metric"><h3 className="capitalize">{name}</h3><strong>{count}</strong></section>)}</div>
      <section className="panel"><h3>Job progress</h3><div className="table-wrap">
        <table><thead><tr><th>Job</th><th>Status</th><th>Applications</th><th>Time to fill</th></tr></thead>
        <tbody>{data.jobs.map((job) => <tr key={job.job_id}><td>{job.title}</td>
          <td>{job.status.replace("_", " ")}</td><td>{job.applications}</td>
          <td>{job.time_to_fill_days === null ? "—" : job.time_to_fill_days + " days"}</td></tr>)}</tbody></table>
        {!data.jobs.length && <p className="empty">No jobs to report.</p>}</div>
      </section>
      <div className="overview-grid">
        <section className="panel"><h3>Conversion rates</h3><dl>
          {Object.entries(data.conversion).map(([name,rate]) => <div key={name}>
            <dt>{name.replaceAll("_"," ")}</dt><dd>{rate === null ? "—" : Math.round(rate*100) + "%"}</dd>
          </div>)}</dl></section>
        <section className="panel"><h3>Recruiter activity</h3>
          {!Object.keys(data.recruiter_activity).length && <p className="empty">No activity recorded.</p>}
          <dl>{Object.entries(data.recruiter_activity).map(([email,count]) =>
            <div key={email}><dt>{email}</dt><dd>{count} events</dd></div>)}</dl></section>
      </div>
    </>}
  </>;
}
