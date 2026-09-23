import { useRef, useEffect, useState, useCallback } from 'react'
import axios from 'axios'
import API_BASE from '../config.js'

const DRAGON_GREEN = '#87a987'
const DRAGON_RED = '#c4746e'
const DRAGON_YELLOW = '#c8a95a'
const DRAGON_BG = '#1D1C19'
const SEND_MAX_W = 640
const SEND_INTERVAL_MS = 200 // ~5 fps

export default function CameraPreview({ onClose, rtspUrl: rtspUrlProp, onRtspUrlChange }) {
  const videoRef = useRef(null)
  const displayCanvasRef = useRef(null)
  const workCanvasRef = useRef(null)
  const dispSrcRef = useRef(null)
  const wsRef = useRef(null)
  const streamRef = useRef(null)
  const rafRef = useRef(0)
  const fileInputRef = useRef(null)
  const pickedRef = useRef(null)
  const rtspModeRef = useRef(false)

  const [ready, setReady] = useState(false)
  const [error, setError] = useState(null)
  const [wsState, setWsState] = useState('connecting')
  const [state, setState] = useState(null)
  const [lastResults, setLastResults] = useState([])
  const [history, setHistory] = useState([])
  const [showHistory, setShowHistory] = useState(true)
  const [rtspMode, setRtspMode] = useState(false)
  const [rtspUrl, setRtspUrl] = useState(rtspUrlProp || '')
  const [showRtspInput, setShowRtspInput] = useState(!!rtspUrlProp)
  const [rtspError, setRtspError] = useState(null)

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
        rtspModeRef.current = true
        setRtspMode(true)
        setShowRtspInput(false)
      } else {
        setRtspError(res.data?.error || 'No se pudo iniciar el RTSP')
      }
    } catch { setRtspError('Error al conectar con el servidor RTSP') }
  }, [rtspUrl])

  const stopRtsp = useCallback(async () => {
    try { await axios.post(`${API_BASE}/api/v1/rtsp/stop`, {}, { timeout: 10000 }) } catch { /* ignore */ }
    rtspModeRef.current = false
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

  const connectWs = useCallback((retryCount = 0) => {
    const base = API_BASE.replace(/^http/, 'ws')
    const ws = new WebSocket(`${base}/api/v1/preview/stream`)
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
        if (msg && msg.phase) {
          setState(msg)
          // refrescar caja de detección (boxes en coordenadas del frame enviado a 640px)
          detectionsRef.current = msg.boxes || []
          // resultado completado (tiene session_id): acumular en el visor de últimos controles
          if (msg.session_id) {
            setLastResults((prev) => {
              if (prev.some((r) => r.session_id === msg.session_id)) return prev
              const entry = {
                session_id: msg.session_id,
                motor: msg.motor_text || '',
                etiqueta: msg.label_text || msg.barcode_text || '',
                match: msg.match,
                printed: msg.do_print,
                at: Date.now(),
              }
              return [entry, ...prev].slice(0, 12)
            })
          }
        }
      } catch { /* ignore */ }
    }
  }, [])

  const detectionsRef = useRef([])
  const sendDimsRef = useRef({ w: 640, h: 480 })

  const sendFrame = useCallback((source) => {
    const ws = wsRef.current
    const work = workCanvasRef.current
    if (!ws || !work || ws.readyState !== WebSocket.OPEN) return

    const vw = source.videoWidth || source.naturalWidth || source.width
    const vh = source.videoHeight || source.naturalHeight || source.height
    if (!vw || !vh) return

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
        wsRef.current.send(JSON.stringify({ frame: b64 }))
      }
      reader.readAsDataURL(blob)
    }, 'image/jpeg', 0.7)
  }, [])

  // dibujo en pantalla (resolución completa) para WYSIWYG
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
          for (const d of detectionsRef.current) {
            const bx = (d.x1 / sw) * vw + dx
            const by = (d.y1 / sh) * vh + dy
            const bw = ((d.x2 - d.x1) / sw) * vw
            const bh = ((d.y2 - d.y1) / sh) * vh
            drawBox(ctx, bx, by, bw, bh, d.confidence, scale, d.label !== 'netiqueta')
          }
        }
      }
    }
    rafRef.current = requestAnimationFrame(drawLoop)
  }, [])

  // copia del frame actual a dispSrc para mostrar (el MISMO que se analiza)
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
    return () => cancelAnimationFrame(rafRef.current)
  }, [drawLoop])

  // loop de captura: manda frames cada SEND_INTERVAL_MS y mantiene el display sincronizado
  useEffect(() => {
    if (!ready) return
    mirrorDisplay()
    const timer = setInterval(() => {
      if (!pickedRef.current && !rtspModeRef.current) {
        mirrorDisplay()
        sendFrame(videoRef.current)
      }
    }, SEND_INTERVAL_MS)
    return () => clearInterval(timer)
  }, [ready, mirrorDisplay, sendFrame])

  // en modo RTSP no mandamos frames; el servidor alimenta el motor. Solo sondeamos estado.
  useEffect(() => {
    if (!rtspMode) return
    const poll = setInterval(() => {
      const ws = wsRef.current
      if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({}))
    }, 300)
    return () => clearInterval(poll)
  }, [rtspMode])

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
      sendFrame(img)
      URL.revokeObjectURL(url)
    }
    img.onerror = () => URL.revokeObjectURL(url)
    img.src = url
  }, [sendFrame])

  const handleReset = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ cmd: 'reset' }))
    }
  }, [])

  const sendCmd = useCallback((cmd) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ cmd }))
    }
  }, [])

  const handleConfirmMotor = useCallback(() => sendCmd('confirm_motor'), [sendCmd])
  const handleRejectMotor = useCallback(() => sendCmd('reject_motor'), [sendCmd])

  const goToCamera = useCallback(() => {
    pickedRef.current = null
    if (!ready) startCamera()
  }, [ready, startCamera])

  const phase = state?.phase || 'DETECTING_MOTOR'
  const busy = phase === 'OCR_MOTOR' || phase === 'OCR_ETIQUETA'
  const match = state?.match
  const color = match === true ? DRAGON_GREEN : match === false ? DRAGON_RED : DRAGON_YELLOW
  // color del mensaje grande según lo que está pasando
  const msgColor =
    match === true ? DRAGON_GREEN
    : match === false ? DRAGON_RED
    : phase === 'OCR_MOTOR' || phase === 'OCR_ETIQUETA' ? DRAGON_YELLOW
    : (state?.step === 'ETIQUETA') ? DRAGON_YELLOW
    : DRAGON_GREEN

  const handlePrint = useCallback(async () => {
    if (!state?.motor_text) return
    try {
      const res = await axios.post(`${API_BASE}/api/v1/label/generate`, {
        motor_text: state.motor_text, barcode_text: state.label_text || state.barcode_text || state.motor_text,
      }, { responseType: 'blob', timeout: 15000 })
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
      // iframe oculto para impresión automática (evita popup blocker)
      const iframe = document.createElement('iframe')
      iframe.style.position = 'fixed'
      iframe.style.right = '0'
      iframe.style.bottom = '0'
      iframe.style.width = '0'
      iframe.style.height = '0'
      iframe.style.border = '0'
      iframe.src = url
      document.body.appendChild(iframe)
      iframe.onload = () => {
        try { iframe.contentWindow.focus(); iframe.contentWindow.print() } catch { /* ignore */ }
      }
      setTimeout(() => {
        if (iframe.parentNode) iframe.parentNode.removeChild(iframe)
        window.URL.revokeObjectURL(url)
      }, 60000)
    } catch { /* ignore */ }
  }, [state])

  const handleReprint = useCallback(async (s) => {
    const motor = s.motor_text || ''
    if (!motor) return
    try {
      const res = await axios.post(`${API_BASE}/api/v1/label/generate`, {
        motor_text: motor, barcode_text: s.judged_text || s.label_text || s.barcode_text || motor,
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
  }, [])

  // Impresión automática al coincidir (do_print = true)
  const printedRef = useRef(null)
  useEffect(() => {
    if (state?.do_print && state?.session_id && printedRef.current !== state.session_id) {
      printedRef.current = state.session_id
      handlePrint()
    }
  }, [state, handlePrint])

  return (
    <div className="fixed inset-0 z-50 bg-black flex flex-col">
      <div className="flex items-center justify-between gap-3 px-3 sm:px-4 h-14 border-b border-dragon-border bg-dragon-surface shrink-0">
        <span className="text-dragon-green text-xs sm:text-sm font-bold tracking-[0.2em] whitespace-nowrap">INSPECCION EN VIVO</span>
        <span className={`text-[10px] tracking-wider truncate min-w-0 ${wsState === 'open' ? 'text-dragon-green' : 'text-dragon-red'}`}>
          {wsState === 'open' ? (busy ? 'PROCESANDO...' : phase) : 'CONECTANDO DETECTOR...'}
        </span>
        <button onClick={onClose} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-red border border-dragon-red/40 hover:bg-dragon-border2 shrink-0">
          CERRAR
        </button>
      </div>

      {/* Zona principal: cámara + panel lateral de historial */}
      <div className="flex-1 flex min-h-0">
        <div className="flex-1 relative min-h-0">
          {rtspMode ? (
            <div className="relative w-full h-full">
              <img src={`${API_BASE}/api/v1/rtsp/mjpeg`} alt="RTSP"
                className="w-full h-full object-fill" />
              {state?.boxes && state.frame_w > 0 && state.frame_h > 0 && state.boxes.map((b) => {
                const left = (b.x1 / state.frame_w) * 100
                const top = (b.y1 / state.frame_h) * 100
                const w = ((b.x2 - b.x1) / state.frame_w) * 100
                const h = ((b.y2 - b.y1) / state.frame_h) * 100
                const col = b.label === 'netiqueta' ? DRAGON_YELLOW : DRAGON_GREEN
                return (
                  <div key={`${b.x1}-${b.y1}`} className="absolute border-2 pointer-events-none"
                    style={{ left: `${left}%`, top: `${top}%`, width: `${w}%`, height: `${h}%`, borderColor: col }}>
                    <span className="absolute -top-4 left-0 text-[9px] font-bold px-1 rounded" style={{ background: 'rgba(0,0,0,0.7)', color: col }}>
                      {b.label}
                    </span>
                  </div>
                )
              })}
              {!state?.boxes?.length && (
                <div className="absolute inset-0 flex items-center justify-center text-dragon-gray2 text-sm tracking-widest">
                  ESPERANDO DETECCION...
                </div>
              )}
            </div>
          ) : (
            <>
              <video ref={videoRef} autoPlay muted playsInline className="hidden" />
              <canvas ref={displayCanvasRef} className="w-full h-full" />
            </>
          )}

          {/* Mensaje principal GRANDE y central */}
          {((ready || rtspMode) && !error) && state?.message && phase !== 'CONFIRM_MOTOR' && (
            <div className="absolute inset-x-0 bottom-6 flex justify-center px-4 pointer-events-none">
              <div className="px-6 py-3 rounded-xl border-2 bg-black/85 text-center shadow-2xl max-w-[92%]" style={{ borderColor: msgColor }}>
                <div className="text-2xl font-black tracking-widest" style={{ color: msgColor }}>
                  {state.message}
                </div>
              </div>
            </div>
          )}

          {/* Confirmación del motor detectado: preview + pedir OK antes de buscar la etiqueta */}
          {phase === 'CONFIRM_MOTOR' && (
            <div className="absolute inset-0 z-30 flex items-center justify-center bg-black/70 px-4">
              <div className="w-[340px] max-w-full rounded-xl border-2 bg-dragon-surface p-4 shadow-2xl text-center" style={{ borderColor: DRAGON_YELLOW }}>
                <div className="text-[11px] font-bold tracking-[0.2em] text-dragon-yellow mb-2">¿EL MOTOR ES CORRECTO?</div>
                {state?.motor_preview ? (
                  <img src={state.motor_preview} alt="motor detectado" className="w-full h-48 object-contain rounded border border-dragon-border bg-black" />
                ) : (
                  <div className="w-full h-48 flex items-center justify-center text-dragon-gray3 text-xs tracking-widest">SIN PREVIEW</div>
                )}
                <div className="mt-2 font-mono font-bold text-lg text-dragon-green tracking-wider break-all">
                  {state?.motor_text || ''}
                </div>
                <div className="mt-3 flex gap-2">
                  <button onClick={handleRejectMotor} className="flex-1 h-10 rounded-md text-[11px] font-bold tracking-wider bg-dragon-red/15 text-dragon-red border border-dragon-red/50 hover:bg-dragon-red/25">
                    NO · REENCUADRAR
                  </button>
                  <button onClick={handleConfirmMotor} className="flex-1 h-10 rounded-md text-[11px] font-bold tracking-wider bg-dragon-green/15 text-dragon-green border border-dragon-green/60 hover:bg-dragon-green/25">
                    OK · BUSCAR ETIQUETA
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
          <button
            onClick={() => setShowHistory((s) => !s)}
            className="absolute top-3 right-3 h-9 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-surface border border-dragon-border text-dragon-blue hover:bg-dragon-border2"
          >
            {showHistory ? 'OCULTAR HISTORIAL' : 'HISTORIAL'}
          </button>
        </div>

        {/* Panel lateral: historial + reimprimir (overlay en pantallas chicas) */}
        {showHistory && (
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
        <button onClick={handleReset} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-gray2 border border-dragon-border hover:bg-dragon-border2">
          REINICIAR
        </button>
        <button onClick={() => fileInputRef.current && fileInputRef.current.click()} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-yellow border border-dragon-yellow/40 hover:bg-dragon-border2">
          SELECCIONAR
        </button>
        {pickedRef.current && (
          <button onClick={goToCamera} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-gray2 border border-dragon-border hover:bg-dragon-border2">
            CAMARA
          </button>
        )}
        {!rtspMode && (
          <button onClick={() => setShowRtspInput((s) => !s)} className={`h-8 px-3 rounded-md text-[11px] font-bold tracking-wider ${showRtspInput ? 'bg-dragon-blue/20 text-dragon-blue border border-dragon-blue/40' : 'bg-dragon-border text-dragon-blue border border-dragon-blue/40 hover:bg-dragon-border2'}`}>
            RTSP
          </button>
        )}
        {rtspMode && (
          <button onClick={stopRtsp} className="h-8 px-3 rounded-md text-[11px] font-bold tracking-wider bg-dragon-red/15 text-dragon-red border border-dragon-red/40 hover:bg-dragon-red/25">
            DETENER RTSP
          </button>
        )}
        <div className="flex-1" />
        {lastResults[0] && (
          <div className="flex items-center gap-2.5 sm:gap-3 text-[11px] sm:text-[12px] min-w-0">
            <span className="font-bold shrink-0" style={{ color: lastResults[0].match ? DRAGON_GREEN : DRAGON_RED }}>
              {lastResults[0].match ? 'OK' : 'NG'}
            </span>
            <span className="font-mono text-dragon-green truncate max-w-[30vw] sm:max-w-none">{lastResults[0].motor}</span>
            <span className="text-dragon-gray2 shrink-0 hidden sm:inline">&rarr;</span>
            <span className="font-mono text-dragon-yellow truncate max-w-[30vw] sm:max-w-none">{lastResults[0].etiqueta}</span>
            {lastResults[0].match === false && (
              <span className="text-[10px] font-bold text-dragon-yellow hidden sm:inline">ENVIADA A IMPRIMIR</span>
            )}
            {lastResults[0].match === true && (
              <button onClick={handlePrint} className="h-7 px-2 rounded text-[9px] font-bold tracking-wider bg-dragon-green/15 text-dragon-green border border-dragon-green/40 hover:bg-dragon-green/25">
                IMPRIMIR
              </button>
            )}
          </div>
        )}
      </div>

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

      <canvas ref={workCanvasRef} className="hidden" />
      <canvas ref={dispSrcRef} className="hidden" />
      <input ref={fileInputRef} type="file" accept="image/*" className="hidden" onChange={handleFilePicked} />
    </div>
  )
}

function drawBox(ctx, x, y, w, h, conf, scale, isMotor) {
  const color = isMotor ? DRAGON_GREEN : DRAGON_YELLOW
  const lw = Math.max(3, Math.min(6, scale * 3))
  ctx.strokeStyle = color
  ctx.lineWidth = lw
  ctx.strokeRect(x, y, w, h)
  ctx.lineWidth = 1
  ctx.strokeStyle = 'rgba(0,0,0,0.6)'
  ctx.strokeRect(x - 1, y - 1, w + 2, h + 2)
}