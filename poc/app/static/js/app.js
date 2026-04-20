// ============================================================
// Commercial Banking AI - PoC v3 frontend
// Single-page app with 3 tabs (Campaign / Sales Lead / Dashboard)
// and a role switcher (Product User / Manager / RM).
// ============================================================

const state = {
  role: "product_user",
  rmId: null,
  products: [],
  rms: [],
  currentCampaign: null,
  currentLead: null,
  businessCase: {},
  businessCaseRationale: [],
  criteriaRationale: [],
  matchedClients: { total: 0, sql: "", rows: [] },

  // In-memory filter / sort state for list tables.
  campaigns: {
    rows: [],
    filterText: "",
    filterStatus: "",
    sortKey: "id",
    sortDir: "desc",
    selected: new Set(),
  },
  leads: {
    rows: [],
    filterText: "",
    filterStatus: "",
    campaignFilterId: null,      // optional scope to a single campaign
    campaignFilterName: "",
    sortKey: "id",
    sortDir: "desc",
    selected: new Set(),
  },

  // Product-dirty tracking
  productsAtLoad: [],        // product ids when detail view loaded / last saved
  productsDirty: false,
};

const BC_FIELDS = [
  ["objective", "Objective / expected outcome"],
  ["target_segment", "Target segment (BBRM / BBPM / Mass)"],
  ["expected_response_rate_pct", "Expected response rate (%)"],
  ["rate_adjustment_bps", "Rate adjustment (bps)"],
  ["promotion_weeks", "Promotion period (weeks)"],
  ["milestone_incentives", "Progressive milestone incentives"],
  ["expected_revenue_hkd", "Expected revenue (HKD)"],
  ["expected_lead_count", "Expected lead count"],
  ["risk_controls", "Risk controls"],
  ["success_metrics", "Success metrics"],
];

// ---------------------- utilities ----------------------

function $(sel, root = document) { return root.querySelector(sel); }
function $$(sel, root = document) { return [...root.querySelectorAll(sel)]; }

function toast(msg, isError = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.className = "toast" + (isError ? " error" : "");
  setTimeout(() => el.classList.add("hidden"), 3500);
}

async function api(path, { method = "GET", body = null, raw = false } = {}) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body !== null) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  if (!res.ok) {
    const text = await res.text();
    let detail = text;
    try { detail = JSON.parse(text).detail || text; } catch {}
    throw new Error(detail || `HTTP ${res.status}`);
  }
  if (raw) return res;
  return res.json();
}

/**
 * Runs an async task while showing a loading state on a button (spinner +
 * click-block). Intentionally does NOT touch the `disabled` attribute — we
 * mark the button with `data-loading` and rely on CSS `pointer-events: none`
 * so the render logic that owns the real disabled state remains authoritative
 * (e.g. the "Submit for approval" button should stay disabled after a
 * successful submit because the campaign is now pending). Errors are surfaced
 * via toast and rethrown so callers can still react if needed.
 */
async function withLoading(btn, fn) {
  if (!btn) return fn();
  btn.setAttribute("data-loading", "1");
  btn.classList.add("is-loading");
  try {
    return await fn();
  } catch (e) {
    toast(e.message || "Request failed", true);
    throw e;
  } finally {
    btn.classList.remove("is-loading");
    btn.removeAttribute("data-loading");
  }
}

