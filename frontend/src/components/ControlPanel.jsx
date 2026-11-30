export default function TopBar({ files, processing, showHistory, onSelect, onReset, onToggleHistory, progress, onOpenCamera, onOpenRtsp, onOpenMetrics }) {
  const fileCount = files.length
  const hasFiles = fileCount > 0
  const label = !hasFiles ? 'SELECCIONAR' : `${fileCount} archivo${fileCount !== 1 ? 's' : ''}`

  const btnBase = 'h-9 px-5 flex items-center justify-center rounded-md font-bold text-[11px] tracking-wider cursor-pointer select-none'
  const btnDisabled = 'bg-dragon-border text-dragon-gray3 cursor-not-allowed'

  return (
    <div className="flex items-center gap-3 px-4 h-16 border-b border-dragon-border bg-dragon-surface shrink-0">
      <div className="flex items-center gap-2.5">
        <div className="w-2.5 h-2.5 rounded-full bg-dragon-green shadow-[0_0_8px_rgba(135,169,135,0.6)]" />
        <span className="hidden md:inline text-sm text-dragon-green tracking-[0.15em] font-bold whitespace-nowrap">MOTOR INSPECTION</span>
        <span className="md:hidden text-xs text-dragon-green tracking-[0.15em] font-bold">MI</span>
      </div>

      <div className="w-px h-8 bg-dragon-border mx-2 max-md:hidden" />

      <input type="file" accept="video/*,image/*" multiple onChange={onSelect} className="hidden" id="file-input" disabled={processing} />
      <label htmlFor="file-input" className={`max-md:hidden ${btnBase} ${processing ? btnDisabled : 'bg-dragon-border text-dragon-blue border border-dragon-blue/40 hover:bg-dragon-border2 hover:border-dragon-blue/60 active:bg-dragon-border2'}`}>
        {label}
      </label>

      <input type="file" accept="video/*,image/*" multiple onChange={onSelect} className="hidden" id="file-input-mob" disabled={processing} />
      <label htmlFor="file-input-mob" className={`md:hidden h-9 w-9 flex items-center justify-center rounded-md font-bold text-sm cursor-pointer select-none ${processing ? btnDisabled : 'bg-dragon-border text-dragon-blue border border-dragon-blue/40 active:bg-dragon-border2'}`}>
        &#128206;
      </label>

      <button
        onClick={onOpenCamera}
        disabled={processing}
        className={`max-md:hidden ${btnBase} ${processing ? btnDisabled : 'bg-dragon-border text-dragon-green border border-dragon-green/40 hover:bg-dragon-border2 hover:border-dragon-green/60 active:bg-dragon-border2'}`}
      >
        <span className="mr-1.5">&#128247;</span> CAMARA
      </button>

      <button
        onClick={onOpenCamera}
        disabled={processing}
        className={`md:hidden h-9 w-9 flex items-center justify-center rounded-md font-bold text-sm ${processing ? btnDisabled : 'bg-dragon-border text-dragon-green border border-dragon-green/40 active:bg-dragon-border2'}`}
      >
        &#128247;
      </button>

      <button
        onClick={onOpenRtsp}
        disabled={processing}
        className={`md:hidden h-9 w-9 flex items-center justify-center rounded-md font-bold text-sm ${processing ? btnDisabled : 'bg-dragon-border text-dragon-blue border border-dragon-blue/40 active:bg-dragon-border2'}`}
        title="RTSP"
      >
        &#128269;
      </button>

      <button
        onClick={onOpenRtsp}
        disabled={processing}
        className={`max-md:hidden ${btnBase} ${processing ? btnDisabled : 'bg-dragon-border text-dragon-blue border border-dragon-blue/40 hover:bg-dragon-border2 hover:border-dragon-blue/60 active:bg-dragon-border2'}`}
      >
        <span className="mr-1.5">&#128269;</span> RTSP
      </button>

      <button
        onClick={onOpenMetrics}
        className={`max-md:hidden ${btnBase} bg-dragon-border text-dragon-yellow border border-dragon-yellow/40 hover:bg-dragon-border2 hover:border-dragon-yellow/60 active:bg-dragon-border2`}
      >
        MÉTRICAS
      </button>

      <button
        onClick={onReset}
        disabled={processing}
        className={`max-md:hidden h-9 px-4 rounded-md font-bold text-[11px] tracking-wider ${processing ? btnDisabled : 'bg-dragon-border text-dragon-red border border-dragon-red/40 hover:bg-dragon-border2 hover:border-dragon-red/60 active:bg-dragon-border2'}`}
      >
        RESET
      </button>

      <button
        onClick={onToggleHistory}
        className={`max-md:hidden h-9 px-4 rounded-md font-bold text-[11px] tracking-wider border ${showHistory ? 'bg-dragon-border text-dragon-blue border-dragon-blue/60' : 'bg-transparent text-dragon-gray2 border-dragon-border hover:bg-dragon-border hover:text-dragon-gray hover:border-dragon-gray3'}`}
      >
        {showHistory ? 'OCULTAR' : 'HISTORIAL'}
      </button>

      <div className="flex-1" />

      {progress && <span className="text-[11px] max-md:text-[10px] text-dragon-gray2 tracking-wider truncate max-w-[120px] md:max-w-none">{progress}</span>}

      <span className="max-md:hidden text-[10px] text-dragon-gray3 whitespace-nowrap">{new Date().toLocaleString()}</span>
    </div>
  )
}
