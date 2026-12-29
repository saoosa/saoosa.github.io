// The HTML can still be in the browser cache after a successful Pages deploy.
;(() => {
  const version = document.querySelector('meta[name="lin-edition"]')?.content
  if (!version) return
  let busy = false, checked = 0
  const url = new URL(location.href)
  const run = Number(document.querySelector('meta[name="lin-run"]')?.content || 0)
  const prefix = url.pathname.match(/^\/editions\/[0-9a-f]{64}(?=\/)/)
  if (prefix) url.pathname = url.pathname.slice(prefix[0].length)
  if (url.searchParams.has('_lin')) url.searchParams.delete('_lin')
  if (url.href !== location.href) history.replaceState(history.state, '', url)
  async function check() {
    if (busy || document.hidden || Date.now() - checked < 5000) return
    checked = Date.now()
    busy = true
    try {
      const res = await fetch('/version.json?check=' + checked, {cache:'no-store', credentials:'omit'})
      if (!res.ok) return
      const {version: next, run_id: nextRun} = await res.json()
      if (!/^[0-9a-f]{64}$/.test(next) || version === next || !Number.isSafeInteger(nextRun) || nextRun <= run) return
      const dest = new URL(location.href)
      dest.pathname = '/editions/' + next + dest.pathname
      // A previously published post can now be a real 404. Check that the
      // destination belongs to the new snapshot before leaving the open page.
      const page = await fetch(dest, {cache:'no-store', credentials:'omit', redirect:'error'})
      if (!page.ok && page.status !== 404) return
      if ((await page.text()).includes('<meta name="lin-edition" content="' + next + '">')) {
        location.replace(dest)
      }
    } catch {} finally { busy = false }
  }
  window.addEventListener('pageshow', check)
  document.addEventListener('visibilitychange', check)
  window.addEventListener('focus', check)
  setInterval(check, 30000)
  check()
})()
