import { useState, useEffect, useRef } from 'react'
import type { FormEvent, ChangeEvent } from 'react'
import {
  Brain, Cpu, Database, Shield, Send, Activity, Terminal, Zap, Radio,
  Mic, MicOff, Volume2, VolumeX, ImagePlus, X
} from 'lucide-react'
import { useAtlasVoice } from './useAtlasVoice'
import './App.css'

type Source = { url: string; title: string }

type Message = {
  role: 'user' | 'assistant'
  content: string
  imageName?: string
  sources?: Source[]
}

const MAX_IMAGE_BYTES = 8 * 1024 * 1024
const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp']

function App() {
  const voice = useAtlasVoice()
  const [messages, setMessages] = useState<Message[]>([
    { role: 'assistant', content: 'ATLAS initialized. How can I assist you?' }
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [online, setOnline] = useState(false)
  const [toolCount, setToolCount] = useState(0)
  const [responseTime, setResponseTime] = useState<number | null>(null)
  const [requestCount, setRequestCount] = useState(0)
  const [selectedImage, setSelectedImage] = useState<File | null>(null)
  const [imageError, setImageError] = useState('')
  const bottomRef = useRef<HTMLDivElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const busyRef = useRef(false)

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
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  function chooseImage(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setImageError('')
    if (!IMAGE_TYPES.includes(file.type)) {
      setImageError('Choose a PNG, JPEG or WebP image.')
      return
    }
    if (file.size > MAX_IMAGE_BYTES || file.size === 0) {
      setImageError('Choose a non-empty image of 8 MB or less.')
      return
    }
    setSelectedImage(file)
  }

  async function sendMessage(text: string, image: File | null = null) {
    const message = text.trim() || (image
      ? (voice.language === 'fr-CA' ? 'Décris cette image.' : 'Describe this image.')
      : '')
    if (!message || busyRef.current || !online || voice.listening) return
    busyRef.current = true
    setMessages(previous => [...previous, {
      role: 'user', content: message, imageName: image?.name
    }])
    setInput('')
    if (image) setSelectedImage(null)
    setImageError('')
    setLoading(true)
    voice.stopSpeaking()

    try {
      let response: Response
      if (image) {
        const form = new FormData()
        form.append('message', message)
        form.append('image', image)
        response = await fetch('/api/vision', { method: 'POST', body: form })
      } else {
        response = await fetch('/api/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message })
        })
      }
      const data = await response.json()
      if (!response.ok) {
        throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed.')
      }
      setMessages(previous => [...previous, { role: 'assistant', content: data.response, sources: data.sources ?? [] }])
      setResponseTime(data.response_time)
      setRequestCount(previous => previous + 1)
      if (typeof data.speech_text === 'string') voice.speak(data.speech_text)
    } catch (error) {
      setMessages(previous => [...previous, {
        role: 'assistant',
        content: 'Error: ' + (error instanceof Error ? error.message : 'Unable to contact ATLAS.')
      }])
      if (image) setSelectedImage(image)
      setInput(message)
    } finally {
      setLoading(false)
      busyRef.current = false
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    void sendMessage(input, selectedImage)
  }

  const coreState = !online ? 'OFFLINE' : loading ? 'PROCESSING' : voice.listening ? 'LISTENING' : voice.speaking ? 'SPEAKING' : 'STANDBY'
  const reactorClass = 'reactor ' + (loading ? 'thinking' : voice.listening ? 'listening' : voice.speaking ? 'speaking' : '')

  return (
    <div className="atlas-app">
      <header className="header">
        <div className="brand">
          <Brain size={34} />
          <div><h1>A.T.L.A.S.</h1><p>AUTONOMOUS TASK AND LANGUAGE ASSISTANCE SYSTEM</p></div>
        </div>
        <div className={'status ' + (online ? 'online' : 'offline')}>
          <span className="status-dot" />{online ? 'SYSTEM ONLINE' : 'SYSTEM OFFLINE'}
        </div>
      </header>
      <main className="dashboard">
        <aside className="panel sidebar">
          <h2><Cpu size={17} /> SYSTEM MODULES</h2>
          <div className="module"><Brain size={20} /><div><strong>Neural Core</strong><small>Gemini LLM</small></div></div>
          <div className="module"><Database size={20} /><div><strong>Persistent Memory</strong><small>SQLite database</small></div></div>
          <div className="module"><Terminal size={20} /><div><strong>Tool Engine</strong><small>{toolCount} registered tools</small></div></div>
          <div className="module"><Shield size={20} /><div><strong>Security Layer</strong><small>Restricted tool access</small></div></div>
          <div className="module"><ImagePlus size={20} /><div><strong>Vision Engine</strong><small>Image understanding</small></div></div>
          <h2 className="commands-title">QUICK COMMANDS</h2>
          {['What time is it?', 'Check my CPU usage.', 'Combien de RAM reste-t-il ?', 'Ouvre la calculatrice.', 'Show my saved notes.'].map(command => (
            <button className="quick-command" key={command} disabled={loading || !online || voice.listening || !!selectedImage} onClick={() => void sendMessage(command)}>{command}</button>
          ))}
        </aside>
        <section className="panel core-panel">
          <div className="core-label"><Radio size={16} /> NEURAL INTERFACE</div>
          <div className={reactorClass}>
            <div className="ring ring-one" /><div className="ring ring-two" /><div className="ring ring-three" /><div className="ring ring-four" />
            <div className="reactor-center"><Activity size={64} /></div>
          </div>
          <h2 className="core-state">{coreState}</h2>
          <p className="core-description">{!online ? 'Backend unavailable.' : loading ? 'Analyzing your request...' : voice.listening ? 'Listening...' : voice.speaking ? 'Speaking...' : 'Awaiting your command.'}</p>
          <div className="metrics">
            <div className="metric"><Terminal size={20} /><strong>{toolCount}</strong><small>AI TOOLS</small></div>
            <div className="metric"><Zap size={20} /><strong>{responseTime === null ? '—' : responseTime.toFixed(2) + 's'}</strong><small>LAST RESPONSE</small></div>
            <div className="metric"><Activity size={20} /><strong>{requestCount}</strong><small>REQUESTS</small></div>
          </div>
        </section>
        <section className="panel chat-panel">
          <h2><Terminal size={18} /> COMMUNICATION CHANNEL</h2>
          <div className="messages">
            {messages.map((message, index) => (
              <div key={index} className={'message ' + message.role}>
                <span>{message.role === 'assistant' ? 'ATLAS' : 'YOU'}</span>
                {message.imageName && <p className="image-message"><ImagePlus size={16} /> {message.imageName}</p>}
                <p>{message.content}</p>
                {!!message.sources?.length && (
                  <details className="response-sources">
                    <summary>{voice.language === 'fr-CA' ? 'Liens de la réponse' : 'Links in response'} ({message.sources.length})</summary>
                    <ul>
                      {message.sources.map(source => (
                        <li key={source.url}><a href={source.url} target="_blank" rel="noopener noreferrer">{source.title}</a></li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
            ))}
            {loading && <div className="message assistant"><span>ATLAS</span><p>Processing request...</p></div>}
            <div ref={bottomRef} />
          </div>
          <div className="voice-controls">
            <button type="button" disabled={loading || !online || voice.listening} onClick={() => voice.listen(text => setInput(text), true)}><Radio size={18} /> HEY ATLAS</button>
            <button type="button" disabled={voice.listening || loading} onClick={() => voice.setLanguage(voice.language === 'fr-CA' ? 'en-US' : 'fr-CA')}>{voice.language === 'fr-CA' ? 'FR' : 'EN'}</button>
            <button type="button" disabled={loading} onClick={voice.toggleVoice} aria-label="Toggle voice">{voice.voiceEnabled ? <Volume2 size={18} /> : <VolumeX size={18} />}{voice.voiceEnabled ? 'VOICE ON' : 'VOICE OFF'}</button>
            <button type="button" disabled={loading || !online} onClick={() => fileRef.current?.click()} title="Choose a public or non-confidential image to send to Gemini"><ImagePlus size={18} /> IMAGE</button>
          </div>
          <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" onChange={chooseImage} hidden />
          {selectedImage && (
            <div className="image-attachment">
              <ImagePlus size={18} /><span>{selectedImage.name}</span>
              <button type="button" aria-label="Remove image" onClick={() => setSelectedImage(null)} disabled={loading}><X size={16} /></button>
              <small>Image will be sent to Gemini when you submit.</small>
            </div>
          )}
          {imageError && <p className="voice-error">{imageError}</p>}
          {voice.voiceError && <p className="voice-error">{voice.voiceError}</p>}
          <form className="command-input" onSubmit={handleSubmit}>
            <button type="button" className={voice.listening ? 'mic-active' : 'mic-button'} aria-label="Microphone" disabled={loading || !online} onClick={() => {
              if (voice.listening) voice.stopListening()
              else voice.listen(text => setInput(text))
            }}>{voice.listening ? <MicOff size={21} /> : <Mic size={21} />}</button>
            <input value={input} onChange={event => setInput(event.target.value)} placeholder={selectedImage ? 'Ask about this image...' : 'Enter your command...'} disabled={loading || !online} />
            <button type="submit" aria-label="Send command" disabled={loading || voice.listening || !online || (!input.trim() && !selectedImage)}><Send size={21} /></button>
          </form>
        </section>
      </main>
      <footer><span>ATLAS SYSTEM v1.0</span><span>EN / FR — BILINGUAL AI AGENT</span><span>LOCAL WORKSTATION</span></footer>
    </div>
  )
}

export default App
