import { api, type Statement } from '../api'
import { usePoll } from '../hooks'
import { fullDate, money } from '../format'
import { Card, Empty, ErrorNote } from '../components/ui'

const BANK_LABEL: Record<string, string> = { santander: 'Santander', amex: 'American Express' }
const KIND_LABEL: Record<string, string> = { debit: 'Débito', credit: 'Crédito' }

function basename(path: string | null): string {
  if (!path) return '—'
  return path.split('/').pop() ?? path
}

export default function Cuentas() {
  const { data: accounts, error: accountsError } = usePoll(() => api.accounts(), [])
  const { data: statements, error: statementsError } = usePoll(() => api.statements(), [])

  const byAccount = new Map<number, Statement[]>()
  for (const s of statements?.statements ?? []) {
    const list = byAccount.get(s.account.id) ?? []
    list.push(s)
    byAccount.set(s.account.id, list)
  }
  const gapsByAccount = new Map<number, { month: string; label: string }[]>()
  for (const gap of statements?.gaps ?? []) {
    const list = gapsByAccount.get(gap.account.id) ?? []
    list.push({ month: gap.month, label: gap.label })
    gapsByAccount.set(gap.account.id, list)
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Cuentas</h1>
      <ErrorNote message={accountsError ?? statementsError} />

      {accounts && accounts.length === 0 && (
        <Empty>Sin cuentas todavía — importa un estado de cuenta para empezar.</Empty>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {(accounts ?? []).map((account) => {
          const accountStatements = byAccount.get(account.id) ?? []
          const gaps = gapsByAccount.get(account.id) ?? []
          return (
            <Card key={account.id} className="space-y-3" data-testid={`account-${account.bank}`}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-lg">{account.bank === 'amex' ? '🟦' : '🔴'}</span>
                    <span className="font-semibold">{BANK_LABEL[account.bank]}</span>
                    <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] uppercase tracking-wide text-zinc-400">
                      {KIND_LABEL[account.kind]}
                    </span>
                  </div>
                  <div className="mt-0.5 text-xs text-zinc-500">
                    Terminación •{account.last4} · {account.txn_count} movimientos
                    {account.first_date && (
                      <>
                        {' '}· {fullDate(account.first_date)} → {fullDate(account.last_date!)}
                      </>
                    )}
                  </div>
                </div>
                <div className="text-right">
                  <div
                    className={`text-lg font-bold tabular-nums ${
                      account.net_flow_cents >= 0 ? 'text-emerald-400' : 'text-zinc-100'
                    }`}
                  >
                    {money(account.net_flow_cents)}
                  </div>
                  <div
                    className="text-[10px] uppercase tracking-wide text-zinc-600"
                    title="Suma de movimientos registrados. No es el saldo del banco: los PDF no aportan saldo inicial."
                  >
                    flujo neto registrado
                  </div>
                </div>
              </div>

              {gaps.length > 0 && (
                <div className="flex flex-wrap gap-1.5" data-testid="coverage-gaps">
                  {gaps.map((gap) => (
                    <span
                      key={gap.month}
                      className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-xs text-amber-300"
                    >
                      ⚠ {gap.label}
                    </span>
                  ))}
                </div>
              )}

              <div>
                <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                  Estados de cuenta
                </div>
                {accountStatements.length === 0 ? (
                  <div className="text-sm text-zinc-500">Ninguno importado.</div>
                ) : (
                  <ul className="divide-y divide-zinc-800/60 text-sm">
                    {accountStatements.map((s) => (
                      <li key={s.id} className="flex items-center gap-2 py-1.5">
                        <span className="tabular-nums text-zinc-300">
                          {fullDate(s.period_start)} – {fullDate(s.period_end)}
                        </span>
                        <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] tabular-nums text-zinc-400">
                          {s.txn_count} movs
                        </span>
                        <span
                          className="ml-auto max-w-40 truncate text-right text-xs text-zinc-600"
                          title={s.source_path ?? undefined}
                        >
                          {basename(s.source_path)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
          )
        })}
      </div>

      <p className="text-xs leading-relaxed text-zinc-600">
        El «flujo neto registrado» suma los movimientos importados; no es el saldo
        real de la cuenta porque los estados de cuenta no aportan el saldo inicial
        de la historia completa. Los huecos de cobertura (⚠) indican meses sin
        estado de cuenta importado.
      </p>
    </div>
  )
}
