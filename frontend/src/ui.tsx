import { useId, type ReactNode } from 'react'
import { CircleAlert, CircleCheck, CircleHelp, LoaderCircle } from 'lucide-react'
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt, title } from './model'

export const colors = ['#6699ff', '#46ddc6', '#e4b365', '#be9bfa'] as const
export function Panel({ title: name, note, aside, children, className = '' }: { title: string; note?: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={`panel ${className}`}><div className="panel-head"><div><h2>{name}</h2>{note && <p>{note}</p>}</div>{aside}</div>{children}</section>
}

export function Tag({ children, tone = 'neutral' }: { children: ReactNode; tone?: string }) {
  return <span className={`tag ${tone}`}>{children}</span>
}

export function Status({ status }: { status: string }) {
  const ok = ['predicted', 'predicted_pass', 'pass', 'HOLD'].includes(status)
  const bad = ['fail', 'failed', 'predicted_failure', 'NO-GO', 'guard_termination'].includes(status)
  const warn = ['ABSTAIN', 'non_identifiable', 'insufficient_data', 'insufficient', 'unknown', 'excluded'].includes(status)
  const Icon = ok ? CircleCheck : bad ? CircleAlert : CircleHelp
  return <Tag tone={ok ? 'teal' : bad ? 'red' : warn ? 'amber' : 'neutral'}><Icon size={12}/>{title(status)}</Tag>
}

export function Notice({ children, tone = 'info' }: { children: ReactNode; tone?: 'info' | 'error' | 'warning' }) {
  return <div className={`notice ${tone}`} role={tone === 'error' ? 'alert' : 'status'}><CircleAlert size={17}/><div>{children}</div></div>
}

export function Busy({ children = 'Computing forecast…' }: { children?: ReactNode }) {
  return <span className="busy" role="status"><LoaderCircle size={16}/>{children}</span>
}

export type ChartRow = Record<string, number | string | null>
export type Series = { key: string; name: string; color: string; dash?: string }
export function Chart({ data, series, unit, x = 'n', xLabel = 'Concurrent agents', refValue, selected, sync, height = 230, regions }: {
  data: ChartRow[]; series: Series[]; unit: string; x?: string; xLabel?: string; refValue?: number | null; selected?: number | null; sync?: string; height?: number;
  regions?: { from: number; to: number; name: string; color: string }[]
}) {
  const id = useId()
  const has = data.some(row => series.some(s => typeof row[s.key] === 'number'))
  if (!has) return <div className="chart-empty"><CircleHelp size={21}/><p>No supported values for this metric.</p></div>
  return <div className="chart-wrap">
    {regions && <div className="phase-strip" aria-label="Capacity regimes">{regions.map(r => <span key={r.name} style={{ borderColor: r.color, flex: r.to - r.from }}>{r.name}</span>)}</div>}
    <div className="chart-body" style={{ height }} role="group" aria-label={`${unit} by ${xLabel}`}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <LineChart data={data} syncId={sync} margin={{ top: 9, right: 16, bottom: 5, left: 0 }} accessibilityLayer>
          <CartesianGrid vertical={false} stroke="var(--grid)" strokeDasharray="3 4"/>
          <XAxis dataKey={x} type={data.every(r => typeof r[x] === "number") ? "number" : "category"} domain={["dataMin","dataMax"]} ticks={data.every(r => typeof r[x] === "number") ? data.map(r => Number(r[x])) : undefined} allowDecimals={false} stroke="var(--axis)" tickLine={false} tickMargin={9} tick={{ fontSize: 11 }} padding={{ left: 7, right: 7 }}/>
          <YAxis stroke="var(--axis)" axisLine={false} tickLine={false} tick={{ fontSize: 11 }} tickMargin={6} width={42} domain={[0, 'auto']} allowDecimals={false}/>
          <Tooltip cursor={{ stroke: 'var(--axis)', strokeDasharray: '3 4' }} contentStyle={{ background: 'var(--raised)', border: '1px solid var(--line)', borderRadius: 8, color: 'var(--text)', fontSize: 12 }} labelStyle={{ color: 'var(--text)' }} formatter={(value) => [`${fmt(Number(value), 2)} ${unit}`, undefined]} labelFormatter={v => `${xLabel} · ${v}`}/>
          {series.length > 1 && <Legend height={25} verticalAlign="top" align="right" wrapperStyle={{fontSize: 10}} iconType="plainline"/>}
          {refValue != null && <ReferenceLine y={refValue} stroke={colors[2]} strokeDasharray="6 4" ifOverflow="extendDomain" label={{ value: `SLO ${refValue} ${unit}`, fill: colors[2], fontSize: 10, position: 'insideTopRight' }}/>}
          {selected != null && data.some(d => d[x] === selected) && <ReferenceLine x={selected} stroke="var(--axis)" strokeDasharray="3 4"/>}
          {series.map(s => <Line id={`${id}-${s.key}`} key={s.key} type="linear" dataKey={s.key} name={s.name} stroke={s.color} strokeWidth={2} strokeDasharray={s.dash} dot={{ r: 3, strokeWidth: 2, fill: 'var(--panel)' }} activeDot={{ r: 5 }} isAnimationActive={false} connectNulls={false}/>)}
        </LineChart>
      </ResponsiveContainer>
    </div>
    <div className="chart-caption"><span>{xLabel}</span><span>Discrete points · gaps are untested or unavailable</span></div>
  </div>
}

export function Table({ headers, rows, caption }: { headers: string[]; rows: ReactNode[][]; caption?: string }) {
  return <div className="table-scroll"><table>{caption && <caption className="sr-only">{caption}</caption>}<thead><tr>{headers.map((h, i) => <th key={i} scope="col">{h}</th>)}</tr></thead>
    <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => j === 0 ? <th scope="row" key={j}>{c}</th> : <td key={j}>{c}</td>)}</tr>)}</tbody></table></div>
}
