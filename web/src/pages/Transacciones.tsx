import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, type Category, type Txn, type TxnFilters } from '../api'
import { usePoll } from '../hooks'
import { shortDate } from '../format'
import { Card, CategoryBadge, Empty, ErrorNote, Money, SourceBadge } from '../components/ui'

const PAGE_SIZE = 50

const inputClass =
  'rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-sm text-zinc-200 placeholder-zinc-600 focus:border-emerald-500/60 focus:outline-none'

function CategoryEditor({
  txn,
  categories,
  onDone,
}: {
  txn: Txn
  categories: Category[]
  onDone: (updated: Txn, wasUncategorized: boolean) => void
}) {
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const selectRef = useRef<HTMLSelectElement>(null)

  useEffect(() => {
    if (editing) selectRef.current?.focus()
  }, [editing])

  if (!editing) {
    return (
      <CategoryBadge
        category={txn.category}
        onClick={() => setEditing(true)}
        title="Cambiar categoría"
      />
    )
  }
  return (
    <select
      ref={selectRef}
      className={`${inputClass} max-w-44 py-1`}
      defaultValue={txn.category?.id ?? ''}
      disabled={saving}
      data-testid={`cat-select-${txn.id}`}
      onBlur={() => setEditing(false)}
      onChange={async (event) => {
        const categoryId = Number(event.target.value)
        if (!categoryId || categoryId === txn.category?.id) {
          setEditing(false)
          return
        }
        setSaving(true)
        try {
          const wasUncategorized = !txn.category || txn.category.name === 'Sin categoría'
          const updated = await api.patchCategory(txn.id, categoryId)
          onDone(updated, wasUncategorized)
        } finally {
          setSaving(false)
          setEditing(false)
        }
      }}
    >
      {categories.map((c) => (
        <option key={c.id} value={c.id}>
          {c.icon} {c.name}
        </option>
      ))}
    </select>
  )
}

