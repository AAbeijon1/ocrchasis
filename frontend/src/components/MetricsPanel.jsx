import { useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import API_BASE from '../config.js'

const STAGE_META = {
  deteccion_motor_ms: { label: 'Detección motor', color: '#87a987' },
  confirmacion_motor_ms: { label: 'Confirmación motor', color: '#8ba4b0' },
  deteccion_etiqueta_ms: { label: 'Detección etiqueta', color: '#c4b28a' },
  confirmacion_etiqueta_ms: { label: 'Confirmación etiqueta', color: '#8992a7' },
  guardado_ms: { label: 'Guardado / match', color: '#b6927b' },
  impresion_ms: { label: 'Impresión NG', color: '#c4746e' },
}

const SEGMENT_ORDER = [
  'deteccion_motor_ms',
  'confirmacion_motor_ms',
  'deteccion_etiqueta_ms',
  'confirmacion_etiqueta_ms',
  'guardado_ms',
  'impresion_ms',
]

function fmtMs(v) {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  if (v >= 1000) return `${(v / 1000).toFixed(2)} s`
  return `${Math.round(v)} ms`
}

function segmentsOf(timings) {
  const segs = SEGMENT_ORDER
    .map((key) => ({ key, value: timings?.[key] }))
    .filter((s) => typeof s.value === 'number' && s.value > 0)
  const sum = segs.reduce((acc, s) => acc + s.value, 0)
  return { segs, sum }
}

function StackedBar({ timings, total, height = 'h-4' }) {
  const { segs, sum } = segmentsOf(timings)
  const base = total && total > 0 ? total : sum
  if (!segs.length || !base) {
    return <div className={`${height} w-full rounded bg-dragon-input`} />
  }
  const rest = Math.max(0, base - sum)
  return (
    <div className={`${height} w-full flex rounded overflow-hidden bg-dragon-input`}>
      {segs.map((s) => (
        <div
          key={s.key}
          title={`${STAGE_META[s.key].label}: ${fmtMs(s.value)}`}
          style={{
            width: `${Math.max(1, (s.value / base) * 100)}%`,
            backgroundColor: STAGE_META[s.key].color,
          }}
        />
      ))}
      {rest > 1 && (
        <div
          title={`Espera / captura: ${fmtMs(rest)}`}
          style={{ width: `${(rest / base) * 100}%`, backgroundColor: '#393836' }}
        />
      )}
    </div>
  )
}

function Legend({ timings, total }) {
  const { segs, sum } = segmentsOf(timings)
  if (!segs.length) return null
  const rest = Math.max(0, (total && total > 0 ? total : sum) - sum)
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-1 mt-2">
      {segs.map((s) => (
        <div key={s.key} className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-sm shrink-0" style={{ backgroundColor: STAGE_META[s.key].color }} />
          <span className="text-[9px] text-dragon-gray2 uppercase tracking-wider">{STAGE_META[s.key].label}</span>
          <span className="text-[10px] font-mono text-dragon-fg">{fmtMs(s.value)}</span>
        </div>
      ))}
      {rest > 1 && (
        <div className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-sm shrink-0" style={{ backgroundColor: '#393836' }} />
          <span className="text-[9px] text-dragon-gray2 uppercase tracking-wider">Espera / captura</span>
          <span className="text-[10px] font-mono text-dragon-fg">{fmtMs(rest)}</span>
        </div>
      )}
    </div>
  )
}

