// The HTML can still be in the browser cache after a successful Pages deploy.
;(() => {
  const version = document.querySelector('meta[name="lin-edition"]')?.content
  if (!version) return
  let busy = false, checked = 0
  const url = new URL(location.href)
  const requested = url.searchParams.get('_lin')
  if (requested === version) {
    url.searchParams.delete('_lin')
    history.replaceState(history.state, '', url)
  }
  async function check() {
    if (busy || document.hidden || Date.now() - checked < 5000) return
    checked = Date.now()
    busy = true
    try {
      const res = await fetch('/version.json?check=' + checked, {cache:'no-store', credentials:'omit'})
      if (!res.ok) return
      const {version: next} = await res.json()
      if (!/^[0-9a-f]{64}$/.test(next) || version === next || requested === next) return
      const dest = new URL(location.href)
      dest.searchParams.set('_lin', next)
      location.replace(dest)
    } catch {} finally { busy = false }
  }
  window.addEventListener('pageshow', check)
  document.addEventListener('visibilitychange', check)
  setInterval(check, 60000)
  check()
})()
