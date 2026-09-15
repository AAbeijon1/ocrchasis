import InspectionView from './ImageViewer.jsx'
import HistoryGrid from './ReportTable.jsx'

export default function DesktopLayout({ currentFrame, processing, progress, done, sessions, refreshing, fetchSessions, showHistory, isMultiple }) {
  return (
    <div className="flex-1 flex gap-0 min-h-0 px-4 pb-4 pt-2">
      <div className={`flex flex-col ${showHistory && isMultiple ? 'w-[65%]' : 'flex-1'} min-w-0 transition-all duration-300`}>
        <div className="flex-1 bg-dragon-surface rounded-xl border border-dragon-border overflow-hidden relative flex items-center justify-center">
          {processing && !currentFrame ? (
            <div className="text-center">
              <div className="inline-block w-12 h-12 border-4 border-dragon-green border-t-transparent rounded-full animate-spin mb-4" />
              <div className="text-dragon-green text-lg tracking-widest animate-pulse">SCANNING</div>
              <div className="text-dragon-gray2 text-xs mt-2">{progress}</div>
            </div>
          ) : currentFrame ? (
            <InspectionView imageUrl={currentFrame.image_url} detections={currentFrame.detections || []} />
          ) : done && !currentFrame ? (
            <div className="text-center text-dragon-gray2">
              <div className="text-5xl mb-3">&#128268;</div>
              <div className="text-lg">Sin detecciones</div>
              <div className="text-xs mt-1">No se detecto nmotor en los archivos</div>
            </div>
          ) : (
            <div className="text-center text-dragon-gray3">
              <div className="text-6xl mb-3">&#9881;</div>
              <div className="text-lg tracking-widest">STANDBY</div>
              <div className="text-xs mt-1 text-dragon-gray3">Seleccione archivo(s) para procesar</div>
            </div>
          )}
        </div>
      </div>
      <div className={`flex flex-col ${showHistory && isMultiple ? 'md:w-[35%] lg:w-[35%] xl:w-[32%] 2xl:w-[30%]' : 'md:w-64 lg:w-72 xl:w-80'} min-w-0 ml-3 transition-all duration-300`}>
        <div className="flex-1 min-h-0">
          <HistoryGrid sessions={sessions} onRefresh={fetchSessions} refreshing={refreshing} />
        </div>
      </div>
    </div>
  )
}
