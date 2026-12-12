/**
 * Recalbox / Batocera / RetroPie Console Scanner, `roms/` Folder Importer,
 * and System Selection Popup Modal (`static/js/batch_gamelist.js`).
 */

import { apiFetch, clampIntInput, esc } from './api.js';
import { renderDetectedPublishersPill } from './batch_marquee_pack.js';
import { getCurrentUiLang, t } from './i18n/index.js';

const CONSOLE_PREFS_KEY = 'dmd_showcase_console_scan_v1';

export const gamelistUiState = {
  files: [],
  preview: null,
  selectedSystems: new Set(),
  manufacturers: [],
  modalOpen: false,
  modalDraftSelected: new Set(),
  sourceLabel: '',
  detectedOs: '',
  isScanning: false
};

function setStatusMsg(msg, isError) {
  const el = document.getElementById('batch-status-msg');
  if (!el) return;
  el.style.color = isError ? 'var(--red)' : 'var(--green)';
  el.textContent = msg || '';
}

function isBatchTateSelected() {
  const w = clampIntInput('batch-width', 16, 512, 128);
  const h = clampIntInput('batch-height', 16, 512, 32);
  return h > w;
}

function getSelectedLang() {
  const langEl = document.getElementById('batch-lang');
  return (langEl && langEl.value) ? langEl.value : getCurrentUiLang();
}

export function restoreSavedConsolePrefs() {
  if (typeof localStorage === 'undefined') return;
  try {
    const raw = localStorage.getItem(CONSOLE_PREFS_KEY);
    if (!raw) return;
    const saved = JSON.parse(raw);
    const hostEl = document.getElementById('batch-gl-host');
    const presetEl = document.getElementById('batch-gl-preset');
    const userEl = document.getElementById('batch-gl-user');
    if (hostEl && saved.host && !hostEl.value) hostEl.value = String(saved.host);
    if (presetEl && saved.preset) presetEl.value = String(saved.preset);
    if (userEl && saved.username && !userEl.value) userEl.value = String(saved.username);
  } catch (_) {}
}

function saveConsolePrefs(host, preset, username) {
  if (typeof localStorage === 'undefined') return;
  try {
    // Never persist SSH passwords in localStorage
    localStorage.setItem(CONSOLE_PREFS_KEY, JSON.stringify({
      host: String(host || '').trim(),
      preset: String(preset || 'auto'),
      username: String(username || '').trim()
    }));
  } catch (_) {}
}

export function populateGamelistSysSelect(systemsList) {
  const sel = document.getElementById('batch-gamelist-sys-hint');
  if (!sel) return;
  const prev = sel.value || '';
  const items = Array.isArray(systemsList) ? systemsList.slice() : [];
  items.sort((a, b) => String(a.label || a.id).localeCompare(String(b.label || b.id)));
  let html = `<option value="">${esc(t('batch_gl_sys_auto'))}</option>`;
  items.forEach(it => {
    if (!it || !it.id) return;
    html += `<option value="${esc(it.id)}">${esc(it.label || it.id)} (${esc(it.id)})</option>`;
  });
  sel.innerHTML = html;
  if (prev && items.some(it => it && it.id === prev)) {
    sel.value = prev;
  }
}

export function getGamelistJobPayloadSlice() {
  const selected = Array.from(gamelistUiState.selectedSystems);
  if (!gamelistUiState.files.length) {
    return { files: [], selectedSystems: [], manufacturers: gamelistUiState.manufacturers || [] };
  }
  if (!selected.length) {
    return { files: [], selectedSystems: [], manufacturers: gamelistUiState.manufacturers || [] };
  }
  const selSet = new Set(selected);
  const filteredFiles = gamelistUiState.files.filter(f => !f.system || selSet.has(f.system));
  return {
    files: filteredFiles.length ? filteredFiles : gamelistUiState.files,
    selectedSystems: selected,
    manufacturers: gamelistUiState.manufacturers || []
  };
}

export function hasSelectedGamelistGames() {
  return gamelistUiState.files.length > 0 && gamelistUiState.selectedSystems.size > 0;
}

