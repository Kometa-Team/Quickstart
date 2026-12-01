import { afterEach, expect, it, vi } from 'vitest'

afterEach(() => {
  vi.unstubAllGlobals()
  delete window.showSpinner
  delete window.hideSpinner
})

it('validates the Listrr key and resets validation when it changes', async () => {
  document.body.innerHTML = `<form id="configForm">
    <input id="listrr_apikey" type="password" value="secret">
    <input id="listrr_validated" value="false">
    <input id="listrr_validated_at" value="">
    <button id="toggleApikeyVisibility" type="button"><i></i></button>
    <button id="validateButton" type="button">Validate</button>
    <div id="statusMessage"></div>
  </form>`
  window.showSpinner = vi.fn()
  window.hideSpinner = vi.fn()
  const fetchMock = vi.fn().mockResolvedValue({ json: async () => ({ valid: true }) })
  vi.stubGlobal('fetch', fetchMock)
  await import('../../static/local-js/061-listrr.js')
  document.getElementById('validateButton').click()
  await vi.waitFor(() => expect(document.getElementById('listrr_validated').value).toBe('true'))
  expect(fetchMock.mock.calls[0][0]).toBe('/validate_listrr')
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ listrr_apikey: 'secret' })
  expect(document.getElementById('listrr_validated_at').value).not.toBe('')
  document.getElementById('listrr_apikey').dispatchEvent(new Event('input'))
  expect(document.getElementById('listrr_validated').value).toBe('false')
  expect(document.getElementById('listrr_validated_at').value).toBe('')
})
