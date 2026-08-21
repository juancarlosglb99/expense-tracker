/**
 * Smoke suite over the 5 pages. Assumes `make verify` (or scripts/verify.sh)
 * already seeded a fresh DB with the fixture statements and started the API
 * (:8000) and Vite (:5173).
 */
import { expect, test } from '@playwright/test'
import path from 'node:path'

const FIXTURES = path.resolve(import.meta.dirname, '../../tests/fixtures')

test.describe.configure({ mode: 'serial' })

test('Hoy renders with a non-zero monthly total', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Hoy / Este mes' })).toBeVisible()

  const totalCard = page.locator('text=/Gastado en/i').locator('..')
  await expect(totalCard.locator('.text-2xl')).toContainText(/\$[1-9]/)

  await expect(page.getByTestId('daily-chart').locator('svg')).toBeVisible()
  await expect(page.getByTestId('donut-chart').locator('svg')).toBeVisible()
  const recentRows = page.getByTestId('recent-list').locator('li')
  await expect(recentRows.first()).toBeVisible()
  expect(await recentRows.count()).toBeGreaterThan(5)
})

test('Transacciones lists, filters and searches', async ({ page }) => {
  await page.goto('/transacciones')
  await expect(page.getByTestId('txn-table')).toBeVisible()
  await expect(page.locator('text=/83 movimientos/')).toBeVisible()

  await page.getByTestId('txn-search').fill('oxxo')
  await expect(page.locator('text=/4 movimientos/')).toBeVisible()

  await page.getByTestId('txn-search').fill('')
  await expect(page.locator('text=/83 movimientos/')).toBeVisible()
})

test('inline category edit persists after reload', async ({ page }) => {
  await page.goto('/transacciones')
  await page.getByTestId('txn-search').fill('RETIRO CAJERO')
  await expect(page.locator('text=/2 movimientos/')).toBeVisible()

  const uncategorized = page
    .getByTestId('txn-table')
    .locator('button', { hasText: 'Sin categoría' })
  await expect(uncategorized.first()).toBeVisible()
  await uncategorized.first().click()
  await page
    .locator('select[data-testid^="cat-select-"]')
    .selectOption({ label: '🏦 Comisiones bancarias' })

  // Choosing a category for an uncategorized row offers to create a rule.
  await expect(page.getByTestId('rule-offer')).toBeVisible()
  await page.getByTestId('rule-offer').locator('button', { hasText: 'No' }).click()
  await expect(
    page.getByTestId('txn-table').locator('button', { hasText: 'Comisiones bancarias' }).first(),
  ).toBeVisible()

  await page.reload()
  await page.getByTestId('txn-search').fill('RETIRO CAJERO')
  await expect(page.locator('text=/2 movimientos/')).toBeVisible()
  await expect(
    page.getByTestId('txn-table').locator('button', { hasText: 'Comisiones bancarias' }).first(),
  ).toBeVisible()
})

test('Categorías shows stacked chart and rule editor', async ({ page }) => {
  await page.goto('/categorias')
  await expect(page.getByTestId('stacked-chart').locator('svg')).toBeVisible()
  const ruleRows = page.getByTestId('rules-table').locator('tbody tr')
  await expect(ruleRows.first()).toBeVisible()
  expect(await ruleRows.count()).toBeGreaterThanOrEqual(60)
  await expect(page.getByTestId('rule-form')).toBeVisible()
})

test('Cuentas shows both accounts and their statements', async ({ page }) => {
  await page.goto('/cuentas')
  await expect(page.getByTestId('account-santander')).toBeVisible()
  await expect(page.getByTestId('account-amex')).toBeVisible()
  const santanderStatements = page.getByTestId('account-santander').locator('ul li')
  const amexStatements = page.getByTestId('account-amex').locator('ul li')
  expect(await santanderStatements.count()).toBe(2)
  expect(await amexStatements.count()).toBe(2)
  // June+July fixtures are contiguous: no coverage gaps should show.
  expect(await page.getByTestId('coverage-gaps').count()).toBe(0)
})

test('Importar uploads a PDF and reports duplicate correctly', async ({ page }) => {
  await page.goto('/importar')
  await expect(page.getByTestId('dropzone')).toBeVisible()
  await expect(page.getByTestId('email-sync-card')).toBeVisible()
  await expect(page.getByTestId('watcher-card')).toBeVisible()

  // Fixtures are already ingested, so this upload must be a clean no-op.
  await page.setInputFiles(
    '[data-testid="file-input"]',
    path.join(FIXTURES, 'amex_2026_06.pdf'),
  )
  await expect(
    page.getByTestId('upload-results').locator('text=duplicate'),
  ).toBeVisible()
})