function escapeHtml(v) {
  if (v === null || v === undefined) return "";
  return String(v)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtDate(iso) {
  if (!iso) return "-";
  try { return new Date(iso).toLocaleString(); } catch { return iso; }
}

function fmtNumber(n) {
  if (n === null || n === undefined || n === "") return "-";
  return Number(n).toLocaleString();
}

function compareRows(a, b, key, dir) {
  const av = a[key];
  const bv = b[key];
  let cmp;
  if (av === null || av === undefined) cmp = bv === null || bv === undefined ? 0 : 1;
  else if (bv === null || bv === undefined) cmp = -1;
  else if (typeof av === "number" && typeof bv === "number") cmp = av - bv;
  else cmp = String(av).localeCompare(String(bv), undefined, { numeric: true, sensitivity: "base" });
  return dir === "asc" ? cmp : -cmp;
}

function bindSortable(tableSelector, stateKey, reRender) {
  $$(tableSelector + " thead th[data-sort]").forEach(th => {
    th.addEventListener("click", () => {
      const key = th.dataset.sort;
      const s = state[stateKey];
      if (s.sortKey === key) s.sortDir = s.sortDir === "asc" ? "desc" : "asc";
      else { s.sortKey = key; s.sortDir = "asc"; }
      reRender();
    });
  });
}

function applySortIndicator(tableSelector, stateKey) {
  const s = state[stateKey];
  $$(tableSelector + " thead th[data-sort]").forEach(th => {
    th.classList.remove("sort-asc", "sort-desc");
    if (th.dataset.sort === s.sortKey) {
      th.classList.add(s.sortDir === "asc" ? "sort-asc" : "sort-desc");
    }
  });
}

// ---------------------- role management ----------------------

function applyRole() {
  document.body.className = "role-" + state.role;
  const rmSelect = $("#rm-select");
  rmSelect.classList.toggle("hidden", state.role !== "rm");
  if (state.role === "rm" && !state.rmId && state.rms.length) {
    state.rmId = state.rms[0].id;
    rmSelect.value = state.rmId;
  }
  const tabLead = $('.tab[data-tab="sales_lead"]');
  const tabDash = $('.tab[data-tab="dashboard"]');
  tabLead.classList.remove("hidden");
  tabDash.classList.remove("hidden");
  if (state.role === "product_user") {
    tabLead.classList.add("hidden");
    tabDash.classList.add("hidden");
  }
}

// ---------------------- init ----------------------

async function bootstrap() {
  $("#role-select").addEventListener("change", (e) => {
    state.role = e.target.value;
    applyRole();
    refreshActiveTab();
  });
  $("#rm-select").addEventListener("change", (e) => {
    state.rmId = Number(e.target.value);
    refreshActiveTab();
  });

  $$(".tab").forEach(btn => btn.addEventListener("click", () => {
    const target = btn.dataset.tab;
    $$(".tab").forEach(t => t.classList.toggle("active", t === btn));
    $$(".tab-panel").forEach(p => p.classList.toggle("active", p.id === "tab-" + target));
    refreshTab(target);
  }));

  state.products = await api("/api/products");
  state.rms = await api("/api/rms");
  const rmSelect = $("#rm-select");
  rmSelect.innerHTML = state.rms.map(r => `<option value="${r.id}">${escapeHtml(r.name)} (${r.segment_pool})</option>`).join("");

  // --- Campaign list: filters + sort + bulk delete
  $("#campaign-filter-text").addEventListener("input", (e) => {
    state.campaigns.filterText = e.target.value;
    renderCampaignsTable();
  });
  $("#campaign-filter-status").addEventListener("change", (e) => {
    state.campaigns.filterStatus = e.target.value;
    renderCampaignsTable();
  });
  bindSortable("#campaigns-table", "campaigns", renderCampaignsTable);
  $("#campaign-select-all").addEventListener("change", (e) => {
    const checked = e.target.checked;
    state.campaigns.selected.clear();
    if (checked) visibleCampaignRows().forEach(r => state.campaigns.selected.add(r.id));
    renderCampaignsTable();
  });
  $("#btn-delete-campaigns").addEventListener("click", (e) => bulkDeleteCampaigns(e.target));

  // --- Campaign detail buttons
  $("#btn-new-campaign").addEventListener("click", openNewCampaignModal);
  $("#btn-close-new-campaign").addEventListener("click", closeNewCampaignModal);
  $$("#new-campaign-modal .mode-card").forEach(card => {
    card.addEventListener("click", () => selectEntryMode(card.dataset.mode));
  });
  $("#btn-create-campaign").addEventListener("click", (e) => createCampaignFromModal(e.target));
  $("#btn-back-to-campaigns").addEventListener("click", () => backToCampaignList());
  $("#btn-refine-criteria").addEventListener("click", (e) => refineCriteriaAction(e.target));
  $("#btn-generate-clients").addEventListener("click", (e) => generateClientsAction(e.target));
  $("#btn-download-csv").addEventListener("click", (e) => withLoading(e.target, downloadCsvAction));
  $("#btn-refine-bc").addEventListener("click", (e) => refineBusinessCaseAction(e.target));
  $("#btn-refine-after-product").addEventListener("click", (e) => refineAfterProductChange(e.target));
  $("#btn-save-campaign").addEventListener("click", (e) => withLoading(e.target, () => saveCampaign(true)));
  $("#btn-submit-campaign").addEventListener("click", (e) => submitCampaign(e.target));
  $("#btn-abandon-campaign").addEventListener("click", (e) => abandonCampaign(e.target));
  $("#btn-approve").addEventListener("click", (e) => decideCampaign("approve", e.target));
  $("#btn-reject").addEventListener("click", (e) => decideCampaign("reject", e.target));
  $("#campaign-name-input").addEventListener("input", (e) => {
    if (state.currentCampaign) state.currentCampaign.name = e.target.value;
  });
  $("#btn-view-sales-leads").addEventListener("click", () => {
    if (!state.currentCampaign) return;
    openSalesLeadsForCampaign(state.currentCampaign.id);
  });

  // --- Sales leads list: filters + sort + bulk delete
  $("#btn-back-to-leads").addEventListener("click", () => backToLeadsList());
  $("#lead-status-filter").addEventListener("change", (e) => {
    state.leads.filterStatus = e.target.value;
    renderLeadsTable();
  });
  $("#lead-filter-text").addEventListener("input", (e) => {
    state.leads.filterText = e.target.value;
    renderLeadsTable();
  });
  bindSortable("#leads-table", "leads", renderLeadsTable);
  $("#lead-select-all").addEventListener("change", (e) => {
    const checked = e.target.checked;
    state.leads.selected.clear();
    if (checked) visibleLeadRows().forEach(r => state.leads.selected.add(r.id));
    renderLeadsTable();
  });
  $("#btn-delete-leads").addEventListener("click", (e) => bulkDeleteLeads(e.target));
  $("#btn-dispatch-leads").addEventListener("click", (e) => bulkDispatchLeads(e.target));
  $("#btn-clear-campaign-scope").addEventListener("click", () => {
    state.leads.campaignFilterId = null;
    state.leads.campaignFilterName = "";
    loadLeadsList();
  });

  // --- Lead detail RM buttons
  $("#btn-lead-accept").addEventListener("click", (e) => leadDecision("accept", e.target));
  $("#btn-lead-reject").addEventListener("click", (e) => leadDecision("reject", e.target));
  $("#btn-save-note").addEventListener("click", (e) => saveNoteAction(e.target));
  $("#btn-rephrase").addEventListener("click", (e) => rephraseNoteAction(e.target));
  $("#btn-close-case").addEventListener("click", (e) => closeCaseAction(e.target));

  applyRole();
  loadCampaignsList();
}

function refreshActiveTab() {
  const active = $(".tab.active").dataset.tab;
  refreshTab(active);
}

function refreshTab(name) {
  if (name === "campaign") loadCampaignsList();
  if (name === "sales_lead") loadLeadsList();
  if (name === "dashboard") loadDashboard();
}

// ---------------------- Campaign list ----------------------

async function loadCampaignsList() {
  showCampaignList();
  const campaigns = await api("/api/campaigns");
  state.campaigns.rows = campaigns;
  state.campaigns.selected.clear();
  renderCampaignsTable();
}

function visibleCampaignRows() {
  const s = state.campaigns;
  const q = s.filterText.trim().toLowerCase();
  let rows = s.rows.filter(c => {
    if (s.filterStatus && c.status !== s.filterStatus) return false;
    if (q) {
      const haystack = [
        c.name,
        (c.products || []).map(p => p.name).join(" "),
      ].join(" ").toLowerCase();
      if (!haystack.includes(q)) return false;
    }
    return true;
  });
  // Flatten products for sorting by name
  rows = rows.map(r => ({ ...r, products_text: (r.products || []).map(p => p.name).join(", ") }));
  if (s.sortKey === "products") {
    rows.sort((a, b) => compareRows(a, b, "products_text", s.sortDir));
  } else {
    rows.sort((a, b) => compareRows(a, b, s.sortKey, s.sortDir));
  }
  return rows;
}

function renderCampaignsTable() {
  const rows = visibleCampaignRows();
  const tbody = $("#campaigns-table tbody");
  const showCheck = state.role === "manager";
  tbody.innerHTML = rows.map(c => `
    <tr data-id="${c.id}">
      ${showCheck ? `<td class="col-check"><input type="checkbox" data-check-id="${c.id}" ${state.campaigns.selected.has(c.id) ? "checked" : ""} /></td>` : `<td class="col-check mgr-only"></td>`}
      <td>#${c.id}</td>
      <td>${escapeHtml(c.name)}</td>
      <td>${escapeHtml(c.products_text) || "-"}</td>
      <td><span class="pill ${c.status}">${c.status.replace("_", " ")}</span></td>
      <td>${fmtNumber(c.target_client_count)}</td>
      <td>${fmtNumber(c.assigned_case_count)}</td>
      <td>${fmtDate(c.created_at)}</td>
    </tr>
  `).join("") || `<tr><td colspan="8" class="muted" style="padding:20px;text-align:center">No campaigns</td></tr>`;

  $$("#campaigns-table tbody tr[data-id]").forEach(tr => {
    tr.addEventListener("click", (e) => {
      if (e.target.matches("input[type=checkbox]")) return;
      openCampaign(Number(tr.dataset.id));
    });
  });
  $$("#campaigns-table tbody input[data-check-id]").forEach(cb => {
    cb.addEventListener("click", (e) => e.stopPropagation());
    cb.addEventListener("change", () => {
      const id = Number(cb.dataset.checkId);
      if (cb.checked) state.campaigns.selected.add(id);
      else state.campaigns.selected.delete(id);
      updateCampaignDeleteBtn();
    });
  });
  applySortIndicator("#campaigns-table", "campaigns");
  updateCampaignDeleteBtn();
}

function updateCampaignDeleteBtn() {
  const btn = $("#btn-delete-campaigns");
  if (!btn) return;
  const n = state.campaigns.selected.size;
  btn.disabled = n === 0;
  btn.textContent = n ? `Delete selected (${n})` : "Delete selected";
}

async function bulkDeleteCampaigns(btn) {
  const ids = [...state.campaigns.selected];
  if (!ids.length) return;
  if (!confirm(`Delete ${ids.length} campaign(s) and all their sales leads? This cannot be undone.`)) return;
  await withLoading(btn, async () => {
    await api("/api/campaigns/bulk_delete", { method: "POST", body: { ids, role: "manager" } });
    state.campaigns.selected.clear();
    toast(`Deleted ${ids.length} campaign(s)`);
    await loadCampaignsList();
  });
}

function showCampaignList() {
  $("#campaign-list-view").classList.remove("hidden");
  $("#campaign-detail-view").classList.add("hidden");
}
function showCampaignDetail() {
  $("#campaign-list-view").classList.add("hidden");
  $("#campaign-detail-view").classList.remove("hidden");
}
async function backToCampaignList() {
  await loadCampaignsList();
}

// ---------------------- New campaign ----------------------

function openNewCampaignModal() {
  $("#new-campaign-modal").classList.remove("hidden");
  // Reset modal state on open.
  state.selectedEntryMode = null;
  $$("#new-campaign-modal .mode-card").forEach(c => c.classList.remove("selected"));
  $("#ai-mode-inputs").classList.add("hidden");
  $("#btn-create-campaign").disabled = true;
}
function closeNewCampaignModal() { $("#new-campaign-modal").classList.add("hidden"); }

function selectEntryMode(mode) {
  state.selectedEntryMode = mode;
  $$("#new-campaign-modal .mode-card").forEach(c =>
    c.classList.toggle("selected", c.dataset.mode === mode)
  );
  // AI inputs only visible once the AI card is chosen.
  $("#ai-mode-inputs").classList.toggle("hidden", mode !== "ai");
  $("#btn-create-campaign").disabled = false;
}

async function createCampaignFromModal(btn) {
  if (!state.selectedEntryMode) return;
  if (state.selectedEntryMode === "blank") {
    await createBlankCampaign(btn);
  } else {
    await createAiCampaign(btn);
  }
}

async function createBlankCampaign(btn) {
  await withLoading(btn, async () => {
    const { campaign_id } = await api("/api/campaigns", {
      method: "POST",
      body: {
        name: "New Campaign " + new Date().toISOString().slice(0, 10),
        entry_mode: "blank",
        product_ids: [],
        selection_criteria: "",
        business_case: {},
      },
    });
    closeNewCampaignModal();
    openCampaign(campaign_id);
  });
}

async function createAiCampaign(btn) {
  const category = $("#ai-product-category").value;
  const segment = $("#ai-target-segment").value;
  await withLoading(btn, async () => {
    const proposal = await api("/api/ai/propose_campaign", {
      method: "POST",
      body: { product_category: category, target_segment: segment },
    });
    const defaultProduct = state.products.find(p => p.category === category);
    const { campaign_id } = await api("/api/campaigns", {
      method: "POST",
      body: {
        name: `AI ${category} Campaign - ${segment}`,
        entry_mode: "ai",
        product_ids: defaultProduct ? [defaultProduct.id] : [],
        selection_criteria: proposal.selection_criteria,
        criteria_rationale: proposal.criteria_rationale,
        business_case: proposal.business_case,
        business_case_rationale: proposal.business_case_rationale,
      },
    });
    closeNewCampaignModal();
    openCampaign(campaign_id);
  });
}

// ---------------------- Campaign detail ----------------------

async function openCampaign(id) {
  const campaign = await api(`/api/campaigns/${id}`);
  state.currentCampaign = campaign;
  state.businessCase = campaign.business_case_json_parsed || {};
  state.businessCaseRationale = campaign.business_case_rationale_parsed || [];
  state.criteriaRationale = campaign.criteria_rationale_parsed || [];
  state.matchedClients = { total: campaign.matched_client_count || 0, sql: campaign.generated_sql || "", rows: [] };
  state.productsAtLoad = (campaign.products || []).map(p => p.id).sort();
  state.productsDirty = false;
  renderCampaignDetail();
  showCampaignDetail();
}

function renderCampaignDetail() {
  const c = state.currentCampaign;
  const readOnly = isReadOnly();
  const nameEditable = canEditName();
  const nameInput = $("#campaign-name-input");
  nameInput.value = c.name || "";
  nameInput.readOnly = !nameEditable;

  const pill = $("#campaign-status-pill");
  pill.className = "pill " + c.status;
  pill.textContent = c.status.replace("_", " ");

  if (c.status === "rejected" && c.approval_comment) {
    $("#rejected-banner").classList.remove("hidden");
    $("#rejected-comment").textContent = " " + c.approval_comment;
  } else {
    $("#rejected-banner").classList.add("hidden");
  }

  // Products
  const selected = new Set((c.products || []).map(p => p.id));
  $("#products-picker").innerHTML = state.products.map(p => `
    <div class="chip ${selected.has(p.id) ? "selected" : ""}" data-id="${p.id}">
      ${escapeHtml(p.name)}
      <span class="chip-meta">${p.category} - ${p.revenue_pillar}</span>
    </div>
  `).join("");
  $$("#products-picker .chip").forEach(chip => {
    chip.addEventListener("click", () => {
      if (readOnly) return;
      chip.classList.toggle("selected");
      checkProductDirty();
    });
  });
  syncProductDirtyUi();

  // Criteria (defensive: clean any list-literal that may have slipped through)
  $("#selection-criteria").value = cleanCriteriaText(c.selection_criteria || "");
  $("#selection-criteria").readOnly = readOnly;
  renderCriteriaRationale();

  if (c.matched_client_count) {
    $("#matched-count").textContent = `Matched ${fmtNumber(c.matched_client_count)} clients`;
  } else {
    $("#matched-count").textContent = "";
  }
  $("#manager-client-count").textContent = c.matched_client_count
    ? `${fmtNumber(c.matched_client_count)} clients matched by selection criteria`
    : "No client list generated yet.";
  $("#manager-client-count").classList.toggle("hidden", state.role !== "manager");

  renderBusinessCase();
  renderBcRationale();

  const approvalBlock = $("#approval-block");
  if (state.role === "manager" && c.status === "pending_approval") {
    approvalBlock.classList.remove("hidden");
    $("#approval-comment").value = "";
  } else {
    approvalBlock.classList.add("hidden");
  }

  // Save is available whenever the user can change something (full edit for
  // PU, or just the name for Manager). Hidden entirely for RM.
  const canSave = !readOnly || nameEditable;
  const saveBtn = $("#btn-save-campaign");
  saveBtn.disabled = !canSave;
  saveBtn.classList.toggle("hidden", state.role === "rm");
  $("#btn-submit-campaign").disabled = readOnly;
  $("#btn-abandon-campaign").disabled = c.status === "approved" || c.status === "pending_approval" || c.status === "abandoned";
  $("#btn-refine-criteria").disabled = readOnly;
  $("#btn-refine-bc").disabled = readOnly;
  $("#btn-generate-clients").disabled = readOnly;

  $("#compliance-panel").classList.add("hidden");

  renderGeneratedLeadsCard(c);
}

async function renderGeneratedLeadsCard(campaign) {
  const card = $("#generated-leads-card");
  if (campaign.status !== "approved") {
    card.classList.add("hidden");
    return;
  }
  card.classList.remove("hidden");
  $("#generated-leads-summary").textContent = "Loading...";
  $("#lead-status-breakdown").innerHTML = "";

  try {
    const leads = await api(`/api/sales_leads?campaign_id=${campaign.id}`);
    const total = leads.length;
    const by = { unassigned: 0, assigned: 0, in_progress: 0, rejected: 0, won: 0, lost: 0 };
    let viaRm = 0, viaCcc = 0;
    leads.forEach(l => {
      if (by[l.status] !== undefined) by[l.status] += 1;
      if (l.dispatch_channel === "RM") viaRm += 1;
      if (l.dispatch_channel === "CCC") viaCcc += 1;
    });
    $("#generated-leads-summary").textContent =
      `${total} sales lead(s) generated - ${viaRm} routed to RMs, ${viaCcc} routed to Call Centre (CCC), ${by.unassigned} awaiting dispatch.`;
    const stats = [
      ["Unassigned", by.unassigned, "unassigned"],
      ["Assigned", by.assigned, "assigned"],
      ["In Progress", by.in_progress, "in_progress"],
      ["Won", by.won, "won"],
      ["Lost", by.lost, "lost"],
      ["Rejected", by.rejected, "rejected"],
    ];
    $("#lead-status-breakdown").innerHTML = stats.map(([lbl, n, cls]) =>
      `<span class="stat"><span class="stat-val">${n}</span><span class="stat-label">${lbl}</span></span>`
    ).join("");
  } catch (e) {
    $("#generated-leads-summary").textContent = "Could not load sales leads: " + e.message;
  }
}

function openSalesLeadsForCampaign(campaignId) {
  // Activate the Sales Lead tab and prefilter by this campaign.
  $$(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === "sales_lead"));
  $$(".tab-panel").forEach(p => p.classList.toggle("active", p.id === "tab-sales_lead"));
  state.leads.campaignFilterId = Number(campaignId);
  $("#lead-filter-text").value = "";
  state.leads.filterText = "";
  loadLeadsList();
}

