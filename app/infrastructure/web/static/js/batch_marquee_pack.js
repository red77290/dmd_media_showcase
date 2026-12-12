/**
 * Gamelist Content Mode Selector (Videos / Marquees / Both) & Structured Issues Report Panel
 * (`static/js/batch_marquee_pack.js`).
 *
 * Keeps Tab #7 modular (`<= 600` lines per ES module) with full Pause/Stop/Resume,
 * transient-error retry, not-found abandon, and JSON report export support.
 */

import { apiFetch, esc } from './api.js';
import { t } from './i18n/index.js';

export const marqueePackUiState = {
  contentMode: 'both',
  activeJobId: '',
  filterCategory: 'all',
  lastSummaryKey: '',
  lastReport: null,
  onJobUpdated: null
};

export function registerMarqueeJobUpdateCallback(fn) {
  marqueePackUiState.onJobUpdated = typeof fn === 'function' ? fn : null;
}

export function getGamelistContentMode() {
  return marqueePackUiState.contentMode || 'both';
}

export function setGamelistContentMode(mode) {
  const norm = ['showcase_only', 'marquee_only', 'both'].includes(mode) ? mode : 'both';
  marqueePackUiState.contentMode = norm;

  document.querySelectorAll('.gl-content-mode-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.glContent === norm);
  });

  const legacyChk = document.getElementById('batch-marquee-png');
  if (legacyChk) {
    legacyChk.checked = norm !== 'showcase_only';
  }
  syncBatchGamelistVisibility('recalbox_gamelist');
}

export function syncBatchGamelistVisibility(batchMode) {
  const isGl = batchMode === 'recalbox_gamelist';
  const cMode = getGamelistContentMode();
  const isMarqueeOnly = isGl && cMode === 'marquee_only';
  const showMarqueeOpts = isGl && cMode !== 'showcase_only';

  const mqPanel = document.getElementById('batch-marquee-options-panel');
  if (mqPanel) mqPanel.style.display = showMarqueeOpts ? '' : 'none';

  const fmtWrap = document.getElementById('batch-gl-format-field');
  if (fmtWrap) fmtWrap.style.display = isMarqueeOnly ? 'none' : '';

  const showcaseOnlyControls = document.getElementById('batch-showcase-media-controls');
  if (showcaseOnlyControls) showcaseOnlyControls.style.display = isMarqueeOnly ? 'none' : '';

  const videoDurWrap = document.getElementById('batch-video-dur-field');
  if (videoDurWrap) videoDurWrap.style.display = isMarqueeOnly ? 'none' : '';

  const lmhWrap = document.getElementById('batch-lmh-field');
  if (lmhWrap) lmhWrap.style.display = isMarqueeOnly ? 'none' : '';
}

export function getMarqueePackPayloadSlice(detectedManufacturers = []) {
  const incGamesEl = document.getElementById('batch-mq-inc-games');
  const incSysEl = document.getElementById('batch-mq-inc-systems');
  const incPubEl = document.getElementById('batch-mq-inc-publishers');
  const stratEl = document.getElementById('batch-mq-strategy');
  const missingEl = document.getElementById('batch-mq-only-missing');

  return {
    gamelist_content_mode: getGamelistContentMode(),
    marquee_options: {
      include_games: incGamesEl ? Boolean(incGamesEl.checked) : true,
      include_systems: incSysEl ? Boolean(incSysEl.checked) : true,
      include_publishers: incPubEl ? Boolean(incPubEl.checked) : true,
      fit_strategy: (stratEl && stratEl.value) ? stratEl.value : 'auto',
      only_missing_from_pixelcade: missingEl ? Boolean(missingEl.checked) : false,
      preserve_recalbox_folders: true,
      publishers: Array.isArray(detectedManufacturers) ? detectedManufacturers : []
    },
    manufacturers: Array.isArray(detectedManufacturers) ? detectedManufacturers : []
  };
}

export function renderDetectedPublishersPill(manufacturers = []) {
  const el = document.getElementById('batch-mq-publishers-badge');
  if (!el) return;
  const list = Array.isArray(manufacturers) ? manufacturers.filter(Boolean) : [];
  if (!list.length) {
    el.textContent = t('batch_mq_pubs_default_hint');
    return;
  }
  const preview = list.slice(0, 6).join(', ');
  const tail = list.length > 6 ? ` +${list.length - 6}` : '';
  el.textContent = t('batch_mq_pubs_detected_fmt', { n: list.length, list: `${preview}${tail}` });
}

