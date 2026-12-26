const accountPaths = new Set(['/', '/history', '/progress', '/admin/crawl', '/admin/members', '/admin/results', '/admin/activity'])

export function accountDestination(value: string | null): string {
  return value && accountPaths.has(value) ? value : '/'
}

export function selectedNavigation(pathname: string, search: string): string {
  return pathname === '/login' ? accountDestination(new URLSearchParams(search).get('next')) : pathname
}

// A generic login page has no selected content tab.
export function isNavigationSelected(target: string, pathname: string, search: string): boolean {
  if (pathname === '/login' && !accountPaths.has(new URLSearchParams(search).get('next') ?? '')) return false
  const selected = selectedNavigation(pathname, search)
  return target === '/admin' ? selected.startsWith('/admin/') && selected !== '/admin/crawl' : selected === target
}
