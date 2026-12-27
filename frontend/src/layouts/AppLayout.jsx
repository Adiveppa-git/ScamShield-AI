import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import ScamShieldAssistant from '../components/assistant/ScamShieldAssistant'
import Sidebar from '../components/layout/Sidebar'
import Topbar from '../components/layout/Topbar'

export default function AppLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [railCollapsed, setRailCollapsed] = useState(false)

  return (
    <div className="flex min-h-screen bg-ss-bg text-ss-text">
      <Sidebar
        open={sidebarOpen}
        collapsed={railCollapsed}
        onToggleCollapse={() => setRailCollapsed((prev) => !prev)}
        onClose={() => setSidebarOpen(false)}
      />
      <div className="ss-ambient-canvas flex min-w-0 flex-1 flex-col">
        <Topbar onOpenMenu={() => setSidebarOpen(true)} />
        <main className="flex-1 px-4 pb-20 pt-5 sm:px-6 lg:px-8">
          <div className="mx-auto w-full max-w-[1440px]">
            <Outlet />
          </div>
        </main>
      </div>
      <ScamShieldAssistant />
    </div>
  )
}