function isReadOnly() {
  const c = state.currentCampaign;
  if (!c) return true;
  if (state.role !== "product_user") return true;
  return !(c.status === "in_progress" || c.status === "rejected");
}
function canEditName() {
  const c = state.currentCampaign;
  if (!c) return false;
  if (state.role === "rm") return false;
  // PU can edit the name while the campaign is still editable, Manager can
  // always rename (per business request).
  if (state.role === "manager") return true;
  return c.status === "in_progress" || c.status === "rejected";
}

function checkProductDirty() {
  const current = selectedProductIds().sort();
  const saved = state.productsAtLoad;
  const dirty = current.length !== saved.length ||
    current.some((id, i) => id !== saved[i]);
  state.productsDirty = dirty;
  syncProductDirtyUi();
}
function syncProductDirtyUi() {
  const banner = $("#product-dirty-banner");
  const card = $("#products-card");
  if (state.productsDirty) {
    banner.classList.remove("hidden");
    card.classList.add("dirty");
  } else {
    banner.classList.add("hidden");
    card.classList.remove("dirty");
  }
}

function renderCriteriaRationale() {
  const el = $("#criteria-rationale");
  const items = state.criteriaRationale || [];
  if (!items.length) { el.innerHTML = ""; return; }
  el.innerHTML = `
    <details open>
      <summary>Rationale (${items.length})</summary>
      ${items.map(r => renderRationaleItem(r)).join("")}
    </details>
  `;
}
function renderBcRationale() {
  const el = $("#bc-rationale");
  const items = state.businessCaseRationale || [];
  if (!items.length) { el.innerHTML = ""; return; }
  el.innerHTML = `
    <details open>
      <summary>Rationale (${items.length}) - internal vs external evidence</summary>
      ${items.map(r => renderRationaleItem(r)).join("")}
    </details>
  `;
}
function renderRationaleItem(r) {
  const src = (r && r.source) || "heuristic";
  return `<div class="rationale-item source-${src}">
    <span class="src-tag">${src}</span>${escapeHtml((r && r.text) || "")}
  </div>`;
}

