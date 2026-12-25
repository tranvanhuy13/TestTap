/** Render approved underline metadata as text nodes; never interpret imported HTML. */
export function ExamText({ text, underlines = [], wholeWords = true }: { text: string; underlines?: string[]; wholeWords?: boolean }) {
  const fragments = []
  const used = new Set<string>()
  let cursor = 0
  while (cursor < text.length) {
    const next = underlines.filter(value => value && (wholeWords || !used.has(value))).map(value => {
      let index = text.indexOf(value, cursor)
      while (wholeWords && index >= 0 && (
        /[\p{L}\p{N}_]/u.test(text[index - 1] ?? '') ||
        /[\p{L}\p{N}_]/u.test(text[index + value.length] ?? ''))) {
        index = text.indexOf(value, index + 1)
      }
      return { value, index }
    })
      .filter(item => item.index >= 0).sort((a, b) => a.index - b.index || b.value.length - a.value.length)[0]
    if (!next) { fragments.push(text.slice(cursor)); break }
    fragments.push(text.slice(cursor, next.index))
    fragments.push(<u key={next.index}>{next.value}</u>)
    used.add(next.value)
    cursor = next.index + next.value.length
  }
  return <>{fragments}</>
}
