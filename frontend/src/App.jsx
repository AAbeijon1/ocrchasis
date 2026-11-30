import { useState, useCallback, useEffect } from 'react'
import axios from 'axios'
import API_BASE from './config.js'
import TopBar from './components/ControlPanel.jsx'
import ValidateDialog from './components/ValidateDialog.jsx'
import DesktopLayout from './components/DesktopLayout.jsx'
import ValidationPrompt from './components/ValidationPrompt.jsx'
import ValidationProcessing from './components/ValidationProcessing.jsx'
import ValidationResult from './components/ValidationResult.jsx'
import PrintConfirm from './components/PrintConfirm.jsx'
import ComparisonModal from './components/ComparisonModal.jsx'
import CameraPreview from './components/CameraPreview.jsx'
import MetricsPanel from './components/MetricsPanel.jsx'
import useProcess from './hooks/useProcess.js'
import useValidation from './hooks/useValidation.js'
import useSessions from './hooks/useSessions.js'

export default function App() {
  const proc = useProcess()
  const { sessions, refreshing, fetchSessions } = useSessions()
  const val = useValidation({
    results: proc.results, currentFrame: proc.currentFrame,
    done: proc.done, processing: proc.processing, files: proc.files,
    fetchSessions,
  })

  const [showHistory, setShowHistory] = useState(true)
  const [isMobile, setIsMobile] = useState(window.innerWidth < 768)
  const [validateDialog, setValidateDialog] = useState(null)
  const [validateLoading, setValidateLoading] = useState(false)
  const [validateResults, setValidateResults] = useState(null)
  const [error, setError] = useState(null)
  const [showCamera, setShowCamera] = useState(false)
  const [rtspUrl, setRtspUrl] = useState('')
  const [showMetrics, setShowMetrics] = useState(false)

  const handleOpenRtsp = useCallback(() => {
    setShowCamera(true)
    setRtspUrl('')
  }, [])

  useEffect(() => {
    const check = () => setIsMobile(window.innerWidth < 768)
    window.addEventListener('resize', check)
    return () => window.removeEventListener('resize', check)
  }, [])

  useEffect(() => {
    if (proc.results.length > 0) setShowHistory(true)
  }, [proc.results])

  const isMultiple = proc.results.length > 1 ||
    (proc.results.length === 1 && proc.results[0].frames?.length > 1) ||
    sessions.length > 1

  const handleValidate = useCallback(async (text, sourceClass) => {
    setValidateLoading(true)
    setValidateResults(null)
    try {
      const res = await axios.post(`${API_BASE}/api/v1/validate`, {
        text, class: sourceClass, threshold: 0.9,
      }, { timeout: 15000 })
      setValidateResults(res.data)
    } catch {
      setValidateResults({ success: false, error: 'Error de conexion', matches: [] })
    }
    setValidateLoading(false)
  }, [])

  const handleSelect = useCallback((e) => {
    const selected = Array.from(e.target.files || [])
    if (!selected.length) return
    setError(null)
    setValidateDialog(null)
    setValidateResults(null)
    proc.reset()
    val.reset()
    proc.setFiles(selected)
  }, [proc, val])

  const handleReset = useCallback(() => {
    proc.reset()
    val.reset()
    setShowHistory(false)
    setValidateDialog(null)
    setValidateResults(null)
  }, [proc, val])

  const handleCameraCapture = useCallback((motorFile, labelFile, motorText) => {
    setShowCamera(false)
    setError(null)
    setValidateDialog(null)
    setValidateResults(null)
    proc.reset()
    val.reset()
    val.handleCameraPair(motorFile, labelFile, motorText)
  }, [proc, val])

  const handleHistorySelect = useCallback((item) => {
    val.reset()
    val.inspectedRef && (val.inspectedRef.current = null)
    proc.injectResult({
      id: item.id, source: item.source || item.id, timestamp: item.timestamp,
      frames: item.frames || [],
      match_status: item.match_info?.match ?? item.frames?.[0]?.match_info?.match ?? item.frames?.[0]?.is_motor ?? null,
      processing_time_ms: null,
      confidence: item.frames?.[0]?.detections?.[0]?.bbox?.confidence ?? null,
      match_info: item.match_info || item.frames?.[0]?.match_info || null,
    })
  }, [proc, val])

  return (
    <div className="h-screen w-screen bg-dragon-bg text-dragon-fg font-mono flex flex-col overflow-hidden">
      {!isMobile && (
        <TopBar
          files={proc.files} processing={proc.processing} showHistory={showHistory}
          onSelect={handleSelect} onReset={handleReset}
          onToggleHistory={() => setShowHistory((s) => !s)}
          progress={proc.progress}
          onOpenCamera={() => setShowCamera(true)}
          onOpenRtsp={handleOpenRtsp}
          onOpenMetrics={() => setShowMetrics(true)}
        />
      )}

      {!isMobile && error && (
        <div className="mx-4 mt-2 bg-[#1a0a0a] border border-dragon-red rounded px-4 py-3 text-dragon-red text-sm">
          ERROR: {error}
        </div>
      )}
      {!isMobile && proc.processErrors.length > 0 && (
        <div className="mx-4 mt-2 bg-[#1a1200] border border-dragon-orange rounded px-4 py-3 text-dragon-orange text-sm max-h-20 overflow-y-auto">
          {proc.processErrors.map((e, i) => <div key={i}>{e}</div>)}
        </div>
      )}

      {isMobile ? (
        /* ---- MODO LECTOR (celular): solo el icono de cámara ---- */
        showCamera ? (
          <CameraPreview
            onClose={() => { setShowCamera(false); setRtspUrl('') }}
            rtspUrl={rtspUrl}
            onRtspUrlChange={setRtspUrl}
            onOpenMetrics={() => setShowMetrics(true)}
            readerMode
          />
        ) : (
          <div className="relative w-full h-full">
            <button
              onClick={() => setShowCamera(true)}
              className="w-full h-full flex flex-col items-center justify-center gap-5 bg-dragon-bg active:scale-95 select-none cursor-pointer"
            >
              <div className="w-36 h-36 rounded-full border-4 border-dragon-green/70 bg-dragon-surface flex items-center justify-center shadow-[0_0_30px_rgba(135,169,135,0.5)]">
                <span className="text-6xl leading-none" style={{ filter: 'grayscale(0.1)' }}>&#128247;</span>
              </div>
              <div className="text-dragon-green text-base tracking-[0.25em] font-bold animate-pulse">TOCAR PARA ESCANEAR</div>
              <div className="text-dragon-gray3 text-[10px] tracking-wider">MOTOR + ETIQUETA</div>
            </button>
            <button
              onClick={() => setShowMetrics(true)}
              className="absolute bottom-6 left-1/2 -translate-x-1/2 h-11 px-7 rounded-full text-xs font-bold tracking-[0.2em] bg-dragon-surface text-dragon-yellow border border-dragon-yellow/50 shadow-lg active:scale-95"
            >
              MÉTRICAS
            </button>
          </div>
        )
      ) : (
        <DesktopLayout
          currentFrame={proc.currentFrame} processing={proc.processing}
          progress={proc.progress} done={proc.done}
          sessions={sessions} refreshing={refreshing} fetchSessions={fetchSessions}
          showHistory={showHistory} isMultiple={isMultiple}
        />
      )}

      {!isMobile && validateDialog && (
        <ValidateDialog
          info={validateDialog} loading={validateLoading}
          results={validateResults} onValidate={handleValidate}
          onClose={() => { setValidateDialog(null); setValidateResults(null) }}
        />
      )}

      {!isMobile && val.validationStep === 'prompt' && (
        <ValidationPrompt
          motorFirstText={val.motorFirstText}
          onImage={val.handleValidationImage}
          onClose={val.reset}
        />
      )}
      {!isMobile && <ValidationProcessing show={val.validationStep === 'processing'} />}
      {!isMobile && val.validationStep === 'result' && (
        <ValidationResult
          validationResult={val.validationResult} validationError={val.validationError}
          barcodeText={val.barcodeText} etiquetaText={val.etiquetaText}
          labelImageUrl={val.labelImageUrl} motorImageUrl={val.motorImageUrl}
          onShowComparison={() => val.setShowComparison(true)}
          onPrint={() => val.setShowPrintConfirm(true)}
          onRetry={() => { val.setValidationStep('prompt'); val.setValidationResult(null); val.setValidationError(null) }}
          onClose={val.reset}
        />
      )}

      {!isMobile && val.showPrintConfirm && (
        <PrintConfirm
          validationResult={val.validationResult} motorFirstText={val.motorFirstText}
          printLoading={val.printLoading}
          onConfirm={val.handlePrintLabel}
          onCancel={() => val.setShowPrintConfirm(false)}
        />
      )}

      {!isMobile && val.showComparison && val.labelImageUrl && val.motorImageUrl && (
        <ComparisonModal
          labelImageUrl={val.labelImageUrl} motorImageUrl={val.motorImageUrl}
          onClose={() => val.setShowComparison(false)}
        />
      )}

      <MetricsPanel open={showMetrics} onClose={() => setShowMetrics(false)} />
    </div>
  )
}
