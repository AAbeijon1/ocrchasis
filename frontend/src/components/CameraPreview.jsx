import { useRef, useEffect, useState, useCallback } from 'react'
import axios from 'axios'
import API_BASE from '../config.js'

const DRAGON_GREEN = '#87a987'
const DRAGON_RED = '#c4746e'
const DRAGON_YELLOW = '#c8a95a'
const DRAGON_BG = '#1D1C19'
const SEND_MAX_W = 640
const DETECT_INTERVAL_MS = 250 // ~4 fps: cámara y caja sincronizadas
const SHOOT_CONF = 0.60 // confianza "buena" para disparar

export default function CameraPreview({ onCapture, onClose }) {
  const videoRef = useRef(null)
  const displayCanvasRef = useRef(null)
  const workCanvasRef = useRef(null)
  const dispSrcRef = useRef(null)
  const wsRef = useRef(null)
  const streamRef = useRef(null)
  const rafRef = useRef(0)
  const detectionsRef = useRef([])
  const sendDimsRef = useRef({ w: 640, h: 480 })
  const stepRef = useRef('motor')
  const motorFileRef = useRef(null)
  const motorTextRef = useRef(null)
  const fileInputRef = useRef(null)
  const pickedRef = useRef(null)

  const [ready, setReady] = useState(false)
  const [error, setError] = useState(null)
  const [capturing, setCapturing] = useState(false)
  const [readError, setReadError] = useState(null)
  const [wsState, setWsState] = useState('connecting')
  const [step, setStep] = useState('motor')
  const [fileMode, setFileMode] = useState(false)
  const [detInfo, setDetInfo] = useState({ hasDet: false, bestConf: 0, latency: 0 })

  const changeStep = useCallback((next) => {
    stepRef.current = next
    setStep(next)
    detectionsRef.current = []
    setReadError(null)
    setDetInfo({ hasDet: false, bestConf: 0, latency: 0 })
  }, [])

  const connectWs = useCallback((retryCount = 0) => {
    const base = API_BASE.replace(/^http/, 'ws')
    const ws = new WebSocket(`${base}/api/v1/preview/detect`)
    wsRef.current = ws
    setWsState('connecting')
    ws.onopen = () => { retryCount = 0; setWsState('open') }
    ws.onerror = () => setWsState('error')
    ws.onclose = () => {
      if (wsRef.current !== ws) return
      setWsState('error')
      const delay = Math.min(1500 * Math.pow(1.6, retryCount), 8000)
      setTimeout(() => {
        if (wsRef.current === ws) connectWs(retryCount + 1)
      }, delay)
    }
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data)
        if (Array.isArray(msg.detections)) {
          detectionsRef.current = msg.detections
          const best = msg.detections.reduce((m, d) => (d.confidence > m ? d.confidence : m), 0)
          setDetInfo({ hasDet: msg.detections.length > 0, bestConf: best, latency: msg.latency_ms || 0 })
        }
      } catch { /* ignore */ }
    }
  }, [])

  const sendFrame = useCallback((source) => {
    const ws = wsRef.current
    const src = dispSrcRef.current
    const work = workCanvasRef.current
    if (!ws || !src || !work || ws.readyState !== WebSocket.OPEN) return

    const vw = source.videoWidth || source.naturalWidth || source.width
    const vh = source.videoHeight || source.naturalHeight || source.height
    if (!vw || !vh) return

    // Frame de visualización (resolución completa) — el MISMO que se analiza
    src.width = vw
    src.height = vh
    src.getContext('2d').drawImage(source, 0, 0, vw, vh)

    // Copia a 640px para detección
    const w = SEND_MAX_W
    const h = Math.round((vh / vw) * w)
    work.width = w
    work.height = h
    work.getContext('2d').drawImage(source, 0, 0, w, h)
    sendDimsRef.current = { w, h }

    work.toBlob((blob) => {
      if (!blob || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return
      const reader = new FileReader()
      reader.onloadend = () => {
        const b64 = String(reader.result).split(',')[1]
        const target = stepRef.current === 'motor' ? 'nmotor' : 'netiqueta'
        wsRef.current.send(JSON.stringify({ frame: b64, target }))
      }
      reader.readAsDataURL(blob)
    }, 'image/jpeg', 0.7)
  }, [])

  const captureAndSend = useCallback(() => {
    if (pickedRef.current || !videoRef.current) return
    sendFrame(videoRef.current)
  }, [sendFrame])

  const startCamera = useCallback(async () => {
    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setError('Sin cámara disponible (requiere HTTPS o localhost). Usá SELECCIONAR IMAGEN.')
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
        setError('Sin cámara disponible (requiere HTTPS o localhost). Usá SELECCIONAR IMAGEN.')
      } else if (e && e.name === 'NotAllowedError') {
        setError('Permiso de cámara denegado')
      } else {
        setError((e && e.message) || 'No se pudo acceder a la cámara')
      }
    }
  }, [])

  const goToCamera = useCallback(() => {
    pickedRef.current = null
    setFileMode(false)
    if (!ready) startCamera()
  }, [ready, startCamera])

  const handleFilePicked = useCallback((e) => {
    const file = e.target.files && e.target.files[0]
    e.target.value = ''
    if (!file) return
    const img = new Image()
    const url = URL.createObjectURL(file)
    img.onload = () => {
      pickedRef.current = img
      setFileMode(true)
      setError(null)
      sendFrame(img)
      URL.revokeObjectURL(url)
    }
    img.onerror = () => URL.revokeObjectURL(url)
    img.src = url
  }, [sendFrame])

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

          const { w: sw, h: sh } = sendDimsRef.current
          const isMotor = stepRef.current === 'motor'
          for (const d of detectionsRef.current) {
            const bx = (d.x1 / sw) * vw + dx
            const by = (d.y1 / sh) * vh + dy
            const bw = ((d.x2 - d.x1) / sw) * vw
            const bh = ((d.y2 - d.y1) / sh) * vh
            drawBox(ctx, bx, by, bw, bh, d.confidence, scale, isMotor)
          }
        }
      }
    }
    rafRef.current = requestAnimationFrame(drawLoop)
  }, [])

  useEffect(() => {
    connectWs()
    startCamera()

    return () => {
      cancelAnimationFrame(rafRef.current)
      if (wsRef.current) wsRef.current.close()
      if (streamRef.current) streamRef.current.getTracks().forEach((t) => t.stop())
    }
  }, [connectWs, startCamera])

  useEffect(() => {
    rafRef.current = requestAnimationFrame(drawLoop)
    const timer = setInterval(() => {
      if (!pickedRef.current) captureAndSend()
    }, DETECT_INTERVAL_MS)
    return () => {
      cancelAnimationFrame(rafRef.current)
      clearInterval(timer)
    }
  }, [drawLoop, captureAndSend])

  const makeCaptureFile = useCallback((work, src, vw, vh) => {
    return new Promise((resolve) => {
      work.width = vw
      work.height = vh
      work.getContext('2d').drawImage(src, 0, 0, vw, vh)
      work.toBlob((blob) => {
        if (!blob) return resolve(null)
        resolve(new File([blob], `cam_${Date.now()}.jpg`, { type: 'image/jpeg' }))
      }, 'image/jpeg', 0.92)
    })
  }, [])

  const readMotorText = useCallback(async (file) => {
    const form = new FormData()
    form.append('file', file)
    try {
      const res = await axios.post(`${API_BASE}/api/v1/preview/read-motor`, form, { timeout: 30000 })
      return res.data?.motor_text || ''
    } catch {
      return ''
    }
  }, [])

  const handleCapture = useCallback(async () => {
    if (capturing) return
    const work = workCanvasRef.current
    const src = dispSrcRef.current && dispSrcRef.current.width > 0 ? dispSrcRef.current : videoRef.current
    if (!work || !src) return

    const vw = src.videoWidth || src.width
    const vh = src.videoHeight || src.height
    if (!vw || !vh) return

    setCapturing(true)
    const file = await makeCaptureFile(work, src, vw, vh)
    if (!file) { setCapturing(false); return }

    if (stepRef.current === 'motor') {
      setReadError(null)
      const motorText = await readMotorText(file)
      setCapturing(false)
      if (motorText) {
        motorFileRef.current = file
        motorTextRef.current = motorText
        changeStep('etiqueta')
      } else {
        setReadError('NO SE PUDO LEER EL NUMERO DEL MOTOR - REENCUADRE Y REPITA')
      }
    } else {
      const motorFile = motorFileRef.current
      const motorText = motorTextRef.current
      motorFileRef.current = null
      motorTextRef.current = null
      setCapturing(false)
      onCapture(motorFile, file, motorText)
    }
  }, [capturing, onCapture, changeStep, makeCaptureFile, readMotorText])

  const isMotor = step === 'motor'
  const okConf = detInfo.hasDet && detInfo.bestConf >= SHOOT_CONF
  const canShoot = !capturing && (fileMode || (ready && wsState === 'open' && detInfo.hasDet))
  const hintText = isMotor ? 'ENCUADRE EL MOTOR DENTRO DE LA ZONA' : 'ENCUADRE LA ETIQUETA DENTRO DE LA ZONA'
  const searchText = isMotor ? 'BUSCANDO NMOTOR...' : 'BUSCANDO ETIQUETA...'
  const foundText = isMotor
    ? `NMOTOR ${(detInfo.bestConf * 100).toFixed(0)}% · ${detInfo.latency}ms`
    : `ETIQUETA ${(detInfo.bestConf * 100).toFixed(0)}% · ${detInfo.latency}ms`

  return (
    <div className="fixed inset-0 z-50 bg-black flex flex-col">
      <div className="flex items-center justify-between px-4 h-14 border-b border-dragon-border bg-dragon-surface shrink-0">
        <span className="text-dragon-green text-sm font-bold tracking-[0.2em]">
          {isMotor ? 'PASO 1 · CAMARA MOTOR' : 'PASO 2 · CAMARA ETIQUETA'}
        </span>
        <span className={`text-[10px] tracking-wider ${wsState === 'open' && detInfo.hasDet ? 'text-dragon-green' : wsState === 'error' ? 'text-dragon-red' : 'text-dragon-gray3'}`}>
          {wsState === 'error'
            ? 'SIN SERVICIO DE DETECCION'
            : wsState !== 'open'
              ? 'CONECTANDO DETECTOR...'
              : detInfo.hasDet
                ? foundText
                : searchText}
        </span>
        <button onClick={onClose} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-red border border-dragon-red/40 hover:bg-dragon-border2">
          CERRAR
        </button>
      </div>

      <div className="flex-1 relative min-h-0">
        <video ref={videoRef} autoPlay muted playsInline className="hidden" />
        <canvas ref={displayCanvasRef} className="w-full h-full" />
        {(ready || fileMode) && wsState === 'open' && (
          <div className="absolute bottom-16 right-4 flex flex-col items-center gap-1 pointer-events-none">
            <ConfidenceGauge conf={detInfo.bestConf} />
            <div className="px-2 py-0.5 rounded bg-black/60 border border-dragon-border text-[9px] tracking-widest text-dragon-gray2">
              {isMotor ? 'MOTOR' : 'ETIQUETA'} · {detInfo.latency}ms
            </div>
            <div className={`text-[9px] tracking-wider font-bold ${okConf ? 'text-dragon-green' : 'text-dragon-gray3'}`}>
              OK ≥ {Math.round(SHOOT_CONF * 100)}%
            </div>
          </div>
        )}
        {!ready && !error && !fileMode && (
          <div className="absolute inset-0 flex items-center justify-center text-dragon-gray2 text-sm tracking-widest">
            INICIANDO CAMARA...
          </div>
        )}
        {error && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 text-center px-6">
            <div className="text-dragon-red text-sm tracking-widest">{error}</div>
            <button
              onClick={() => fileInputRef.current && fileInputRef.current.click()}
              className="h-9 px-5 rounded-md text-[11px] font-bold tracking-wider bg-dragon-green/15 text-dragon-green border border-dragon-green/60 hover:bg-dragon-green/25"
            >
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
        {(ready || fileMode) && wsState === 'open' && !detInfo.hasDet && (
          <div className="absolute bottom-16 inset-x-0 flex justify-center pointer-events-none">
            <div className="px-4 py-1.5 rounded bg-black/60 text-dragon-gray2 text-[11px] tracking-widest border border-dragon-border">
              {hintText}
            </div>
          </div>
        )}
        {(ready || fileMode) && detInfo.hasDet && (
          <div className="absolute top-4 inset-x-0 flex justify-center pointer-events-none">
            <div className={`px-4 py-1.5 rounded text-[11px] font-bold tracking-widest border ${isMotor ? 'text-dragon-green border-dragon-green/60' : 'text-dragon-yellow border-dragon-yellow/60'} bg-black/60`}>
              {isMotor ? 'MOTOR DETECTADO - FOTOS' : 'ETIQUETA DETECTADA - FOTOS'}
            </div>
          </div>
        )}
        {readError && (
          <div className="absolute top-20 inset-x-0 flex justify-center pointer-events-none">
            <div className="px-4 py-2 rounded text-[12px] font-bold tracking-widest text-dragon-red border border-dragon-red/70 bg-black/70">
              {readError}
            </div>
          </div>
        )}
      </div>

      <div className="flex items-center justify-center gap-6 py-4 bg-dragon-surface border-t border-dragon-border shrink-0">
        {!isMotor && (
          <button
            onClick={() => changeStep('motor')}
            className="h-9 px-4 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-gray2 border border-dragon-border hover:bg-dragon-border2 select-none"
          >
            &#8630; RETOMAR MOTOR
          </button>
        )}
        {fileMode && (
          <button
            onClick={goToCamera}
            className="h-9 px-4 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-gray2 border border-dragon-border hover:bg-dragon-border2 select-none"
          >
            &#128247; CAMARA
          </button>
        )}
        <button
          onClick={() => fileInputRef.current && fileInputRef.current.click()}
          className="h-9 px-4 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-yellow border border-dragon-yellow/40 hover:bg-dragon-border2 select-none"
        >
          SELECCIONAR
        </button>
        <button
          onClick={handleCapture}
          disabled={!canShoot}
          className={`h-14 w-14 rounded-full border-4 flex items-center justify-center transition-transform active:scale-95 ${
            okConf
              ? 'border-dragon-green bg-dragon-green/15 ring-4 ring-dragon-green/30 animate-pulse'
              : canShoot
                ? 'border-dragon-green bg-dragon-green/15'
                : 'border-dragon-border bg-dragon-border cursor-not-allowed'
          }`}
        >
          <span className={`h-10 w-10 rounded-full ${okConf ? 'bg-dragon-green animate-pulse' : canShoot ? 'bg-dragon-green' : 'bg-dragon-gray3'}`} />
        </button>
      </div>

      <canvas ref={workCanvasRef} className="hidden" />
      <canvas ref={dispSrcRef} className="hidden" />
      <input ref={fileInputRef} type="file" accept="image/*" className="hidden" onChange={handleFilePicked} />
    </div>
  )
}

