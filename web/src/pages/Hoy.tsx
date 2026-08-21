import { Link } from 'react-router-dom'
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api'
import { usePoll } from '../hooks'
import { money, pct, shortDate } from '../format'
import { Card, CategoryBadge, Empty, ErrorNote, Money, SourceBadge } from '../components/ui'

const FALLBACK_COLORS = ['#34d399', '#60a5fa', '#f59e0b', '#f472b6', '#a78bfa']

function Stat({
  label,
  value,
  sub,
  tone = 'default',
}: {
  label: string
  value: string
  sub?: string | null
  tone?: 'default' | 'accent' | 'warn'
}) {
  return (
    <div className="rounded-xl border border-zinc-800/80 bg-zinc-900/60 p-4">
      <div className="text-xs font-medium uppercase tracking-wider text-zinc-500">{label}</div>
      <div
        className={`mt-1 text-2xl font-bold tabular-nums ${
          tone === 'accent' ? 'text-emerald-400' : tone === 'warn' ? 'text-amber-300' : ''
        }`}
      >
        {value}
      </div>
      {sub && <div className="mt-0.5 text-xs text-zinc-500">{sub}</div>}
    </div>
  )
}

export default function Hoy() {
  const { data, error } = usePoll(() => api.summary(), [])

  if (error) return <ErrorNote message={`No se pudo cargar el resumen: ${error}`} />
  if (!data) return <div className="py-10 text-center text-zinc-500">Cargando…</div>

  const delta = pct(data.total_spend_cents, data.previous_spend_cents)
  const chartData = data.daily_spend.map((d) => ({
    day: parseInt(d.date.slice(8), 10),
    spend: d.spend_cents / 100,
    date: d.date,
  }))
  const donut = data.top_categories.map((c, i) => ({
    ...c,
    value: c.spend_cents,
    fill: c.color ?? FALLBACK_COLORS[i % FALLBACK_COLORS.length],
  }))

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-xl font-bold">Hoy / Este mes</h1>
        <div className="text-sm text-zinc-400">
          {data.month_label}
          {!data.is_current_month && (
            <span className="ml-2 rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] uppercase tracking-wide text-zinc-400">
              último mes con datos
            </span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat
          label={`Gastado en ${data.month_label}`}
          value={money(data.total_spend_cents)}
          sub={delta ? `${delta} vs ${data.previous_month_label}` : null}
        />
        <Stat
          label={data.previous_month_label}
          value={money(data.previous_spend_cents)}
          sub="mes anterior"
        />
        <Stat label="Ingresos" value={money(data.total_income_cents)} tone="accent" />
        <Link to="/transacciones?sin_categoria=1" className="block">
          <Stat
            label="Sin categorizar"
            value={String(data.uncategorized_count)}
            sub="clic para revisar →"
            tone={data.uncategorized_count > 0 ? 'warn' : 'default'}
          />
        </Link>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title={`Gasto diario · ${data.month_label}`} className="lg:col-span-2">
          <div className="h-56" data-testid="daily-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 4, right: 4, bottom: 0, left: 4 }}>
                <XAxis
                  dataKey="day"
                  tick={{ fill: '#71717a', fontSize: 10 }}
                  tickLine={false}
                  axisLine={{ stroke: '#3f3f46' }}
                  interval={2}
                />
                <YAxis
                  tick={{ fill: '#71717a', fontSize: 10 }}
                  tickLine={false}
                  axisLine={false}
                  width={52}
                  tickFormatter={(v: number) => `$${v >= 1000 ? `${(v / 1000).toFixed(1)}k` : v}`}
                />
                <Tooltip
                  cursor={{ fill: '#ffffff10' }}
                  contentStyle={{
                    background: '#18181b',
                    border: '1px solid #3f3f46',
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                  labelFormatter={(_: unknown, payload) =>
                    payload?.[0] ? shortDate((payload[0].payload as { date: string }).date) : ''
                  }
                  formatter={(value) => [money(Math.round((value as number) * 100)), 'Gasto']}
                />
                <Bar dataKey="spend" fill="#34d399" radius={[3, 3, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card title="Top 5 categorías">
          {donut.length === 0 ? (
            <Empty>Sin gastos este mes</Empty>
          ) : (
            <div className="flex flex-col items-center gap-2">
              <div className="h-36 w-full" data-testid="donut-chart">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={donut}
                      dataKey="value"
                      nameKey="name"
                      innerRadius="62%"
                      outerRadius="95%"
                      paddingAngle={2}
                      stroke="none"
                      isAnimationActive={false}
                    >
                      {donut.map((entry) => (
                        <Cell key={entry.id} fill={entry.fill} />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{
                        background: '#18181b',
                        border: '1px solid #3f3f46',
                        borderRadius: 8,
                        fontSize: 12,
                      }}
                      formatter={(value, name) => [money(value as number), name as string]}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <ul className="w-full space-y-1 text-sm">
                {donut.map((c) => (
                  <li key={c.id} className="flex items-center justify-between gap-2">
                    <span className="flex min-w-0 items-center gap-1.5">
                      <span
                        className="h-2 w-2 shrink-0 rounded-full"
                        style={{ background: c.fill }}
                      />
                      <span className="truncate text-zinc-300">
                        {c.icon} {c.name}
                      </span>
                    </span>
                    <span className="tabular-nums text-zinc-400">{money(c.spend_cents)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Card>
      </div>

      <Card
        title="Últimos movimientos"
        actions={
          <Link to="/transacciones" className="text-xs text-emerald-400 hover:underline">
            ver todos →
          </Link>
        }
      >
        {data.recent.length === 0 ? (
          <Empty>
            Aún no hay movimientos.
            <Link to="/importar" className="text-emerald-400 hover:underline">
              Importa tu primer estado de cuenta →
            </Link>
          </Empty>
        ) : (
          <ul className="divide-y divide-zinc-800/60" data-testid="recent-list">
            {data.recent.map((t) => (
              <li key={t.id} className="flex items-center gap-3 py-2 text-sm">
                <span className="w-14 shrink-0 tabular-nums text-zinc-500">
                  {shortDate(t.date)}
                </span>
                <span className="min-w-0 flex-1 truncate" title={t.description}>
                  {t.description}
                </span>
                <span className="hidden shrink-0 text-[10px] uppercase tracking-wide text-zinc-600 sm:inline">
                  {t.account.bank === 'amex' ? 'AMEX' : 'Santander'} ·{t.account.last4}
                </span>
                <span className="hidden sm:inline">
                  <SourceBadge source={t.source} />
                </span>
                <span className="hidden max-w-40 md:inline">
                  <CategoryBadge category={t.category} />
                </span>
                <span className="w-24 shrink-0 text-right">
                  <Money cents={t.amount_cents} />
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