export function updateBatchIssuesPanel(snap) {
  const panel = document.getElementById('batch-issues-panel');
  if (!panel) return;
  if (!snap || !snap.job_id) {
    panel.style.display = 'none';
    marqueePackUiState.activeJobId = '';
    marqueePackUiState.lastReport = null;
    return;
  }

  marqueePackUiState.activeJobId = snap.job_id;
  const summary = snap.issues_summary || { total: 0, transient_error: 0, not_found: 0, abandoned: 0 };
  const total = Number(summary.total || 0);
  if (total <= 0) {
    panel.style.display = 'none';
    marqueePackUiState.lastSummaryKey = '';
    marqueePackUiState.lastReport = null;
    return;
  }

  panel.style.display = '';
  const summaryEl = document.getElementById('batch-issues-summary-badges');
  if (summaryEl) {
    summaryEl.innerHTML =
      `<span class="pill warn">🟡 ${esc(t('batch_issue_transient_lbl'))}: ${Number(summary.transient_error || 0)}</span> ` +
      `<span class="pill danger">🔴 ${esc(t('batch_issue_not_found_lbl'))}: ${Number(summary.not_found || 0)}</span> ` +
      `<span class="badge">⚫ ${esc(t('batch_issue_abandoned_lbl'))}: ${Number(summary.abandoned || 0)}</span>`;
  }

  const btnRetryTrans = document.getElementById('btn-batch-retry-transient');
  if (btnRetryTrans) btnRetryTrans.disabled = Number(summary.transient_error || 0) <= 0;
  const btnAbandonNf = document.getElementById('btn-batch-abandon-not-found');
  if (btnAbandonNf) btnAbandonNf.disabled = Number(summary.not_found || 0) <= 0;

  const key = `${snap.job_id}:${total}:${summary.transient_error}:${summary.not_found}:${summary.abandoned}:${snap.status}`;
  if (key !== marqueePackUiState.lastSummaryKey) {
    marqueePackUiState.lastSummaryKey = key;
    refreshBatchIssuesReport();
  }
}

export async function refreshBatchIssuesReport() {
  const jobId = marqueePackUiState.activeJobId;
  if (!jobId) return;
  try {
    const cat = marqueePackUiState.filterCategory || 'all';
    const r = await apiFetch(
      `/api/v1/batch-scraper/jobs/${encodeURIComponent(jobId)}/report?category=${encodeURIComponent(cat)}&limit=500`
    );
    if (!r.ok) return;
    const data = await r.json();
    marqueePackUiState.lastReport = data;
    renderBatchIssuesTable(data.issues || []);
  } catch (_) {}
}

export function setBatchIssuesFilter(category) {
  marqueePackUiState.filterCategory = category || 'all';
  document.querySelectorAll('.batch-issue-filter-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.issueFilter === marqueePackUiState.filterCategory);
  });
  refreshBatchIssuesReport();
}

function renderBatchIssuesTable(issues) {
  const tbody = document.getElementById('batch-issues-tbody');
  if (!tbody) return;
  if (!Array.isArray(issues) || !issues.length) {
    tbody.innerHTML = `<tr><td colspan="5" style="color:var(--muted)">${esc(t('batch_issues_empty'))}</td></tr>`;
    return;
  }
  tbody.innerHTML = issues.map(iss => {
    const safeKey = esc(iss.item_key).replace(/'/g, "\\'");
    const cat = String(iss.category || 'not_found');
    const pillCls = cat === 'transient_error' ? 'warn' : (cat === 'abandoned' ? '' : 'danger');
    const catTxt = cat === 'transient_error'
      ? `🟡 ${t('batch_issue_transient_lbl')}`
      : (cat === 'abandoned' ? `⚫ ${t('batch_issue_abandoned_lbl')}` : `🔴 ${t('batch_issue_not_found_lbl')}`);
    return (
      `<tr>` +
      `<td><code>${esc(iss.system || iss.kind)}</code></td>` +
      `<td><b>${esc(iss.label)}</b><br><small style="color:var(--muted)">${esc(iss.target_relpath)}</small></td>` +
      `<td><span class="pill ${pillCls}">${esc(catTxt)}</span></td>` +
      `<td style="font-size:0.78rem;color:var(--muted)">${esc(iss.reason || '—')} <small>(×${Number(iss.attempts || 1)})</small></td>` +
      `<td class="actions-cell">` +
      `<button type="button" class="secondary mini-btn" onclick="retryBatchSingleIssue('${safeKey}')">🔄</button> ` +
      (cat !== 'abandoned'
        ? `<button type="button" class="secondary mini-btn" onclick="abandonBatchSingleIssue('${safeKey}')">🚫</button>`
        : '') +
      `</td></tr>`
    );
  }).join('');
}

async function postIssueAction(endpoint, payload) {
  const jobId = marqueePackUiState.activeJobId;
  if (!jobId) return;
  try {
    const r = await apiFetch(`/api/v1/batch-scraper/jobs/${encodeURIComponent(jobId)}/issues/${endpoint}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!r.ok) return;
    const data = await r.json();
    if (data && data.job && marqueePackUiState.onJobUpdated) {
      marqueePackUiState.onJobUpdated(data.job, endpoint === 'retry');
    }
    marqueePackUiState.lastSummaryKey = '';
    await refreshBatchIssuesReport();
  } catch (_) {}
}

export function retryBatchTransientErrors() {
  return postIssueAction('retry', { only_transient: true, include_abandoned: false });
}

export function retryBatchAllUnresolved() {
  return postIssueAction('retry', { only_transient: false, include_abandoned: false });
}

export function retryBatchSingleIssue(itemKey) {
  return postIssueAction('retry', { item_keys: [itemKey], only_transient: false, include_abandoned: true });
}

export function abandonBatchNotFound() {
  return postIssueAction('abandon', { only_not_found: true });
}

export function abandonBatchSingleIssue(itemKey) {
  return postIssueAction('abandon', { item_keys: [itemKey], only_not_found: false });
}

export function exportBatchIssuesReport() {
  const rep = marqueePackUiState.lastReport;
  if (!rep) return;
  const blob = new Blob([JSON.stringify(rep, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `marquee_report_${rep.job_id || 'batch'}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
