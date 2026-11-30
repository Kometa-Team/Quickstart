import { beforeEach, describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { initSectionEnable } from '../../static/local-js/modules/sectionEnable.js'

function mount ({ enabled = false, managed = '', less = '' } = {}) {
  document.body.innerHTML = `<div data-section-enable>
    <input type="checkbox" data-section-enable-toggle value="true">
    <div data-section-enable-warning class="d-none"></div>
    <div data-section-enable-filters>
      <select name="managed"><option value="">Any collection</option><option value="managed">Only managed</option></select>
      <input type="number" name="less">
      <input type="checkbox" name="ignore" value="true">
    </div>
  </div>`
  const root = document.querySelector('[data-section-enable]')
  root.querySelector('[data-section-enable-toggle]').checked = enabled
  root.querySelector('select[name="managed"]').value = managed
  root.querySelector('input[name="less"]').value = less
  initSectionEnable()
  return {
    toggle: root.querySelector('[data-section-enable-toggle]'),
    filters: root.querySelector('[data-section-enable-filters]'),
    warning: root.querySelector('[data-section-enable-warning]'),
    managed: root.querySelector('select[name="managed"]'),
    less: root.querySelector('input[name="less"]')
  }
}

function change (input, value, type = 'change') {
  input.value = value
  input.dispatchEvent(new Event(type, { bubbles: true }))
}

function setToggle (toggle, checked) {
  toggle.checked = checked
  toggle.dispatchEvent(new Event('change', { bubbles: true }))
}

beforeEach(() => document.body.replaceChildren())

describe('section enable toggle', () => {
  it('greys out the filters and hides the warning while the toggle is off', () => {
    const { filters, warning } = mount()
    expect(filters.hasAttribute('inert')).toBe(true)
    expect(filters.classList.contains('opacity-50')).toBe(true)
    expect(filters.getAttribute('aria-disabled')).toBe('true')
    expect(warning.classList.contains('d-none')).toBe(true)
  })

  it('enables the filters and warns when the toggle is on with no filter set', () => {
    const { toggle, filters, warning } = mount()
    setToggle(toggle, true)
    expect(filters.hasAttribute('inert')).toBe(false)
    expect(filters.classList.contains('opacity-50')).toBe(false)
    expect(filters.hasAttribute('aria-disabled')).toBe(false)
    expect(warning.classList.contains('d-none')).toBe(false)
  })

  it('hides the warning once a filter is set', () => {
    const { managed, less, warning } = mount({ enabled: true })
    expect(warning.classList.contains('d-none')).toBe(false)
    change(managed, 'managed')
    expect(warning.classList.contains('d-none')).toBe(true)
    change(managed, '')
    change(less, '5', 'input')
    expect(warning.classList.contains('d-none')).toBe(true)
  })

  it('keeps filter values when the toggle is turned off again', () => {
    const { toggle, managed, filters } = mount({ enabled: true, managed: 'managed' })
    setToggle(toggle, false)
    expect(filters.hasAttribute('inert')).toBe(true)
    expect(managed.value).toBe('managed')
    expect(managed.disabled).toBe(false)
  })
})

describe('library save payload', () => {
  const source = readFileSync(resolve(__dirname, '../../static/local-js/025-libraries.js'), 'utf8')
  const omissionSource = source.slice(source.indexOf('function shouldOmitDefaultFieldFromLibraryPayload'), source.indexOf('function buildPayloadFromCard'))
  const shouldOmit = new Function('isInternalTemplateMetadataField', 'isCollectionSectionFieldConfigured', `${omissionSource}; return shouldOmitDefaultFieldFromLibraryPayload`)(() => false, () => false)

  function checkbox (key, isEnableToggle) {
    const field = document.createElement('input')
    field.type = 'checkbox'
    field.name = key
    field.dataset.default = 'false'
    if (isEnableToggle) field.setAttribute('data-section-enable-toggle', '')
    return field
  }

  it.each(['mov-library_1', 'sho-library_1'])('always saves the enable toggle for %s, even at its default', prefix => {
    expect(shouldOmit(checkbox(`${prefix}-attribute_delete_collections_enabled`, true))).toBe(false)
  })

  it.each(['mov-library_1', 'sho-library_1'])('still omits other default toggles for %s', prefix => {
    expect(shouldOmit(checkbox(`${prefix}-attribute_delete_collections_ignore_empty_smart_collections`, false))).toBe(true)
  })
})
