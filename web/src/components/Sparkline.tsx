import { Line, LineChart, ResponsiveContainer, YAxis } from "recharts";

/** Tiny, chrome-free trend line. Decorative unless `label` given. */
export function Sparkline({ data, height = 32, label, color = "var(--c-1)" }: { data: number[]; height?: number; label?: string; color?: string }) {
  const pts = data.map((v, i) => ({ i, v }));
  return (
    <div style={{ height }} className="w-full" role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={pts} margin={{ top: 4, right: 4, bottom: 4, left: 4 }}>
          <YAxis hide domain={["dataMin", "dataMax"]} />
          <Line type="monotone" dataKey="v" stroke={color} strokeWidth={2} dot={false} isAnimationActive={false} strokeLinecap="round" />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
