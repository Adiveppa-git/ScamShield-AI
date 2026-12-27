export default function DashboardSkeleton() {
  return (
    <div className="animate-pulse space-y-5" aria-busy="true" aria-label="Loading dashboard">
      <div className="h-14 rounded-lg border border-ss-border bg-ss-surface" />
      <div className="h-24 rounded-lg border border-ss-border bg-ss-surface" />
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="h-72 rounded-lg border border-ss-border bg-ss-surface lg:col-span-5" />
        <div className="h-72 rounded-lg border border-ss-border bg-ss-surface lg:col-span-7" />
      </div>
      <div className="h-64 rounded-lg border border-ss-border bg-ss-surface" />
    </div>
  )
}
