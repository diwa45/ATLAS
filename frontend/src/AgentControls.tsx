import { useEffect, useRef, useState } from 'react'
import { Shield, RefreshCw } from 'lucide-react'

type Category = 'preference' | 'project' | 'general'
type Memory = { key: string; value: string; category: Category }
type Action = { id: string; tool: string; arguments: Record<string, string | number> }
type Settings = { suggest_memory: boolean; recall_context: boolean }
type ControlState = {
  settings: Settings; memories: Memory[]; pending: Action[];
  permissions: { name: string; mode: 'blocked' | 'confirm' | 'allow' }[];
  activity: { time: string; action: string; status: string }[];
}

async function request<T>(path = '', method = 'GET', body?: object): Promise<T> {
  const response = await fetch('/api/controls' + path, {
    method, cache: 'no-store',
    ...(body ? { headers: { 'Content-Type': 'application/json', 'X-ATLAS-Control': '1' }, body: JSON.stringify(body) } : {}),
  })
  if (!response.ok) throw new Error('Control request failed.')
  return await response.json() as T
}

export default function AgentControls({ french, online, disabled, refreshKey, onBusy }: {
  french: boolean; online: boolean; disabled: boolean; refreshKey: number; onBusy: (busy: boolean) => void
}) {
  const [data, setData] = useState<ControlState | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  const [notice, setNotice] = useState('')
  const [search, setSearch] = useState('')
  const [draft, setDraft] = useState<Memory>({ key: '', value: '', category: 'general' })
  const [editing, setEditing] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const locked = useRef(false)
  const revision = useRef(0)
  const t = (fr: string, en: string) => french ? fr : en
  const blocked = busy || disabled || !online

  useEffect(() => {
    if (!online || disabled) return
    let active = true
    const version = revision.current
    void request<ControlState>().then(value => {
      if (active && version === revision.current) { setData(value); setError(false) }
    }).catch(() => { if (active && version === revision.current) setError(true) })
    return () => { active = false }
  }, [online, disabled, refreshKey])

  async function mutate(path: string, method: string, body: object, after?: () => void) {
    if (blocked || locked.current) return
    locked.current = true; revision.current += 1
    setBusy(true); onBusy(true); setError(false); setNotice('')
    try {
      const result = await request<{ status?: string }>(path, method, body)
      if (result.status) setNotice(result.status)
      after?.()
    } catch { setError(true) }
    // Reconcile after an uncertain outcome; never automatically retry an action.
    try { setData(await request<ControlState>()) } catch { setError(true) }
    finally { locked.current = false; setBusy(false); onBusy(false) }
  }

  async function refresh() {
    if (blocked || locked.current) return
    locked.current = true; revision.current += 1
    setBusy(true); onBusy(true)
    try { setData(await request<ControlState>()); setError(false) }
    catch { setError(true) }
    finally { locked.current = false; setBusy(false); onBusy(false) }
  }

  const statusNames: Record<string, string> = {
    completed: t('Terminé', 'Completed'), rejected: t('Refusé', 'Rejected'), blocked: t('Bloqué', 'Blocked'),
    failed: t('Échec', 'Failed'), proposed: t('Proposé', 'Proposed'), enabled: t('Activé', 'Enabled'),
    disabled: t('Désactivé', 'Disabled'), updated: t('Mis à jour', 'Updated'), saved: t('Enregistré', 'Saved'), deleted: t('Supprimé', 'Deleted'),
  }
  const categories: Record<Category, string> = { preference: t('Préférence', 'Preference'), project: t('Projet', 'Project'), general: t('Général', 'General') }
  const pending = data?.pending ?? []
  function open() { dialog.current?.showModal(); void refresh() }
  function actionDecision(action: Action, approved: boolean) {
    if (approved && !window.confirm(t('Exécuter exactement cette action ?\n', 'Execute this exact action?\n') + action.tool + '\n' + JSON.stringify(action.arguments, null, 2))) return
    void mutate('/actions/' + encodeURIComponent(action.id), 'POST', { approved })
  }
  const visible = data?.memories.filter(item => (item.key + ' ' + item.value + ' ' + categories[item.category]).toLocaleLowerCase().includes(search.toLocaleLowerCase())) ?? []

  return <section className="control-section">
    <button className="side-action control-open" type="button" disabled={!online || disabled || busy} onClick={open}><Shield size={17}/>{t('Mémoire et permissions', 'Memory and permissions')}{pending.length > 0 && <strong className="control-count">{pending.length}</strong>}</button>
    {pending.length > 0 && <p className="control-pending">{t('Actions en attente de ta confirmation.', 'Actions awaiting your confirmation.')}</p>}
    <dialog ref={dialog} className="atlas-controls" onCancel={event => { if (busy) event.preventDefault() }}>
      <header className="control-header"><div><h2>{t('Contrôles ATLAS', 'ATLAS controls')}</h2><p>{t('Mémoire, permissions et activité locales', 'Local memory, permissions and activity')}</p></div><button type="button" disabled={blocked} onClick={() => void refresh()} aria-label={t('Actualiser', 'Refresh')}><RefreshCw size={17}/></button><button type="button" disabled={busy} onClick={() => dialog.current?.close()}>{t('Fermer', 'Close')}</button></header>
      <div className="control-content">
        {error && <p role="alert" className="control-error">{t('Opération non confirmée. Actualise avant de réessayer.', 'Operation not confirmed. Refresh before retrying.')}</p>}
        {notice && <p role="status">{statusNames[notice] ?? notice}</p>}
        <section><h3>{t('Actions à confirmer', 'Actions to approve')} ({pending.length})</h3>
          <p>{t('Aucune action proposée ne s’exécute sans ta confirmation. Les propositions expirent après 5 minutes.', 'Proposed actions never execute without your approval. Proposals expire after 5 minutes.')}</p>
          {!pending.length && <p>{t('Aucune action en attente.', 'No pending actions.')}</p>}
          {pending.map(action => <div className="control-item" key={action.id}><strong>{action.tool}</strong><pre>{JSON.stringify(action.arguments, null, 2)}</pre><div className="control-actions"><button type="button" disabled={blocked} onClick={() => actionDecision(action, false)}>{t('Refuser', 'Reject')}</button><button className="control-primary" type="button" disabled={blocked} onClick={() => actionDecision(action, true)}>{t('Approuver', 'Approve')}</button></div></div>)}
        </section>
        <section><h3>{t('Mémoire intelligente', 'Smart memory')}</h3><p>{t('Facultatif. Les souvenirs pertinents peuvent être transmis à Gemini. N’enregistre aucune donnée confidentielle.', 'Optional. Relevant memories may be sent to Gemini. Do not save confidential data.')}</p>
          {data && <><label className="control-toggle"><input type="checkbox" disabled={blocked} checked={data.settings.suggest_memory} onChange={event => void mutate('/settings', 'PATCH', { suggest_memory: event.target.checked })}/>{t('Proposer les préférences durables (confirmation obligatoire)', 'Suggest lasting preferences (approval required)')}</label>
          <label className="control-toggle"><input type="checkbox" disabled={blocked} checked={data.settings.recall_context} onChange={event => void mutate('/settings', 'PATCH', { recall_context: event.target.checked })}/>{t('Rappel contextuel de souvenirs pertinents', 'Recall relevant memories in context')}</label></>}
          <input className="control-input" placeholder={t('Rechercher un souvenir…', 'Search memories…')} aria-label={t('Rechercher un souvenir', 'Search memories')} value={search} onChange={event => setSearch(event.target.value)}/>
          <form className="control-form" onSubmit={event => { event.preventDefault(); if (draft.key.trim() && draft.value.trim() && window.confirm(t('Enregistrer ce souvenir ?', 'Save this memory?'))) void mutate('/memory', 'PUT', draft, () => { setDraft({ key: '', value: '', category: 'general' }); setEditing(false) }) }}>
            <label>{t('Clé', 'Key')}<input required maxLength={120} disabled={blocked || editing} value={draft.key} onChange={event => setDraft(previous => ({ ...previous, key: event.target.value }))}/></label>
            <label>{t('Valeur', 'Value')}<textarea required maxLength={500} disabled={blocked} rows={2} value={draft.value} onChange={event => setDraft(previous => ({ ...previous, value: event.target.value }))}/></label>
            <label>{t('Catégorie', 'Category')}<select disabled={blocked} value={draft.category} onChange={event => setDraft(previous => ({ ...previous, category: event.target.value as Category }))}>{Object.entries(categories).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
            <div className="control-actions"><button type="button" disabled={blocked} onClick={() => { setDraft({ key: '', value: '', category: 'general' }); setEditing(false) }}>{t('Effacer le formulaire', 'Clear form')}</button><button className="control-primary" type="submit" disabled={blocked}>{t('Enregistrer', 'Save')}</button></div>
          </form>
          <div className="control-memory-list">{visible.map(item => <div className="control-item" key={item.key}><small>{item.key} · {categories[item.category]}</small><p>{item.value}</p><div className="control-actions"><button type="button" disabled={blocked} onClick={() => { setDraft(item); setEditing(true) }}>{t('Modifier', 'Edit')}</button><button type="button" disabled={blocked} onClick={() => { if (window.confirm(t('Supprimer ce souvenir ? Les anciennes conversations restent intactes.', 'Delete this memory? Previous conversations remain.'))) void mutate('/memory/delete', 'POST', { key: item.key }) }}>{t('Supprimer', 'Delete')}</button></div></div>)}</div>
        </section>
        <section><h3>{t('Permissions des outils', 'Tool permissions')}</h3><p>{t('Les outils qui modifient des données exigent toujours une confirmation.', 'Tools that change data always require approval.')}</p>
          {data?.permissions.map(item => <label className="control-permission" key={item.name}><input type="checkbox" checked={item.mode !== 'blocked'} disabled={blocked} onChange={event => void mutate('/permissions/' + encodeURIComponent(item.name), 'PUT', { enabled: event.target.checked })}/><span>{item.name}</span><small>{item.mode === 'blocked' ? t('Bloqué', 'Blocked') : item.mode === 'confirm' ? t('Confirmation', 'Approval') : t('Autorisé', 'Allowed')}</small></label>)}
        </section>
        <section><h3>{t('Journal d’activité', 'Activity log')}</h3><p>{t('30 dernières entrées, sans arguments ni contenu privé.', 'Last 30 events, no arguments or private content.')}</p>
          {data?.activity.map((item, index) => <div className="control-activity" key={index}><small>{new Date(item.time).toLocaleString(french ? 'fr-CA' : 'en-US')}</small><span>{item.action}</span><span>{statusNames[item.status] ?? item.status}</span></div>)}
        </section>
      </div>
    </dialog>
  </section>
}
