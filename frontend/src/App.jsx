import { useState, useCallback, useRef, useEffect } from 'react'
import axios from 'axios'
import API_BASE from './config.js'
import TopBar from './components/ControlPanel.jsx'
import InspectionView from './components/ImageViewer.jsx'
import HistoryGrid from './components/ReportTable.jsx'
import ValidateDialog from './components/ValidateDialog.jsx'

export default function App() {
  const [files, setFiles] = useState([])
  const [processing, setProcessing] = useState(false)
  const [error, setError] = useState(null)
  const [progress, setProgress] = useState('')
  const [done, setDone] = useState(false)

  const [results, setResults] = useState([])
  const [selectedIdx, setSelectedIdx] = useState(-1)
  const [showHistory, setShowHistory] = useState(true)
  const [processIds, setProcessIds] = useState([])
  const [processErrors, setProcessErrors] = useState([])
  const [validateDialog, setValidateDialog] = useState(null)
  const [validateLoading, setValidateLoading] = useState(false)
  const [validateResults, setValidateResults] = useState(null)
  const [isMobile, setIsMobile] = useState(window.innerWidth < 768)
  const [mobileTab, setMobileTab] = useState('view')
  const [validationStep, setValidationStep] = useState(null)
  const [etiquetaText, setEtiquetaText] = useState('')
  const [barcodeText, setBarcodeText] = useState('')
  const [barcodeValidated, setBarcodeValidated] = useState(false)
  const [barcodeLoading, setBarcodeLoading] = useState(false)
  const [validationResult, setValidationResult] = useState(null)
  const [validationError, setValidationError] = useState(null)
  const [labelRecordId, setLabelRecordId] = useState(null)
  const [motorRecordId, setMotorRecordId] = useState(null)
  const [labelImageUrl, setLabelImageUrl] = useState(null)
  const [motorImageUrl, setMotorImageUrl] = useState(null)
  const [showComparison, setShowComparison] = useState(false)
  const [showPrintConfirm, setShowPrintConfirm] = useState(false)
  const [printLoading, setPrintLoading] = useState(false)
  const [isReverse, setIsReverse] = useState(false)
  const [motorFirstText, setMotorFirstText] = useState('')
  const [motorFirstRecordId, setMotorFirstRecordId] = useState(null)
  const [motorFirstImageUrl, setMotorFirstImageUrl] = useState(null)
  const [sessions, setSessions] = useState([])
  const pollRef = useRef(null)
  const inspectedRef = useRef(null)

  useEffect(() => {
    const check = () => setIsMobile(window.innerWidth < 768)
    window.addEventListener('resize', check)
    return () => window.removeEventListener('resize', check)
  }, [])

  const currentResult = selectedIdx >= 0 && selectedIdx < results.length
    ? results[selectedIdx]
    : null

  const currentFrame = currentResult?.frames?.[0] || null

  const isMultiple = results.length > 1 ||
    (results.length === 1 && results[0].frames?.length > 1) ||
    sessions.length > 1

  const hasHistory = sessions.length > 0 || results.length > 0

  const handleSelect = useCallback((e) => {
    const selected = Array.from(e.target.files || [])
    if (!selected.length) return
    setFiles(selected)
    setResults([])
    setSelectedIdx(-1)
    setError(null)
    setDone(false)
    setProgress('')
    setProcessIds([])
    setProcessErrors([])
    setValidationStep(null)
    setEtiquetaText('')
    setBarcodeText('')
    setBarcodeValidated(false)
    setBarcodeLoading(false)
    setValidationResult(null)
    setValidationError(null)
    setLabelRecordId(null)
    setMotorRecordId(null)
    setLabelImageUrl(null)
    setMotorImageUrl(null)
    setShowComparison(false)
    setShowPrintConfirm(false)
    setPrintLoading(false)
    setIsReverse(false)
    setMotorFirstText('')
    setMotorFirstRecordId(null)
    setMotorFirstImageUrl(null)
    inspectedRef.current = null
  }, [])

  const handleProcess = useCallback(async () => {
    if (!files.length) return
    setProcessing(true)
    setError(null)
    setResults([])
    setSelectedIdx(-1)
    setDone(false)
    setProgress(`Subiendo ${files.length} archivo(s)...`)

    const uploads = files.map((f) => {
      const form = new FormData()
      form.append('file', f)
      return axios.post(`${API_BASE}/api/v1/process-video`, form, { timeout: 60000 })
    })

    try {
      const resp = await Promise.all(uploads)
      const ids = resp.filter((r) => r.data.success).map((r) => r.data.process_id)
      if (!ids.length) {
        setError('No se pudo iniciar ningún proceso')
        setProcessing(false)
        return
      }
      setProcessIds(ids)
      setProgress(`Procesando ${ids.length} archivo(s)...`)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error de conexión')
      setProcessing(false)
    }
  }, [files])

  useEffect(() => {
    if (files.length > 0) {
      handleProcess()
    }
  }, [files, handleProcess])

  useEffect(() => {
    if (!processIds.length) return
    let cancelled = false
    pollRef.current = setInterval(async () => {
      let allDone = true
      const newResults = []
      let totalProc = 0
      let totalF = 0
      const errors = []
      let doneCount = 0

      for (const pid of processIds) {
        try {
          const res = await axios.get(`${API_BASE}/api/v1/process/${pid}/poll`, { timeout: 5000 })
          if (res.data.success) {
            totalProc += res.data.frames_processed || 0
            totalF += res.data.total_frames || 0
            if (res.data.error) errors.push(`${pid}: ${res.data.error}`)
            if (res.data.done) doneCount++
            else allDone = false
            if (res.data.frames?.length) {
              newResults.push({
                id: pid,
                source: res.data.video_name || pid,
                timestamp: new Date().toISOString(),
                frames: res.data.frames.map((f) => ({ ...f, _sourceId: pid })),
                match_status: res.data.frames[0]?.match_info?.match ?? res.data.frames[0]?.is_motor ?? null,
                match_info: res.data.frames[0]?.match_info || null,
                processing_time_ms: null,
                confidence: res.data.frames[0]?.detections?.[0]?.bbox?.confidence ?? null,
              })
            }
          }
        } catch { }
      }

      if (!cancelled) setProcessErrors(errors)

      if (!cancelled) {
        setResults((prev) => {
          const existingIds = new Set(prev.map((r) => r.id))
          const unique = newResults.filter((r) => !existingIds.has(r.id))
          if (unique.length) {
            const merged = [...prev, ...unique]
            setSelectedIdx(merged.length - 1)
            return merged
          }
          return prev
        })
        const pct = totalF > 0 ? Math.round((totalProc / totalF) * 100) : 0
        setProgress(`Procesando... ${pct}% (${doneCount}/${processIds.length} archivos, ${newResults.length} detecciones)`)
      }

      if (allDone && !cancelled) {
        setDone(true)
        setProgress('Completado')
        clearInterval(pollRef.current)
        setProcessing(false)
      }
    }, 2000)

    return () => {
      cancelled = true
      if (pollRef.current) clearInterval(pollRef.current)
    }
  }, [processIds])

  useEffect(() => {
    if (!done || processing) return
    if (!results.length) return
    const resultId = results[0]?.id
    if (!resultId || inspectedRef.current === resultId) return
    const frame = results[0].frames?.[0]
    if (!frame?.detections?.length) return
    const nmotor = frame.detections.find((d) => d.class_name === 'nmotor' && d.ocr_text)
    const net = frame.detections.find((d) => d.class_name === 'netiqueta' && d.ocr_text)
    if (net && !nmotor) {
      setEtiquetaText(net.ocr_text)
      setIsReverse(false)
      inspectedRef.current = resultId
      const srcName = results[0].source || ''
      const file = files.find((f) => f.name === srcName) || files[0]
      if (file && !barcodeLoading) {
        setBarcodeLoading(true)
        const form = new FormData()
        form.append('file', file)
        axios.post(`${API_BASE}/api/v1/inspect-label`, form, { timeout: 30000 })
          .then((resp) => {
            if (resp.data.success && resp.data.data) {
              setBarcodeText(resp.data.data.judged_text || resp.data.data.barcode_text || net.ocr_text)
              setBarcodeValidated(resp.data.data.barcode_validated)
              setLabelRecordId(resp.data.data.id)
              setLabelImageUrl(resp.data.data.image_url)
            } else {
              setBarcodeText(net.ocr_text)
              setBarcodeValidated(false)
              setLabelRecordId(null)
            }
            setValidationStep('prompt')
          })
          .catch(() => {
            setBarcodeText(net.ocr_text)
            setBarcodeValidated(false)
            setValidationStep('prompt')
          })
          .finally(() => setBarcodeLoading(false))
      } else {
        setBarcodeText(net.ocr_text)
        setBarcodeValidated(false)
        setValidationStep('prompt')
      }
    } else if (nmotor && !net) {
      setIsReverse(true)
      setMotorFirstText(nmotor.ocr_text)
      setMotorFirstRecordId(resultId)
      setMotorImageUrl(frame.image_url)
      inspectedRef.current = resultId
      setValidationStep('prompt')
    }
  }, [done, processing, results, files])

  const fetchSessions = useCallback(async () => {
    try {
      const res = await axios.get(`${API_BASE}/api/v1/sessions/report`, { timeout: 5000 })
      if (res.data.success && res.data.sessions) {
        setSessions(res.data.sessions)
      }
    } catch { }
  }, [])

  useEffect(() => { fetchSessions() }, [fetchSessions])

  const handleValidate = useCallback(async (text, sourceClass) => {
    setValidateLoading(true)
    setValidateResults(null)
    try {
      const res = await axios.post(`${API_BASE}/api/v1/validate`, {
        text,
        class: sourceClass,
        threshold: 0.9,
      }, { timeout: 15000 })
      setValidateResults(res.data)
    } catch {
      setValidateResults({ success: false, error: 'Error de conexion', matches: [] })
    }
    setValidateLoading(false)
  }, [])

  const getValidateInfo = useCallback(() => {
    if (!currentFrame?.detections?.length) return null
    const nmotor = currentFrame.detections.find((d) => d.class_name === 'nmotor' && d.ocr_text)
    const net = currentFrame.detections.find((d) => d.class_name === 'netiqueta' && d.ocr_text)
    if (nmotor && net) return null
    if (nmotor) return { text: nmotor.ocr_text, sourceClass: 'nmotor', targetLabel: 'ETIQUETA' }
    if (net) return { text: net.ocr_text, sourceClass: 'netiqueta', targetLabel: 'MOTOR' }
    return null
  }, [currentFrame])

  const handleValidationImage = useCallback(async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setValidationStep('processing')
    setValidationError(null)
    setValidationResult(null)
    try {
      const form = new FormData()
      form.append('file', file)

      if (isReverse) {
        // modo inverso: subimos etiqueta, comparamos vs motorFirstText
        const res = await axios.post(`${API_BASE}/api/v1/inspect-label`, form, { timeout: 30000 })
        if (res.data.success && res.data.data) {
          const labelText = res.data.data.ocr_text || res.data.data.judged_text || ''
          const barcodeTextVal = res.data.data.barcode_text || ''
          let match = null
          let similarity = 0
          if (labelText && motorFirstText) {
            const a = labelText.replace(/\s/g, '')
            const b = motorFirstText.replace(/\s/g, '')
            const maxLen = Math.max(a.length, b.length)
            if (maxLen > 0) {
              const same = [...a].filter((c, i) => c === b[i]).length
              similarity = same / maxLen
              match = similarity >= 0.85
            }
          }
          setLabelRecordId(res.data.data.id)
          setLabelImageUrl(res.data.data.image_url)
          setBarcodeText(barcodeTextVal)
          setEtiquetaText(labelText)
          setValidationResult({ match, similarity, motorText: motorFirstText, etiquetaText: labelText })
          if (motorFirstRecordId) {
            axios.post(`${API_BASE}/api/v1/session/save`, {
              label_id: res.data.data.id,
              motor_id: motorFirstRecordId,
              source: res.data.data.source || '',
              barcode_text: barcodeTextVal,
              judged_text: res.data.data.judged_text || labelText,
              ocr_text: labelText,
              motor_text: motorFirstText,
              match_result: match,
              similarity,
              label_image_url: res.data.data.image_url,
              motor_image_url: motorFirstImageUrl,
            }, { timeout: 10000 }).then(() => fetchSessions()).catch(() => {})
          }
        } else {
          setValidationError(res.data.error || 'Error al procesar la imagen')
        }
      } else {
        // modo normal: subimos motor, comparamos vs barcodeText/etiquetaText
        const res = await axios.post(`${API_BASE}/api/v1/inspect`, form, { timeout: 60000 })
        if (res.data.success && res.data.data) {
          const motorDet = res.data.data.detections?.find((d) => d.class_name === 'nmotor')
          const motorText = motorDet?.ocr_text || ''
          let match = null
          let similarity = 0
          const sourceText = barcodeText || etiquetaText
          if (motorText && sourceText) {
            const a = motorText.replace(/\s/g, '')
            const b = sourceText.replace(/\s/g, '')
            const maxLen = Math.max(a.length, b.length)
            if (maxLen > 0) {
              const same = [...a].filter((c, i) => c === b[i]).length
              similarity = same / maxLen
              match = similarity >= 0.85
            }
          }
          setValidationResult({ match, similarity, motorText, etiquetaText: sourceText })
          setMotorRecordId(res.data.data.id)
          setMotorImageUrl(res.data.data.image_url)
          if (labelRecordId) {
            axios.post(`${API_BASE}/api/v1/session/save`, {
              label_id: labelRecordId,
              motor_id: res.data.data.id,
              source: res.data.data.source || '',
              barcode_text: barcodeText,
              judged_text: barcodeText,
              ocr_text: sourceText,
              motor_text: motorText,
              match_result: match,
              similarity,
              label_image_url: labelImageUrl,
              motor_image_url: res.data.data.image_url,
            }, { timeout: 10000 }).then(() => fetchSessions()).catch(() => {})
          }
        } else {
          setValidationError(res.data.error || 'Error al procesar la imagen')
        }
      }
    } catch (err) {
      setValidationError(err.response?.data?.detail || err.message || 'Error de conexión')
    }
    setValidationStep('result')
  }, [etiquetaText, barcodeText, labelImageUrl, isReverse, motorFirstText, motorFirstRecordId, motorFirstImageUrl])

  const handleReset = useCallback(() => {
    if (pollRef.current) clearInterval(pollRef.current)
    setFiles([])
    setResults([])
    setSelectedIdx(-1)
    setError(null)
    setProcessing(false)
    setDone(false)
    setProgress('')
    setProcessIds([])
    setShowHistory(false)
    setValidationStep(null)
    setEtiquetaText('')
    setBarcodeText('')
    setBarcodeValidated(false)
    setBarcodeLoading(false)
    setValidationResult(null)
    setValidationError(null)
    setLabelRecordId(null)
    setMotorRecordId(null)
    setLabelImageUrl(null)
    setMotorImageUrl(null)
    setShowComparison(false)
    setShowPrintConfirm(false)
    setPrintLoading(false)
    setIsReverse(false)
    setMotorFirstText('')
    setMotorFirstRecordId(null)
    setMotorFirstImageUrl(null)
    inspectedRef.current = null
  }, [])

  const handlePrintLabel = useCallback(async () => {
    setPrintLoading(true)
    try {
      const payload = {
        motor_text: validationResult?.motorText || motorFirstText || '',
        barcode_text: barcodeText || validationResult?.motorText || motorFirstText || '',
      }
      const res = await axios.post(`${API_BASE}/api/v1/label/generate`, payload, {
        responseType: 'blob',
        timeout: 15000,
      })
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
      const a = document.createElement('a')
      a.href = url
      a.download = `etiqueta_${(payload.motor_text).replace(/\s/g, '_').replace(/\//g, '_')}.pdf`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      window.URL.revokeObjectURL(url)
    } catch {
      setValidationError('Error al generar la etiqueta')
    }
    setPrintLoading(false)
    setShowPrintConfirm(false)
  }, [validationResult, motorFirstText, barcodeText])

  const handleSelectResult = useCallback((idx) => {
    setSelectedIdx(idx)
  }, [])

  const handleHistorySelect = useCallback((item) => {
    inspectedRef.current = null
    const fakeResult = {
      id: item.id,
      source: item.source || item.id,
      timestamp: item.timestamp,
      frames: item.frames || [],
      match_status: item.match_info?.match ?? item.frames?.[0]?.match_info?.match ?? item.frames?.[0]?.is_motor ?? null,
      processing_time_ms: null,
      confidence: item.frames?.[0]?.detections?.[0]?.bbox?.confidence ?? null,
      match_info: item.match_info || item.frames?.[0]?.match_info || null,
    }
    setResults((prev) => {
      const exists = prev.findIndex((r) => r.id === item.id)
      if (exists >= 0) {
        setSelectedIdx(exists)
        return prev
      }
      const merged = [...prev, fakeResult]
      setSelectedIdx(merged.length - 1)
      return merged
    })
  }, [])

  return (
    <div className="h-screen w-screen bg-dragon-bg text-dragon-fg font-mono flex flex-col overflow-hidden">

      <TopBar
        files={files}
        processing={processing}
        showHistory={showHistory}
        onSelect={handleSelect}
        onReset={handleReset}
        onToggleHistory={() => setShowHistory((s) => !s)}
        progress={progress}
      />

      {error && (
        <div className="mx-4 mt-2 bg-[#1a0a0a] border border-dragon-red rounded px-4 py-3 text-dragon-red text-sm">
          ERROR: {error}
        </div>
      )}
      {processErrors.length > 0 && (
        <div className="mx-4 mt-2 bg-[#1a1200] border border-dragon-orange rounded px-4 py-3 text-dragon-orange text-sm max-h-20 overflow-y-auto">
          {processErrors.map((e, i) => <div key={i}>{e}</div>)}
        </div>
      )}

      {/* === DESKTOP LAYOUT (≥768px) === */}
      {!isMobile && (
        <div className="flex-1 flex gap-0 min-h-0 px-4 pb-4 pt-2">
          <div className={`flex flex-col ${showHistory && isMultiple ? 'w-[65%]' : 'flex-1'} min-w-0 transition-all duration-300`}>
            <div className="flex-1 bg-dragon-surface rounded-xl border border-dragon-border overflow-hidden relative flex items-center justify-center">
              {processing && !currentFrame ? (
                <div className="text-center">
                  <div className="inline-block w-12 h-12 border-4 border-dragon-green border-t-transparent rounded-full animate-spin mb-4" />
                  <div className="text-dragon-green text-lg tracking-widest animate-pulse">SCANNING</div>
                  <div className="text-dragon-gray2 text-xs mt-2">{progress}</div>
                </div>
              ) : currentFrame ? (
                <InspectionView imageUrl={currentFrame.image_url} detections={currentFrame.detections || []} />
              ) : done && !currentFrame ? (
                <div className="text-center text-dragon-gray2">
                  <div className="text-5xl mb-3">&#128268;</div>
                  <div className="text-lg">Sin detecciones</div>
                  <div className="text-xs mt-1">No se detecto nmotor en los archivos</div>
                </div>
              ) : (
                <div className="text-center text-dragon-gray3">
                  <div className="text-6xl mb-3">&#9881;</div>
                  <div className="text-lg tracking-widest">STANDBY</div>
                  <div className="text-xs mt-1 text-dragon-gray3">Seleccione archivo(s) para procesar</div>
                </div>
              )}
            </div>
          </div>

          <div className={`flex flex-col ${showHistory && isMultiple ? 'w-[35%]' : 'w-80'} min-w-0 ml-3 transition-all duration-300`}>
            <div className="flex-1 min-h-0">
              <HistoryGrid sessions={sessions} onRefresh={fetchSessions} />
            </div>
          </div>
        </div>
      )}

      {/* === MOBILE LAYOUT (<768px) === */}
      {isMobile && (
        <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
          {mobileTab === 'view' && (
            <div className="flex-1 px-2 pb-1 pt-1 min-h-0">
              <div className="w-full h-full bg-dragon-surface rounded-xl border border-dragon-border overflow-hidden relative flex items-center justify-center">
                {processing && !currentFrame ? (
                  <div className="text-center">
                    <div className="inline-block w-10 h-10 border-4 border-dragon-green border-t-transparent rounded-full animate-spin mb-3" />
                    <div className="text-dragon-green text-sm tracking-widest animate-pulse">SCANNING</div>
                    <div className="text-dragon-gray2 text-[10px] mt-1">{progress}</div>
                  </div>
                ) : currentFrame ? (
                  <InspectionView imageUrl={currentFrame.image_url} detections={currentFrame.detections || []} />
                ) : done && !currentFrame ? (
                  <div className="text-center text-dragon-gray2">
                    <div className="text-4xl mb-2">&#128268;</div>
                    <div className="text-base">Sin detecciones</div>
                  </div>
                ) : (
                  <div className="text-center text-dragon-gray3">
                    <div className="text-5xl mb-2">&#9881;</div>
                    <div className="text-base tracking-widest">STANDBY</div>
                  </div>
                )}
              </div>
            </div>
          )}

          {mobileTab === 'details' && (
            <div className="flex-1 px-2 pb-1 pt-1 min-h-0">
              <HistoryGrid sessions={sessions} onRefresh={fetchSessions} />
            </div>
          )}

          {mobileTab === 'history' && (
            <div className="flex-1 px-2 pb-1 pt-1 min-h-0">
              <HistoryGrid sessions={sessions} onRefresh={fetchSessions} />
            </div>
          )}

          <div className="flex items-stretch border-t border-dragon-border bg-dragon-surface shrink-0">
            {[
              { key: 'view', label: 'VIEW', icon: '\u{1F4F7}' },
              { key: 'details', label: 'REPORTE', icon: '\u{1F4CA}' },
              { key: 'history', label: 'HISTORIAL', icon: '\u{1F4CB}' },
            ].map((tab) => (
              <button
                key={tab.key}
                onClick={() => setMobileTab(tab.key)}
                className={`flex-1 flex flex-col items-center justify-center py-2 text-[10px] tracking-wider font-bold transition-colors ${
                  mobileTab === tab.key
                    ? 'text-dragon-green border-t-2 border-dragon-green bg-dragon-green/5'
                    : 'text-dragon-gray3 border-t-2 border-transparent hover:text-dragon-gray2'
                }`}
              >
                <span className="text-sm mb-0.5">{tab.icon}</span>
                <span>{tab.label}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {validateDialog && (
        <ValidateDialog
          info={validateDialog}
          loading={validateLoading}
          results={validateResults}
          onValidate={handleValidate}
          onClose={() => { setValidateDialog(null); setValidateResults(null) }}
        />
      )}

      {barcodeLoading && !validationStep && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2 sm:p-0">
          <div className="bg-dragon-surface rounded-xl border border-dragon-border w-full max-w-[400px] mx-auto flex flex-col shadow-2xl px-5 py-8">
            <div className="flex flex-col items-center gap-4 text-center">
              <div className="inline-block w-10 h-10 border-3 border-dragon-yellow border-t-transparent rounded-full animate-spin" />
              <div className="text-dragon-fg text-sm font-bold tracking-wider">SCANEANDO ETIQUETA...</div>
              <div className="text-dragon-gray2 text-xs">Leyendo código de barras y texto</div>
            </div>
          </div>
        </div>
      )}

      {validationStep === 'prompt' && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2 sm:p-0">
          <div className="bg-dragon-surface rounded-xl border border-dragon-border w-full max-w-[480px] mx-auto flex flex-col shadow-2xl">
            <div className="flex items-center justify-between px-5 py-4 border-b border-dragon-border">
              <div className="flex items-center gap-3">
                <div className="w-2 h-2 rounded-full bg-dragon-yellow animate-pulse" />
                <span className="text-sm font-bold text-dragon-fg tracking-wider">{isReverse ? 'VALIDAR MOTOR' : 'VALIDAR ETIQUETA'}</span>
              </div>
              <button onClick={() => setValidationStep(null)} className="text-dragon-gray2 hover:text-dragon-fg text-lg leading-none">&times;</button>
            </div>
            <div className="px-5 py-4 border-b border-dragon-border bg-dragon-input/50">
              {isReverse ? (
                <>
                  <div className="text-[10px] text-dragon-gray2 uppercase tracking-wider mb-1">Texto del motor</div>
                  <div className="text-sm font-mono text-dragon-green font-bold">{motorFirstText}</div>
                </>
              ) : (
                <>
                  <div className="text-[10px] text-dragon-gray2 uppercase tracking-wider mb-1">Código de barras</div>
                  <div className="flex items-center gap-2">
                    <div className="text-sm font-mono text-dragon-yellow font-bold">{barcodeText || etiquetaText}</div>
                    {barcodeValidated && (
                      <div className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-dragon-green/20 text-dragon-green">✓</div>
                    )}
                  </div>
                </>
              )}
            </div>
            <div className="px-5 py-6 flex flex-col items-center gap-4">
              <div className="text-dragon-gray2 text-sm text-center">
                {isReverse ? (
                  <>Suba una imagen de la <span className="text-dragon-yellow font-bold">ETIQUETA</span> para validar el motor</>
                ) : (
                  <>Suba una imagen del <span className="text-dragon-green font-bold">MOTOR</span> para validar la etiqueta</>
                )}
              </div>

              <input type="file" accept="image/*" capture="environment" onChange={handleValidationImage} className="hidden" id="val-camera" />
              <label htmlFor="val-camera" className="w-full h-12 flex items-center justify-center rounded-lg font-bold text-sm tracking-wider cursor-pointer bg-dragon-border text-dragon-green border border-dragon-green/40 hover:bg-dragon-border2 hover:border-dragon-green/60 active:bg-dragon-border2 select-none">
                <span className="mr-2">&#128247;</span> CAMARA
              </label>

              <input type="file" accept="image/*" onChange={handleValidationImage} className="hidden" id="val-file" />
              <label htmlFor="val-file" className="w-full h-12 flex items-center justify-center rounded-lg font-bold text-sm tracking-wider cursor-pointer bg-dragon-border text-dragon-blue border border-dragon-blue/40 hover:bg-dragon-border2 hover:border-dragon-blue/60 active:bg-dragon-border2 select-none">
                <span className="mr-2">&#128206;</span> ARCHIVO
              </label>

              <button onClick={() => setValidationStep(null)} className="text-[11px] text-dragon-gray3 hover:text-dragon-gray2 underline tracking-wider">
                CANCELAR
              </button>
            </div>
          </div>
        </div>
      )}

      {validationStep === 'processing' && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2 sm:p-0">
          <div className="bg-dragon-surface rounded-xl border border-dragon-border w-full max-w-[400px] mx-auto flex flex-col shadow-2xl px-5 py-8">
            <div className="flex flex-col items-center gap-4 text-center">
              <div className="inline-block w-10 h-10 border-3 border-dragon-blue border-t-transparent rounded-full animate-spin" />
              <div className="text-dragon-fg text-sm font-bold tracking-wider">VALIDANDO...</div>
              <div className="text-dragon-gray2 text-xs">Procesando imagen del motor</div>
            </div>
          </div>
        </div>
      )}

      {validationStep === 'result' && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2 sm:p-0">
          <div className="bg-dragon-surface rounded-xl border border-dragon-border w-full max-w-[480px] mx-auto flex flex-col shadow-2xl">
            <div className="flex items-center justify-between px-5 py-4 border-b border-dragon-border">
              <div className="flex items-center gap-3">
                <div className={`w-2 h-2 rounded-full ${validationResult?.match ? 'bg-dragon-green' : 'bg-dragon-red'} ${validationError ? 'bg-dragon-red' : ''}`} />
                <span className="text-sm font-bold text-dragon-fg tracking-wider">
                  {validationError ? 'ERROR' : validationResult?.match ? 'COINCIDE' : 'NO COINCIDE'}
                </span>
              </div>
              <button onClick={() => { setValidationStep(null); setValidationResult(null); setValidationError(null) }} className="text-dragon-gray2 hover:text-dragon-fg text-lg leading-none">&times;</button>
            </div>

            {validationError ? (
              <div className="px-5 py-8 text-center text-dragon-red text-sm">{validationError}</div>
            ) : (
              <div className="px-5 py-4 space-y-3">
                <div className="bg-dragon-input/50 rounded-lg border border-dragon-border p-3">
                  <div className="text-[10px] text-dragon-gray2 uppercase tracking-wider mb-1">Código de barras</div>
                  <div className="text-sm font-mono text-dragon-yellow font-bold">{barcodeText || etiquetaText}</div>
                </div>
                <div className="bg-dragon-input/50 rounded-lg border border-dragon-border p-3">
                  <div className="text-[10px] text-dragon-gray2 uppercase tracking-wider mb-1">Texto del motor</div>
                  <div className={`text-sm font-mono font-bold ${validationResult?.motorText ? 'text-dragon-green' : 'text-dragon-gray3'}`}>
                    {validationResult?.motorText || '(sin deteccion)'}
                  </div>
                </div>
                {validationResult && (
                  <div className="flex items-center justify-center gap-3 pt-2">
                    <div className={`text-lg font-black tracking-wider ${
                      validationResult.match
                        ? 'text-dragon-green'
                        : 'text-dragon-red'
                    }`}>
                      {validationResult.match ? 'OK' : 'NG'}
                    </div>
                    <div className={`text-xs font-bold px-2 py-1 rounded ${
                      validationResult.similarity >= 0.9
                        ? 'bg-dragon-green/20 text-dragon-green'
                        : validationResult.match
                          ? 'bg-dragon-yellow/20 text-dragon-yellow'
                          : 'bg-dragon-red/20 text-dragon-red'
                    }`}>
                      {(validationResult.similarity * 100).toFixed(0)}%
                    </div>
                  </div>
                )}
              </div>
            )}

            <div className="px-5 py-3 border-t border-dragon-border flex justify-center gap-3">
              {labelImageUrl && motorImageUrl && (
                <button
                  onClick={() => setShowComparison(true)}
                  className="h-8 w-8 flex items-center justify-center rounded-md text-sm bg-dragon-input border border-dragon-gray3/40 hover:bg-dragon-border2 select-none"
                  title="Visualizar ambas imágenes"
                >
                  &#128065;
                </button>
              )}
              {validationResult && validationResult.match === false && validationResult.motorText && (
                <button
                  onClick={() => setShowPrintConfirm(true)}
                  className="h-8 px-4 rounded-md text-[11px] font-bold tracking-wider bg-dragon-red/20 text-dragon-red border border-dragon-red/40 hover:bg-dragon-red/30 select-none"
                >
                  &#128424; IMPRIMIR
                </button>
              )}
              <button
                onClick={() => { setValidationStep('prompt'); setValidationResult(null); setValidationError(null) }}
                className="h-8 px-5 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-blue border border-dragon-blue/40 hover:bg-dragon-border2 select-none"
              >
                REINTENTAR
              </button>
              <button
                onClick={() => { setValidationStep(null); setValidationResult(null); setValidationError(null) }}
                className="h-8 px-5 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-fg hover:bg-dragon-border2 select-none"
              >
                CERRAR
              </button>
            </div>
          </div>
        </div>
      )}

      {showPrintConfirm && (
        <div className="fixed inset-0 z-[55] flex items-center justify-center bg-black/70 p-2 sm:p-0">
          <div className="bg-dragon-surface rounded-xl border border-dragon-border w-full max-w-[400px] mx-auto flex flex-col shadow-2xl px-5 py-6">
            <div className="flex flex-col items-center gap-4 text-center">
              <div className="text-3xl">&#128424;</div>
              <div className="text-dragon-fg text-sm font-bold tracking-wider">IMPRIMIR ETIQUETA</div>
              <div className="text-dragon-gray2 text-xs">
                {validationResult?.match === false
                  ? 'La etiqueta no coincide con el motor. Desea imprimir una nueva etiqueta con el numero de motor?'
                  : 'Desea imprimir una etiqueta con el numero de motor?'}
              </div>
              <div className="text-dragon-green font-mono text-sm font-bold">
                {validationResult?.motorText || motorFirstText || ''}
              </div>
            </div>
            <div className="flex justify-center gap-3 mt-6">
              <button
                onClick={() => setShowPrintConfirm(false)}
                className="h-9 px-6 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-fg hover:bg-dragon-border2 select-none"
              >
                CANCELAR
              </button>
              <button
                onClick={handlePrintLabel}
                disabled={printLoading}
                className="h-9 px-6 rounded-md text-[11px] font-bold tracking-wider bg-dragon-red/20 text-dragon-red border border-dragon-red/40 hover:bg-dragon-red/30 select-none disabled:opacity-50"
              >
                {printLoading ? 'GENERANDO...' : 'IMPRIMIR'}
              </button>
            </div>
          </div>
        </div>
      )}

      {showComparison && labelImageUrl && motorImageUrl && (
        <div className="fixed inset-0 z-[60] flex flex-col bg-black/95" onClick={() => setShowComparison(false)}>
          <div className="flex items-center justify-between px-5 py-3 shrink-0 bg-dragon-surface border-b border-dragon-border">
            <span className="text-sm font-bold text-dragon-fg tracking-wider">COMPARAR</span>
            <button
              onClick={() => setShowComparison(false)}
              className="text-dragon-gray2 hover:text-dragon-fg text-xl leading-none"
            >
              &times;
            </button>
          </div>
          <div className="flex-1 flex flex-col sm:flex-row min-h-0" onClick={(e) => e.stopPropagation()}>
            <div className="flex-1 flex flex-col min-h-0 border-b sm:border-b-0 sm:border-r border-dragon-border/50">
              <div className="px-4 py-2 text-[10px] uppercase tracking-wider text-dragon-yellow font-bold bg-dragon-input/30 shrink-0">
                ETIQUETA
              </div>
              <div className="flex-1 flex items-center justify-center p-2 min-h-0 bg-black">
                <img
                  src={`${API_BASE}${labelImageUrl}`}
                  alt="etiqueta"
                  className="max-h-full max-w-full object-contain"
                />
              </div>
            </div>
            <div className="flex-1 flex flex-col min-h-0">
              <div className="px-4 py-2 text-[10px] uppercase tracking-wider text-dragon-green font-bold bg-dragon-input/30 shrink-0">
                MOTOR
              </div>
              <div className="flex-1 flex items-center justify-center p-2 min-h-0 bg-black">
                <img
                  src={`${API_BASE}${motorImageUrl}`}
                  alt="motor"
                  className="max-h-full max-w-full object-contain"
                />
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
