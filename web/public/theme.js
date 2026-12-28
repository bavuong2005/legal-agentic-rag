// Apply the preference before the stylesheet paints the workspace.
let theme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
try {
  const saved = localStorage.getItem('roadlaw.theme')
  if (saved === 'light' || saved === 'dark') theme = saved
} catch {
  /* Storage can be disabled. */
}
document.documentElement.dataset.theme = theme
