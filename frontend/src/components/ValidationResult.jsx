export default function ValidationResult({ validationResult, validationError, barcodeText, etiquetaText, labelImageUrl, motorImageUrl, onShowComparison, onPrint, onRetry, onClose }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2 sm:p-0">
      <div className="bg-dragon-surface rounded-xl border border-dragon-border w-full max-w-[480px] mx-auto flex flex-col shadow-2xl">
        <div className="flex items-center justify-between px-5 py-4 border-b border-dragon-border">
          <div className="flex items-center gap-3">
            <div className={`w-2 h-2 rounded-full ${validationResult?.match ? 'bg-dragon-green' : 'bg-dragon-red'} ${validationError ? 'bg-dragon-red' : ''}`} />
            <span className="text-sm font-bold text-dragon-fg tracking-wider">
              {validationError ? 'ERROR' : validationResult?.match ? 'COINCIDE' : 'NO COINCIDE'}
            </span>
          </div>
          <button onClick={onClose} className="text-dragon-gray2 hover:text-dragon-fg text-lg leading-none">&times;</button>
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
                <div className={`text-lg font-black tracking-wider ${validationResult.match ? 'text-dragon-green' : 'text-dragon-red'}`}>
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
            <button onClick={onShowComparison} className="h-8 w-8 flex items-center justify-center rounded-md text-sm bg-dragon-input border border-dragon-gray3/40 hover:bg-dragon-border2 select-none" title="Visualizar ambas imágenes">
              &#128065;
            </button>
          )}
          {validationResult && validationResult.match === false && validationResult.motorText && (
            <button onClick={onPrint} className="h-8 px-4 rounded-md text-[11px] font-bold tracking-wider bg-dragon-red/20 text-dragon-red border border-dragon-red/40 hover:bg-dragon-red/30 select-none">
              &#128424; IMPRIMIR
            </button>
          )}
          <button onClick={onRetry} className="h-8 px-5 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-blue border border-dragon-blue/40 hover:bg-dragon-border2 select-none">
            REINTENTAR
          </button>
          <button onClick={onClose} className="h-8 px-5 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-fg hover:bg-dragon-border2 select-none">
            CERRAR
          </button>
        </div>
      </div>
    </div>
  )
}
