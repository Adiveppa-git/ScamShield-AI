import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  HelpCircle,
  Upload,
  X,
} from 'lucide-react'
import { useRef, useState } from 'react'
import Badge from '../common/Badge'
import {
  EMAIL_HEADER_LIMITS,
  parseAndValidateHeaderFileContent,
  validateHeaderFileMeta,
  validateRawHeaders,
} from '../../utils/emailHeaderUtils'

export default function EmailHeaderInput({
  value = '',
  onChange,
  error = '',
  onErrorChange,
  disabled = false,
  resetToken = 0,
}) {
  const fileInputRef = useRef(null)
  const [isOpen, setIsOpen] = useState(false)
  const [showHelp, setShowHelp] = useState(false)
  const [fileMeta, setFileMeta] = useState(null) // { name, status, hasBodySeparator }
  const [lastReset, setLastReset] = useState(resetToken)

  // Synchronize internal file metadata when parent clears the form
  // (The file <input> resets cleanly via key={resetToken} without touching refs in render.)
  if (resetToken !== lastReset) {
    setLastReset(resetToken)
    setFileMeta(null)
  }

  const handleTextareaChange = (event) => {
    const nextValue = event.target.value
    onChange(nextValue)
    if (fileMeta) {
      setFileMeta((prev) => (prev ? { ...prev, status: 'edited' } : null))
    }
    if (!nextValue) {
      onErrorChange('')
      return
    }
    const validationError = validateRawHeaders(nextValue, { allowEmpty: true })
    onErrorChange(validationError)
  }

  const handleFileChange = async (event) => {
    const file = event.target.files?.[0]
    if (!file) return

    const metaError = validateHeaderFileMeta(file)
    if (metaError) {
      onErrorChange(metaError)
      setFileMeta({ name: file.name, status: 'error', hasBodySeparator: false })
      event.target.value = ''
      return
    }

    try {
      const buffer = await file.arrayBuffer()
      const parsed = parseAndValidateHeaderFileContent(file.name, buffer)
      if (!parsed.ok) {
        onErrorChange(parsed.error)
        setFileMeta({ name: file.name, status: 'error', hasBodySeparator: false })
        event.target.value = ''
        return
      }

      onChange(parsed.headers)
      onErrorChange('')
      setFileMeta({
        name: file.name,
        status: 'extracted',
        hasBodySeparator: parsed.hasBodySeparator,
      })
      setIsOpen(true)
    } catch {
      onErrorChange('Unable to read the selected file. Please verify it is a valid text file.')
      setFileMeta({ name: file.name, status: 'error', hasBodySeparator: false })
      event.target.value = ''
    }
  }

  const handleClearHeaders = () => {
    onChange('')
    onErrorChange('')
    setFileMeta(null)
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }

  const hasHeaders = value.trim().length > 0

  return (
    <div className="rounded-md border border-navy-700 bg-navy-900/40">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
        aria-controls="email-header-panel"
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-navy-800/40 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-ss-blue/40"
      >
        <div className="flex flex-wrap items-center gap-2">
          <FileText className="h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
          <span className="text-sm font-medium text-slate-200">
            Raw Email Headers
          </span>
          <Badge variant={hasHeaders ? 'success' : 'neutral'}>
            {hasHeaders ? 'Provided' : 'Optional'}
          </Badge>
        </div>
        {isOpen ? (
          <ChevronUp className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
        ) : (
          <ChevronDown className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
        )}
      </button>

      {isOpen && (
        <div id="email-header-panel" className="space-y-3.5 border-t border-navy-700 px-4 py-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs leading-relaxed text-slate-400">
              Paste raw email headers or upload a <code className="text-slate-300">.eml</code> /{' '}
              <code className="text-slate-300">.txt</code> file. Only the header section is
              extracted locally and previewed as plain text.
            </p>
            <button
              type="button"
              onClick={() => setShowHelp((prev) => !prev)}
              aria-expanded={showHelp}
              className="inline-flex items-center gap-1 text-xs font-medium text-ss-blue-light hover:text-ss-blue focus:outline-none focus:underline"
            >
              <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
              <span>How to copy headers</span>
            </button>
          </div>

          {showHelp && (
            <div className="rounded-md border border-navy-700/80 bg-navy-950/70 p-3 text-xs leading-relaxed text-slate-300">
              <ul className="list-disc space-y-1 pl-4">
                <li>
                  <strong className="text-slate-100">Gmail:</strong> Open the email →{' '}
                  <em>More (⋮)</em> → <em>Show original</em> → <em>Copy to clipboard</em> (or
                  download original as <code>.eml</code>).
                </li>
                <li>
                  <strong className="text-slate-100">Outlook:</strong> Open the email →{' '}
                  <em>More actions (…)</em> → <em>View</em> → <em>View message details</em>.
                </li>
                <li>
                  <strong className="text-slate-100">Thunderbird:</strong> Open the email →{' '}
                  <em>More</em> → <em>View Source</em> → copy the top block before the first blank
                  line.
                </li>
              </ul>
            </div>
          )}

          {/* File Upload Control */}
          <div className="flex flex-wrap items-center gap-2.5">
            <input
              key={resetToken}
              ref={fileInputRef}
              id="email-header-file"
              type="file"
              accept=".eml,.txt"
              onChange={handleFileChange}
              disabled={disabled}
              className="sr-only"
              aria-label="Upload .eml or .txt email header file"
            />
            <button
              type="button"
              disabled={disabled}
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-md border border-navy-600 bg-navy-800 px-3 py-1.5 text-xs font-medium text-slate-100 transition-colors hover:border-ss-blue/60 hover:bg-navy-700 focus:outline-none focus:ring-2 focus:ring-ss-blue/40 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Upload className="h-3.5 w-3.5 text-ss-blue-light" aria-hidden="true" />
              <span>{fileMeta?.name ? 'Replace .eml / .txt' : 'Upload .eml / .txt'}</span>
            </button>

            <span className="font-mono text-[11px] text-slate-400">
              Max {Math.round(EMAIL_HEADER_LIMITS.MAX_FILE_BYTES / 1024)} KB file ·{' '}
              {EMAIL_HEADER_LIMITS.MAX_CHARS.toLocaleString()} chars
            </span>

            {(hasHeaders || fileMeta || error) && (
              <button
                type="button"
                disabled={disabled}
                onClick={handleClearHeaders}
                className="ml-auto inline-flex items-center gap-1 rounded-md border border-navy-700 bg-navy-900 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition-colors hover:border-rose-500/40 hover:text-rose-200 focus:outline-none focus:ring-2 focus:ring-rose-500/30 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{fileMeta?.name ? 'Remove & Clear' : 'Clear Headers'}</span>
              </button>
            )}
          </div>

          {/* Selected File Extraction Status */}
          {fileMeta && fileMeta.status !== 'error' && (
            <div className="flex items-start gap-2 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
              <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" aria-hidden="true" />
              <span>
                {fileMeta.status === 'edited' ? (
                  <>
                    Loaded from <strong className="break-all font-mono">{fileMeta.name}</strong>{' '}
                    (edited manually below).
                  </>
                ) : (
                  <>
                    Extracted {fileMeta.hasBodySeparator ? 'header section (body excluded)' : 'header text'} from{' '}
                    <strong className="break-all font-mono">{fileMeta.name}</strong>. Review before
                    submitting.
                  </>
                )}
              </span>
            </div>
          )}

          {/* Validation Error Alert */}
          {error && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200"
            >
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          {/* Plain-Text Header Preview / Manual Input */}
          <div className="space-y-1.5">
            <div className="flex items-baseline justify-between gap-2">
              <label
                htmlFor="raw-email-headers"
                className="block text-xs font-medium text-slate-300"
              >
                Header Text / Extracted Preview
              </label>
              <span
                className={`font-mono text-[11px] tabular-nums ${
                  value.length > EMAIL_HEADER_LIMITS.MAX_CHARS
                    ? 'text-rose-300'
                    : 'text-slate-400'
                }`}
              >
                {value.length.toLocaleString()}/{EMAIL_HEADER_LIMITS.MAX_CHARS.toLocaleString()}{' '}
                chars
              </span>
            </div>
            <textarea
              id="raw-email-headers"
              name="raw_headers"
              rows={6}
              maxLength={EMAIL_HEADER_LIMITS.MAX_CHARS}
              placeholder={'From: Sender <sender@example.com>\nReturn-Path: <bounce@example.com>\nReceived: from mail.example.com ...'}
              value={value}
              onChange={handleTextareaChange}
              disabled={disabled}
              spellCheck={false}
              className={`ss-input resize-y font-mono text-xs leading-relaxed ${
                error ? 'border-rose-500/70 focus:border-rose-400 focus:ring-rose-500/25' : ''
              }`}
            />
            <p className="text-[11px] leading-relaxed text-slate-400">
              Headers are optional and not stored in MongoDB. Task 11.1 validates and accepts header
              input only — SPF, DKIM, DMARC, and spoofing analysis are not yet active, and the
              current ML prediction uses subject and body only.
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
