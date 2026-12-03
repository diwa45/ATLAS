// Model output is untrusted. Only explicit HTTP(S) links are enabled.
export function safeExternalUrl(value: string | undefined): string | undefined {
  if (!value || !/^https?:\/\//i.test(value) || /[\\\s]/.test(value)) return undefined
  try {
    const parsed = new URL(value)
    return ['http:', 'https:'].includes(parsed.protocol) && parsed.hostname && !parsed.username && !parsed.password ? parsed.href : undefined
  } catch { return undefined }
}

