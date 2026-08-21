import { useEffect, useState } from 'react'
import { api, type BudgetsOverview } from '../api'
import { usePoll } from '../hooks'
import { money } from '../format'
import { Card, Empty, ErrorNote } from '../components/ui'

// Status colors (validated on dark): always paired with a % label, never alone.
const STATUS = { good: '#059669', warn: '#d97706', over: '#f43f5e' }

const inputClass =
  'w-28 rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-right text-sm tabular-nums text-zinc-200 placeholder-zinc-600 focus:border-emerald-500/60 focus:outline-none'

function pesosToCents(raw: string): number | null {
  const clean = raw.replace(/[$,\s]/g, '')
  if (!clean) return null
  const value = Number(clean)
  return Number.isFinite(value) && value > 0 ? Math.round(value * 100) : null
}

function statusColor(fraction: number): string {
  if (fraction > 1) return STATUS.over
  if (fraction >= 0.8) return STATUS.warn
  return STATUS.good
}

function ProgressBar({
  fraction,
  projectedFraction,
}: {
  fraction: number
  projectedFraction: number | null
}) {
  const width = Math.min(1, fraction) * 100
  return (
    <div className="relative h-2.5 flex-1 overflow-hidden rounded-full bg-zinc-800">
      <div
        className="h-full rounded-full"
        style={{ width: `${width}%`, background: statusColor(fraction) }}
      />
      {projectedFraction !== null && projectedFraction > fraction && (
        <div
          className="absolute top-0 h-full w-0.5 bg-zinc-400"
          style={{ left: `${Math.min(0.99, projectedFraction) * 100}%` }}
          title="proyección a fin de mes"
        />
      )}
    </div>
  )
}

function BudgetRow({
  item,
  overview,
  onSaved,
}: {
  item: BudgetsOverview['items'][number]
  overview: BudgetsOverview
  onSaved: () => void
}) {
  const [draft, setDraft] = useState(
    item.monthly_cents !== null ? String(item.monthly_cents / 100) : '',
  )
  useEffect(() => {
    setDraft(item.monthly_cents !== null ? String(item.monthly_cents / 100) : '')
  }, [item.monthly_cents])

  async function save(cents: number | null) {
    await api.putBudget(item.category.id, cents)
    onSaved()
  }

  const budget = item.monthly_cents
  const fraction = budget ? item.spent_cents / budget : 0
  const runRate = overview.days_elapsed
    ? (item.spent_cents / overview.days_elapsed) * overview.days_in_month
    : item.spent_cents
  const projectedFraction =
    budget && overview.is_current_month ? runRate / budget : null

  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2" data-testid={`budget-row-${item.category.id}`}>
      <span className="flex w-44 min-w-0 shrink-0 items-center gap-1.5 text-sm">
        <span aria-hidden>{item.category.icon}</span>
        <span className="truncate">{item.category.name}</span>
      </span>
      <span className="flex shrink-0 items-center gap-1">
        <input
          className={inputClass}
          placeholder="sin límite"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={() => {
            const cents = pesosToCents(draft)
            if (cents !== (item.monthly_cents ?? null)) void save(cents)
          }}
          onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
          data-testid={`budget-input-${item.category.id}`}
        />
        {item.avg3m_cents > 0 && (
          <button
            className="rounded px-1.5 py-0.5 text-[10px] text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300"
            title={`promedio 3 meses: ${money(item.avg3m_cents)}`}
            onClick={() => void save(Math.ceil(item.avg3m_cents / 100) * 100)}
          >
            prom. {money(item.avg3m_cents)}
          </button>
        )}
      </span>
      <div className="flex min-w-40 flex-1 items-center gap-2">
        {budget ? (
          <>
            <ProgressBar fraction={fraction} projectedFraction={projectedFraction} />
            <span
              className="w-24 shrink-0 text-right text-xs tabular-nums"
              style={{ color: statusColor(fraction) }}
            >
              {Math.round(fraction * 100)}% · {money(item.spent_cents)}
            </span>
          </>
        ) : (
          <span className="w-full text-right text-xs tabular-nums text-zinc-500">
            gastado: {money(item.spent_cents)}
          </span>
        )}
      </div>
    </li>
  )
}

