export default function StatusBadge({ matchStatus, processing }) {
  if (processing) {
    return (
      <div className="h-full bg-dragon-surface rounded-xl border border-dragon-border flex items-center justify-center">
        <div className="text-center">
          <div className="inline-block w-6 h-6 border-2 border-dragon-yellow border-t-transparent rounded-full animate-spin mb-1" />
          <div className="text-dragon-yellow text-sm font-bold tracking-[0.15em] animate-pulse">SCANNING</div>
        </div>
      </div>
    )
  }

  if (matchStatus === null || matchStatus === undefined) {
    return (
      <div className="h-full bg-dragon-surface rounded-xl border border-dragon-border flex items-center justify-center">
        <div className="text-center">
          <div className="text-4xl font-black text-dragon-gray3 tracking-[0.2em]">STANDBY</div>
          <div className="text-[10px] text-dragon-gray3 mt-0.5">ESPERANDO INSPECCION</div>
        </div>
      </div>
    )
  }

  if (matchStatus === false) {
    return (
      <div className="h-full rounded-xl flex items-center justify-center bg-[#1a0a0a] border-2 border-dragon-red relative overflow-hidden"
        style={{ boxShadow: '0 0 30px rgba(196,116,110,0.25), inset 0 0 40px rgba(196,116,110,0.08)' }}
      >
        <div className="absolute inset-0 opacity-[0.03]"
          style={{
            backgroundImage: 'repeating-linear-gradient(0deg, transparent, transparent 2px, #c4746e 2px, #c4746e 3px)',
            backgroundSize: '100% 3px',
          }}
        />
        <div className="text-center relative z-10">
          <div className="text-6xl font-black tracking-[0.15em] text-dragon-red"
            style={{ textShadow: '0 0 40px rgba(196,116,110,0.6), 0 0 80px rgba(196,116,110,0.3)' }}>
            NG
          </div>
          <div className="text-[10px] text-dragon-red/60 tracking-[0.2em] mt-1">NO CONFORME</div>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full rounded-xl flex items-center justify-center bg-[#0a1a0a] border-2 border-dragon-green relative overflow-hidden"
      style={{ boxShadow: '0 0 30px rgba(135,169,135,0.25), inset 0 0 40px rgba(135,169,135,0.08)' }}
    >
      <div className="absolute inset-0 opacity-[0.03]"
        style={{
          backgroundImage: 'repeating-linear-gradient(0deg, transparent, transparent 2px, #87a987 2px, #87a987 3px)',
          backgroundSize: '100% 3px',
        }}
      />
      <div className="text-center relative z-10">
        <div className="text-6xl font-black tracking-[0.15em] text-dragon-green"
          style={{ textShadow: '0 0 40px rgba(135,169,135,0.6), 0 0 80px rgba(135,169,135,0.3)' }}>
          OK
        </div>
        <div className="text-[10px] text-dragon-green/60 tracking-[0.2em] mt-1">CONFORME</div>
      </div>
    </div>
  )
}
