import { clearField, initApiKeyFromUrl, togglePwd } from './api.js';
import { clearBatchBubbles, onBatchBubbleSearch, toggleBatchBubble } from './batch_bubbles.js';
import {
  abandonBatchNotFound,
  abandonBatchSingleIssue,
  exportBatchIssuesReport,
  refreshBatchIssuesReport,
  retryBatchAllUnresolved,
  retryBatchSingleIssue,
  retryBatchTransientErrors,
  setBatchIssuesFilter,
  setGamelistContentMode
} from './batch_marquee_pack.js';
import { I18N, getCurrentUiLang, setCurrentUiLang, t } from './i18n/index.js';
import {
  jumpToStudioChapter,
  onStudioScrub,
  redrawCurrentStudioFrame,
  studioStepFrame,
  toggleStudioPlay
} from './simulator.js';
import { uiState } from './state.js';
import {
  applyTagPickerModal,
  bindTagModalEscapeListener,
  clearAllTagModal,
  closeTagPickerModal,
  openTagPickerModal,
  renderTagPickerOptions,
  selectVisibleTagModal,
  toggleTagModalItem
} from './tag_picker.js';
import {
  controlDmd,
  jumpToQueueStudio,
  purgeDmdClient,
  renderClients,
  renderHealth,
  renderRuntimeSummary,
  renderSeen,
  renderVaultStatus,
  switchTab
} from './tabs/overview.js';
import {
  moveDomainSource,
  onSourcePrimaryChange,
  onSourceSecondaryChange,
  onSourceStrategyChange,
  renderProviders,
  renderSourceBadge,
  toggleDomainSource
} from './tabs/source_chains.js';
import {
  closeProfileEditor,
  deleteDmdProfile,
  jumpToQueueFromInspector,
  onPlSlotCount,
  onPlSlotToggle,
  onProfileLangChange,
  openProfileEditor,
  openStudioFromInspector,
  removeSlotTag,
  renderPlaylistEditorRows,
  saveDmdProfile
} from './tabs/profile_editor.js';
import {
  evictOnDemandCache,
  loadHealthAndConfig,
  populateConfigForm,
  refreshAll,
  resetHistory,
  saveApiKeys,
  saveConfig,
  saveServerConfig,
  saveSourcePolicies,
  syncMdnsUi,
  syncMqttModeUi,
  syncReferentials
} from './tabs/runtime_config.js';
import {
  enqueueStudioSim,
  onStudioTargetDmdChange,
  onStudioTopDmdChange,
  renderStudioActiveDmdBanner,
  requestStudioCardPreviewNow,
  runStudioFullPreview,
  saveStudioStyleToDmdProfile,
  skipStudioTargetDmd,
  syncStudioResFromActiveDmd
} from './tabs/studio_actions.js';
import {
  loadStudioFilters,
  markStudioFullDirty,
  onStudioAccentModeChange,
  openCandidateInStudio,
  openStudioForDmd,
  openStudioForDmdDomain,
  openStudioForDmdDomainFromEditor,
  returnToDmdRotationEditor,
  runStudioSearch,
  scheduleStudioCardPreview,
  selectStudioCandidate,
  selectStudioDomainProfile,
  selectStudioLayout,
  setStudioBaseRes,
  toggleStudioTate,
  updateStudioDomainTabsUi,
  updateStudioSliderLabels
} from './tabs/studio_controls.js';
import {
  enqueueCandidate,
  loadDomainFilters,
  loadTargetDmdQueue,
  previewCandidate,
  removeQueueItem,
  runCandidateSearch,
  runLiveTest,
  runPreviewTest,
  skipSelectedDmd
} from './tabs/tester_queue.js';
import {
  applyGamelistSystemModal,
  bindGamelistModalEscapeListener,
  clearAllGamelistSystems,
  closeGamelistSystemModal,
  fetchConsoleGamelists,
  onBatchGamelistFilesSelected,
  onBatchGamelistSysOverrideChange,
  openGamelistSystemModal,
  renderGamelistSummaryBar,
  renderGamelistSystemModal,
  selectAllGamelistSystems,
  toggleGamelistSystemItem
} from './batch_gamelist.js';
import {
  attachNewFolderToActiveBatchJob,
  controlActiveBatchJob,
  dismissActiveBatchJob,
  loadBatchFilterOptions,
  onBatchChapterToggleManual,
  onBatchDurationChange,
  onBatchImportDmdProfileChange,
  onBatchResolutionPresetChange,
  onBatchWorkersLiveChange,
  reattachActiveBatchJobOnLoad,
  reconnectSavedBatchFolder,
  selectBatchCardLayout,
  selectBatchOutputFolder,
  selectBatchPreset,
  setBatchMode,
  startBatchScrapeJob,
  toggleBatchAdvanced
} from './tabs/batch_scraper.js';
import {
  onBatchAccentModeChange,
  populateBatchDmdProfileSelector,
  redrawBatchCardPreviewFrame,
  requestBatchCardPreviewNow,
  runBatchSampleSearch,
  scheduleBatchCardPreview,
  setBatchBaseRes,
  syncBatchGeometryUi,
  toggleBatchTate,
  updateBatchCardSliderLabels
} from './batch_studio_parity.js';
import { checkSystemUpdate, dismissUpdateBanner, renderUpdateBanner } from './update_banner.js';

