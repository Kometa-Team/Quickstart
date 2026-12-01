// A section with an enable toggle placed first (for example Delete Collections).
// While the toggle is off, the filters are greyed out and inert. They stay in the
// form, so their saved values are kept. While it is on with no filter set, a
// warning says that Kometa will do nothing.

function filterIsSet (filters) {
  return Array.from(filters.querySelectorAll('select, input[type="number"]')).some(input => input.value.trim() !== '')
}

export function updateSectionEnable (root) {
  const toggle = root.querySelector('[data-section-enable-toggle]')
  const filters = root.querySelector('[data-section-enable-filters]')
  const warning = root.querySelector('[data-section-enable-warning]')
  if (!toggle || !filters) return
  const enabled = toggle.checked
  filters.classList.toggle('opacity-50', !enabled)
  filters.toggleAttribute('inert', !enabled)
  if (enabled) filters.removeAttribute('aria-disabled')
  else filters.setAttribute('aria-disabled', 'true')
  if (warning) warning.classList.toggle('d-none', !enabled || filterIsSet(filters))
}

export function initSectionEnable (scope = document) {
  scope.querySelectorAll('[data-section-enable]').forEach(root => {
    if (root.dataset.sectionEnableInitialized) return
    root.dataset.sectionEnableInitialized = 'true'
    const update = () => updateSectionEnable(root)
    root.addEventListener('change', update)
    root.addEventListener('input', update)
    update()
  })
}
