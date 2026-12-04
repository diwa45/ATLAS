import { useState, useEffect, useRef, lazy, Suspense } from 'react'
import type { FormEvent, ChangeEvent } from 'react'
import {
  Brain, Cpu, Database, Shield, Send, Activity, Terminal, Zap, Radio,
  Mic, MicOff, Volume2, VolumeX, ImagePlus, X, Sun, Moon, Plus, ChevronDown
} from 'lucide-react'
import { useAtlasVoice } from './useAtlasVoice'
import { CopyButton } from './CopyButton'
import { safeExternalUrl } from './safeExternalUrl'
import DocumentLibrary from './DocumentLibrary'
import AgentControls from './AgentControls'
import { readChatStream } from './chatStream'
import type { ChatResult, Conversation, Source } from './chatStream'
import './App.css'

const MarkdownMessage = lazy(() => import('./MarkdownMessage'))

type Message = {
  role: 'user' | 'assistant'
  content: string
  imageName?: string | null
  sources?: Source[]
}

async function historyRequest<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api/conversations' + path, { cache: 'no-store', ...options })
  if (!response.ok) throw new Error('History request failed.')
  return await response.json() as T
}

const MAX_IMAGE_BYTES = 8 * 1024 * 1024
const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp']

function App() {
  const voice = useAtlasVoice()
  const [messages, setMessages] = useState<Message[]>([])
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [historySearch, setHistorySearch] = useState('')
  const [historyError, setHistoryError] = useState(false)
  const [requestError, setRequestError] = useState('')
  const [historyBusy, setHistoryBusy] = useState(false)
  const [documentBusy, setDocumentBusy] = useState(false)
  const [controlBusy, setControlBusy] = useState(false)
  const [planOnly, setPlanOnly] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    try { return localStorage.getItem('atlas-theme') === 'light' ? 'light' : 'dark' }
    catch { return 'dark' }
  })
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [streamText, setStreamText] = useState('')
  const [activeTool, setActiveTool] = useState('')
  const [ttft, setTtft] = useState<number | null>(null)
  const [canStop, setCanStop] = useState(false)
  const [online, setOnline] = useState(false)
  const [toolCount, setToolCount] = useState(0)
  const [responseTime, setResponseTime] = useState<number | null>(null)
  const [requestCount, setRequestCount] = useState(0)
  const [selectedImage, setSelectedImage] = useState<File | null>(null)
  const [imageError, setImageError] = useState('')
  const french = voice.language === 'fr-CA'
  const t = (fr: string, en: string) => french ? fr : en
  const bottomRef = useRef<HTMLDivElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const busyRef = useRef(false)
  const historyRevision = useRef(0)
  const streamController = useRef<AbortController | null>(null)

  useEffect(() => () => streamController.current?.abort(), [])

  useEffect(() => {
    async function checkHealth() {
      try {
        const response = await fetch('/api/health')
        if (!response.ok) throw new Error('Backend unavailable')
        const data = await response.json()
        setOnline(true)
        setToolCount(data.available_tools)
      } catch {
        setOnline(false)
      }
    }
    void checkHealth()
    const interval = window.setInterval(checkHealth, 10000)
    return () => window.clearInterval(interval)
  }, [])

  useEffect(() => {
    try { localStorage.setItem('atlas-theme', theme) } catch { /* Optional preference. */ }
  }, [theme])

  useEffect(() => {
    document.documentElement.lang = voice.language
  }, [voice.language])

  useEffect(() => {
    if (messages.length || loading) bottomRef.current?.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'end' })
  }, [messages, loading, streamText])

  useEffect(() => {
    if (!online) return
    const controller = new AbortController()
    const revision = historyRevision.current
    void historyRequest<{ conversations: Conversation[] }>('', { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted && revision === historyRevision.current) { setConversations(data.conversations); setHistoryError(false) } })
      .catch(() => { if (!controller.signal.aborted && revision === historyRevision.current) setHistoryError(true) })
    return () => controller.abort()
  }, [online])

  function updateConversation(conversation: Conversation) {
    historyRevision.current += 1
    setConversations(previous => [conversation, ...previous.filter(item => item.id !== conversation.id)]
      .sort((a, b) => b.updated_at.localeCompare(a.updated_at)))
  }

  function resetDraft() {
    voice.stopSpeaking()
    setInput('')
    setSelectedImage(null)
    setImageError('')
    setRequestError('')
    setStreamText('')
    setActiveTool('')
  }

  async function openConversation(id: string) {
    if (busyRef.current || documentBusy || controlBusy || voice.listening) return
    busyRef.current = true
    setHistoryBusy(true)
    try {
      const data = await historyRequest<Conversation & { messages: Message[] }>('/' + id)
      resetDraft()
      setActiveId(data.id)
      setMessages(data.messages)
      setSidebarOpen(false)
      setHistoryError(false)
    } catch { setHistoryError(true) }
    finally { busyRef.current = false; setHistoryBusy(false) }
  }

  async function renameConversation(conversation: Conversation) {
    if (busyRef.current || documentBusy || controlBusy || voice.listening) return
    const title = window.prompt(t('Nouveau titre (120 caractères maximum)', 'New title (120 characters maximum)'), conversation.title)?.trim()
    if (!title || title.length > 120 || title === conversation.title) return
    busyRef.current = true
    setHistoryBusy(true)
    try {
      const updated = await historyRequest<Conversation>('/' + conversation.id, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title })
      })
      updateConversation(updated)
      setHistoryError(false)
    } catch { setHistoryError(true) }
    finally { busyRef.current = false; setHistoryBusy(false) }
  }

  async function deleteConversation(conversation: Conversation) {
    if (busyRef.current || documentBusy || controlBusy || voice.listening) return
    if (!window.confirm(t('Supprimer définitivement cette conversation ? La mémoire et les notes seront conservées.', 'Permanently delete this conversation? Saved memory and notes will be kept.'))) return
    busyRef.current = true
    setHistoryBusy(true)
    try {
      await historyRequest('/' + conversation.id, { method: 'DELETE' })
      historyRevision.current += 1
      setConversations(previous => previous.filter(item => item.id !== conversation.id))
      if (activeId === conversation.id) { resetDraft(); setActiveId(null); setMessages([]) }
      setHistoryError(false)
    } catch { setHistoryError(true) }
    finally { busyRef.current = false; setHistoryBusy(false) }
  }

  async function refreshHistory() {
    if (busyRef.current || documentBusy || controlBusy || voice.listening) return
    busyRef.current = true
    setHistoryBusy(true)
    try {
      const data = await historyRequest<{ conversations: Conversation[] }>('')
      historyRevision.current += 1
      setConversations(data.conversations)
      setHistoryError(false)
    } catch { setHistoryError(true) }
    finally { busyRef.current = false; setHistoryBusy(false) }
  }

  function chooseImage(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setImageError('')
    if (!IMAGE_TYPES.includes(file.type)) {
      setImageError(t('Choisis une image PNG, JPEG ou WebP.', 'Choose a PNG, JPEG or WebP image.'))
      return
    }
    if (file.size > MAX_IMAGE_BYTES || file.size === 0) {
      setImageError(t('Choisis une image non vide de 8 Mo maximum.', 'Choose a non-empty image of 8 MB or less.'))
      return
    }
    setSelectedImage(file)
  }

  async function sendMessage(text: string, image: File | null = null) {
    const message = text.trim() || (image
      ? (voice.language === 'fr-CA' ? 'Décris cette image.' : 'Describe this image.')
      : '')
    if (!message || busyRef.current || documentBusy || controlBusy || !online || voice.listening) return
    busyRef.current = true
    setMessages(previous => [...previous, {
      role: 'user', content: message, imageName: image?.name
    }])
    setInput('')
    if (image) setSelectedImage(null)
    setImageError('')
    setRequestError('')
    setLoading(true)
    setStreamText('')
    setActiveTool('')
    setTtft(null)
    const controller = image ? null : new AbortController()
    streamController.current = controller
    setCanStop(!!controller)
    voice.stopSpeaking()

    try {
      let data: ChatResult
      if (image) {
        const form = new FormData()
        form.append('message', message)
        form.append('language', voice.language)
        form.append('save_history', 'true')
        if (activeId) form.append('conversation_id', activeId)
        form.append('image', image)
        const response = await fetch('/api/vision', { method: 'POST', body: form })
        const body = await response.json()
        if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Request failed.')
        data = body as ChatResult
      } else {
        const response = await fetch('/api/chat/stream', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          signal: controller?.signal,
          body: JSON.stringify({ message, language: voice.language, save_history: true, conversation_id: activeId, plan_only: planOnly })
        })
        data = await readChatStream(response, {
          delta: fragment => { setActiveTool(''); setStreamText(previous => previous + fragment) },
          reset: () => setStreamText(''),
          tool: setActiveTool,
          working: () => setActiveTool(''),
        })
      }
      // A done event confirms persistence. A stop just before done may race
      // with the SQLite commit; the error message advises reopening history.
      if (data.conversation) { setActiveId(data.conversation.id); updateConversation(data.conversation) }
      setMessages(previous => [...previous, { role: 'assistant', content: data.response, sources: data.sources ?? [] }])
      setResponseTime(data.response_time)
      setTtft(data.ttft ?? null)
      setStreamText('')
      setRequestCount(previous => previous + 1)
      if (typeof data.speech_text === 'string') voice.speak(data.speech_text)
    } catch (error) {
      // Partial output is not a completed exchange. Check history before retrying:
      // a disconnected request may have committed or executed a tool already.
      setMessages(previous => previous.slice(0, -1))
      setStreamText('')
      setHistoryError(true)
      setRequestError(controller?.signal.aborted
        ? t('Génération arrêtée. Vérifie l’historique avant de réessayer ; une action déjà exécutée reste effective.', 'Generation stopped. Check history before retrying; completed actions are not undone.')
        : t('Requête non confirmée. Vérifie l’historique avant de réessayer. ', 'Request not confirmed. Check history before retrying. ') + (error instanceof Error ? error.message : ''))
      if (image) setSelectedImage(image)
      setInput(message)
    } finally {
      streamController.current = null
      setCanStop(false)
      setActiveTool('')
      setLoading(false)
      busyRef.current = false
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    void sendMessage(input, selectedImage)
  }

  const coreState = !online ? t('Hors ligne', 'Offline') : loading ? (activeTool ? t('Outil en cours', 'Running tool') : streamText ? t('Génération en cours', 'Generating') : t('Analyse en cours', 'Processing')) : voice.listening ? t('Écoute active', 'Listening') : voice.speaking ? t('Lecture vocale', 'Speaking') : t('Disponible', 'Ready')
  const commands = [
    { icon: Terminal, label: t('Écrire du code', 'Write code'), prompt: t('Écris une fonction Python qui vérifie si un nombre est premier.', 'Write a Python function that checks whether a number is prime.') },
    { icon: Cpu, label: t('État du système', 'System status'), prompt: t('Quelle est mon utilisation CPU ?', 'What is my CPU usage?') },
    { icon: Database, label: t('Consulter mes notes', 'Review my notes'), prompt: t('Affiche mes notes enregistrées.', 'Show my saved notes.') },
    { icon: Activity, label: t('Faire un calcul', 'Calculate'), prompt: t('Calcule 147 * 28.', 'Calculate 147 * 28.') },
  ]
  const canSend = online && !loading && !historyBusy && !documentBusy && !controlBusy && !voice.listening
  const historyDisabled = loading || historyBusy || documentBusy || controlBusy || voice.listening || !online
  const filteredConversations = conversations.filter(item => item.title.toLocaleLowerCase().includes(historySearch.trim().toLocaleLowerCase()))
  const activeTitle = conversations.find(item => item.id === activeId)?.title

  function clearConversation() {
    if (busyRef.current || documentBusy || controlBusy || voice.listening) return
    resetDraft()
    setMessages([])
    setActiveId(null)
    setSidebarOpen(false)
  }

  return (
    <div className="atlas-app" data-theme={theme}>
      <aside className={'sidebar' + (sidebarOpen ? ' sidebar-open' : '')}>
        <div className="brand"><span className="brand-mark"><Brain size={23} /></span><div><h1>atlas<span>.</span></h1><small>PERSONAL AI WORKSPACE</small></div></div>
        <button type="button" className="new-chat" disabled={loading || historyBusy || documentBusy || controlBusy || voice.listening} onClick={clearConversation} title={t('Crée une conversation indépendante.', 'Starts a separate conversation.')}><Plus size={18} /> {t('Nouvelle conversation', 'New conversation')}</button>
        <button type="button" className="history-close" onClick={() => setSidebarOpen(false)} aria-label={t('Fermer l’historique', 'Close history')}><X size={18}/></button>
        <section className="sidebar-section history-section" aria-label={t('Historique', 'History')}>
          <h2>{t('CONVERSATIONS', 'CONVERSATIONS')}</h2>
          <input className="history-search" value={historySearch} onChange={event => setHistorySearch(event.target.value)} placeholder={t('Rechercher un titre…', 'Search titles…')} aria-label={t('Rechercher un titre', 'Search titles')} />
          {historyError && <div className="history-error" role="alert">{t('Historique indisponible.', 'History unavailable.')} <button type="button" disabled={historyDisabled} onClick={() => void refreshHistory()}>{t('Réessayer', 'Retry')}</button></div>}
          {!filteredConversations.length && !historyError && <p className="history-empty">{historySearch ? t('Aucun résultat.', 'No matches.') : t('Tes conversations apparaîtront ici.', 'Your conversations will appear here.')}</p>}
          <div className="history-list">{filteredConversations.map(conversation => <div key={conversation.id} className={'history-row' + (activeId === conversation.id ? ' selected' : '')}>
            <button type="button" className="history-title" disabled={historyDisabled} aria-current={activeId === conversation.id ? 'true' : undefined} title={conversation.title} onClick={() => void openConversation(conversation.id)}>{conversation.title}</button>
            <button type="button" className="history-action" disabled={historyDisabled} title={t('Renommer', 'Rename')} aria-label={t('Renommer ', 'Rename ') + conversation.title} onClick={() => void renameConversation(conversation)}>✎</button>
            <button type="button" className="history-action" disabled={historyDisabled} title={t('Supprimer', 'Delete')} aria-label={t('Supprimer ', 'Delete ') + conversation.title} onClick={() => void deleteConversation(conversation)}><X size={13}/></button>
          </div>)}</div>
        </section>
        <AgentControls french={french} online={online} disabled={loading || historyBusy || documentBusy || voice.listening} refreshKey={requestCount} onBusy={setControlBusy} />
        <DocumentLibrary french={french} online={online} disabled={loading || historyBusy || controlBusy || voice.listening} onBusy={setDocumentBusy} />
        <section className="sidebar-section">
          <h2>{t('RACCOURCIS', 'QUICK ACTIONS')}</h2>
          {commands.map(({ icon: Icon, label, prompt }) => <button key={label} type="button" className="side-action" disabled={!canSend || !!selectedImage} onClick={() => void sendMessage(prompt)}><Icon size={17} />{label}</button>)}
        </section>
        <section className="sidebar-section modules">
          <h2>{t('CAPACITÉS', 'CAPABILITIES')}</h2>
          <div className="module"><Brain size={17} /><div>Gemini<small>{t('Moteur de langage', 'Language model')}</small></div></div>
          <div className="module"><Database size={17} /><div>{t('Mémoire', 'Memory')}<small>SQLite · RAG</small></div></div>
          <div className="module"><ImagePlus size={17} /><div>Vision<small>{t('Analyse d’images', 'Image analysis')}</small></div></div>
          <div className="module"><Shield size={17} /><div>{t('Outils restreints', 'Restricted tools')}<small>{t('Exécution locale', 'Local execution')}</small></div></div>
        </section>
        <div className="sidebar-footer"><span className={'status-dot ' + (online ? 'online' : 'offline')} /> <span>{t('Espace local', 'Local workspace')}</span><small>V2 · DEV</small></div>
      </aside>
      <main className="workspace">
        <header className="topbar">
          <div><span className="eyebrow">WORKSPACE / ATLAS</span><h2>{activeTitle || t('Assistant', 'Assistant')} <span className="dev-label">V2</span></h2></div>
          <div className="top-actions">
            <span className="connection" role="status"><span className={'status-dot ' + (online ? 'online' : 'offline')} />{online ? t('En ligne', 'Online') : t('Hors ligne', 'Offline')}</span>
            <button type="button" className="icon-button theme-button" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} aria-label={theme === 'dark' ? t('Activer le thème clair', 'Use light theme') : t('Activer le thème sombre', 'Use dark theme')}>{theme === 'dark' ? <Sun size={19} /> : <Moon size={19} />}</button>
            <button type="button" className="icon-button mobile-new" onClick={() => setSidebarOpen(open => !open)} aria-expanded={sidebarOpen} aria-label={t('Ouvrir l’historique', 'Open history')}><Database size={19} /></button>
          </div>
        </header>
        <section className="chat-scroll" aria-label={t('Conversation', 'Conversation')}>
          <div className="chat-inner">
            {!messages.length && <div className="welcome">
              <div className="welcome-emblem"><Brain size={34} /></div>
              <span className="eyebrow">AUTONOMOUS TASK & LANGUAGE ASSISTANCE SYSTEM</span>
              <h2>{t('Comment puis-je t’aider ?', 'How can I help you?')}</h2>
              <p>{t('Pose une question, analyse un document, explore le web ou lance une commande.', 'Ask a question, analyze a document, explore the web or run a command.')}</p>
              <div className="starter-grid">{commands.map(({ icon: Icon, label, prompt }) => <button type="button" key={label} disabled={!canSend || !!selectedImage} onClick={() => void sendMessage(prompt)}><Icon size={19} /><span>{label}</span><small>{prompt}</small></button>)}</div>
            </div>}
            {messages.map((message, index) => <article key={index} className={'message ' + message.role}>
              <div className="message-avatar">{message.role === 'assistant' ? <Brain size={19} /> : <span>{t('T', 'Y')}</span>}</div>
              <div className="message-main">
                <div className="message-label">{message.role === 'assistant' ? 'ATLAS' : t('Toi', 'You')}</div>
                {message.imageName && <div className="image-message"><ImagePlus size={15} />{message.imageName}</div>}
                {message.role === 'assistant' ? <Suspense fallback={<p className="markdown-loading" role="status">{t('Mise en forme de la réponse…', 'Formatting the response…')}</p>}><MarkdownMessage content={message.content} french={french} /></Suspense> : <p className="user-content">{message.content}</p>}
                {!!message.sources?.length && <details className="response-sources"><summary><ChevronDown size={15} />{t('Sources et passages retrouvés', 'Sources and retrieved passages')} ({message.sources.length})</summary><ul>{message.sources.map(source => {
                  if (source.kind === 'document') return <li key={`${source.document_id || source.title}:${source.page ?? 'text'}`}><span>{source.title}{source.page != null ? ` — ${t('page', 'page')} ${source.page}` : ''}</span></li>
                  const url = safeExternalUrl(source.url)
                  return url ? <li key={source.url}><a href={url} target="_blank" rel="noopener noreferrer">{source.title}</a></li> : null
                })}</ul></details>}
                {message.role === 'assistant' && <div className="message-actions"><CopyButton french={french} getText={() => message.content} /></div>}
              </div>
            </article>)}
            {loading && <div className="message assistant"><div className="message-avatar"><Brain size={19} /></div><div className="message-main"><div className="message-label">ATLAS</div>
              {streamText ? <p className="stream-text">{streamText}<span className="stream-cursor" aria-hidden="true" /></p> : <p className="thinking" role="status"><span />{activeTool ? t('Exécution : ', 'Running: ') + activeTool : t('Analyse de ta demande…', 'Analyzing your request…')}</p>}
            </div></div>}
            <div ref={bottomRef} />
          </div>
        </section>
        <div className="composer-area">
          <div className="composer">
            {selectedImage && <div className="image-attachment"><ImagePlus size={18}/><span>{selectedImage.name}</span><button type="button" className="icon-button" aria-label={t('Retirer l’image', 'Remove image')} onClick={() => setSelectedImage(null)} disabled={loading}><X size={16}/></button><small>{t('Cette image sera envoyée à Gemini.', 'This image will be sent to Gemini.')}</small></div>}
            {requestError && <p className="voice-error" role="alert">{requestError}</p>}{imageError && <p className="voice-error" role="alert">{imageError}</p>}{voice.voiceError && <p className="voice-error" role="alert">{voice.voiceError}</p>}
            <form onSubmit={handleSubmit}>
              <textarea rows={2} value={input} onChange={event => setInput(event.target.value)} aria-label={t('Ton message', 'Your message')} placeholder={selectedImage ? t('Pose une question sur cette image…', 'Ask about this image…') : t('Écris ta demande à ATLAS…', 'Ask ATLAS anything…')} disabled={loading || historyBusy || documentBusy || controlBusy || !online} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); if (canSend) void sendMessage(input, selectedImage) } }} />
              <div className="composer-toolbar">
                <div className="composer-tools">
                  <button type="button" className={'tool-button ' + (planOnly ? 'active' : '')} aria-pressed={planOnly} disabled={loading || !!selectedImage || controlBusy || documentBusy || historyBusy} title={t('Planifier sans proposer de modifications', 'Plan without proposing changes')} onClick={() => setPlanOnly(value => !value)}><Shield size={16}/><span>{t('Plan', 'Plan')}</span></button>
                  <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" onChange={chooseImage} hidden />
                  <button type="button" className="tool-button" aria-label={t('Joindre une image', 'Attach image')} disabled={planOnly || loading || historyBusy || documentBusy || controlBusy || !online || voice.listening} onClick={() => fileRef.current?.click()} title={t('Choisir une image non confidentielle à envoyer à Gemini', 'Choose a non-confidential image to send to Gemini')}><ImagePlus size={18}/><span>Image</span></button>
                  <button type="button" className={'tool-button ' + (voice.listening ? 'active' : '')} aria-label={voice.listening ? t('Arrêter le micro', 'Stop microphone') : t('Microphone', 'Microphone')} disabled={loading || historyBusy || documentBusy || controlBusy || !online} onClick={() => voice.listening ? voice.stopListening() : voice.listen(text => setInput(text))}>{voice.listening ? <MicOff size={18}/> : <Mic size={18}/>}<span>Micro</span></button>
                  <button type="button" className="tool-button wake-button" aria-label="Hey Atlas" disabled={loading || historyBusy || documentBusy || controlBusy || !online || voice.listening} onClick={() => voice.listen(text => setInput(text), true)}><Radio size={18}/><span>Hey Atlas</span></button>
                </div>
                <div className="composer-tools">
                  <button type="button" className="tool-button" disabled={loading || voice.listening} onClick={() => voice.setLanguage(french ? 'en-US' : 'fr-CA')} aria-label={t('Passer en anglais', 'Switch to French')}>{french ? 'FR' : 'EN'}</button>
                  <button type="button" className={'tool-button ' + (voice.voiceEnabled ? 'active' : '')} aria-pressed={voice.voiceEnabled} disabled={loading} onClick={voice.toggleVoice} aria-label={t('Activer ou désactiver la voix', 'Toggle voice')}>{voice.voiceEnabled ? <Volume2 size={18}/> : <VolumeX size={18}/>}</button>
                  {canStop ? <button type="button" className="send-button stop-button" aria-label={t('Arrêter la génération', 'Stop generation')} title={t('Arrêter la génération', 'Stop generation')} onClick={() => { streamController.current?.abort(); setCanStop(false) }}><span aria-hidden="true" /></button> : <button type="submit" className="send-button" aria-label={t('Envoyer', 'Send')} disabled={!canSend || (!input.trim() && !selectedImage)}><Send size={19}/></button>}
                </div>
              </div>
            </form>
          </div>
          <div className="composer-caption"><span>{planOnly ? t('Mode plan : aucune action modifiant des données.', 'Plan mode: no data-changing actions.') : t('Historique local · contexte envoyé à Gemini.', 'Local history · context sent to Gemini.')}</span><span>{t('Entrée : envoyer · Maj+Entrée : ligne', 'Enter: send · Shift+Enter: newline')}</span></div>
        </div>
      </main>
      <aside className="inspector">
        <div className="inspector-title"><Activity size={17}/><h2>{t('Activité', 'Activity')}</h2></div>
        <div className="core-card"><div className={'core-orb ' + (loading || voice.listening || voice.speaking ? 'busy' : '')}><Brain size={31}/></div><strong role="status">{coreState}</strong><small>{t('Moteur Gemini', 'Gemini engine')}</small></div>
        <h3 className="eyebrow">{t('CETTE SESSION', 'THIS SESSION')}</h3>
        <div className="metric"><span><Terminal size={16}/>{t('Outils', 'Tools')}</span><strong>{online ? toolCount : '—'}</strong></div>
        <div className="metric"><span><Zap size={16}/>{t('Dernière réponse', 'Last response')}</span><strong>{responseTime === null ? '—' : responseTime.toFixed(2) + ' s'}</strong></div>
        <div className="metric"><span><Zap size={16}/>{t('Premier fragment', 'First text (TTFT)')}</span><strong>{ttft === null ? '—' : ttft.toFixed(2) + ' s'}</strong></div>
        <div className="metric"><span><Activity size={16}/>{t('Requêtes', 'Requests')}</span><strong>{requestCount}</strong></div>
        <div className="inspector-note"><Shield size={17}/><div><strong>{t('Local-first', 'Local-first')}</strong><p>{t('Interface et mémoire locales. Le modèle Gemini fonctionne dans le cloud.', 'Local interface and memory. Gemini runs in the cloud.')}</p></div></div>
      </aside>
    </div>
  )
}

export default App
