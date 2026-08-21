import { useState } from 'react'
import {
  Bar,
  BarChart,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api'
import { usePoll } from '../hooks'
import { money, shortDate } from '../format'
import { Card, CategoryBadge, Empty, ErrorNote } from '../components/ui'

// Validated fixed-order chart palette (dark surface #18181b):
// gasto=blue, acento=amber, ingreso=emerald, negativo=rose.
const C = { spend: '#3b82f6', accent: '#d97706', income: '#059669', negative: '#f43f5e' }
const AXIS = { fill: '#71717a', fontSize: 10 }
const TOOLTIP_STYLE = {
  background: '#18181b',
  border: '1px solid #3f3f46',
  borderRadius: 8,
  fontSize: 12,
}

function compact(cents: number): string {
  const v = cents / 100
  if (Math.abs(v) >= 1000) return `$${(v / 1000).toFixed(Math.abs(v) >= 10000 ? 0 : 1)}k`
  return `$${Math.round(v)}`
}

function LegendChips({ entries }: { entries: { label: string; color: string; dashed?: boolean }[] }) {
  return (
    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-zinc-400">
      {entries.map((e) => (
        <span key={e.label} className="inline-flex items-center gap-1.5">
          <span
            className="inline-block h-0.5 w-4 rounded-full"
            style={{
              background: e.dashed
                ? `repeating-linear-gradient(90deg, ${e.color} 0 3px, transparent 3px 6px)`
                : e.color,
              height: e.dashed ? 2 : 8,
              width: e.dashed ? 16 : 8,
              borderRadius: e.dashed ? 0 : 9999,
            }}
          />
          {e.label}
        </span>
      ))}
    </div>
  )
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string | null }) {
  return (
    <div className="rounded-xl border border-zinc-800/80 bg-zinc-900/60 p-4">
      <div className="text-xs font-medium uppercase tracking-wider text-zinc-500">{label}</div>
      <div className="mt-1 text-2xl font-bold tabular-nums">{value}</div>
      {sub && <div className="mt-0.5 text-xs text-zinc-500">{sub}</div>}
    </div>
  )
}

