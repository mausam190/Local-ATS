import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export default function StageChart({ data }: { data: {stage:string; count:number}[] }) {
  return <ResponsiveContainer width="100%" height={250}>
    <BarChart data={data}>
      <XAxis dataKey="stage" />
      <YAxis allowDecimals={false} />
      <Tooltip />
      <Bar dataKey="count" fill="#6966e9" radius={[4,4,0,0]} />
    </BarChart>
  </ResponsiveContainer>;
}
