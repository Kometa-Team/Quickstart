import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const template = readFileSync(resolve(__dirname, '../../templates/915-imagemaid.html'), 'utf8')

beforeEach(() => {
  vi.resetModules()
  vi.useFakeTimers()
  vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
})

afterEach(() => {
  vi.clearAllTimers()
  vi.useRealTimers()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  delete window.pageInfo
  document.body.replaceChildren()
})

async function mountImageMaid ({ supported = true } = {}) {
  // Use the page's real controls and event wiring. Jinja only supplies their
  // initial values, which are set explicitly below for this browser fixture.
  document.body.innerHTML = template.replace(/\{%[\s\S]*?%\}|\{\{[\s\S]*?\}\}/g, '')
  const meta = document.getElementById('imagemaid-page-meta')
  Object.assign(meta.dataset, {
    root: '/config/imagemaid',
    validated: 'false',
    supportsNoVerifySsl: String(supported),
    supportsOverlaysOnly: String(supported)
  })
  document.querySelectorAll('input[type="checkbox"]').forEach(input => { input.checked = false })
  document.getElementById('imagemaid_no_verify_ssl').checked = true
  document.getElementById('imagemaid_overlays_only').checked = true
  document.getElementById('imagemaid_mode').value = 'report'
  document.getElementById('imagemaid_branch_override').value = ''
  document.getElementById('imagemaid_plex_path').value = '/plex'
  document.getElementById('imagemaid_timeout').value = '600'
  document.getElementById('imagemaid_sleep').value = '60'
  window.pageInfo = { config_name: 'test-imagemaid' }
  vi.stubGlobal('showToast', vi.fn())

  const state = { supported, saved: [] }
  vi.stubGlobal('fetch', vi.fn(async (url, options = {}) => {
    let body
    if (url === '/probe-imagemaid-root' || url === '/check-imagemaid-update') {
      body = {
        success: true,
        imagemaid_installed: true,
        venv_python_exists: true,
        imagemaid_running: false,
        supports_no_verify_ssl: state.supported,
        supports_overlays_only: state.supported,
        effective_branch: 'develop',
        local_branch: 'develop',
        local_version: '1.3.0',
        update_check_completed: true
      }
    } else if (url === '/autosave-imagemaid') {
      state.saved.push(JSON.parse(options.body))
      body = { success: true, changed: true, validated: false }
    } else if (url === '/imagemaid-status') {
      body = { status: 'not started' }
    } else if (url.startsWith('/tail-imagemaid-log')) {
      body = { success: true, text: '', path: '' }
    } else {
      throw new Error(`Unexpected ImageMaid request: ${url}`)
    }
    return { ok: true, status: 200, json: async () => body }
  }))

  await import('../../static/local-js/915-imagemaid.js')
  await vi.advanceTimersByTimeAsync(0)
  return state
}

function rowHidden (option) {
  return document.getElementById(`imagemaid-${option}-row`).classList.contains('d-none')
}

async function toggleAfterKometa (checked) {
  const input = document.getElementById('imagemaid_run_after_kometa')
  input.checked = checked
  input.dispatchEvent(new Event('change', { bubbles: true }))
  await vi.advanceTimersByTimeAsync(300)
}

async function checkInstalledCapabilities (state, supported) {
  state.supported = supported
  document.getElementById('update-imagemaid-btn').click()
  await vi.advanceTimersByTimeAsync(0)
}

describe('ImageMaid optional capabilities', () => {
  it('keeps supported choices visible and saved after changing the post-Kometa option', async () => {
    const state = await mountImageMaid()
    expect(rowHidden('overlays-only')).toBe(false)
    expect(rowHidden('no-verify-ssl')).toBe(false)

    await toggleAfterKometa(true)
    expect(state.saved[0]).toMatchObject({ run_after_kometa: true, overlays_only: true, no_verify_ssl: true })
    expect(rowHidden('overlays-only')).toBe(false)
    expect(rowHidden('no-verify-ssl')).toBe(false)
    expect(document.getElementById('imagemaid_overlays_only').checked).toBe(true)

    await toggleAfterKometa(false)
    expect(state.saved[1]).toMatchObject({ run_after_kometa: false, overlays_only: true, no_verify_ssl: true })
    expect(document.getElementById('imagemaid-command-preview').value).toContain('--overlays-only')
  })

  it('honors an explicit unsupported result and omits unsupported flags from saves', async () => {
    const state = await mountImageMaid()
    await checkInstalledCapabilities(state, false)
    expect(rowHidden('overlays-only')).toBe(true)
    expect(rowHidden('no-verify-ssl')).toBe(true)

    await toggleAfterKometa(true)
    expect(state.saved[0]).toMatchObject({ overlays_only: false, no_verify_ssl: false })
    expect(document.getElementById('imagemaid-command-preview').value).not.toContain('--overlays-only')
  })

  it('reveals newly supported choices and retains them through subsequent autosaves', async () => {
    const state = await mountImageMaid({ supported: false })
    expect(rowHidden('overlays-only')).toBe(true)

    await checkInstalledCapabilities(state, true)
    expect(rowHidden('overlays-only')).toBe(false)
    expect(rowHidden('no-verify-ssl')).toBe(false)

    await toggleAfterKometa(true)
    await toggleAfterKometa(false)
    expect(state.saved[1]).toMatchObject({ overlays_only: true, no_verify_ssl: true })
    expect(rowHidden('overlays-only')).toBe(false)
  })
})
