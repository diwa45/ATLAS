import { test } from 'node:test'
import assert from 'node:assert/strict'
import { renderToStaticMarkup } from 'react-dom/server'
import MarkdownMessage from '../src/MarkdownMessage'
import { safeExternalUrl } from '../src/safeExternalUrl'

const render = (content: string) => renderToStaticMarkup(<MarkdownMessage content={content} />)

test('renders bold while preserving a multiplication operator', () => {
  assert.match(render('Le résultat de 147 * 28 est **4116**.'), /147 \* 28 est <strong>4116<\/strong>/)
})
test('renders headings, lists and GFM tables', () => {
  const html = render('## Title\n\n- item\n\n| A | B |\n|---|---|\n| 1 | 2 |')
  assert.match(html, /<h2>Title<\/h2>/)
  assert.match(html, /<li>item<\/li>/)
  assert.match(html, /<table>/)
})
test('highlights a fenced Python block and provides copy control', () => {
  const html = render('```python\nprint("hello")\n```')
  assert.match(html, /hljs/)
  assert.match(html, /<pre>/)
  assert.match(html, /Copy/)
})
test('allows external HTTP links only', () => {
  assert.equal(safeExternalUrl('https://example.org/docs'), 'https://example.org/docs')
  for (const url of ['javascript:alert(1)', '/api/chat', 'data:text/html,hi', 'https://user:pass@example.org/', 'https://example.org\\bad']) assert.equal(safeExternalUrl(url), undefined)
  assert.match(render('[Docs](https://example.org/docs)'), /target="_blank"/)
  assert.doesNotMatch(render('[bad](javascript:alert%281%29)'), /href=/)
})
test('does not execute model HTML or load remote images', () => {
  const html = render('<script>alert(1)</script>\n\n![pixel](https://example.org/track.png)')
  assert.doesNotMatch(html, /<script|<img|src=/)
  assert.match(html, /External image not loaded/)
})

test('renders inline and display LaTeX', () => {
  const html = render('Result: $125 \\times 48 = 6000$\n\n$$\n\\frac{1}{2}\n$$')
  assert.match(html, /katex/)
  assert.match(html, /<math/)
  assert.match(html, /katex-display/)
})
test('untrusted math cannot embed a remote image or a javascript link', () => {
  const html = render('$\\href{javascript:alert(1)}{click}$\n\n$\\includegraphics{https://example.org/track.png}$')
  assert.doesNotMatch(html, /<img|href="javascript:|src="https:/)
})
test('fenced code preserves literal dollar math', () => {
  const html = render('```text\n$x$\n```')
  assert.doesNotMatch(html, /class="katex/)
  assert.match(html, /\$x\$/)
})
