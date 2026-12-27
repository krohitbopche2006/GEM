// GeM Verify AI — Frontend Controller (Connected to Live FastAPI + SQLite + ChromaDB)

let ALL_TENDERS = [];
let CURRENT_TENDER_ID = null;
let CURRENT_TENDER_DETAIL = null;
let CURRENT_BID_ID = null;
let IS_AI_MODE = true;
let SCORE_CHART = null;
let AUTH_TOKEN = localStorage.getItem('gem_auth_token') || '';
let AUTH_OFFICER = JSON.parse(localStorage.getItem('gem_auth_officer') || 'null');

function authHeaders() {
  return AUTH_TOKEN ? { Authorization: `Bearer ${AUTH_TOKEN}` } : {};
}

function showToast(msg, isError = false) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = `fixed top-5 right-5 z-[60] text-white text-xs font-semibold px-4 py-2.5 rounded-lg shadow-xl border-l-4 ${
    isError ? 'bg-red-800 border-red-400' : 'bg-slate-900 border-gem-saffron'
  }`;
  setTimeout(() => el.classList.add('hidden'), 3800);
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    ...options,
    headers: { ...(options.headers || {}), ...authHeaders() },
  });
  if (!res.ok) {
    let errMsg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      errMsg = data.detail || errMsg;
    } catch {}
    throw new Error(errMsg);
  }
  return res.json();
}

