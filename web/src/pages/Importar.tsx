import { useRef, useState } from 'react'
import { api, type ImportResult } from '../api'
import { usePoll } from '../hooks'
import { Card, Empty, ErrorNote } from '../components/ui'

interface UploadEntry {
  name: string
  status: 'subiendo' | ImportResult['status']
  detail: string
}

function statusTone(status: UploadEntry['status']): string {
  switch (status) {
    case 'imported':
      return 'text-emerald-300'
    case 'duplicate':
      return 'text-zinc-400'
    case 'error':
      return 'text-red-300'
    default:
      return 'text-sky-300'
  }
}

function timeAgo(iso: string | null): string {
  if (!iso) return 'nunca'
  const seconds = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (seconds < 90) return `hace ${Math.round(seconds)} s`
  if (seconds < 5400) return `hace ${Math.round(seconds / 60)} min`
  return `hace ${Math.round(seconds / 3600)} h`
}

export default function Importar() {
  const [dragOver, setDragOver] = useState(false)
  const [uploads, setUploads] = useState<UploadEntry[]>([])
  const fileInput = useRef<HTMLInputElement>(null)
  const { data: sync, error: syncError } = usePoll(() => api.syncStatus(), [])

  async function handleFiles(files: FileList | File[]) {
    for (const file of Array.from(files)) {
      setUploads((u) => [{ name: file.name, status: 'subiendo', detail: '…' }, ...u])
      try {
        const result = await api.importPdf(file)
        const detail =
          result.status === 'imported'
            ? `${result.bank === 'amex' ? 'AMEX' : 'Santander'} · ${result.inserted} movimientos` +
              (result.merged_from_email ? ` · ${result.merged_from_email} confirmados de email` : '')
            : result.status === 'duplicate'
              ? 'ya estaba importado (sin cambios)'
              : (result.error ?? 'error')
        setUploads((u) =>
          u.map((e) => (e.name === file.name && e.status === 'subiendo' ? { ...e, status: result.status, detail } : e)),
        )
      } catch (e) {
        setUploads((u) =>
          u.map((entry) =>
            entry.name === file.name && entry.status === 'subiendo'
              ? { ...entry, status: 'error', detail: e instanceof Error ? e.message : String(e) }
              : entry,
          ),
        )
      }
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Importar</h1>

      <Card>
        <div
          data-testid="dropzone"
          onDragOver={(e) => {
            e.preventDefault()
            setDragOver(true)
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragOver(false)
            if (e.dataTransfer.files.length) void handleFiles(e.dataTransfer.files)
          }}
          onClick={() => fileInput.current?.click()}
          className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors ${
            dragOver
              ? 'border-emerald-400 bg-emerald-500/10'
              : 'border-zinc-700 hover:border-zinc-500 hover:bg-zinc-800/30'
          }`}
        >
          <div className="text-3xl">📄</div>
          <div className="font-medium">
            Arrastra aquí tus estados de cuenta (PDF)
          </div>
          <div className="text-sm text-zinc-500">
            o haz clic para elegir archivos · el banco se detecta automáticamente ·
            re-importar el mismo PDF no duplica nada
          </div>
          <input
            ref={fileInput}
            type="file"
            accept="application/pdf,.pdf"
            multiple
            className="hidden"
            data-testid="file-input"
            onChange={(e) => {
              if (e.target.files?.length) void handleFiles(e.target.files)
              e.target.value = ''
            }}
          />
        </div>

        {uploads.length > 0 && (
          <ul className="mt-3 space-y-1 text-sm" data-testid="upload-results">
            {uploads.map((entry, index) => (
              <li key={`${entry.name}-${index}`} className="flex items-center gap-2">
                <span className={`w-20 shrink-0 text-xs font-semibold uppercase ${statusTone(entry.status)}`}>
                  {entry.status}
                </span>
                <span className="min-w-0 flex-1 truncate">{entry.name}</span>
                <span className="text-xs text-zinc-500">{entry.detail}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Sincronización de correo (Gmail)" data-testid="email-sync-card">
          <ErrorNote message={syncError} />
          {!sync ? (
            <Empty>Cargando…</Empty>
          ) : sync.email.configured ? (
            <dl className="space-y-1.5 text-sm">
              <div className="flex justify-between">
                <dt className="text-zinc-500">Estado</dt>
                <dd className={sync.email.last_error ? 'text-red-300' : 'text-emerald-300'}>
                  {sync.email.last_error ? 'con errores' : sync.email.running ? 'activo' : 'detenido'}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-zinc-500">Etiqueta</dt>
                <dd>{sync.email.label}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-zinc-500">Última sincronización</dt>
                <dd>{timeAgo(sync.email.last_sync_at)}</dd>
              </div>
              {sync.email.cursors.map((c) => (
                <div key={c.account} className="flex justify-between">
                  <dt className="text-zinc-500">Último UID · {c.account}</dt>
                  <dd className="tabular-nums">{c.last_uid}</dd>
                </div>
              ))}
              {sync.email.last_error && (
                <div className="rounded bg-red-500/10 px-2 py-1 text-xs text-red-300">
                  {sync.email.last_error}
                </div>
              )}
            </dl>
          ) : (
            <div className="space-y-2 text-sm text-zinc-400">
              <div className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-zinc-600" />
                <span>No configurado — las alertas por correo no se están leyendo.</span>
              </div>
              <ol className="list-inside list-decimal space-y-0.5 text-xs leading-relaxed text-zinc-500">
                <li>Cuenta de Google → Seguridad → Verificación en 2 pasos</li>
                <li>Contraseñas de aplicaciones → crear «Gastos»</li>
                <li>
                  Copiar a <code className="rounded bg-zinc-800 px-1">.env</code>:{' '}
                  <code className="rounded bg-zinc-800 px-1">GMAIL_USER</code> y{' '}
                  <code className="rounded bg-zinc-800 px-1">GMAIL_APP_PASSWORD</code>
                </li>
                <li>Reiniciar <code className="rounded bg-zinc-800 px-1">make dev</code></li>
              </ol>
              <p className="text-xs text-zinc-600">
                Detalle completo en <code className="rounded bg-zinc-800 px-1">BLOCKED.md</code>.
                La lectura es de solo lectura: nunca borra ni marca correos.
              </p>
            </div>
          )}
        </Card>

        <Card title="Vigilante de carpeta (inbox/pdf)" data-testid="watcher-card">
          {!sync ? (
            <Empty>Cargando…</Empty>
          ) : (
            <dl className="space-y-1.5 text-sm">
              <div className="flex justify-between">
                <dt className="text-zinc-500">Estado</dt>
                <dd className={sync.watcher.running ? 'text-emerald-300' : 'text-zinc-400'}>
                  {sync.watcher.running ? 'observando' : 'detenido'}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="shrink-0 text-zinc-500">Carpeta</dt>
                <dd className="truncate text-right text-xs text-zinc-400" title={sync.watcher.inbox ?? ''}>
                  {sync.watcher.inbox ?? '—'}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-zinc-500">Último escaneo</dt>
                <dd>{timeAgo(sync.watcher.last_scan_at)}</dd>
              </div>
              {sync.watcher.recent.length > 0 && (
                <div>
                  <dt className="mb-1 text-zinc-500">Ingestas recientes</dt>
                  <ul className="space-y-0.5 text-xs">
                    {sync.watcher.recent.slice(0, 5).map((event, i) => (
                      <li key={i} className="flex justify-between gap-2">
                        <span className="truncate">{event.file ?? '—'}</span>
                        <span className={statusTone(event.status as UploadEntry['status'])}>
                          {event.status}
                          {event.inserted ? ` +${event.inserted}` : ''}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </dl>
          )}
        </Card>
      </div>
    </div>
  )
}
