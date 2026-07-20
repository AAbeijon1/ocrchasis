import { useState, useCallback, useEffect, useRef } from 'react'
import axios from 'axios'
import API_BASE from '../config.js'

export default function useValidation({ results, currentFrame, done, processing, files, fetchSessions }) {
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
              label_id: res.data.data.id, motor_id: motorFirstRecordId,
              source: res.data.data.source || '', barcode_text: barcodeTextVal,
              judged_text: res.data.data.judged_text || labelText, ocr_text: labelText,
              motor_text: motorFirstText, match_result: match, similarity,
              label_image_url: res.data.data.image_url, motor_image_url: motorFirstImageUrl,
            }, { timeout: 10000 }).finally(() => fetchSessions())
          }
        } else {
          setValidationError(res.data.error || 'Error al procesar la imagen')
        }
      } else {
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
              label_id: labelRecordId, motor_id: res.data.data.id,
              source: res.data.data.source || '', barcode_text: barcodeText,
              judged_text: barcodeText, ocr_text: sourceText, motor_text: motorText,
              match_result: match, similarity,
              label_image_url: labelImageUrl, motor_image_url: res.data.data.image_url,
            }, { timeout: 10000 }).finally(() => fetchSessions())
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

  const handlePrintLabel = useCallback(async () => {
    setPrintLoading(true)
    try {
      const motorNumber = validationResult?.motorText || motorFirstText || ''
      const payload = { motor_text: motorNumber, barcode_text: motorNumber }
      const res = await axios.post(`${API_BASE}/api/v1/label/generate`, payload, {
        responseType: 'blob', timeout: 15000,
      })
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
      const a = document.createElement('a')
      a.href = url
      a.download = `etiqueta_${motorNumber.replace(/\s/g, '_').replace(/\//g, '_')}.pdf`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      window.URL.revokeObjectURL(url)
    } catch {
      setValidationError('Error al generar la etiqueta')
    }
    setPrintLoading(false)
    setShowPrintConfirm(false)
  }, [validationResult, motorFirstText])

  const reset = useCallback(() => {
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

  return {
    validationStep, setValidationStep, etiquetaText, barcodeText, setBarcodeText,
    barcodeValidated, barcodeLoading, validationResult, setValidationResult,
    validationError, setValidationError, labelRecordId, motorRecordId,
    labelImageUrl, motorImageUrl, showComparison, setShowComparison,
    showPrintConfirm, setShowPrintConfirm, printLoading, isReverse,
    motorFirstText, motorFirstRecordId, motorFirstImageUrl,
    handleValidationImage, handlePrintLabel, getValidateInfo, reset,
  }
}