export function setUiLang(lang) {
  const effectiveLang = setCurrentUiLang(lang);
  try {
    localStorage.setItem('dmd_showcase_ui_lang', effectiveLang);
  } catch (_) {}
  document.documentElement.lang = effectiveLang;
  const sel = document.getElementById('ui-lang');
  if (sel) sel.value = effectiveLang;
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const k = el.getAttribute('data-i18n');
    if (I18N[effectiveLang][k] || I18N.en[k]) el.textContent = t(k);
  });
  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
    const k = el.getAttribute('data-i18n-placeholder');
    if (I18N[effectiveLang][k] || I18N.en[k]) el.placeholder = t(k);
  });
  syncMqttModeUi();
  syncMdnsUi();
  renderRuntimeSummary(uiState.lastServerConfig, uiState.lastHealth);
  renderVaultStatus(uiState.lastVaultStatus);
  renderProviders(uiState.lastProviders, uiState.lastSourcePolicies);
  renderClients(uiState.lastClients);
  renderSeen(uiState.lastSeenStats);
  if (uiState.lastHealth) renderHealth(uiState.lastHealth);
  renderUpdateBanner(uiState.lastUpdateInfo);
  loadDomainFilters();
  loadStudioFilters();
  loadBatchFilterOptions();
  renderGamelistSummaryBar();
  populateBatchDmdProfileSelector();
  updateStudioSliderLabels();
  updateBatchCardSliderLabels();
  updateStudioDomainTabsUi();
  renderStudioActiveDmdBanner();
  const profCard = document.getElementById('dmd-profile-editor-card');
  if (profCard && profCard.style.display !== 'none') {
    renderPlaylistEditorRows();
  }
}

