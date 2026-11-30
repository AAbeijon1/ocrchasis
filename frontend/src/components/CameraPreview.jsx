import { useRef, useEffect, useState, useCallback } from 'react'
import axios from 'axios'
import API_BASE from '../config.js'

const DRAGON_GREEN = '#87a987'
const DRAGON_RED = '#c4746e'
const DRAGON_YELLOW = '#c8a95a'
const DRAGON_BG = '#1D1C19'

// Recuadro guía en coordenadas relativas del frame (el usuario alinea el número ahí)
const GUIDE = { x0: 0.15, y0: 0.32, x1: 0.85, y1: 0.68 }

export default function CameraPreview({ onClose, rtspUrl: rtspUrlProp, onRtspUrlChange, onOpenMetrics, readerMode = false }) {
  const videoRef = useRef(null)
  const displayCanvasRef = useRef(null)
  const dispSrcRef = useRef(null)
  const rtspImgRef = useRef(null)
  const rafRef = useRef(0)
  const fileInputRef = useRef(null)
  const pickedRef = useRef(null)
  const streamRef = useRef(null)
  const printedRef = useRef(null)
  const timingsRef = useRef({})
  const previewShownAtRef = useRef(0)

  const [ready, setReady] = useState(false)
  const [error, setError] = useState(null)
  const [history, setHistory] = useState([])
  const [showHistory, setShowHistory] = useState(true)
  const [rtspMode, setRtspMode] = useState(false)
  const [rtspUrl, setRtspUrl] = useState(rtspUrlProp || '')
  const [showRtspInput, setShowRtspInput] = useState(!!rtspUrlProp)
  const [rtspError, setRtspError] = useState(null)

  // flujo manual: step (motor|etiqueta|done), stage (aim|loading|preview|result)
  const [step, setStep] = useState('motor')
  const [stage, setStage] = useState('aim')
  const [pendingPreview, setPendingPreview] = useState(null)
  const [motorCrop, setMotorCrop] = useState(null)
  const [labelCrop, setLabelCrop] = useState(null)
  const [result, setResult] = useState(null)
  const [ocrError, setOcrError] = useState(null)

  useEffect(() => {
    setRtspUrl(rtspUrlProp || '')
  }, [rtspUrlProp])

  const startRtsp = useCallback(async () => {
    const url = rtspUrl.trim()
    if (!url) { setRtspError('Ingresa una URL RTSP'); return }
    setRtspError(null)
    try {
      const res = await axios.post(`${API_BASE}/api/v1/rtsp/start`, { url }, { timeout: 10000 })
      if (res.data?.success) {
        setRtspMode(true)
        setShowRtspInput(false)
      } else {
        setRtspError(res.data?.error || 'No se pudo iniciar el RTSP')
      }
    } catch { setRtspError('Error al conectar con el servidor RTSP') }
  }, [rtspUrl])

  const stopRtsp = useCallback(async () => {
    try { await axios.post(`${API_BASE}/api/v1/rtsp/stop`, {}, { timeout: 10000 }) } catch { /* ignore */ }
    setRtspMode(false)
    setRtspError(null)
    if (onRtspUrlChange) onRtspUrlChange('')
  }, [onRtspUrlChange])

  const loadHistory = useCallback(async () => {
    try {
      const res = await axios.get(`${API_BASE}/api/v1/sessions/report?match=all&t=${Date.now()}`, { timeout: 8000 })
      if (res.data?.success) setHistory(res.data.sessions || [])
    } catch { /* ignore */ }
  }, [])

  useEffect(() => {
    loadHistory()
    const t = setInterval(loadHistory, 5000)
    return () => clearInterval(t)
  }, [loadHistory])

  // ---- cámara: dibujo en pantalla + recuadro guía ----
  const drawLoop = useCallback(() => {
    const canvas = displayCanvasRef.current
    const src = dispSrcRef.current
    if (canvas) {
      const ctx = canvas.getContext('2d')
      const cw = canvas.clientWidth
      const ch = canvas.clientHeight
      if (cw > 0 && ch > 0) {
        canvas.width = cw
        canvas.height = ch
        ctx.fillStyle = DRAGON_BG
        ctx.fillRect(0, 0, cw, ch)

        const dw = src ? src.width : 0
        const dh = src ? src.height : 0
        if (src && dw > 0 && dh > 0) {
          const scale = Math.min(cw / dw, ch / dh)
          const vw = dw * scale
          const vh = dh * scale
          const dx = (cw - vw) / 2
          const dy = (ch - vh) / 2
          ctx.drawImage(src, dx, dy, vw, vh)

          if (stage === 'aim') {
            const bx = dx + GUIDE.x0 * vw
            const by = dy + GUIDE.y0 * vh
            const bw = (GUIDE.x1 - GUIDE.x0) * vw
            const bh = (GUIDE.y1 - GUIDE.y0) * vh
            // oscurecer fuera del recuadro
            ctx.fillStyle = 'rgba(0,0,0,0.45)'
            ctx.fillRect(dx, dy, vw, by - dy)
            ctx.fillRect(dx, by + bh, vw, dy + vh - by - bh)
            ctx.fillRect(dx, by, bx - dx, bh)
            ctx.fillRect(bx + bw, by, dx + vw - bx - bw, bh)
            // borde del recuadro
            ctx.strokeStyle = DRAGON_GREEN
            ctx.lineWidth = Math.max(3, Math.min(5, scale * 3))
            ctx.strokeRect(bx, by, bw, bh)
          }
        }
      }
    }
    rafRef.current = requestAnimationFrame(drawLoop)
  }, [stage])

  useEffect(() => {
    rafRef.current = requestAnimationFrame(drawLoop)
    return () => cancelAnimationFrame(rafRef.current)
  }, [drawLoop])

  const mirrorDisplay = useCallback(() => {
    const src = dispSrcRef.current
    const video = videoRef.current
    if (src && video && video.videoWidth) {
      const vw = video.videoWidth
      const vh = video.videoHeight
      src.width = vw
      src.height = vh
      src.getContext('2d').drawImage(video, 0, 0, vw, vh)
    }
  }, [])

  const startCamera = useCallback(async () => {
    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setError('Sin cámara disponible (requiere HTTPS o localhost). Usá SELECCIONAR.')
        return
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      })
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play().catch(() => {})
      }
      setReady(true)
      setError(null)
    } catch (e) {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setError('Sin cámara disponible (requiere HTTPS o localhost). Usá SELECCIONAR.')
      } else if (e && e.name === 'NotAllowedError') {
        setError('Permiso de cámara denegado')
      } else {
        setError((e && e.message) || 'No se pudo acceder a la cámara')
      }
    }
  }, [])

  useEffect(() => {
    startCamera()
    return () => {
      cancelAnimationFrame(rafRef.current)
      if (streamRef.current) streamRef.current.getTracks().forEach((t) => t.stop())
    }
  }, [startCamera])

  useEffect(() => {
    if (!ready) return
    mirrorDisplay()
    const timer = setInterval(() => {
      if (!pickedRef.current && !rtspMode) mirrorDisplay()
    }, 150)
    return () => clearInterval(timer)
  }, [ready, mirrorDisplay, rtspMode])

  const handleFilePicked = useCallback((e) => {
    const file = e.target.files && e.target.files[0]
    e.target.value = ''
    if (!file) return
    const img = new Image()
    const url = URL.createObjectURL(file)
    img.onload = () => {
      pickedRef.current = img
      const src = dispSrcRef.current
      src.width = img.naturalWidth
      src.height = img.naturalHeight
      src.getContext('2d').drawImage(img, 0, 0, img.naturalWidth, img.naturalHeight)
      URL.revokeObjectURL(url)
    }
    img.onerror = () => URL.revokeObjectURL(url)
    img.src = url
  }, [])

  // ---- captura del recuadro guía (frame completo, alta resolución) ----
  const captureCrop = useCallback(() => {
    const src = rtspMode ? rtspImgRef.current : (pickedRef.current || videoRef.current)
    if (!src) return null
    const sw = src.videoWidth || src.naturalWidth || src.width
    const sh = src.videoHeight || src.naturalHeight || src.height
    if (!sw || !sh) return null

    const full = document.createElement('canvas')
    full.width = sw
    full.height = sh
    full.getContext('2d').drawImage(src, 0, 0, sw, sh)

    const x0 = Math.round(sw * GUIDE.x0)
    const y0 = Math.round(sh * GUIDE.y0)
    const x1 = Math.round(sw * GUIDE.x1)
    const y1 = Math.round(sh * GUIDE.y1)
    if (x1 - x0 < 16 || y1 - y0 < 16) return null

    const crop = document.createElement('canvas')
    crop.width = x1 - x0
    crop.height = y1 - y0
    crop.getContext('2d').drawImage(full, -x0, -y0)
    return crop
  }, [rtspMode])

  const cropToBlob = useCallback((crop) => new Promise((resolve, reject) => {
    crop.toBlob((blob) => blob ? resolve(blob) : reject(new Error('sin blob')), 'image/jpeg', 0.92)
  }), [])

  // ---- OCR manual por OpenRouter ----
  const handleOk = useCallback(async () => {
    if (stage !== 'aim') return
    const crop = captureCrop()
    if (!crop) { setOcrError('No se pudo capturar el recuadro'); return }
    if (step === 'motor') {
      // Nuevo ciclo: reiniciar el roadmap de tiempos del procedimiento.
      timingsRef.current = { flow: 'manual', _cycleStart: performance.now() }
    }
    setStage('loading')
    setOcrError(null)
    const tRead = performance.now()
    try {
      const blob = await cropToBlob(crop)
      const form = new FormData()
      form.append('file', blob, 'crop.jpg')
      form.append('kind', step)
      const res = await axios.post(`${API_BASE}/api/v1/preview/manual-read`, form, { timeout: 60000 })
      const readMs = Math.round(performance.now() - tRead)
      if (step === 'motor') timingsRef.current.deteccion_motor_ms = readMs
      else timingsRef.current.deteccion_etiqueta_ms = readMs
      const text = (res.data && res.data.text || '').trim()
      if (res.data?.success && text) {
        setPendingPreview({ kind: step, url: crop.toDataURL('image/jpeg', 0.92), text, blob })
        previewShownAtRef.current = performance.now()
        setStage('preview')
      } else {
        setOcrError(step === 'motor' ? 'No se leyó el número de MOTOR. Reintente encuadrando mejor.' : 'No se leyó el número de ETIQUETA. Reintente encuadrando mejor.')
        setStage('aim')
      }
    } catch {
      setOcrError('Error de conexión con el OCR')
      setStage('aim')
    }
  }, [stage, step, captureCrop, cropToBlob])

  const handlePreviewRetry = useCallback(() => {
    setPendingPreview(null)
    setOcrError(null)
    setStage('aim')
  }, [])

  const handlePreviewConfirm = useCallback(async () => {
    if (!pendingPreview) return
    const now = performance.now()
    const confirmMs = previewShownAtRef.current ? Math.round(now - previewShownAtRef.current) : 0
    if (pendingPreview.kind === 'motor') {
      timingsRef.current.confirmacion_motor_ms = confirmMs
      setMotorCrop({ text: pendingPreview.text, blob: pendingPreview.blob })
      setPendingPreview(null)
      setOcrError(null)
      setStep('etiqueta')
      setStage('aim')
      return
    }
    timingsRef.current.confirmacion_etiqueta_ms = confirmMs
    // etiqueta confirmada: armar la sesión completa
    setLabelCrop({ text: pendingPreview.text, blob: pendingPreview.blob })
    setPendingPreview(null)
    setStage('loading')
    setOcrError(null)
    const tSave = performance.now()
    const cycleStart = timingsRef.current._cycleStart || tSave
    const payloadTimings = { ...timingsRef.current, total_ms: Math.round(tSave - cycleStart) }
    delete payloadTimings._cycleStart
    try {
      const form = new FormData()
      form.append('motor_file', motorCrop.blob, 'motor.jpg')
      form.append('etiqueta_file', pendingPreview.blob, 'etiqueta.jpg')
      form.append('motor_text', motorCrop.text)
      form.append('etiqueta_text', pendingPreview.text)
      form.append('timings', JSON.stringify(payloadTimings))
      const res = await axios.post(`${API_BASE}/api/v1/preview/manual-save`, form, { timeout: 30000 })
      timingsRef.current.guardado_ms = Math.round(performance.now() - tSave)
      if (res.data?.success) {
        setResult(res.data)
        setStep('done')
        setStage('result')
        loadHistory()
      } else {
        setOcrError(res.data?.error || 'No se pudo guardar la sesión')
        setStage('aim')
      }
    } catch {
      setOcrError('Error de conexión al guardar')
      setStage('aim')
    }
  }, [pendingPreview, motorCrop, loadHistory])

  const printToZebra = useCallback(async (motor, barcode) => {
    if (!motor) return false
    try {
      const res = await axios.post(`${API_BASE}/api/v1/label/print`, {
        motor_text: motor, barcode_text: barcode || motor,
      }, { timeout: 15000 })
      return res.data?.success === true
    } catch { return false }
  }, [])

  const handlePrintResult = useCallback(async () => {
    if (!result?.motor_text) return
    // La etiqueta impresa lleva el NÚMERO DE MOTOR (fuente de verdad).
    await printToZebra(result.motor_text, result.motor_text)
  }, [result, printToZebra])

  // NOTA: la impresión en NG la hace el BACKEND al persistir (manual_save).
  // El botón IMPRIMIR ETIQUETA queda como reimpresión manual (1 copia extra).
  // No hay auto-print en el frontend para no duplicar la etiqueta.

  const handleReprint = useCallback(async (s) => {
    const motor = s.motor_text || ''
    if (!motor) return
    // Reimpresión: la etiqueta lleva el NÚMERO DE MOTOR.
    await printToZebra(motor, motor)
  }, [printToZebra])

  const handleAlign = useCallback(async () => {
    try {
      await axios.post(`${API_BASE}/api/v1/label/align`, {}, { timeout: 15000 })
    } catch { /* ignore */ }
  }, [])

  const handleReset = useCallback(() => {
    setStep('motor')
    setStage('aim')
    setPendingPreview(null)
    setMotorCrop(null)
    setLabelCrop(null)
    setResult(null)
    setOcrError(null)
    printedRef.current = null
    timingsRef.current = {}
    previewShownAtRef.current = 0
  }, [])

  // Modo lector: tras mostrar el resultado un instante, resetea solo a la
  // siguiente captura (sin tocar nada) para no cachear la detección anterior.
  useEffect(() => {
    if (!readerMode || stage !== 'result' || !result) return
    const t = setTimeout(handleReset, 4000)
    return () => clearTimeout(t)
  }, [readerMode, stage, result, handleReset])

  const goToCamera = useCallback(() => {
    pickedRef.current = null
    if (!ready) startCamera()
  }, [ready, startCamera])

  const legend = step === 'motor'
    ? 'PRESIONE OK CUANDO TENGA EL NÚMERO DE MOTOR DENTRO DEL CUADRADO'
    : step === 'etiqueta'
      ? 'PRESIONE OK CUANDO TENGA EL NÚMERO DE ETIQUETA DENTRO DEL CUADRADO'
      : ''

  const busy = stage === 'loading'

  return (
    <div className="fixed inset-0 z-50 bg-black flex flex-col">
      <div className="flex items-center justify-between gap-3 px-3 sm:px-4 h-14 border-b border-dragon-border bg-dragon-surface shrink-0">
        <span className="text-dragon-green text-xs sm:text-sm font-bold tracking-[0.2em] whitespace-nowrap">{readerMode ? 'LECTOR' : 'CAPTURA MANUAL'}</span>
        <span className={`text-[10px] tracking-wider truncate min-w-0 ${busy ? 'text-dragon-yellow' : 'text-dragon-green'}`}>
          {busy ? 'PROCESANDO...' : (step === 'motor' ? 'PASO 1/2 · MOTOR' : step === 'etiqueta' ? 'PASO 2/2 · ETIQUETA' : 'COMPLETADO')}
        </span>
        {onOpenMetrics && (
          <button onClick={onOpenMetrics} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-yellow border border-dragon-yellow/40 hover:bg-dragon-border2 shrink-0">
            MÉTRICAS
          </button>
        )}
        <button onClick={onClose} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-red border border-dragon-red/40 hover:bg-dragon-border2 shrink-0">
          CERRAR
        </button>
      </div>

      {/* Zona principal: cámara + panel lateral de historial */}
      <div className="flex-1 flex min-h-0">
        <div className="flex-1 relative min-h-0">
          {rtspMode ? (
            <div className="relative w-full h-full">
              <img ref={rtspImgRef} src={`${API_BASE}/api/v1/rtsp/mjpeg`} alt="RTSP"
                className="w-full h-full object-fill" crossOrigin="anonymous" />
              {stage === 'aim' && (
                <div className="absolute border-2 pointer-events-none"
                  style={{
                    left: `${GUIDE.x0 * 100}%`, top: `${GUIDE.y0 * 100}%`,
                    width: `${(GUIDE.x1 - GUIDE.x0) * 100}%`, height: `${(GUIDE.y1 - GUIDE.y0) * 100}%`,
                    borderColor: DRAGON_GREEN,
                    boxShadow: 'inset 0 0 0 0, 0 0 0 9999px rgba(0,0,0,0.45)',
                  }}>
                </div>
              )}
              {!ready && (
                <div className="absolute inset-0 flex items-center justify-center text-dragon-gray2 text-sm tracking-widest">
                  ESPERANDO STREAM...
                </div>
              )}
            </div>
          ) : (
            <>
              <video ref={videoRef} autoPlay muted playsInline className="hidden" />
              <canvas ref={displayCanvasRef} className="w-full h-full" />
            </>
          )}

          {/* Leyenda de guía */}
          {stage === 'aim' && legend && (
            <div className="absolute inset-x-0 top-6 flex justify-center px-4 pointer-events-none">
              <div className="px-5 py-2.5 rounded-xl border-2 bg-black/85 text-center shadow-2xl max-w-[95%]" style={{ borderColor: DRAGON_YELLOW }}>
                <div className="text-lg font-black tracking-wider" style={{ color: DRAGON_YELLOW }}>
                  {legend}
                </div>
              </div>
            </div>
          )}

          {/* Ocupado */}
          {busy && (
            <div className="absolute inset-0 z-20 flex flex-col items-center justify-center bg-black/60">
              <div className="inline-block w-10 h-10 border-4 border-dragon-green border-t-transparent rounded-full animate-spin mb-3" />
              <div className="text-dragon-yellow text-sm tracking-widest">LEYENDO CON OPENROUTER...</div>
            </div>
          )}

          {/* Confirmación del OCR: preview del crop + número leído */}
          {stage === 'preview' && pendingPreview && (
            <div className="absolute inset-0 z-30 flex items-center justify-center bg-black/70 px-4">
              <div className="w-[340px] max-w-full rounded-xl border-2 bg-dragon-surface p-4 shadow-2xl text-center" style={{ borderColor: DRAGON_YELLOW }}>
                <div className="text-[11px] font-bold tracking-[0.2em] text-dragon-yellow mb-2">
                  {pendingPreview.kind === 'motor' ? '¿NÚMERO DE MOTOR CORRECTO?' : '¿NÚMERO DE ETIQUETA CORRECTO?'}
                </div>
                {pendingPreview.url ? (
                  <img src={pendingPreview.url} alt="captura" className="w-full h-48 object-contain rounded border border-dragon-border bg-black" />
                ) : (
                  <div className="w-full h-48 flex items-center justify-center text-dragon-gray3 text-xs tracking-widest">SIN PREVIEW</div>
                )}
                <div className="mt-2 font-mono font-bold text-lg text-dragon-green tracking-wider break-all">
                  {pendingPreview.text || ''}
                </div>
                <div className="mt-3 flex gap-2">
                  <button onClick={handlePreviewRetry} className="flex-1 h-10 rounded-md text-[11px] font-bold tracking-wider bg-dragon-red/15 text-dragon-red border border-dragon-red/50 hover:bg-dragon-red/25">
                    NO · REINTENTAR
                  </button>
                  <button onClick={handlePreviewConfirm} className="flex-1 h-10 rounded-md text-[11px] font-bold tracking-wider bg-dragon-green/15 text-dragon-green border border-dragon-green/60 hover:bg-dragon-green/25">
                    SÍ · CONTINUAR
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Resultado final */}
          {stage === 'result' && result && (
            <div className="absolute inset-0 z-30 flex items-center justify-center bg-black/70 px-4">
              <div className="w-[360px] max-w-full rounded-xl border-2 bg-dragon-surface p-4 shadow-2xl text-center"
                style={{ borderColor: result.match === true ? DRAGON_GREEN : result.match === false ? DRAGON_RED : DRAGON_YELLOW }}>
                <div className={`text-2xl font-black tracking-widest ${
                  result.match === true ? 'text-dragon-green' : result.match === false ? 'text-dragon-red' : 'text-dragon-gray3'}`}>
                  {result.match === true ? 'OK' : result.match === false ? 'NG' : 'SIN MATCH'}
                </div>
                <div className="mt-2 text-[10px] text-dragon-gray2 uppercase tracking-wider">MOTOR</div>
                <div className="font-mono font-bold text-base text-dragon-green break-all">{result.motor_text || ''}</div>
                <div className="mt-1 text-[10px] text-dragon-gray2 uppercase tracking-wider">ETIQUETA</div>
                <div className="font-mono font-bold text-base text-dragon-yellow break-all">{result.etiqueta_text || ''}</div>
                {typeof result.similarity === 'number' && (
                  <div className="mt-1 text-[10px] text-dragon-gray3 font-mono">similitud {(result.similarity * 100).toFixed(0)}%</div>
                )}
                {result.match === false && (
                  result.printed === false ? (
                    <div className="mt-2 text-[11px] font-bold text-dragon-red bg-dragon-red/10 border border-dragon-red/40 rounded px-2 py-1">
                      NO SE PUDO IMPRIMIR · Tocá IMPRIMIR o revisá la impresora
                    </div>
                  ) : (
                    <div className="mt-2 text-[11px] font-bold text-dragon-yellow">ETIQUETA ENVIADA A IMPRIMIR</div>
                  )
                )}
                <div className="mt-3 flex gap-2">
                  <button onClick={handleReset} className="flex-1 h-10 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-gray2 border border-dragon-border hover:bg-dragon-border2">
                    NUEVA CAPTURA
                  </button>
                  <button onClick={handlePrintResult} className="flex-1 h-10 rounded-md text-[11px] font-bold tracking-wider bg-dragon-green/15 text-dragon-green border border-dragon-green/60 hover:bg-dragon-green/25">
                    IMPRIMIR ETIQUETA
                  </button>
                </div>
              </div>
            </div>
          )}

          {!ready && !rtspMode && !error && (
            <div className="absolute inset-0 flex items-center justify-center text-dragon-gray2 text-sm tracking-widest">
              INICIANDO CAMARA...
            </div>
          )}
          {error && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 text-center px-6">
              <div className="text-dragon-red text-sm tracking-widest">{error}</div>
              <button onClick={() => fileInputRef.current && fileInputRef.current.click()} className="h-9 px-5 rounded-md text-[11px] font-bold tracking-wider bg-dragon-green/15 text-dragon-green border border-dragon-green/60 hover:bg-dragon-green/25">
                SELECCIONAR IMAGEN
              </button>
              <button onClick={startCamera} className="h-9 px-5 rounded-md text-[11px] font-bold bg-dragon-border text-dragon-gray2 border border-dragon-border hover:bg-dragon-border2">
                REINTENTAR CAMARA
              </button>
              <button onClick={onClose} className="h-9 px-5 rounded-md text-[11px] font-bold bg-dragon-border text-dragon-red border border-dragon-red/40 hover:bg-dragon-border2">
                CERRAR
              </button>
            </div>
          )}

          {/* Botón para abrir/cerrar el panel de historial */}
          {!readerMode && (
            <button
              onClick={() => setShowHistory((s) => !s)}
              className="absolute top-3 right-3 h-9 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-surface border border-dragon-border text-dragon-blue hover:bg-dragon-border2"
            >
              {showHistory ? 'OCULTAR HISTORIAL' : 'HISTORIAL'}
            </button>
          )}
        </div>

        {/* Panel lateral: historial + reimprimir */}
        {showHistory && !readerMode && (
          <div className="w-[300px] shrink-0 max-md:absolute max-md:inset-y-0 max-md:right-0 max-md:z-20 max-md:w-[260px] max-md:shadow-2xl border-l border-dragon-border bg-dragon-surface flex flex-col min-h-0">
            <div className="px-3 py-2 text-[10px] text-dragon-gray2 uppercase tracking-[0.2em] border-b border-dragon-border shrink-0 flex items-center justify-between">
              <span>HISTORIAL</span>
              <button onClick={() => setShowHistory(false)} className="md:hidden h-6 w-6 flex items-center justify-center rounded text-dragon-gray3 hover:text-dragon-fg">&times;</button>
            </div>
            <div className="flex-1 overflow-auto p-2">
              {history.length === 0 ? (
                <div className="text-dragon-gray3 text-[10px] text-center py-6">SIN CONTROLES</div>
              ) : (
                history.map((s, i) => {
                  const ok = s.match_result === true
                  const ng = s.match_result === false
                  return (
                    <div key={s.id} className="mb-1.5 rounded border border-dragon-border bg-dragon-input/40 p-2">
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-[9px] text-dragon-gray3 font-mono">
                          {s.timestamp ? new Date(s.timestamp).toLocaleTimeString() : ''}
                        </span>
                        {ok || ng ? (
                          <span className={`px-1.5 py-0.5 rounded text-[9px] font-bold ${ok ? 'bg-dragon-green/20 text-dragon-green' : 'bg-dragon-red/20 text-dragon-red'}`}>
                            {ok ? 'OK' : 'NG'}
                          </span>
                        ) : (
                          <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-dragon-gray3/20 text-dragon-gray2">—</span>
                        )}
                      </div>
                      <div className="text-[10px] font-mono text-dragon-green truncate" title={s.motor_text}>
                        {s.motor_text || '—'}
                      </div>
                      <div className="text-[10px] font-mono text-dragon-yellow truncate" title={s.judged_text || s.label_text || s.barcode_text}>
                        {s.judged_text || s.label_text || s.barcode_text || '—'}
                      </div>
                       {ng && (
                         <button
                           onClick={() => handleReprint(s)}
                           className="mt-1.5 w-full px-2 py-1 rounded text-[9px] font-bold tracking-wider bg-dragon-yellow/15 text-dragon-yellow border border-dragon-yellow/40 hover:bg-dragon-yellow/25"
                         >
                           REIMPRIMIR ETIQUETA
                         </button>
                       )}
                       {ok && (
                         <button
                           onClick={() => handleReprint(s)}
                           className="mt-1.5 w-full px-2 py-1 rounded text-[9px] font-bold tracking-wider bg-dragon-green/15 text-dragon-green border border-dragon-green/40 hover:bg-dragon-green/25"
                         >
                           IMPRIMIR
                         </button>
                       )}
                     </div>
                  )
                })
              )}
            </div>
          </div>
        )}
      </div>

      {/* Barra inferior de acciones */}
      <div className="px-4 py-2.5 border-t border-dragon-border bg-dragon-surface shrink-0 flex items-center gap-2 flex-wrap">
        {!readerMode && (
          <button onClick={handleReset} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-gray2 border border-dragon-border hover:bg-dragon-border2">
            REINICIAR
          </button>
        )}
        {!readerMode && (
          <button onClick={() => fileInputRef.current && fileInputRef.current.click()} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-yellow border border-dragon-yellow/40 hover:bg-dragon-border2">
            SELECCIONAR
          </button>
        )}
        {!readerMode && pickedRef.current && (
          <button onClick={goToCamera} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-gray2 border border-dragon-border hover:bg-dragon-border2">
            CAMARA
          </button>
        )}
        {!readerMode && !rtspMode && (
          <button onClick={() => setShowRtspInput((s) => !s)} className={`h-8 px-3 rounded-md text-[11px] font-bold tracking-wider ${showRtspInput ? 'bg-dragon-blue/20 text-dragon-blue border border-dragon-blue/40' : 'bg-dragon-border text-dragon-blue border border-dragon-blue/40 hover:bg-dragon-border2'}`}>
            RTSP
          </button>
        )}
        {!readerMode && rtspMode && (
          <button onClick={stopRtsp} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-red/15 text-dragon-red border border-dragon-red/40 hover:bg-dragon-red/25">
            DETENER RTSP
          </button>
        )}
        {!busy && (
          <button onClick={handleAlign} title="Calibrar impresora y avanzar a una etiqueta nueva"
            className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-blue border border-dragon-blue/40 hover:bg-dragon-border2">
            ALINEAR
          </button>
        )}
        <div className="flex-1" />
        {stage === 'aim' && (
          <button onClick={handleOk} disabled={busy}
            className="h-12 px-8 rounded-lg text-sm font-black tracking-[0.25em] bg-dragon-green/20 text-dragon-green border-2 border-dragon-green/70 hover:bg-dragon-green/30 active:scale-95 shadow-[0_0_12px_rgba(135,169,135,0.5)]">
            OK
          </button>
        )}
      </div>

      {ocrError && (
        <div className="px-4 py-1.5 text-dragon-red text-[11px] tracking-wider">
          {ocrError}
        </div>
      )}

      {showRtspInput && !rtspMode && (
        <div className="px-4 py-2 border-t border-dragon-border bg-dragon-input/40 flex items-center gap-2">
          <input
            type="text"
            value={rtspUrl}
            onChange={(e) => { if (onRtspUrlChange) onRtspUrlChange(e.target.value); setRtspUrl(e.target.value) }}
            placeholder="rtsp://usuario:pass@ip:554/canal"
            className="flex-1 h-8 px-2 rounded text-[11px] font-mono bg-dragon-input border border-dragon-border text-dragon-fg placeholder-dragon-gray3 outline-none focus:border-dragon-blue/50"
            onKeyDown={(e) => { if (e.key === 'Enter') startRtsp() }}
          />
          <button onClick={startRtsp} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-blue/15 text-dragon-blue border border-dragon-blue/40 hover:bg-dragon-blue/25">
            CONECTAR
          </button>
        </div>
      )}
      {rtspError && (
        <div className="px-4 py-1.5 text-dragon-red text-[11px] tracking-wider">
          {rtspError}
        </div>
      )}

      <canvas ref={dispSrcRef} className="hidden" />
      <input ref={fileInputRef} type="file" accept="image/*" className="hidden" onChange={handleFilePicked} />
    </div>
  )
}