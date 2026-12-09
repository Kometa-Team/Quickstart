/* ============================== */
/* Helpers for the config UI      */
/* ============================== */

// `loading` is the navigation-spinner helper defined in 000-base.js.
// 000-base.js is loaded as an ES module on every page (templates/000-base.html),
// so we import it directly here instead of relying on `window.loading`,
// which was retired in PR #1383 (chore/retire-jumpto-loading-shims).
import { loading } from './000-base.js'
import { nbspLeadingSpaces } from './modules/kometa/_util.js'

function toggleConfigInput (selectElement) {
  const box = document.getElementById('newConfigInput')
  if (!box) return

  const adding = selectElement.value === 'add_config'
  box.classList.toggle('d-none', !adding)

  if (!adding) {
    const input = document.getElementById('newConfigName')
    if (input) removeValidationMessages(input)
  }
}

function applyValidationStyles (inputElement, type, message) {
  removeValidationMessages(inputElement)
  let iconHTML = ''
  if (type === 'error') {
    inputElement.classList.add('is-invalid')
    inputElement.style.border = '1px solid #dc3545'
    const msg = message || 'Name already exists. Pick from dropdown instead?'
    iconHTML = `<div class="invalid-feedback"><i class="bi bi-exclamation-triangle-fill text-danger"></i> ${msg}</div>`
  } else if (type === 'success') {
    inputElement.classList.add('is-valid')
    inputElement.style.border = '1px solid #28a745'
    const msg = message || 'Name is available'
    iconHTML = `<div class="valid-feedback"><i class="bi bi-check-circle-fill text-success"></i> ${msg}</div>`
  }
  inputElement.insertAdjacentHTML('afterend', iconHTML)
}

function removeValidationMessages (inputElement) {
  inputElement.classList.remove('is-invalid', 'is-valid')
  inputElement.style.border = ''
  const feedback = inputElement.parentElement.querySelector('.invalid-feedback, .valid-feedback')
  if (feedback) feedback.remove()
}

function sanitizeConfigName (value) {
  return String(value || '').toLowerCase().replace(/[^a-z0-9_]/g, '')
}

function setIconOnlyButton (button, iconClasses) {
  if (!button) return
  const icon = document.createElement('i')
  icon.className = iconClasses
  button.replaceChildren(icon)
}

function setButtonIconAndText (button, iconClasses, text) {
  if (!button) return
  const icon = document.createElement('i')
  icon.className = iconClasses
  button.replaceChildren(icon, document.createTextNode(` ${text}`))
}

function setButtonSpinner (button, text) {
  if (!button) return
  const spinner = document.createElement('span')
  spinner.className = 'spinner-border spinner-border-sm me-2'
  spinner.setAttribute('role', 'status')
  spinner.setAttribute('aria-hidden', 'true')
  button.replaceChildren(spinner, document.createTextNode(` ${text}`))
}

/* ============================== */
/* Main page logic                */
/* ============================== */

