import test from 'node:test'
import assert from 'node:assert/strict'
import { csvCell } from '../src/features/admin/csv.ts'

test('CSV preserves Vietnamese, commas, quotes and null', () => {
  assert.equal(csvCell('Nguyễn "Minh", Anh'), '"Nguyễn ""Minh"", Anh"')
  assert.equal(csvCell(null), '""')
  assert.equal(csvCell(0), '"0"')
})
test('CSV neutralises spreadsheet formulas including leading whitespace/control characters', () => {
  for (const value of ['=SUM(1,2)', '+SUM(1,2)', '-1+1', '@SUM(1,2)', '  =1+1', '\t=1+1', '\r=1+1', '\nvalue']) {
    assert.ok(csvCell(value).startsWith('"\''), value)
  }
})
