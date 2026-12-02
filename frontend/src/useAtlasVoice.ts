import { useEffect, useRef, useState } from 'react'

type RecognitionEvent = {
  resultIndex: number
  results: ArrayLike<ArrayLike<{ transcript: string }>>
}

type Recognition = {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: RecognitionEvent) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

type SpeechWindow = Window & {
  SpeechRecognition?: new () => Recognition
  webkitSpeechRecognition?: new () => Recognition
}

export function useAtlasVoice() {
  const [language, setLanguage] = useState('fr-CA')
  const [listening, setListening] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [voiceEnabled, setVoiceEnabled] = useState(true)
  const [voiceError, setVoiceError] = useState('')

  const recognitionRef = useRef<Recognition | null>(null)
  const utteranceRef = useRef<SpeechSynthesisUtterance | null>(null)

  function stopSpeaking() {
    utteranceRef.current = null
    window.speechSynthesis?.cancel()
    setSpeaking(false)
  }

  function speak(text: string) {
    if (!voiceEnabled || !window.speechSynthesis) return

    stopSpeaking()

    // Only speech_text from the API is passed here. Do not fall back to raw answers.
    if (!text.trim()) return
    stopListening()
    const utterance = new SpeechSynthesisUtterance(text)

    utterance.lang = language
    utterance.rate = 0.95
    utterance.pitch = 0.9

    const voices = window.speechSynthesis.getVoices()

    const voice =
      voices.find(v => v.lang === language) ??
      voices.find(v => v.lang.startsWith(language.slice(0, 2)))

    if (voice) utterance.voice = voice

    utteranceRef.current = utterance

    utterance.onstart = () => {
      if (utteranceRef.current === utterance) setSpeaking(true)
    }

    utterance.onend = utterance.onerror = () => {
      if (utteranceRef.current === utterance) {
        utteranceRef.current = null
        setSpeaking(false)
      }
    }

    window.speechSynthesis.speak(utterance)
  }

  function listen(
    onTranscript: (text: string) => void,
    wakeMode = false
  ) {
    if (recognitionRef.current) return

    const browser = window as SpeechWindow
    const SpeechRecognition =
      browser.SpeechRecognition ||
      browser.webkitSpeechRecognition

    if (!SpeechRecognition) {
      setVoiceError('Speech recognition unavailable. Try Chrome.')
      return
    }

    stopSpeaking()
    setVoiceError('')

    const recognition = new SpeechRecognition()

    recognition.lang = language
    recognition.continuous = wakeMode
    recognition.interimResults = false

    let armed = false
    let completed = false

    recognition.onresult = event => {
      if (completed || recognitionRef.current !== recognition) return

      for (
        let i = event.resultIndex;
        i < event.results.length;
        i++
      ) {
        const transcript = event.results[i][0].transcript.trim()

        if (!wakeMode) {
          completed = true
          onTranscript(transcript)
          recognition.stop()
          return
        }

        const wakePhrase = /\b(?:hey|hé|he|eh|salut|et)\s+atlas\b/i

        const match = wakePhrase.exec(transcript)

        if (match) {
          armed = true

          const command = transcript
            .slice(match.index + match[0].length)
            .replace(/^[,.\s]+/, '')
            .trim()

          if (command) {
            completed = true
            onTranscript(command)
            recognition.stop()
            return
          }
        } else if (armed && transcript) {
          completed = true
          onTranscript(transcript)
          recognition.stop()
          return
        }
      }
    }

    recognition.onerror = event => {
      if (recognitionRef.current !== recognition) return
      if (event.error !== 'aborted') {
        setVoiceError('Microphone: ' + event.error)
      }
      setListening(false)
    }

    recognition.onend = () => {
      if (recognitionRef.current === recognition) {
        recognitionRef.current = null
        setListening(false)
      }
    }

    try {
      recognitionRef.current = recognition
      recognition.start()
      setListening(true)
    } catch {
      recognitionRef.current = null
      setListening(false)
      setVoiceError('Unable to start microphone.')
    }
  }


  function stopListening() {
    const recognition = recognitionRef.current
    recognitionRef.current = null
    recognition?.abort()
    setListening(false)
  }

  function toggleVoice() {
    if (voiceEnabled) stopSpeaking()
    setVoiceEnabled(previous => !previous)
  }

  useEffect(() => {
    return () => {
      recognitionRef.current?.abort()
      window.speechSynthesis?.cancel()
    }
  }, [])

  return {
    language,
    setLanguage,
    listening,
    speaking,
    voiceEnabled,
    voiceError,
    listen,
    stopListening,
    speak,
    stopSpeaking,
    toggleVoice
  }
}
