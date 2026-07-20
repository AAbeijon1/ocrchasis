export default function BarcodeLoading({ show }) {
  if (!show) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-2 sm:p-0">
      <div className="bg-dragon-surface rounded-xl border border-dragon-border w-full max-w-[400px] mx-auto flex flex-col shadow-2xl px-5 py-8">
        <div className="flex flex-col items-center gap-4 text-center">
          <div className="inline-block w-10 h-10 border-3 border-dragon-yellow border-t-transparent rounded-full animate-spin" />
          <div className="text-dragon-fg text-sm font-bold tracking-wider">SCANEANDO ETIQUETA...</div>
          <div className="text-dragon-gray2 text-xs">Leyendo código de barras y texto</div>
        </div>
      </div>
    </div>
  )
}
