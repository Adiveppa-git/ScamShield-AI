import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import ScamShieldAssistant from '../components/assistant/ScamShieldAssistant'
import Topbar from '../components/layout/Topbar'

export default function AppLayout() {
  const [assistantState, setAssistantState] = useState('closed') // 'closed' | 'open' | 'minimized'

  return (
    <div className="flex min-h-screen flex-col bg-ss-bg text-ss-text">
      <Topbar />
      <div className="ss-ambient-canvas flex min-w-0 flex-1 flex-col">
        <main className="w-full flex-1 px-4 pb-24 pt-5 sm:px-6 lg:px-8">
          <div className="w-full">
            <Outlet />
          </div>
        </main>
      </div>
      <ScamShieldAssistant
        panelState={assistantState}
        onPanelStateChange={setAssistantState}
      />
    </div>
  )
}
