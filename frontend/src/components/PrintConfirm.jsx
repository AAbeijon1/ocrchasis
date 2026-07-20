export default function PrintConfirm({ validationResult, motorFirstText, printLoading, onConfirm, onCancel }) {
  return (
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
          <div className="text-dragon-green font-mono text-sm font-bold">{validationResult?.motorText || motorFirstText || ''}</div>
        </div>
        <div className="flex justify-center gap-3 mt-6">
          <button onClick={onCancel} className="h-9 px-6 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-fg hover:bg-dragon-border2 select-none">CANCELAR</button>
          <button onClick={onConfirm} disabled={printLoading} className="h-9 px-6 rounded-md text-[11px] font-bold tracking-wider bg-dragon-red/20 text-dragon-red border border-dragon-red/40 hover:bg-dragon-red/30 select-none disabled:opacity-50">
            {printLoading ? 'GENERANDO...' : 'IMPRIMIR'}
          </button>
        </div>
      </div>
    </div>
  )
}
