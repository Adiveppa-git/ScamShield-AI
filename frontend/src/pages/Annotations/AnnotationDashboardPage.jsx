import {
  AlertCircle,
  BarChart3,
  CheckCircle2,
  ClipboardCheck,
  ClipboardList,
  Download,
  FileText,
  Info,
  Loader2,
  ShieldAlert,
} from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import Badge from '../../components/common/Badge'
import Button from '../../components/common/Button'
import Card from '../../components/common/Card'
import { annotationService } from '../../services/annotationService'
import {
  CONFIDENCE_SCALE,
  TAXONOMY_V2_TRAINING_CATEGORIES,
  UNCERTAIN_CATEGORY,
  formatKappaDisplay,
  formatRoleLabel,
  getAnnotationCategoryLabel,
  validateAnnotationForm,
} from '../../utils/annotationHelpers'
import { formatApiErrorMessage } from '../../utils/validation'

const TABS = [
  { id: 'overview', label: 'Overview', icon: BarChart3 },
  { id: 'tasks', label: 'My Tasks', icon: ClipboardList },
  { id: 'annotate', label: 'Annotate', icon: FileText },
  { id: 'quality', label: 'Quality Monitor', icon: ClipboardCheck },
]

function StatTile({ label, value, accent = 'text-ss-text' }) {
  return (
    <div className="ss-card p-4">
      <p className="ss-label-mono">{label}</p>
      <p className={`mt-2 font-mono text-2xl font-bold tabular-nums ${accent}`}>
        {value ?? 0}
      </p>
    </div>
  )
}

