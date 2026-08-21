import { useState } from 'react'
import {
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, type Rule } from '../api'
import { usePoll } from '../hooks'
import { money } from '../format'
import { Card, Empty, ErrorNote } from '../components/ui'

const inputClass =
  'w-full rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-sm text-zinc-200 placeholder-zinc-600 focus:border-emerald-500/60 focus:outline-none'

const MONTH_SHORT = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']

function monthTick(month: string): string {
  const [y, m] = month.split('-')
  return `${MONTH_SHORT[parseInt(m, 10) - 1]} ${y.slice(2)}`
}

interface RuleForm {
  id: number | null
  pattern: string
  category_id: number | ''
  priority: number
  match_kind: 'contains' | 'regex'
}

const EMPTY_FORM: RuleForm = { id: null, pattern: '', category_id: '', priority: 70, match_kind: 'contains' }

export default function Categorias() {
  const { data: monthly, error: monthlyError } = usePoll(() => api.categoriesMonthly(12), [])
  const { data: categories } = usePoll(() => api.categories(), [])
  const { data: rules, reload: reloadRules } = usePoll(() => api.rules(), [])
  const [form, setForm] = useState<RuleForm>(EMPTY_FORM)
  const [formError, setFormError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const chartData = (monthly?.months ?? []).map((month, index) => {
    const row: Record<string, number | string> = { month: monthTick(month) }
    for (const serie of monthly?.series ?? []) {
      row[serie.name] = serie.values[index] / 100
    }
    return row
  })

  async function submitRule() {
    if (!form.pattern.trim() || form.category_id === '') {
      setFormError('Patrón y categoría son obligatorios')
      return
    }
    setFormError(null)
    try {
      const payload = {
        pattern: form.pattern.trim().toUpperCase(),
        category_id: form.category_id,
        priority: form.priority,
        match_kind: form.match_kind,
      }
      const saved = form.id === null
        ? await api.createRule(payload)
        : await api.updateRule(form.id, payload)
      setNotice(
        form.id === null
          ? `Regla creada (${saved.applied_to ?? 0} movimientos categorizados)`
          : 'Regla actualizada',
      )
      setForm(EMPTY_FORM)
      reloadRules()
      setTimeout(() => setNotice(null), 5000)
    } catch (e) {
      setFormError(e instanceof Error ? e.message : String(e))
    }
  }

  async function removeRule(rule: Rule) {
    await api.deleteRule(rule.id)
    if (form.id === rule.id) setForm(EMPTY_FORM)
    reloadRules()
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Categorías</h1>

      <Card title="Gasto mensual por categoría · últimos 12 meses">
        <ErrorNote message={monthlyError} />
        {!monthly || monthly.series.length === 0 ? (
          <Empty>Aún no hay datos suficientes</Empty>
        ) : (
          <div className="h-72" data-testid="stacked-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 4, right: 4, bottom: 0, left: 4 }}>
                <XAxis
                  dataKey="month"
                  tick={{ fill: '#71717a', fontSize: 10 }}
                  tickLine={false}
                  axisLine={{ stroke: '#3f3f46' }}
                />
                <YAxis
                  tick={{ fill: '#71717a', fontSize: 10 }}
                  tickLine={false}
                  axisLine={false}
                  width={56}
                  tickFormatter={(v: number) => `$${v >= 1000 ? `${Math.round(v / 1000)}k` : v}`}
                />
                <Tooltip
                  cursor={{ fill: '#ffffff10' }}
                  contentStyle={{
                    background: '#18181b',
                    border: '1px solid #3f3f46',
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                  formatter={(value, name) => [money(Math.round((value as number) * 100)), name as string]}
                />
                {monthly.series.map((serie) => (
                  <Bar
                    key={serie.id}
                    dataKey={serie.name}
                    stackId="spend"
                    fill={serie.color ?? '#71717a'}
                    isAnimationActive={false}
                  />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
        {monthly && monthly.series.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-zinc-400">
            {monthly.series.map((serie) => (
              <span key={serie.id} className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full" style={{ background: serie.color ?? '#71717a' }} />
                {serie.icon} {serie.name}
              </span>
            ))}
          </div>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title={`Reglas (${rules?.length ?? '…'})`} className="lg:col-span-2">
          {!rules ? (
            <Empty>Cargando…</Empty>
          ) : (
            <div className="max-h-105 overflow-y-auto overflow-x-auto">
              <table className="w-full text-sm" data-testid="rules-table">
                <thead className="sticky top-0 bg-zinc-900">
                  <tr className="text-left text-[11px] uppercase tracking-wider text-zinc-500">
                    <th className="py-2 pr-2 font-medium">Prio</th>
                    <th className="py-2 pr-2 font-medium">Patrón</th>
                    <th className="py-2 pr-2 font-medium">Tipo</th>
                    <th className="py-2 pr-2 font-medium">Categoría</th>
                    <th className="py-2 font-medium"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/60">
                  {rules.map((rule) => (
                    <tr key={rule.id} className="group">
                      <td className="py-1.5 pr-2 tabular-nums text-zinc-500">{rule.priority}</td>
                      <td className="max-w-60 truncate py-1.5 pr-2 font-mono text-xs" title={rule.pattern}>
                        {rule.pattern}
                      </td>
                      <td className="py-1.5 pr-2 text-xs text-zinc-500">{rule.match_kind}</td>
                      <td className="py-1.5 pr-2 text-zinc-300">{rule.category_name}</td>
                      <td className="whitespace-nowrap py-1.5 text-right">
                        <button
                          className="rounded px-1.5 py-0.5 text-xs text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200"
                          onClick={() =>
                            setForm({
                              id: rule.id,
                              pattern: rule.pattern,
                              category_id: rule.category_id,
                              priority: rule.priority,
                              match_kind: rule.match_kind,
                            })
                          }
                        >
                          editar
                        </button>
                        <button
                          className="rounded px-1.5 py-0.5 text-xs text-red-400/70 hover:bg-red-500/10 hover:text-red-300"
                          onClick={() => removeRule(rule)}
                        >
                          borrar
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card title={form.id === null ? 'Nueva regla' : `Editando regla #${form.id}`}>
          <div className="space-y-2" data-testid="rule-form">
            <input
              className={inputClass}
              placeholder="Patrón, p. ej. OXXO"
              value={form.pattern}
              onChange={(e) => setForm({ ...form, pattern: e.target.value })}
              data-testid="rule-pattern"
            />
            <select
              className={inputClass}
              value={form.category_id}
              onChange={(e) => setForm({ ...form, category_id: e.target.value ? Number(e.target.value) : '' })}
              data-testid="rule-category"
            >
              <option value="">Categoría…</option>
              {(categories ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.icon} {c.name}
                </option>
              ))}
            </select>
            <div className="flex gap-2">
              <label className="flex-1 text-xs text-zinc-500">
                Prioridad
                <input
                  type="number"
                  className={`${inputClass} mt-1`}
                  value={form.priority}
                  onChange={(e) => setForm({ ...form, priority: Number(e.target.value) })}
                />
              </label>
              <label className="flex-1 text-xs text-zinc-500">
                Tipo
                <select
                  className={`${inputClass} mt-1`}
                  value={form.match_kind}
                  onChange={(e) => setForm({ ...form, match_kind: e.target.value as 'contains' | 'regex' })}
                >
                  <option value="contains">contiene</option>
                  <option value="regex">regex</option>
                </select>
              </label>
            </div>
            <p className="text-[11px] leading-snug text-zinc-600">
              Menor prioridad gana. El patrón se compara contra la descripción
              normalizada (MAYÚSCULAS, sin acentos). Al guardar se aplica a los
              movimientos sin categoría.
            </p>
            <ErrorNote message={formError} />
            {notice && <div className="text-xs text-emerald-400">{notice}</div>}
            <div className="flex gap-2">
              <button
                className="flex-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-500"
                onClick={submitRule}
                data-testid="rule-save"
              >
                {form.id === null ? 'Crear regla' : 'Guardar cambios'}
              </button>
              {form.id !== null && (
                <button
                  className="rounded-lg border border-zinc-700 px-3 py-1.5 text-sm text-zinc-400 hover:bg-zinc-800"
                  onClick={() => setForm(EMPTY_FORM)}
                >
                  Cancelar
                </button>
              )}
            </div>
          </div>
        </Card>
      </div>
    </div>
  )
}