export default function Transacciones() {
  const [searchParams] = useSearchParams()
  const [q, setQ] = useState('')
  const [debouncedQ, setDebouncedQ] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [accountId, setAccountId] = useState<number | ''>('')
  const [categoryId, setCategoryId] = useState<number | ''>('')
  const [page, setPage] = useState(0)
  const [ruleOffer, setRuleOffer] = useState<{
    txn: Txn
    categoryId: number
    categoryName: string
  } | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const { data: categories } = usePoll(() => api.categories(), [], 30000)
  const { data: accounts } = usePoll(() => api.accounts(), [], 30000)

  // Deep link from Hoy: /transacciones?sin_categoria=1
  const wantUncategorized = searchParams.get('sin_categoria') === '1'
  useEffect(() => {
    if (wantUncategorized && categories) {
      const sin = categories.find((c) => c.name === 'Sin categoría')
      if (sin) setCategoryId(sin.id)
    }
  }, [wantUncategorized, categories])

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQ(q), 300)
    return () => clearTimeout(timer)
  }, [q])

  useEffect(() => setPage(0), [debouncedQ, dateFrom, dateTo, accountId, categoryId])

  const filters: TxnFilters = useMemo(
    () => ({
      q: debouncedQ || undefined,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      account_id: accountId === '' ? undefined : accountId,
      category_id: categoryId === '' ? undefined : categoryId,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [debouncedQ, dateFrom, dateTo, accountId, categoryId, page],
  )

  const { data, error, reload } = usePoll(() => api.transactions(filters), [filters])

  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1

  async function createRule() {
    if (!ruleOffer) return
    const rule = await api.ruleFromTransaction({
      transaction_id: ruleOffer.txn.id,
      category_id: ruleOffer.categoryId,
    })
    setNotice(
      `Regla creada: "${rule.pattern}" → ${ruleOffer.categoryName} (aplicada a ${rule.applied_to} movs.)`,
    )
    setRuleOffer(null)
    reload()
    setTimeout(() => setNotice(null), 6000)
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Transacciones</h1>

      <Card>
        <div className="grid grid-cols-2 gap-2 md:grid-cols-6">
          <input
            className={`${inputClass} col-span-2`}
            placeholder="Buscar comercio…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            data-testid="txn-search"
          />
          <input
            type="date"
            className={inputClass}
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            aria-label="Desde"
          />
          <input
            type="date"
            className={inputClass}
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            aria-label="Hasta"
          />
          <select
            className={inputClass}
            value={accountId}
            onChange={(e) => setAccountId(e.target.value ? Number(e.target.value) : '')}
            aria-label="Cuenta"
          >
            <option value="">Todas las cuentas</option>
            {(accounts ?? []).map((a) => (
              <option key={a.id} value={a.id}>
                {a.bank === 'amex' ? 'AMEX' : 'Santander'} ·{a.last4}
              </option>
            ))}
          </select>
          <select
            className={inputClass}
            value={categoryId}
            onChange={(e) => setCategoryId(e.target.value ? Number(e.target.value) : '')}
            aria-label="Categoría"
            data-testid="txn-category-filter"
          >
            <option value="">Todas las categorías</option>
            {(categories ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.icon} {c.name}
              </option>
            ))}
          </select>
        </div>
      </Card>

      {notice && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-300">
          {notice}
        </div>
      )}
      <ErrorNote message={error} />

      {ruleOffer && (
        <div
          className="flex flex-wrap items-center gap-2 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-2 text-sm text-sky-200"
          data-testid="rule-offer"
        >
          <span>
            ¿Crear regla? <b>“{ruleOffer.txn.description_clean}”</b> →{' '}
            <b>{ruleOffer.categoryName}</b> se aplicará a futuros movimientos.
          </span>
          <button
            className="rounded bg-sky-500/20 px-2 py-0.5 font-medium hover:bg-sky-500/30"
            onClick={createRule}
          >
            Sí, crear regla
          </button>
          <button
            className="rounded px-2 py-0.5 text-sky-400 hover:bg-sky-500/10"
            onClick={() => setRuleOffer(null)}
          >
            No
          </button>
        </div>
      )}

      <Card
        title={
          data
            ? `${data.total} movimiento${data.total === 1 ? '' : 's'}`
            : 'Cargando…'
        }
        actions={
          data && data.total > PAGE_SIZE ? (
            <div className="flex items-center gap-2 text-xs text-zinc-400">
              <button
                className="rounded border border-zinc-700 px-2 py-0.5 disabled:opacity-40"
                disabled={page === 0}
                onClick={() => setPage((p) => p - 1)}
              >
                ←
              </button>
              <span>
                {page + 1} / {totalPages}
              </span>
              <button
                className="rounded border border-zinc-700 px-2 py-0.5 disabled:opacity-40"
                disabled={page + 1 >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                →
              </button>
            </div>
          ) : undefined
        }
      >
        {!data ? (
          <Empty>Cargando…</Empty>
        ) : data.items.length === 0 ? (
          <Empty>Sin resultados con estos filtros</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="txn-table">
              <thead>
                <tr className="border-b border-zinc-800 text-left text-[11px] uppercase tracking-wider text-zinc-500">
                  <th className="py-2 pr-2 font-medium">Fecha</th>
                  <th className="py-2 pr-2 font-medium">Descripción</th>
                  <th className="hidden py-2 pr-2 font-medium sm:table-cell">Cuenta</th>
                  <th className="hidden py-2 pr-2 font-medium sm:table-cell">Origen</th>
                  <th className="py-2 pr-2 font-medium">Categoría</th>
                  <th className="py-2 text-right font-medium">Monto</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/60">
                {data.items.map((t) => (
                  <tr key={t.id} className="group">
                    <td className="whitespace-nowrap py-2 pr-2 tabular-nums text-zinc-500">
                      {shortDate(t.date)}
                    </td>
                    <td className="max-w-70 truncate py-2 pr-2" title={t.description}>
                      {t.description}
                    </td>
                    <td className="hidden whitespace-nowrap py-2 pr-2 text-[11px] uppercase tracking-wide text-zinc-600 sm:table-cell">
                      {t.account.bank === 'amex' ? 'AMEX' : 'Sant.'} ·{t.account.last4}
                    </td>
                    <td className="hidden py-2 pr-2 sm:table-cell">
                      <SourceBadge source={t.source} />
                    </td>
                    <td className="py-2 pr-2">
                      <CategoryEditor
                        txn={t}
                        categories={categories ?? []}
                        onDone={(updated, wasUncategorized) => {
                          reload()
                          if (wasUncategorized && updated.category) {
                            setRuleOffer({
                              txn: updated,
                              categoryId: updated.category.id,
                              categoryName: updated.category.name,
                            })
                          }
                        }}
                      />
                    </td>
                    <td className="whitespace-nowrap py-2 text-right">
                      <Money cents={t.amount_cents} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