function renderBusinessCase() {
  const readOnly = isReadOnly();
  const grid = $("#business-case-grid");
  grid.innerHTML = BC_FIELDS.map(([key, label]) => {
    const val = state.businessCase[key] ?? "";
    const long = ["objective", "milestone_incentives", "risk_controls", "success_metrics"].includes(key);
    const input = long
      ? `<textarea data-bc-field="${key}" rows="2" ${readOnly ? "readonly" : ""}>${escapeHtml(val)}</textarea>`
      : `<input type="text" data-bc-field="${key}" value="${escapeHtml(val)}" ${readOnly ? "readonly" : ""} />`;
    return `<div class="bc-field"><label>${label}</label>${input}</div>`;
  }).join("");
  $$("[data-bc-field]").forEach(i => {
    i.addEventListener("input", (e) => {
      state.businessCase[e.target.dataset.bcField] = e.target.value;
    });
  });
}

function selectedProductIds() {
  return $$("#products-picker .chip.selected").map(c => Number(c.dataset.id));
}

// ---------------------- AI actions ----------------------

async function refineCriteriaAction(btn) {
  const prompt = $("#criteria-prompt").value.trim();
  const productIds = selectedProductIds();
  await withLoading(btn, async () => {
    const res = await api("/api/ai/refine_criteria", {
      method: "POST",
      body: {
        current_criteria: $("#selection-criteria").value,
        user_intent: prompt,
        product_ids: productIds,
      },
    });
    $("#selection-criteria").value = res.refined_criteria;
    // Replace (not append) - refine is a REWRITE, not accumulation.
    state.criteriaRationale = res.rationale || [];
    renderCriteriaRationale();
    $("#criteria-prompt").value = "";
    toast("Client-selection criteria refined");
  });
}