const WINDOW_HANDLERS = {
  abandonBatchNotFound,
  abandonBatchSingleIssue,
  applyGamelistSystemModal,
  applyTagPickerModal,
  attachNewFolderToActiveBatchJob,
  clearAllGamelistSystems,
  clearAllTagModal,
  clearBatchBubbles,
  clearField,
  closeGamelistSystemModal,
  closeProfileEditor,
  closeTagPickerModal,
  controlActiveBatchJob,
  controlDmd,
  deleteDmdProfile,
  dismissActiveBatchJob,
  dismissUpdateBanner,
  enqueueCandidate,
  enqueueStudioSim,
  evictOnDemandCache,
  exportBatchIssuesReport,
  fetchConsoleGamelists,
  jumpToQueueFromInspector,
  jumpToQueueStudio,
  jumpToStudioChapter,
  loadBatchFilterOptions,
  loadDomainFilters,
  loadStudioFilters,
  loadTargetDmdQueue,
  markStudioFullDirty,
  moveDomainSource,
  onBatchAccentModeChange,
  onBatchBubbleSearch,
  onBatchChapterToggleManual,
  onBatchDurationChange,
  onBatchGamelistFilesSelected,
  onBatchGamelistSysOverrideChange,
  onBatchImportDmdProfileChange,
  onBatchResolutionPresetChange,
  onBatchWorkersLiveChange,
  onPlSlotCount,
  onPlSlotToggle,
  onProfileLangChange,
  onSourcePrimaryChange,
  onSourceSecondaryChange,
  onSourceStrategyChange,
  onStudioAccentModeChange,
  onStudioScrub,
  onStudioTargetDmdChange,
  onStudioTopDmdChange,
  openCandidateInStudio,
  openGamelistSystemModal,
  openProfileEditor,
  openStudioForDmd,
  openStudioForDmdDomain,
  openStudioForDmdDomainFromEditor,
  openStudioFromInspector,
  openTagPickerModal,
  populateConfigForm,
  previewCandidate,
  purgeDmdClient,
  reconnectSavedBatchFolder,
  redrawBatchCardPreviewFrame,
  redrawCurrentStudioFrame,
  refreshAll,
  refreshBatchIssuesReport,
  removeQueueItem,
  removeSlotTag,
  renderGamelistSystemModal,
  renderSourceBadge,
  renderTagPickerOptions,
  requestBatchCardPreviewNow,
  requestStudioCardPreviewNow,
  resetHistory,
  retryBatchAllUnresolved,
  retryBatchSingleIssue,
  retryBatchTransientErrors,
  returnToDmdRotationEditor,
  runBatchSampleSearch,
  runCandidateSearch,
  runLiveTest,
  runPreviewTest,
  runStudioFullPreview,
  runStudioSearch,
  saveApiKeys,
  saveConfig,
  saveDmdProfile,
  saveServerConfig,
  saveSourcePolicies,
  saveStudioStyleToDmdProfile,
  scheduleBatchCardPreview,
  scheduleStudioCardPreview,
  selectAllGamelistSystems,
  selectBatchCardLayout,
  selectBatchOutputFolder,
  selectBatchPreset,
  selectStudioCandidate,
  selectStudioDomainProfile,
  selectStudioLayout,
  selectVisibleTagModal,
  setBatchBaseRes,
  setBatchIssuesFilter,
  setBatchMode,
  setGamelistContentMode,
  setStudioBaseRes,
  setUiLang,
  skipSelectedDmd,
  skipStudioTargetDmd,
  startBatchScrapeJob,
  studioStepFrame,
  switchTab,
  syncBatchGeometryUi,
  syncMdnsUi,
  syncMqttModeUi,
  syncReferentials,
  syncStudioResFromActiveDmd,
  toggleBatchAdvanced,
  toggleBatchBubble,
  toggleBatchTate,
  toggleDomainSource,
  toggleGamelistSystemItem,
  togglePwd,
  toggleStudioPlay,
  toggleStudioTate,
  toggleTagModalItem,
  updateBatchCardSliderLabels,
  updateStudioSliderLabels
};

if (typeof window !== 'undefined') {
  Object.assign(window, WINDOW_HANDLERS);
  initApiKeyFromUrl();
  bindTagModalEscapeListener();
  bindGamelistModalEscapeListener();
  setUiLang(getCurrentUiLang());
  loadHealthAndConfig(true);
  reattachActiveBatchJobOnLoad();
  checkSystemUpdate(false);
  setInterval(() => loadHealthAndConfig(false), 3000);
  setInterval(() => reattachActiveBatchJobOnLoad(), 8000);
  setInterval(() => checkSystemUpdate(false), 3600000);
}
