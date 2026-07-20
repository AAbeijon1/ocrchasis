export default function ValidationPrompt({ isReverse, motorFirstText, barcodeText, etiquetaText, barcodeValidated, onImage, onClose }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2 sm:p-0">
      <div className="bg-dragon-surface rounded-xl border border-dragon-border w-full max-w-[480px] mx-auto flex flex-col shadow-2xl">
        <div className="flex items-center justify-between px-5 py-4 border-b border-dragon-border">
          <div className="flex items-center gap-3">
            <div className="w-2 h-2 rounded-full bg-dragon-yellow animate-pulse" />
            <span className="text-sm font-bold text-dragon-fg tracking-wider">{isReverse ? 'VALIDAR MOTOR' : 'VALIDAR ETIQUETA'}</span>
          </div>
          <button onClick={onClose} className="text-dragon-gray2 hover:text-dragon-fg text-lg leading-none">&times;</button>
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
          <input type="file" accept="image/*" capture="environment" onChange={onImage} className="hidden" id="val-camera" />
          <label htmlFor="val-camera" className="w-full h-12 flex items-center justify-center rounded-lg font-bold text-sm tracking-wider cursor-pointer bg-dragon-border text-dragon-green border border-dragon-green/40 hover:bg-dragon-border2 hover:border-dragon-green/60 active:bg-dragon-border2 select-none">
            <span className="mr-2">&#128247;</span> CAMARA
          </label>
          <input type="file" accept="image/*" onChange={onImage} className="hidden" id="val-file" />
          <label htmlFor="val-file" className="w-full h-12 flex items-center justify-center rounded-lg font-bold text-sm tracking-wider cursor-pointer bg-dragon-border text-dragon-blue border border-dragon-blue/40 hover:bg-dragon-border2 hover:border-dragon-blue/60 active:bg-dragon-border2 select-none">
            <span className="mr-2">&#128206;</span> ARCHIVO
          </label>
          <button onClick={onClose} className="text-[11px] text-dragon-gray3 hover:text-dragon-gray2 underline tracking-wider">CANCELAR</button>
        </div>
      </div>
    </div>
  )
}
