// MXN formatting: cents-integer in, "$12,345.67" out.
export function money(cents: number): string {
  const sign = cents < 0 ? '-' : ''
  const abs = Math.abs(cents)
  const whole = Math.floor(abs / 100)
  const frac = (abs % 100).toString().padStart(2, '0')
  return `${sign}$${whole.toLocaleString('en-US')}.${frac}`
}

const MONTHS_ES = [
  'ene', 'feb', 'mar', 'abr', 'may', 'jun',
  'jul', 'ago', 'sep', 'oct', 'nov', 'dic',
]

export function shortDate(iso: string): string {
  const [, m, d] = iso.split('-')
  return `${parseInt(d, 10)} ${MONTHS_ES[parseInt(m, 10) - 1]}`
}

export function fullDate(iso: string): string {
  const [y, m, d] = iso.split('-')
  return `${parseInt(d, 10)} ${MONTHS_ES[parseInt(m, 10) - 1]} ${y}`
}

export function monthLabel(month: string): string {
  const [y, m] = month.split('-')
  const names = [
    'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
    'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
  ]
  return `${names[parseInt(m, 10) - 1]} ${y}`
}

export function pct(current: number, previous: number): string | null {
  if (previous === 0) return null
  const delta = ((current - previous) / previous) * 100
  const sign = delta > 0 ? '+' : ''
  return `${sign}${delta.toFixed(1)}%`
}
