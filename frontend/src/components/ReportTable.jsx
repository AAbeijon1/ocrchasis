import { useState, useMemo } from 'react'
import axios from 'axios'
import API_BASE from '../config.js'

export default function ReportTable({ sessions, onRefresh, onSelect, refreshing }) {
  const [searchQuery, setSearchQuery] = useState('')
  const [matchFilter, setMatchFilter] = useState('all')
  const [detailItem, setDetailItem] = useState(null)
  const [enlargeImage, setEnlargeImage] = useState(null)

  const handleReprint = async (s, e) => {
    if (e && e.stopPropagation) e.stopPropagation()
    const motor = s.motor_text || s.ocr_text || ''
    if (!motor) return
    try {
      const res = await axios.post(`${API_BASE}/api/v1/label/generate`, {
        motor_text: motor, barcode_text: s.judged_text || s.ocr_text || s.barcode_text || motor,
      }, { responseType: 'blob', timeout: 15000 })
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
      const iframe = document.createElement('iframe')
      iframe.style.position = 'fixed'
      iframe.style.right = '0'
      iframe.style.bottom = '0'
      iframe.style.width = '0'
      iframe.style.height = '0'
      iframe.style.border = '0'
      iframe.src = url
      document.body.appendChild(iframe)
      iframe.onload = () => { try { iframe.contentWindow.focus(); iframe.contentWindow.print() } catch { /* ignore */ } }
      setTimeout(() => { if (iframe.parentNode) iframe.parentNode.removeChild(iframe); window.URL.revokeObjectURL(url) }, 60000)
    } catch { /* ignore */ }
  }

  const filtered = useMemo(() => {
    let list = sessions
    if (matchFilter === 'ok') list = list.filter((s) => s.match_result === true)
    else if (matchFilter === 'ng') list = list.filter((s) => s.match_result === false)
    if (!searchQuery.trim()) return list
    const q = searchQuery.toLowerCase()
    return list.filter((s) =>
      (s.source || '').toLowerCase().includes(q) ||
      (s.ocr_text || '').toLowerCase().includes(q) ||
      (s.judged_text || '').toLowerCase().includes(q) ||
      (s.motor_text || '').toLowerCase().includes(q) ||
      (s.barcode_text || '').toLowerCase().includes(q)
    )
  }, [sessions, searchQuery, matchFilter])

  const stats = useMemo(() => {
    const total = filtered.length
    const ok = filtered.filter((s) => s.match_result === true).length
    const ng = filtered.filter((s) => s.match_result === false).length
    const pending = total - ok - ng
    const rate = total > 0 ? (ok / total) * 100 : 0
    const avgSim = total > 0
      ? filtered.reduce((acc, s) => acc + (typeof s.similarity === 'number' ? s.similarity : 0), 0) / total
      : 0
    return { total, ok, ng, pending, rate, avgSim }
  }, [filtered])

  if (!sessions?.length) {
    return (
      <div className="h-full bg-dragon-surface rounded-xl border border-dragon-border p-4 flex items-center justify-center">
        <div className="text-dragon-gray3 text-xs text-center">
          <div className="text-3xl mb-2 opacity-60">&#128196;</div>
          <div className="text-dragon-gray2 text-[11px] tracking-[0.2em] font-bold mb-1">SIN REPORTES</div>
          <div className="text-[9px] text-dragon-gray3">Los resultados de validación aparecerán aquí</div>
        </div>
      </div>
    )
  }

  function handleRowClick(s) {
    setDetailItem(s)
    if (onSelect) onSelect(s)
  }

  return (
    <>
      <div className="h-full bg-dragon-surface rounded-xl border border-dragon-border flex flex-col overflow-hidden">
        <div className="flex items-center justify-between text-[10px] text-dragon-gray2 uppercase tracking-[0.15em] px-4 pt-3 pb-2 border-b border-dragon-border shrink-0 flex-wrap gap-y-2">
          <span>
            REPORTE ({filtered.length}
            {(searchQuery || matchFilter !== 'all') && <span className="text-dragon-gray3">/{sessions.length}</span>})
          </span>
          <div className="flex items-center gap-2 flex-wrap">
            <div className="flex gap-1">
              {['all', 'ok', 'ng'].map((f) => (
                <button key={f} onClick={() => setMatchFilter(f)}
                  className={`px-2 py-0.5 rounded text-[9px] font-bold tracking-wider transition-colors ${
                    matchFilter === f
                      ? f === 'all' ? 'bg-dragon-blue/20 text-dragon-blue border border-dragon-blue/40'
                        : f === 'ok' ? 'bg-dragon-green/20 text-dragon-green border border-dragon-green/40'
                        : 'bg-dragon-red/20 text-dragon-red border border-dragon-red/40'
                      : 'bg-dragon-input text-dragon-gray3 border border-transparent hover:text-dragon-gray2'
                  }`}>
                  {f === 'all' ? 'TODAS' : f.toUpperCase()}
                </button>
              ))}
            </div>
            <div className="relative">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="BUSCAR..."
                className="w-28 h-6 px-2 text-[9px] bg-dragon-input rounded border border-dragon-border text-dragon-fg placeholder-dragon-gray3 outline-none focus:border-dragon-green/50 transition-colors"
              />
              {searchQuery && (
                <button
                  onClick={() => setSearchQuery('')}
                  className="absolute right-1 top-1/2 -translate-y-1/2 text-dragon-gray3 hover:text-dragon-fg text-[10px] leading-none"
                >
                  &times;
                </button>
              )}
            </div>
            <button
              onClick={onRefresh}
              disabled={refreshing}
              className="px-2 py-1 rounded text-[9px] bg-dragon-blue/10 text-dragon-blue border border-dragon-blue/30 hover:bg-dragon-blue/20 transition-all disabled:opacity-40"
            >
              {refreshing ? '...' : 'RECARGAR'}
            </button>
          </div>
        </div>
        <div className="flex items-center gap-3 px-4 py-2 border-b border-dragon-border bg-dragon-input/30 shrink-0 flex-wrap">
          <div className="flex items-center gap-1.5">
            <span className="text-[9px] text-dragon-gray2 uppercase tracking-wider">Total</span>
            <span className="text-[11px] font-bold text-dragon-fg font-mono">{stats.total}</span>
          </div>
          <div className="w-px h-4 bg-dragon-border" />
          <div className="flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-dragon-green shadow-[0_0_4px_rgba(135,169,135,0.8)]" />
            <span className="text-[9px] text-dragon-gray2 uppercase tracking-wider">OK</span>
            <span className="text-[11px] font-bold text-dragon-green font-mono">{stats.ok}</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-dragon-red" />
            <span className="text-[9px] text-dragon-gray2 uppercase tracking-wider">NG</span>
            <span className="text-[11px] font-bold text-dragon-red font-mono">{stats.ng}</span>
          </div>
          {stats.pending > 0 && (
            <div className="flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 rounded-full bg-dragon-gray3" />
              <span className="text-[9px] text-dragon-gray2 uppercase tracking-wider">Sin match</span>
              <span className="text-[11px] font-bold text-dragon-gray2 font-mono">{stats.pending}</span>
            </div>
          )}
          <div className="flex-1" />
          <div className="flex items-center gap-2">
            <div className="w-28 h-1.5 rounded-full bg-dragon-input overflow-hidden">
              <div
                className={`h-full transition-all duration-500 ${stats.rate >= 85 ? 'bg-dragon-green' : stats.rate >= 50 ? 'bg-dragon-yellow' : 'bg-dragon-red'}`}
                style={{ width: `${stats.rate}%` }}
              />
            </div>
            <span className={`text-[10px] font-bold font-mono ${stats.rate >= 85 ? 'text-dragon-green' : stats.rate >= 50 ? 'text-dragon-yellow' : 'text-dragon-red'}`}>
              {stats.rate.toFixed(0)}%
            </span>
            {stats.avgSim > 0 && (
              <span className="text-[9px] text-dragon-gray3 font-mono hidden xl:inline" title="Similitud promedio">
                &oslash;{(stats.avgSim * 100).toFixed(0)}%
              </span>
            )}
          </div>
        </div>
        <div className="flex-1 overflow-auto p-2">
          <table className="w-full min-w-[620px] text-[10px] border-separate border-spacing-0">
            <thead className="sticky top-0 z-10">
              <tr className="text-dragon-gray2 uppercase tracking-wider">
                <th className="px-2 py-2 text-left font-semibold border-b border-dragon-border bg-dragon-bg">#</th>
                <th className="px-2 py-2 text-left font-semibold border-b border-dragon-border bg-dragon-bg">FECHA</th>
                <th className="px-2 py-2 text-left font-semibold border-b border-dragon-border bg-dragon-bg hidden md:table-cell">ARCHIVO</th>
                <th className="px-2 py-2 text-center font-semibold border-b border-dragon-border bg-dragon-bg">ETIQUETA</th>
                <th className="px-2 py-2 text-center font-semibold border-b border-dragon-border bg-dragon-bg">MOTOR</th>
                <th className="px-2 py-2 text-left font-semibold border-b border-dragon-border bg-dragon-bg">TEXTO</th>
                <th className="px-2 py-2 text-left font-semibold border-b border-dragon-border bg-dragon-bg hidden md:table-cell">COD.BARRAS</th>
                <th className="px-2 py-2 text-center font-semibold border-b border-dragon-border bg-dragon-bg">MATCH</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((s, i) => {
                const hasMatch = s.match_result !== null && s.match_result !== undefined
                return (
                  <tr
                    key={s.id}
                    onClick={() => handleRowClick(s)}
                    className={`group transition-colors cursor-pointer ${i % 2 === 1 ? 'bg-dragon-input/20' : ''} hover:bg-dragon-input/60`}
                  >
                    <td className="px-2 py-2 border-b border-dragon-border/40">
                      <div className="flex items-center gap-2">
                        <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                          !hasMatch ? 'bg-dragon-gray3/50' : s.match_result ? 'bg-dragon-green shadow-[0_0_5px_rgba(135,169,135,0.9)]' : 'bg-dragon-red shadow-[0_0_5px_rgba(196,116,110,0.9)]'
                        }`} />
                        <span className="text-dragon-gray3 font-mono">{i + 1}</span>
                      </div>
                    </td>
                    <td className="px-2 py-2 border-b border-dragon-border/40 whitespace-nowrap">
                      {s.timestamp ? (
                        <div>
                          <div className="text-dragon-fg font-mono hidden md:inline">
                            {new Date(s.timestamp).toLocaleDateString()}
                          </div>
                          <div className={`text-[8px] text-dragon-gray3 font-mono mt-0.5 ${s.timestamp ? 'md:inline' : ''}`}>
                            {new Date(s.timestamp).toLocaleTimeString()}
                          </div>
                        </div>
                      ) : '-'}
                    </td>
                    <td className="px-2 py-2 border-b border-dragon-border/40 text-dragon-gray2 max-w-[90px] truncate hidden md:table-cell" title={s.source}>
                      {s.source || '-'}
                    </td>
                    <td className="px-2 py-2 border-b border-dragon-border/40 text-center">
                      {s.label_image_url ? (
                        <img src={`${API_BASE}${s.label_image_url}`} alt="etiqueta"
                          className="w-14 h-10 object-cover rounded-md border border-dragon-border mx-auto group-hover:border-dragon-yellow/50 group-hover:scale-105 transition-all duration-150"
                          loading="lazy" />
                      ) : (
                        <span className="text-dragon-gray3">-</span>
                      )}
                    </td>
                    <td className="px-2 py-2 border-b border-dragon-border/40 text-center">
                      {s.motor_image_url ? (
                        <img src={`${API_BASE}${s.motor_image_url}`} alt="motor"
                          className="w-14 h-10 object-cover rounded-md border border-dragon-border mx-auto group-hover:border-dragon-green/50 group-hover:scale-105 transition-all duration-150"
                          loading="lazy" />
                      ) : (
                        <span className="text-dragon-gray3">-</span>
                      )}
                    </td>
                    <td className="px-2 py-2 border-b border-dragon-border/40 font-mono text-dragon-fg max-w-[110px] truncate" title={s.ocr_text || s.judged_text}>
                      {s.ocr_text || s.judged_text || '-'}
                    </td>
                    <td className="px-2 py-2 border-b border-dragon-border/40 font-mono text-dragon-yellow max-w-[130px] truncate hidden md:table-cell" title={s.barcode_text}>
                      {s.barcode_text || '-'}
                    </td>
                    <td className="px-2 py-2 border-b border-dragon-border/40 text-center">
                      {hasMatch ? (
                        <div className="flex flex-col items-center gap-1">
                          <span className={`inline-block px-2 py-0.5 rounded text-[9px] font-bold tracking-wider ${
                            s.match_result
                              ? 'bg-dragon-green/20 text-dragon-green border border-dragon-green/40'
                              : 'bg-dragon-red/20 text-dragon-red border border-dragon-red/40'
                          }`}>
                            {s.match_result ? 'OK' : 'NG'}
                          </span>
                          {typeof s.similarity === 'number' && (
                            <div className="flex items-center gap-1 w-16">
                              <div className="flex-1 h-1 rounded-full bg-dragon-input overflow-hidden">
                                <div
                                  className={`h-full ${s.match_result ? 'bg-dragon-green' : 'bg-dragon-red'}`}
                                  style={{ width: `${Math.max(0, Math.min(100, s.similarity * 100))}%` }}
                                />
                              </div>
                              <span className="text-[8px] text-dragon-gray3 font-mono">
                                {Math.round(s.similarity * 100)}%
                              </span>
                            </div>
                          )}
                        </div>
                      ) : (
                        <span className="text-dragon-gray3">-</span>
                      )}
                      {s.match_result === false && (
                        <button
                          onClick={(e) => handleReprint(s, e)}
                          className="mt-1 px-2 py-0.5 rounded text-[8px] font-bold tracking-wider bg-dragon-yellow/15 text-dragon-yellow border border-dragon-yellow/40 hover:bg-dragon-yellow/25"
                        >
                          REIMPRIMIR
                        </button>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      {detailItem && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 backdrop-blur-sm p-2 sm:p-4" onClick={() => setDetailItem(null)}>
          <div
            className={`bg-dragon-surface rounded-xl border w-full max-w-[900px] max-h-[90vh] flex flex-col shadow-2xl overflow-hidden ${
              detailItem.match_result === true
                ? 'border-dragon-green/40'
                : detailItem.match_result === false
                  ? 'border-dragon-red/40'
                  : 'border-dragon-border'
            }`}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-5 py-3 border-b border-dragon-border shrink-0">
              <div className="flex items-center gap-3 min-w-0">
                <span className="text-sm font-bold text-dragon-fg tracking-wider">DETALLE</span>
                <span className="text-[10px] text-dragon-gray2 font-mono truncate max-w-[220px]">{detailItem.source || ''}</span>
              </div>
              <button onClick={() => setDetailItem(null)} className="text-dragon-gray2 hover:text-dragon-fg text-xl leading-none">&times;</button>
            </div>

            <div className={`px-5 py-3 flex items-center gap-4 shrink-0 border-b border-dragon-border ${
              detailItem.match_result === true
                ? 'bg-dragon-green/10'
                : detailItem.match_result === false
                  ? 'bg-dragon-red/10'
                  : 'bg-dragon-input/30'
            }`}>
              <span className={`text-lg font-black tracking-widest ${
                detailItem.match_result === true
                  ? 'text-dragon-green'
                  : detailItem.match_result === false
                    ? 'text-dragon-red'
                    : 'text-dragon-gray3'
              }`}>
                {detailItem.match_result === true ? 'OK' : detailItem.match_result === false ? 'NG' : 'SIN MATCH'}
              </span>
              {typeof detailItem.similarity === 'number' && (
                <div className="flex items-center gap-2 flex-1">
                  <div className="flex-1 h-2 rounded-full bg-dragon-input overflow-hidden">
                    <div
                      className={`h-full transition-all duration-500 ${detailItem.similarity >= 0.85 ? 'bg-dragon-green' : detailItem.similarity >= 0.5 ? 'bg-dragon-yellow' : 'bg-dragon-red'}`}
                      style={{ width: `${Math.max(0, Math.min(100, detailItem.similarity * 100))}%` }}
                    />
                  </div>
                  <span className="text-sm font-mono font-bold text-dragon-fg">{(detailItem.similarity * 100).toFixed(0)}%</span>
                </div>
              )}
              <span className="text-[9px] text-dragon-gray3 uppercase tracking-wider hidden sm:inline">
                {detailItem.timestamp ? new Date(detailItem.timestamp).toLocaleString() : ''}
              </span>
            </div>

            <div className="flex-1 flex flex-col sm:flex-row min-h-0 overflow-auto">
              <div className="flex-1 flex flex-col border-b sm:border-b-0 sm:border-r border-dragon-border/50">
                <div className="px-4 py-2 text-[10px] uppercase tracking-wider text-dragon-yellow font-bold bg-dragon-input/40 shrink-0">
                  ETIQUETA
                </div>
                <div className="flex-1 flex items-center justify-center p-2 bg-black/40 min-h-[180px] sm:min-h-0 cursor-pointer relative group"
                  onClick={(e) => { e.stopPropagation(); setEnlargeImage(detailItem.label_image_url || detailItem.matched_label_image_url) }}>
                  {detailItem.label_image_url || detailItem.matched_label_image_url ? (
                    <img src={`${API_BASE}${detailItem.label_image_url || detailItem.matched_label_image_url}`} alt="etiqueta"
                      className="max-h-full max-w-full object-contain group-hover:opacity-80 transition-opacity" />
                  ) : (
                    <span className="text-dragon-gray3 text-xs">SIN IMAGEN</span>
                  )}
                  {(detailItem.label_image_url || detailItem.matched_label_image_url) && (
                    <span className="absolute bottom-1.5 right-2 text-[8px] text-dragon-gray3 opacity-0 group-hover:opacity-100 transition-opacity">
                      &#128269; ampliar
                    </span>
                  )}
                </div>
              </div>
              <div className="flex-1 flex flex-col">
                <div className="px-4 py-2 text-[10px] uppercase tracking-wider text-dragon-green font-bold bg-dragon-input/40 shrink-0">
                  MOTOR
                </div>
                <div className="flex-1 flex items-center justify-center p-2 bg-black/40 min-h-[180px] sm:min-h-0 cursor-pointer relative group"
                  onClick={(e) => { e.stopPropagation(); setEnlargeImage(detailItem.motor_image_url || detailItem.matched_motor_image_url) }}>
                  {detailItem.motor_image_url || detailItem.matched_motor_image_url ? (
                    <img src={`${API_BASE}${detailItem.motor_image_url || detailItem.matched_motor_image_url}`} alt="motor"
                      className="max-h-full max-w-full object-contain group-hover:opacity-80 transition-opacity" />
                  ) : (
                    <span className="text-dragon-gray3 text-xs">SIN IMAGEN</span>
                  )}
                  {(detailItem.motor_image_url || detailItem.matched_motor_image_url) && (
                    <span className="absolute bottom-1.5 right-2 text-[8px] text-dragon-gray3 opacity-0 group-hover:opacity-100 transition-opacity">
                      &#128269; ampliar
                    </span>
                  )}
                </div>
              </div>
            </div>

            <div className="px-5 py-3 border-t border-dragon-border bg-dragon-input/20 shrink-0 space-y-2">
              <div className="flex flex-wrap gap-x-6 gap-y-1.5 text-[11px]">
                <div>
                  <span className="text-dragon-gray2 uppercase tracking-wider text-[9px]">TEXTO:</span>
                  <span className="ml-2 font-mono text-dragon-fg">{detailItem.ocr_text || detailItem.judged_text || '-'}</span>
                </div>
                <div>
                  <span className="text-dragon-gray2 uppercase tracking-wider text-[9px]">MOTOR:</span>
                  <span className="ml-2 font-mono text-dragon-green">{detailItem.motor_text || '-'}</span>
                </div>
                <div>
                  <span className="text-dragon-gray2 uppercase tracking-wider text-[9px]">ETIQUETA:</span>
                  <span className="ml-2 font-mono text-dragon-yellow">{detailItem.judged_text || detailItem.ocr_text || detailItem.barcode_text || '-'}</span>
                </div>
                {detailItem.barcode_text && (
                  <div>
                    <span className="text-dragon-gray2 uppercase tracking-wider text-[9px]">BARRAS:</span>
                    <span className="ml-2 font-mono text-dragon-gray3">{detailItem.barcode_text}</span>
                  </div>
                )}
              </div>
              <div className="flex items-center justify-end pt-1">
                <button
                  onClick={(e) => handleReprint(detailItem, e)}
                  className="h-9 px-4 rounded-md text-[11px] font-bold tracking-wider bg-dragon-green/15 text-dragon-green border border-dragon-green/60 hover:bg-dragon-green/25 transition-colors"
                >
                  IMPRIMIR ETIQUETA
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {enlargeImage && (
        <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/95" onClick={() => setEnlargeImage(null)}>
          <button
            onClick={() => setEnlargeImage(null)}
            className="absolute top-4 right-4 w-9 h-9 flex items-center justify-center rounded-md bg-dragon-surface border border-dragon-border text-dragon-gray2 hover:text-dragon-fg hover:border-dragon-gray3 text-xl leading-none z-10"
            title="Cerrar (click fuera)"
          >
            &times;
          </button>
          <img
            src={`${API_BASE}${enlargeImage}`}
            alt="ampliada"
            className="max-h-[92vh] max-w-[92vw] object-contain rounded-lg shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}
    </>
  )
}
