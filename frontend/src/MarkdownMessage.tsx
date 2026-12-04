import { useRef } from 'react'
import type { ReactNode } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import rehypeHighlight from 'rehype-highlight'
import { CopyButton } from './CopyButton'
import { safeExternalUrl } from './safeExternalUrl'

function CodeBlock({ children, french }: { children: ReactNode; french: boolean }) {
  const pre = useRef<HTMLPreElement>(null)
  return <div className="code-block">
    <div className="code-header"><span>Code</span><CopyButton french={french} getText={() => pre.current?.textContent ?? ''} /></div>
    <pre ref={pre}>{children}</pre>
  </div>
}

export default function MarkdownMessage({ content, french = false }: { content: string; french?: boolean }) {
  return <div className="markdown-body">
    <Markdown skipHtml remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[[rehypeKatex, { trust: false, maxExpand: 100, maxSize: 20 }], rehypeHighlight]}
      urlTransform={(url, key) => key === 'href' ? safeExternalUrl(url) ?? '' : ''}
      components={{
        a: ({ href, children }) => {
          const safe = safeExternalUrl(href)
          return safe ? <a href={safe} target="_blank" rel="noopener noreferrer">{children}</a> : <span>{children}</span>
        },
        // Never load remote images automatically (tracking/privacy).
        img: ({ alt }) => <span className="blocked-image">{french ? 'Image externe non chargée' : 'External image not loaded'}{alt ? `: ${alt}` : ''}</span>,
        pre: ({ children }) => <CodeBlock french={french}>{children}</CodeBlock>,
        table: ({ children }) => <div className="table-scroll"><table>{children}</table></div>,
      }}>{content}</Markdown>
  </div>
}