async function refineBusinessCaseAction(btn) {
  const prompt = $("#bc-prompt").value.trim();
  const productIds = selectedProductIds();
  const productCategory = productIds.length
    ? (state.products.find(p => p.id === productIds[0]) || {}).category
    : null;
  const targetSegment = state.businessCase.target_segment || null;
  const expectedLeadCount = state.matchedClients.total || null;
  await withLoading(btn, async () => {
    const res = await api("/api/ai/refine_business_case", {
      method: "POST",
      body: {
        current_case: state.businessCase,
        user_intent: prompt,
        product_category: productCategory,
        target_segment: targetSegment,
        expected_lead_count: expectedLeadCount,
        product_ids: productIds,
      },
    });
    state.businessCase = res.business_case || state.businessCase;
    // Replace (not append) - refine is a REWRITE.
    state.businessCaseRationale = res.rationale || [];
    renderBusinessCase();
    renderBcRationale();
    $("#bc-prompt").value = "";
    toast("Business case refined");
  });
}

async function refineAfterProductChange(btn) {
  // Chain both refinements so FE stays consistent with the new products.
  await withLoading(btn, async () => {
    const productIds = selectedProductIds();
    const productCategory = productIds.length
      ? (state.products.find(p => p.id === productIds[0]) || {}).category
      : null;

    const r1 = await api("/api/ai/refine_criteria", {
      method: "POST",
      body: {
        current_criteria: $("#selection-criteria").value,
        user_intent: "The selected campaign products changed. Realign the selection criteria to target the right client profile for these products.",
        product_ids: productIds,
      },
    });
    $("#selection-criteria").value = r1.refined_criteria;
    state.criteriaRationale = r1.rationale || [];
    renderCriteriaRationale();

    const r2 = await api("/api/ai/refine_business_case", {
      method: "POST",
      body: {
        current_case: state.businessCase,
        user_intent: "The selected campaign products changed. Realign the business case (rates, incentives, KPIs) to the new products.",
        product_category: productCategory,
        target_segment: state.businessCase.target_segment || null,
        expected_lead_count: state.matchedClients.total || null,
        product_ids: productIds,
      },
    });
    state.businessCase = r2.business_case || state.businessCase;
    state.businessCaseRationale = r2.rationale || [];
    renderBusinessCase();
    renderBcRationale();
    toast("Criteria and business case realigned to new products");
  });
}

async function generateClientsAction(btn) {
  await withLoading(btn, async () => {
    const criteria = $("#selection-criteria").value;
    const res = await api("/api/ai/retrieve_clients", { method: "POST", body: { criteria } });
    state.matchedClients = { total: res.total, sql: res.sql, rows: res.sample_rows };
    $("#matched-count").textContent = `Matched ${fmtNumber(res.total)} clients`;
    $("#btn-download-csv").classList.toggle("hidden", res.total === 0);

    const details = $("#sample-rows-details");
    if (res.sample_rows && res.sample_rows.length) {
      details.classList.remove("hidden");
      $("#sample-rows").innerHTML = renderRowsTable(res.sample_rows);
    } else {
      details.classList.add("hidden");
    }

    await api(`/api/campaigns/${state.currentCampaign.id}`, {
      method: "PUT",
      body: {
        selection_criteria: criteria,
        generated_sql: res.sql,
        matched_client_count: res.total,
        criteria_rationale: state.criteriaRationale,
      },
    });
    state.currentCampaign.matched_client_count = res.total;
  });
}

