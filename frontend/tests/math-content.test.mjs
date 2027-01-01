import test from 'node:test'
import assert from 'node:assert/strict'
import { parseRichSegments } from '../src/lib/mathContent.ts'

test('plain mode never parses LaTeX delimiters or dollar signs in English exams', () => {
  const english = 'The ticket costs $50 and the book costs $20. Solve \\(x^2 = 4\\) if shown.'
  assert.deepEqual(parseRichSegments(english, 'plain'), [
    { kind: 'text', value: english },
  ])
})

test('rich_v1 parses inline and display LaTeX/mhchem while keeping currency dollars intact', () => {
  const mixed = 'Giá vé $50 và $20. Giải \\(x^2 - 3x + 2 = 0\\) với phản ứng \\[\\ce{Fe + 2HCl -> FeCl2 + H2 ^}\\] xong.'
  assert.deepEqual(parseRichSegments(mixed, 'rich_v1'), [
    { kind: 'text', value: 'Giá vé $50 và $20. Giải ' },
    { kind: 'inline_math', value: 'x^2 - 3x + 2 = 0' },
    { kind: 'text', value: ' với phản ứng ' },
    { kind: 'display_math', value: '\\ce{Fe + 2HCl -> FeCl2 + H2 ^}' },
    { kind: 'text', value: ' xong.' },
  ])
})

test('rich_v1 keeps unclosed delimiters as literal text safely', () => {
  assert.deepEqual(parseRichSegments('Biểu thức \\(x + 1 chưa đóng', 'rich_v1'), [
    { kind: 'text', value: 'Biểu thức \\(x + 1 chưa đóng' },
  ])
})

test('rich_v1 parses $$...$$ display math while keeping single-dollar prices intact', () => {
  const input = 'Giá $25. Tính $$\\int_0^1 \\frac{dx}{x+1}$$ ngay.'
  assert.deepEqual(parseRichSegments(input, 'rich_v1'), [
    { kind: 'text', value: 'Giá $25. Tính ' },
    { kind: 'display_math', value: '\\int_0^1 \\frac{dx}{x+1}' },
    { kind: 'text', value: ' ngay.' },
  ])
})