export default function AnnotationDashboardPage() {
  const [activeTab, setActiveTab] = useState('overview')
  const [loading, setLoading] = useState(true)
  const [accessError, setAccessError] = useState('')
  const [profile, setProfile] = useState(null)
  const [taxonomy, setTaxonomy] = useState(null)
  const [overview, setOverview] = useState(null)
  const [quality, setQuality] = useState(null)

  const [tasksData, setTasksData] = useState({ items: [], total: 0, page: 1, page_size: 15 })
  const [tasksFilter, setTasksFilter] = useState('')
  const [batchFilter, setBatchFilter] = useState('')
  const [recordSearchInput, setRecordSearchInput] = useState('')
  const [recordSearchApplied, setRecordSearchApplied] = useState('')
  const [tasksLoading, setTasksLoading] = useState(false)

  const [selectedTask, setSelectedTask] = useState(null)
  const [form, setForm] = useState({
    primaryCategory: '',
    confidence: 3,
    evidenceReason: '',
    notes: '',
    isUncertain: false,
  })
  const [formErrors, setFormErrors] = useState({})
  const [actionMessage, setActionMessage] = useState({ type: '', text: '' })
  const [submitting, setSubmitting] = useState(false)
  const [exportMessage, setExportMessage] = useState({ type: '', text: '' })

  const loadCore = useCallback(async () => {
    setLoading(true)
    setAccessError('')
    try {
      const me = await annotationService.getProfile()
      setProfile(me)
      const [tax, ov, ql] = await Promise.all([
        annotationService.getTaxonomy(),
        annotationService.getOverview(),
        annotationService.getQuality(),
      ])
      setTaxonomy(tax)
      setOverview(ov)
      setQuality(ql)
    } catch (err) {
      if (err?.status === 403) {
        setAccessError(
          'Your account does not have an assigned annotation reviewer role (Reviewer A, Reviewer B, or Adjudicator).',
        )
      } else {
        setAccessError(formatApiErrorMessage(err, 'Unable to load annotation dashboard.'))
      }
    } finally {
      setLoading(false)
    }
  }, [])

  const loadTasks = useCallback(async (page = 1, filter = '', batch = '', recordId = '') => {
    setTasksLoading(true)
    try {
      const res = await annotationService.listTasks({
        page,
        pageSize: 15,
        personalStatus: filter || null,
        batchId: batch || null,
        recordId: recordId || null,
      })
      setTasksData(res)
    } catch (err) {
      setActionMessage({
        type: 'error',
        text: formatApiErrorMessage(err, 'Failed to load assigned tasks.'),
      })
    } finally {
      setTasksLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    const run = async () => {
      if (!active) return
      await loadCore()
    }
    void run()
    return () => {
      active = false
    }
  }, [loadCore])

  useEffect(() => {
    if (!profile || activeTab !== 'tasks') return undefined
    let active = true
    const run = async () => {
      if (!active) return
      await loadTasks(1, tasksFilter, batchFilter, recordSearchApplied)
    }
    void run()
    return () => {
      active = false
    }
  }, [profile, activeTab, tasksFilter, batchFilter, recordSearchApplied, loadTasks])

  const openTask = async (recordId) => {
    setActionMessage({ type: '', text: '' })
    setFormErrors({})
    try {
      const detail = await annotationService.getTaskDetail(recordId)
      setSelectedTask(detail)
      setForm({
        primaryCategory: detail.my_submission?.primary_category || '',
        confidence: detail.my_submission?.confidence || 3,
        evidenceReason: detail.my_submission?.evidence_reason || '',
        notes: detail.my_submission?.notes || '',
        isUncertain: Boolean(detail.my_submission?.is_uncertain),
      })
      setActiveTab('annotate')
    } catch (err) {
      setActionMessage({
        type: 'error',
        text: formatApiErrorMessage(err, 'Could not open annotation task.'),
      })
    }
  }

  const handleSubmit = async (action = 'submit') => {
    if (!selectedTask || submitting) return
    setActionMessage({ type: '', text: '' })

    if (profile?.role === 'adjudicator') {
      const errs = validateAnnotationForm({
        primaryCategory: form.primaryCategory,
        confidence: form.confidence,
        evidenceReason: form.evidenceReason,
        isUncertain: form.isUncertain,
      })
      if (Object.keys(errs).length > 0) {
        setFormErrors(errs)
        return
      }
      setSubmitting(true)
      try {
        const finalCat = form.isUncertain ? UNCERTAIN_CATEGORY : form.primaryCategory
        const res = await annotationService.submitAdjudication(selectedTask.record_id, {
          final_category: finalCat,
          confidence: Number(form.confidence),
          explanation: form.evidenceReason.trim(),
        })
        setActionMessage({
          type: 'success',
          text: `Adjudication saved (${res.status}).`,
        })
        await loadCore()
        await loadTasks(tasksData.page, tasksFilter, batchFilter, recordSearchApplied)
        setSelectedTask(null)
      } catch (err) {
        setActionMessage({
          type: 'error',
          text: formatApiErrorMessage(err, 'Adjudication submission failed.'),
        })
      } finally {
        setSubmitting(false)
      }
      return
    }

    if (action === 'submit') {
      const errs = validateAnnotationForm({
        primaryCategory: form.primaryCategory,
        confidence: form.confidence,
        evidenceReason: form.evidenceReason,
        isUncertain: form.isUncertain,
      })
      if (Object.keys(errs).length > 0) {
        setFormErrors(errs)
        return
      }
    }

    setSubmitting(true)
    try {
      const payload =
        action === 'skip'
          ? { action: 'skip', evidence_reason: form.evidenceReason.trim() }
          : {
              action: 'submit',
              primary_category: form.isUncertain ? UNCERTAIN_CATEGORY : form.primaryCategory,
              confidence: Number(form.confidence),
              evidence_reason: form.evidenceReason.trim(),
              notes: form.notes.trim() || null,
              is_uncertain: Boolean(form.isUncertain),
            }
      await annotationService.submitAnnotation(selectedTask.record_id, payload)
      setActionMessage({
        type: 'success',
        text:
          action === 'skip'
            ? `Task ${selectedTask.record_id} skipped.`
            : `Independent annotation saved for ${selectedTask.record_id}.`,
      })
      await loadCore()
      const refreshed = await annotationService.getTaskDetail(selectedTask.record_id)
      setSelectedTask(refreshed)
    } catch (err) {
      setActionMessage({
        type: 'error',
        text: formatApiErrorMessage(err, 'Annotation submission failed.'),
      })
    } finally {
      setSubmitting(false)
    }
  }

  const handleExport = async () => {
    setExportMessage({ type: '', text: '' })
    try {
      const res = await annotationService.exportTrainingDataset()
      setExportMessage({
        type: 'success',
        text: `Exported ${res.exported_rows} approved rows to ${res.output_path}.`,
      })
    } catch (err) {
      setExportMessage({
        type: 'error',
        text: formatApiErrorMessage(err, 'Export refused: quality or coverage gates not met.'),
      })
    }
  }

  if (loading) {
    return (
      <div className="flex min-h-[260px] items-center justify-center text-sm text-ss-muted">
        <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
        Loading annotation workspace…
      </div>
    )
  }

  if (accessError) {
    return (
      <Card title="Human Annotation Management" className="max-w-2xl border-amber-500/35">
        <div className="flex items-start gap-2.5 text-sm text-amber-200">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" aria-hidden="true" />
          <p>{accessError}</p>
        </div>
      </Card>
    )
  }

  const kappaDisplay = formatKappaDisplay(quality)
  const totalPages = Math.max(1, Math.ceil((tasksData.total || 0) / (tasksData.page_size || 15)))
  const categories = taxonomy?.categories || []
  const boundaryRules = taxonomy?.category_boundary_rules || []
  const multiIntentPolicy = taxonomy?.multi_intent_policy || null
  const isAdjudicator = profile?.role === 'adjudicator'

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-navy-700 pb-4">
        <div className="space-y-1">
          <span className="ss-label-mono text-ss-blue-light">
            Milestone 13 / Independent Dual Review
          </span>
          <h1 className="text-xl font-semibold tracking-tight text-ss-text sm:text-2xl">
            Human Annotation Management
          </h1>
          <p className="text-sm text-slate-400">
            Blind two-reviewer labeling under <span className="font-mono">{profile?.taxonomy_version}</span>.
            Legacy binary labels and partner decisions are strictly isolated server-side.
          </p>
        </div>
        <Badge variant="info">{formatRoleLabel(profile?.role)}</Badge>
      </header>

      <nav className="flex flex-wrap gap-2 border-b border-ss-border pb-3" aria-label="Annotation tabs">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setActiveTab(id)}
            className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-2 text-xs font-medium transition-colors ${
              activeTab === id
                ? 'border-ss-blue-border bg-ss-blue-soft text-ss-blue-light'
                : 'border-ss-border bg-ss-chrome/60 text-slate-300 hover:bg-navy-800/50'
            }`}
          >
            <Icon className="h-3.5 w-3.5" aria-hidden="true" />
            {label}
          </button>
        ))}
      </nav>

      {actionMessage.text && (
        <div
          className={`flex items-start gap-2 rounded-md border px-4 py-3 text-xs ${
            actionMessage.type === 'success'
              ? 'border-emerald-400/35 bg-emerald-400/10 text-emerald-200'
              : 'border-rose-400/35 bg-rose-400/10 text-rose-200'
          }`}
        >
          {actionMessage.type === 'success' ? (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          )}
          <span>{actionMessage.text}</span>
        </div>
      )}

      {activeTab === 'overview' && overview && (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <StatTile label="Total Records" value={overview.total_records} />
            <StatTile label="Pending Records" value={overview.pending_records} accent="text-amber-300" />
            <StatTile label="Reviewer A Completed" value={overview.reviewer_a_completed} accent="text-ss-blue-light" />
            <StatTile label="Reviewer B Completed" value={overview.reviewer_b_completed} accent="text-ss-blue-light" />
            <StatTile label="Dual-Reviewed" value={overview.dual_reviewed_count} />
            <StatTile label="Approved for Export" value={overview.approved_count} accent="text-emerald-400" />
            {isAdjudicator && !overview.agreement_metrics_hidden && (
              <>
                <StatTile label="Agreed" value={overview.agreed_count} accent="text-emerald-300" />
                <StatTile
                  label="Disagreed / Needs Adjudication"
                  value={(overview.disagreed_count ?? 0) + (overview.adjudication_required_count ?? 0)}
                  accent="text-rose-300"
                />
                <StatTile label="Uncertain (Review Only)" value={overview.uncertain_count} accent="text-slate-300" />
              </>
            )}
          </div>
          {overview.agreement_metrics_hidden && (
            <div className="flex items-start gap-2 rounded border border-ss-blue-border/50 bg-ss-blue-soft/30 px-3 py-2 text-xs text-slate-300">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
              <span>
                Global agreed, disagreed, adjudication, and uncertain counts are hidden from independent
                reviewers to prevent inferring partner decisions during review.
              </span>
            </div>
          )}
        </div>
      )}

      {activeTab === 'tasks' && (
        <Card
          title="My Tasks"
          subtitle="Shows only your own personal review status — never partner decisions."
        >
          <div className="mb-4 space-y-3">
            <form
              className="flex flex-wrap items-center gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                setActionMessage({ type: '', text: '' })
                setRecordSearchApplied(recordSearchInput.trim())
              }}
            >
              <input
                type="text"
                aria-label="Search by record ID"
                placeholder="Search by record_id (e.g. catmsg_000050)"
                value={recordSearchInput}
                maxLength={64}
                onChange={(e) => setRecordSearchInput(e.target.value)}
                className="min-w-[240px] flex-1 rounded-md border border-ss-border bg-ss-chrome px-3 py-1.5 font-mono text-xs text-ss-text"
              />
              <Button size="sm" type="submit">
                Search ID
              </Button>
              {(recordSearchInput || recordSearchApplied) && (
                <Button
                  size="sm"
                  variant="secondary"
                  type="button"
                  onClick={() => {
                    setRecordSearchInput('')
                    setRecordSearchApplied('')
                    setActionMessage({ type: '', text: '' })
                  }}
                >
                  Clear
                </Button>
              )}
            </form>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-2">
                {[
                  { id: '', label: 'All Batches' },
                  { id: 'pilot_50', label: 'pilot_50 (Shared Pilot)' },
                  { id: 'main_queue', label: 'main_queue' },
                ].map((b) => (
                  <button
                    key={b.id || 'ALL_BATCH'}
                    type="button"
                    onClick={() => setBatchFilter(b.id)}
                    className={`rounded border px-2.5 py-1 text-xs ${
                      batchFilter === b.id
                        ? 'border-ss-blue-border bg-ss-blue-soft text-ss-blue-light'
                        : 'border-ss-border text-ss-muted'
                    }`}
                  >
                    {b.label}
                  </button>
                ))}
              </div>

              {!isAdjudicator && (
                <div className="flex flex-wrap gap-2">
                  {['', 'PENDING', 'SUBMITTED', 'SKIPPED'].map((flt) => (
                    <button
                      key={flt || 'ALL'}
                      type="button"
                      onClick={() => setTasksFilter(flt)}
                      className={`rounded border px-2.5 py-1 text-xs ${
                        tasksFilter === flt
                          ? 'border-ss-blue-border bg-ss-blue-soft text-ss-blue-light'
                          : 'border-ss-border text-ss-muted'
                      }`}
                    >
                      {flt || 'ALL'}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          {tasksLoading ? (
            <p className="py-6 text-center text-xs text-ss-muted">Loading tasks…</p>
          ) : tasksData.items.length === 0 ? (
            <p className="py-6 text-center text-xs text-ss-muted">
              No tasks available in this view.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-ss-border font-mono text-[11px] text-ss-muted">
                  <tr>
                    <th className="py-2 pr-3">Task ID</th>
                    <th className="py-2 pr-3">Batch</th>
                    <th className="py-2 pr-3">Sanitized Message</th>
                    <th className="py-2 pr-3">My Status</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ss-border/60">
                  {tasksData.items.map((item) => (
                    <tr key={item.record_id}>
                      <td className="whitespace-nowrap py-2.5 pr-3 font-mono text-slate-200">
                        {item.record_id}
                      </td>
                      <td className="whitespace-nowrap py-2.5 pr-3 font-mono text-[11px] text-ss-blue-light">
                        {item.batch_id || '—'}
                      </td>
                      <td className="max-w-md break-words py-2.5 pr-3 text-slate-300">
                        {item.sanitized_message}
                      </td>
                      <td className="whitespace-nowrap py-2.5 pr-3">
                        <Badge variant={item.personal_status === 'SUBMITTED' ? 'low' : 'neutral'}>
                          {item.personal_status}
                        </Badge>
                      </td>
                      <td className="whitespace-nowrap py-2.5">
                        <Button size="sm" variant="secondary" onClick={() => openTask(item.record_id)}>
                          {item.personal_status === 'PENDING' || isAdjudicator
                            ? 'Open'
                            : 'View'}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="mt-4 flex items-center justify-between border-t border-ss-border pt-3 text-xs text-ss-muted">
            <span>
              Page {tasksData.page} of {totalPages} ({tasksData.total} total)
            </span>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="secondary"
                disabled={tasksData.page <= 1}
                onClick={() => loadTasks(tasksData.page - 1, tasksFilter, batchFilter, recordSearchApplied)}
              >
                Previous
              </Button>
              <Button
                size="sm"
                variant="secondary"
                disabled={tasksData.page >= totalPages}
                onClick={() => loadTasks(tasksData.page + 1, tasksFilter, batchFilter, recordSearchApplied)}
              >
                Next
              </Button>
            </div>
          </div>
        </Card>
      )}

      {activeTab === 'annotate' && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <Card
            title={
              selectedTask
                ? `Annotate ${selectedTask.record_id}`
                : 'Select a task from My Tasks'
            }
            subtitle={
              selectedTask
                ? `Group: ${selectedTask.group_key} · Language: ${selectedTask.language_tag}`
                : 'Open any pending task to submit an independent classification.'
            }
          >
            {!selectedTask ? (
              <Button variant="secondary" onClick={() => setActiveTab('tasks')}>
                Go to My Tasks
              </Button>
            ) : (
              <div className="space-y-4">
                <div className="rounded-md border border-ss-border bg-ss-chrome/70 p-4">
                  <p className="ss-label-mono mb-1.5">Sanitized Message (do NOT visit URLs)</p>
                  <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-100">
                    {selectedTask.sanitized_message}
                  </p>
                </div>

                {profile?.role === 'adjudicator' && selectedTask.adjudication_context && (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {['slot_a', 'slot_b'].map((slotKey) => {
                      const d = selectedTask.adjudication_context[slotKey]
                      return (
                        <div key={slotKey} className="rounded border border-amber-400/30 bg-amber-400/5 p-3 text-xs">
                          <p className="font-mono font-semibold uppercase text-amber-200">
                            Anonymous {slotKey.replace('_', ' ')}
                          </p>
                          {d ? (
                            <div className="mt-1 space-y-1 text-slate-200">
                              <p>Category: {getAnnotationCategoryLabel(d.primary_category)}</p>
                              <p>Confidence: {d.confidence ?? '—'} / 5</p>
                              <p className="break-words text-slate-300">Evidence: {d.evidence_reason}</p>
                            </div>
                          ) : (
                            <p className="mt-1 text-ss-muted">No submission</p>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )}

                {selectedTask.my_submission && profile?.role !== 'adjudicator' && (
                  <div className="rounded border border-emerald-400/30 bg-emerald-400/8 px-3 py-2 text-xs text-emerald-200">
                    Submitted ({selectedTask.my_submission.action}) — duplicate edits are disabled to preserve audit integrity.
                  </div>
                )}

                <div className="space-y-3">
                  <label className="flex items-center gap-2 text-xs text-slate-200">
                    <input
                      type="checkbox"
                      checked={form.isUncertain}
                      disabled={Boolean(selectedTask.my_submission) && profile?.role !== 'adjudicator'}
                      onChange={(e) =>
                        setForm((prev) => ({
                          ...prev,
                          isUncertain: e.target.checked,
                          primaryCategory: e.target.checked ? UNCERTAIN_CATEGORY : '',
                        }))
                      }
                    />
                    Flag as <span className="font-mono">UNCERTAIN</span> (review-only, never trained)
                  </label>

                  <div>
                    <label className="ss-label-mono block">Primary Category (Taxonomy v2)</label>
                    <select
                      className="mt-1 w-full rounded-md border border-ss-border bg-ss-chrome px-3 py-2 text-sm text-ss-text"
                      value={form.isUncertain ? UNCERTAIN_CATEGORY : form.primaryCategory}
                      disabled={
                        form.isUncertain ||
                        (Boolean(selectedTask.my_submission) && profile?.role !== 'adjudicator')
                      }
                      onChange={(e) => {
                        setForm((prev) => ({ ...prev, primaryCategory: e.target.value }))
                        setFormErrors((prev) => ({ ...prev, primaryCategory: '' }))
                      }}
                    >
                      <option value="">Select category…</option>
                      {TAXONOMY_V2_TRAINING_CATEGORIES.map((cat) => (
                        <option key={cat} value={cat}>
                          {getAnnotationCategoryLabel(cat)} ({cat})
                        </option>
                      ))}
                      <option value={UNCERTAIN_CATEGORY}>Uncertain (Review Only)</option>
                    </select>
                    {formErrors.primaryCategory && (
                      <p className="mt-1 text-xs text-rose-300">{formErrors.primaryCategory}</p>
                    )}
                  </div>

                  <div>
                    <label className="ss-label-mono block">Confidence (1–5)</label>
                    <div className="mt-1 flex gap-2">
                      {CONFIDENCE_SCALE.map((val) => (
                        <button
                          key={val}
                          type="button"
                          disabled={Boolean(selectedTask.my_submission) && profile?.role !== 'adjudicator'}
                          onClick={() => setForm((prev) => ({ ...prev, confidence: val }))}
                          className={`h-9 w-9 rounded border font-mono text-sm ${
                            Number(form.confidence) === val
                              ? 'border-ss-blue-border bg-ss-blue-soft text-ss-blue-light'
                              : 'border-ss-border bg-ss-chrome text-slate-300'
                          }`}
                        >
                          {val}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="ss-label-mono block">Evidence / Reason (required)</label>
                    <textarea
                      rows={3}
                      className="mt-1 w-full rounded-md border border-ss-border bg-ss-chrome px-3 py-2 text-sm text-ss-text"
                      value={form.evidenceReason}
                      disabled={Boolean(selectedTask.my_submission) && profile?.role !== 'adjudicator'}
                      onChange={(e) => {
                        setForm((prev) => ({ ...prev, evidenceReason: e.target.value }))
                        setFormErrors((prev) => ({ ...prev, evidenceReason: '' }))
                      }}
                    />
                    {formErrors.evidenceReason && (
                      <p className="mt-1 text-xs text-rose-300">{formErrors.evidenceReason}</p>
                    )}
                  </div>

                  {profile?.role !== 'adjudicator' && (
                    <div>
                      <label className="ss-label-mono block">Optional Notes</label>
                      <input
                        type="text"
                        className="mt-1 w-full rounded-md border border-ss-border bg-ss-chrome px-3 py-2 text-sm text-ss-text"
                        value={form.notes}
                        disabled={Boolean(selectedTask.my_submission)}
                        onChange={(e) => setForm((prev) => ({ ...prev, notes: e.target.value }))}
                      />
                    </div>
                  )}

                  {!(selectedTask.my_submission && profile?.role !== 'adjudicator') && (
                    <div className="flex flex-wrap gap-2 pt-2">
                      <Button disabled={submitting} onClick={() => handleSubmit('submit')}>
                        {profile?.role === 'adjudicator' ? 'Save Adjudication' : 'Submit Annotation'}
                      </Button>
                      {profile?.role !== 'adjudicator' && (
                        <Button
                          variant="secondary"
                          disabled={submitting}
                          onClick={() => handleSubmit('skip')}
                        >
                          Skip
                        </Button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            )}
          </Card>

          <Card title="Taxonomy v2 Complete Guidelines" subtitle="Authoritative source guidance from scam_category_taxonomy_v2.json.">
            <div className="max-h-[680px] space-y-4 overflow-y-auto pr-1 text-xs">
              {categories.map((cat) => (
                <div key={cat.id} className="rounded border border-ss-border bg-ss-chrome/50 p-3 space-y-2">
                  <p className="font-semibold text-ss-text">
                    {getAnnotationCategoryLabel(cat.id)}{' '}
                    <span className="font-mono text-[10px] text-ss-muted">({cat.id})</span>
                  </p>
                  <div>
                    <p className="ss-label-mono text-[10px] text-ss-muted">Definition</p>
                    <p className="mt-0.5 leading-relaxed text-slate-300">{cat.definition}</p>
                  </div>
                  {Array.isArray(cat.inclusion_criteria) && cat.inclusion_criteria.length > 0 && (
                    <div>
                      <p className="ss-label-mono text-[10px] text-emerald-300">Inclusion Criteria</p>
                      <ul className="mt-0.5 list-disc space-y-0.5 pl-4 text-slate-300">
                        {cat.inclusion_criteria.map((item, idx) => (
                          <li key={idx}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {Array.isArray(cat.exclusion_criteria) && cat.exclusion_criteria.length > 0 && (
                    <div>
                      <p className="ss-label-mono text-[10px] text-rose-300">Exclusion Criteria</p>
                      <ul className="mt-0.5 list-disc space-y-0.5 pl-4 text-slate-300">
                        {cat.exclusion_criteria.map((item, idx) => (
                          <li key={idx}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {cat.distinction_from_similar_categories && (
                    <div>
                      <p className="ss-label-mono text-[10px] text-ss-blue-light">
                        Distinction from Similar Categories
                      </p>
                      <p className="mt-0.5 text-[11px] leading-relaxed text-ss-blue-light">
                        {cat.distinction_from_similar_categories}
                      </p>
                    </div>
                  )}
                </div>
              ))}

              {boundaryRules.length > 0 && (
                <div className="rounded border border-amber-400/30 bg-amber-400/5 p-3 space-y-2">
                  <p className="font-semibold text-amber-200">Category Boundary Rules</p>
                  {boundaryRules.map((br, idx) => (
                    <div key={idx} className="space-y-0.5 border-t border-amber-400/20 pt-2 first:border-t-0 first:pt-0">
                      <p className="font-mono text-[11px] text-amber-300">
                        {Array.isArray(br.pair) ? br.pair.join(' vs ') : 'Rule'}
                      </p>
                      <p className="leading-relaxed text-slate-300">{br.rule}</p>
                    </div>
                  ))}
                </div>
              )}

              {multiIntentPolicy && multiIntentPolicy.description && (
                <div className="rounded border border-ss-blue-border/50 bg-ss-blue-soft/20 p-3 space-y-2">
                  <p className="font-semibold text-ss-blue-light">Multi-Intent Policy</p>
                  <p className="leading-relaxed text-slate-300">{multiIntentPolicy.description}</p>
                  {Array.isArray(multiIntentPolicy.primary_precedence_order) &&
                    multiIntentPolicy.primary_precedence_order.length > 0 && (
                      <div>
                        <p className="ss-label-mono text-[10px] text-ss-muted">
                          Primary Precedence Order
                        </p>
                        <ol className="mt-0.5 list-decimal space-y-0.5 pl-4 font-mono text-[11px] text-slate-200">
                          {multiIntentPolicy.primary_precedence_order.map((clsId) => (
                            <li key={clsId}>{clsId}</li>
                          ))}
                        </ol>
                      </div>
                    )}
                  {multiIntentPolicy.evidence_rule && (
                    <p className="text-[11px] text-slate-300">
                      <span className="font-semibold text-slate-100">Evidence rule: </span>
                      {multiIntentPolicy.evidence_rule}
                    </p>
                  )}
                  {multiIntentPolicy.unresolved_rule && (
                    <p className="text-[11px] text-slate-300">
                      <span className="font-semibold text-slate-100">Unresolved rule: </span>
                      {multiIntentPolicy.unresolved_rule}
                    </p>
                  )}
                  {Array.isArray(multiIntentPolicy.canonical_worked_examples) &&
                    multiIntentPolicy.canonical_worked_examples.length > 0 && (
                      <div className="space-y-1 pt-1">
                        <p className="ss-label-mono text-[10px] text-ss-muted">Worked Examples</p>
                        {multiIntentPolicy.canonical_worked_examples.map((ex, idx) => (
                          <div key={idx} className="rounded border border-ss-border/60 bg-ss-chrome/40 p-2 text-[11px]">
                            <p className="font-medium text-slate-200">{ex.scenario}</p>
                            <p className="font-mono text-ss-blue-light">
                              Primary: {ex.primary_category} · Secondary: {ex.secondary_category}
                            </p>
                            <p className="text-slate-400">{ex.rationale}</p>
                          </div>
                        ))}
                      </div>
                    )}
                </div>
              )}
            </div>
          </Card>
        </div>
      )}

      {activeTab === 'quality' && quality && (
        <div className="space-y-5">
          {quality.agreement_metrics_hidden ? (
            <Card title="Quality Monitor (Reviewer View)">
              <div className="space-y-3 text-xs text-slate-300">
                <div className="grid gap-4 sm:grid-cols-3">
                  <StatTile
                    label="Independently Dual-Reviewed"
                    value={quality.independently_reviewed_count}
                  />
                  <StatTile
                    label={`Pilot Target (${quality.pilot_target})`}
                    value={quality.pilot_target_met ? 'Met' : 'Pending'}
                    accent={quality.pilot_target_met ? 'text-emerald-300' : 'text-amber-300'}
                  />
                  <StatTile
                    label={`Release Target (${quality.release_target})`}
                    value={quality.release_target_met ? 'Met' : 'Pending'}
                    accent={quality.release_target_met ? 'text-emerald-300' : 'text-amber-300'}
                  />
                </div>
                <div className="flex items-start gap-2 rounded border border-ss-blue-border/50 bg-ss-blue-soft/30 px-3 py-2 text-xs text-slate-300">
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
                  <span>
                    {kappaDisplay.note} Global agreement counts, disagreements, agreement percentage,
                    combined class counts, and Cohen&apos;s kappa are visible only to the authorized
                    Adjudicator.
                  </span>
                </div>
              </div>
            </Card>
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <StatTile label="Independently Dual-Reviewed" value={quality.independently_reviewed_count} />
                <StatTile label="Matching Labels" value={quality.matching_labels_count} accent="text-emerald-300" />
                <StatTile label="Disagreements" value={quality.disagreements_count} accent="text-rose-300" />
                <StatTile
                  label="Agreement %"
                  value={quality.agreement_percentage !== null ? `${quality.agreement_percentage}%` : 'N/A'}
                />
              </div>

              <Card title="Cohen's Kappa & Release Gates">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <p className="font-mono text-2xl font-bold text-ss-text">{kappaDisplay.text}</p>
                    <p className="mt-1 text-xs text-ss-muted">{kappaDisplay.note}</p>
                  </div>
                  <div className="space-y-1 text-xs text-slate-300">
                    <p>
                      Pilot gate ({quality.pilot_target} overlap):{' '}
                      <Badge variant={quality.pilot_target_met ? 'low' : 'neutral'}>
                        {quality.pilot_target_met ? 'Met' : 'Pending'}
                      </Badge>
                    </p>
                    <p>
                      Release gate ({quality.release_target} overlap, κ ≥ {quality.target_kappa}):{' '}
                      <Badge variant={quality.meets_release_agreement ? 'low' : 'neutral'}>
                        {quality.meets_release_agreement ? 'Met' : 'Not Met'}
                      </Badge>
                    </p>
                  </div>
                </div>
                <div className="mt-4 flex items-start gap-2 rounded border border-ss-blue-border/50 bg-ss-blue-soft/30 px-3 py-2 text-xs text-slate-300">
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
                  <span>
                    Cohen&apos;s kappa is intentionally suppressed below {quality.pilot_target} overlapping
                    independent annotations so premature numbers are never misrepresented.
                  </span>
                </div>
              </Card>

              <Card title="Per-Class Annotation Counts (10 Training Classes)">
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {TAXONOMY_V2_TRAINING_CATEGORIES.map((cat) => (
                    <div
                      key={cat}
                      className="flex items-center justify-between rounded border border-ss-border bg-ss-chrome/50 px-3 py-2 text-xs"
                    >
                      <span className="truncate pr-2 text-slate-200">{getAnnotationCategoryLabel(cat)}</span>
                      <span className="font-mono font-semibold text-ss-text">
                        {quality.per_class_counts?.[cat] ?? 0}
                      </span>
                    </div>
                  ))}
                </div>
              </Card>

              {isAdjudicator && (
                <Card title="Fail-Closed Training Dataset Export">
                  <Button variant="secondary" onClick={handleExport}>
                    <Download className="mr-1.5 h-4 w-4" aria-hidden="true" />
                    Export Approved Dataset
                  </Button>
                  {exportMessage.text && (
                    <p
                      className={`mt-3 text-xs ${
                        exportMessage.type === 'success' ? 'text-emerald-300' : 'text-amber-300'
                      }`}
                    >
                      {exportMessage.text}
                    </p>
                  )}
                </Card>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