function renderRowsTable(rows) {
  if (!rows.length) return "<div class='muted'>No rows</div>";
  const cols = Object.keys(rows[0]);
  return `<table class="data-table"><thead><tr>${cols.map(c => `<th>${c}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(r => `<tr>${cols.map(c => `<td>${escapeHtml(r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}

async function downloadCsvAction() {
  const criteria = $("#selection-criteria").value;
  const res = await fetch("/api/ai/clients_csv", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ criteria }),
  });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `clients_campaign_${state.currentCampaign.id}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

// ---------------------- Save / submit ----------------------

async function saveCampaign(showToast = false) {
  const payload = {
    name: $("#campaign-name-input").value,
    selection_criteria: $("#selection-criteria").value,
    product_ids: selectedProductIds(),
    business_case: state.businessCase,
    business_case_rationale: state.businessCaseRationale,
    criteria_rationale: state.criteriaRationale,
    matched_client_count: state.currentCampaign.matched_client_count || 0,
  };
  await api(`/api/campaigns/${state.currentCampaign.id}`, { method: "PUT", body: payload });
  state.productsAtLoad = payload.product_ids.slice().sort();
  state.productsDirty = false;
  syncProductDirtyUi();
  if (showToast) toast("Saved");
}

async function submitCampaign(btn) {
  await withLoading(btn, async () => {
    await saveCampaign(false);
    const res = await api(`/api/campaigns/${state.currentCampaign.id}/submit`, {
      method: "POST", body: { actor: "product_user" },
    });
    if (res.status === "blocked") {
      const issues = res.compliance.issues.map(i => `<li>${escapeHtml(i.message)}</li>`).join("");
      const panel = $("#compliance-panel");
      panel.classList.remove("hidden");
      panel.innerHTML = `<strong>Compliance check failed.</strong><ul>${issues}</ul>`;
      toast("Compliance issues found - see panel", true);
      return;
    }
    $("#compliance-panel").classList.add("hidden");
    toast("Submitted for approval");
    await openCampaign(state.currentCampaign.id);
  });
}

async function abandonCampaign(btn) {
  if (!confirm("Abandon this campaign?")) return;
  await withLoading(btn, async () => {
    await api(`/api/campaigns/${state.currentCampaign.id}/abandon`, {
      method: "POST", body: { actor: "product_user" },
    });
    toast("Abandoned");
    await backToCampaignList();
  });
}

async function decideCampaign(decision, btn) {
  const comment = $("#approval-comment").value.trim();
  await withLoading(btn, async () => {
    const res = await api(`/api/campaigns/${state.currentCampaign.id}/${decision}`, {
      method: "POST", body: { actor: "manager", comment },
    });
    toast(`Campaign ${res.status}.` + (res.lead_generation ? ` ${res.lead_generation.leads_created} leads generated.` : ""));
    await openCampaign(state.currentCampaign.id);
  });
}

// ---------------------- Sales leads ----------------------

async function loadLeadsList() {
  $("#leads-list-view").classList.remove("hidden");
  $("#lead-detail-view").classList.add("hidden");

  const params = new URLSearchParams({ role: state.role });
  if (state.role === "rm" && state.rmId) params.set("rm_id", state.rmId);
  if (state.leads.campaignFilterId) params.set("campaign_id", state.leads.campaignFilterId);
  const leads = await api("/api/sales_leads?" + params.toString());
  state.leads.rows = leads;
  state.leads.selected.clear();
  // Capture the campaign name for the banner.
  if (state.leads.campaignFilterId && leads.length) {
    state.leads.campaignFilterName = leads[0].campaign_name || "";
  } else if (state.leads.campaignFilterId) {
    state.leads.campaignFilterName = `campaign #${state.leads.campaignFilterId}`;
  }
  renderLeadsTable();
}

function visibleLeadRows() {
  const s = state.leads;
  const q = s.filterText.trim().toLowerCase();
  let rows = s.rows.filter(l => {
    if (s.filterStatus && l.status !== s.filterStatus) return false;
    if (q) {
      const haystack = [l.client_name, l.campaign_name, l.rm_name, l.client_segment, l.client_industry]
        .filter(Boolean).join(" ").toLowerCase();
      if (!haystack.includes(q)) return false;
    }
    return true;
  });
  rows.sort((a, b) => compareRows(a, b, s.sortKey, s.sortDir));
  return rows;
}

function renderLeadsTable() {
  const rows = visibleLeadRows();
  const tbody = $("#leads-table tbody");
  const showCheck = state.role === "manager";
  tbody.innerHTML = rows.map(l => `
    <tr data-id="${l.id}">
      ${showCheck ? `<td class="col-check"><input type="checkbox" data-check-id="${l.id}" ${state.leads.selected.has(l.id) ? "checked" : ""} /></td>` : `<td class="col-check mgr-only"></td>`}
      <td>#${l.id}</td>
      <td>${escapeHtml(l.campaign_name)}</td>
      <td>${escapeHtml(l.client_name)} <span class="muted">(${l.client_segment})</span></td>
      <td><span class="pill ${l.status}">${l.status.replace("_", " ")}</span></td>
      <td>${l.assigned_to_label ? escapeHtml(l.assigned_to_label) : '<span class="muted">-</span>'}</td>
      <td>${(l.lead_score * 100).toFixed(0)}%</td>
      <td>${fmtDate(l.sla_due_at)}</td>
      <td>${fmtDate(l.created_at)}</td>
    </tr>
  `).join("") || `<tr><td colspan="9" class="muted" style="padding:20px;text-align:center">No sales leads</td></tr>`;

  $$("#leads-table tbody tr[data-id]").forEach(tr => {
    tr.addEventListener("click", (e) => {
      if (e.target.matches("input[type=checkbox]")) return;
      openLead(Number(tr.dataset.id));
    });
  });
  $$("#leads-table tbody input[data-check-id]").forEach(cb => {
    cb.addEventListener("click", (e) => e.stopPropagation());
    cb.addEventListener("change", () => {
      const id = Number(cb.dataset.checkId);
      if (cb.checked) state.leads.selected.add(id);
      else state.leads.selected.delete(id);
      updateLeadDeleteBtn();
      updateLeadDispatchBtn();
    });
  });
  applySortIndicator("#leads-table", "leads");
  updateLeadDeleteBtn();
  updateLeadDispatchBtn();

  // Campaign-scope banner.
  const banner = $("#leads-scope-banner");
  if (state.leads.campaignFilterId) {
    banner.classList.remove("hidden");
    $("#leads-scope-name").textContent = state.leads.campaignFilterName || `campaign #${state.leads.campaignFilterId}`;
  } else {
    banner.classList.add("hidden");
  }
}