function getSystemDetailsList() {
  const prev = gamelistUiState.preview;
  if (!prev) return [];
  if (Array.isArray(prev.system_details) && prev.system_details.length) {
    return prev.system_details;
  }
  return (prev.systems || []).map(s => ({
    system: s,
    label: String(s).toUpperCase(),
    count: 0,
    target_dir: `showcase/${s}`
  }));
}

export function renderGamelistSummaryBar() {
  const summaryEl = document.getElementById('batch-gamelist-summary');
  if (!summaryEl) return;
  const details = getSystemDetailsList();
  if (!gamelistUiState.files.length || !details.length) {
    summaryEl.innerHTML = '';
    return;
  }

  const selDetails = details.filter(d => gamelistUiState.selectedSystems.has(d.system));
  const selectedGames = selDetails.reduce((acc, d) => acc + Number(d.count || 0), 0);
  const totalSys = details.length;
  const selSys = selDetails.length;

  let html = '';
  if (gamelistUiState.sourceLabel) {
    html += `<span class="pill info">🔌 ${esc(gamelistUiState.sourceLabel)}</span>`;
  }
  const countClass = selSys > 0 ? 'ok' : 'warn';
  html += `<span class="pill ${countClass}">✓ ${selectedGames} ${esc(t('batch_gl_games_detected'))} · ${selSys}/${totalSys} ${esc(t('batch_gl_systems_unit'))}</span>`;
  html += `<button type="button" class="tag-pick-btn" onclick="openGamelistSystemModal()">🎯 ${esc(t('batch_gl_btn_pick_systems'))} (${selSys}/${totalSys})</button>`;

  const maxBadges = 8;
  selDetails.slice(0, maxBadges).forEach(d => {
    html += `<span class="badge" title="${esc(d.target_dir || '')}">${esc(String(d.system).toUpperCase())} (${Number(d.count || 0)})</span>`;
  });
  if (selDetails.length > maxBadges) {
    html += `<span class="badge">+${selDetails.length - maxBadges}</span>`;
  }
  summaryEl.innerHTML = html;
}

