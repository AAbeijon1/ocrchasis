import InspectionView from './ImageViewer.jsx'
import HistoryGrid from './ReportTable.jsx'

export default function MobileLayout({ mobileTab, setMobileTab, currentFrame, processing, progress, done, sessions, refreshing, fetchSessions }) {
  return (
    <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
      {mobileTab === 'view' && (
        <div className="flex-1 px-2 pb-1 pt-1 min-h-0">
          <div className="w-full h-full bg-dragon-surface rounded-xl border border-dragon-border overflow-hidden relative flex items-center justify-center">
            {processing && !currentFrame ? (
              <div className="text-center">
                <div className="inline-block w-10 h-10 border-4 border-dragon-green border-t-transparent rounded-full animate-spin mb-3" />
                <div className="text-dragon-green text-sm tracking-widest animate-pulse">SCANNING</div>
                <div className="text-dragon-gray2 text-[10px] mt-1">{progress}</div>
              </div>
            ) : currentFrame ? (
              <InspectionView imageUrl={currentFrame.image_url} detections={currentFrame.detections || []} />
            ) : done && !currentFrame ? (
              <div className="text-center text-dragon-gray2">
                <div className="text-4xl mb-2">&#128268;</div>
                <div className="text-base">Sin detecciones</div>
              </div>
            ) : (
              <div className="text-center text-dragon-gray3">
                <div className="text-5xl mb-2">&#9881;</div>
                <div className="text-base tracking-widest">STANDBY</div>
              </div>
            )}
          </div>
        </div>
      )}
      {mobileTab === 'details' && (
        <div className="flex-1 px-2 pb-1 pt-1 min-h-0">
          <HistoryGrid sessions={sessions} onRefresh={fetchSessions} refreshing={refreshing} />
        </div>
      )}
      {mobileTab === 'history' && (
        <div className="flex-1 px-2 pb-1 pt-1 min-h-0">
          <HistoryGrid sessions={sessions} onRefresh={fetchSessions} refreshing={refreshing} />
        </div>
      )}
      <div className="flex items-stretch border-t border-dragon-border bg-dragon-surface shrink-0">
        {[
          { key: 'view', label: 'VIEW', icon: '\u{1F4F7}' },
          { key: 'details', label: 'REPORTE', icon: '\u{1F4CA}' },
          { key: 'history', label: 'HISTORIAL', icon: '\u{1F4CB}' },
        ].map((tab) => (
          <button key={tab.key} onClick={() => setMobileTab(tab.key)}
            className={`flex-1 flex flex-col items-center justify-center py-2 text-[10px] tracking-wider font-bold transition-colors ${
              mobileTab === tab.key ? 'text-dragon-green border-t-2 border-dragon-green bg-dragon-green/5' : 'text-dragon-gray3 border-t-2 border-transparent hover:text-dragon-gray2'
            }`}>
            <span className="text-sm mb-0.5">{tab.icon}</span>
            <span>{tab.label}</span>
          </button>
        ))}
      </div>
    </div>
  )
}