function ConfidenceGauge({ conf }) {
  const pct = Math.round(conf * 100)
  const ok = conf >= SHOOT_CONF
  const color = ok ? DRAGON_GREEN : conf >= 0.35 ? DRAGON_YELLOW : DRAGON_RED
  const angle = Math.min(360, Math.max(0, conf * 360))
  return (
    <div
      className="relative w-16 h-16 rounded-full shadow-lg shadow-black/60"
      style={{ background: `conic-gradient(${color} ${angle}deg, rgba(255,255,255,0.10) ${angle}deg 360deg)` }}
    >
      <div className="absolute inset-[5px] rounded-full bg-black/85 flex flex-col items-center justify-center">
        <span className={`text-base font-bold leading-none ${ok ? 'text-dragon-green' : 'text-dragon-gray2'}`}>{pct}%</span>
        <span className="text-[8px] tracking-widest text-dragon-gray3 mt-0.5">CONF</span>
      </div>
    </div>
  )
}

function drawBox(ctx, x, y, w, h, conf, scale, isMotor) {
  const color = isMotor ? DRAGON_GREEN : DRAGON_YELLOW
  const ok = conf >= SHOOT_CONF
  const lw = Math.max(4, Math.min(7, scale * 3))

  if (ok) {
    const t = performance.now() / 280
    const pulse = 0.5 + 0.5 * Math.sin(t * Math.PI * 2)
    ctx.save()
    ctx.strokeStyle = color
    ctx.globalAlpha = 0.2 + 0.4 * pulse
    ctx.lineWidth = lw + 9
    ctx.strokeRect(x, y, w, h)
    ctx.restore()
  }

  ctx.strokeStyle = ok ? color : 'rgba(255,255,255,0.5)'
  ctx.lineWidth = lw
  ctx.strokeRect(x, y, w, h)
  drawCornerMarkers(ctx, x, y, w, h, ok ? color : 'rgba(255,255,255,0.7)', scale, ok)
}

