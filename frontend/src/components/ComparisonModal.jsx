import API_BASE from '../config.js'

export default function ComparisonModal({ labelImageUrl, motorImageUrl, onClose }) {
  return (
    <div className="fixed inset-0 z-[60] flex flex-col bg-black/95" onClick={onClose}>
      <div className="flex items-center justify-between px-5 py-3 shrink-0 bg-dragon-surface border-b border-dragon-border">
        <span className="text-sm font-bold text-dragon-fg tracking-wider">COMPARAR</span>
        <button onClick={onClose} className="text-dragon-gray2 hover:text-dragon-fg text-xl leading-none">&times;</button>
      </div>
      <div className="flex-1 flex flex-col sm:flex-row min-h-0" onClick={(e) => e.stopPropagation()}>
        <div className="flex-1 flex flex-col min-h-0 border-b sm:border-b-0 sm:border-r border-dragon-border/50">
          <div className="px-4 py-2 text-[10px] uppercase tracking-wider text-dragon-yellow font-bold bg-dragon-input/30 shrink-0">ETIQUETA</div>
          <div className="flex-1 flex items-center justify-center p-2 min-h-0 bg-black">
            <img src={`${API_BASE}${labelImageUrl}`} alt="etiqueta" className="max-h-full max-w-full object-contain" />
          </div>
        </div>
        <div className="flex-1 flex flex-col min-h-0">
          <div className="px-4 py-2 text-[10px] uppercase tracking-wider text-dragon-green font-bold bg-dragon-input/30 shrink-0">MOTOR</div>
          <div className="flex-1 flex items-center justify-center p-2 min-h-0 bg-black">
            <img src={`${API_BASE}${motorImageUrl}`} alt="motor" className="max-h-full max-w-full object-contain" />
          </div>
        </div>
      </div>
    </div>
  )
}
