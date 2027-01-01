import { useState } from 'react'
import katex from 'katex'
import 'katex/contrib/mhchem'
import 'katex/dist/katex.min.css'
import { Maximize2 } from 'lucide-react'
import type { ContentFormat, ExamAsset } from '../types'
import { parseRichSegments } from '../lib/mathContent'
import { ExamText } from './ExamText'
import { Modal } from './UI'

function renderLatex(expression: string, displayMode: boolean): string {
  return katex.renderToString(expression, {
    displayMode,
    throwOnError: false,
    strict: false,
    trust: false,
  })
}

export function MathContent({
  text,
  contentFormat = 'plain',
  underlines = [],
  wholeWords = true,
}: {
  text: string
  contentFormat?: ContentFormat
  underlines?: string[]
  wholeWords?: boolean
}) {
  const segments = parseRichSegments(text, contentFormat)
  if (!segments.length) return null
  if (segments.length === 1 && segments[0].kind === 'text') {
    return <ExamText text={segments[0].value} underlines={underlines} wholeWords={wholeWords} />
  }
  return (
    <>
      {segments.map((segment, index) => {
        if (segment.kind === 'text') {
          return <ExamText key={index} text={segment.value} underlines={underlines} wholeWords={wholeWords} />
        }
        const html = renderLatex(segment.value, segment.kind === 'display_math')
        if (segment.kind === 'display_math') {
          return (
            <span
              key={index}
              className="math-display"
              dangerouslySetInnerHTML={{ __html: html }}
            />
          )
        }
        return (
          <span
            key={index}
            className="math-inline"
            dangerouslySetInnerHTML={{ __html: html }}
          />
        )
      })}
    </>
  )
}

export function FigureGallery({ assets }: { assets?: ExamAsset[] }) {
  const [zoomed, setZoomed] = useState<ExamAsset | null>(null)
  if (!assets || !assets.length) return null
  return (
    <>
      <div className="figure-gallery" role="group" aria-label="Hình minh họa câu hỏi">
        {assets.map(asset => (
          <figure key={asset.id} className="figure-card">
            <button
              type="button"
              className="figure-zoom-button"
              onClick={() => setZoomed(asset)}
              aria-label={`Phóng to hình: ${asset.alt}`}
            >
              <img
                src={asset.url}
                alt={asset.alt}
                width={asset.width}
                height={asset.height}
                loading="lazy"
              />
              <span className="figure-zoom-hint" aria-hidden="true">
                <Maximize2 size={13} />Phóng to
              </span>
            </button>
            {asset.caption ? <figcaption>{asset.caption}</figcaption> : null}
          </figure>
        ))}
      </div>
      {zoomed ? (
        <Modal title={zoomed.caption || zoomed.alt} onClose={() => setZoomed(null)}>
          <div className="figure-lightbox">
            <img src={zoomed.url} alt={zoomed.alt} />
            {zoomed.caption && zoomed.caption !== zoomed.alt ? <p className="muted">{zoomed.alt}</p> : null}
          </div>
        </Modal>
      ) : null}
    </>
  )
}

export function OptionFigure({ asset }: { asset?: ExamAsset }) {
  if (!asset) return null
  return (
    <span className="option-figure">
      <img src={asset.url} alt={asset.alt} width={asset.width} height={asset.height} loading="lazy" />
    </span>
  )
}
