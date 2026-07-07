export default function ResultCard({ result, processing }) {
  if (processing) {
    return (
      <div className="h-full bg-dragon-surface rounded-xl border border-dragon-border p-4 flex flex-col gap-3">
        <div className="text-[10px] text-dragon-gray2 uppercase tracking-[0.15em]">Resultado</div>
        <div className="flex-1 flex items-center justify-center text-dragon-gray2 text-sm">PROCESANDO...</div>
      </div>
    )
  }

  if (!result) {
    return (
      <div className="h-full bg-dragon-surface rounded-xl border border-dragon-border p-4 flex flex-col gap-3">
        <div className="text-[10px] text-dragon-gray2 uppercase tracking-[0.15em]">Resultado</div>
        <div className="flex-1 flex items-center justify-center text-dragon-gray3 text-sm">
          <div className="text-center">
            <div className="text-3xl mb-1">&#8212;</div>
            <div>SIN DATOS</div>
          </div>
        </div>
      </div>
    )
  }

  const dets = result.detections || []
  const nmotorDet = dets.find((d) => d.class_name === 'nmotor')
  const netDet = dets.find((d) => d.class_name === 'netiqueta')

  const time = result.processing_time_ms ? `${result.processing_time_ms} ms` : '---'

  return (
    <div className="h-full bg-dragon-surface rounded-xl border border-dragon-border p-4 flex flex-col gap-3 overflow-y-auto">
      <div className="text-[10px] text-dragon-gray2 uppercase tracking-[0.15em] border-b border-dragon-border pb-2">
        Resultado de Inspeccion
      </div>

      <div className="flex flex-col gap-2 flex-1">
        <div className="text-[9px] text-dragon-green uppercase tracking-[0.1em] font-bold">[ MOTOR ]</div>
        <Field
          label="CARACTERES LEIDOS"
          value={nmotorDet?.ocr_text || '(sin deteccion)'}
          color={nmotorDet?.ocr_text ? 'text-dragon-green' : 'text-dragon-gray3'}
        />
        {nmotorDet?.bbox?.confidence && (
          <Field label="CONFIANZA" value={`${(nmotorDet.bbox.confidence * 100).toFixed(1)}%`} color="text-dragon-yellow" />
        )}

        <div className="text-[9px] text-dragon-yellow uppercase tracking-[0.1em] font-bold mt-1">[ ETIQUETA ]</div>
        <Field
          label="CARACTERES LEIDOS"
          value={netDet?.ocr_text || '(sin deteccion)'}
          color={netDet?.ocr_text ? 'text-dragon-yellow' : 'text-dragon-gray3'}
        />
        {netDet?.bbox?.confidence && (
          <Field label="CONFIANZA" value={`${(netDet.bbox.confidence * 100).toFixed(1)}%`} color="text-dragon-yellow" />
        )}

        <Field label="TIEMPO PROCESO" value={time} color="text-dragon-blue" />
      </div>

      <div className="mt-auto pt-2 border-t border-dragon-border">
        <div className="text-[9px] text-dragon-gray3 mb-0.5">ID</div>
        <div className="text-[10px] text-dragon-gray2 font-mono truncate">{result.id || '---'}</div>
        {result.source && (
          <>
            <div className="text-[9px] text-dragon-gray3 mb-0.5 mt-1">Archivo</div>
            <div className="text-[10px] text-dragon-gray2 font-mono truncate">{result.source}</div>
          </>
        )}
      </div>
    </div>
  )
}

function Field({ label, value, color }) {
  return (
    <div>
      <div className="text-[9px] text-dragon-gray2 uppercase tracking-[0.1em] mb-0.5">{label}</div>
      <div className={`text-sm font-bold ${color} bg-dragon-input px-3 py-2 rounded font-mono truncate border border-dragon-border`}>
        {value}
      </div>
    </div>
  )
}