function updateLeadDispatchBtn() {
  const btn = $("#btn-dispatch-leads");
  if (!btn) return;
  // Count how many of the selected are actually dispatchable (unassigned).
  const selectedUnassigned = state.leads.rows
    .filter(r => state.leads.selected.has(r.id) && r.status === "unassigned");
  btn.disabled = selectedUnassigned.length === 0;
  btn.textContent = selectedUnassigned.length
    ? `Dispatch selected (${selectedUnassigned.length})`
    : "Dispatch selected";
}

async function bulkDispatchLeads(btn) {
  const ids = [...state.leads.selected].filter(id =>
    state.leads.rows.find(r => r.id === id && r.status === "unassigned")
  );
  if (!ids.length) return;
  await withLoading(btn, async () => {
    const res = await api("/api/sales_leads/dispatch", {
      method: "POST", body: { lead_ids: ids, role: "manager" },
    });
    const msg = `${res.dispatched_count} dispatched` +
      (res.skipped_count ? `, ${res.skipped_count} could not be dispatched` : "");
    toast(msg);
    state.leads.selected.clear();
    await loadLeadsList();
  });
}

function updateLeadDeleteBtn() {
  const btn = $("#btn-delete-leads");
  if (!btn) return;
  const n = state.leads.selected.size;
  btn.disabled = n === 0;
  btn.textContent = n ? `Delete selected (${n})` : "Delete selected";
}

async function bulkDeleteLeads(btn) {
  const ids = [...state.leads.selected];
  if (!ids.length) return;
  if (!confirm(`Delete ${ids.length} sales lead(s)? This cannot be undone.`)) return;
  await withLoading(btn, async () => {
    await api("/api/sales_leads/bulk_delete", { method: "POST", body: { ids, role: "manager" } });
    state.leads.selected.clear();
    toast(`Deleted ${ids.length} sales lead(s)`);
    await loadLeadsList();
  });
}

async function openLead(id) {
  const lead = await api(`/api/sales_leads/${id}`);
  state.currentLead = lead;
  renderLeadDetail();
  $("#leads-list-view").classList.add("hidden");
  $("#lead-detail-view").classList.remove("hidden");
}

async function backToLeadsList() {
  await loadLeadsList();
}

function renderLeadDetail() {
  const l = state.currentLead;
  $("#lead-detail-title").textContent = `${l.campaign_name} - ${l.client_name}`;
  const pill = $("#lead-status-pill");
  pill.className = "pill " + l.status;
  pill.textContent = l.status.replace("_", " ");

  $("#lead-campaign-info").innerHTML = `
    <div><strong>Campaign:</strong> ${escapeHtml(l.campaign_name)}</div>
    <div><strong>Products:</strong> ${(l.campaign_products || []).map(p => escapeHtml(p.name)).join(", ") || "-"}</div>
    <div><strong>Client:</strong> ${escapeHtml(l.client_name)} (${l.client_segment}, ${l.client_industry}, ${l.client_location})</div>
    <div><strong>Assigned RM:</strong> ${l.rm_name ? escapeHtml(l.rm_name) : "<em class='muted'>Unassigned</em>"}</div>
  `;
  $("#lead-insight-block").innerHTML = `<p>${escapeHtml(l.lead_insight)}</p>`;
  $("#lead-score-value").textContent = `${(l.lead_score * 100).toFixed(0)}%`;
  $("#lead-score-bar .score-fill").style.width = `${Math.round(l.lead_score * 100)}%`;
  $("#lead-score-rationale").textContent = l.score_rationale || "-";
  $("#lead-client-background").innerHTML = formatClientBackground(l.client_background);

  const bc = safeJson(l.campaign_business_case_json);
  $("#lead-campaign-details").innerHTML = formatBusinessCase(bc, l.campaign_selection_criteria);

  const isRm = state.role === "rm" && l.assigned_rm_id === state.rmId;
  $("#rm-action-card").classList.toggle("hidden", !isRm);
  $("#rm-assigned-actions").classList.toggle("hidden", !(isRm && l.status === "assigned"));
  $("#rm-in-progress-actions").classList.toggle("hidden", !(isRm && l.status === "in_progress"));

  const tbody = $("#notes-tbody");
  tbody.innerHTML = (l.notes || []).map(n => `
    <tr data-note-id="${n.id}">
      <td><span class="note-view">${escapeHtml(n.note_text)}</span></td>
      <td>${fmtDate(n.updated_at)}</td>
      <td>
        <button class="link edit-note">Edit</button>
        <button class="link delete-note">Delete</button>
      </td>
    </tr>
  `).join("");
  $$("#notes-tbody tr").forEach(tr => {
    const noteId = Number(tr.dataset.noteId);
    tr.querySelector(".delete-note").addEventListener("click", async (e) => {
      if (!confirm("Delete note?")) return;
      await withLoading(e.target, async () => {
        await api(`/api/sales_leads/${l.id}/notes/${noteId}`, { method: "DELETE" });
        await openLead(l.id);
      });
    });
    tr.querySelector(".edit-note").addEventListener("click", () => {
      const span = tr.querySelector(".note-view");
      const current = span.textContent;
      span.innerHTML = `<textarea style="width:100%" rows="2">${escapeHtml(current)}</textarea>
        <div class="note-actions" style="margin-top:6px">
          <button class="ai-rephrase-row">AI Rephrase</button>
          <button class="primary save-edit">Save</button>
        </div>`;
      span.querySelector(".ai-rephrase-row").addEventListener("click", async (e) => {
        await withLoading(e.target, async () => {
          const ta = span.querySelector("textarea");
          const res = await api("/api/ai/rephrase", { method: "POST", body: { text: ta.value } });
          ta.value = res.rephrased;
        });
      });
      span.querySelector(".save-edit").addEventListener("click", async (e) => {
        await withLoading(e.target, async () => {
          const txt = span.querySelector("textarea").value;
          await api(`/api/sales_leads/${l.id}/notes/${noteId}`, { method: "PUT", body: { note_text: txt } });
          await openLead(l.id);
        });
      });
    });
  });
}

function safeJson(s) {
  if (!s) return {};
  try { return JSON.parse(s); } catch { return {}; }
}

/**
 * Coerce any legacy criteria text into clean bullet lines. If an earlier bug
 * persisted a Python-style list literal (e.g. "['- segment: BBRM', '- ...']")
 * into the DB, unwrap it here so the UI still looks right without needing a
 * manual edit.
 */
