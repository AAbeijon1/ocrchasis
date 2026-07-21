import { useState, useMemo } from 'react'
import API_BASE from '../config.js'

export default function ReportTable({ sessions, onRefresh, onSelect, refreshing }) {
  const [searchQuery, setSearchQuery] = useState('')
  const [matchFilter, setMatchFilter] = useState('all')
  const [detailItem, setDetailItem] = useState(null)
  const [enlargeImage, setEnlargeImage] = useState(null)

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

  if (!sessions?.length) {
    return (
      <div className="h-full bg-dragon-surface rounded-xl border border-dragon-border p-4 flex items-center justify-center">
        <div className="text-dragon-gray3 text-xs text-center">
          <div className="text-2xl mb-1">&#128196;</div>
          <div>SIN REPORTES</div>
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
        <div className="flex items-center justify-between text-[10px] text-dragon-gray2 uppercase tracking-[0.15em] px-4 pt-3 pb-2 border-b border-dragon-border shrink-0">
          <span>REPORTE ({sessions.length})</span>
          <div className="flex items-center gap-2">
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
        <div className="flex-1 overflow-auto p-2">
          <table className="w-full text-[10px] border-collapse">
            <thead className="sticky top-0 z-10">
              <tr className="bg-dragon-input text-dragon-gray2 uppercase tracking-wider">
                <th className="px-2 py-1.5 text-left font-semibold">#</th>
                <th className="px-2 py-1.5 text-left font-semibold">FECHA</th>
                <th className="px-2 py-1.5 text-left font-semibold">ARCHIVO</th>
                <th className="px-2 py-1.5 text-center font-semibold">ETIQUETA</th>
                <th className="px-2 py-1.5 text-center font-semibold">MOTOR</th>
                <th className="px-2 py-1.5 text-left font-semibold">TEXTO</th>
                <th className="px-2 py-1.5 text-left font-semibold">COD.BARRAS</th>
                <th className="px-2 py-1.5 text-center font-semibold">MATCH</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((s, i) => (
                <tr
                  key={s.id}
                  onClick={() => handleRowClick(s)}
                  className="border-b border-dragon-border/40 hover:bg-dragon-input/40 transition-colors cursor-pointer"
                >
                  <td className="px-2 py-2 text-dragon-gray3 font-mono">{i + 1}</td>
                  <td className="px-2 py-2 text-dragon-gray2 whitespace-nowrap">
                    {s.timestamp ? new Date(s.timestamp).toLocaleString() : '-'}
                  </td>
                  <td className="px-2 py-2 text-dragon-gray2 max-w-[80px] truncate" title={s.source}>
                    {s.source || '-'}
                  </td>
                  <td className="px-2 py-2 text-center">
                    {s.label_image_url ? (
                      <img src={`${API_BASE}${s.label_image_url}`} alt="etiqueta"
                        className="w-14 h-10 object-cover rounded border border-dragon-border mx-auto"
                        loading="lazy" />
                    ) : (
                      <span className="text-dragon-gray3">-</span>
                    )}
                  </td>
                  <td className="px-2 py-2 text-center">
                    {s.motor_image_url ? (
                      <img src={`${API_BASE}${s.motor_image_url}`} alt="motor"
                        className="w-14 h-10 object-cover rounded border border-dragon-border mx-auto"
                        loading="lazy" />
                    ) : (
                      <span className="text-dragon-gray3">-</span>
                    )}
                  </td>
                  <td className="px-2 py-2 font-mono text-dragon-fg max-w-[110px] truncate" title={s.ocr_text || s.judged_text}>
                    {s.ocr_text || s.judged_text || '-'}
                  </td>
                  <td className="px-2 py-2 font-mono text-dragon-yellow max-w-[130px] truncate" title={s.barcode_text}>
                    {s.barcode_text || '-'}
                  </td>
                  <td className="px-2 py-2 text-center">
                    {s.match_result !== null && s.match_result !== undefined ? (
                      <span className={`inline-block px-2 py-0.5 rounded text-[9px] font-bold tracking-wider ${
                        s.match_result
                          ? 'bg-dragon-green/20 text-dragon-green border border-dragon-green/40'
                          : 'bg-dragon-red/20 text-dragon-red border border-dragon-red/40'
                      }`}>
                        {s.match_result ? 'OK' : 'NG'}
                      </span>
                    ) : (
                      <span className="text-dragon-gray3">-</span>
                    )}
                    {s.similarity !== null && s.similarity !== undefined && (
                      <div className="text-[8px] text-dragon-gray3 mt-0.5">
                        {(s.similarity * 100).toFixed(0)}%
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {detailItem && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 p-2 sm:p-4" onClick={() => setDetailItem(null)}>
          <div
            className="bg-dragon-surface rounded-xl border border-dragon-border w-full max-w-[900px] max-h-[90vh] flex flex-col shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-5 py-3 border-b border-dragon-border shrink-0">
              <div className="flex items-center gap-3">
                <span className="text-sm font-bold text-dragon-fg tracking-wider">DETALLE</span>
                <span className="text-[10px] text-dragon-gray2 font-mono truncate max-w-[200px]">{detailItem.source || ''}</span>
              </div>
              <button onClick={() => setDetailItem(null)} className="text-dragon-gray2 hover:text-dragon-fg text-xl leading-none">&times;</button>
            </div>

            <div className="flex-1 flex flex-col sm:flex-row min-h-0 overflow-auto">
              <div className="flex-1 flex flex-col border-b sm:border-b-0 sm:border-r border-dragon-border/50">
                <div className="px-4 py-2 text-[10px] uppercase tracking-wider text-dragon-yellow font-bold bg-dragon-input/30 shrink-0">
                  ETIQUETA
                </div>
                <div className="flex-1 flex items-center justify-center p-2 bg-black min-h-[200px] sm:min-h-0 cursor-pointer"
                  onClick={(e) => { e.stopPropagation(); setEnlargeImage(detailItem.label_image_url || detailItem.matched_label_image_url) }}>
                  {detailItem.label_image_url || detailItem.matched_label_image_url ? (
                    <img src={`${API_BASE}${detailItem.label_image_url || detailItem.matched_label_image_url}`} alt="etiqueta"
                      className="max-h-full max-w-full object-contain" />
                  ) : (
                    <span className="text-dragon-gray3 text-xs">SIN IMAGEN</span>
                  )}
                </div>
              </div>
              <div className="flex-1 flex flex-col">
                <div className="px-4 py-2 text-[10px] uppercase tracking-wider text-dragon-green font-bold bg-dragon-input/30 shrink-0">
                  MOTOR
                </div>
                <div className="flex-1 flex items-center justify-center p-2 bg-black min-h-[200px] sm:min-h-0 cursor-pointer"
                  onClick={(e) => { e.stopPropagation(); setEnlargeImage(detailItem.motor_image_url || detailItem.matched_motor_image_url) }}>
                  {detailItem.motor_image_url || detailItem.matched_motor_image_url ? (
                    <img src={`${API_BASE}${detailItem.motor_image_url || detailItem.matched_motor_image_url}`} alt="motor"
                      className="max-h-full max-w-full object-contain" />
                  ) : (
                    <span className="text-dragon-gray3 text-xs">SIN IMAGEN</span>
                  )}
                </div>
              </div>
            </div>

            <div className="px-5 py-3 border-t border-dragon-border bg-dragon-input/20 shrink-0 space-y-2">
              <div className="flex flex-wrap gap-x-6 gap-y-1 text-[11px]">
                <div>
                  <span className="text-dragon-gray2 uppercase tracking-wider text-[9px]">TEXTO:</span>
                  <span className="ml-2 font-mono text-dragon-fg">{detailItem.ocr_text || detailItem.judged_text || '-'}</span>
                </div>
                <div>
                  <span className="text-dragon-gray2 uppercase tracking-wider text-[9px]">MOTOR:</span>
                  <span className="ml-2 font-mono text-dragon-green">{detailItem.motor_text || '-'}</span>
                </div>
                <div>
                  <span className="text-dragon-gray2 uppercase tracking-wider text-[9px]">BARRAS:</span>
                  <span className="ml-2 font-mono text-dragon-yellow">{detailItem.barcode_text || '-'}</span>
                </div>
                <div>
                  <span className="text-dragon-gray2 uppercase tracking-wider text-[9px]">MATCH:</span>
                  {detailItem.match_result !== null && detailItem.match_result !== undefined ? (
                    <span className={`ml-2 font-bold ${detailItem.match_result ? 'text-dragon-green' : 'text-dragon-red'}`}>
                      {detailItem.match_result ? 'OK' : 'NG'}
                      {detailItem.similarity !== null && detailItem.similarity !== undefined && (
                        <span className="ml-1 text-[9px] text-dragon-gray2">
                          ({(detailItem.similarity * 100).toFixed(0)}%)
                        </span>
                      )}
                    </span>
                  ) : (
                    <span className="ml-2 text-dragon-gray3">-</span>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {enlargeImage && (
        <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/95" onClick={() => setEnlargeImage(null)}>
          <button
            onClick={() => setEnlargeImage(null)}
            className="absolute top-4 right-4 text-dragon-gray2 hover:text-dragon-fg text-2xl leading-none z-10"
          >
            &times;
          </button>
          <img
            src={`${API_BASE}${enlargeImage}`}
            alt="ampliada"
            className="max-h-[95vh] max-w-[95vw] object-contain"
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}
    </>
  )
}