document.addEventListener('DOMContentLoaded', function () {
  const configSwitchSelect = document.getElementById('configSwitchSelect')
  const configSelector = document.getElementById('configSelector')
  const activeConfigInput = document.getElementById('qs-active-config-input')
  const startStepLinks = Array.from(document.querySelectorAll('.qs-start-step-link[href^="/step/"]'))
  const newConfigInput = document.getElementById('newConfigName')
  const saveConfigRow = document.getElementById('saveConfigRow')
  const saveConfigButton = document.getElementById('saveConfigButton')
  const resetConfigButton = document.getElementById('resetConfigButton')
  const deleteConfigButton = document.getElementById('deleteConfigButton')
  const renameConfigButton = document.getElementById('renameConfigButton')
  const confirmConfigActionButton = document.getElementById('confirmConfigAction')
  const bulkDeleteModalEl = document.getElementById('bulkDeleteModal')
  const bulkDeleteList = document.getElementById('bulkDeleteList')
  const bulkDeleteSelectAll = document.getElementById('bulkDeleteSelectAll')
  const bulkDeleteCount = document.getElementById('bulkDeleteCount')
  const confirmBulkDeleteButton = document.getElementById('confirmBulkDeleteButton')
  const orphanedArtifactsModalEl = document.getElementById('orphanedArtifactsModal')
  const orphanedArtifactsList = document.getElementById('orphanedArtifactsList')
  const orphanedArtifactsSelectAll = document.getElementById('orphanedArtifactsSelectAll')
  const orphanedArtifactsCount = document.getElementById('orphanedArtifactsCount')
  const orphanedArtifactsStatus = document.getElementById('orphanedArtifactsStatus')
  const orphanedArtifactsSuccess = document.getElementById('orphanedArtifactsSuccess')
  const orphanedArtifactsError = document.getElementById('orphanedArtifactsError')
  const cancelOrphanedArtifactsDelete = document.getElementById('cancelOrphanedArtifactsDelete')
  const confirmOrphanedArtifactsDelete = document.getElementById('confirmOrphanedArtifactsDelete')
  const orphanedArtifactsRestoreModalEl = document.getElementById('orphanedArtifactsRestoreModal')
  const orphanedArtifactsRestoreList = document.getElementById('orphanedArtifactsRestoreList')
  const orphanedArtifactsRestoreStatus = document.getElementById('orphanedArtifactsRestoreStatus')
  const orphanedArtifactsRestoreSuccess = document.getElementById('orphanedArtifactsRestoreSuccess')
  const orphanedArtifactsRestoreError = document.getElementById('orphanedArtifactsRestoreError')
  const cancelOrphanedArtifactsRestore = document.getElementById('cancelOrphanedArtifactsRestore')
  const confirmOrphanedArtifactsRestore = document.getElementById('confirmOrphanedArtifactsRestore')
  const configActionModalElement = document.getElementById('configActionModal')
  const renameConfigModalEl = document.getElementById('renameConfigModal')
  const renameConfigCurrentName = document.getElementById('renameConfigCurrentName')
  const renameConfigNewName = document.getElementById('renameConfigNewName')
  const renameConfigError = document.getElementById('renameConfigError')
  const confirmRenameConfig = document.getElementById('confirmRenameConfig')
  const duplicateConfigButton = document.getElementById('duplicateConfigButton')
  const duplicateConfigModalEl = document.getElementById('duplicateConfigModal')
  const duplicateConfigSource = document.getElementById('duplicateConfigSource')
  const duplicateConfigNewName = document.getElementById('duplicateConfigNewName')
  const duplicateConfigError = document.getElementById('duplicateConfigError')
  const confirmDuplicateConfig = document.getElementById('confirmDuplicateConfig')
  const importConfigModalEl = document.getElementById('importConfigModal')
  const importConfigFile = document.getElementById('importConfigFile')
  const importConfigName = document.getElementById('importConfigName')
  const importModeNew = document.getElementById('importModeNew')
  const importModeMerge = document.getElementById('importModeMerge')

  startStepLinks.forEach((link) => {
    if (link.dataset.qsStartNavBound === '1') return
    link.dataset.qsStartNavBound = '1'
    link.addEventListener('click', (event) => {
      const href = String(link.getAttribute('href') || '').trim()
      if (!href || !href.startsWith('/step/')) return
      event.preventDefault()
      const targetLabel = String(link.dataset.qsTargetLabel || link.textContent || '').trim()
      // `loading` is imported from 000-base.js at the top of this file.
      // The previous `window.showNavigationLoadingOverlay` fallback is
      // still reachable via the window shim (kept in 000-base.js); we
      // route through `loading()` first because it composes both the
      // overlay AND the per-button spinner-state plumbing, while the
      // overlay fallback is overlay-only.
      loading('jump', targetLabel)
      window.setTimeout(() => {
        window.location.assign(href)
      }, 60)
    })
  })
  const importMergeBaseSection = document.getElementById('importMergeBaseSection')
  const importMergeBaseConfig = document.getElementById('importMergeBaseConfig')
  const importPlexCredentials = document.getElementById('importPlexCredentials')
  const importPlexUrl = document.getElementById('importPlexUrl')
  const importPlexToken = document.getElementById('importPlexToken')
  const importPlexTokenToggle = document.getElementById('importPlexTokenToggle')
  const importTmdbCredentials = document.getElementById('importTmdbCredentials')
  const importTmdbApiKey = document.getElementById('importTmdbApiKey')
  const importTmdbApiKeyToggle = document.getElementById('importTmdbApiKeyToggle')
  const importConfigError = document.getElementById('importConfigError')
  const previewImportButton = document.getElementById('previewImportButton')
  const confirmImportButton = document.getElementById('confirmImportButton')
  const importPreviewSection = document.getElementById('importPreviewSection')
  const importSummary = document.getElementById('importSummary')
  const importReport = document.getElementById('importReport')
  const downloadImportReport = document.getElementById('downloadImportReport')
  const importMergeSection = document.getElementById('importMergeSection')
  const importMergeSectionList = document.getElementById('importMergeSectionList')
  const importMergeSelectAll = document.getElementById('importMergeSelectAll')
  const importMergeSelectNone = document.getElementById('importMergeSelectNone')
  const importLibraryMappingSection = document.getElementById('importLibraryMappingSection')
  const importLibraryMappingList = document.getElementById('importLibraryMappingList')
  const importMappingNote = document.getElementById('importMappingNote')
  const importReportFilters = document.getElementById('importReportFilters')
  let configActionModal = null
  if (configActionModalElement) configActionModal = new bootstrap.Modal(configActionModalElement)

  let currentAction = ''
  let orphanedRestoreTarget = ''
  let importToken = null
  let importReportHeader = ''
  let importCacheWarning = ''
  let importReportBody = ''
  let importReportFilter = 'all'
  let importNeedsPlexCredentials = false
  let importNeedsTmdbCredentials = false
  let importConfirmInFlight = false

  if (importPlexTokenToggle && importPlexToken) {
    if (!importPlexToken.value.trim()) {
      importPlexToken.setAttribute('type', 'text')
      setIconOnlyButton(importPlexTokenToggle, 'bi bi-eye-slash')
    }
    importPlexTokenToggle.addEventListener('click', () => {
      const isPassword = importPlexToken.getAttribute('type') === 'password'
      importPlexToken.setAttribute('type', isPassword ? 'text' : 'password')
      setIconOnlyButton(importPlexTokenToggle, isPassword ? 'bi bi-eye-slash' : 'bi bi-eye')
    })
  }

  if (importTmdbApiKeyToggle && importTmdbApiKey) {
    if (!importTmdbApiKey.value.trim()) {
      importTmdbApiKey.setAttribute('type', 'text')
      setIconOnlyButton(importTmdbApiKeyToggle, 'bi bi-eye-slash')
    }
    importTmdbApiKeyToggle.addEventListener('click', () => {
      const isPassword = importTmdbApiKey.getAttribute('type') === 'password'
      importTmdbApiKey.setAttribute('type', isPassword ? 'text' : 'password')
      setIconOnlyButton(importTmdbApiKeyToggle, isPassword ? 'bi bi-eye-slash' : 'bi bi-eye')
    })
  }

  const kometaInstallSettings = document.getElementById('start-kometa-install-settings')
  const kometaInstallSaveButton = document.getElementById('start-kometa-install-save')
  const kometaInstallStatus = document.getElementById('start-kometa-install-status')
  const kometaInstallMessage = document.getElementById('start-kometa-install-message')
  const kometaNightlyWarning = document.getElementById('start-kometa-nightly-warning')
  const kometaExistingRootWrap = document.getElementById('start-kometa-existing-root-wrap')
  const kometaExistingRootInput = document.getElementById('start-kometa-existing-root')
  const kometaExternalConfigWrap = document.getElementById('start-kometa-external-config-wrap')
  const kometaExternalConfigInput = document.getElementById('start-kometa-external-config-root')
  const kometaExternalLogWrap = document.getElementById('start-kometa-external-log-wrap')
  const kometaExternalLogInput = document.getElementById('start-kometa-external-log-root')
  const kometaExternalDrawbacks = document.getElementById('start-kometa-external-drawbacks')
  const kometaActiveRoot = document.getElementById('start-kometa-active-root')
  const kometaActiveConfig = document.getElementById('start-kometa-active-config')
  const kometaActiveLog = document.getElementById('start-kometa-active-log')
  const kometaModePill = document.getElementById('qs-kometa-mode-pill')
  const kometaModePillBadge = document.getElementById('qs-kometa-mode-pill-badge')

  function getStartKometaInstallMode () {
    const selected = document.querySelector('input[name="start-kometa-install-mode"]:checked')
    return selected ? String(selected.value || '').trim().toLowerCase() : 'managed'
  }

  function syncStartKometaModePill () {
    if (!kometaModePillBadge) return
    const mode = getStartKometaInstallMode()
    let label = 'Managed'
    let title = 'Kometa mode: Quickstart-managed install'
    kometaModePillBadge.classList.remove('text-bg-success', 'text-bg-info', 'text-bg-warning', 'text-dark')

    if (mode === 'existing') {
      label = 'Existing'
      title = 'Kometa mode: Existing direct install'
      kometaModePillBadge.classList.add('text-bg-info', 'text-dark')
    } else if (mode === 'external') {
      label = 'External'
      title = 'Kometa mode: External/containerized config+logs'
      kometaModePillBadge.classList.add('text-bg-warning', 'text-dark')
    } else {
      kometaModePillBadge.classList.add('text-bg-success')
    }

    kometaModePillBadge.innerHTML = `<i class="bi bi-diagram-3 me-1"></i> Kometa: ${label}`
    if (kometaModePill) {
      kometaModePill.setAttribute('title', title)
    }
  }

  function syncStartKometaNightlyWarning () {
    if (!kometaNightlyWarning || !kometaInstallSettings) return
    const mode = getStartKometaInstallMode()
    const persisted = getPersistedStartKometaInstallChoice()
    const current = getCurrentStartKometaInstallChoice()
    const selectedRuntimeChanged = current.mode !== persisted.mode ||
      (current.mode === 'existing' && current.existingRoot !== persisted.existingRoot)
    const detected = String(kometaInstallSettings.dataset.detectedBranch || '').trim().toLowerCase()
    const showWarning = !selectedRuntimeChanged && mode !== 'external' && detected === 'nightly'
    kometaNightlyWarning.classList.toggle('d-none', !showWarning)
    if (!showWarning) return
    const action = mode === 'existing'
      ? 'Switch this existing install to develop or master outside Quickstart.'
      : 'Use Update Kometa to finish migrating its branch metadata to develop, or select master.'
    kometaNightlyWarning.textContent = `Retired Kometa branch detected: this install reports nightly. Quickstart will treat it as develop. ${action}`
  }
  function syncStartKometaInstallUi () {
    if (!kometaInstallSettings) return
    const mode = getStartKometaInstallMode()
    const isExisting = mode === 'existing'
    const isExternal = mode === 'external'
    if (kometaExistingRootWrap) {
      kometaExistingRootWrap.classList.toggle('d-none', !isExisting)
    }
    if (kometaExternalConfigWrap) {
      kometaExternalConfigWrap.classList.toggle('d-none', !isExternal)
    }
    if (kometaExternalLogWrap) {
      kometaExternalLogWrap.classList.toggle('d-none', !isExternal)
    }
    if (kometaExternalDrawbacks) {
      kometaExternalDrawbacks.classList.toggle('d-none', !isExternal)
    }
    if (kometaInstallMessage) {
      if (isExisting) {
        kometaInstallMessage.textContent = 'Quickstart will only use the existing direct Kometa install if that root is visible from this environment.'
      } else if (isExternal) {
        kometaInstallMessage.textContent = 'Quickstart will sync generated config and optional logs for an external/containerized Kometa, but it will not launch or update that runtime directly.'
      } else {
        kometaInstallMessage.textContent = 'Quickstart will create and manage its own Kometa install inside this workspace.'
      }
    }
    syncStartKometaModePill()
    syncStartKometaNightlyWarning()
  }

  function normalizeKometaPathInput (value) {
    return String(value || '').trim()
  }

  function getPersistedStartKometaInstallChoice () {
    if (!kometaInstallSettings) {
      return {
        mode: 'managed',
        existingRoot: '',
        externalConfigRoot: '',
        externalLogRoot: ''
      }
    }
    return {
      mode: String(kometaInstallSettings.dataset.installMode || 'managed').trim().toLowerCase() || 'managed',
      existingRoot: normalizeKometaPathInput(kometaInstallSettings.dataset.existingRoot),
      externalConfigRoot: normalizeKometaPathInput(kometaInstallSettings.dataset.externalConfigRoot),
      externalLogRoot: normalizeKometaPathInput(kometaInstallSettings.dataset.externalLogRoot)
    }
  }

  function getCurrentStartKometaInstallChoice () {
    return {
      mode: getStartKometaInstallMode(),
      existingRoot: normalizeKometaPathInput(kometaExistingRootInput ? kometaExistingRootInput.value : ''),
      externalConfigRoot: normalizeKometaPathInput(kometaExternalConfigInput ? kometaExternalConfigInput.value : ''),
      externalLogRoot: normalizeKometaPathInput(kometaExternalLogInput ? kometaExternalLogInput.value : '')
    }
  }

  function isStartKometaInstallChoiceDirty () {
    const persisted = getPersistedStartKometaInstallChoice()
    const current = getCurrentStartKometaInstallChoice()
    if (current.mode !== persisted.mode) return true
    if (current.mode === 'existing') return current.existingRoot !== persisted.existingRoot
    if (current.mode === 'external') {
      return current.externalConfigRoot !== persisted.externalConfigRoot || current.externalLogRoot !== persisted.externalLogRoot
    }
    return false
  }

  function syncStartKometaInstallSaveState (options = {}) {
    if (!kometaInstallSaveButton) return
    const forceDisabled = options.forceDisabled === true
    const hasUnsavedChanges = isStartKometaInstallChoiceDirty()
    const disabled = forceDisabled || !hasUnsavedChanges
    kometaInstallSaveButton.disabled = disabled
    kometaInstallSaveButton.classList.remove('btn-success', 'btn-secondary')
    kometaInstallSaveButton.classList.add(disabled ? 'btn-secondary' : 'btn-success')
    if (kometaInstallStatus && !options.preserveStatusText) {
      kometaInstallStatus.textContent = options.statusText !== undefined
        ? options.statusText
        : (hasUnsavedChanges ? 'Unsaved changes.' : 'Saved.')
    }
  }

  async function saveStartKometaInstallChoice () {
    if (!kometaInstallSettings || !kometaInstallSaveButton) return
    const mode = getStartKometaInstallMode()
    const existingRoot = kometaExistingRootInput ? kometaExistingRootInput.value.trim() : ''
    const externalConfigRoot = kometaExternalConfigInput ? kometaExternalConfigInput.value.trim() : ''
    const externalLogRoot = kometaExternalLogInput ? kometaExternalLogInput.value.trim() : ''
    const configName = window.pageInfo && window.pageInfo.config_name ? window.pageInfo.config_name : ''

    kometaInstallSaveButton.disabled = true
    kometaInstallSaveButton.classList.remove('btn-success')
    kometaInstallSaveButton.classList.add('btn-secondary')
    if (kometaInstallStatus) kometaInstallStatus.textContent = 'Saving...'

    try {
      const res = await fetch('/save-kometa-install-mode', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          config_name: configName,
          install_mode: mode,
          existing_root: existingRoot,
          external_config_root: externalConfigRoot,
          external_log_root: externalLogRoot
        })
      })
      const data = await res.json()
      if (!res.ok || !data.success) {
        throw new Error(data.error || data.message || 'Unable to save the Kometa choice.')
      }
      kometaInstallSettings.dataset.installMode = data.install_mode || mode
      kometaInstallSettings.dataset.existingRoot = normalizeKometaPathInput(data.existing_root)
      kometaInstallSettings.dataset.externalConfigRoot = normalizeKometaPathInput(data.external_config_root)
      kometaInstallSettings.dataset.externalLogRoot = normalizeKometaPathInput(data.external_log_root)
      kometaInstallSettings.dataset.selectedRoot = data.kometa_primary_path_display || data.kometa_config_dir_display || data.kometa_root_display || data.kometa_root || ''
      kometaInstallSettings.dataset.detectedBranch = data.kometa_detected_branch || ''
      kometaInstallSettings.dataset.effectiveBranch = data.kometa_effective_branch || ''
      if (window.pageInfo) {
        window.pageInfo.kometa_install_mode = data.install_mode || mode
        window.pageInfo.kometa_existing_root = normalizeKometaPathInput(data.existing_root)
        window.pageInfo.kometa_external_config_root = normalizeKometaPathInput(data.external_config_root)
        window.pageInfo.kometa_external_log_root = normalizeKometaPathInput(data.external_log_root)
      }
      if (kometaActiveRoot) {
        kometaActiveRoot.textContent = data.kometa_primary_path_display || data.kometa_config_dir_display || data.kometa_root_display || data.kometa_root || ''
      }
      if (kometaActiveConfig) {
        kometaActiveConfig.textContent = data.kometa_config_dir_display || data.kometa_config_dir || ''
      }
      if (kometaActiveLog) {
        kometaActiveLog.textContent = data.kometa_log_dir_display || data.kometa_log_dir || ''
      }
      if (kometaInstallMessage) {
        kometaInstallMessage.textContent = data.message || 'Kometa choice saved.'
      }
      syncStartKometaModePill()
      syncStartKometaNightlyWarning()
      syncStartKometaInstallSaveState({ statusText: 'Saved.' })
      if (typeof showToast === 'function') {
        showToast('success', data.message || 'Kometa choice saved.')
      }
    } catch (err) {
      syncStartKometaInstallSaveState({ statusText: 'Save failed.' })
      if (typeof showToast === 'function') {
        showToast('error', err.message || 'Unable to save the Kometa choice.')
      }
    }
  }

  if (kometaInstallSettings) {
    document.querySelectorAll('input[name="start-kometa-install-mode"]').forEach((radio) => {
      radio.addEventListener('change', () => {
        syncStartKometaInstallUi()
        syncStartKometaInstallSaveState()
      })
    })
    ;[kometaExistingRootInput, kometaExternalConfigInput, kometaExternalLogInput].forEach((input) => {
      if (!input) return
      input.addEventListener('input', () => {
        syncStartKometaInstallSaveState()
      })
      input.addEventListener('change', () => {
        syncStartKometaInstallSaveState()
      })
    })
    if (kometaInstallSaveButton) {
      kometaInstallSaveButton.addEventListener('click', saveStartKometaInstallChoice)
    }
    syncStartKometaInstallUi()
    syncStartKometaInstallSaveState({ statusText: 'Saved.' })
  }

  function updateButtonState () {
    if (!configSelector) return
    const isAddConfig = configSelector.value === 'add_config'
    const onlyAddConfigAvailable = configSelector.options.length === 1 && isAddConfig

    resetConfigButton.disabled = isAddConfig
    if (deleteConfigButton) deleteConfigButton.disabled = isAddConfig
    if (renameConfigButton) renameConfigButton.disabled = isAddConfig
    if (duplicateConfigButton) duplicateConfigButton.disabled = getAvailableConfigs().length === 0

    const box = document.getElementById('newConfigInput')
    if (box) box.classList.toggle('d-none', !(isAddConfig || onlyAddConfigAvailable))

    const showSave = isAddConfig || onlyAddConfigAvailable
    if (saveConfigRow) saveConfigRow.classList.toggle('d-none', !showSave)

    if (saveConfigButton) {
      const proposed = sanitizeConfigName((newConfigInput && newConfigInput.value) || '').trim()
      saveConfigButton.disabled = !showSave || !proposed
    }
  }

  function updateConfigBadge (name) {
    if (!name) return
    document.querySelectorAll('.qs-config-switch-trigger[data-current]').forEach((badgeBtn) => {
      badgeBtn.dataset.current = name
    })
    document.querySelectorAll('.qs-main-page-meta-value').forEach((label) => {
      label.textContent = name
    })
  }

  function updateHeaderConfigName (name) {
    if (!name) return
    document.querySelectorAll('.qs-main-page-meta-value').forEach((node) => {
      node.textContent = name
    })
  }

  function getConfigAdminSelectors () {
    return [configSelector, configSwitchSelect].filter(Boolean)
  }

  function upsertConfigOption (name) {
    if (!name) return null
    const selectors = getConfigAdminSelectors()
    let createdOption = null

    selectors.forEach((select) => {
      const existing = Array.from(select.options).find(option => option.value === name)
      if (existing) {
        if (!createdOption) createdOption = existing
        return
      }

      const option = document.createElement('option')
      option.value = name
      option.textContent = name
      select.appendChild(option)
      if (!createdOption) createdOption = option
    })

    return createdOption
  }

  function setSelectedConfigOption (name) {
    if (!name) return
    if (activeConfigInput) {
      activeConfigInput.value = name
    }
    if (configSelector) {
      configSelector.value = name
    }
    if (configSwitchSelect) {
      configSwitchSelect.value = name
    }
  }

  function removeConfigOption (name) {
    if (!name) return
    getConfigAdminSelectors().forEach((select) => {
      const optionToRemove = select.querySelector(`option[value="${name}"]`)
      if (optionToRemove) optionToRemove.remove()
    })
  }

  function refreshWorkspaceStatusNow () {
    if (window.QSWorkspaceStatus && typeof window.QSWorkspaceStatus.refresh === 'function') {
      window.QSWorkspaceStatus.refresh({ immediate: true })
    }
    document.dispatchEvent(new CustomEvent('qs:workspace-data-changed', { detail: { source: 'start-config-activate', delayMs: 0 } }))
  }

  function applyActiveConfigUi (name) {
    if (!name) return
    if (window.pageInfo) window.pageInfo.config_name = name
    updateConfigBadge(name)
    updateHeaderConfigName(name)
    upsertConfigOption(name)
    setSelectedConfigOption(name)
    updateButtonState()
    refreshWorkspaceStatusNow()
  }

  window.qsApplyActiveConfigUi = applyActiveConfigUi

  async function activateConfig (name) {
    const normalized = sanitizeConfigName(name)
    if (!normalized) {
      throw new Error('Please enter a valid config name.')
    }
    const res = await fetch('/activate-config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: normalized })
    })
    const data = await res.json()
    if (!res.ok || !data.success) {
      throw new Error(data.message || 'Failed to activate config.')
    }
    return data
  }

  updateButtonState()
  if (configSelector) {
    configSelector.addEventListener('change', () => {
      toggleConfigInput(configSelector)
      updateButtonState()
    })
  }

  document.querySelectorAll('[data-action]').forEach(button => {
    button.addEventListener('click', function () {
      currentAction = this.dataset.action
      const selectedConfig = configSelector.value
      if (!selectedConfig || selectedConfig === 'add_config') {
        showToast('error', 'Please select a valid config.')
        return
      }
      const modalTitle = document.getElementById('configActionModalLabel')
      const modalBody = document.getElementById('configActionModalBody')
      if (!modalTitle || !modalBody) return
      if (currentAction === 'reset') {
        modalTitle.textContent = 'Reset Config'
        modalBody.textContent = `Are you sure you want to reset "${selectedConfig}"? This will wipe all settings, but keep the config available.`
      } else if (currentAction === 'delete') {
        modalTitle.textContent = 'Delete Configs'
        modalBody.textContent = `Are you sure you want to delete "${selectedConfig}" permanently? This action cannot be undone.`
      }
    })
  })

  function getAvailableConfigs () {
    const sourceSelect = configSelector || configSwitchSelect
    if (!sourceSelect) return []
    const names = Array.from(sourceSelect.options)
      .map(option => option.value)
      .filter(value => value && value !== 'add_config')
    return Array.from(new Set(names))
  }

  function updateBulkDeleteState () {
    if (!bulkDeleteList || !confirmBulkDeleteButton) return
    const allBoxes = bulkDeleteList.querySelectorAll('.bulk-delete-checkbox')
    const checked = bulkDeleteList.querySelectorAll('.bulk-delete-checkbox:checked')

    if (bulkDeleteCount) bulkDeleteCount.textContent = String(checked.length)
    confirmBulkDeleteButton.disabled = checked.length === 0

    if (bulkDeleteSelectAll) {
      bulkDeleteSelectAll.checked = allBoxes.length > 0 && checked.length === allBoxes.length
      bulkDeleteSelectAll.indeterminate = checked.length > 0 && checked.length < allBoxes.length
    }
  }

  function buildBulkDeleteRow (name, isCurrent, index) {
    const row = document.createElement('div')
    row.className = 'form-check bulk-delete-item'

    const input = document.createElement('input')
    input.type = 'checkbox'
    input.className = 'form-check-input bulk-delete-checkbox'
    input.value = name
    input.id = `bulk-delete-${index}-${name.replace(/[^a-zA-Z0-9_-]/g, '_')}`
    input.addEventListener('change', updateBulkDeleteState)

    const label = document.createElement('label')
    label.className = 'form-check-label'
    label.setAttribute('for', input.id)
    label.textContent = name

    if (isCurrent) {
      const badge = document.createElement('span')
      badge.className = 'badge bg-secondary ms-2'
      badge.textContent = 'current'
      label.appendChild(badge)
    }

    row.appendChild(input)
    row.appendChild(label)
    return row
  }

  function setOrphanedArtifactsError (message) {
    setInlineAlert(orphanedArtifactsError, message)
  }

  function setOrphanedArtifactsRestoreError (message) {
    setInlineAlert(orphanedArtifactsRestoreError, message)
  }

  function setInlineAlert (element, message) {
    if (!element) return
    if (!message) {
      element.classList.add('d-none')
      element.textContent = ''
      return
    }
    element.classList.remove('d-none')
    element.textContent = message
  }

  function setOrphanedArtifactsBusy (isBusy) {
    if (confirmOrphanedArtifactsDelete) confirmOrphanedArtifactsDelete.disabled = isBusy || confirmOrphanedArtifactsDelete.disabled
    if (cancelOrphanedArtifactsDelete) cancelOrphanedArtifactsDelete.disabled = isBusy
    if (orphanedArtifactsSelectAll) orphanedArtifactsSelectAll.disabled = isBusy || orphanedArtifactsSelectAll.disabled
    if (orphanedArtifactsModalEl) {
      orphanedArtifactsModalEl.querySelectorAll('.btn-close, .orphaned-artifact-checkbox, .orphaned-artifact-restore')
        .forEach(el => { el.disabled = isBusy })
    }
    if (!isBusy) updateOrphanedArtifactsState()
  }

  function setOrphanedArtifactsRestoreBusy (isBusy) {
    if (confirmOrphanedArtifactsRestore) confirmOrphanedArtifactsRestore.disabled = isBusy || confirmOrphanedArtifactsRestore.disabled
    if (cancelOrphanedArtifactsRestore) cancelOrphanedArtifactsRestore.disabled = isBusy
    if (orphanedArtifactsRestoreModalEl) {
      orphanedArtifactsRestoreModalEl.querySelectorAll('.btn-close, .orphaned-artifact-version-radio')
        .forEach(el => { el.disabled = isBusy })
    }
    if (!isBusy) updateOrphanedArtifactsRestoreState()
  }

  function updateOrphanedArtifactsState () {
    if (!orphanedArtifactsList || !confirmOrphanedArtifactsDelete) return
    const allBoxes = orphanedArtifactsList.querySelectorAll('.orphaned-artifact-checkbox')
    const checked = orphanedArtifactsList.querySelectorAll('.orphaned-artifact-checkbox:checked')

    if (orphanedArtifactsCount) orphanedArtifactsCount.textContent = String(checked.length)
    confirmOrphanedArtifactsDelete.disabled = checked.length === 0

    if (orphanedArtifactsSelectAll) {
      orphanedArtifactsSelectAll.checked = allBoxes.length > 0 && checked.length === allBoxes.length
      orphanedArtifactsSelectAll.indeterminate = checked.length > 0 && checked.length < allBoxes.length
      orphanedArtifactsSelectAll.disabled = allBoxes.length === 0
    }
  }

  function buildArtifactBadge (text, className) {
    const badge = document.createElement('span')
    badge.className = `badge ${className}`
    badge.textContent = text
    return badge
  }

  function buildOrphanedArtifactRow (item, index) {
    const row = document.createElement('div')
    row.className = 'form-check bulk-delete-item orphaned-artifact-item'

    const input = document.createElement('input')
    input.type = 'checkbox'
    input.className = 'form-check-input orphaned-artifact-checkbox'
    input.value = item.name
    input.id = `orphaned-artifact-${index}-${String(item.name || '').replace(/[^a-zA-Z0-9_-]/g, '_')}`
    input.addEventListener('change', updateOrphanedArtifactsState)

    const label = document.createElement('label')
    label.className = 'form-check-label orphaned-artifact-label'
    label.setAttribute('for', input.id)

    const titleRow = document.createElement('div')
    titleRow.className = 'd-flex flex-wrap align-items-center gap-2'

    const title = document.createElement('span')
    title.className = 'fw-semibold'
    title.textContent = item.name
    titleRow.appendChild(title)

    if (item.has_current_file) titleRow.appendChild(buildArtifactBadge('current yaml', 'bg-primary-subtle text-primary-emphasis'))
    if (item.has_kometa_copy) titleRow.appendChild(buildArtifactBadge('kometa copy', 'bg-info-subtle text-info-emphasis'))
    if (item.has_archive_dir) {
      const archiveText = item.archive_count === 1 ? '1 archive' : `${item.archive_count} archives`
      titleRow.appendChild(buildArtifactBadge(archiveText, 'bg-warning-subtle text-warning-emphasis'))
    }

    const meta = document.createElement('div')
    meta.className = 'small text-muted mt-1 orphaned-artifact-meta'
    meta.textContent = Array.isArray(item.paths) && item.paths.length
      ? item.paths.join(' • ')
      : 'No filesystem paths reported.'

    const actions = document.createElement('div')
    actions.className = 'mt-2'
    const restoreButton = document.createElement('button')
    restoreButton.type = 'button'
    restoreButton.className = 'btn btn-sm btn-outline-primary orphaned-artifact-restore'
    restoreButton.dataset.name = item.name
    restoreButton.textContent = 'Restore...'
    actions.appendChild(restoreButton)

    label.appendChild(titleRow)
    label.appendChild(meta)
    label.appendChild(actions)
    row.appendChild(input)
    row.appendChild(label)
    return row
  }

  function updateOrphanedArtifactsRestoreState () {
    if (!confirmOrphanedArtifactsRestore || !orphanedArtifactsRestoreList) return
    const selected = orphanedArtifactsRestoreList.querySelector('.orphaned-artifact-version-radio:checked')
    confirmOrphanedArtifactsRestore.disabled = !selected
  }

  function buildOrphanedArtifactVersionRow (item, index) {
    const row = document.createElement('div')
    row.className = 'form-check bulk-delete-item orphaned-artifact-version-item'

    const input = document.createElement('input')
    input.type = 'radio'
    input.name = 'orphanedArtifactVersion'
    input.className = 'form-check-input orphaned-artifact-version-radio'
    input.value = item.path
    input.id = `orphaned-artifact-version-${index}`
    if (index === 0) input.checked = true
    input.addEventListener('change', updateOrphanedArtifactsRestoreState)

    const label = document.createElement('label')
    label.className = 'form-check-label orphaned-artifact-label'
    label.setAttribute('for', input.id)

    const titleRow = document.createElement('div')
    titleRow.className = 'd-flex flex-wrap align-items-center gap-2'

    const title = document.createElement('span')
    title.className = 'fw-semibold'
    title.textContent = item.kind === 'current' ? 'Current saved config' : item.filename
    titleRow.appendChild(title)
    titleRow.appendChild(buildArtifactBadge(item.kind === 'current' ? 'current' : 'archive', item.kind === 'current' ? 'bg-primary-subtle text-primary-emphasis' : 'bg-warning-subtle text-warning-emphasis'))

    const meta = document.createElement('div')
    meta.className = 'small text-muted mt-1 orphaned-artifact-meta'
    const sizeLabel = Number.isFinite(item.size) ? `${item.size} bytes` : 'size unavailable'
    meta.textContent = `${item.modified_at || 'unknown time'} • ${sizeLabel} • ${item.path}`

    label.appendChild(titleRow)
    label.appendChild(meta)
    row.appendChild(input)
    row.appendChild(label)
    return row
  }

  async function openOrphanedArtifactsRestore (name) {
    if (!orphanedArtifactsRestoreModalEl || !orphanedArtifactsRestoreList) return
    orphanedRestoreTarget = String(name || '').trim()
    if (!orphanedRestoreTarget) return
    setInlineAlert(orphanedArtifactsRestoreStatus, '')
    setInlineAlert(orphanedArtifactsRestoreSuccess, '')
    setOrphanedArtifactsRestoreError('')
    orphanedArtifactsRestoreList.replaceChildren()
    if (confirmOrphanedArtifactsRestore) {
      confirmOrphanedArtifactsRestore.disabled = true
      confirmOrphanedArtifactsRestore.textContent = 'Restore Selected Version'
    }
    if (cancelOrphanedArtifactsRestore) cancelOrphanedArtifactsRestore.disabled = false
    orphanedArtifactsRestoreModalEl.querySelectorAll('.btn-close').forEach(el => { el.disabled = false })

    const title = document.getElementById('orphanedArtifactsRestoreModalLabel')
    if (title) title.innerHTML = `<i class="bi bi-arrow-counterclockwise me-2"></i>Restore ${orphanedRestoreTarget}`

    // Local element name `loadingMsg` (not `loading`) to avoid shadowing
    // the `loading` spinner function imported from 000-base.js.
    const loadingMsg = document.createElement('div')
    loadingMsg.className = 'small text-muted'
    loadingMsg.textContent = 'Loading saved versions...'
    orphanedArtifactsRestoreList.appendChild(loadingMsg)

    const modal = bootstrap.Modal.getOrCreateInstance(orphanedArtifactsRestoreModalEl)
    modal.show()

    try {
      const res = await fetch(`/orphaned-config-artifacts/versions?name=${encodeURIComponent(orphanedRestoreTarget)}`)
      const data = await res.json()
      if (!res.ok || !data.success) {
        throw new Error(data.message || 'Failed to load saved versions.')
      }
      orphanedArtifactsRestoreList.replaceChildren()
      const versions = Array.isArray(data.versions) ? data.versions : []
      if (!versions.length) {
        const empty = document.createElement('div')
        empty.className = 'small text-muted'
        empty.textContent = 'No saved versions were found for this config bundle.'
        orphanedArtifactsRestoreList.appendChild(empty)
        updateOrphanedArtifactsRestoreState()
        return
      }
      versions.forEach((item, index) => {
        orphanedArtifactsRestoreList.appendChild(buildOrphanedArtifactVersionRow(item, index))
      })
      updateOrphanedArtifactsRestoreState()
    } catch (err) {
      orphanedArtifactsRestoreList.replaceChildren()
      setOrphanedArtifactsRestoreError(err.message || 'Failed to load saved versions.')
      updateOrphanedArtifactsRestoreState()
    }
  }

  async function renderOrphanedArtifactsList () {
    if (!orphanedArtifactsList) return
    orphanedArtifactsList.replaceChildren()
    setInlineAlert(orphanedArtifactsStatus, '')
    setInlineAlert(orphanedArtifactsSuccess, '')
    setOrphanedArtifactsError('')
    if (confirmOrphanedArtifactsDelete) confirmOrphanedArtifactsDelete.textContent = 'Delete Selected'
    if (cancelOrphanedArtifactsDelete) cancelOrphanedArtifactsDelete.disabled = false
    if (orphanedArtifactsModalEl) {
      orphanedArtifactsModalEl.querySelectorAll('.btn-close').forEach(el => { el.disabled = false })
    }

    // Local element name `loadingMsg` (not `loading`) to avoid shadowing
    // the `loading` spinner function imported from 000-base.js.
    const loadingMsg = document.createElement('div')
    loadingMsg.className = 'small text-muted'
    loadingMsg.textContent = 'Scanning config storage...'
    orphanedArtifactsList.appendChild(loadingMsg)

    try {
      const res = await fetch('/orphaned-config-artifacts')
      const data = await res.json()
      if (!res.ok || !data.success) {
        throw new Error((data.errors && data.errors[0]) || data.message || 'Failed to inspect config storage.')
      }

      orphanedArtifactsList.replaceChildren()
      const items = Array.isArray(data.orphans) ? data.orphans : []
      if (!items.length) {
        const empty = document.createElement('div')
        empty.className = 'text-muted small'
        empty.textContent = 'No orphaned config bundles found.'
        orphanedArtifactsList.appendChild(empty)
        updateOrphanedArtifactsState()
        return
      }

      items.forEach((item, index) => {
        orphanedArtifactsList.appendChild(buildOrphanedArtifactRow(item, index))
      })
      updateOrphanedArtifactsState()
    } catch (err) {
      orphanedArtifactsList.replaceChildren()
      setOrphanedArtifactsError(err.message || 'Failed to inspect config storage.')
      updateOrphanedArtifactsState()
    }
  }

  function renderBulkDeleteList () {
    if (!bulkDeleteList) return
    bulkDeleteList.replaceChildren()

    const configs = getAvailableConfigs()
    if (!configs.length) {
      const empty = document.createElement('div')
      empty.className = 'text-muted small'
      empty.textContent = 'No saved configs found.'
      bulkDeleteList.appendChild(empty)
      if (bulkDeleteSelectAll) {
        bulkDeleteSelectAll.checked = false
        bulkDeleteSelectAll.indeterminate = false
        bulkDeleteSelectAll.disabled = true
      }
      updateBulkDeleteState()
      return
    }

    const currentConfig = window.pageInfo?.config_name || configSelector?.value
    configs.forEach((name, index) => {
      bulkDeleteList.appendChild(buildBulkDeleteRow(name, name === currentConfig, index))
    })

    if (bulkDeleteSelectAll) {
      bulkDeleteSelectAll.checked = false
      bulkDeleteSelectAll.indeterminate = false
      bulkDeleteSelectAll.disabled = false
    }
    updateBulkDeleteState()
  }

  if (bulkDeleteModalEl) {
    bulkDeleteModalEl.addEventListener('show.bs.modal', renderBulkDeleteList)
  }

  if (bulkDeleteSelectAll) {
    bulkDeleteSelectAll.addEventListener('change', () => {
      if (!bulkDeleteList) return
      const checkboxes = bulkDeleteList.querySelectorAll('.bulk-delete-checkbox')
      checkboxes.forEach(box => { box.checked = bulkDeleteSelectAll.checked })
      updateBulkDeleteState()
    })
  }

  if (confirmBulkDeleteButton) {
    confirmBulkDeleteButton.addEventListener('click', async () => {
      if (!bulkDeleteList) return
      const selected = Array.from(bulkDeleteList.querySelectorAll('.bulk-delete-checkbox:checked'))
        .map(box => box.value)
      if (!selected.length) {
        showToast('error', 'Select at least one config to delete.')
        return
      }

      confirmBulkDeleteButton.disabled = true
      const originalText = confirmBulkDeleteButton.textContent
      confirmBulkDeleteButton.textContent = 'Deleting...'

      try {
        const res = await fetch('/bulk-delete-configs', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ names: selected })
        })
        const data = await res.json()
        if (!res.ok || !data.success) {
          throw new Error(data.message || 'Failed to delete configs.')
        }
        showToast('success', `Deleted ${data.deleted.length} config(s).`)
        const modal = bootstrap.Modal.getInstance(bulkDeleteModalEl)
        if (modal) modal.hide()
        setTimeout(() => window.location.reload(), 1200)
      } catch (err) {
        confirmBulkDeleteButton.disabled = false
        confirmBulkDeleteButton.textContent = originalText
        showToast('error', err.message || 'Failed to delete configs.')
      }
    })
  }

  confirmConfigActionButton.addEventListener('click', function () {
    const selectedConfig = configSelector.value
    if (!selectedConfig || selectedConfig === 'add_config') {
      showToast('error', 'Please select a valid config.')
      return
    }
    if (currentAction === 'reset') {
      const body = new URLSearchParams({ name: selectedConfig })
      fetch('/clear_session', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body
      })
        .then(response => response.json().then(data => ({ ok: response.ok, data })))
        .then(({ ok, data }) => {
          if (ok && data.status === 'success') {
            showToast('success', data.message)
            setTimeout(() => window.location.reload(), 4500)
          } else {
            showToast('error', data.message || 'An unexpected error occurred.')
          }
        })
        .catch(() => {
          showToast('error', 'An unknown error occurred.')
        })
    } else if (currentAction === 'delete') {
      fetch(`/clear_data/${selectedConfig}`, { method: 'GET' })
        .then(response => {
          if (response.ok) return response.text()
          throw new Error('Failed to delete config.')
        })
        .then(() => {
          showToast('success', `Config '${selectedConfig}' deleted successfully.`)
          const nextOption = configSelector
            ? (configSelector.querySelector(`option[value="${selectedConfig}"]`)?.nextElementSibling ||
                configSelector.querySelector(`option[value="${selectedConfig}"]`)?.previousElementSibling)
            : null
          removeConfigOption(selectedConfig)
          if (nextOption && nextOption.value) {
            setSelectedConfigOption(nextOption.value)
          } else if (configSelector) {
            configSelector.value = 'add_config'
          }
          updateButtonState()
          if (configActionModal) configActionModal.hide()
        })
        .catch(error => {
          console.error('Error:', error)
          showToast('error', 'Failed to delete config.')
        })
    }
  })

  if (newConfigInput) {
    newConfigInput.addEventListener('input', function () {
      newConfigInput.value = sanitizeConfigName(newConfigInput.value)
      checkDuplicateConfigName()
      updateButtonState()
    })
    newConfigInput.addEventListener('keydown', function (event) {
      if (event.key !== 'Enter') return
      event.preventDefault()
      if (saveConfigButton && !saveConfigButton.disabled) {
        saveConfigButton.click()
      }
    })
  }

  if (orphanedArtifactsModalEl) {
    orphanedArtifactsModalEl.addEventListener('show.bs.modal', renderOrphanedArtifactsList)
  }

  if (orphanedArtifactsSelectAll) {
    orphanedArtifactsSelectAll.addEventListener('change', () => {
      if (!orphanedArtifactsList) return
      const checkboxes = orphanedArtifactsList.querySelectorAll('.orphaned-artifact-checkbox')
      checkboxes.forEach(box => { box.checked = orphanedArtifactsSelectAll.checked })
      updateOrphanedArtifactsState()
    })
  }

  if (confirmOrphanedArtifactsDelete) {
    confirmOrphanedArtifactsDelete.addEventListener('click', async () => {
      if (!orphanedArtifactsList) return
      const selected = Array.from(orphanedArtifactsList.querySelectorAll('.orphaned-artifact-checkbox:checked'))
        .map(box => box.value)
      if (!selected.length) {
        showToast('error', 'Select at least one orphaned config bundle to delete.')
        return
      }

      setInlineAlert(orphanedArtifactsSuccess, '')
      setOrphanedArtifactsError('')
      setInlineAlert(orphanedArtifactsStatus, `Deleting ${selected.length} orphaned config bundle(s)...`)
      setOrphanedArtifactsBusy(true)
      setButtonSpinner(confirmOrphanedArtifactsDelete, 'Deleting...')

      try {
        const res = await fetch('/orphaned-config-artifacts/delete', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ names: selected })
        })
        const data = await res.json()
        if (!res.ok || !data.success) {
          throw new Error((data.errors && data.errors[0]) || data.message || 'Failed to delete orphaned config bundles.')
        }
        setInlineAlert(orphanedArtifactsStatus, '')
        await renderOrphanedArtifactsList()
        setInlineAlert(orphanedArtifactsSuccess, `Deleted ${data.deleted.length} orphaned config bundle(s).`)
        confirmOrphanedArtifactsDelete.textContent = 'Delete Selected'
        setOrphanedArtifactsBusy(false)
        showToast('success', `Deleted ${data.deleted.length} orphaned config bundle(s).`)
      } catch (err) {
        setInlineAlert(orphanedArtifactsStatus, '')
        setOrphanedArtifactsBusy(false)
        confirmOrphanedArtifactsDelete.textContent = 'Delete Selected'
        setOrphanedArtifactsError(err.message || 'Failed to delete orphaned config bundles.')
        showToast('error', err.message || 'Failed to delete orphaned config bundles.')
      }
    })
  }

  if (orphanedArtifactsList) {
    orphanedArtifactsList.addEventListener('click', (event) => {
      const button = event.target.closest('.orphaned-artifact-restore')
      if (!button) return
      event.preventDefault()
      event.stopPropagation()
      openOrphanedArtifactsRestore(button.dataset.name)
    })
  }

  if (confirmOrphanedArtifactsRestore) {
    confirmOrphanedArtifactsRestore.addEventListener('click', async () => {
      if (!orphanedArtifactsRestoreList || !orphanedRestoreTarget) return
      const selected = orphanedArtifactsRestoreList.querySelector('.orphaned-artifact-version-radio:checked')
      if (!selected) {
        setOrphanedArtifactsRestoreError('Select a saved version to restore.')
        return
      }

      setInlineAlert(orphanedArtifactsRestoreSuccess, '')
      setOrphanedArtifactsRestoreError('')
      setInlineAlert(orphanedArtifactsRestoreStatus, `Restoring '${orphanedRestoreTarget}' from disk...`)
      setOrphanedArtifactsRestoreBusy(true)
      setButtonSpinner(confirmOrphanedArtifactsRestore, 'Restoring...')

      try {
        const res = await fetch('/orphaned-config-artifacts/restore', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: orphanedRestoreTarget, path: selected.value })
        })
        const data = await res.json()
        if (!res.ok || !data.success) {
          throw new Error(data.message || 'Failed to restore config bundle.')
        }
        setInlineAlert(orphanedArtifactsRestoreStatus, '')
        setInlineAlert(orphanedArtifactsRestoreSuccess, `Restored '${data.config_name}'. Reloading the workspace...`)
        setButtonIconAndText(confirmOrphanedArtifactsRestore, 'bi bi-check2', 'Restored')
        showToast('success', `Restored '${data.config_name}' from disk.`)
        window.setTimeout(() => {
          const modal = bootstrap.Modal.getInstance(orphanedArtifactsRestoreModalEl)
          if (modal) modal.hide()
        }, 1400)
        window.setTimeout(() => window.location.reload(), 2600)
      } catch (err) {
        setInlineAlert(orphanedArtifactsRestoreStatus, '')
        setOrphanedArtifactsRestoreBusy(false)
        confirmOrphanedArtifactsRestore.textContent = 'Restore Selected Version'
        setOrphanedArtifactsRestoreError(err.message || 'Failed to restore config bundle.')
        showToast('error', err.message || 'Failed to restore config bundle.')
      }
    })
  }

  function checkDuplicateConfigName () {
    const name = newConfigInput.value.trim().toLowerCase()
    let dup = false
    removeValidationMessages(newConfigInput)
    for (const option of configSelector.options) {
      if (option.value.trim().toLowerCase() === name) { dup = true; break }
    }
    if (dup) {
      showToast('error', `Config "${newConfigInput.value}" already exists!`)
      applyValidationStyles(newConfigInput, 'error')
    } else if (name !== '') {
      applyValidationStyles(newConfigInput, 'success')
    }
  }

  function isDuplicateName (name, exclude) {
    if (!name) return false
    const lowerName = name.toLowerCase()
    return getAvailableConfigs().some(existing => {
      if (exclude && existing.toLowerCase() === exclude.toLowerCase()) return false
      return existing.toLowerCase() === lowerName
    })
  }

  function setRenameError (message) {
    if (!renameConfigError) return
    if (!message) {
      renameConfigError.classList.add('d-none')
      renameConfigError.textContent = ''
      return
    }
    renameConfigError.classList.remove('d-none')
    renameConfigError.textContent = message
  }

  function updateRenameState () {
    if (!renameConfigNewName || !confirmRenameConfig) return
    const currentName = configSelector?.value || ''
    const sanitized = sanitizeConfigName(renameConfigNewName.value)
    renameConfigNewName.value = sanitized
    removeValidationMessages(renameConfigNewName)
    confirmRenameConfig.disabled = true
    setRenameError('')

    if (!sanitized) return
    if (currentName && sanitized.toLowerCase() === currentName.toLowerCase()) {
      applyValidationStyles(renameConfigNewName, 'error', 'Name must be different.')
      setRenameError('New name must be different.')
      return
    }
    if (isDuplicateName(sanitized, currentName)) {
      applyValidationStyles(renameConfigNewName, 'error', 'Name already exists.')
      setRenameError('Config name already exists.')
      return
    }
    applyValidationStyles(renameConfigNewName, 'success')
    confirmRenameConfig.disabled = false
  }

  if (renameConfigModalEl) {
    renameConfigModalEl.addEventListener('show.bs.modal', () => {
      const currentName = configSelector?.value || ''
      if (renameConfigCurrentName) renameConfigCurrentName.textContent = currentName || 'unknown'
      if (renameConfigNewName) {
        renameConfigNewName.value = ''
        removeValidationMessages(renameConfigNewName)
      }
      setRenameError('')
      if (confirmRenameConfig) confirmRenameConfig.disabled = true
    })
  }

  if (renameConfigNewName) {
    renameConfigNewName.addEventListener('input', updateRenameState)
  }

  if (confirmRenameConfig) {
    confirmRenameConfig.addEventListener('click', async () => {
      const oldName = configSelector?.value || ''
      const newName = sanitizeConfigName(renameConfigNewName?.value || '')
      if (!oldName || oldName === 'add_config') {
        showToast('error', 'Select a config to rename.')
        return
      }
      if (!newName) {
        setRenameError('Enter a new config name.')
        return
      }
      confirmRenameConfig.disabled = true
      try {
        const res = await fetch('/rename-config', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ old_name: oldName, new_name: newName })
        })
        const data = await res.json()
        if (!res.ok || !data.success) {
          throw new Error(data.message || 'Rename failed.')
        }
        showToast('success', `Renamed '${oldName}' to '${data.new_name}'.`)
        const modal = bootstrap.Modal.getInstance(renameConfigModalEl)
        if (modal) modal.hide()
        setTimeout(() => window.location.reload(), 900)
      } catch (err) {
        confirmRenameConfig.disabled = false
        setRenameError(err.message || 'Rename failed.')
      }
    })
  }

  function setDuplicateError (message) {
    if (!duplicateConfigError) return
    if (!message) {
      duplicateConfigError.classList.add('d-none')
      duplicateConfigError.textContent = ''
      return
    }
    duplicateConfigError.classList.remove('d-none')
    duplicateConfigError.textContent = message
  }

  function suggestDuplicateName (sourceName) {
    const base = sanitizeConfigName(sourceName || 'config') || 'config'
    let candidate = `${base}_copy`
    let suffix = 2
    while (isDuplicateName(candidate)) {
      candidate = `${base}_copy_${suffix}`
      suffix += 1
    }
    return candidate
  }

  function getCurrentDuplicateSourceName () {
    const managedSelection = configSelector?.value && configSelector.value !== 'add_config'
      ? configSelector.value
      : ''
    return managedSelection || activeConfigInput?.value || window.pageInfo?.config_name || ''
  }

  function prepareDuplicateConfigModal () {
    const currentName = getCurrentDuplicateSourceName()
    if (duplicateConfigSource && currentName) {
      duplicateConfigSource.value = currentName
    }
    if (duplicateConfigNewName) {
      duplicateConfigNewName.value = suggestDuplicateName(duplicateConfigSource?.value || currentName)
      removeValidationMessages(duplicateConfigNewName)
    }
    setDuplicateError('')
    updateDuplicateState()
  }

  function updateDuplicateState () {
    if (!duplicateConfigSource || !duplicateConfigNewName || !confirmDuplicateConfig) return false
    const sourceName = duplicateConfigSource.value || ''
    const sanitized = sanitizeConfigName(duplicateConfigNewName.value)
    duplicateConfigNewName.value = sanitized
    removeValidationMessages(duplicateConfigNewName)
    confirmDuplicateConfig.disabled = true
    setDuplicateError('')

    if (!sourceName) {
      setDuplicateError('Select a source config.')
      return false
    }
    if (!sanitized) return false
    if (sanitized.toLowerCase() === sourceName.toLowerCase()) {
      applyValidationStyles(duplicateConfigNewName, 'error', 'Name must be different.')
      setDuplicateError('New name must be different.')
      return false
    }
    if (isDuplicateName(sanitized)) {
      applyValidationStyles(duplicateConfigNewName, 'error', 'Name already exists.')
      setDuplicateError('Config name already exists.')
      return false
    }
    applyValidationStyles(duplicateConfigNewName, 'success')
    confirmDuplicateConfig.disabled = false
    return true
  }

  if (duplicateConfigModalEl) {
    duplicateConfigModalEl.addEventListener('show.bs.modal', () => {
      prepareDuplicateConfigModal()
    })
    duplicateConfigModalEl.addEventListener('shown.bs.modal', () => {
      updateDuplicateState()
      duplicateConfigNewName?.focus()
      duplicateConfigNewName?.select()
    })
  }

  if (duplicateConfigButton) {
    duplicateConfigButton.addEventListener('click', () => {
      prepareDuplicateConfigModal()
      window.setTimeout(updateDuplicateState, 0)
    })
  }

  if (duplicateConfigSource) {
    duplicateConfigSource.addEventListener('change', () => {
      if (duplicateConfigNewName) {
        duplicateConfigNewName.value = suggestDuplicateName(duplicateConfigSource.value)
      }
      updateDuplicateState()
    })
  }

  if (duplicateConfigNewName) {
    duplicateConfigNewName.addEventListener('input', updateDuplicateState)
    duplicateConfigNewName.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter') return
      event.preventDefault()
      if (confirmDuplicateConfig && !confirmDuplicateConfig.disabled) {
        confirmDuplicateConfig.click()
      }
    })
  }

  if (confirmDuplicateConfig) {
    confirmDuplicateConfig.addEventListener('click', async (event) => {
      event.preventDefault()
      const sourceName = duplicateConfigSource?.value || ''
      const newName = sanitizeConfigName(duplicateConfigNewName?.value || '')
      if (!sourceName) {
        setDuplicateError('Select a source config.')
        return
      }
      if (!newName) {
        setDuplicateError('Enter a new config name.')
        return
      }

      const originalHtml = confirmDuplicateConfig.innerHTML
      confirmDuplicateConfig.disabled = true
      confirmDuplicateConfig.innerHTML = '<span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>Duplicating...'
      try {
        const res = await fetch('/duplicate-config', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ source_name: sourceName, new_name: newName })
        })
        const data = await res.json()
        if (!res.ok || !data.success) {
          throw new Error(data.message || 'Duplicate failed.')
        }
        upsertConfigOption(data.new_name)
        applyActiveConfigUi(data.new_name)
        showToast('success', `Duplicated '${sourceName}' to '${data.new_name}'.`)
        const modal = bootstrap.Modal.getInstance(duplicateConfigModalEl)
        if (modal) modal.hide()
        window.setTimeout(() => window.location.reload(), 900)
      } catch (err) {
        confirmDuplicateConfig.disabled = false
        setDuplicateError(err.message || 'Duplicate failed.')
      } finally {
        confirmDuplicateConfig.innerHTML = originalHtml
        updateDuplicateState()
      }
    })
  }

  function setImportError (message) {
    if (!importConfigError) return
    if (!message) {
      importConfigError.classList.add('d-none')
      importConfigError.textContent = ''
      if (importPlexCredentials) importPlexCredentials.classList.add('d-none')
      if (importTmdbCredentials) importTmdbCredentials.classList.add('d-none')
      return
    }
    importConfigError.classList.remove('d-none')
    importConfigError.textContent = message
    if (importPlexCredentials) {
      const needsPlex = importNeedsPlexCredentials || /plex/i.test(message)
      importPlexCredentials.classList.toggle('d-none', !needsPlex)
    }
    if (importTmdbCredentials) {
      const needsTmdb = importNeedsTmdbCredentials || /tmdb/i.test(message)
      importTmdbCredentials.classList.toggle('d-none', !needsTmdb)
    }
  }

  async function parseImportJsonResponse (response, fallbackMessage) {
    const contentType = String(response.headers.get('content-type') || '').toLowerCase()
    if (contentType.includes('application/json')) {
      return await response.json()
    }
    const text = await response.text()
    const trimmed = String(text || '').trim()
    if (!trimmed) {
      throw new Error(fallbackMessage || 'Request failed.')
    }
    throw new Error(trimmed.slice(0, 300))
  }

  if (saveConfigButton) {
    saveConfigButton.addEventListener('click', async () => {
      if (!newConfigInput) return

      const proposed = sanitizeConfigName(newConfigInput.value)
      newConfigInput.value = proposed
      removeValidationMessages(newConfigInput)
      if (!proposed) {
        applyValidationStyles(newConfigInput, 'error', 'Enter a config name.')
        showToast('error', 'Please enter a config name.')
        updateButtonState()
        return
      }

      saveConfigButton.disabled = true
      const originalHtml = saveConfigButton.innerHTML
      saveConfigButton.innerHTML = '<span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>Saving...'
      try {
        const data = await activateConfig(proposed)
        applyActiveConfigUi(data.name)
        if (newConfigInput) removeValidationMessages(newConfigInput)
        showToast('success', data.created ? `Config '${data.name}' created.` : `Config '${data.name}' loaded.`)
        const nextUrl = new URL(window.location.href)
        nextUrl.searchParams.set('config_name', data.name)
        window.setTimeout(() => window.location.replace(nextUrl.href), 200)
      } catch (err) {
        applyValidationStyles(newConfigInput, 'error', err.message || 'Unable to save config.')
        showToast('error', err.message || 'Unable to save config.')
      } finally {
        saveConfigButton.innerHTML = originalHtml
        updateButtonState()
      }
    })
  }

  function setImportCredentialFlags (options) {
    importNeedsPlexCredentials = Boolean(options && options.needsPlex)
    importNeedsTmdbCredentials = Boolean(options && options.needsTmdb)
  }

  function getImportMode () {
    if (importModeMerge && importModeMerge.checked) return 'merge'
    return 'new'
  }

  function getMergeBaseConfig () {
    if (!importMergeBaseConfig) return ''
    return importMergeBaseConfig.value.trim()
  }

  function clearMergeSections () {
    if (importMergeSectionList) importMergeSectionList.replaceChildren()
    if (importMergeSection) importMergeSection.classList.add('d-none')
  }

  function toggleImportModeUI () {
    const isMerge = getImportMode() === 'merge'
    if (importMergeBaseSection) importMergeBaseSection.classList.toggle('d-none', !isMerge)
    if (!isMerge) clearMergeSections()
  }

  function titleCase (value) {
    return String(value || '')
      .split('_')
      .map(part => (part ? part[0].toUpperCase() + part.slice(1) : ''))
      .join(' ')
  }

  const mergeSectionLabels = {
    plex: 'Plex',
    tmdb: 'TMDb',
    omdb: 'OMDb',
    mdblist: 'MDBList',
    serializd: 'Serializd',
    floppy: 'Floppy',
    tautulli: 'Tautulli',
    tracearr: 'Tracearr',
    notifiarr: 'Notifiarr',
    gotify: 'Gotify',
    ntfy: 'ntfy',
    apprise: 'Apprise',
    yamtrack: 'Yamtrack',
    github: 'GitHub',
    radarr: 'Radarr',
    sonarr: 'Sonarr',
    mal: 'MyAnimeList',
    anidb: 'AniDB',
    webhooks: 'Webhooks',
    settings: 'Settings',
    libraries: 'Libraries'
  }

  const mergeSectionOrder = [
    'plex',
    'tmdb',
    'libraries',
    'tautulli',
    'github',
    'omdb',
    'mdblist',
    'serializd',
    'floppy',
    'notifiarr',
    'gotify',
    'ntfy',
    'apprise',
    'yamtrack',
    'webhooks',
    'anidb',
    'radarr',
    'sonarr',
    'mal',
    'settings'
  ]

  const mergeDefaultSelected = new Set(['libraries', 'settings'])

  function renderMergeSections (sections) {
    if (!importMergeSection || !importMergeSectionList) return
    importMergeSectionList.replaceChildren()
    if (getImportMode() !== 'merge') {
      importMergeSection.classList.add('d-none')
      return
    }
    const list = Array.isArray(sections) ? sections.filter(Boolean) : []
    if (!list.length) {
      importMergeSection.classList.add('d-none')
      return
    }
    const ordered = []
    const remaining = new Set(list)
    mergeSectionOrder.forEach(section => {
      if (remaining.has(section)) {
        ordered.push(section)
        remaining.delete(section)
      }
    })
    Array.from(remaining).sort().forEach(section => ordered.push(section))

    const shouldUseDefaults = ordered.some(section => mergeDefaultSelected.has(section))

    ordered.forEach((section, idx) => {
      const id = `import-merge-${idx}-${String(section).replace(/[^a-zA-Z0-9_-]/g, '_')}`
      const wrapper = document.createElement('div')
      wrapper.className = 'form-check form-check-inline'

      const input = document.createElement('input')
      input.type = 'checkbox'
      input.className = 'form-check-input import-merge-section'
      input.id = id
      input.value = section
      input.checked = shouldUseDefaults ? mergeDefaultSelected.has(section) : true
      input.addEventListener('change', updateImportConfirmState)

      const label = document.createElement('label')
      label.className = 'form-check-label small'
      label.setAttribute('for', id)
      label.textContent = mergeSectionLabels[section] || titleCase(section)

      wrapper.appendChild(input)
      wrapper.appendChild(label)
      importMergeSectionList.appendChild(wrapper)
    })
    importMergeSection.classList.remove('d-none')
  }

  function collectMergeSections () {
    if (!importMergeSectionList) return []
    return Array.from(importMergeSectionList.querySelectorAll('.import-merge-section:checked'))
      .map(input => input.value)
  }

  function setMergeSelection (checked) {
    if (!importMergeSectionList) return
    importMergeSectionList.querySelectorAll('.import-merge-section').forEach(input => {
      input.checked = checked
    })
    updateImportConfirmState()
  }

  if (importMergeSelectAll) {
    importMergeSelectAll.addEventListener('click', () => {
      setMergeSelection(true)
    })
  }
  if (importMergeSelectNone) {
    importMergeSelectNone.addEventListener('click', () => {
      setMergeSelection(false)
    })
  }

  function updateImportConfirmState () {
    if (!confirmImportButton) return
    if (confirmImportButton.classList.contains('d-none')) return
    const isMerge = getImportMode() === 'merge'
    if (isMerge && !getMergeBaseConfig()) {
      confirmImportButton.disabled = true
      setImportError('Select a base config to merge into.')
      return
    }
    if (importLibraryMappingSection && !importLibraryMappingSection.classList.contains('d-none')) {
      const selects = importLibraryMappingList
        ? Array.from(importLibraryMappingList.querySelectorAll('.import-library-map'))
        : []
      const missing = selects.some(select => !select.value)
      confirmImportButton.disabled = missing
      if (missing) {
        setImportError('Select a Plex library or Ignore for all listed libraries.')
      } else {
        setImportError('')
      }
      return
    }
    if (isMerge && !collectMergeSections().length) {
      confirmImportButton.disabled = true
      setImportError('Select at least one section to merge.')
      return
    }
    confirmImportButton.disabled = false
    setImportError('')
  }

  let mappingRefreshTimer = null

  function collectLibraryMapping () {
    const mapping = {}
    if (!importLibraryMappingList) return mapping
    importLibraryMappingList.querySelectorAll('.import-library-map').forEach(select => {
      if (select.dataset.libraryName && select.value) {
        mapping[select.dataset.libraryName] = select.value
      }
    })
    return mapping
  }

  async function refreshMappedPreview () {
    if (!importToken) return
    try {
      const res = await fetch('/import-config/preview-mapped', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: importToken, library_mapping: collectLibraryMapping() })
      })
      const data = await parseImportJsonResponse(res, 'Preview refresh failed.')
      if (!res.ok || !data.success) {
        throw new Error(data.message || 'Preview refresh failed.')
      }
      if (importReport) {
        importReportHeader = buildImportHeader(data)
        importReportBody = data.annotated_report || (data.report_lines || []).join('\n')
        applyImportReportFilter()
      }
      if (importSummary) {
        importSummary.textContent = ''
        importSummary.classList.add('d-none')
      }
      if (downloadImportReport && data.report_url) {
        downloadImportReport.href = data.report_url
        downloadImportReport.download = `import_report_${importConfigName?.value || 'import'}.txt`
        downloadImportReport.classList.remove('d-none')
      }
      renderMergeSections(data.importable_sections)
    } catch (err) {
      setImportError(err.message || 'Preview refresh failed.')
    }
  }

  function scheduleMappedPreviewRefresh () {
    if (!importToken) return
    if (mappingRefreshTimer) clearTimeout(mappingRefreshTimer)
    mappingRefreshTimer = setTimeout(refreshMappedPreview, 300)
  }

  function renderLibraryMapping (items, plexLibraries) {
    if (!importLibraryMappingSection || !importLibraryMappingList) return
    importLibraryMappingList.replaceChildren()
    const pending = Array.isArray(items) ? items : []
    if (!pending.length) {
      importLibraryMappingSection.classList.add('d-none')
      if (importMappingNote) importMappingNote.classList.add('d-none')
      return
    }
    if (importMappingNote) importMappingNote.classList.remove('d-none')

    const toLib = entry => (entry && entry.id != null && entry.name != null) ? { id: String(entry.id), name: String(entry.name) } : null
    const movieLibs = Array.isArray(plexLibraries?.movie) ? plexLibraries.movie.map(toLib).filter(Boolean) : []
    const showLibs = Array.isArray(plexLibraries?.show) ? plexLibraries.show.map(toLib).filter(Boolean) : []
    const plexLibraryByName = {}
    movieLibs.concat(showLibs).forEach(lib => {
      plexLibraryByName[lib.name.toLowerCase()] = lib
    })

    function formatLibraryOptionLabel (name) {
      return `[${nbspLeadingSpaces(name)}]`
    }

    function suggestPlexTarget (item) {
      const rawName = String(item?.name || '').trim()
      if (rawName) {
        const match = plexLibraryByName[rawName.toLowerCase()]
        if (match) return match
      }
      if (item?.inferred_type === 'movie' && movieLibs.length === 1) return movieLibs[0]
      if (item?.inferred_type === 'show' && showLibs.length === 1) return showLibs[0]
      return null
    }

    pending.forEach((item, idx) => {
      const row = document.createElement('div')
      row.className = 'd-flex align-items-center justify-content-between flex-wrap gap-2 border rounded p-2 mb-2'

      const left = document.createElement('div')
      left.className = 'd-flex flex-column'
      const title = document.createElement('div')
      const titleStrong = document.createElement('strong')
      titleStrong.textContent = item.name
      title.replaceChildren(titleStrong)
      const meta = document.createElement('div')
      meta.className = 'small text-muted'
      const confidence = item.confidence || 'unknown'
      const inferred = item.inferred_type || 'unknown'
      const scoreText = `movie ${item.movie_score || 0} / show ${item.show_score || 0}`
      const suggested = suggestPlexTarget(item)
      let metaText = `inferred: ${inferred} • confidence: ${confidence} (${scoreText})`
      if (suggested) metaText += ` • suggested: ${suggested.name}`
      meta.textContent = metaText
      left.appendChild(title)
      left.appendChild(meta)

      const select = document.createElement('select')
      select.className = 'form-select form-select-sm import-library-map'
      select.dataset.libraryName = item.name
      select.style.minWidth = '140px'

      const emptyOption = document.createElement('option')
      emptyOption.value = ''
      emptyOption.textContent = 'Select Plex library'
      select.appendChild(emptyOption)

      const ignoreOption = document.createElement('option')
      ignoreOption.value = '__ignore__'
      ignoreOption.textContent = 'Ignore this library'
      select.appendChild(ignoreOption)

      if (movieLibs.length) {
        const group = document.createElement('optgroup')
        group.label = 'Movies'
        movieLibs.forEach(lib => {
          const option = document.createElement('option')
          option.value = lib.id
          option.title = lib.name
          option.textContent = formatLibraryOptionLabel(lib.name)
          group.appendChild(option)
        })
        select.appendChild(group)
      }

      if (showLibs.length) {
        const group = document.createElement('optgroup')
        group.label = 'Shows'
        showLibs.forEach(lib => {
          const option = document.createElement('option')
          option.value = lib.id
          option.title = lib.name
          option.textContent = formatLibraryOptionLabel(lib.name)
          group.appendChild(option)
        })
        select.appendChild(group)
      }

      if (suggested) select.value = suggested.id

      select.addEventListener('change', () => {
        updateImportConfirmState()
        scheduleMappedPreviewRefresh()
      })

      row.appendChild(left)
      row.appendChild(select)
      importLibraryMappingList.appendChild(row)
    })

    importLibraryMappingSection.classList.remove('d-none')
    updateImportConfirmState()
    scheduleMappedPreviewRefresh()
  }

  function resetImportModal () {
    importToken = null
    importReportHeader = ''
    importReportBody = ''
    importReportFilter = 'all'
    setImportCredentialFlags({ needsPlex: false, needsTmdb: false })
    if (importConfigFile) importConfigFile.value = ''
    if (importConfigName) {
      importConfigName.value = ''
      removeValidationMessages(importConfigName)
    }
    if (importModeNew) importModeNew.checked = true
    if (importModeMerge) importModeMerge.checked = false
    if (importMergeBaseConfig) {
      const current = configSelector?.value && configSelector.value !== 'add_config'
        ? configSelector.value
        : ''
      if (current) {
        importMergeBaseConfig.value = current
      } else if (importMergeBaseConfig.options.length) {
        importMergeBaseConfig.selectedIndex = 0
      }
    }
    if (importMergeBaseSection) importMergeBaseSection.classList.add('d-none')
    clearMergeSections()
    if (importPlexCredentials) importPlexCredentials.classList.add('d-none')
    if (importPlexUrl) importPlexUrl.value = ''
    if (importPlexToken) importPlexToken.value = ''
    if (importTmdbCredentials) importTmdbCredentials.classList.add('d-none')
    if (importTmdbApiKey) importTmdbApiKey.value = ''
    if (importPreviewSection) importPreviewSection.classList.add('d-none')
    if (importReport) importReport.textContent = ''
    if (importSummary) {
      importSummary.textContent = ''
      importSummary.classList.add('d-none')
    }
    if (importReportFilters) {
      importReportFilters.querySelectorAll('button[data-filter]').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.filter === 'all')
      })
    }
    if (importSummary) importSummary.textContent = ''
    if (downloadImportReport) {
      downloadImportReport.classList.add('d-none')
      downloadImportReport.removeAttribute('href')
    }
    if (importLibraryMappingSection) importLibraryMappingSection.classList.add('d-none')
    if (importLibraryMappingList) importLibraryMappingList.replaceChildren()
    if (importMappingNote) importMappingNote.classList.add('d-none')
    if (confirmImportButton) confirmImportButton.classList.add('d-none')
    if (previewImportButton) previewImportButton.disabled = false
    setImportError('')
  }

  function clearImportPreviewState (options = {}) {
    importToken = null
    importReportHeader = ''
    importReportBody = ''
    if (!options.keepCredentials) {
      setImportCredentialFlags({ needsPlex: false, needsTmdb: false })
    }
    if (importPreviewSection) importPreviewSection.classList.add('d-none')
    if (importReport) importReport.textContent = ''
    if (importSummary) {
      importSummary.textContent = ''
      importSummary.classList.add('d-none')
    }
    if (confirmImportButton) confirmImportButton.classList.add('d-none')
    if (!options.keepCredentials) {
      if (importPlexCredentials) importPlexCredentials.classList.add('d-none')
      if (importTmdbCredentials) importTmdbCredentials.classList.add('d-none')
    }
    clearMergeSections()
    if (importReportFilters) {
      importReportFilters.querySelectorAll('button[data-filter]').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.filter === 'all')
      })
    }
  }

  function applyImportReportFilter () {
    if (!importReport) return
    if (!importReportBody && !importReportHeader) {
      importReport.textContent = ''
      return
    }
    const importedPattern = /(?:#|\|) imported(?:\s*-.*)?$/
    const notImportedPattern = /(?:#|\|) not imported(?:\s*-.*)?$/
    const lines = importReportBody.split('\n')
    const filtered = lines.filter(line => {
      const trimmed = line.trimEnd()
      if (importReportFilter === 'imported') {
        return importedPattern.test(trimmed)
      }
      if (importReportFilter === 'not_imported') {
        return notImportedPattern.test(trimmed)
      }
      if (importReportFilter === 'comments') {
        return line.trimStart().startsWith('#')
      }
      return true
    })
    const header = importReportHeader ? `${importReportHeader}\n` : ''
    importReport.textContent = header + filtered.join('\n')
  }

  if (importReportFilters) {
    importReportFilters.addEventListener('click', (event) => {
      const btn = event.target.closest('button[data-filter]')
      if (!btn) return
      importReportFilter = btn.dataset.filter || 'all'
      importReportFilters.querySelectorAll('button[data-filter]').forEach(node => {
        node.classList.toggle('active', node === btn)
      })
      applyImportReportFilter()
    })
  }

  function buildImportHeader (data) {
    if (Object.hasOwn(data, 'cache_warning')) importCacheWarning = data.cache_warning || ''
    const counts = data.line_counts || {}
    const summary = data.summary || {}
    const imported = typeof counts.imported_lines === 'number' ? counts.imported_lines : (summary.imported || 0)
    const notImported = typeof counts.not_imported_lines === 'number'
      ? counts.not_imported_lines
      : ((summary.unmapped || 0) + (summary.skipped || 0))
    const comments = typeof counts.comments === 'number' ? counts.comments : (data.comments_count || 0)
    const blank = typeof counts.blank === 'number' ? counts.blank : 0
    const total = typeof counts.total === 'number' ? counts.total : 0
    const diff = typeof counts.diff === 'number'
      ? counts.diff
      : (total - (imported + notImported + blank + comments))
    const name = data.config_name || importConfigName?.value || 'import'
    const header = [
      `# Import Report for ${name}`,
      ...(importCacheWarning ? [`# WARNING: ${importCacheWarning}`] : []),
      `# Imported: ${imported}`,
      `# Not Imported: ${notImported}`,
      `# Comments: ${comments}`,
      `# Blank: ${blank}`,
      `# Total: ${total}`,
      `# Diff: ${diff}`,
      ''
    ]
    const mapping = data.mapping_summary || {}
    if (mapping && Object.keys(mapping).length) {
      const mapped = mapping.mapped || 0
      const ignored = mapping.ignored || 0
      const missing = mapping.missing || 0
      const invalid = mapping.invalid || 0
      const duplicate = mapping.duplicate || 0
      header.splice(
        header.length - 1,
        0,
        `# Mapping Applied: mapped ${mapped}, ignored ${ignored}, missing ${missing}, invalid ${invalid}, duplicate ${duplicate}`
      )
    }
    return header.join('\n')
  }

  if (importConfigModalEl) {
    importConfigModalEl.addEventListener('hidden.bs.modal', resetImportModal)
    importConfigModalEl.addEventListener('show.bs.modal', () => {
      if (!importConfigName) return
      removeValidationMessages(importConfigName)
      setImportError('')
      if (importModeNew) importModeNew.checked = true
      if (importModeMerge) importModeMerge.checked = false
      if (importMergeBaseConfig) {
        const current = configSelector?.value && configSelector.value !== 'add_config'
          ? configSelector.value
          : ''
        if (current) {
          importMergeBaseConfig.value = current
        }
      }
      toggleImportModeUI()
      let suggested = ''
      const selectorValue = configSelector?.value || ''
      if (selectorValue === 'add_config') {
        suggested = newConfigInput?.value || ''
      } else {
        suggested = selectorValue
      }
      suggested = sanitizeConfigName(suggested)
      if (suggested && isDuplicateName(suggested)) {
        suggested = suggestDuplicateName(suggested)
      }
      importConfigName.value = suggested
      if (!suggested) return
      if (isDuplicateName(suggested)) {
        applyValidationStyles(importConfigName, 'error', 'Name already exists.')
        setImportError('Config name already exists. Choose a unique name or rename it first.')
      } else {
        applyValidationStyles(importConfigName, 'success', 'Name is available')
        setImportError('')
      }
    })
  }

  if (importConfigName) {
    importConfigName.addEventListener('input', () => {
      importConfigName.value = sanitizeConfigName(importConfigName.value)
      removeValidationMessages(importConfigName)
      if (isDuplicateName(importConfigName.value)) {
        applyValidationStyles(importConfigName, 'error', 'Name already exists.')
        setImportError('Config name already exists. Choose a unique name or rename it first.')
      } else if (importConfigName.value) {
        applyValidationStyles(importConfigName, 'success', 'Name is available')
        setImportError('')
      }
    })
  }

  function handleImportMergeSettingsChange () {
    toggleImportModeUI()
    clearImportPreviewState({ keepCredentials: true })
    if (previewImportButton) previewImportButton.textContent = 'Preview Import'
    updateImportConfirmState()
  }

  if (importModeNew) {
    importModeNew.addEventListener('change', handleImportMergeSettingsChange)
  }
  if (importModeMerge) {
    importModeMerge.addEventListener('change', handleImportMergeSettingsChange)
  }
  if (importMergeBaseConfig) {
    importMergeBaseConfig.addEventListener('change', handleImportMergeSettingsChange)
  }

  if (previewImportButton) {
    previewImportButton.addEventListener('click', async () => {
      setImportError('')
      if (importToken && importPreviewSection && !importPreviewSection.classList.contains('d-none')) {
        previewImportButton.disabled = true
        previewImportButton.textContent = 'Refreshing Preview...'
        try {
          await refreshMappedPreview()
        } finally {
          previewImportButton.disabled = false
          previewImportButton.textContent = 'Refresh Preview'
        }
        return
      }
      if (downloadImportReport) {
        downloadImportReport.classList.add('d-none')
        downloadImportReport.removeAttribute('href')
      }
      if (!importConfigFile || !importConfigFile.files || !importConfigFile.files[0]) {
        setImportError('Select a .yml, .yaml, or .zip file to import.')
        return
      }
      if (!importConfigName || !importConfigName.value) {
        setImportError('Enter a unique config name.')
        return
      }
      if (isDuplicateName(importConfigName.value)) {
        setImportError('That config name already exists.')
        return
      }
      if (getImportMode() === 'merge' && !getMergeBaseConfig()) {
        setImportError('Select a base config to merge into.')
        return
      }

      previewImportButton.disabled = true
      previewImportButton.textContent = 'Previewing...'

      try {
        const formData = new FormData()
        formData.append('file', importConfigFile.files[0])
        formData.append('config_name', importConfigName.value)
        if (getImportMode() === 'merge') {
          formData.append('merge_mode', 'merge')
          const baseConfig = getMergeBaseConfig()
          if (baseConfig) formData.append('base_config', baseConfig)
        }
        if (importPlexUrl && importPlexUrl.value.trim()) {
          formData.append('plex_url', importPlexUrl.value.trim())
        }
        if (importPlexToken && importPlexToken.value.trim()) {
          formData.append('plex_token', importPlexToken.value.trim())
        }
        if (importTmdbApiKey && importTmdbApiKey.value.trim()) {
          formData.append('tmdb_apikey', importTmdbApiKey.value.trim())
        }
        const res = await fetch('/import-config/preview', {
          method: 'POST',
          body: formData
        })
        const data = await parseImportJsonResponse(res, 'Preview failed.')
        if (!res.ok || !data.success) {
          setImportCredentialFlags({
            needsPlex: Boolean(data && data.needs_plex_credentials),
            needsTmdb: Boolean(data && data.needs_tmdb_credentials)
          })
          if (data && data.needs_plex_credentials && importPlexCredentials) {
            importPlexCredentials.classList.remove('d-none')
            if (importPlexUrl && data.plex_url && !importPlexUrl.value.trim()) {
              importPlexUrl.value = data.plex_url
            }
            if (importPlexToken && data.plex_token && !importPlexToken.value.trim()) {
              importPlexToken.value = data.plex_token
            }
          }
          if (data && data.needs_tmdb_credentials && importTmdbCredentials) {
            importTmdbCredentials.classList.remove('d-none')
            if (importTmdbApiKey && data.tmdb_apikey && !importTmdbApiKey.value.trim()) {
              importTmdbApiKey.value = data.tmdb_apikey
            }
          }
          clearImportPreviewState({ keepCredentials: true })
          setImportError(data.message || 'Preview failed.')
          return
        }
        setImportCredentialFlags({ needsPlex: false, needsTmdb: false })
        if (importPlexCredentials) importPlexCredentials.classList.add('d-none')
        if (importTmdbCredentials) importTmdbCredentials.classList.add('d-none')
        importToken = data.token
        if (importPreviewSection) importPreviewSection.classList.remove('d-none')
        if (importReport) {
          importReportHeader = buildImportHeader(data)
          importReportBody = data.annotated_report || (data.report_lines || []).join('\n')
          applyImportReportFilter()
        }
        if (importSummary) {
          importSummary.textContent = ''
          importSummary.classList.add('d-none')
        }
        if (downloadImportReport && data.report_url) {
          downloadImportReport.href = data.report_url
          downloadImportReport.download = `import_report_${importConfigName.value}.txt`
          downloadImportReport.classList.remove('d-none')
        }
        renderMergeSections(data.importable_sections)
        renderLibraryMapping(data.library_mapping || [], data.plex_libraries || {})
        if (confirmImportButton) confirmImportButton.classList.remove('d-none')
        updateImportConfirmState()
      } catch (err) {
        setImportError(err.message || 'Preview failed.')
      } finally {
        previewImportButton.disabled = false
        previewImportButton.textContent = (importToken ? 'Refresh Preview' : 'Preview Import')
      }
    })
  }

  if (confirmImportButton && confirmImportButton.dataset.importConfirmBound !== 'true') {
    confirmImportButton.dataset.importConfirmBound = 'true'
    confirmImportButton.addEventListener('click', async () => {
      if (importConfirmInFlight) return
      if (!importToken) {
        setImportError('Preview the import before confirming.')
        return
      }
      importConfirmInFlight = true
      confirmImportButton.disabled = true
      confirmImportButton.textContent = 'Importing...'

      function showImportRedirectOverlay (message, detail, options = {}) {
        const existing = document.getElementById('qs-import-redirect')
        if (existing) {
          const msgEl = existing.querySelector('.qs-import-redirect-message')
          const detailEl = existing.querySelector('.qs-import-redirect-detail')
          const spinner = existing.querySelector('.qs-import-redirect-spinner')
          const actionsEl = existing.querySelector('.qs-import-redirect-actions')
          if (msgEl) msgEl.textContent = message || msgEl.textContent
          if (detailEl) detailEl.textContent = detail || detailEl.textContent
          if (spinner) spinner.classList.toggle('d-none', Boolean(options.done))
          renderImportRedirectActions(actionsEl, options.actions || [])
          return
        }

        const overlay = document.createElement('div')
        overlay.id = 'qs-import-redirect'
        overlay.setAttribute('role', 'dialog')
        overlay.setAttribute('aria-modal', 'true')
        overlay.style.cssText = [
          'position:fixed',
          'inset:0',
          'z-index:2000',
          'background:rgba(8, 10, 12, 0.78)',
          'display:flex',
          'align-items:center',
          'justify-content:center',
          'padding:24px'
        ].join(';')

        const card = document.createElement('div')
        card.className = 'text-center text-light p-4 rounded'
        card.style.cssText = 'background:#0f1113;border:1px solid #2b2f33;max-width:520px;width:100%;'

        const spinner = document.createElement('div')
        spinner.className = 'spinner-border text-info mb-3 qs-import-redirect-spinner'
        spinner.setAttribute('role', 'status')
        spinner.setAttribute('aria-hidden', 'true')
        spinner.classList.toggle('d-none', Boolean(options.done))

        const messageEl = document.createElement('div')
        messageEl.className = 'fw-semibold mb-1 qs-import-redirect-message'
        messageEl.textContent = message || 'Import complete.'

        const detailEl = document.createElement('div')
        detailEl.className = 'small text-muted mb-3 qs-import-redirect-detail'
        detailEl.style.whiteSpace = 'pre-line'
        detailEl.textContent = detail || 'Validating imported config...'

        const button = document.createElement('button')
        button.type = 'button'
        button.className = 'btn btn-sm btn-outline-info qs-import-redirect-btn d-none'
        button.textContent = 'Open Start'

        const actionsEl = document.createElement('div')
        actionsEl.className = 'qs-import-redirect-actions d-flex flex-wrap justify-content-center gap-2 mb-3'
        renderImportRedirectActions(actionsEl, options.actions || [])

        card.append(spinner, messageEl, detailEl, actionsEl, button)
        overlay.appendChild(card)

        document.body.appendChild(overlay)
        const redirectBtn = overlay.querySelector('.qs-import-redirect-btn')
        if (redirectBtn) {
          redirectBtn.addEventListener('click', () => {
            window.location = '/step/001-start'
          })
          setTimeout(() => {
            if (document.getElementById('qs-import-redirect')) {
              redirectBtn.classList.remove('d-none')
            }
          }, 60000)
        }
      }

      function renderImportRedirectActions (container, actions) {
        if (!container) return
        container.replaceChildren()
        if (!Array.isArray(actions) || !actions.length) {
          container.classList.add('d-none')
          return
        }
        container.classList.remove('d-none')
        actions.forEach(action => {
          if (!action || !action.href || !action.label) return
          const link = document.createElement('a')
          link.className = action.className || 'btn btn-sm btn-outline-warning'
          link.href = action.href
          link.textContent = action.label
          container.appendChild(link)
        })
      }

      function summarizeBulkValidation (data) {
        const summary = data && data.summary ? data.summary : {}
        const counts = window.QSBulkValidation && typeof window.QSBulkValidation.getSummaryCounts === 'function'
          ? window.QSBulkValidation.getSummaryCounts(summary)
          : {
              validated: Number(summary.validated || 0),
              failed: Number(summary.failed || 0),
              skipped: Number(summary.skipped || 0)
            }
        return `Validation complete. ${counts.validated} passed, ${counts.failed} failed, ${counts.skipped} skipped.`
      }

      function summarizeImportResult (data) {
        const sections = Array.isArray(data.imported_sections) ? data.imported_sections.length : 0
        const skippedSections = Array.isArray(data.skipped_sections) ? data.skipped_sections.length : 0
        const copiedFonts = Array.isArray(data.fonts_copied) ? data.fonts_copied.length : 0
        const skippedFonts = Array.isArray(data.fonts_skipped) ? data.fonts_skipped.length : 0
        const mapping = data.mapping_summary && typeof data.mapping_summary === 'object' ? data.mapping_summary : {}
        const mapped = Number(mapping.mapped || 0)
        const ignored = Number(mapping.ignored || 0)
        const parts = [`${sections} section${sections === 1 ? '' : 's'} imported`]
        if (skippedSections) parts.push(`${skippedSections} skipped`)
        if (mapped || ignored) parts.push(`${mapped} mapped, ${ignored} ignored`)
        if (copiedFonts || skippedFonts) parts.push(`${copiedFonts} font${copiedFonts === 1 ? '' : 's'} copied, ${skippedFonts} skipped`)
        return parts.join(' • ')
      }

      function stepLabelForValidationKey (stepKey) {
        const labels = {
          '010-plex': 'Plex',
          '020-tmdb': 'TMDb',
          '025-libraries': 'Libraries',
          '030-tautulli': 'Tautulli',
          '035-tracearr': 'Tracearr',
          '040-github': 'GitHub',
          '050-omdb': 'OMDb',
          '060-mdblist': 'MDBList',
          '065-serializd': 'Serializd',
          '067-floppy': 'Floppy',
          '070-notifiarr': 'Notifiarr',
          '080-gotify': 'Gotify',
          '085-ntfy': 'ntfy',
          '087-apprise': 'Apprise',
          '088-yamtrack': 'Yamtrack',
          '090-webhooks': 'Webhooks',
          '100-anidb': 'AniDB',
          '110-radarr': 'Radarr',
          '120-sonarr': 'Sonarr',
          '140-mal': 'MyAnimeList',
          '150-settings': 'Settings'
        }
        return labels[stepKey] || String(stepKey || '').replace(/^\d+-/, '')
      }

      function validationFailureActions (data) {
        const results = data && data.results && typeof data.results === 'object' ? data.results : {}
        return Object.keys(results)
          .filter(stepKey => results[stepKey] && results[stepKey].status === 'failed')
          .slice(0, 4)
          .map(stepKey => ({
            href: `/step/${encodeURIComponent(stepKey)}`,
            label: stepLabelForValidationKey(stepKey),
            className: 'btn btn-sm btn-outline-warning'
          }))
      }

      async function runImportBulkValidation () {
        if (!window.QSBulkValidation || typeof window.QSBulkValidation.run !== 'function') {
          throw new Error('Bulk validation is unavailable.')
        }
        return window.QSBulkValidation.run({ source: 'import-confirm', silentToast: true })
      }
      try {
        const libraryMapping = collectLibraryMapping()
        const isMerge = getImportMode() === 'merge'
        const mergePayload = {
          merge_mode: isMerge,
          base_config: isMerge ? getMergeBaseConfig() : '',
          merge_sections: isMerge ? collectMergeSections() : []
        }
        const res = await fetch('/import-config/confirm', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            token: importToken,
            library_mapping: libraryMapping,
            ...mergePayload
          })
        })
        const data = await parseImportJsonResponse(res, 'Import failed.')
        if (!res.ok || !data.success) {
          throw new Error(data.message || 'Import failed.')
        }
        const msg = `Imported config '${data.config_name}'.`
        const importSummaryText = summarizeImportResult(data)
        const modal = bootstrap.Modal.getInstance(importConfigModalEl)
        if (modal) modal.hide()
        showImportRedirectOverlay(msg, `${importSummaryText}\nValidating imported config...`)
        try {
          const validationData = await runImportBulkValidation()
          const actions = validationFailureActions(validationData)
          if (actions.length) {
            actions.push({ href: '/step/001-start', label: 'Open Start', className: 'btn btn-sm btn-outline-info' })
            showImportRedirectOverlay(
              'Import complete.',
              `${importSummaryText}\n${summarizeBulkValidation(validationData)} Review failed pages below.`,
              { done: true, actions }
            )
          } else {
            showImportRedirectOverlay(
              'Import complete.',
              `${importSummaryText}\n${summarizeBulkValidation(validationData)} Reloading Start...`,
              { done: true }
            )
            setTimeout(() => { window.location = '/step/001-start' }, 900)
          }
        } catch (validationErr) {
          showImportRedirectOverlay(
            'Import complete.',
            `${importSummaryText}\n${validationErr.message || 'Validation failed.'}`,
            {
              done: true,
              actions: [{ href: '/step/001-start', label: 'Open Start', className: 'btn btn-sm btn-outline-info' }]
            }
          )
        }
      } catch (err) {
        const message = err.message || 'Import failed.'
        if (/import token is invalid/i.test(message)) {
          clearImportPreviewState()
          setImportError('Import preview expired. Please run Preview Import again.')
        } else {
          setImportError(message)
        }
      } finally {
        importConfirmInFlight = false
        confirmImportButton.disabled = false
        confirmImportButton.textContent = 'Import'
      }
    })
  }

  /* ============================== */
  /* Test libraries UI + Progress   */
  /* ============================== */

  const testLibStatus = document.getElementById('test-lib-status')
  const statusMsg = document.getElementById('test-lib-status-message')
  const cloneBtn = document.getElementById('clone-test-lib-btn')
  const purgeBtn = document.getElementById('purge-test-lib-btn')
  const testLibAccordionItem = document.getElementById('test-lib-accordion-item')
  const testLibSummaryPill = document.getElementById('test-lib-summary-pill')
  const testLibIntroCopyPending = document.getElementById('test-lib-intro-copy-pending')
  const testLibIntroCopyReady = document.getElementById('test-lib-intro-copy-ready')
  const updateRow = document.getElementById('test-lib-update-row')
  const localShaEl = document.getElementById('test-lib-local-sha')
  const remoteShaEl = document.getElementById('test-lib-remote-sha')
  const updateBtn = document.getElementById('update-test-lib-btn')
  const tempPathInput = document.getElementById('test-lib-temp-path')
  const finalPathInput = document.getElementById('test-lib-final-path')
  const savePathsBtn = document.getElementById('test-lib-paths-apply')
  const pathsStatus = document.getElementById('test-lib-paths-status')

  // Progress block (existing or injected)
  let progWrap = document.getElementById('test-lib-progress')
  let progBar = document.getElementById('test-lib-progress-bar')
  let progTxt = document.getElementById('test-lib-progress-text')
  if (!progWrap && testLibStatus) {
    testLibStatus.insertAdjacentHTML('beforeend', `
      <div id="test-lib-progress" class="d-none mt-2">
        <div class="progress" style="height:18px;">
          <div id="test-lib-progress-bar" class="progress-bar" role="progressbar" style="width:0%">0%</div>
        </div>
        <small id="test-lib-progress-text" class="text-muted"></small>
      </div>
    `)
    progWrap = document.getElementById('test-lib-progress')
    progBar = document.getElementById('test-lib-progress-bar')
    progTxt = document.getElementById('test-lib-progress-text')
  }

  // --- Spinner button helpers (prevents flicker) -------------------
  // Structure: <button id="clone-test-lib-btn"><span class="spin"></span><span class="btn-label"></span></button>
  function ensureBusyButtonSkeleton () {
    const label = cloneBtn.querySelector('.btn-label')
    const spinner = cloneBtn.querySelector('.spinner-border')
    if (!label) {
      const spinnerEl = document.createElement('span')
      spinnerEl.className = 'spinner-border spinner-border-sm me-2'
      spinnerEl.setAttribute('role', 'status')
      spinnerEl.setAttribute('aria-hidden', 'true')
      const labelEl = document.createElement('span')
      labelEl.className = 'btn-label'
      cloneBtn.replaceChildren(spinnerEl, labelEl)
      return
    }
    if (!spinner) {
      const spinnerEl = document.createElement('span')
      spinnerEl.className = 'spinner-border spinner-border-sm me-2'
      spinnerEl.setAttribute('role', 'status')
      spinnerEl.setAttribute('aria-hidden', 'true')
      cloneBtn.insertBefore(spinnerEl, label)
    }
  }
  function setButtonBusy (text) {
    ensureBusyButtonSkeleton()
    cloneBtn.disabled = true
    const label = cloneBtn.querySelector('.btn-label')
    if (label) label.textContent = text
  }
  function setButtonIdle (text) {
    cloneBtn.disabled = false
    const spin = cloneBtn.querySelector('.spinner-border')
    if (spin) spin.remove()
    const label = cloneBtn.querySelector('.btn-label')
    if (label) {
      label.remove()
      cloneBtn.textContent = text
    } else {
      cloneBtn.textContent = text
    }
  }
  function updateButtonLabel (text) {
    const label = cloneBtn.querySelector('.btn-label')
    if (label) label.textContent = text
  }

  // Elapsed time shown inside the button label (no DOM rebuilds)
  let elapsedTimer = null
  let startedAt = 0
  let baseBtnMsg = '' // e.g., "Downloading... 1.2 GB • 20 MB/s"
  function startElapsedTimer (resumeAt) {
    startedAt = Number.isFinite(resumeAt) ? resumeAt : Date.now()
    clearInterval(elapsedTimer)
    elapsedTimer = setInterval(() => {
      const s = Math.floor((Date.now() - startedAt) / 1000)
      const m = String(Math.floor(s / 60)).padStart(2, '0')
      const ss = String(s % 60).padStart(2, '0')
      updateButtonLabel(`${baseBtnMsg}  (${m}:${ss})`)
    }, 1000)
  }
  function stopElapsedTimer () {
    clearInterval(elapsedTimer)
    elapsedTimer = null
  }

  function storeJob (jobId, startedAtMs) {
    try {
      localStorage.setItem(jobStorageKey, jobId)
      const ts = Number.isFinite(startedAtMs) ? startedAtMs : Date.now()
      localStorage.setItem(jobStartedKey, String(ts))
    } catch {
      // ignore storage errors
    }
  }

  function getStoredJob () {
    try {
      return {
        jobId: localStorage.getItem(jobStorageKey),
        startedAt: Number(localStorage.getItem(jobStartedKey))
      }
    } catch {
      return { jobId: null, startedAt: NaN }
    }
  }

  function clearStoredJob () {
    try {
      localStorage.removeItem(jobStorageKey)
      localStorage.removeItem(jobStartedKey)
    } catch {
      // ignore storage errors
    }
  }

  // ---------------------------------------------------------------

  const isManagedInstall = true
  const jobStorageKey = 'qs_test_lib_job_id'
  const jobStartedKey = 'qs_test_lib_job_started_at'

  function bytes (n) {
    if (!n && n !== 0) return ''
    const units = ['B', 'KB', 'MB', 'GB', 'TB']
    let i = 0
    let v = n
    while (v >= 1024 && i < units.length - 1) { v /= 1024; i++ }
    return `${v.toFixed(v >= 10 || i < 2 ? 0 : 1)} ${units[i]}`
  }

  function setProgress (pct, text, { indeterminate = false } = {}) {
    if (!progWrap || !progBar || !progTxt) return
    progWrap.classList.remove('d-none')
    if (indeterminate) {
      progBar.classList.add('progress-bar-striped', 'progress-bar-animated')
      progBar.style.width = '40%'
      progBar.textContent = ''
    } else {
      progBar.classList.remove('progress-bar-striped', 'progress-bar-animated')
      const p = Math.max(0, Math.min(100, Number.isFinite(pct) ? pct : 0))
      progBar.style.width = p + '%'
      progBar.textContent = p + '%'
    }
    progTxt.textContent = text || ''
  }

  function resetProgress () {
    if (!progWrap || !progBar || !progTxt) return
    progWrap.classList.add('d-none')
    progBar.classList.remove('progress-bar-striped', 'progress-bar-animated')
    progBar.style.width = '0%'
    progBar.textContent = '0%'
    progTxt.textContent = ''
  }

  function setTestLibSummaryState (state, text) {
    const normalized = state === 'ready' ? 'ready' : 'pending'
    const label = text || (normalized === 'ready' ? 'Ready' : 'Setup needed')
    if (testLibAccordionItem) {
      testLibAccordionItem.dataset.testLibState = normalized
    }
    if (testLibSummaryPill) {
      testLibSummaryPill.textContent = label
      testLibSummaryPill.classList.remove('start-app-state-ready', 'start-app-state-pending')
      testLibSummaryPill.classList.add(normalized === 'ready' ? 'start-app-state-ready' : 'start-app-state-pending')
    }
    if (testLibIntroCopyPending) {
      testLibIntroCopyPending.classList.toggle('d-none', normalized === 'ready')
    }
    if (testLibIntroCopyReady) {
      testLibIntroCopyReady.classList.toggle('d-none', normalized !== 'ready')
    }
  }

  function setScenarioNotFound (pathValue, opts = {}) {
    const showUnrecognized = Boolean(opts.unrecognized)
    setTestLibSummaryState('pending', 'Setup needed')
    testLibStatus.classList.remove('d-none', 'alert-success', 'alert-danger')
    testLibStatus.classList.add('alert-warning')
    statusMsg.replaceChildren()
    const strong = document.createElement('strong')
    strong.textContent = 'Test media libraries not found.'
    const note = document.createElement('span')
    note.className = 'ms-1'
    note.textContent = 'We recommend setting them up for testing with Kometa. Be patient as the repository is about 7GB.'
    statusMsg.append(strong, document.createTextNode(' '), note)
    if (pathValue) {
      const code = document.createElement('code')
      code.textContent = pathValue
      statusMsg.append(document.createElement('br'), code)
    }
    if (showUnrecognized) {
      const warn = document.createElement('div')
      warn.className = 'small text-danger mt-1'
      warn.textContent = 'Target path exists but does not look like test libraries.'
      statusMsg.appendChild(warn)
    }
    cloneBtn.classList.remove('d-none')
    purgeBtn.classList.add('d-none')
    updateRow?.classList.add('d-none')
  }

  function setScenarioFoundZip (data, pathValue) {
    setTestLibSummaryState('ready', 'Ready')
    testLibStatus.classList.remove('d-none', 'alert-warning', 'alert-danger')
    testLibStatus.classList.add('alert-success')
    statusMsg.replaceChildren()
    const strong = document.createElement('strong')
    strong.textContent = '✅ Test libraries already set up (ZIP install).'
    statusMsg.appendChild(strong)
    if (pathValue) {
      const code = document.createElement('code')
      code.textContent = pathValue
      statusMsg.append(document.createElement('br'), code)
    }
    if (data.local_sha && data.remote_sha) {
      const small = document.createElement('small')
      const localCode = document.createElement('code')
      const remoteCode = document.createElement('code')
      localCode.textContent = data.local_sha
      remoteCode.textContent = data.remote_sha
      small.append('Installed version: ', localCode, ' • Latest: ', remoteCode)
      statusMsg.append(document.createElement('br'), small)
    }
    cloneBtn.classList.add('d-none')
    purgeBtn.classList.remove('d-none')
    if (data.is_outdated) {
      updateRow?.classList.remove('d-none')
      if (localShaEl) localShaEl.textContent = data.local_sha || ''
      if (remoteShaEl) remoteShaEl.textContent = data.remote_sha || ''
    } else {
      updateRow?.classList.add('d-none')
    }
  }

  async function refreshStatus () {
    const res = await fetch('/check-test-libraries', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        quickstart_root: window.pageInfo.quickstart_root,
        use_config_dir: true
      })
    })
    const data = await res.json()
    const pathValue = data.target_path || ''
    if (!data.found) setScenarioNotFound(pathValue, { unrecognized: data.unrecognized })
    else setScenarioFoundZip(data, pathValue)
  }

  if (isManagedInstall && testLibStatus && statusMsg && cloneBtn && purgeBtn) {
    refreshStatus().catch(() => setScenarioNotFound(''))

    // PURGE (with confirm modal)
    purgeBtn.addEventListener('click', () => {
      const deleteModal = new bootstrap.Modal(document.getElementById('confirm-delete-test-libraries'))
      deleteModal.show()
    })

    document.getElementById('confirm-delete-test-libraries-btn').addEventListener('click', async () => {
      const deleteModalEl = document.getElementById('confirm-delete-test-libraries')
      const deleteModal = bootstrap.Modal.getInstance(deleteModalEl)
      deleteModal.hide()

      const prevText = cloneBtn.textContent
      purgeBtn.disabled = true
      setButtonSpinner(purgeBtn, 'Purging...')

      try {
        const res = await fetch('/purge-test-libraries', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            quickstart_root: window.pageInfo.quickstart_root,
            use_config_dir: true
          })
        }).then(r => r.json())

        purgeBtn.disabled = false
        setButtonIconAndText(purgeBtn, 'bi bi-trash3 me-1', 'Delete Test Libraries')

        if (res.success) {
          showToast('success', res.message)
          setScenarioNotFound(res.message.replace('Test libraries deleted at: ', ''))
          setButtonIdle(prevText || 'Download Test Libraries')
          resetProgress()
        } else {
          showToast('error', res.message)
        }
      } catch (err) {
        purgeBtn.disabled = false
        setButtonIconAndText(purgeBtn, 'bi bi-trash3 me-1', 'Delete Test Libraries')
        showToast('error', `Failed to purge: ${err.message}`)
      }
    })

    function setPathsStatus (text, isError = false) {
      if (!pathsStatus) return
      pathsStatus.textContent = text || ''
      pathsStatus.classList.remove('text-danger', 'text-success', 'text-muted')
      if (!text) {
        pathsStatus.classList.add('text-muted')
        return
      }
      pathsStatus.classList.add(isError ? 'text-danger' : 'text-success')
    }

    async function saveTestLibPaths (confirmOverride = false) {
      if (!savePathsBtn) return
      savePathsBtn.disabled = true
      savePathsBtn.textContent = 'Saving...'
      setPathsStatus('Validating paths...')

      if (typeof PathValidation !== 'undefined' && PathValidation.validateAll) {
        const validPaths = PathValidation.validateAll(document)
        if (!validPaths) {
          savePathsBtn.disabled = false
          savePathsBtn.textContent = 'Save Paths'
          setPathsStatus('Please fix invalid paths.', true)
          showToast('error', 'Please fix invalid path fields before saving.')
          return
        }
      }

      const payload = {
        quickstart_root: window.pageInfo.quickstart_root,
        temp_path: tempPathInput ? tempPathInput.value.trim() : '',
        final_path: finalPathInput ? finalPathInput.value.trim() : '',
        confirm: confirmOverride
      }

      try {
        const res = await fetch('/test-libraries-settings', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        })
        const data = await res.json()

        if (!res.ok && data && data.needs_confirm) {
          savePathsBtn.disabled = false
          savePathsBtn.textContent = 'Save Paths'
          setPathsStatus('')
          const msg = data.message || 'Paths need confirmation.'
          if (window.confirm(`${msg}\n\nContinue anyway?`)) {
            await saveTestLibPaths(true)
          }
          return
        }

        if (!res.ok || !data.success) {
          throw new Error(data.message || 'Failed to save paths.')
        }

        if (data.temp_path && tempPathInput) tempPathInput.value = data.temp_path
        if (data.final_path && finalPathInput) finalPathInput.value = data.final_path
        setPathsStatus('Saved.')
        showToast('success', data.message || 'Test library paths saved.')
        await refreshStatus()
      } catch (err) {
        setPathsStatus('Failed to save.', true)
        showToast('error', err.message || 'Failed to save paths.')
      } finally {
        savePathsBtn.disabled = false
        savePathsBtn.textContent = 'Save Paths'
      }
    }

    if (savePathsBtn) {
      savePathsBtn.addEventListener('click', (e) => {
        e.preventDefault()
        saveTestLibPaths().catch(() => {})
      })
    }

    // DOWNLOAD / UPDATE flow (start + poll)
    let running = false

    function setPhase (msg) {
      baseBtnMsg = msg // keep only the word; the timer appends (mm:ss)
      const s = Math.floor((Date.now() - startedAt) / 1000)
      const m = String(Math.floor(s / 60)).padStart(2, '0')
      const ss = String(s % 60).padStart(2, '0')
      updateButtonLabel(`${baseBtnMsg}  (${m}:${ss})`)
    }

    async function pollJob (jobId) {
      let lastDownloaded = 0
      let lastTs = Date.now()

      try {
        let done = false
        while (!done) {
          const jobRes = await fetch(`/background-jobs/${encodeURIComponent(jobId)}`).then(r => r.json())
          if (!jobRes.success || !jobRes.job) throw new Error(jobRes.error || jobRes.message || 'Progress error')
          const prog = jobRes.job

          const phase = prog.phase
          if (phase === 'download') {
            const hasTotal = Number.isFinite(prog.total) && prog.total > 0
            const isEstimated = prog.estimated === true
            let pct = Number.isFinite(prog.pct) ? prog.pct : null
            if (pct === null && hasTotal && Number.isFinite(prog.downloaded)) {
              pct = Math.max(0, Math.min(100, Math.floor((prog.downloaded || 0) * 100 / prog.total)))
            }
            const estimateTooSmall = isEstimated && Number.isFinite(prog.downloaded) && prog.total > 0 && prog.downloaded > prog.total
            const now = Date.now()
            const dt = Math.max(1, now - lastTs) / 1000
            const deltaBytes = (prog.downloaded || 0) - lastDownloaded
            const speedStr = deltaBytes > 0 ? `${bytes(deltaBytes / dt)}/s` : ''
            lastDownloaded = prog.downloaded || 0
            lastTs = now

            setPhase('Downloading...')

            if (pct === null || estimateTooSmall) {
              const speedNote = speedStr ? `• ${speedStr}` : ''
              const sizeNote = estimateTooSmall ? '• estimate too small' : '• size unknown'
              setProgress(40, `Downloading... ${bytes(prog.downloaded || 0)} ${speedNote} ${sizeNote}`, { indeterminate: true })
            } else {
              const totalStr = hasTotal ? ` / ${bytes(prog.total)}` : ''
              const estimateLabel = ''
              setProgress(pct, `Downloading... ${bytes(prog.downloaded || 0)}${totalStr} (${pct}%) ${speedStr ? `• ${speedStr}` : ''}${estimateLabel}`)
            }
          } else if (phase === 'extract') {
            setPhase('Extracting...')
            setProgress(prog.pct || 0, `Extracting... ${prog.files_done || 0}/${prog.files_total || 0} files`)
          } else if (phase === 'finalize') {
            setPhase('Finalizing...')
            setProgress(prog.pct || 95, 'Finalizing...')
          } else if (phase === 'done') {
            setPhase('Completed.')
            setProgress(100, 'Completed.')
            done = true
          } else if (phase === 'error') {
            throw new Error(prog.text || 'Unknown error')
          }

          await new Promise((resolve) => setTimeout(resolve, 1000))
        }

        await refreshStatus()
        showToast('success', 'Test libraries installed/updated successfully.')
      } catch (err) {
        setTestLibSummaryState('pending', 'Setup needed')
        testLibStatus.classList.remove('alert-success', 'alert-warning')
        testLibStatus.classList.add('alert-danger')
        const errorStrong = document.createElement('strong')
        errorStrong.textContent = `❌ ${String(err.message || err)}`
        statusMsg.replaceChildren(errorStrong)
        showToast('error', String(err.message || err))
      } finally {
        running = false
        clearStoredJob()
        stopElapsedTimer()
        setButtonIdle('Download Again')
        if (updateBtn) updateBtn.disabled = false
      }
    }

    async function startJobAndPoll () {
      if (running) return
      running = true

      const isUpdate = updateRow && !updateRow.classList.contains('d-none')
      baseBtnMsg = isUpdate ? 'Updating...' : 'Downloading...'

      setButtonBusy(`${baseBtnMsg} (00:00)`)
      if (updateBtn) updateBtn.disabled = true
      resetProgress()
      setProgress(0, isUpdate ? 'Preparing update...' : 'Preparing download...')
      startElapsedTimer()

      // 1) Start job
      let jobId = null
      try {
        const startRes = await fetch('/clone-test-libraries-start', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            quickstart_root: window.pageInfo.quickstart_root,
            use_config_dir: true
          })
        }).then(r => r.json())
        if (!startRes.success) throw new Error(startRes.message || 'Failed to start')
        jobId = startRes.job_id
        const jobStartedAt = Number(startRes.started_at)
        storeJob(jobId, Number.isFinite(jobStartedAt) ? jobStartedAt * 1000 : undefined)
      } catch (err) {
        running = false
        stopElapsedTimer()
        setButtonIdle('Download Again')
        if (updateBtn) updateBtn.disabled = false
        showToast('error', `Failed to start: ${err.message}`)
        return
      }

      await pollJob(jobId)
    }

    // Buttons
    cloneBtn.addEventListener('click', (e) => {
      e.preventDefault()
      startJobAndPoll()
    })

    if (updateBtn && !updateBtn.dataset.bound) {
      updateBtn.dataset.bound = '1'
      updateBtn.addEventListener('click', (e) => {
        e.preventDefault()
        startJobAndPoll()
      })
    }

    // Resume any in-flight job after refresh/navigation
    function resumeJob (jobId, startedAtMs) {
      running = true
      baseBtnMsg = 'Resuming...'
      setButtonBusy(`${baseBtnMsg} (00:00)`)
      if (updateBtn) updateBtn.disabled = true
      resetProgress()
      setProgress(40, 'Resuming download...', { indeterminate: true })
      startElapsedTimer(Number.isFinite(startedAtMs) ? startedAtMs : undefined)

      fetch(`/background-jobs/${encodeURIComponent(jobId)}`)
        .then(r => r.json())
        .then(data => {
          if (!data.success || !data.job) throw new Error(data.error || data.message || 'Unknown job')
          return pollJob(jobId)
        })
        .catch(() => {
          running = false
          clearStoredJob()
          stopElapsedTimer()
          setButtonIdle('Download Test Libraries')
          if (updateBtn) updateBtn.disabled = false
          resetProgress()
        })
    }

    const stored = getStoredJob()
    if (stored.jobId && !running) {
      resumeJob(stored.jobId, stored.startedAt)
    } else {
      fetch('/background-jobs/active?job_type=test_library_install')
        .then(r => r.json())
        .then(data => {
          if (!data.success || !data.active || !data.job || !data.job.job_id || running) return
          const startedAtSec = Number(data.job.started_epoch)
          const startedAtMs = Number.isFinite(startedAtSec) ? startedAtSec * 1000 : undefined
          storeJob(data.job.job_id, startedAtMs)
          resumeJob(data.job.job_id, startedAtMs)
        })
        .catch(() => {})
    }
  }
})
