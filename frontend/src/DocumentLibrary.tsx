import { useEffect, useRef, useState } from 'react'
import { FileText, Plus, Download, X, RefreshCw } from 'lucide-react'

type ManagedDocument = { id: string; name: string; page_count: number; chunk_count: number; size_bytes: number }
const MAX_PDF_BYTES = 20 * 1024 * 1024

export default function DocumentLibrary({ french, online, disabled, onBusy }: {
  french: boolean; online: boolean; disabled: boolean; onBusy: (busy: boolean) => void
}) {
  const [documents, setDocuments] = useState<ManagedDocument[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [stage, setStage] = useState<'upload' | 'index' | 'delete' | 'refresh' | null>(null)
  const [progress, setProgress] = useState(0)
  const [dragging, setDragging] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const lock = useRef(false)
  const revision = useRef(0)
  const t = (fr: string, en: string) => french ? fr : en
  const blocked = !online || disabled || busy

  useEffect(() => {
    if (!online) return
    const controller = new AbortController()
    const version = revision.current
    void fetch('/api/documents', { cache: 'no-store', signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error()
        const data = await response.json() as { documents: ManagedDocument[] }
        if (!controller.signal.aborted && version === revision.current) { setDocuments(data.documents); setError('') }
      }).catch(() => { if (!controller.signal.aborted && version === revision.current) setError('list') })
    return () => controller.abort()
  }, [online])

  function begin(nextStage: 'upload' | 'delete' | 'refresh') {
    if (blocked || lock.current) return false
    lock.current = true
    revision.current += 1
    setBusy(true); onBusy(true); setError(''); setStage(nextStage); setProgress(0)
    return true
  }
  function end() { lock.current = false; setBusy(false); onBusy(false); setStage(null) }

  function upload(file: File) {
    if (blocked || lock.current) return
    if (!file.name.toLowerCase().endsWith('.pdf') || !file.size || file.size > MAX_PDF_BYTES) {
      setError('type'); return
    }
    if (!begin('upload')) return
    const body = new FormData()
    body.append('file', file)
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/documents')
    xhr.timeout = 300000
    xhr.upload.onprogress = event => { if (event.lengthComputable) setProgress(Math.round(100 * event.loaded / event.total)) }
    xhr.upload.onload = () => setStage('index')
    xhr.onload = () => {
      try {
        if (xhr.status === 201) {
          const added = JSON.parse(xhr.responseText) as ManagedDocument
          setDocuments(previous => [added, ...previous.filter(doc => doc.id !== added.id)])
        } else if (xhr.status === 409) setError('duplicate')
        else if ([400, 413, 415].includes(xhr.status)) setError('invalid')
        else setError('failed')
      } catch { setError('failed') }
      finally { end() }
    }
    xhr.onerror = xhr.ontimeout = xhr.onabort = () => { setError('failed'); end() }
    xhr.send(body)
  }

  async function refresh() {
    if (!begin('refresh')) return
    try {
      const response = await fetch('/api/documents', { cache: 'no-store' })
      if (!response.ok) throw new Error()
      const data = await response.json() as { documents: ManagedDocument[] }
      setDocuments(data.documents)
    } catch { setError('list') } finally { end() }
  }

  async function remove(doc: ManagedDocument) {
    if (blocked || lock.current || !window.confirm(t(`Supprimer ${doc.name} et son index ? Les anciennes conversations restent intactes.`, `Delete ${doc.name} and its index? Previous conversations will remain.`))) return
    if (!begin('delete')) return
    try {
      const response = await fetch('/api/documents/' + encodeURIComponent(doc.id), { method: 'DELETE' })
      if (!response.ok) throw new Error()
      setDocuments(previous => previous.filter(item => item.id !== doc.id))
    } catch { setError('failed') } finally { end() }
  }

  const errors: Record<string, string> = {
    list: t('Bibliothèque indisponible.', 'Library unavailable.'),
    type: t('Choisis un PDF de 20 Mio maximum.', 'Choose a PDF up to 20 MiB.'),
    duplicate: t('Ce PDF est déjà indexé.', 'This PDF is already indexed.'),
    invalid: t('PDF invalide, chiffré, sans texte ou limite atteinte.', 'Invalid, encrypted, textless PDF or library limit reached.'),
    failed: t('Opération non confirmée. Actualise la liste avant de réessayer.', 'Operation not confirmed. Refresh the list before retrying.'),
  }

  return <section className="sidebar-section document-section" aria-label={t('Documents', 'Documents')}>
    <div className="document-heading"><h2>DOCUMENTS ({documents.length})</h2><button type="button" disabled={blocked} onClick={() => void refresh()} title={t('Actualiser les documents', 'Refresh documents')} aria-label={t('Actualiser les documents', 'Refresh documents')}><RefreshCw size={13}/></button></div>
    <input ref={fileRef} type="file" accept=".pdf,application/pdf" hidden onChange={event => { const file = event.target.files?.[0]; event.target.value = ''; if (file) upload(file) }}/>
    <button type="button" className={'document-drop ' + (dragging ? 'dragging' : '')} disabled={blocked}
      onClick={() => fileRef.current?.click()} onDragOver={event => { event.preventDefault(); if (!blocked) setDragging(true) }}
      onDragLeave={() => setDragging(false)} onDrop={event => { event.preventDefault(); setDragging(false); const file = event.dataTransfer.files[0]; if (file) upload(file) }}>
      <Plus size={16}/><span>{t('Importer un PDF', 'Import a PDF')}<small>{t('Glisser-déposer · 20 Mio max.', 'Drag and drop · 20 MiB max.')}</small></span>
    </button>
    {stage && <div className="document-progress" role="status">{stage === 'upload' ? t(`Importation : ${progress} %`, `Uploading: ${progress}%`) : stage === 'index' ? t('Indexation locale en cours…', 'Indexing locally…') : stage === 'delete' ? t('Suppression…', 'Deleting…') : t('Actualisation…', 'Refreshing…')}<progress aria-label={t('Progression', 'Progress')} max={100} value={stage === 'upload' ? progress : undefined}/></div>}
    {error && <p className="history-error" role="alert">{errors[error]}</p>}
    <div className="document-list">{documents.map(doc => <div className="document-row" key={doc.id}>
      <FileText size={17}/><div className="document-name"><span title={doc.name}>{doc.name}</span><small>{doc.page_count} p. · {doc.chunk_count} {t('passages', 'chunks')}</small></div>
      <a className="document-download" href={'/api/documents/' + encodeURIComponent(doc.id) + '/file'} download title={t('Télécharger', 'Download')} aria-label={t('Télécharger ', 'Download ') + doc.name}><Download size={14}/></a>
      <button type="button" disabled={blocked} onClick={() => void remove(doc)} aria-label={t('Supprimer ', 'Delete ') + doc.name} title={t('Supprimer', 'Delete')}><X size={14}/></button>
    </div>)}</div>
    <p className="document-note">{t('Bibliothèque partagée entre les conversations. Les passages utiles peuvent être envoyés à Gemini. PDF texte uniquement.', 'Library shared across conversations. Relevant passages may be sent to Gemini. Text PDFs only.')}</p>
  </section>
}