export default function MetricsPanel({ open, onClose }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await axios.get(`${API_BASE}/api/v1/metrics?limit=50&t=${Date.now()}`, { timeout: 10000 })
      if (res.data?.success) setData(res.data)
      else setError('No se pudieron obtener las métricas')
    } catch {
      setError('Error de conexión con el servidor')
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    if (open) load()
  }, [open, load])

  if (!open) return null

  const stages = data?.stages || []
  const recent = data?.recent || []
  const last = recent[0] || null
  const avgStage = stages.find((s) => s.key === 'total_ms')
  const maxAvg = stages.reduce((acc, s) => (s.key !== 'total_ms' && s.avg_ms && s.avg_ms > acc ? s.avg_ms : acc), 0)

  return (
    <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/85 backdrop-blur-sm p-2 sm:p-4" onClick={onClose}>
      <div
        className="w-full max-w-[1000px] max-h-[92vh] bg-dragon-surface rounded-xl border border-dragon-border shadow-2xl flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-3 px-4 sm:px-5 h-14 border-b border-dragon-border shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <span className="text-sm sm:text-base font-bold text-dragon-green tracking-[0.15em]">MÉTRICAS</span>
            <span className="text-[10px] text-dragon-gray2 uppercase tracking-wider hidden sm:inline">Roadmap de tiempos del procedimiento</span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={load}
              disabled={loading}
              className="h-8 px-3 rounded-md text-[10px] font-bold tracking-wider bg-dragon-blue/10 text-dragon-blue border border-dragon-blue/30 hover:bg-dragon-blue/20 disabled:opacity-40"
            >
              {loading ? '...' : 'ACTUALIZAR'}
            </button>
            <button onClick={onClose} className="h-8 w-8 flex items-center justify-center rounded-md text-dragon-gray2 hover:text-dragon-fg text-xl leading-none border border-dragon-border hover:border-dragon-gray3">
              &times;
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-auto p-3 sm:p-5 space-y-4">
          {error && (
            <div className="bg-[#1a0a0a] border border-dragon-red rounded px-4 py-3 text-dragon-red text-sm">{error}</div>
          )}

          {!data && loading && (
            <div className="py-16 text-center text-dragon-gray2 text-sm tracking-widest animate-pulse">CARGANDO MÉTRICAS...</div>
          )}

          {data && (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-2 sm:gap-3">
                <SummaryCard label="Sesiones en base" value={data.total_sessions ?? data.sample} tone="blue" />
                <SummaryCard label="OK" value={data.total_ok ?? data.ok} tone="green" />
                <SummaryCard label="NG" value={data.total_ng ?? data.ng} tone="red" />
                <SummaryCard label="Prom. procedimiento" value={fmtMs(avgStage?.avg_ms)} tone="yellow" />
              </div>

              {data.estimated > 0 && (
                <div className="rounded border border-dragon-yellow/40 bg-dragon-yellow/10 px-3 py-2 text-[11px] text-dragon-yellow leading-relaxed">
                  {data.measured > 0
                    ? `${data.measured} procedimientos con tiempos medidos y ${data.estimated} con tiempos estimados.`
                    : 'Los procedimientos existentes no registraron tiempos por etapa; se muestran valores estimados.'}
                  {' '}Las capturas nuevas se miden en tiempo real (marcadas "MED").
                </div>
              )}

              {data.sample === 0 ? (
                <div className="py-10 px-6 text-center">
                  <div className="text-dragon-gray2 text-sm tracking-widest mb-1">SIN SESIONES EN LA BASE</div>
                  <div className="text-dragon-gray3 text-xs leading-relaxed">
                    Todavía no hay procedimientos guardados.
                  </div>
                </div>
              ) : (
                <>
                  <section>
                    <SectionTitle>Promedios por etapa</SectionTitle>
                    {data.estimated > 0 && (
                      <div className="text-[9px] text-dragon-gray3 -mt-1 mb-2">Incluye estimados para sesiones previas.</div>
                    )}
                    <div className="space-y-2.5">
                      {stages.filter((s) => s.key !== 'total_ms').map((s) => (
                        <div key={s.key}>
                          <div className="flex items-center justify-between mb-1">
                            <span className="text-[11px] text-dragon-gray uppercase tracking-wider">{s.label}</span>
                            <span className="text-[10px] font-mono text-dragon-fg">
                              {s.avg_ms === null ? '—' : `${fmtMs(s.avg_ms)}`}
                              {s.count > 0 && (
                                <span className="text-dragon-gray3 ml-2">
                                  min {fmtMs(s.min_ms)} · max {fmtMs(s.max_ms)} · n={s.count}
                                </span>
                              )}
                            </span>
                          </div>
                          <div className="h-2 w-full rounded-full bg-dragon-input overflow-hidden">
                            <div
                              className="h-full rounded-full transition-all duration-500"
                              style={{
                                width: s.avg_ms && maxAvg ? `${Math.max(3, (s.avg_ms / maxAvg) * 100)}%` : '0%',
                                backgroundColor: STAGE_META[s.key]?.color || '#87a987',
                              }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </section>

                  {last && (
                    <section>
                      <SectionTitle>
                        Roadmap del último procedimiento
                        <span className="ml-2 text-[9px] text-dragon-gray3 normal-case tracking-normal">
                          {last.timestamp ? new Date(last.timestamp).toLocaleString() : ''}
                        </span>
                      </SectionTitle>
                      <div className="rounded-lg border border-dragon-border bg-dragon-input/30 p-3">
                        <div className="flex items-center justify-between mb-2">
                          <div className="flex items-center gap-2">
                            <MatchBadge value={last.match_result} />
                            <TimeSource estimated={last.estimated} />
                          </div>
                          <div className="text-[10px] text-dragon-gray2">
                            Total <span className="font-mono font-bold text-dragon-fg ml-1">{fmtMs(last.total_ms)}</span>
                          </div>
                        </div>
                        <StackedBar timings={last.timings} total={last.total_ms} height="h-5" />
                        <Legend timings={last.timings} total={last.total_ms} />
                      </div>
                    </section>
                  )}

                  <section>
                    <SectionTitle>Últimos procedimientos</SectionTitle>
                    <div className="rounded-lg border border-dragon-border overflow-hidden">
                      <div className="grid grid-cols-[auto_1fr_auto] gap-3 px-3 py-2 bg-dragon-input/40 text-[9px] uppercase tracking-wider text-dragon-gray2 border-b border-dragon-border">
                        <span>Match</span>
                        <span>Tiempos</span>
                        <span className="text-right">Total</span>
                      </div>
                      <div className="divide-y divide-dragon-border/40 max-h-[280px] overflow-auto">
                        {recent.map((r) => (
                          <div key={r.id} className="grid grid-cols-[auto_1fr_auto] gap-3 items-center px-3 py-2">
                            <div className="flex flex-col items-start gap-0.5">
                              <MatchBadge value={r.match_result} small />
                              <span className="text-[8px] font-mono whitespace-nowrap flex items-center gap-1">
                                <TimeSource estimated={r.estimated} small />
                                <span className="text-dragon-gray3">
                                  {r.timestamp ? new Date(r.timestamp).toLocaleTimeString() : ''}
                                </span>
                              </span>
                            </div>
                            <StackedBar timings={r.timings} total={r.total_ms} height="h-3" />
                            <span className="text-[10px] font-mono text-dragon-fg text-right whitespace-nowrap">{fmtMs(r.total_ms)}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </section>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}

function SummaryCard({ label, value, tone }) {
  const tones = {
    blue: 'text-dragon-blue border-dragon-blue/30',
    green: 'text-dragon-green border-dragon-green/30',
    red: 'text-dragon-red border-dragon-red/30',
    yellow: 'text-dragon-yellow border-dragon-yellow/30',
  }
  return (
    <div className={`rounded-lg border bg-dragon-input/30 px-3 py-2.5 ${tones[tone] || ''}`}>
      <div className="text-[9px] text-dragon-gray2 uppercase tracking-wider">{label}</div>
      <div className={`text-xl font-bold font-mono ${tones[tone] || ''}`}>{value}</div>
    </div>
  )
}

function SectionTitle({ children }) {
  return (
    <div className="text-[11px] font-bold text-dragon-gray2 uppercase tracking-[0.15em] mb-2">{children}</div>
  )
}

function MatchBadge({ value, small = false }) {
  const base = small ? 'px-1.5 py-0.5 text-[8px]' : 'px-2 py-0.5 text-[10px]'
  if (value === true) {
    return <span className={`inline-block rounded font-bold tracking-wider bg-dragon-green/20 text-dragon-green border border-dragon-green/40 ${base}`}>OK</span>
  }
  if (value === false) {
    return <span className={`inline-block rounded font-bold tracking-wider bg-dragon-red/20 text-dragon-red border border-dragon-red/40 ${base}`}>NG</span>
  }
  return <span className={`inline-block rounded font-bold tracking-wider bg-dragon-gray3/20 text-dragon-gray2 ${base}`}>—</span>
}

function TimeSource({ estimated, small = false }) {
  const size = small ? 'text-[8px]' : 'text-[9px]'
  if (estimated) {
    return (
      <span className={`font-bold uppercase tracking-wider text-dragon-gray3 ${size}`} title="Tiempo estimado (sesión previa sin medición)">
        est
      </span>
    )
  }
  return (
    <span className={`font-bold uppercase tracking-wider text-dragon-green ${size}`} title="Tiempo medido en tiempo real">
      med
    </span>
  )
}