function cleanCriteriaText(raw) {
  if (!raw) return "";
  let text = String(raw).trim();
  if (text.startsWith("[") && text.endsWith("]")) {
    // Try JSON first, fall back to a single-quote swap.
    try {
      const parsed = JSON.parse(text);
      if (Array.isArray(parsed)) {
        return parsed.map(s => String(s).trim()).filter(Boolean).join("\n");
      }
    } catch {
      try {
        const parsed = JSON.parse(text.replace(/'/g, '"'));
        if (Array.isArray(parsed)) {
          return parsed.map(s => String(s).trim()).filter(Boolean).join("\n");
        }
      } catch { /* ignore */ }
    }
  }
  return text;
}

function formatClientBackground(text) {
  if (!text) return '<p class="muted">No background available.</p>';
  // Strip leading "- " bullets, split on newlines, ignore empties.
  const lines = String(text).split(/\r?\n/)
    .map(s => s.replace(/^\s*[-*\u2022]\s*/, "").trim())
    .filter(Boolean);
  if (!lines.length) return `<p>${escapeHtml(text)}</p>`;
  return `<ul class="client-bg-list">${lines.map(l => `<li>${escapeHtml(l)}</li>`).join("")}</ul>`;
}

const BC_LABELS = {
  objective: "Objective",
  target_segment: "Target segment",
  expected_response_rate_pct: "Expected response rate",
  rate_adjustment_bps: "Rate adjustment",
  promotion_weeks: "Promotion period",
  milestone_incentives: "Milestone incentives",
  expected_revenue_hkd: "Expected revenue",
  expected_lead_count: "Expected lead count",
  risk_controls: "Risk controls",
  success_metrics: "Success metrics",
};

function formatBcValue(key, val) {
  if (val === null || val === undefined || val === "") return "-";
  if (key === "expected_response_rate_pct") return `${val}%`;
  if (key === "rate_adjustment_bps") return `${val} bps`;
  if (key === "promotion_weeks") return `${val} weeks`;
  if (key === "expected_revenue_hkd") return `HKD ${Number(val).toLocaleString()}`;
  if (key === "expected_lead_count") return Number(val).toLocaleString();
  return String(val);
}

function formatBusinessCase(bc, selectionCriteria) {
  const dtdd = Object.keys(BC_LABELS).map(k => {
    const val = bc[k];
    if (val === undefined || val === null || val === "") return "";
    return `<dt>${BC_LABELS[k]}</dt><dd>${escapeHtml(formatBcValue(k, val))}</dd>`;
  }).filter(Boolean).join("");
  const grid = dtdd
    ? `<dl class="bc-readonly-grid">${dtdd}</dl>`
    : '<p class="muted">No business case details on file.</p>';
  const cleaned = cleanCriteriaText(selectionCriteria || "");
  const criteria = cleaned && cleaned.trim()
    ? `<div class="muted" style="margin-top:12px">Selection criteria:</div>
       ${formatClientBackground(cleaned)}`
    : "";
  return grid + criteria;
}

async function leadDecision(action, btn) {
  await withLoading(btn, async () => {
    const res = await api(`/api/sales_leads/${state.currentLead.id}/${action}`, { method: "POST" });
    toast(`Lead ${res.status}`);
    await openLead(state.currentLead.id);
  });
}

async function saveNoteAction(btn) {
  const text = $("#new-note-text").value.trim();
  if (!text) return;
  await withLoading(btn, async () => {
    await api(`/api/sales_leads/${state.currentLead.id}/notes`, { method: "POST", body: { note_text: text } });
    $("#new-note-text").value = "";
    await openLead(state.currentLead.id);
  });
}

async function rephraseNoteAction(btn) {
  const text = $("#new-note-text").value.trim();
  if (!text) { toast("Write something first", true); return; }
  await withLoading(btn, async () => {
    const res = await api("/api/ai/rephrase", { method: "POST", body: { text } });
    $("#new-note-text").value = res.rephrased;
  });
}

async function closeCaseAction(btn) {
  const outcome = $("#close-outcome").value;
  const note = $("#close-note").value;
  if (!outcome) { toast("Choose Won or Lost", true); return; }
  await withLoading(btn, async () => {
    await api(`/api/sales_leads/${state.currentLead.id}/close`, {
      method: "POST", body: { outcome, outcome_note: note },
    });
    toast(`Case marked ${outcome}`);
    await backToLeadsList();
  });
}

// ---------------------- Dashboard ----------------------

async function loadDashboard() {
  const params = new URLSearchParams({ role: state.role });
  if (state.role === "rm" && state.rmId) params.set("rm_id", state.rmId);
  const m = await api("/api/dashboard?" + params.toString());

  $("#dashboard-scope").textContent = state.role === "rm"
    ? "RM view - personal utilisation & win rate; top campaigns / RMs are global."
    : "Manager view - all available data.";

  $("#kpi-utilisation").textContent = m.utilisation_pct;
  $("#kpi-utilisation-sub").textContent = `${m.active_cases}/${m.capacity} cases in flight`;
  $("#kpi-winrate").textContent = m.win_rate_pct;
  $("#kpi-winrate-sub").textContent = `${m.won} won / ${m.lost} lost`;
  $("#kpi-active").textContent = m.active_cases;
  $("#kpi-active-sub").textContent = "Assigned or In Progress";
  $("#kpi-closed").textContent = m.won + m.lost;
  $("#kpi-closed-sub").textContent = "Won + Lost";

  $("#top-campaigns-tbody").innerHTML = m.top_campaigns.map(c => `
    <tr><td>${escapeHtml(c.name)}</td><td>${c.total_leads}</td><td>${c.won}</td><td>${c.win_rate_pct}%</td></tr>
  `).join("") || `<tr><td colspan="4" class="muted">No data</td></tr>`;
  $("#top-rms-tbody").innerHTML = m.top_rms.map(r => `
    <tr><td>${escapeHtml(r.name)}</td><td>${r.segment_pool}</td><td>${r.total_leads}</td><td>${r.won}</td><td>${r.win_rate_pct}%</td></tr>
  `).join("") || `<tr><td colspan="5" class="muted">No data</td></tr>`;
}

// ---------------------- go ----------------------
bootstrap().catch(e => toast("Init failed: " + e.message, true));