async function parseAndApplyGamelistPayloads(payloads, sourceLabel, autoOpenModalIfMulti) {
  const r = await apiFetch('/api/v1/batch-scraper/gamelist/parse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      files: payloads,
      lang: getSelectedLang(),
      skip_hidden: true,
      skip_bios: true,
      is_tate: isBatchTateSelected(),
      include_marquee_png_companion: Boolean(document.getElementById('batch-marquee-png')?.checked)
    })
  });
  const d = await r.json();
  if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`);

  gamelistUiState.files = payloads;
  gamelistUiState.preview = d;
  gamelistUiState.sourceLabel = sourceLabel || '';
  gamelistUiState.detectedOs = '';
  gamelistUiState.selectedSystems = new Set((d.systems || []).filter(Boolean));
  renderGamelistSummaryBar();
  setStatusMsg('', false);

  if (autoOpenModalIfMulti && (d.system_details || d.systems || []).length > 1) {
    openGamelistSystemModal();
  }
}

export async function fetchConsoleGamelists() {
  if (gamelistUiState.isScanning) return;
  const hostEl = document.getElementById('batch-gl-host');
  const presetEl = document.getElementById('batch-gl-preset');
  const userEl = document.getElementById('batch-gl-user');
  const passEl = document.getElementById('batch-gl-pass');
  const btn = document.getElementById('btn-batch-gl-scan-console');

  const host = (hostEl ? hostEl.value : '').trim();
  if (!host) {
    setStatusMsg(t('batch_gl_err_need_host'), true);
    if (hostEl) hostEl.focus();
    return;
  }

  const preset = presetEl ? presetEl.value : 'auto';
  const username = (userEl ? userEl.value : '').trim();
  const password = passEl ? passEl.value : '';
  saveConsolePrefs(host, preset, username);

  gamelistUiState.isScanning = true;
  if (btn) {
    btn.disabled = true;
    btn.textContent = t('batch_gl_scanning_console');
  }
  setStatusMsg(t('batch_gl_scanning_console'), false);

  try {
    const r = await apiFetch('/api/v1/batch-scraper/gamelist/fetch-console', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        host,
        preset,
        username,
        password,
        port: 22,
        lang: getSelectedLang(),
        skip_hidden: true,
        skip_bios: true,
        is_tate: isBatchTateSelected(),
        include_marquee_png_companion: Boolean(document.getElementById('batch-marquee-png')?.checked)
      })
    });
    const d = await r.json();
    if (!r.ok) {
      if (r.status === 401 && userEl) userEl.focus();
      throw new Error(d.detail || `HTTP ${r.status}`);
    }

    gamelistUiState.files = Array.isArray(d.files) ? d.files : [];
    gamelistUiState.preview = d;
    gamelistUiState.detectedOs = String(d.detected_os || '').toUpperCase();
    gamelistUiState.sourceLabel = `${gamelistUiState.detectedOs || 'CONSOLE'} • ${d.host || host}`;
    gamelistUiState.selectedSystems = new Set((d.systems || []).filter(Boolean));
    gamelistUiState.manufacturers = Array.isArray(d.manufacturers) ? d.manufacturers : [];
    renderDetectedPublishersPill(gamelistUiState.manufacturers);

    renderGamelistSummaryBar();
    setStatusMsg(
      t('batch_gl_scan_ok_fmt', {
        n: Number(d.total_games || 0),
        s: (d.systems || []).length,
        os: gamelistUiState.detectedOs || 'Console'
      }),
      false
    );
    openGamelistSystemModal();
  } catch (err) {
    setStatusMsg(String(err.message || err), true);
  } finally {
    gamelistUiState.isScanning = false;
    if (btn) {
      btn.disabled = false;
      btn.textContent = t('batch_gl_btn_scan_console');
    }
  }
}

export async function onBatchGamelistFilesSelected(inputEl) {
  const fileList = inputEl && inputEl.files ? Array.from(inputEl.files) : [];
  const xmlFiles = fileList.filter(f => f && f.name && f.name.toLowerCase().endsWith('.xml'));
  if (!xmlFiles.length) {
    setStatusMsg(t('batch_err_no_xml'), true);
    return;
  }

  const payloads = [];
  for (const f of xmlFiles.slice(0, 128)) {
    const text = await f.text();
    const rel = f.webkitRelativePath || f.name;
    payloads.push({ relpath: rel, system: '', xml_content: text });
  }

  const sysHintEl = document.getElementById('batch-gamelist-sys-hint');
  const hint = sysHintEl ? sysHintEl.value.trim() : '';
  if (hint && payloads.length === 1) {
    payloads[0].system = hint;
  }

  const isFolderPick = Boolean(xmlFiles[0].webkitRelativePath);
  const srcLabel = isFolderPick
    ? `${xmlFiles[0].webkitRelativePath.split('/')[0]}/`
    : (payloads.length === 1 ? xmlFiles[0].name : `${payloads.length} XML`);

  try {
    await parseAndApplyGamelistPayloads(payloads, srcLabel, true);
  } catch (err) {
    setStatusMsg(String(err.message || err), true);
  }
}

export async function onBatchGamelistSysOverrideChange() {
  if (gamelistUiState.files.length !== 1) return;
  const sysHintEl = document.getElementById('batch-gamelist-sys-hint');
  const hint = sysHintEl ? sysHintEl.value.trim() : '';
  const updated = [{ ...gamelistUiState.files[0], system: hint }];
  try {
    await parseAndApplyGamelistPayloads(updated, gamelistUiState.sourceLabel, false);
  } catch (err) {
    setStatusMsg(String(err.message || err), true);
  }
}

export function openGamelistSystemModal() {
  const details = getSystemDetailsList();
  if (!details.length) return;
  gamelistUiState.modalOpen = true;
  gamelistUiState.modalDraftSelected = new Set(gamelistUiState.selectedSystems);

  const subEl = document.getElementById('gamelist-sys-modal-sub');
  if (subEl) {
    const totalGames = details.reduce((acc, d) => acc + Number(d.count || 0), 0);
    subEl.textContent = gamelistUiState.sourceLabel
      ? `${gamelistUiState.sourceLabel} · ${details.length} ${t('batch_gl_systems_unit')} · ${totalGames} ${t('batch_gl_games_detected')}`
      : `${details.length} ${t('batch_gl_systems_unit')} · ${totalGames} ${t('batch_gl_games_detected')}`;
  }

  const searchEl = document.getElementById('gamelist-sys-modal-search');
  if (searchEl) searchEl.value = '';
  renderGamelistSystemModal();

  const modal = document.getElementById('gamelist-sys-modal');
  if (modal) modal.classList.add('open');
  if (searchEl) setTimeout(() => searchEl.focus(), 30);
}

export function closeGamelistSystemModal() {
  gamelistUiState.modalOpen = false;
  const modal = document.getElementById('gamelist-sys-modal');
  if (modal) modal.classList.remove('open');
}

function getFilteredModalDetails() {
  const q = ((document.getElementById('gamelist-sys-modal-search') || {}).value || '').trim().toLowerCase();
  const details = getSystemDetailsList();
  if (!q) return details;
  return details.filter(d =>
    String(d.system || '').toLowerCase().includes(q) ||
    String(d.label || '').toLowerCase().includes(q) ||
    String(d.target_dir || '').toLowerCase().includes(q)
  );
}

export function renderGamelistSystemModal() {
  const body = document.getElementById('gamelist-sys-modal-body');
  const countEl = document.getElementById('gamelist-sys-modal-count');
  if (!body) return;

  const allDetails = getSystemDetailsList();
  const visible = getFilteredModalDetails();
  const draft = gamelistUiState.modalDraftSelected;

  if (!visible.length) {
    body.innerHTML = `<div class="muted" style="padding:18px;text-align:center">${esc(t('batch_gl_modal_no_match'))}</div>`;
  } else {
    body.innerHTML = `<div class="gl-sys-grid">` + visible.map(d => {
      const sel = draft.has(d.system);
      const safeSys = esc(d.system).replace(/'/g, "\\'");
      return `<button type="button" class="gl-sys-card${sel ? ' selected' : ''}" onclick="toggleGamelistSystemItem('${safeSys}')">
        <span class="gl-sys-check">${sel ? '✓' : ''}</span>
        <span class="gl-sys-info">
          <span class="gl-sys-name">${esc(d.label || d.system)} <small>(${esc(d.system)})</small></span>
          <span class="gl-sys-meta">${Number(d.count || 0)} ${esc(t('batch_gl_games_detected'))} · <code>${esc(d.target_dir || '')}</code></span>
        </span>
      </button>`;
    }).join('') + `</div>`;
  }

  if (countEl) {
    let selGames = 0;
    allDetails.forEach(d => {
      if (draft.has(d.system)) selGames += Number(d.count || 0);
    });
    countEl.textContent = t('batch_gl_modal_count_fmt', {
      s: draft.size,
      total: allDetails.length,
      g: selGames
    });
  }
}

export function toggleGamelistSystemItem(sysId) {
  const draft = gamelistUiState.modalDraftSelected;
  if (draft.has(sysId)) draft.delete(sysId);
  else draft.add(sysId);
  renderGamelistSystemModal();
}

export function selectAllGamelistSystems() {
  getFilteredModalDetails().forEach(d => gamelistUiState.modalDraftSelected.add(d.system));
  renderGamelistSystemModal();
}

export function clearAllGamelistSystems() {
  gamelistUiState.modalDraftSelected.clear();
  renderGamelistSystemModal();
}

export function applyGamelistSystemModal() {
  gamelistUiState.selectedSystems = new Set(gamelistUiState.modalDraftSelected);
  closeGamelistSystemModal();
  renderGamelistSummaryBar();
}

export function bindGamelistModalEscapeListener() {
  if (typeof document === 'undefined') return;
  document.addEventListener('keydown', ev => {
    if (ev.key === 'Escape' && gamelistUiState.modalOpen) {
      closeGamelistSystemModal();
    }
  });
}