export default function Presupuesto() {
  const { data, error, reload } = usePoll(() => api.budgets(), [])
  const [goalDraft, setGoalDraft] = useState('')
  const [goalLoaded, setGoalLoaded] = useState(false)

  useEffect(() => {
    if (data && !goalLoaded) {
      setGoalDraft(data.savings_goal_cents !== null ? String(data.savings_goal_cents / 100) : '')
      setGoalLoaded(true)
    }
  }, [data, goalLoaded])

  if (error) return <ErrorNote message={`No se pudo cargar el presupuesto: ${error}`} />
  if (!data) return <div className="py-10 text-center text-zinc-500">Cargando…</div>

  const net = data.month_income_cents - data.month_spend_cents
  const goal = data.savings_goal_cents
  const goalFraction = goal ? Math.max(0, net) / goal : null
  const totals = data.totals
  const totalsFraction = totals.budget_cents
    ? totals.spent_budgeted_cents / totals.budget_cents
    : 0

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-xl font-bold">Presupuesto</h1>
        <div className="text-sm text-zinc-400">
          {data.month_label}
          {data.is_current_month && (
            <span className="ml-2 text-xs text-zinc-500">
              día {data.days_elapsed} de {data.days_in_month}
            </span>
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Meta de ahorro mensual" data-testid="savings-goal-card">
          <div className="flex items-center gap-2">
            <span className="text-zinc-500">$</span>
            <input
              className={`${inputClass} w-36 text-left`}
              placeholder="p. ej. 20,000"
              value={goalDraft}
              onChange={(e) => setGoalDraft(e.target.value)}
              data-testid="savings-goal-input"
            />
            <button
              className="rounded-lg bg-emerald-600 px-3 py-1 text-sm font-medium text-white hover:bg-emerald-500"
              onClick={async () => {
                await api.putSavingsGoal(pesosToCents(goalDraft))
                reload()
              }}
              data-testid="savings-goal-save"
            >
              Guardar
            </button>
          </div>
          <div className="mt-3 space-y-1 text-sm">
            <div className="flex justify-between">
              <span className="text-zinc-500">Ahorro de {data.month_label}</span>
              <span className={`tabular-nums ${net >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                {money(net)}
              </span>
            </div>
            {goal !== null && goalFraction !== null && (
              <>
                <div className="h-2.5 overflow-hidden rounded-full bg-zinc-800">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${Math.min(1, goalFraction) * 100}%`,
                      background: goalFraction >= 1 ? STATUS.good : goalFraction >= 0.5 ? STATUS.warn : STATUS.over,
                    }}
                  />
                </div>
                <div className="text-xs text-zinc-500">
                  {Math.round(goalFraction * 100)}% de tu meta de {money(goal)}
                  {data.is_current_month && ' (mes en curso)'}
                </div>
              </>
            )}
            {goal === null && (
              <p className="text-xs text-zinc-600">
                Define cuánto quieres ahorrar al mes; aquí verás tu avance
                (ingresos − gastos, transferencias excluidas).
              </p>
            )}
          </div>
        </Card>

        <Card title="Total presupuestado" data-testid="budget-totals-card">
          {totals.budget_cents === 0 ? (
            <Empty>
              Aún sin presupuestos — asigna un límite mensual por categoría abajo,
              o usa «prom.» para partir de tu promedio real de 3 meses.
            </Empty>
          ) : (
            <div className="space-y-2">
              <div className="flex items-baseline justify-between">
                <span className="text-2xl font-bold tabular-nums">
                  {money(totals.spent_budgeted_cents)}
                </span>
                <span className="text-sm text-zinc-500">de {money(totals.budget_cents)}</span>
              </div>
              <div className="h-2.5 overflow-hidden rounded-full bg-zinc-800">
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${Math.min(1, totalsFraction) * 100}%`,
                    background: statusColor(totalsFraction),
                  }}
                />
              </div>
              <div className="text-xs tabular-nums" style={{ color: statusColor(totalsFraction) }}>
                {Math.round(totalsFraction * 100)}% usado
                {totalsFraction > 1 && ' — te pasaste del presupuesto'}
              </div>
            </div>
          )}
        </Card>
      </div>

      <Card title="Presupuesto por categoría">
        <div className="mb-1 hidden gap-3 text-[11px] uppercase tracking-wider text-zinc-500 sm:flex">
          <span className="w-44">Categoría</span>
          <span>Límite mensual</span>
          <span className="ml-auto">Avance del mes {data.is_current_month ? '(| = proyección)' : ''}</span>
        </div>
        <ul className="divide-y divide-zinc-800/60" data-testid="budget-list">
          {data.items.map((item) => (
            <BudgetRow key={item.category.id} item={item} overview={data} onSaved={reload} />
          ))}
        </ul>
      </Card>
    </div>
  )
}
