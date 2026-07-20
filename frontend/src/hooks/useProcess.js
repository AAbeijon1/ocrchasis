import { useState, useRef, useEffect, useCallback } from 'react'
import axios from 'axios'
import API_BASE from '../config.js'

export default function useProcess() {
  const [files, setFiles] = useState([])
  const [processing, setProcessing] = useState(false)
  const [progress, setProgress] = useState('')
  const [done, setDone] = useState(false)
  const [results, setResults] = useState([])
  const [selectedIdx, setSelectedIdx] = useState(-1)
  const [processIds, setProcessIds] = useState([])
  const [processErrors, setProcessErrors] = useState([])
  const [error, setError] = useState(null)
  const pollRef = useRef(null)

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
    if (files.length > 0) handleProcess()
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
                id: pid, source: res.data.video_name || pid,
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

    return () => { cancelled = true; if (pollRef.current) clearInterval(pollRef.current) }
  }, [processIds])

  const handleSelectResult = useCallback((idx) => setSelectedIdx(idx), [])

  const reset = useCallback(() => {
    if (pollRef.current) clearInterval(pollRef.current)
    setFiles([])
    setResults([])
    setSelectedIdx(-1)
    setProcessing(false)
    setDone(false)
    setProgress('')
    setProcessIds([])
    setProcessErrors([])
  }, [])

  const currentResult = selectedIdx >= 0 && selectedIdx < results.length ? results[selectedIdx] : null
  const currentFrame = currentResult?.frames?.[0] || null
  const isMultiple = results.length > 1 ||
    (results.length === 1 && results[0].frames?.length > 1)

  const injectResult = useCallback((item) => {
    setResults((prev) => {
      const exists = prev.findIndex((r) => r.id === item.id)
      if (exists >= 0) { setSelectedIdx(exists); return prev }
      const merged = [...prev, item]
      setSelectedIdx(merged.length - 1)
      return merged
    })
  }, [])

  return {
    files, setFiles, error, processing, progress, done, results, setResults,
    selectedIdx, setSelectedIdx, processErrors, pollRef,
    currentResult, currentFrame, isMultiple,
    handleProcess, handleSelectResult, reset, injectResult,
  }
}
