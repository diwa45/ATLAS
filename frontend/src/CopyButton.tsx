import { useState } from 'react'
import { Copy, Check } from 'lucide-react'

export function CopyButton({ getText, french = false }: { getText: () => string; french?: boolean }) {
  const [status, setStatus] = useState<'idle' | 'copied' | 'error'>('idle')
  const label = status === 'copied' ? (french ? 'Copié' : 'Copied') : status === 'error' ? (french ? 'Réessayer' : 'Retry') : (french ? 'Copier' : 'Copy')
  async function copy() {
    try {
      await navigator.clipboard.writeText(getText())
      setStatus('copied')
    } catch {
      setStatus('error')
    }
  }
  return <button type="button" className="copy-button" onClick={() => void copy()}>
    {status === 'copied' ? <Check size={14} /> : <Copy size={14} />}<span aria-live="polite">{label}</span>
  </button>
}