function drawCornerMarkers(ctx, x, y, w, h, color, scale, ok = false) {
  const len = ok ? Math.max(20, Math.min(44, 30 * scale)) : Math.max(14, Math.min(32, 22 * scale))
  ctx.lineWidth = ok ? Math.max(4, Math.min(7, scale * 3)) : Math.max(2, Math.min(4, scale * 2))
  ctx.strokeStyle = color

  ctx.beginPath()
  ctx.moveTo(x, y); ctx.lineTo(x + len, y)
  ctx.moveTo(x, y); ctx.lineTo(x, y + len)
  ctx.stroke()

  ctx.beginPath()
  ctx.moveTo(x + w - len, y); ctx.lineTo(x + w, y)
  ctx.moveTo(x + w, y); ctx.lineTo(x + w, y + len)
  ctx.stroke()

  ctx.beginPath()
  ctx.moveTo(x, y + h - len); ctx.lineTo(x, y + h)
  ctx.moveTo(x, y + h); ctx.lineTo(x + len, y + h)
  ctx.stroke()

  ctx.beginPath()
  ctx.moveTo(x + w - len, y + h); ctx.lineTo(x + w, y + h)
  ctx.moveTo(x + w, y + h - len); ctx.lineTo(x + w, y + h)
  ctx.stroke()
}
