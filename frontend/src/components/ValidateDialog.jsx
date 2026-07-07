import { useEffect } from 'react'

export default function ValidateDialog({ info, loading, results, onValidate, onClose }) {
  useEffect(() => {
    if (!loading && !results) {
      onValidate(info.text, info.sourceClass)
    }
  }, [])

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2 sm:p-0">
      <div className="bg-dragon-surface rounded-xl border border-dragon-border w-full max-w-[520px] mx-auto max-h-[85vh] sm:max-h-[80vh] flex flex-col shadow-2xl">
        <div className="flex items-center justify-between px-5 py-4 border-b border-dragon-border">
          <div className="flex items-center gap-3">
            <div className="w-2 h-2 rounded-full bg-dragon-blue animate-pulse" />
            <span className="text-sm font-bold text-dragon-fg tracking-wider">
              VALIDAR CON {info.targetLabel}
            </span>
          </div>
          <button onClick={onClose} className="text-dragon-gray2 hover:text-dragon-fg text-lg leading-none">&times;</button>
        </div>

        <div className="px-5 py-3 border-b border-dragon-border bg-dragon-input/50">
          <div className="text-[10px] text-dragon-gray2 uppercase tracking-wider mb-1">
            Texto de origen ({info.sourceClass === 'nmotor' ? 'MOTOR' : 'ETIQUETA'})
          </div>
          <div className="text-sm font-mono text-dragon-green font-bold">{info.text}</div>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {loading && (
            <div className="flex items-center justify-center py-12">
              <div className="inline-block w-8 h-8 border-2 border-dragon-blue border-t-transparent rounded-full animate-spin" />
              <span className="ml-3 text-dragon-gray2 text-sm">Buscando coincidencias...</span>
            </div>
          )}

          {results && !results.success && (
            <div className="text-dragon-red text-sm text-center py-8">{results.error || 'Error al validar'}</div>
          )}

          {results && results.success && results.matches.length === 0 && (
            <div className="text-center py-12">
              <div className="text-4xl mb-3 text-dragon-gray3">&#128269;</div>
              <div className="text-dragon-gray2 text-sm font-bold">Sin coincidencias</div>
              <div className="text-dragon-gray3 text-xs mt-1">
                No se encontro ningun {info.targetLabel} con &ge;90% de similitud
              </div>
            </div>
          )}

          {results && results.success && results.matches.length > 0 && (
            <div className="flex flex-col gap-2">
              <div className="text-[10px] text-dragon-gray2 uppercase tracking-wider mb-1">
                {results.match_count} coincidencia{results.match_count !== 1 ? 's' : ''} encontrada{results.match_count !== 1 ? 's' : ''}
                {' '}(&ge;90%)
              </div>
              {results.matches.map((m, i) => (
                <div
                  key={i}
                  className="flex items-center gap-3 bg-dragon-input rounded-lg border border-dragon-border p-3"
                >
                  <img
                    src={m.image_url}
                    alt=""
                    className="w-16 h-12 object-cover rounded border border-dragon-border shrink-0"
                  />
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-mono text-dragon-green font-bold truncate">{m.ocr_text}</div>
                    <div className="flex items-center gap-2 mt-1">
                      <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                        m.similarity >= 0.95
                          ? 'bg-dragon-green/20 text-dragon-green'
                          : 'bg-dragon-yellow/20 text-dragon-yellow'
                      }`}>
                        {(m.similarity * 100).toFixed(0)}%
                      </span>
                      <span className="text-[9px] text-dragon-gray3 truncate">{m.source}</span>
                    </div>
                  </div>
                  <a
                    href={m.image_url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-dragon-blue text-xs hover:underline shrink-0"
                  >
                    VER
                  </a>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="px-5 py-3 border-t border-dragon-border flex justify-end">
          <button
            onClick={onClose}
            className="h-8 px-5 rounded-md text-[11px] font-bold tracking-wider bg-dragon-border text-dragon-fg hover:bg-dragon-border2"
          >
            CERRAR
          </button>
        </div>
      </div>
    </div>
  )
}
