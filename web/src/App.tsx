import { NavLink, Route, Routes } from 'react-router-dom'
import Hoy from './pages/Hoy'
import Analisis from './pages/Analisis'
import Presupuesto from './pages/Presupuesto'
import Transacciones from './pages/Transacciones'
import Categorias from './pages/Categorias'
import Cuentas from './pages/Cuentas'
import Importar from './pages/Importar'

const NAV = [
  { to: '/', label: 'Hoy', icon: '📊', end: true },
  { to: '/analisis', label: 'Análisis', icon: '📈', end: false },
  { to: '/presupuesto', label: 'Presupuesto', icon: '🎯', end: false },
  { to: '/transacciones', label: 'Transacciones', icon: '🧾', end: false },
  { to: '/categorias', label: 'Categorías', icon: '🏷️', end: false },
  { to: '/cuentas', label: 'Cuentas', icon: '💳', end: false },
  { to: '/importar', label: 'Importar', icon: '📥', end: false },
]

function NavItems({ compact }: { compact?: boolean }) {
  return (
    <>
      {NAV.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          className={({ isActive }) =>
            `flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
              isActive
                ? 'bg-emerald-500/15 text-emerald-300'
                : 'text-zinc-400 hover:bg-zinc-800/60 hover:text-zinc-100'
            } ${compact ? 'shrink-0' : ''}`
          }
        >
          <span aria-hidden>{item.icon}</span>
          <span>{item.label}</span>
        </NavLink>
      ))}
    </>
  )
}

export default function App() {
  return (
    <div className="min-h-dvh md:flex">
      {/* Desktop sidebar */}
      <aside className="hidden w-52 shrink-0 border-r border-zinc-800/80 bg-zinc-950 p-4 md:flex md:flex-col md:gap-1 sticky top-0 h-dvh">
        <div className="mb-4 flex items-center gap-2 px-2">
          <span className="text-xl">💸</span>
          <span className="text-lg font-bold tracking-tight">Gastos</span>
        </div>
        <NavItems />
        <div className="mt-auto px-2 text-[11px] leading-relaxed text-zinc-600">
          Santander · AMEX
          <br />
          MXN · CDMX
        </div>
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-20 border-b border-zinc-800/80 bg-zinc-950/95 backdrop-blur md:hidden">
        <div className="flex items-center gap-2 px-4 pt-3">
          <span className="text-lg">💸</span>
          <span className="font-bold">Gastos</span>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 py-2">
          <NavItems compact />
        </nav>
      </header>

      <main className="min-w-0 flex-1 p-4 md:p-6">
        <div className="mx-auto max-w-6xl">
          <Routes>
            <Route path="/" element={<Hoy />} />
            <Route path="/analisis" element={<Analisis />} />
            <Route path="/presupuesto" element={<Presupuesto />} />
            <Route path="/transacciones" element={<Transacciones />} />
            <Route path="/categorias" element={<Categorias />} />
            <Route path="/cuentas" element={<Cuentas />} />
            <Route path="/importar" element={<Importar />} />
          </Routes>
        </div>
      </main>
    </div>
  )
}
