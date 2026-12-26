// Run in the agent-browser page context against scripts/admin-ui-qa.mjs only.
(async () => {
  if (location.origin !== 'http://127.0.0.1:5192') throw new Error('These checks require the isolated local QA server.')
  const checks = []
  const check = (name, pass) => { checks.push({ name, pass: !!pass }); if (!pass) throw new Error(name) }
  const waitFor = async (predicate) => {
    const end = performance.now() + 6000
    while (!predicate()) { if (performance.now() > end) throw new Error('Timed out waiting for UI'); await new Promise(resolve => setTimeout(resolve, 25)) }
  }
  const control = async (params) => { await fetch(`/__qa/control?${new URLSearchParams(params)}`) }
  const loaded = () => document.querySelector('.admin-panel') && !document.querySelector('.admin-panel .loading-state')
  const rows = () => [...document.querySelectorAll('.admin-table-wrap tbody tr')]
  const go = async (mode) => {
    document.querySelector(`.admin-sidebar a[href="/admin/${mode}"]`).click()
    const title = { members: 'Quản lý thành viên', results: 'Kết quả bài làm', activity: 'Nhật ký quản trị' }[mode]
    await waitFor(() => location.pathname === `/admin/${mode}` && document.querySelector('h1')?.textContent === title && loaded())
  }
  const search = async (text) => {
    const input = document.querySelector('.admin-search input')
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, text)
    input.dispatchEvent(new Event('input', { bubbles: true }))
    await new Promise(resolve => requestAnimationFrame(resolve))
    document.querySelector('.admin-filters form').requestSubmit()
    await waitFor(() => new URLSearchParams(location.search).get('q') === text)
  }
  await control({ role: 'admin', scenario: 'data', writeFailure: 'false' })
  document.querySelectorAll('dialog[open]').forEach(d => d.close())
  await go('members')
  document.querySelector('.admin-filters>.admin-text-button').click()
  await waitFor(() => !location.search && loaded() && rows().length === 8)
  await search('Nguyễn')
  await waitFor(() => loaded() && rows().length > 0 && rows().every(r => r.textContent.includes('Nguyễn')))
  check('Vietnamese search applies to every returned row', rows().every(r => r.textContent.includes('Nguyễn')))
  document.querySelector('.admin-filters>.admin-text-button').click()
  await waitFor(() => !location.search && loaded() && rows().length === 8)
  document.querySelector('[aria-label="Trang sau"]').click()
  await waitFor(() => new URLSearchParams(location.search).get('offset') === '8' && loaded() && document.querySelector('.admin-pagination').textContent.includes('9–16'))
  check('Next page uses server pagination', document.querySelector('.admin-pagination').textContent.includes('9–16'))
  const status = document.querySelector('.admin-filters select')
  status.value = 'locked'; status.dispatchEvent(new Event('change', { bubbles: true }))
  await waitFor(() => loaded() && new URLSearchParams(location.search).get('status') === 'locked' && rows().length > 0 && rows().every(r => r.textContent.includes('Đã khóa')))
  check('Filter resets offset and returns only locked accounts', new URLSearchParams(location.search).get('offset') === '0' && rows().every(r => r.textContent.includes('Đã khóa')))
  rows()[0].querySelector('.admin-text-button').click()
  await waitFor(() => !!document.querySelector('.admin-management button'))
  document.querySelector('.admin-management button').click()
  await waitFor(() => !!document.querySelector('.admin-reason textarea'))
  const reason = document.querySelector('.admin-reason textarea')
  Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(reason, 'Kiểm tra khóa tài khoản và nhật ký bằng dữ liệu tổng hợp.')
  reason.dispatchEvent(new Event('input', { bubbles: true }))
  await new Promise(resolve => requestAnimationFrame(resolve))
  reason.closest('form').requestSubmit()
  await waitFor(() => !document.querySelector('.admin-reason') && document.querySelector('.admin-profile-heading')?.textContent.includes('Hoạt động'))
  check('Successful status change reloads the profile from the server', document.querySelector('.admin-profile-heading').textContent.includes('Hoạt động'))
  document.querySelector('.admin-dialog-heading .icon-button').click()
  await go('activity')
  check('Successful mutation is available in server audit', document.querySelector('.admin-audit-entry')?.textContent.includes('Kiểm tra khóa tài khoản'))
  await control({ role: 'user' }); window.dispatchEvent(new Event('focus'))
  await waitFor(() => document.querySelector('h1')?.textContent === 'Bạn chưa có quyền quản trị')
  check('Ordinary user sees neither admin navigation nor private tables', !document.querySelector('.admin-sidebar') && rows().length === 0 && !document.querySelector('.main-nav').textContent.includes('Quản trị'))
  await control({ role: 'admin' }); window.dispatchEvent(new Event('focus'))
  await waitFor(() => !!document.querySelector('.admin-sidebar') && loaded())
  let destination = 'members'
  for (const [scenario, expected] of [['unavailable', 'Chức năng quản trị chưa khả dụng'], ['error', 'Không tải được dữ liệu quản trị'], ['forbidden', 'Bạn chưa có quyền truy cập dữ liệu này'], ['empty', 'Chưa có kết quả']]) {
    await control({ scenario }); await go(destination)
    check(`${scenario} has a visible state and no stale table`, document.querySelector('.admin-panel').textContent.includes(expected) && rows().length === 0)
    destination = destination === 'members' ? 'results' : 'members'
  }
  await control({ scenario: 'data' }); await go('activity'); await go('members')
  await control({ scenario: 'slow' })
  let aborted = false
  const originalFetch = window.fetch
  window.fetch = (url, init) => {
    if (String(url).includes('/api/admin/users?') && String(url).includes('q=Nguy')) init?.signal?.addEventListener('abort', () => { aborted = true }, { once: true })
    return originalFetch(url, init)
  }
  try {
    await search('Nguyễn')
    await waitFor(() => !!document.querySelector('.admin-panel .loading-state'))
    await search('Trần')
    await waitFor(() => loaded() && rows().length > 0 && rows().every(r => r.textContent.includes('Trần')))
    check('Replacing a pending search aborts it and shows only the latest query', aborted && rows().every(r => r.textContent.includes('Trần')))
  } finally { window.fetch = originalFetch }
  await control({ scenario: 'expired' }); document.querySelector('.admin-sidebar a[href="/admin/results"]').click()
  await waitFor(() => location.pathname === '/login' && !document.querySelector('.admin-shell'))
  check('Session expiry removes admin data and keeps the return destination', new URLSearchParams(location.search).get('next') === '/admin/results' && !document.querySelector('.admin-dialog'))
  await control({ role: 'admin', scenario: 'data' }); window.dispatchEvent(new Event('focus'))
  await waitFor(() => !!document.querySelector('.admin-sidebar') && loaded())
  document.querySelector('.modal .icon-button')?.click()
  return JSON.stringify(checks)
})()