// ---------- Navigation ----------
function navigateView(viewName) {
  const vHome = document.getElementById('viewHomePage');
  const vEval = document.getElementById('viewBidEvaluation');
  const vAudit = document.getElementById('viewAuditLogs');
  const navHome = document.getElementById('navLinkHome');
  const navBids = document.getElementById('navLinkBids');
  const navAudit = document.getElementById('navLinkAudit');

  const activeCls = 'py-3 px-4 bg-gem-darkNavy text-gem-saffron border-b-2 border-gem-saffron font-bold';
  const idleCls = 'py-3 px-4 hover:bg-gem-darkNavy transition';

  vHome.classList.add('hidden');
  vEval.classList.add('hidden');
  vAudit.classList.add('hidden');
  navHome.className = idleCls;
  navBids.className = idleCls;
  navAudit.className = idleCls;

  if (viewName === 'home') {
    vHome.classList.remove('hidden');
    navHome.className = activeCls;
    loadHomeData();
  } else if (viewName === 'evaluation') {
    vEval.classList.remove('hidden');
    navBids.className = activeCls;
    if (CURRENT_TENDER_ID) loadTenderDetail(CURRENT_TENDER_ID);
  } else {
    vAudit.classList.remove('hidden');
    navAudit.className = activeCls;
    loadAuditView();
  }
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function toggleAiMode(active) {
  IS_AI_MODE = active;
  document.getElementById('btnModeAi').className = active
    ? 'px-2.5 py-1 rounded bg-gem-orange text-white font-bold'
    : 'px-2.5 py-1 rounded text-slate-300 hover:text-white';
  document.getElementById('btnModeClassic').className = !active
    ? 'px-2.5 py-1 rounded bg-slate-600 text-white font-bold'
    : 'px-2.5 py-1 rounded text-slate-300 hover:text-white';
  document.getElementById('aiBanner').classList.toggle('hidden', !active);
  renderBiddersTable();
}

// ---------- Initial Load ----------
async function initApp() {
  updateOfficerButton();
  await checkHealth();
  await loadHomeData();
}

async function checkHealth() {
  try {
    const h = await apiFetch('/api/health');
    document.getElementById('backendHealthBadge').innerHTML =
      `<span class="w-2 h-2 rounded-full bg-emerald-400"></span>API Live`;
    document.getElementById('heroVectorStatus').textContent =
      h.vector_store.chromadb_active ? 'ChromaDB Active' : 'RAG Fallback Active';
  } catch {
    document.getElementById('backendHealthBadge').innerHTML =
      `<span class="w-2 h-2 rounded-full bg-red-400"></span>API Offline`;
  }
}

async function loadHomeData(searchQ = '') {
  try {
    const [stats, tenders] = await Promise.all([
      apiFetch('/api/stats'),
      apiFetch('/api/tenders' + (searchQ ? `?q=${encodeURIComponent(searchQ)}` : '')),
    ]);
    ALL_TENDERS = tenders;

    document.getElementById('statTenders').textContent = stats.tenders_count;
    document.getElementById('statBids').textContent = stats.bids_count;
    document.getElementById('statQualified').textContent = stats.qualified_count;
    document.getElementById('statRedFlags').textContent = stats.red_flags_count;
    document.getElementById('statValueCr').textContent = `₹ ${Number(stats.total_estimated_value_cr).toFixed(2)} Cr`;

    if (!CURRENT_TENDER_ID && tenders.length > 0) {
      CURRENT_TENDER_ID = tenders[0].tender_id;
    }

    populateTenderSelects();
    renderTenderCards(tenders);
  } catch (err) {
    showToast(`Failed to load dashboard: ${err.message}`, true);
  }
}

function populateTenderSelects() {
  const opts = ALL_TENDERS.map(
    (t) => `<option value="${t.tender_id}" ${t.tender_id == CURRENT_TENDER_ID ? 'selected' : ''}>${escapeHtml(t.bid_number)}</option>`
  ).join('');
  document.getElementById('activeTenderSelect').innerHTML = opts;
  document.getElementById('uploadTenderSelect').innerHTML = opts;
}

function renderTenderCards(tenders) {
  const grid = document.getElementById('tenderCardsGrid');
  if (!tenders.length) {
    grid.innerHTML = `<div class="col-span-full text-center text-xs text-slate-500 py-8 bg-white rounded-xl border border-slate-200">No matching tenders found.</div>`;
    return;
  }
  grid.innerHTML = tenders
    .map(
      (t) => `
      <div class="bg-white rounded-xl border border-slate-200 p-4 shadow-xs hover:border-gem-navy hover:shadow-md transition flex flex-col justify-between gap-3">
        <div class="space-y-2">
          <div class="flex items-center justify-between gap-2">
            <span class="font-mono text-[11px] font-bold text-gem-navy bg-blue-50 px-2 py-0.5 rounded border border-blue-200">${escapeHtml(t.bid_number)}</span>
            <span class="text-[10px] font-bold px-2 py-0.5 rounded ${t.financial_unlocked ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'}">
              ${t.financial_unlocked ? 'Stage 3 Open' : 'Stage 2 Active'}
            </span>
          </div>
          <h4 class="text-xs sm:text-sm font-bold text-slate-900 leading-snug">${escapeHtml(t.title)}</h4>
          <div class="grid grid-cols-2 gap-1.5 text-[11px] text-slate-600 pt-1">
            <span><strong>Value:</strong> ₹${Number(t.estimated_value_cr).toFixed(2)} Cr</span>
            <span><strong>MII Min:</strong> ${Number(t.mii_local_percent).toFixed(0)}%</span>
            <span><strong>Turnover:</strong> ≥ ₹${Number(t.min_turnover_req).toFixed(2)} Cr</span>
            <span><strong>Closes:</strong> ${escapeHtml(t.closing_date)}</span>
          </div>
        </div>
        <div class="flex items-center justify-between border-t border-slate-100 pt-3">
          <span class="text-[11px] text-slate-500"><strong class="text-slate-800">${t.bid_count}</strong> bids • <strong class="text-emerald-700">${t.qualified_count}</strong> qualified</span>
          <button onclick="openTenderEvaluation(${t.tender_id})" class="bg-gem-navy hover:bg-gem-darkNavy text-white text-[11px] font-bold px-3 py-1.5 rounded-lg">
            Evaluate <i class="fa fa-arrow-right ml-1"></i>
          </button>
        </div>
      </div>
    `
    )
    .join('');
}

async function openTenderEvaluation(tenderId) {
  CURRENT_TENDER_ID = tenderId;
  navigateView('evaluation');
}

async function selectTender(tenderId) {
  CURRENT_TENDER_ID = Number(tenderId);
  await loadTenderDetail(CURRENT_TENDER_ID);
}

async function handleGlobalSearch() {
  const q = document.getElementById('globalSearchInput').value.trim();
  await loadHomeData(q);
  navigateView('home');
}

// ---------- Evaluation Dashboard ----------
async function loadTenderDetail(tenderId) {
  try {
    const detail = await apiFetch(`/api/tenders/${tenderId}`);
    CURRENT_TENDER_DETAIL = detail;

    document.getElementById('activeTenderSelect').value = String(detail.tender_id);
    document.getElementById('activeTenderTitle').textContent = detail.title;
    document.getElementById('activeTenderMeta').textContent =
      `Category: ${detail.category} • Min Turnover: ₹${detail.min_turnover_req} Cr • Min MII: ${detail.mii_local_percent}% • Min Spec: ${detail.min_cores} Cores / ${detail.min_ram_gb}GB DDR5 • Officer: ${detail.officer_name}`;

    updateStage3UI(detail);
    renderBiddersTable();
    renderScoreChart();
    renderDynamicMatrix();
  } catch (err) {
    showToast(`Error loading tender: ${err.message}`, true);
  }
}

function updateStage3UI(detail) {
  const icon = document.getElementById('step3Icon');
  const title = document.getElementById('step3Title');
  const sub = document.getElementById('step3Sub');
  if (detail.financial_unlocked) {
    const qBids = (detail.bids || []).filter((b) => b.qualification_status === 'QUALIFIED' && b.quoted_price_lakh);
    qBids.sort((a, b) => a.quoted_price_lakh - b.quoted_price_lakh);
    icon.className = 'w-8 h-8 rounded-full bg-emerald-600 text-white flex items-center justify-center text-xs font-bold';
    icon.innerHTML = '<i class="fa fa-lock-open"></i>';
    title.textContent = 'Stage 3: Financial Bids Opened';
    sub.textContent = qBids.length
      ? `L1: ${qBids[0].vendor_name} (₹${(qBids[0].quoted_price_lakh / 100).toFixed(2)} Cr)`
      : 'Decrypted — No qualified priced bids yet';
  } else {
    icon.className = 'w-8 h-8 rounded-full bg-slate-200 text-slate-700 flex items-center justify-center text-xs font-bold';
    icon.innerHTML = '<i class="fa fa-lock"></i>';
    title.textContent = 'Stage 3: Financial Opening';
    sub.textContent = 'Click to Endorse TEC & Decrypt L1';
  }
}

function renderBiddersTable() {
  const tbody = document.getElementById('bidderTableBody');
  const filter = document.getElementById('statusFilter').value;
  const bids = (CURRENT_TENDER_DETAIL?.bids || []).filter((b) => filter === 'ALL' || b.qualification_status === filter);

  if (!bids.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="p-6 text-center text-slate-500">No bids found. Click "Upload Vendor PDF" to scan a real bid PDF!</td></tr>`;
    return;
  }

  tbody.innerHTML = bids
    .map((b) => {
      const badgeCls =
        b.qualification_status === 'QUALIFIED'
          ? 'bg-emerald-100 text-emerald-800 border-emerald-300'
          : b.qualification_status === 'CONDITIONAL'
          ? 'bg-amber-100 text-amber-800 border-amber-300'
          : 'bg-red-100 text-red-800 border-red-300';
      const barCls =
        b.overall_ai_score >= 85 ? 'bg-emerald-600' : b.overall_ai_score >= 60 ? 'bg-amber-500' : 'bg-red-600';
      const hasCritical = (b.risks || []).some((r) => r.level === 'critical');

      return `
        <tr class="hover:bg-slate-50 transition">
          <td class="p-3">
            <div class="font-bold text-slate-900">${escapeHtml(b.vendor_name)}</div>
            <div class="text-[10px] font-mono text-slate-500">${escapeHtml(b.bid_ref_no)}</div>
            ${hasCritical ? '<span class="inline-block mt-1 text-[9px] font-bold bg-red-100 text-red-700 px-1.5 py-0.5 rounded">⚠ CRITICAL RED FLAG</span>' : ''}
            ${b.officer_decision !== 'PENDING' ? `<span class="inline-block mt-1 ml-1 text-[9px] font-bold bg-blue-100 text-blue-800 px-1.5 py-0.5 rounded">${escapeHtml(b.officer_decision)}</span>` : ''}
          </td>
          <td class="p-3">
            <div class="font-semibold text-slate-800">${escapeHtml(b.turnover_summary)}</div>
            <div class="text-[10px] text-slate-500">${escapeHtml(b.emd_summary)}</div>
          </td>
          <td class="p-3 font-semibold text-gem-navy">${escapeHtml(b.mii_summary)}</td>
          <td class="p-3">
            ${
              IS_AI_MODE
                ? `<div class="flex items-center gap-2">
                     <div class="w-12 h-2 bg-slate-200 rounded-full overflow-hidden">
                       <div class="h-2 ${barCls}" style="width:${b.overall_ai_score}%"></div>
                     </div>
                     <span class="font-mono font-bold">${b.overall_ai_score}%</span>
                   </div>`
                : `<span class="italic text-slate-400">Manual check pending</span>`
            }
          </td>
          <td class="p-3">
            <span class="inline-block text-[10px] font-bold px-2 py-0.5 rounded border ${badgeCls}">
              ${escapeHtml(b.qualification_status)}
            </span>
          </td>
          <td class="p-3 text-center">
            <button onclick="openScrutinyModal(${b.bid_id})" class="bg-gem-navy hover:bg-gem-darkNavy text-white text-[11px] font-semibold px-2.5 py-1.5 rounded-lg">
              <i class="fa fa-magnifying-glass mr-1"></i>Inspect
            </button>
          </td>
        </tr>
      `;
    })
    .join('');
}

function renderScoreChart() {
  const ctx = document.getElementById('scoreChart').getContext('2d');
  const bids = CURRENT_TENDER_DETAIL?.bids || [];
  if (SCORE_CHART) SCORE_CHART.destroy();

  SCORE_CHART = new Chart(ctx, {
    type: 'bar',
    data: {
      labels: bids.map((b) => b.vendor_name.split(' ')[0]),
      datasets: [
        {
          label: 'Overall AI Score (%)',
          data: bids.map((b) => b.overall_ai_score),
          backgroundColor: bids.map((b) =>
            b.qualification_status === 'QUALIFIED' ? '#059669' : b.qualification_status === 'CONDITIONAL' ? '#d97706' : '#dc2626'
          ),
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: { y: { beginAtZero: true, max: 100 } },
      plugins: { legend: { display: false } },
    },
  });
}

function renderDynamicMatrix() {
  const bids = CURRENT_TENDER_DETAIL?.bids || [];
  const head = document.getElementById('matrixHead');
  const body = document.getElementById('matrixBody');

  if (!bids.length) {
    head.innerHTML = '';
    body.innerHTML = `<tr><td class="p-4 text-center text-slate-500">Upload bids to generate matrix.</td></tr>`;
    return;
  }

  head.innerHTML = `
    <tr>
      <th class="p-2.5 font-bold">Clause</th>
      ${bids.map((b) => `<th class="p-2.5 font-bold">${escapeHtml(b.vendor_name.split(' ').slice(0, 2).join(' '))}</th>`).join('')}
    </tr>
  `;

  const clauseNames = (bids[0].clauses || []).map((c) => c.clause_name);
  body.innerHTML = clauseNames
    .map((cname) => {
      const cells = bids
        .map((b) => {
          const found = (b.clauses || []).find((c) => c.clause_name === cname);
          if (!found) return `<td class="p-2.5 text-slate-400">—</td>`;
          const cls =
            found.ai_status === 'COMPLIANT'
              ? 'text-emerald-800 bg-emerald-50/40'
              : found.ai_status === 'PARTIAL'
              ? 'text-amber-800 bg-amber-50/40'
              : 'text-red-700 bg-red-50/40';
          const icon = found.ai_status === 'COMPLIANT' ? '✓' : found.ai_status === 'PARTIAL' ? '⚠' : '✕';
          return `<td class="p-2.5 ${cls} font-medium">${icon} ${escapeHtml(found.submitted_value)}</td>`;
        })
        .join('');
      return `<tr><td class="p-2.5 font-bold text-slate-900 whitespace-nowrap">${escapeHtml(cname)}</td>${cells}</tr>`;
    })
    .join('');
}

// ---------- Scrutiny Modal ----------
async function openScrutinyModal(bidId) {
  try {
    const b = await apiFetch(`/api/bids/${bidId}`);
    CURRENT_BID_ID = b.bid_id;

    document.getElementById('modalVendorName').textContent = b.vendor_name;
    document.getElementById('modalVendorBidNo').textContent = `Ref: ${b.bid_ref_no} • GSTIN: ${b.gstin_number} • Engine: ${b.extraction_method}`;

    const badge = document.getElementById('modalVendorStatusBadge');
    badge.textContent = `${b.qualification_status} (${b.overall_ai_score}%)`;
    badge.className =
      b.qualification_status === 'QUALIFIED'
        ? 'text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-500 text-white'
        : b.qualification_status === 'CONDITIONAL'
        ? 'text-[10px] font-bold px-2 py-0.5 rounded bg-amber-500 text-white'
        : 'text-[10px] font-bold px-2 py-0.5 rounded bg-red-600 text-white';

    document.getElementById('modalOverallScore').textContent = `${b.overall_ai_score}%`;
    document.getElementById('modalFinScore').textContent = `${b.fin_score}%`;
    document.getElementById('modalTechScore').textContent = `${b.tech_score}%`;
    document.getElementById('modalStatScore').textContent = `${b.stat_score}%`;
    document.getElementById('modalAuditHash').textContent = b.audit_hash;
    document.getElementById('modalViewPdfLink').href = `/api/bids/${b.bid_id}/pdf`;
    document.getElementById('modalDecisionNote').value = b.clarification_note || '';

    const alertBox = document.getElementById('modalAlertBox');
    if ((b.risks || []).length > 0) {
      const crit = b.risks.some((r) => r.level === 'critical');
      alertBox.className = `p-3.5 rounded-lg border text-xs ${
        crit ? 'bg-red-50 border-red-300 text-red-900' : 'bg-amber-50 border-amber-300 text-amber-900'
      }`;
      alertBox.innerHTML =
        `<strong><i class="fa fa-triangle-exclamation mr-1"></i>Detected Red Flags / Notices (${b.risks.length}):</strong><ul class="list-disc pl-4 mt-1 space-y-0.5">` +
        b.risks.map((r) => `<li>${escapeHtml(r.text)} <em>(${escapeHtml(r.page)})</em></li>`).join('') +
        `</ul>`;
    } else {
      alertBox.className = 'p-3.5 rounded-lg border text-xs bg-emerald-50 border-emerald-300 text-emerald-900';
      alertBox.innerHTML = `<strong><i class="fa fa-circle-check mr-1"></i>All GFR 2017 &amp; GeM criteria satisfied with zero red flags.</strong>`;
    }

    document.getElementById('modalClauseList').innerHTML = (b.clauses || [])
      .map((c) => {
        const sCls =
          c.ai_status === 'COMPLIANT'
            ? 'bg-emerald-100 text-emerald-800'
            : c.ai_status === 'PARTIAL'
            ? 'bg-amber-100 text-amber-800'
            : 'bg-red-100 text-red-800';
        return `
          <div class="p-3 rounded-lg border border-slate-200 bg-slate-50 flex items-start justify-between gap-3 text-xs">
            <div class="space-y-0.5">
              <div class="font-bold text-slate-900">${escapeHtml(c.clause_name)}</div>
              <div class="text-[11px] text-slate-500"><strong>Required:</strong> ${escapeHtml(c.requirement)}</div>
              <div class="text-[11px] text-gem-navy font-semibold"><strong>Submitted:</strong> ${escapeHtml(c.submitted_value)}</div>
              ${c.red_flag ? `<div class="text-[11px] text-red-700 font-medium">⚠ ${escapeHtml(c.red_flag)}</div>` : ''}
            </div>
            <div class="text-right shrink-0">
              <span class="inline-block text-[10px] font-bold px-2 py-0.5 rounded ${sCls}">${escapeHtml(c.ai_status)}</span>
              <div class="text-[10px] font-mono text-slate-500 mt-1"><i class="fa fa-paperclip"></i> ${escapeHtml(c.page_reference)}</div>
            </div>
          </div>
        `;
      })
      .join('');

    document.getElementById('scrutinyModal').classList.remove('hidden');
  } catch (err) {
    showToast(err.message, true);
  }
}

function closeScrutinyModal() {
  document.getElementById('scrutinyModal').classList.add('hidden');
}

async function submitBidDecision(decision) {
  if (!CURRENT_BID_ID) return;
  const note = document.getElementById('modalDecisionNote').value.trim();
  try {
    await apiFetch(`/api/bids/${CURRENT_BID_ID}/decision`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision, note }),
    });
    showToast(`Decision saved: ${decision}`);
    closeScrutinyModal();
    await loadTenderDetail(CURRENT_TENDER_ID);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteCurrentBid() {
  if (!CURRENT_BID_ID || !confirm('Remove this bid submission from SQLite database?')) return;
  try {
    await apiFetch(`/api/bids/${CURRENT_BID_ID}`, { method: 'DELETE' });
    showToast('Bid removed from database');
    closeScrutinyModal();
    await loadTenderDetail(CURRENT_TENDER_ID);
    await loadHomeData();
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------- Upload Modal ----------
function openLiveUploadModal() {
  populateTenderSelects();
  document.getElementById('bidPdfFileInput').value = '';
  document.getElementById('selectedFileLabel').textContent = 'Click to choose a Vendor Bid PDF file';
  document.getElementById('scanProgressWrap').classList.add('hidden');
  document.getElementById('btnStartScan').disabled = false;
  document.getElementById('liveUploadModal').classList.remove('hidden');
}

function closeLiveUploadModal() {
  document.getElementById('liveUploadModal').classList.add('hidden');
}

function onBidFilePicked(input) {
  const f = input.files && input.files[0];
  document.getElementById('selectedFileLabel').textContent = f ? `Selected: ${f.name} (${(f.size / 1024).toFixed(1)} KB)` : 'Click to choose a Vendor Bid PDF file';
}

async function runRealBidUpload() {
  const tenderId = Number(document.getElementById('uploadTenderSelect').value || CURRENT_TENDER_ID);
  const fileInput = document.getElementById('bidPdfFileInput');
  const wrap = document.getElementById('scanProgressWrap');
  const bar = document.getElementById('scanProgressBar');
  const stepText = document.getElementById('scanStepText');
  const pctText = document.getElementById('scanPercentText');
  const btn = document.getElementById('btnStartScan');

  wrap.classList.remove('hidden');
  btn.disabled = true;
  bar.style.width = '30%';
  pctText.textContent = '30%';
  stepText.textContent = 'Extracting PDF text & running rule engine...';

  try {
    let result;
    if (fileInput.files && fileInput.files[0]) {
      const fd = new FormData();
      fd.append('file', fileInput.files[0]);
      result = await apiFetch(`/api/tenders/${tenderId}/upload-bid`, { method: 'POST', body: fd });
    } else {
      const fd = new FormData();
      fd.append('profile', document.getElementById('uploadSampleProfile').value);
      result = await apiFetch(`/api/tenders/${tenderId}/scan-sample`, { method: 'POST', body: fd });
    }

    bar.style.width = '100%';
    pctText.textContent = '100%';
    stepText.textContent = 'Compliance Scorecard & ChromaDB RAG Updated!';
    showToast(`Parsed ${result.vendor_name} → ${result.qualification_status} (${result.overall_ai_score}%)`);

    CURRENT_TENDER_ID = tenderId;
    setTimeout(async () => {
      closeLiveUploadModal();
      navigateView('evaluation');
      await loadTenderDetail(tenderId);
      openScrutinyModal(result.bid_id);
    }, 500);
  } catch (err) {
    showToast(`Upload failed: ${err.message}`, true);
    btn.disabled = false;
    wrap.classList.add('hidden');
  }
}

// ---------- Actions ----------
async function rescanActiveTender() {
  if (!CURRENT_TENDER_ID) return;
  const icon = document.getElementById('refreshIcon');
  icon.classList.add('fa-spin');
  try {
    const res = await apiFetch(`/api/tenders/${CURRENT_TENDER_ID}/rescan`, { method: 'POST' });
    showToast(`Re-scanned ${res.rescanned} bid PDFs cleanly.`);
    await loadTenderDetail(CURRENT_TENDER_ID);
  } catch (err) {
    showToast(err.message, true);
  } finally {
    icon.classList.remove('fa-spin');
  }
}

function downloadAuditReport() {
  if (!CURRENT_TENDER_ID) return;
  window.open(`/api/tenders/${CURRENT_TENDER_ID}/report-pdf`, '_blank');
}

function downloadNitPdf() {
  if (!CURRENT_TENDER_ID) return;
  window.open(`/api/tenders/${CURRENT_TENDER_ID}/nit-pdf`, '_blank');
}

async function unlockFinancialStage() {
  if (!CURRENT_TENDER_ID) return;
  if (!confirm('Endorse Technical Evaluation Committee (TEC) Minutes and decrypt Stage 3 Financial Bids?')) return;
  try {
    const res = await apiFetch(`/api/tenders/${CURRENT_TENDER_ID}/unlock-financial`, { method: 'POST' });
    if (res.l1_bidder) {
      showToast(`Stage 3 Unlocked! L1: ${res.l1_bidder.vendor_name} (₹${res.l1_bidder.quoted_price_cr} Cr)`);
    } else {
      showToast('Stage 3 Financial Stage Unlocked.');
    }
    await loadTenderDetail(CURRENT_TENDER_ID);
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------- Create Tender ----------
function openCreateTenderModal() {
  document.getElementById('createTenderModal').classList.remove('hidden');
}
function closeCreateTenderModal() {
  document.getElementById('createTenderModal').classList.add('hidden');
}
async function submitNewTender(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = Object.fromEntries(fd.entries());
  payload.estimated_value_cr = Number(payload.estimated_value_cr);
  payload.min_turnover_req = Number(payload.min_turnover_req);
  payload.mii_local_percent = Number(payload.mii_local_percent);
  payload.min_cores = Number(payload.min_cores);
  payload.min_ram_gb = Number(payload.min_ram_gb);
  try {
    const created = await apiFetch('/api/tenders', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    showToast(`Created tender ${created.bid_number}`);
    closeCreateTenderModal();
    e.target.reset();
    await loadHomeData();
    CURRENT_TENDER_ID = created.tender_id;
    navigateView('evaluation');
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------- Auth ----------
function updateOfficerButton() {
  const btn = document.getElementById('officerAuthBtn');
  if (AUTH_OFFICER) {
    btn.innerHTML = `<i class="fa fa-circle-check text-emerald-400 mr-1"></i>${escapeHtml(AUTH_OFFICER.name)} (Logout)`;
    btn.onclick = () => {
      AUTH_TOKEN = '';
      AUTH_OFFICER = null;
      localStorage.removeItem('gem_auth_token');
      localStorage.removeItem('gem_auth_officer');
      updateOfficerButton();
      showToast('Signed out');
    };
  } else {
    btn.innerHTML = `<i class="fa fa-user-shield mr-1"></i>Officer Login`;
    btn.onclick = openLoginModal;
  }
}
function openLoginModal() {
  document.getElementById('loginError').classList.add('hidden');
  document.getElementById('loginModal').classList.remove('hidden');
}
function closeLoginModal() {
  document.getElementById('loginModal').classList.add('hidden');
}
async function submitLogin(e) {
  e.preventDefault();
  const email = document.getElementById('loginEmail').value.trim();
  const password = document.getElementById('loginPassword').value;
  try {
    const res = await apiFetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    AUTH_TOKEN = res.access_token;
    AUTH_OFFICER = res.officer;
    localStorage.setItem('gem_auth_token', AUTH_TOKEN);
    localStorage.setItem('gem_auth_officer', JSON.stringify(AUTH_OFFICER));
    updateOfficerButton();
    closeLoginModal();
    showToast(`Welcome, ${AUTH_OFFICER.name}`);
  } catch (err) {
    const errEl = document.getElementById('loginError');
    errEl.textContent = err.message;
    errEl.classList.remove('hidden');
  }
}

// ---------- Audit Logs ----------
async function loadAuditView() {
  try {
    const [stats, health] = await Promise.all([apiFetch('/api/stats'), apiFetch('/api/health')]);
    document.getElementById('healthDiagnostics').innerHTML = `
      <div><strong>LLM / RAG Engine:</strong> ${escapeHtml(health.llm_mode)}</div>
      <div><strong>ChromaDB Vector Store:</strong> ${health.vector_store.chromadb_active ? 'Connected (Persistent)' : 'Keyword RAG Fallback'} (${health.vector_store.rules_indexed} GFR rules, ${health.vector_store.clauses_indexed} bid pages indexed)</div>
      <div><strong>Tesseract OCR Binary:</strong> ${health.tesseract_ocr_binary ? 'Installed & Active' : 'Not detected (using PyPDF digital text parser cleanly)'}</div>
    `;
    document.getElementById('auditLogTableBody').innerHTML = (stats.recent_audit_logs || [])
      .map(
        (l) => `
          <tr>
            <td class="p-3 font-mono text-[11px] text-slate-500 whitespace-nowrap">${escapeHtml(l.created_at)}</td>
            <td class="p-3 font-semibold">${escapeHtml(l.actor)}</td>
            <td class="p-3"><span class="bg-slate-100 border border-slate-300 text-[10px] font-bold px-2 py-0.5 rounded">${escapeHtml(l.action)}</span></td>
            <td class="p-3 text-slate-700">${escapeHtml(l.details)}</td>
          </tr>
        `
      )
      .join('');
  } catch (err) {
    showToast(err.message, true);
  }
}

// ---------- Sahayak RAG Chat ----------
function toggleSahayak() {
  document.getElementById('sahayakWindow').classList.toggle('hidden');
}

function sendQuickSahayak(text) {
  document.getElementById('sahayakInput').value = text;
  handleSahayakSubmit(new Event('submit'));
}

async function handleSahayakSubmit(e) {
  e.preventDefault();
  const input = document.getElementById('sahayakInput');
  const q = input.value.trim();
  if (!q) return;
  input.value = '';

  const logs = document.getElementById('sahayakChatLogs');
  logs.innerHTML += `<div class="flex justify-end"><div class="bg-gem-navy text-white px-3 py-2 rounded-lg rounded-tr-none max-w-[85%]">${escapeHtml(q)}</div></div>`;
  logs.scrollTop = logs.scrollHeight;

  try {
    const res = await apiFetch('/api/sahayak/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: q, tender_id: CURRENT_TENDER_ID }),
    });
    const srcHtml = (res.sources || []).length
      ? `<div class="mt-1.5 pt-1 border-t border-slate-100 text-[9px] text-slate-400"><strong>Sources:</strong> ${escapeHtml(res.sources.slice(0, 3).join(' | '))}</div>`
      : '';
    logs.innerHTML += `
      <div class="flex items-start gap-2">
        <div class="w-6 h-6 rounded-full bg-gem-navy text-white text-[9px] font-bold flex items-center justify-center shrink-0">AI</div>
        <div class="bg-white p-2.5 rounded-lg rounded-tl-none border border-slate-200 max-w-[85%] whitespace-pre-line">
          ${escapeHtml(res.answer)}
          <div class="mt-1 text-[9px] text-emerald-700 font-semibold">${escapeHtml(res.engine)}</div>
          ${srcHtml}
        </div>
      </div>`;
  } catch (err) {
    logs.innerHTML += `<div class="text-red-600 text-[11px]">Error: ${escapeHtml(err.message)}</div>`;
  }
  logs.scrollTop = logs.scrollHeight;
}

document.addEventListener('DOMContentLoaded', initApp);
