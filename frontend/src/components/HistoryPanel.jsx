import { useState, useMemo } from 'react'
import axios from 'axios'
import API_BASE from '../config.js'

export default function HistoryGrid({ items, selectedId, onSelect, onRefresh }) {
  const [clearing, setClearing] = useState(false)

  const thumbnails = useMemo(() => {
    const list = []
    for (const item of items) {
      const detections = item.frames?.[0]?.detections || item.detections || []
      const matchInfo = item.match_info || _computeLocalMatch(detections)
      const framesWithOcr = (item.frames || []).filter((f) => f.ocr_text || f.image_url)
      if (framesWithOcr.length > 0) {
        for (const frame of framesWithOcr) {
          list.push({
            key: `${item.id}-${frame.frame_number}`,
            groupId: item.id,
            imageUrl: frame.image_url,
            ocrText: frame.ocr_text || '',
            isOk: frame.is_motor !== false,
            matchInfo,
            timestamp: item.timestamp,
            source: item.source || item.id,
          })
        }
      } else if (item.image_url) {
        const labelText = item.label_text || ''
        const chasisText = item.chasis_text || ''
        list.push({
          key: `${item.id}-0`,
          groupId: item.id,
          imageUrl: item.image_url,
          ocrText: labelText || chasisText || '',
          isOk: item.match_status !== false,
          matchInfo,
          timestamp: item.timestamp,
          source: item.source || item.id,
        })
      }
    }
    return list.reverse()
  }, [items])

  const handleClear = async () => {
    setClearing(true)
    try {
      await axios.post(`${API_BASE}/api/v1/results/clear`, {}, { timeout: 10000 })
      if (onRefresh) onRefresh()
    } catch { }
    setClearing(false)
  }

  if (!thumbnails.length) {
    return (
      <div className="h-full bg-dragon-surface rounded-xl border border-dragon-border p-4 flex items-center justify-center">
        <div className="text-dragon-gray3 text-xs text-center">
          <div className="text-2xl mb-1">&#128196;</div>
          <div>SIN HISTORIAL</div>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full bg-dragon-surface rounded-xl border border-dragon-border flex flex-col overflow-hidden">
      <div className="flex items-center justify-between text-[10px] text-dragon-gray2 uppercase tracking-[0.15em] px-4 pt-3 pb-2 border-b border-dragon-border shrink-0">
        <span>HISTORIAL ({thumbnails.length})</span>
        {thumbnails.length > 0 && (
          <button
            onClick={handleClear}
            disabled={clearing}
            className="flex items-center gap-1 px-2 py-1 rounded text-[9px] bg-dragon-red/10 text-dragon-red border border-dragon-red/30 hover:bg-dragon-red/20 hover:border-dragon-red/50 disabled:opacity-40 transition-all"
          >
            {clearing ? '...' : 'LIMPIAR'}
          </button>
        )}
      </div>
      <div className="flex-1 overflow-y-auto p-3">
        <div className="grid grid-cols-2 gap-2 content-start">
          {thumbnails.map((t) => {
            const mi = t.matchInfo
            const borderColor = mi?.strong_match
              ? 'ring-2 ring-dragon-green'
              : mi?.match
                ? 'ring-2 ring-dragon-yellow'
                : selectedId === t.groupId
                  ? 'ring-2 ring-dragon-blue ring-offset-1 ring-offset-dragon-surface'
                  : 'hover:ring-1 hover:ring-dragon-gray3'

            return (
              <button
                key={t.key}
                onClick={() => onSelect({ id: t.groupId, ...(items.find((i) => i.id === t.groupId) || {}) })}
                className={`group relative flex flex-col rounded-lg overflow-hidden cursor-pointer text-left transition-all duration-150 ${borderColor}`}
              >
                <div className="relative aspect-[4/3] bg-dragon-input overflow-hidden">
                  <img src={t.imageUrl} alt="" className="w-full h-full object-cover" loading="lazy" />
                  <div className={`absolute top-1.5 right-1.5 px-1.5 py-0.5 rounded text-[9px] font-bold tracking-wider ${
                    mi?.strong_match
                      ? 'bg-dragon-green/20 text-dragon-green border border-dragon-green/40'
                      : mi?.match
                        ? 'bg-dragon-yellow/20 text-dragon-yellow border border-dragon-yellow/40'
                        : t.isOk
                          ? 'bg-dragon-green/20 text-dragon-green border border-dragon-green/40'
                          : 'bg-dragon-red/20 text-dragon-red border border-dragon-red/40'
                  }`}>
                    {mi?.strong_match ? 'MATCH' : mi?.match ? 'PARCIAL' : t.isOk ? 'OK' : 'NG'}
                  </div>
                  {mi && (
                    <div className="absolute bottom-1.5 right-1.5 px-1 py-0.5 rounded text-[8px] font-bold bg-black/60 text-dragon-fg">
                      {mi.motor_text === mi.label_text ? '100%' : `${(mi.similarity * 100).toFixed(0)}%`}
                    </div>
                  )}
                </div>
                <div className="bg-dragon-input px-2 py-1.5 min-h-0">
                  <div className="text-[9px] text-dragon-green font-mono truncate" title={t.ocrText}>
                    {t.ocrText || '(sin texto)'}
                  </div>
                  <div className="text-[8px] text-dragon-gray3 mt-0.5 truncate">{t.source}</div>
                </div>
              </button>
            )
          })}
        </div>
      </div>
    </div>
  )
}

function _computeLocalMatch(detections) {
  if (!detections?.length) return null
  const nm = detections.find((d) => d.class_name === 'nmotor' && d.ocr_text)
  const net = detections.find((d) => d.class_name === 'netiqueta' && d.ocr_text)
  if (!nm?.ocr_text || !net?.ocr_text) return null
  const res = _computeMatch(net.ocr_text.trim(), nm.ocr_text.trim())
  return { match: res.match === true, strong_match: res.match === true, similarity: res.similarity, motor_text: nm.ocr_text, label_text: net.ocr_text }
}

function _normalizeNumber(t) {
  if (!t) return ''
  const upper = String(t).toUpperCase()
    .replace(/O/g, '0').replace(/I/g, '1').replace(/L/g, '1')
  const clean = upper.replace(/\b(?:ETIQUETA|MOTOR|CHASIS|SERIAL|NUMERO|NRO|CODIGO|COD|BARCODE|MODELO|OK|NG)\b/g, ' ')
  return clean.replace(/[^A-Z0-9]/g, '')
}

function _lcs(a, b) {
  const m = a.length, n = b.length
  const dp = Array.from({ length: m + 1 }, () => Array(n + 1).fill(0))
  let best = 0, end = 0
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      if (a[i - 1] === b[j - 1]) {
        dp[i][j] = dp[i - 1][j - 1] + 1
        if (dp[i][j] > best) { best = dp[i][j]; end = i }
      }
    }
  }
  return a.slice(end - best, end)
}

function _computeMatch(etiquetaNumber, motorNumber) {
  const a = _normalizeNumber(motorNumber)
  const b = _normalizeNumber(etiquetaNumber)
  if (!a || !b) return { match: null, similarity: 0 }
  if (b.includes(a)) return { match: true, similarity: 1 }
  const lcs = _lcs(a, b)
  const similarity = a.length ? lcs.length / a.length : 0
  return { match: false, similarity }
}
