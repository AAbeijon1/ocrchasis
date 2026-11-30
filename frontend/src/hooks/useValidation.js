import { useState, useCallback, useEffect, useRef } from 'react'
import axios from 'axios'
import API_BASE from '../config.js'

export default function useValidation({ results, currentFrame, done, processing, files, fetchSessions }) {
  const [validationStep, setValidationStep] = useState(null)
  const [etiquetaText, setEtiquetaText] = useState('')
  const [barcodeText, setBarcodeText] = useState('')
  const [validationResult, setValidationResult] = useState(null)
  const [validationError, setValidationError] = useState(null)
  const [labelRecordId, setLabelRecordId] = useState(null)
  const [motorRecordId, setMotorRecordId] = useState(null)
  const [labelImageUrl, setLabelImageUrl] = useState(null)
  const [motorImageUrl, setMotorImageUrl] = useState(null)
  const [showComparison, setShowComparison] = useState(false)
  const [showPrintConfirm, setShowPrintConfirm] = useState(false)
  const [printLoading, setPrintLoading] = useState(false)
  const [motorFirstText, setMotorFirstText] = useState('')
  const [motorFirstRecordId, setMotorFirstRecordId] = useState(null)
  const [motorFirstImageUrl, setMotorFirstImageUrl] = useState(null)
  const inspectedRef = useRef(null)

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
      inspectedRef.current = resultId
      setValidationError('Se detectó solo la etiqueta. La captura debe comenzar por el MOTOR.')
      setValidationStep('result')
    } else if (nmotor && !net) {
      setMotorFirstText(nmotor.ocr_text)
      setMotorFirstRecordId(resultId)
      setMotorImageUrl(frame.image_url)
      inspectedRef.current = resultId
      setValidationStep('prompt')
    }
  }, [done, processing, results, files])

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
    const tInspect = performance.now()
    try {
      const form = new FormData()
      form.append('file', file)
      const res = await axios.post(`${API_BASE}/api/v1/inspect-label`, form, { timeout: 30000 })
      const labelMs = Math.round(performance.now() - tInspect)
      if (res.data.success && res.data.data) {
        const labelText = res.data.data.judged_text || res.data.data.ocr_text || ''
        const barcodeTextVal = res.data.data.barcode_text || ''
        const labelNumber = barcodeTextVal || labelText
        const { match, similarity } = _computeMatch(labelNumber, motorFirstText)
        setLabelRecordId(res.data.data.id)
        setLabelImageUrl(res.data.data.image_url)
        setBarcodeText(barcodeTextVal)
        setEtiquetaText(labelText)
        setValidationResult({ match, similarity, motorText: motorFirstText, etiquetaText: labelText })
        if (motorFirstRecordId) {
          axios.post(`${API_BASE}/api/v1/session/save`, {
            label_id: res.data.data.id, motor_id: motorFirstRecordId,
            source: res.data.data.source || '', barcode_text: barcodeTextVal,
            judged_text: res.data.data.judged_text || labelText, ocr_text: labelText,
            motor_text: motorFirstText, match_result: match, similarity,
            label_image_url: res.data.data.image_url, motor_image_url: motorFirstImageUrl,
            timings: { flow: 'archivos', deteccion_etiqueta_ms: labelMs },
          }, { timeout: 10000 }).finally(() => fetchSessions())
        }
      } else {
        setValidationError(res.data.error || 'Error al procesar la imagen')
      }
    } catch (err) {
      setValidationError(err.response?.data?.detail || err.message || 'Error de conexión')
    }
    setValidationStep('result')
  }, [motorFirstText, motorFirstRecordId, motorFirstImageUrl])

  const handleCameraPair = useCallback(async (motorFile, labelFile, motorTextArg) => {
    setValidationStep('processing')
    setValidationError(null)
    setValidationResult(null)
    const tProcedure = performance.now()
    try {
      const motForm = new FormData()
      motForm.append('file', motorFile)
      const tMotor = performance.now()
      const motRes = await axios.post(`${API_BASE}/api/v1/inspect`, motForm, { timeout: 60000 })
      const motorMs = Math.round(performance.now() - tMotor)
      if (!motRes.data.success || !motRes.data.data) {
        throw new Error('No se pudo procesar la imagen del motor')
      }
      const motorDet = motRes.data.data.detections?.find((d) => d.class_name === 'nmotor')
      const motorText = motorDet?.ocr_text || motorTextArg || ''
      if (!motorText) {
        throw new Error('No se pudo leer el numero de motor')
      }
      const motorId = motRes.data.data.id
      const motorImg = motRes.data.data.image_url

      const labForm = new FormData()
      labForm.append('file', labelFile)
      const tLabel = performance.now()
      const labRes = await axios.post(`${API_BASE}/api/v1/inspect-label`, labForm, { timeout: 30000 })
      const labelMs = Math.round(performance.now() - tLabel)
      if (!labRes.data.success || !labRes.data.data) {
        throw new Error('No se pudo procesar la imagen de la etiqueta')
      }
      const labelText = labRes.data.data.judged_text || labRes.data.data.ocr_text || ''
      const barcodeTextVal = labRes.data.data.barcode_text || ''
      const labelNumber = barcodeTextVal || labelText
      const { match, similarity } = _computeMatch(labelNumber, motorText)

      setLabelRecordId(labRes.data.data.id)
      setLabelImageUrl(labRes.data.data.image_url)
      setBarcodeText(barcodeTextVal)
      setEtiquetaText(labelText)
      setMotorRecordId(motorId)
      setMotorImageUrl(motorImg)
      setMotorFirstText(motorText)
      setValidationResult({ match, similarity, motorText, etiquetaText: labelText })

      axios.post(`${API_BASE}/api/v1/session/save`, {
        label_id: labRes.data.data.id, motor_id: motorId,
        source: labRes.data.data.source || '', barcode_text: barcodeTextVal,
        judged_text: labRes.data.data.judged_text || labelText, ocr_text: labelText,
        motor_text: motorText, match_result: match, similarity,
        label_image_url: labRes.data.data.image_url, motor_image_url: motorImg,
        timings: {
          flow: 'archivos',
          deteccion_motor_ms: motorMs,
          deteccion_etiqueta_ms: labelMs,
          total_ms: Math.round(performance.now() - tProcedure),
        },
      }, { timeout: 10000 }).finally(() => fetchSessions())
    } catch (err) {
      setValidationError(err.response?.data?.detail || err.message || 'Error de conexión')
    }
    setValidationStep('result')
  }, [fetchSessions])

  const handlePrintLabel = useCallback(async () => {
    setPrintLoading(true)
    try {
      const motorNumber = validationResult?.motorText || motorFirstText || ''
      const payload = { motor_text: motorNumber, barcode_text: motorNumber }
      await axios.post(`${API_BASE}/api/v1/label/print`, payload, { timeout: 15000 })
    } catch {
      setValidationError('Error al imprimir en la Zebra')
    }
    setPrintLoading(false)
    setShowPrintConfirm(false)
  }, [validationResult, motorFirstText])

  const reset = useCallback(() => {
    setValidationStep(null)
    setEtiquetaText('')
    setBarcodeText('')
    setValidationResult(null)
    setValidationError(null)
    setLabelRecordId(null)
    setMotorRecordId(null)
    setLabelImageUrl(null)
    setMotorImageUrl(null)
    setShowComparison(false)
    setShowPrintConfirm(false)
    setPrintLoading(false)
    setMotorFirstText('')
    setMotorFirstRecordId(null)
    setMotorFirstImageUrl(null)
    inspectedRef.current = null
  }, [])

  return {
    validationStep, setValidationStep, etiquetaText, barcodeText, setBarcodeText,
    validationResult, setValidationResult,
    validationError, setValidationError, labelRecordId, motorRecordId,
    labelImageUrl, motorImageUrl, showComparison, setShowComparison,
    showPrintConfirm, setShowPrintConfirm, printLoading,
    motorFirstText, motorFirstRecordId, motorFirstImageUrl,
    handleValidationImage, handleCameraPair, handlePrintLabel, getValidateInfo, reset,
  }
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
  const a = _normalizeNumber(motorNumber)   // motor = fuente de verdad
  const b = _normalizeNumber(etiquetaNumber)
  if (!a || !b) return { match: null, similarity: 0 }
  if (b.includes(a)) return { match: true, similarity: 1 }
  const lcs = _lcs(a, b)
  const similarity = a.length ? lcs.length / a.length : 0
  return { match: false, similarity }
}
