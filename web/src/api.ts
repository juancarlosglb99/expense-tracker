// Typed client for the Gastos API. All money values are integer cents.

export interface CategoryRef {
  id: number
  name: string
  icon: string | null
  color: string | null
}

export interface Category extends CategoryRef {
  parent_id: number | null
  txn_count: number
}

export interface AccountRef {
  id: number
  bank: 'santander' | 'amex'
  kind: 'debit' | 'credit'
  last4: string
}

export interface Account extends AccountRef {
  txn_count: number
  first_date: string | null
  last_date: string | null
  net_flow_cents: number
}

export interface Txn {
  id: number
  date: string
  description: string
  description_clean: string
  amount_cents: number
  source: 'pdf' | 'email'
  statement_id: number | null
  account: AccountRef
  category: CategoryRef | null
}

export interface TxnPage {
  items: Txn[]
  total: number
  limit: number
  offset: number
}

export interface Summary {
  month: string
  month_label: string
  previous_month: string
  previous_month_label: string
  is_current_month: boolean
  total_spend_cents: number
  previous_spend_cents: number
  total_income_cents: number
  daily_spend: { date: string; spend_cents: number }[]
  top_categories: (CategoryRef & { spend_cents: number })[]
  recent: Txn[]
  uncategorized_count: number
}

export interface Rule {
  id: number
  pattern: string
  category_id: number
  category_name: string
  priority: number
  match_kind: 'contains' | 'regex'
  applied_to?: number
}

export interface Statement {
  id: number
  account: { id: number; bank: string; last4: string }
  period_start: string
  period_end: string
  source_path: string | null
  imported_at: string
  txn_count: number
}

export interface StatementsResponse {
  statements: Statement[]
  gaps: { account: { id: number; bank: string; last4: string }; month: string; label: string }[]
}

export interface SyncStatus {
  email: {
    running: boolean
    configured: boolean
    label: string | null
    last_sync_at: string | null
    last_error: string | null
    cursors: { account: string; last_uid: number }[]
  }
  watcher: {
    running: boolean
    inbox: string | null
    last_scan_at: string | null
    recent: {
      file: string | null
      status: string
      bank?: string | null
      inserted?: number
      error?: string | null
      at: string
    }[]
  }
  uncategorized_count: number
  data_version: string
}

export interface ImportResult {
  status: 'imported' | 'duplicate' | 'error'
  bank: string | null
  statement_id: number | null
  inserted: number
  merged_from_email: number
  error: string | null
  saved_as: string | null
}

export interface AnalyticsMonth {
  month: string
  label: string
  spend_cents: number
  income_cents: number
  net_cents: number
}

export interface Analytics {
  month: string
  month_label: string
  is_current_month: boolean
  months: AnalyticsMonth[]
  avg_monthly_spend_cents: number
  savings_rate_pct: number | null
  projected_month_spend_cents: number | null
  pace: {
    current: number[]
    previous: number[]
    current_label: string
    previous_label: string
    today_day: number | null
  }
  top_merchants: { merchant: string; count: number; total_cents: number }[]
  largest: Txn[]
  weekday_avg: { label: string; avg_spend_cents: number }[]
  merchant_months: number
}

export interface BudgetItem {
  category: CategoryRef
  monthly_cents: number | null
  spent_cents: number
  avg3m_cents: number
}

export interface BudgetsOverview {
  month: string
  month_label: string
  is_current_month: boolean
  days_elapsed: number
  days_in_month: number
  savings_goal_cents: number | null
  month_income_cents: number
  month_spend_cents: number
  items: BudgetItem[]
  totals: { budget_cents: number; spent_budgeted_cents: number }
}

export interface TxnFilters {
  date_from?: string
  date_to?: string
  account_id?: number
  category_id?: number
  q?: string
  source?: 'pdf' | 'email'
  limit?: number
  offset?: number
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      if (body.detail) detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      /* keep statusText */
    }
    throw new Error(detail)
  }
  if (response.status === 204) return undefined as T
  return response.json()
}

function qs(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, String(value))
  }
  const encoded = search.toString()
  return encoded ? `?${encoded}` : ''
}

export const api = {
  summary: (month?: string) => request<Summary>(`/api/summary${qs({ month })}`),
  transactions: (filters: TxnFilters = {}) =>
    request<TxnPage>(`/api/transactions${qs(filters as Record<string, string | number | undefined>)}`),
  patchCategory: (txnId: number, categoryId: number) =>
    request<Txn>(`/api/transactions/${txnId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ category_id: categoryId }),
    }),
  categories: () => request<Category[]>('/api/categories'),
  categoriesMonthly: (months = 12) =>
    request<{ months: string[]; series: (CategoryRef & { values: number[] })[] }>(
      `/api/categories/monthly${qs({ months })}`,
    ),
  rules: () => request<Rule[]>('/api/rules'),
  createRule: (rule: { pattern: string; category_id: number; priority?: number; match_kind?: string }) =>
    request<Rule>('/api/rules', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(rule),
    }),
  updateRule: (id: number, rule: { pattern: string; category_id: number; priority: number; match_kind: string }) =>
    request<Rule>(`/api/rules/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(rule),
    }),
  deleteRule: (id: number) => request<void>(`/api/rules/${id}`, { method: 'DELETE' }),
  ruleFromTransaction: (payload: { transaction_id: number; category_id: number; pattern?: string }) =>
    request<Rule>('/api/rules/from-transaction', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  analytics: (merchantMonths = 3) =>
    request<Analytics>(`/api/analytics${qs({ merchant_months: merchantMonths })}`),
  budgets: () => request<BudgetsOverview>('/api/budgets'),
  putBudget: (categoryId: number, monthlyCents: number | null) =>
    request<{ category_id: number; monthly_cents: number | null }>(
      `/api/budgets/${categoryId}`,
      {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ monthly_cents: monthlyCents }),
      },
    ),
  putSavingsGoal: (monthlyCents: number | null) =>
    request<{ savings_goal_cents: number | null }>('/api/settings/savings-goal', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ monthly_cents: monthlyCents }),
    }),
  accounts: () => request<Account[]>('/api/accounts'),
  statements: () => request<StatementsResponse>('/api/statements'),
  syncStatus: () => request<SyncStatus>('/api/sync/status'),
  importPdf: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<ImportResult>('/api/import', { method: 'POST', body: form })
  },
}
