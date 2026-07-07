import { useRef, useEffect, useState } from 'react'

const DRAGON_GREEN = '#87a987'
const DRAGON_RED = '#c4746e'
const NETIQUETA_ORANGE = '#c4b28a'
const DRAGON_BG = '#1D1C19'

export default function InspectionView({ imageUrl, detections = [] }) {
  const canvasRef = useRef(null)
  const containerRef = useRef(null)
  const [dims, setDims] = useState({ w: 800, h: 600 })
  const [img, setImg] = useState(null)

  useEffect(() => {
    if (!imageUrl) { setImg(null); return }
    const load = new Image()
    load.crossOrigin = 'anonymous'
    load.onload = () => {
      setImg(load)
      if (containerRef.current) {
        const rect = containerRef.current.getBoundingClientRect()
        setDims({ w: rect.width, h: rect.height })
      }
    }
    load.src = imageUrl
  }, [imageUrl])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas || !img) return
    const ctx = canvas.getContext('2d')
    canvas.width = dims.w
    canvas.height = dims.h

    const iw = img.naturalWidth
    const ih = img.naturalHeight
    const scale = Math.min(dims.w / iw, dims.h / ih)
    const ow = iw * scale
    const oh = ih * scale
    const ox = (dims.w - ow) / 2
    const oy = (dims.h - oh) / 2

    ctx.fillStyle = DRAGON_BG
    ctx.fillRect(0, 0, dims.w, dims.h)
    ctx.drawImage(img, ox, oy, ow, oh)

    if (!detections.length) return

    for (const d of detections) {
      const bbox = d.bbox
      if (!bbox) continue
      const isNmotor = d.class_name === 'nmotor'
      const color = isNmotor ? DRAGON_GREEN : NETIQUETA_ORANGE

      const sx = bbox.x1 * scale + ox
      const sy = bbox.y1 * scale + oy
      const sw = (bbox.x2 - bbox.x1) * scale
      const sh = (bbox.y2 - bbox.y1) * scale

      ctx.strokeStyle = color
      ctx.lineWidth = Math.max(2, Math.min(4, scale * 2))
      ctx.strokeRect(sx, sy, sw, sh)
      drawCornerMarkers(ctx, sx, sy, sw, sh, color, scale)

      const ocrText = d.ocr_text || ''
      if (!ocrText) continue

      const chars = ocrText.split('')
      const charSize = Math.max(12, Math.min(22, 16 * scale))
      const pad = Math.max(2, Math.min(4, 2 * scale))
      const cellW = charSize * 0.7 + pad * 2
      const cellH = charSize + pad * 2 + 2
      const totalW = chars.length * cellW
      const startX = sx + (sw - totalW) / 2
      const rowY = sy - cellH - 6 * scale

      if (rowY < 4) continue

      ctx.save()
      chars.forEach((ch, i) => {
        const cx = startX + i * cellW
        const cy = rowY
        ctx.fillStyle = 'rgba(135, 169, 135, 0.12)'
        ctx.fillRect(cx, cy, cellW, cellH)
        ctx.strokeStyle = 'rgba(135, 169, 135, 0.5)'
        ctx.lineWidth = 0.5
        ctx.strokeRect(cx, cy, cellW, cellH)
        ctx.fillStyle = color
        ctx.font = `bold ${charSize}px "JetBrains Mono", Consolas, monospace`
        ctx.textBaseline = 'middle'
        ctx.textAlign = 'center'
        ctx.fillText(ch, cx + cellW / 2, cy + cellH / 2 + 1)
      })
      ctx.restore()
    }
  }, [img, dims, detections])

  useEffect(() => {
    if (!containerRef.current || !imageUrl) return
    const ro = new ResizeObserver((entries) => {
      for (const e of entries) {
        const { width, height } = e.contentRect
        setDims({ w: width, h: height })
      }
    })
    ro.observe(containerRef.current)
    return () => ro.disconnect()
  }, [imageUrl])

  const texts = detections.filter((d) => d.ocr_text).map((d) => ({
    label: d.class_name === 'nmotor' ? 'MOTOR' : 'ETIQUETA',
    text: d.ocr_text,
    isOk: d.is_motor !== false,
  }))

  return (
    <div ref={containerRef} className="w-full h-full relative" style={{ minHeight: 0 }}>
      <canvas ref={canvasRef} className="w-full h-full" />

      {texts.length > 0 && (
        <div className="absolute bottom-3 left-3 flex flex-col gap-1">
          {texts.map((t, i) => (
            <div key={i} className="flex items-center gap-2 bg-black/70 px-3 py-1 rounded text-[11px]">
              <span className="text-[10px] font-bold tracking-wider text-dragon-gray2">[{t.label}]</span>
              <span className={t.isOk ? 'text-dragon-green' : 'text-dragon-red'}>{t.text}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function drawCornerMarkers(ctx, x, y, w, h, color, scale) {
  const len = Math.max(12, Math.min(30, 20 * scale))
  const gap = 0
  ctx.lineWidth = Math.max(2, Math.min(4, scale * 2))
  ctx.strokeStyle = color

  ctx.beginPath()
  ctx.moveTo(x + gap, y); ctx.lineTo(x + gap + len, y)
  ctx.moveTo(x, y + gap); ctx.lineTo(x, y + gap + len)
  ctx.stroke()

  ctx.beginPath()
  ctx.moveTo(x + w - gap - len, y); ctx.lineTo(x + w - gap, y)
  ctx.moveTo(x + w, y + gap); ctx.lineTo(x + w, y + gap + len)
  ctx.stroke()

  ctx.beginPath()
  ctx.moveTo(x + gap, y + h); ctx.lineTo(x + gap + len, y + h)
  ctx.moveTo(x, y + h - gap - len); ctx.lineTo(x, y + h - gap)
  ctx.stroke()

  ctx.beginPath()
  ctx.moveTo(x + w - gap - len, y + h); ctx.lineTo(x + w - gap, y + h)
  ctx.moveTo(x + w, y + h - gap - len); ctx.lineTo(x + w, y + h - gap)
  ctx.stroke()
}
