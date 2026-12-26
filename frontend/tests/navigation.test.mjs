import test from 'node:test'
import assert from 'node:assert/strict'
import { accountDestination, isNavigationSelected } from '../src/lib/navigation.ts'

test('login preserves the selected history/progress tab without selecting library', () => {
  for (const target of ['/history', '/progress']) {
    const search = `?next=${encodeURIComponent(target)}&reason=expired`
    assert.equal(isNavigationSelected(target, '/login', search), true)
    assert.equal(isNavigationSelected('/', '/login', search), false)
    assert.equal(isNavigationSelected(target === '/history' ? '/progress' : '/history', '/login', search), false)
  }
})
test('generic login and external return paths do not highlight a content tab', () => {
  for (const search of ['', '?next=//example.com', '?next=https%3A%2F%2Fexample.com', '?next=/unknown']) {
    assert.equal(isNavigationSelected('/', '/login', search), false)
    assert.equal(accountDestination(new URLSearchParams(search).get('next')), '/')
  }
})
test('admin taskbar and normal navigation use exact allowlisted destinations', () => {
  for (const path of ['/admin/members', '/admin/results', '/admin/activity', '/admin/crawl']) {
    assert.equal(accountDestination(path), path)
    assert.equal(isNavigationSelected('/admin', path, ''), true)
    assert.equal(isNavigationSelected('/admin/crawl', path, ''), path === '/admin/crawl')
  }
  assert.equal(isNavigationSelected('/history', '/history', ''), true)
  assert.equal(isNavigationSelected('/', '/', ''), true)
  assert.equal(isNavigationSelected('/', '/exams/sample', ''), false)
})

test('crawl stays under the admin tab, including the login return destination', () => {
  assert.equal(isNavigationSelected('/admin', '/login', '?next=%2Fadmin%2Fcrawl'), true)
  assert.equal(isNavigationSelected('/', '/admin/crawl', ''), false)
  assert.equal(isNavigationSelected('/history', '/admin/crawl', ''), false)
})