export default function Analisis() {
  const [merchantMonths, setMerchantMonths] = useState(3)
  const { data, error } = usePoll(() => api.analytics(merchantMonths), [merchantMonths])

  if (error) return <ErrorNote message={`No se pudo cargar el análisis: ${error}`} />
  if (!data) return <div className="py-10 text-center text-zinc-500">Cargando…</div>

  const monthly = data.months.map((m) => ({
    ...m,
    gasto: m.spend_cents / 100,
    ingreso: m.income_cents / 100,
    neto: m.net_cents / 100,
  }))
  const paceData = data.pace.current.map((c, i) => ({
    day: i + 1,
    actual: c / 100,
    anterior: (data.pace.previous[i] ?? data.pace.previous[data.pace.previous.length - 1]) / 100,
  }))
  const shownPace = data.pace.today_day
    ? paceData.map((p) => (p.day <= data.pace.today_day! ? p : { ...p, actual: null as unknown as number }))
    : paceData
  const maxMerchant = Math.max(1, ...data.top_merchants.map((m) => m.total_cents))
  const maxWeekday = Math.max(1, ...data.weekday_avg.map((w) => w.avg_spend_cents))

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-xl font-bold">Análisis</h1>
        <div className="text-sm text-zinc-400">{data.month_label}</div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" data-testid="analytics-kpis">
        <Stat
          label="Gasto promedio mensual"
          value={money(data.avg_monthly_spend_cents)}
          sub="meses completos con datos"
        />
        <Stat
          label="Tasa de ahorro"
          value={data.savings_rate_pct !== null ? `${data.savings_rate_pct}%` : '—'}
          sub="de tus ingresos registrados"
        />
        <Stat
          label={data.is_current_month ? 'Proyección de este mes' : `Gasto de ${data.month_label}`}
          value={money(
            data.projected_month_spend_cents ??
              data.months[data.months.length - 1]?.spend_cents ??
              0,
          )}
          sub={data.is_current_month ? 'al ritmo actual' : 'mes completo'}
        />
        <Stat
          label="Ahorro neto (periodo)"
          value={money(data.months.reduce((s, m) => s + m.net_cents, 0))}
          sub="últimos 12 meses"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Gasto vs ingresos · 12 meses">
          <div className="h-56" data-testid="chart-months">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthly} margin={{ top: 4, right: 4, bottom: 0, left: 4 }} barGap={2}>
                <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={{ stroke: '#3f3f46' }} />
                <YAxis tick={AXIS} tickLine={false} axisLine={false} width={48} tickFormatter={(v: number) => compact(v * 100)} />
                <Tooltip
                  cursor={{ fill: '#ffffff10' }}
                  contentStyle={TOOLTIP_STYLE}
                  formatter={(value, name) => [money(Math.round((value as number) * 100)), name === 'gasto' ? 'Gasto' : 'Ingresos']}
                />
                <Bar dataKey="gasto" fill={C.spend} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                <Bar dataKey="ingreso" fill={C.income} radius={[3, 3, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <LegendChips entries={[{ label: 'Gasto', color: C.spend }, { label: 'Ingresos', color: C.income }]} />
        </Card>

        <Card title="Ahorro neto por mes">
          <div className="h-56" data-testid="chart-net">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthly} margin={{ top: 4, right: 4, bottom: 0, left: 4 }}>
                <XAxis dataKey="label" tick={AXIS} tickLine={false} axisLine={{ stroke: '#3f3f46' }} />
                <YAxis tick={AXIS} tickLine={false} axisLine={false} width={48} tickFormatter={(v: number) => compact(v * 100)} />
                <ReferenceLine y={0} stroke="#52525b" />
                <Tooltip
                  cursor={{ fill: '#ffffff10' }}
                  contentStyle={TOOLTIP_STYLE}
                  formatter={(value) => [money(Math.round((value as number) * 100)), 'Neto']}
                />
                <Bar dataKey="neto" radius={[3, 3, 0, 0]} isAnimationActive={false}>
                  {monthly.map((m) => (
                    <Cell key={m.month} fill={m.neto >= 0 ? C.income : C.negative} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <LegendChips entries={[{ label: 'Ahorro', color: C.income }, { label: 'Déficit', color: C.negative }]} />
        </Card>
      </div>

      <Card title={`Ritmo de gasto acumulado · ${data.pace.current_label} vs ${data.pace.previous_label}`}>
        <div className="h-56" data-testid="chart-pace">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={shownPace} margin={{ top: 8, right: 12, bottom: 0, left: 4 }}>
              <XAxis dataKey="day" tick={AXIS} tickLine={false} axisLine={{ stroke: '#3f3f46' }} interval={4} />
              <YAxis tick={AXIS} tickLine={false} axisLine={false} width={52} tickFormatter={(v: number) => compact(v * 100)} />
              <Tooltip
                contentStyle={TOOLTIP_STYLE}
                labelFormatter={(d) => `Día ${d}`}
                formatter={(value, name) => [
                  money(Math.round((value as number) * 100)),
                  name === 'actual' ? data.pace.current_label : data.pace.previous_label,
                ]}
              />
              <Line type="monotone" dataKey="anterior" stroke="#71717a" strokeWidth={2} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
              <Line type="monotone" dataKey="actual" stroke={C.spend} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <LegendChips
          entries={[
            { label: data.pace.current_label, color: C.spend },
            { label: data.pace.previous_label, color: '#71717a', dashed: true },
          ]}
        />
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card
          title="Top comercios"
          actions={
            <div className="flex gap-1 text-xs">
              {[1, 3, 12].map((m) => (
                <button
                  key={m}
                  onClick={() => setMerchantMonths(m)}
                  className={`rounded px-2 py-0.5 ${
                    merchantMonths === m ? 'bg-zinc-700 text-zinc-100' : 'text-zinc-500 hover:bg-zinc-800'
                  }`}
                >
                  {m === 1 ? '1 mes' : `${m} meses`}
                </button>
              ))}
            </div>
          }
        >
          {data.top_merchants.length === 0 ? (
            <Empty>Sin gastos en el rango</Empty>
          ) : (
            <ul className="space-y-1.5" data-testid="top-merchants">
              {data.top_merchants.map((m) => (
                <li key={m.merchant} className="text-sm">
                  <div className="mb-0.5 flex items-baseline justify-between gap-2">
                    <span className="min-w-0 truncate text-zinc-300" title={m.merchant}>
                      {m.merchant.toLowerCase()}
                      <span className="ml-1 text-[10px] text-zinc-600">×{m.count}</span>
                    </span>
                    <span className="shrink-0 tabular-nums text-zinc-400">{money(m.total_cents)}</span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-zinc-800">
                    <div
                      className="h-full rounded-full"
                      style={{ width: `${(m.total_cents / maxMerchant) * 100}%`, background: C.spend }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="space-y-4">
          <Card title="Gasto promedio por día de la semana">
            <ul className="space-y-1.5" data-testid="weekday-chart">
              {data.weekday_avg.map((w) => (
                <li key={w.label} className="flex items-center gap-2 text-sm">
                  <span className="w-8 shrink-0 text-zinc-500">{w.label}</span>
                  <div className="h-3 flex-1 overflow-hidden rounded-full bg-zinc-800">
                    <div
                      className="h-full rounded-full"
                      style={{ width: `${(w.avg_spend_cents / maxWeekday) * 100}%`, background: C.spend }}
                    />
                  </div>
                  <span className="w-20 shrink-0 text-right tabular-nums text-zinc-400">
                    {money(w.avg_spend_cents)}
                  </span>
                </li>
              ))}
            </ul>
          </Card>

          <Card title={`Mayores gastos · últimos ${data.merchant_months === 1 ? 'mes' : `${data.merchant_months} meses`}`}>
            {data.largest.length === 0 ? (
              <Empty>Sin movimientos</Empty>
            ) : (
              <ul className="divide-y divide-zinc-800/60 text-sm" data-testid="largest-list">
                {data.largest.slice(0, 6).map((t) => (
                  <li key={t.id} className="flex items-center gap-2 py-1.5">
                    <span className="w-12 shrink-0 tabular-nums text-zinc-500">{shortDate(t.date)}</span>
                    <span className="min-w-0 flex-1 truncate" title={t.description}>
                      {t.description}
                    </span>
                    <span className="hidden max-w-36 md:inline">
                      <CategoryBadge category={t.category} />
                    </span>
                    <span className="shrink-0 tabular-nums">{money(t.amount_cents)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}
