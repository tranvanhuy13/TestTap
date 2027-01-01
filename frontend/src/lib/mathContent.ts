import type { ContentFormat } from '../types'

export type RichSegment =
  | { kind: 'text'; value: string }
  | { kind: 'inline_math'; value: string }
  | { kind: 'display_math'; value: string }

/**
 * Split rich academic text using explicit LaTeX delimiters \(...\), \[...\], and $$...$$.
 * Plain English content (contentFormat !== 'rich_v1') is never parsed as math,
 * and single dollar signs ($50, $20) are intentionally ignored so currency text
 * never collides with math rendering.
 */
export function parseRichSegments(text: string, contentFormat: ContentFormat = 'plain'): RichSegment[] {
  if (!text) return []
  if (contentFormat !== 'rich_v1') return [{ kind: 'text', value: text }]

  const segments: RichSegment[] = []
  let cursor = 0
  let plainStart = 0

  const flushText = (end: number) => {
    if (end > plainStart) {
      segments.push({ kind: 'text', value: text.slice(plainStart, end) })
    }
  }

  while (cursor < text.length) {
    if (text[cursor] === '\\' && (text[cursor + 1] === '(' || text[cursor + 1] === '[')) {
      const isDisplay = text[cursor + 1] === '['
      const closeToken = isDisplay ? '\\]' : '\\)'
      const closeIndex = text.indexOf(closeToken, cursor + 2)
      if (closeIndex !== -1) {
        const expr = text.slice(cursor + 2, closeIndex).trim()
        if (expr) {
          flushText(cursor)
          segments.push({ kind: isDisplay ? 'display_math' : 'inline_math', value: expr })
          cursor = closeIndex + 2
          plainStart = cursor
          continue
        }
      }
    } else if (text[cursor] === '$' && text[cursor + 1] === '$') {
      const closeIndex = text.indexOf('$$', cursor + 2)
      if (closeIndex !== -1) {
        const expr = text.slice(cursor + 2, closeIndex).trim()
        if (expr) {
          flushText(cursor)
          segments.push({ kind: 'display_math', value: expr })
          cursor = closeIndex + 2
          plainStart = cursor
          continue
        }
      }
    }
    cursor += 1
  }

  flushText(text.length)
  return segments
}
