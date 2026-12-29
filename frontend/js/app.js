// Application state, API synchronization, modals, toasts, floating widgets, and delegated events.

import { apiRequest, setCsrfToken } from './api.js';
import { destroyCharts, renderAdminCharts } from './charts.js';
import { getGuideConfig } from './guide.js';
import { icon } from './icons.js';
import {
  escapeHtml,
  formatExactToman,
  formatToman,
  toFa,
  TX_STATE_MAP,
} from './utils.js';
import { renderAdminLogin, renderEmployeeLogin, renderLanding } from './views_public.js';
import { applyA11yToDocument, formatSessionCountdown, renderFloatingWidgets, renderNotifBell } from './widgets.js';

const MOD_VER = '46';
const lazy = { admin: null, employee: null, sandbox: null, modalsExt: null, reports: null };
const lazyPending = {};
const LAZY_IMPORTERS = {
  admin: () => import(`./views_admin.js?v=${MOD_VER}`),
  employee: () => import(`./views_employee.js?v=${MOD_VER}`),
  sandbox: () => import(`./views_sandbox.js?v=${MOD_VER}`),
  modalsExt: () => import(`./modals_ext.js?v=${MOD_VER}`),
  reports: () => import(`./report_builder.js?v=${MOD_VER}`),
};

function loadLazy(key) {
  if (lazy[key]) return Promise.resolve(lazy[key]);
  if (!lazyPending[key]) {
    lazyPending[key] = LAZY_IMPORTERS[key]().then((m) => {
      lazy[key] = m;
      return m;
    }).catch((err) => {
      delete lazyPending[key];
      throw err;
    });
  }
  return lazyPending[key];
}

function renderSkeletonHtml() {
  return `
    <div class="tab-skeleton" aria-busy="true" aria-label="در حال بارگذاری">
      <div class="tab-skel-bar" style="width:32%;height:26px;"></div>
      <div class="grid-3">
        <div class="tab-skel-bar tab-skel-card"></div>
        <div class="tab-skel-bar tab-skel-card"></div>
        <div class="tab-skel-bar tab-skel-card"></div>
      </div>
      <div class="tab-skel-bar tab-skel-card" style="height:220px;"></div>
    </div>
  `;
}

function ensureAndRenderPortal(key, root) {
  if (root) root.innerHTML = renderSkeletonHtml();
  loadLazy(key).then(() => render()).catch((err) => {
    if (root) root.innerHTML = `<div class="page-narrow"><div class="card"><p class="text-danger">خطا در بارگذاری بخش: ${escapeHtml(err?.message || 'نامشخص')}</p></div></div>`;
  });
}

const DEFAULT_A11Y = {
  fontScale: 100,
  fontWeight: 'normal',
  bgColor: '',
  textColor: '',
};

function loadA11y() {
  try {
    const raw = localStorage.getItem('rasa_a11y');
    return raw ? { ...DEFAULT_A11Y, ...JSON.parse(raw) } : { ...DEFAULT_A11Y };
  } catch {
    return { ...DEFAULT_A11Y };
  }
}

function saveA11y(a11y) {
  try { localStorage.setItem('rasa_a11y', JSON.stringify(a11y)); } catch { /* ignore */ }
}

function loadTheme() {
  try {
    const t = localStorage.getItem('rasa_theme');
    return t === 'dark' ? 'dark' : 'light';
  } catch {
    return 'light';
  }
}

function applyDesignMode(mode) {
  const m = mode === 'modern' ? 'modern' : 'classic';
  document.documentElement.setAttribute('data-design', m);
  try { localStorage.setItem('rasa_design', m); } catch { /* ignore */ }
}

function loadSavedDesignMode() {
  try {
    return localStorage.getItem('rasa_design') === 'modern' ? 'modern' : 'classic';
  } catch {
    return 'classic';
  }
}

function applyTheme(theme) {
  const mode = theme === 'dark' ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', mode);
  try { localStorage.setItem('rasa_theme', mode); } catch { /* ignore */ }
  const btn = document.getElementById('themeToggleBtn');
  if (btn) {
    btn.innerHTML = icon(mode === 'dark' ? 'sun' : 'moon', 'icon-sm');
    btn.title = mode === 'dark' ? 'تغییر به تم لایت' : 'تغییر به تم دارک';
  }
}

const state = {
  portal: 'landing',
  theme: loadTheme(),
  openAdminGroups: {},
  openEmpGroups: {},
  user: null,
  sessionExpiresAtMs: null,
  sessionTimeoutMin: 10,
  adminSessionPolicies: [],
  publicData: null,
  sidebarOpen: false,
  showCardUnmasked: false,

  empLogin: { mode: 'login', step: 1, identifier: '6219-8610-4428-9104', challengeId: '', maskedMobile: '', devOtp: '', totpEnabled: false, fallbackLeft: 0, fallbackMode: false, otpExpireLeft: 0, otpResendsRemaining: 3, otpLockLeft: 0 },
  adminLogin: { mode: 'login', step: 1, role: 'superadmin', email: '', password: '', totp: '', devTotp: '', challengeId: '', maskedEmail: '', mfaExpireLeft: 0, resetToken: '' },

  notifications: [],
  notifUnread: 0,
  notifOpen: false,

  supportPublic: null,
  todayData: null,
  orgUnits: [],
  orgChartData: null,
  orgViewMode: 'tree',
  landingOpenFaq: null,
  landingFaqAnswers: {},
  supportOpen: false,
  supportMode: 'chat',
  supportChat: [],

  a11y: loadA11y(),
  a11yOpen: false,
  guideOpen: false,
  guideStep: 0,
  guideAuto: false,
  sidebarBadgeItems: {},
  sidebarBadges: {},
  scrollPct: 0,

  empTab: 'overview',
  empTxFilter: 'all',
  empData: null,
  empTickets: [],
  empSessions: [],

  adminTab: 'dashboard',
  adminChartsAnimated: false,
  adminDashboard: null,
  adminEmployees: [],
  adminEmpStatus: 'all',
  adminPolicies: [],
  adminLedger: [],
  adminLedgerFilter: 'all',
  adminProviders: [],
  adminReconciliations: [],
  adminReconFilter: 'all',
  adminPayroll: null,
  adminAppendix: [],
  adminAudit: [],
  adminAuditFilter: 'all',
  adminSecurityControls: [],
  adminSessions: [],
  adminSessionsFilter: 'all',
  auditVerifyResult: null,

  smsSubTab: 'gateway',
  smsData: null,
  smsLogs: [],
  reminders: [],
  adminNotifs: [],
  smsTestResult: null,

  emailSubTab: 'campaigns',
  emailData: null,

  supportSubTab: 'tickets',
  supportAdminData: null,
  calendarData: null,

  rbacSubTab: 'roles',
  rbacData: null,

  reportKey: 'credit_balances',
  reportData: null,
  reportCfg: null,

  sandboxWorkflows: [],
  sandboxTab: 'inquiry',
  openSandboxGroups: {},
  sandbox: {
    providerId: 'tara',
    aliasId: 'TRS-89F4-2A1C-7701',
    idempotencyKey: `INQ-${Math.floor(100000 + Math.random() * 899999)}`,
  },
  sandboxResponse: null,
};

const NAV_ITEMS = [
  { id: 'landing', label: 'درگاه اصلی', icon: 'globe' },
  { id: 'login-employee', label: 'ورود کارکنان', icon: 'key' },
  { id: 'login-admin', label: 'ورود مدیران', icon: 'lock' },
  { id: 'employee', label: 'پنل کارکنان', icon: 'wallet' },
  { id: 'admin', label: 'پنل سازمان', icon: 'dashboard' },
  { id: 'sandbox', label: 'API تامین‌کنندگان', icon: 'terminal' },
];

function toast(message, kind = 'success') {
  const host = document.getElementById('toastContainer');
  if (!host) return;
  const el = document.createElement('div');
  const iconName = kind === 'error' || kind === 'warn' ? 'alert' : kind === 'info' ? 'info' : 'check';
  el.className = `toast toast-${kind}`;
  el.innerHTML = `${icon(iconName, 'icon-sm')}<span>${escapeHtml(message)}</span>`;
  host.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

function openModal(title, bodyHtml, footHtml = '') {
  const backdrop = document.getElementById('modalBackdrop');
  const panel = document.getElementById('modalContent');
  panel.innerHTML = `
    <div class="modal-head">
      <h3 class="card-title">${escapeHtml(title)}</h3>
      <button type="button" class="btn btn-sm btn-outline" data-action="close-modal">${icon('x', 'icon-sm')}</button>
    </div>
    <div class="modal-body">${bodyHtml}</div>
    ${footHtml ? `<div class="modal-foot">${footHtml}</div>` : ''}
  `;
  backdrop.classList.remove('hidden');
}

function openModalObj(obj) {
  openModal(obj.title, obj.body, obj.foot);
}

function closeModal() {
  document.getElementById('modalBackdrop')?.classList.add('hidden');
}

function renderTopNav() {
  const nav = document.getElementById('globalPortalNav');
  if (nav) {
    nav.innerHTML = NAV_ITEMS.map((item) => `
      <button type="button" class="portal-btn ${state.portal === item.id ? 'active' : ''}" data-action="nav" data-portal="${item.id}">
        ${icon(item.icon, 'icon-sm')} <span>${escapeHtml(item.label)}</span>
      </button>
    `).join('');
  }
  const bell = document.getElementById('notifBellHost');
  if (bell) bell.innerHTML = renderNotifBell(state);
}

function renderWidgets() {
  const host = document.getElementById('floatingWidgets');
  if (host) host.innerHTML = renderFloatingWidgets(state);
  requestAnimationFrame(() => {
    const sc = document.getElementById('supportChatScroll');
    if (sc) sc.scrollTop = sc.scrollHeight;
  });
}

function render() {
  destroyCharts();
  applyTheme(state.theme);
  applyDesignMode(state.publicData?.ui_design_mode || loadSavedDesignMode());
  applyA11yToDocument(state.a11y);
  document.body.classList.toggle('sidebar-mobile-open', Boolean(state.sidebarOpen));
  renderTopNav();
  const root = document.getElementById('appRoot');
  if (root) {
    if (state.portal === 'landing') root.innerHTML = renderLanding(state);
    else if (state.portal === 'login-employee') root.innerHTML = renderEmployeeLogin(state);
    else if (state.portal === 'login-admin') root.innerHTML = renderAdminLogin(state);
    else if (state.portal === 'employee') {
      if (!lazy.employee) { ensureAndRenderPortal('employee', root); return; }
      root.innerHTML = lazy.employee.renderEmployeePortal(state);
    } else if (state.portal === 'admin') {
      if (!lazy.admin) { ensureAndRenderPortal('admin', root); return; }
      if (state.adminTab === 'reports' && !lazy.reports) { ensureAndRenderPortal('reports', root); return; }
      root.innerHTML = lazy.admin.renderAdminPortal(state);
    } else if (state.portal === 'sandbox') {
      if (!lazy.sandbox) { ensureAndRenderPortal('sandbox', root); return; }
      root.innerHTML = lazy.sandbox.renderSandbox(state);
    }
  }
  renderWidgets();
  if (state.portal === 'landing') {
    requestAnimationFrame(() => {
      syncProviderCarouselOverflow();
      applyHeroScenarioStage(heroStageIdx);
      bindLandingInteractions();
    });
  }
  if (state.portal === 'admin' && state.adminTab === 'dashboard') {
    renderAdminCharts(state.adminDashboard, { skipAnim: Boolean(state.adminChartsAnimated) });
    state.adminChartsAnimated = true;
  }
  if (state.portal === 'admin' || state.portal === 'employee' || state.portal === 'sandbox') {
    requestAnimationFrame(() => syncStickyMobileMenuBtn());
  }
  if (state.portal === 'admin' && state.adminTab === 'reports' && state.reportData && lazy.reports) {
    requestAnimationFrame(() => lazy.reports.scalePreviewSheets());
  }
  if (state.portal === 'admin' && state.adminTab === 'org_chart' && state.orgViewMode === 'tree') {
    requestAnimationFrame(() => {
      const canvas = document.querySelector('.org-canvas');
      if (canvas && canvas.scrollWidth > canvas.clientWidth) {
        const diff = canvas.scrollWidth - canvas.clientWidth;
        // Center horizontally in RTL scroll container
        canvas.scrollLeft = -Math.round(diff / 2);
      }
    });
  }
}

let guideAutoTimer = null;

function stopGuideAuto() {
  state.guideAuto = false;
  if (guideAutoTimer) {
    clearInterval(guideAutoTimer);
    guideAutoTimer = null;
  }
}

function startGuideAuto() {
  stopGuideAuto();
  state.guideAuto = true;
  guideAutoTimer = setInterval(() => {
    if (!state.guideOpen) { stopGuideAuto(); return; }
    const steps = getGuideConfig(state).steps || [];
    if (!steps.length) return;
    state.guideStep = (state.guideStep + 1) % steps.length;
    const cur = steps[state.guideStep];
    if (cur?.tab && (state.portal === 'admin' || state.portal === 'employee' || state.portal === 'sandbox')) {
      if (state.portal === 'admin') state.adminTab = cur.tab;
      else if (state.portal === 'employee') state.empTab = cur.tab;
      else if (state.portal === 'sandbox') state.sandboxTab = cur.tab;
    }
    render();
  }, 3400);
}

function _seenStorageKey() {
  const uid = state.user?.principal_id || 'anon';
  return `rasa_seen_badges_${state.user?.principal_type || 'guest'}_${uid}`;
}

function _loadSeenBadges() {
  try {
    return JSON.parse(localStorage.getItem(_seenStorageKey()) || '{}') || {};
  } catch {
    return {};
  }
}

function _saveSeenBadges(obj) {
  try { localStorage.setItem(_seenStorageKey(), JSON.stringify(obj)); } catch { /* ignore */ }
}

function recomputeSidebarBadgeCounts() {
  const seenMap = _loadSeenBadges();
  const counts = {};
  for (const [tabId, ids] of Object.entries(state.sidebarBadgeItems || {})) {
    const seenSet = new Set(seenMap[tabId] || []);
    const unseen = (ids || []).filter((id) => !seenSet.has(id));
    if (unseen.length > 0) counts[tabId] = unseen.length;
  }
  state.sidebarBadges = counts;
}

function markTabBadgeSeen(tabId) {
  if (!state.user || !tabId) return;
  const ids = state.sidebarBadgeItems?.[tabId] || [];
  if (!ids.length) return;
  const seenMap = _loadSeenBadges();
  const prev = new Set(seenMap[tabId] || []);
  let changed = false;
  for (const id of ids) {
    if (!prev.has(id)) { prev.add(id); changed = true; }
  }
  if (changed) {
    seenMap[tabId] = Array.from(prev).slice(-200);
    _saveSeenBadges(seenMap);
    recomputeSidebarBadgeCounts();
  }
}

async function refreshSidebarBadges() {
  if (!state.user) {
    state.sidebarBadgeItems = {};
    state.sidebarBadges = {};
    return;
  }
  try {
    const res = await apiRequest('GET', '/api/v1/sidebar/badges');
    state.sidebarBadgeItems = res.tab_items || {};
    recomputeSidebarBadgeCounts();
  } catch { /* ignore */ }
}

async function refreshNotifications() {
  if (!state.user) {
    state.notifications = [];
    state.notifUnread = 0;
    state.sidebarBadgeItems = {};
    state.sidebarBadges = {};
    return;
  }
  try {
    const [res] = await Promise.all([
      apiRequest('GET', '/api/v1/notifications'),
      refreshSidebarBadges(),
    ]);
    state.notifications = res.notifications || [];
    state.notifUnread = res.unread_count || 0;
  } catch { /* ignore */ }
}

async function loadPublicData() {
  try {
    const [pub, sup, td, ou] = await Promise.all([
      apiRequest('GET', '/api/v1/public/overview'),
      apiRequest('GET', '/api/v1/support/public-config'),
      apiRequest('GET', '/api/v1/public/today'),
      apiRequest('GET', '/api/v1/public/org-units'),
    ]);
    state.publicData = pub;
    applyDesignMode(pub?.ui_design_mode || 'classic');
    state.supportPublic = sup;
    state.todayData = td;
    state.orgUnits = ou?.units || [];
  } catch { /* ignore */ }
}

async function navigate(portal) {
  state.sidebarOpen = false;
  state.notifOpen = false;
  if (portal === 'employee') {
    if (!state.user || state.user.principal_type !== 'employee') {
      state.portal = 'login-employee';
      toast('برای دسترسی به پنل کارکنان احراز هویت کنید.', 'info');
      render();
      return;
    }
    state.portal = 'employee';
    await loadEmployeeData();
    return;
  }
  if (portal === 'admin') {
    if (!state.user || state.user.principal_type !== 'admin') {
      state.portal = 'login-admin';
      toast('برای دسترسی به پنل سازمان وارد شوید.', 'info');
      render();
      return;
    }
    state.portal = 'admin';
    await loadAdminTab(state.adminTab);
    return;
  }
  if (portal === 'sandbox') {
    state.portal = 'sandbox';
    if (!state.sandboxWorkflows.length) {
      try {
        const res = await apiRequest('GET', '/api/v1/sandbox/workflows');
        state.sandboxWorkflows = res.workflows || [];
      } catch (e) { toast(e.message, 'error'); }
    }
    render();
    return;
  }
  state.portal = portal;
  if (portal === 'login-admin' || portal === 'login-employee' || portal === 'landing') {
    await loadPublicData();
  }
  render();
}

async function loadEmployeeData() {
  try {
    state.empData = await apiRequest('GET', '/api/v1/employee/overview');
    if (state.empTab === 'tickets') {
      const tk = await apiRequest('GET', '/api/v1/employee/tickets');
      state.empTickets = tk.tickets || [];
    } else if (state.empTab === 'sessions') {
      const ses = await apiRequest('GET', '/api/v1/employee/sessions');
      state.empSessions = ses.sessions || [];
    }
    await refreshNotifications();
    markTabBadgeSeen(state.empTab);
    render();
  } catch (e) {
    if (e.status === 401) { state.user = null; state.portal = 'login-employee'; }
    toast(e.message, 'error');
    render();
  }
}

async function loadAdminTab(tab) {
  const adm = await loadLazy('admin');
  const allowed = adm.getAllowedAdminTabs(state.user);
  const chosen = allowed.some((t) => t.id === tab) ? tab : (allowed[0]?.id || 'dashboard');
  state.adminTab = chosen;
  try {
    const perms = new Set(state.user?.permissions || []);
    if (chosen === 'dashboard') {
      state.adminDashboard = await apiRequest('GET', '/api/v1/admin/dashboard');
    } else if (chosen === 'org_chart') {
      state.orgChartData = await apiRequest('GET', '/api/v1/admin/org-chart');
      state.orgUnits = state.orgChartData.units || [];
    } else if (chosen === 'employees') {
      const res = await apiRequest('GET', `/api/v1/admin/employees?status=${encodeURIComponent(state.adminEmpStatus)}`);
      state.adminEmployees = res.employees || [];
      const p = await apiRequest('GET', '/api/v1/admin/policies');
      state.adminPolicies = p.policies || [];
    } else if (chosen === 'policies') {
      const res = await apiRequest('GET', '/api/v1/admin/policies');
      state.adminPolicies = res.policies || [];
    } else if (chosen === 'ledger') {
      const res = await apiRequest('GET', `/api/v1/admin/ledger?action=${encodeURIComponent(state.adminLedgerFilter)}`);
      state.adminLedger = res.entries || [];
    } else if (chosen === 'providers_api') {
      const res = await apiRequest('GET', '/api/v1/admin/providers');
      state.adminProviders = res.providers || [];
    } else if (chosen === 'reconciliation') {
      const res = await apiRequest('GET', `/api/v1/admin/reconciliations?status=${encodeURIComponent(state.adminReconFilter)}`);
      state.adminReconciliations = res.reconciliations || [];
    } else if (chosen === 'payroll') {
      state.adminPayroll = await apiRequest('GET', '/api/v1/admin/payroll');
    } else if (chosen === 'financial_appendix') {
      const res = await apiRequest('GET', '/api/v1/admin/financial-appendix');
      state.adminAppendix = res.items || [];
    } else if (chosen === 'reports') {
      await loadLazy('reports');
      state.reportData = await apiRequest('GET', `/api/v1/admin/reports/${encodeURIComponent(state.reportKey)}`);
    } else if (chosen === 'sms_notifications') {
      const [sd, sl, rm] = await Promise.all([
        apiRequest('GET', '/api/v1/admin/sms/settings'),
        apiRequest('GET', '/api/v1/admin/sms/logs'),
        apiRequest('GET', '/api/v1/admin/reminders'),
      ]);
      state.smsData = sd;
      state.smsLogs = sl.logs || [];
      state.reminders = rm.rules || [];
      if (perms.has('notifications:manage')) {
        const nf = await apiRequest('GET', '/api/v1/admin/notifications');
        state.adminNotifs = nf.notifications || [];
      }
    } else if (chosen === 'email_marketing') {
      state.emailData = await apiRequest('GET', '/api/v1/admin/email/settings');
    } else if (chosen === 'support_admin') {
      state.supportAdminData = await apiRequest('GET', '/api/v1/admin/support/overview');
    } else if (chosen === 'calendar_admin') {
      state.calendarData = await apiRequest('GET', '/api/v1/admin/calendar');
    } else if (chosen === 'rbac_admin') {
      state.rbacData = await apiRequest('GET', '/api/v1/admin/roles');
    } else if (chosen === 'display_settings') {
      const us = await apiRequest('GET', '/api/v1/admin/ui-settings');
      if (state.publicData) {
        state.publicData.login_animation_model = us.login_animation_model || 'glass';
        state.publicData.ui_design_mode = us.ui_design_mode === 'modern' ? 'modern' : 'classic';
      } else {
        state.publicData = {
          login_animation_model: us.login_animation_model || 'glass',
          ui_design_mode: us.ui_design_mode === 'modern' ? 'modern' : 'classic',
        };
      }
      applyDesignMode(state.publicData.ui_design_mode);
    } else if (chosen === 'sessions_admin') {
      const [ss, sp, us] = await Promise.all([
        apiRequest('GET', '/api/v1/admin/sessions'),
        apiRequest('GET', '/api/v1/admin/sessions/policies'),
        apiRequest('GET', '/api/v1/admin/ui-settings'),
      ]);
      state.adminSessions = ss.sessions || [];
      state.adminSessionPolicies = sp.policies || [];
      if (state.publicData) {
        state.publicData.login_animation_model = us.login_animation_model || 'glass';
        state.publicData.ui_design_mode = us.ui_design_mode === 'modern' ? 'modern' : 'classic';
      } else {
        state.publicData = {
          login_animation_model: us.login_animation_model || 'glass',
          ui_design_mode: us.ui_design_mode === 'modern' ? 'modern' : 'classic',
        };
      }
      applyDesignMode(state.publicData.ui_design_mode);
      const mePol = state.adminSessionPolicies.find((p) => p.role === state.user?.role);
      if (mePol) state.sessionTimeoutMin = mePol.timeout_minutes;
      const curSes = state.adminSessions.find((s) => s.current);
      if (curSes && curSes.remaining_seconds !== undefined) {
        state.sessionExpiresAtMs = Date.now() + Number(curSes.remaining_seconds) * 1000;
      }
    } else if (chosen === 'audit') {
      const a = await apiRequest('GET', `/api/v1/admin/audit?level=${encodeURIComponent(state.adminAuditFilter)}`);
      state.adminAudit = a.logs || [];
      if (perms.has('security:read')) {
        const sc = await apiRequest('GET', '/api/v1/admin/security-controls');
        state.adminSecurityControls = sc.controls || [];
      }
      if (perms.has('sessions:read')) {
        const ss = await apiRequest('GET', '/api/v1/admin/sessions');
        state.adminSessions = ss.sessions || [];
      }
    }
    await refreshNotifications();
    markTabBadgeSeen(chosen);
  } catch (e) {
    if (e.status === 401) { state.user = null; state.portal = 'login-admin'; }
    toast(e.message, 'error');
  }
  render();
}

function showPurchaseModal(providerId) {
  const share = (state.empData?.shares || []).find((s) => s.provider_id === providerId);
  if (!share) return;
  const maxAvail = share.available_toman;
  const defAmt = Math.min(2_000_000, maxAvail);
  const groups = share.merchandise_groups || [{ code: 'GENERAL', label: 'کالا و خدمات عمومی' }];
  openModal(
    `صدور مجوز خرید در ${share.provider_name}`,
    `
      <form id="purchaseInitForm" class="stack">
        <div class="banner banner-info">${icon('shield', 'icon-sm')}<span>مانده قابل استفاده: <strong class="tnum">${formatExactToman(maxAvail)}</strong> · شناسه مستعار: <span class="mono">${escapeHtml(share.alias_id)}</span></span></div>
        <div class="field"><label class="label">پذیرنده</label><input id="pMerchant" class="input" value="فروشگاه زنجیره‌ای طرف قرارداد" required /></div>
        <div class="grid-2">
          <div class="field"><label class="label">گروه کالایی</label><select id="pGroup" class="select">${groups.map((g) => `<option value="${escapeHtml(g.code)}">${escapeHtml(g.label)}</option>`).join('')}</select></div>
          <div class="field"><label class="label">کانال</label><select id="pChannel" class="select"><option value="online_gateway">درگاه اینترنتی</option><option value="in_store_barcode">بارکد حضوری</option><option value="corporate_wallet">کیف سازمانی</option></select></div>
        </div>
        <div class="grid-2">
          <div class="field"><label class="label">مبلغ (تومان)</label><input id="pAmount" class="input tnum" type="number" min="100000" max="${maxAvail}" step="100000" value="${defAmt}" required /></div>
          <div class="field"><label class="label">اقساط</label><select id="pInst" class="select"><option value="4">۴ قسط</option><option value="6">۶ قسط</option><option value="10">۱۰ قسط</option></select></div>
        </div>
        <input type="hidden" id="pProviderId" value="${escapeHtml(providerId)}" />
      </form>
    `,
    `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="purchaseInitForm" class="btn btn-primary">ثبت رزرو و صدور تیکت</button>`,
  );
}

function showTxDetailModal(detail) {
  const tx = detail.transaction;
  const st = TX_STATE_MAP[tx.state] || { label: tx.state, cls: 'badge-neutral' };
  openModal(
    `جزئیات تراکنش ${tx.id}`,
    `
      <div class="stack">
        <div class="row-between"><span class="fw-700">${escapeHtml(tx.merchant_name)}</span><span class="badge ${st.cls}">${escapeHtml(st.label)}</span></div>
        <div class="grid-2 text-xs">
          <div>تامین‌کننده: <strong>${escapeHtml(tx.provider_name)}</strong></div>
          <div>مبلغ: <strong class="tnum">${formatExactToman(tx.amount_toman)}</strong></div>
          <div>تیکت: <span class="mono">${escapeHtml(tx.provider_ticket || '—')}</span></div>
          <div>رهگیری: <span class="mono">${escapeHtml(tx.provider_trace_id || '—')}</span></div>
        </div>
        <div class="stack-sm">
          ${(detail.events || []).map((ev) => `
            <div style="border:1px solid var(--border);border-radius:10px;padding:9px;background:var(--surface-alt);">
              <div class="row-between text-xs"><strong class="mono">${escapeHtml(ev.step_name)}</strong><span class="mono">${escapeHtml(ev.from_state || '—')} → ${escapeHtml(ev.to_state)}</span></div>
              <pre class="code-box" style="margin-top:6px;padding:8px;font-size:11px;">${escapeHtml(JSON.stringify(ev.payload, null, 2))}</pre>
            </div>
          `).join('')}
        </div>
      </div>
    `,
    `<button type="button" class="btn btn-outline" data-action="close-modal">بستن</button>`,
  );
}

async function runSandboxInquiry(mode) {
  const provider_id = document.getElementById('sbProvider')?.value || 'tara';
  const provider_alias_id = document.getElementById('sbAlias')?.value?.trim() || '';
  const idempotencyKey = document.getElementById('sbIdemp')?.value?.trim() || `INQ-${Date.now()}`;
  state.sandbox.providerId = provider_id;
  state.sandbox.aliasId = provider_alias_id;
  state.sandbox.idempotencyKey = idempotencyKey;

  const rawBody = JSON.stringify({ provider_id, provider_alias_id });
  try {
    const signTs = mode === 'stale_ts' ? Math.floor(Date.now() / 1000) - 900 : Math.floor(Date.now() / 1000);
    const sigRes = await apiRequest('POST', '/api/v1/sandbox/sign', { raw_body: rawBody, timestamp: signTs });
    const sig = mode === 'bad_sig' ? '0'.repeat(64) : sigRes.signature;
    const headers = {
      'Content-Type': 'application/json',
      'X-Signature': sig,
      'X-Timestamp': String(sigRes.timestamp),
      'Idempotency-Key': idempotencyKey,
    };
    if (mode === 'duplicate') {
      await fetch('/api/v1/provider/credit/inquiry', { method: 'POST', headers, body: rawBody });
    }
    const resp = await fetch('/api/v1/provider/credit/inquiry', { method: 'POST', headers, body: rawBody });
    const json = await resp.json();
    state.sandboxResponse = { status: resp.status, body: json };
    if (mode === 'valid' && resp.ok) {
      state.sandbox.idempotencyKey = `INQ-${Math.floor(100000 + Math.random() * 899999)}`;
      toast('استعلام معتبر با موفقیت انجام شد.');
    } else if (!resp.ok) {
      toast(`درخواست رد شد (HTTP ${resp.status}).`, 'warn');
    }
  } catch (e) { toast(e.message, 'error'); }
  render();
}

// Live scroll-percentage ring update
window.addEventListener('scroll', () => {
  const doc = document.documentElement;
  const max = Math.max(1, doc.scrollHeight - window.innerHeight);
  const pct = Math.max(0, Math.min(100, Math.round((window.scrollY / max) * 100)));
  if (pct !== state.scrollPct) {
    state.scrollPct = pct;
    const lbl = document.querySelector('.scroll-ring-label');
    const prog = document.querySelector('.scroll-ring-prog');
    if (lbl && prog) {
      const circ = 2 * Math.PI * 18;
      prog.setAttribute('stroke-dashoffset', (circ - (pct / 100) * circ).toFixed(1));
      lbl.textContent = `${toFa(pct)}٪`;
    }
  }
  syncStickyMobileMenuBtn();
}, { passive: true });

function toggleSidebarGroupDom(btn, mapObj) {
  const g = btn.dataset.group;
  const grpEl = btn.closest('.sb-group');
  if (!grpEl) return;
  const nextOpen = !grpEl.classList.contains('open');
  mapObj[g] = nextOpen;
  grpEl.classList.toggle('open', nextOpen);
  btn.setAttribute('aria-expanded', nextOpen ? 'true' : 'false');
  const groupBadge = grpEl.querySelector('.sb-group-meta .sb-badge');
  if (groupBadge) groupBadge.style.display = nextOpen ? 'none' : '';
}

function syncGuideSpotlightDom() {
  const activeTab = state.guideOpen ? (getGuideConfig(state).steps[state.guideStep || 0]?.tab || null) : null;
  document.querySelectorAll('.sidebar [data-tab]').forEach((el) => {
    el.classList.toggle('guide-spotlight', Boolean(activeTab && el.dataset.tab === activeTab));
  });
}

function toggleMobileSidebarDom(open) {
  state.sidebarOpen = open;
  document.body.classList.toggle('sidebar-mobile-open', Boolean(open));
  const sb = document.querySelector('.sidebar');
  if (sb) sb.classList.toggle('open', Boolean(open));
  const existingBd = document.querySelector('.sidebar-backdrop');
  if (open && !existingBd) {
    const ws = document.querySelector('.workspace');
    if (ws) {
      const bd = document.createElement('div');
      bd.className = 'sidebar-backdrop';
      bd.dataset.action = 'toggle-sidebar';
      ws.prepend(bd);
    }
  } else if (!open && existingBd) {
    existingBd.remove();
  }
}

// Delegated Click Handler
document.addEventListener('click', async (ev) => {
  if (ev.target.id === 'modalBackdrop') { closeModal(); return; }
  const btn = ev.target.closest('[data-action]');
  if (!btn) {
    if (state.notifOpen && !ev.target.closest('#notifBellHost')) {
      state.notifOpen = false;
      renderTopNav();
    }
    return;
  }
  const a = btn.dataset.action;

  try {
    if (a === 'close-modal') closeModal();
    else if (a === 'toggle-theme') {
      state.theme = state.theme === 'dark' ? 'light' : 'dark';
      applyTheme(state.theme);
      if (state.portal === 'landing') {
    requestAnimationFrame(() => {
      syncProviderCarouselOverflow();
      applyHeroScenarioStage(heroStageIdx);
      bindLandingInteractions();
    });
  }
  if (state.portal === 'admin' && state.adminTab === 'dashboard') {
        renderAdminCharts(state.adminDashboard, { skipAnim: true });
      }
    } else if (a === 'toggle-admin-group') {
      toggleSidebarGroupDom(btn, state.openAdminGroups);
    } else if (a === 'toggle-emp-group') {
      toggleSidebarGroupDom(btn, state.openEmpGroups);
    } else if (a === 'toggle-sidebar') {
      toggleMobileSidebarDom(!state.sidebarOpen);
    }
    else if (a === 'scroll-top') window.scrollTo({ top: 0, behavior: 'smooth' });
    else if (a === 'lp-next-hadith') {
      const list = state.todayData?.hadiths || [];
      const box = document.getElementById('lpHadithBox');
      if (list.length > 1 && box) {
        const curIdx = Number(box.dataset.idx || 0);
        const nextIdx = (curIdx + 1) % list.length;
        const h = list[nextIdx];
        box.classList.add('swap');
        setTimeout(() => {
          box.dataset.idx = String(nextIdx);
          box.innerHTML = `«${escapeHtml(h.text)}» <span class="lp-hadith-src">— ${escapeHtml(h.source)}</span>`;
          box.classList.remove('swap');
        }, 180);
      }
    }
    else if (a === 'hero-set-stage') {
      const s = Number(btn.dataset.stage || 1);
      heroStageIdx = Math.max(1, Math.min(4, s));
      applyHeroScenarioStage(heroStageIdx);
    } else if (a === 'prov-scroll') {
      const track = document.getElementById('provCarouselTrack');
      if (track) {
        const delta = Math.max(260, Math.round(track.clientWidth * 0.72));
        track.scrollBy({ left: btn.dataset.dir === 'right' ? delta : -delta, behavior: 'smooth' });
      }
    }
    else if (a === 'nav') await navigate(btn.dataset.portal);
    else if (a === 'nav-admin-role') {
      state.adminLogin = { ...state.adminLogin, role: btn.dataset.role, email: '', password: '', totp: '' };
      await navigate('login-admin');
    }
    // Notifications
    else if (a === 'toggle-notif-menu') {
      state.notifOpen = !state.notifOpen;
      if (state.notifOpen) await refreshNotifications();
      renderTopNav();
    } else if (a === 'notif-read') {
      await apiRequest('POST', `/api/v1/notifications/${encodeURIComponent(btn.dataset.id)}/read`);
      await refreshNotifications();
      renderTopNav();
    } else if (a === 'notif-read-all') {
      await apiRequest('POST', '/api/v1/notifications/read-all');
      await refreshNotifications();
      renderTopNav();
    }
    // Floating Support Widget
    else if (a === 'toggle-support-widget') {
      if (state.supportOpen && state.supportMode === 'escalate') {
        state.supportMode = 'chat';
      } else {
        state.supportOpen = !state.supportOpen;
        state.supportMode = 'chat';
      }
      if (state.supportOpen && !state.supportPublic) await loadPublicData();
      renderWidgets();
    } else if (a === 'support-open-escalate') {
      if (state.supportOpen && state.supportMode === 'escalate') {
        state.supportOpen = false;
      } else {
        state.supportOpen = true;
        state.supportMode = 'escalate';
      }
      if (state.supportOpen && !state.supportPublic) await loadPublicData();
      renderWidgets();
    } else if (a === 'support-switch-mode') {
      state.supportMode = btn.dataset.mode;
      renderWidgets();
    } else if (a === 'support-ask-faq') {
      const fid = Number(btn.dataset.faqId);
      state.supportChat.push({ sender_type: 'user', body: btn.dataset.q });
      const res = await apiRequest('POST', '/api/v1/support/chat', { faq_id: fid });
      state.supportChat.push({ sender_type: 'auto', body: res.answer, suggest_escalate: res.suggest_escalate });
      renderWidgets();
    }
    // Role Guide Drawer (updates drawer + spotlight without resetting dashboard/charts)
    else if (a === 'toggle-guide-drawer') {
      state.guideOpen = !state.guideOpen;
      if (state.guideOpen) {
        state.guideStep = 0;
        state.a11yOpen = false;
      } else {
        stopGuideAuto();
      }
      renderWidgets();
      syncGuideSpotlightDom();
    } else if (a === 'guide-set-step') {
      stopGuideAuto();
      state.guideStep = Number(btn.dataset.idx || 0);
      renderWidgets();
      syncGuideSpotlightDom();
    } else if (a === 'guide-prev') {
      stopGuideAuto();
      state.guideStep = Math.max(0, state.guideStep - 1);
      renderWidgets();
      syncGuideSpotlightDom();
    } else if (a === 'guide-next') {
      stopGuideAuto();
      const total = getGuideConfig(state).steps.length;
      state.guideStep = Math.min(total - 1, state.guideStep + 1);
      renderWidgets();
      syncGuideSpotlightDom();
    } else if (a === 'guide-toggle-auto') {
      if (state.guideAuto) stopGuideAuto();
      else startGuideAuto();
      renderWidgets();
    } else if (a === 'guide-jump') {
      const step = getGuideConfig(state).steps[Number(btn.dataset.idx || 0)];
      if (step) {
        if (step.portal && step.portal !== state.portal) {
          await navigate(step.portal);
        } else if (state.portal === 'admin' && step.tab) {
          await loadAdminTab(step.tab);
        } else if (state.portal === 'employee' && step.tab) {
          state.empTab = step.tab;
          await loadEmployeeData();
        } else if (state.portal === 'sandbox' && step.tab) {
          state.sandboxTab = step.tab;
          render();
        }
      }
    }
    // Compact Accessibility Widget
    else if (a === 'toggle-a11y-panel') {
      state.a11yOpen = !state.a11yOpen;
      renderWidgets();
    } else if (a === 'a11y-set-font') {
      state.a11y.fontScale = Number(btn.dataset.val || 100);
      saveA11y(state.a11y); applyA11yToDocument(state.a11y); renderWidgets();
    } else if (a === 'a11y-set-weight') {
      const w = btn.dataset.val;
      state.a11y.fontWeight = state.a11y.fontWeight === w ? 'normal' : w;
      saveA11y(state.a11y); applyA11yToDocument(state.a11y); renderWidgets();
    } else if (a === 'a11y-set-bg') {
      const c = btn.dataset.val;
      state.a11y.bgColor = state.a11y.bgColor === c ? '' : c;
      saveA11y(state.a11y); applyA11yToDocument(state.a11y); renderWidgets();
    } else if (a === 'a11y-set-color') {
      const c = btn.dataset.val;
      state.a11y.textColor = state.a11y.textColor === c ? '' : c;
      saveA11y(state.a11y); applyA11yToDocument(state.a11y); renderWidgets();
    } else if (a === 'a11y-reset') {
      state.a11y = { ...DEFAULT_A11Y };
      saveA11y(state.a11y); applyA11yToDocument(state.a11y); renderWidgets();
    }
    // Landing FAQ accordion
    else if (a === 'landing-toggle-faq') {
      const fid = Number(btn.dataset.id);
      if (state.landingOpenFaq === fid) {
        state.landingOpenFaq = null;
      } else {
        state.landingOpenFaq = fid;
        if (!state.landingFaqAnswers[fid]) {
          const res = await apiRequest('POST', '/api/v1/support/chat', { faq_id: fid });
          state.landingFaqAnswers[fid] = res.answer;
        }
      }
      render();
    }
    // Employee Tickets modal
    else if (a === 'open-emp-ticket-modal') {
      const t = (state.empTickets || []).find((x) => x.id === btn.dataset.id);
      if (t) {
        openModal(
          `تیکت ${t.id} — ${t.subject}`,
          `
            <div class="stack">
              <div class="stack-sm" style="max-height:240px;overflow-y:auto;border:1px solid var(--border);border-radius:10px;padding:10px;background:var(--surface-alt);">
                ${(t.messages || []).map((m) => `
                  <div class="chat-bubble ${m.sender_type === 'user' ? 'chat-user' : 'chat-auto'}" style="max-width:100%;">
                    <div class="text-xs" style="opacity:0.75;margin-bottom:2px;">${escapeHtml(m.sender_name)}</div>
                    <div>${escapeHtml(m.body)}</div>
                  </div>
                `).join('')}
              </div>
              <form id="empTicketReplyForm" class="stack-sm">
                <input type="hidden" id="etrId" value="${escapeHtml(t.id)}" />
                <div class="field"><label class="label">پیام جدید</label><textarea id="etrBody" class="textarea" required></textarea></div>
              </form>
            </div>
          `,
          `<button type="button" class="btn btn-outline" data-action="close-modal">بستن</button><button type="submit" form="empTicketReplyForm" class="btn btn-primary">ارسال پاسخ</button>`,
        );
      }
    }
    // Admin Calendar & Hadith delete
    else if (a === 'del-event') {
      await apiRequest('DELETE', `/api/v1/admin/calendar/events/${btn.dataset.id}`);
      toast('مناسبت حذف شد.'); await loadAdminTab('calendar_admin'); await loadPublicData();
    } else if (a === 'del-hadith') {
      await apiRequest('DELETE', `/api/v1/admin/calendar/hadiths/${btn.dataset.id}`);
      toast('حدیث حذف شد.'); await loadAdminTab('calendar_admin'); await loadPublicData();
    }
    // Auth modes
    else if (a === 'emp-auth-mode') {
      stopEmpFallbackTimer();
      stopAuthCountdownTimer();
      state.empLogin.mode = btn.dataset.mode;
      state.empLogin.step = 1;
      state.empLogin.fallbackMode = false;
      state.empLogin.otpExpireLeft = 0;
      render();
      if ((state.empLogin.otpLockLeft || 0) > 0) startAuthCountdownTimer();
    }
    else if (a === 'emp-otp-back') {
      stopEmpFallbackTimer();
      stopAuthCountdownTimer();
      state.empLogin.step = 1;
      state.empLogin.devOtp = '';
      state.empLogin.fallbackMode = false;
      state.empLogin.otpExpireLeft = 0;
      render();
      if ((state.empLogin.otpLockLeft || 0) > 0) startAuthCountdownTimer();
    }
    else if (a === 'emp-resend-otp') {
      if ((state.empLogin.otpExpireLeft || 0) > 0 || (state.empLogin.otpLockLeft || 0) > 0) return;
      try {
        const res = await apiRequest('POST', '/api/v1/auth/employee/request-otp', { identifier: state.empLogin.identifier });
        state.empLogin = {
          ...state.empLogin,
          mode: 'login',
          step: 2,
          challengeId: res.challenge_id,
          maskedMobile: res.masked_mobile || state.empLogin.maskedMobile,
          devOtp: res.dev_otp_code || '',
          totpEnabled: Boolean(res.totp_enabled),
          fallbackLeft: Number(res.totp_fallback_after_seconds || 60),
          fallbackMode: false,
          otpExpireLeft: Number(res.expires_in_seconds || 120),
          otpResendsRemaining: res.otp_resends_remaining ?? Math.max(0, (state.empLogin.otpResendsRemaining ?? 3) - 1),
          otpLockLeft: 0,
        };
        toast('کد تایید جدید ارسال شد.', 'info');
        render();
        startAuthCountdownTimer();
        if (state.empLogin.totpEnabled) startEmpFallbackTimer();
      } catch (err) {
        if (err.code === 'OTP_RESEND_LIMITED') {
          state.empLogin.otpLockLeft = Number(err.payload?.retry_after_seconds || 300);
          state.empLogin.otpResendsRemaining = 0;
          state.empLogin.otpExpireLeft = 0;
          render();
          startAuthCountdownTimer();
        }
        toast(err.message || 'خطا در ارسال مجدد کد', 'error');
      }
    }
    else if (a === 'emp-resend-forgot-otp') {
      if ((state.empLogin.otpExpireLeft || 0) > 0 || (state.empLogin.otpLockLeft || 0) > 0) return;
      try {
        const res = await apiRequest('POST', '/api/v1/auth/employee/forgot-password/request', { mobile: state.empLogin.forgotMobile });
        state.empLogin = {
          ...state.empLogin,
          mode: 'forgot',
          step: 2,
          challengeId: res.challenge_id || state.empLogin.challengeId,
          maskedMobile: res.masked_mobile || state.empLogin.maskedMobile,
          devOtp: res.dev_otp_code || '',
          otpExpireLeft: Number(res.expires_in_seconds || 120),
          otpResendsRemaining: res.otp_resends_remaining ?? Math.max(0, (state.empLogin.otpResendsRemaining ?? 3) - 1),
          otpLockLeft: 0,
        };
        toast('کد بازیابی جدید ارسال شد.', 'info');
        render();
        startAuthCountdownTimer();
      } catch (err) {
        if (err.code === 'OTP_RESEND_LIMITED') {
          state.empLogin.otpLockLeft = Number(err.payload?.retry_after_seconds || 300);
          state.empLogin.otpResendsRemaining = 0;
          state.empLogin.otpExpireLeft = 0;
          render();
          startAuthCountdownTimer();
        }
        toast(err.message || 'خطا در ارسال مجدد کد بازیابی', 'error');
      }
    }
    else if (a === 'emp-totp-fallback') {
      stopEmpFallbackTimer();
      state.empLogin.step = 3;
      state.empLogin.fallbackMode = true;
      render();
      const inp = document.getElementById('empTotpCode');
      if (inp) inp.focus();
    }
    else if (a === 'emp-sso-login') {
      const res = await apiRequest('POST', '/api/v1/auth/employee/sso', { employee_id: btn.dataset.empId });
      applySessionFromUser(res.user);
      await playLoginCelebration(res.user);
      await navigate('employee');
      showSwipeHint();
    } else if (a === 'admin-auth-mode') {
      stopAuthCountdownTimer();
      state.adminLogin.mode = btn.dataset.mode;
      state.adminLogin.step = 1;
      state.adminLogin.challengeId = '';
      state.adminLogin.devTotp = '';
      state.adminLogin.mfaExpireLeft = 0;
      render();
    } else if (a === 'admin-login-back') {
      stopAuthCountdownTimer();
      state.adminLogin.step = 1;
      state.adminLogin.challengeId = '';
      state.adminLogin.devTotp = '';
      state.adminLogin.totp = '';
      state.adminLogin.mfaExpireLeft = 0;
      render();
    }
    else if (a === 'pick-admin-role') {
      stopAuthCountdownTimer();
      const acc = (state.publicData?.dev_admin_accounts || []).find((x) => x.role === btn.dataset.role);
      state.adminLogin = { ...state.adminLogin, mode: 'login', step: 1, challengeId: '', maskedEmail: '', mfaExpireLeft: 0, role: btn.dataset.role, email: acc?.email || '', password: acc?.dev_password || '', totp: '', devTotp: '' };
      render();
    } else if (a === 'logout') {
      await apiRequest('POST', '/api/v1/auth/logout');
      clearSessionState();
      toast('نشست ابطال شد.', 'info'); await navigate('landing');
    }
    // Employee Portal
    else if (a === 'emp-tab') {
      const targetTab = btn.dataset.tab;
      if (state.sidebarOpen) toggleMobileSidebarDom(false);
      if (targetTab === state.empTab && state.empData) return;
      state.empTab = targetTab;
      if (state.empData && ['overview', 'providers', 'transactions', 'installments', 'privacy', 'support'].includes(targetTab)) {
        markTabBadgeSeen(targetTab);
        render();
      } else {
        await loadEmployeeData();
      }
    }
    else if (a === 'toggle-card-mask') { state.showCardUnmasked = !state.showCardUnmasked; render(); }
    else if (a === 'copy-text') { await navigator.clipboard.writeText(btn.dataset.value || ''); toast(`${btn.dataset.label || 'متن'} کپی شد.`); }
    else if (a === 'open-purchase-modal') showPurchaseModal(btn.dataset.providerId);
    else if (a === 'emp-tx-filter') { state.empTxFilter = btn.dataset.filter; render(); }
    else if (a === 'view-tx-detail') showTxDetailModal(await apiRequest('GET', `/api/v1/transactions/${encodeURIComponent(btn.dataset.txId)}`));
    else if (a === 'tx-verify') {
      const res = await apiRequest('POST', '/api/v1/employee/purchase/verify', { tx_id: btn.dataset.txId });
      toast(`تراکنش تایید شد (${res.result.trace_id}).`); await loadEmployeeData();
    } else if (a === 'tx-deliver') {
      const res = await apiRequest('POST', '/api/v1/employee/purchase/deliver', { tx_id: btn.dataset.txId });
      toast(`تحویل ثبت شد (${res.result.delivery_invoice_no}).`); await loadEmployeeData();
    } else if (a === 'tx-refund') {
      const res = await apiRequest('POST', '/api/v1/employee/purchase/refund', { tx_id: btn.dataset.txId, reason: 'درخواست لغو / مرجوعی کاربر' });
      toast(`وضعیت تراکنش: ${res.result.state}`); await loadEmployeeData();
    } else if (a === 'rotate-alias') {
      const res = await apiRequest('POST', `/api/v1/employee/aliases/${encodeURIComponent(btn.dataset.providerId)}/rotate`);
      toast(`شناسه جدید: ${res.new_alias_id}`); await loadEmployeeData();
    } else if (a === 'reload-emp-sessions') await loadEmployeeData();
    else if (a === 'revoke-emp-other-sessions') {
      const res = await apiRequest('POST', '/api/v1/employee/sessions/revoke-others', {});
      toast(`${toFa(res.revoked_count || 0)} نشست دیگر ابطال شد.`);
      await loadEmployeeData();
    } else if (a === 'revoke-emp-session') {
      await apiRequest('POST', `/api/v1/employee/sessions/${encodeURIComponent(btn.dataset.id)}/revoke`);
      toast('نشست باطل شد.'); await loadEmployeeData();
    }
    // Org Chart CRUD & view switch
    else if (a === 'org-view-mode') { state.orgViewMode = btn.dataset.mode; render(); }
    else if (a === 'open-org-unit-modal') {
      const mx = await loadLazy('modalsExt');
      openModalObj(mx.buildOrgUnitModal(state.orgChartData?.units || state.orgUnits, null, btn.dataset.parentId || ''));
    } else if (a === 'edit-org-unit') {
      const u = (state.orgChartData?.units || []).find((x) => x.id === btn.dataset.id);
      if (u) { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildOrgUnitModal(state.orgChartData?.units || state.orgUnits, u, '')); }
    } else if (a === 'del-org-unit') {
      await apiRequest('DELETE', `/api/v1/admin/org-units/${encodeURIComponent(btn.dataset.id)}`);
      toast('واحد سازمانی حذف شد.');
      await loadAdminTab('org_chart');
    }
    // Admin Navigation & Core CRUD
    else if (a === 'admin-tab') {
      const targetTab = btn.dataset.tab;
      if (state.sidebarOpen) toggleMobileSidebarDom(false);
      if (targetTab === state.adminTab && btn.closest('.sidebar')) return;
      await loadAdminTab(targetTab);
    }
    else if (a === 'admin-emp-filter') { state.adminEmpStatus = btn.dataset.status; await loadAdminTab('employees'); }
    else if (a === 'open-add-emp-modal') {
      const pols = state.adminPolicies || [];
      const deptUnits = (state.orgUnits || []).filter((u) => u.unit_type !== 'executive');
      const deptHtml = deptUnits.length
        ? `<select id="aeDept" class="select" required>${deptUnits.map((u) => `<option value="${escapeHtml(u.name)}">${escapeHtml(u.name)}</option>`).join('')}</select>`
        : `<input id="aeDept" class="input" value="عملیات و پشتیبانی" required />`;
      openModal('ثبت کارمند جدید', `
        <form id="addEmpForm" class="stack">
          <div class="grid-2"><div class="field"><label class="label">نام</label><input id="aeName" class="input" required /></div><div class="field"><label class="label">کد ملی</label><input id="aeNat" class="input mono" maxlength="10" required /></div></div>
          <div class="grid-2"><div class="field"><label class="label">موبایل</label><input id="aeMob" class="input mono" maxlength="11" required /></div><div class="field"><label class="label">واحد سازمانی</label>${deptHtml}</div></div>
          <div class="grid-2"><div class="field"><label class="label">سیاست</label><select id="aePolicy" class="select">${pols.map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)} (${formatToman(p.max_limit_toman)})</option>`).join('')}</select></div><div class="field"><label class="label">سقف (تومان)</label><input id="aeLimit" class="input tnum" type="number" min="1000000" value="60000000" required /></div></div>
        </form>
      `, `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="addEmpForm" class="btn btn-primary">ثبت</button>`);
    } else if (a === 'close-row-detail') {
      const sh = document.getElementById('rowDetailSheet');
      if (sh) sh.remove();
    } else if (a === 'emp-detail-sheet') {
      const emp = state.adminEmployees.find((e) => e.id === btn.dataset.id);
      if (emp) openEmpDetailSheet(emp);
    } else if (a === 'open-edit-emp-modal') {
      const emp = state.adminEmployees.find((e) => e.id === btn.dataset.id);
      if (emp) { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildEditEmpModal(emp, state.adminPolicies, state.orgUnits)); }
    } else if (a === 'del-emp') {
      const emp = state.adminEmployees.find((e) => e.id === btn.dataset.id);
      if (emp) openDeleteEmpModal(emp);
    } else if (a === 'confirm-del-emp') {
      const empId = btn.dataset.id;
      const mode = btn.dataset.mode === 'hard' ? 'hard' : 'archive';
      const qs = mode === 'hard' ? '?mode=hard' : '';
      await apiRequest('DELETE', `/api/v1/admin/employees/${encodeURIComponent(empId)}${qs}`);
      closeModal();
      toast(mode === 'hard' ? 'رکورد کارمند به‌طور کامل حذف شد.' : 'حساب کارمند بایگانی و از فهرست فعال حذف شد.');
      await loadAdminTab('employees');
    } else if (a === 'open-emp-totp-modal') {
      const emp = state.adminEmployees.find((e) => e.id === btn.dataset.id);
      if (emp) openTotpSetupModal({ kind: 'employee', id: emp.id, name: emp.full_name, enabled: Boolean(emp.totp_enabled) });
    } else if (a === 'open-admin-totp-modal') {
      const u = (state.rbacData?.users || []).find((x) => x.id === btn.dataset.id);
      if (u) openTotpSetupModal({ kind: 'admin', id: u.id, name: u.full_name, enabled: Boolean(u.totp_enabled) });
    } else if (a === 'totp-manage-action') {
      const { kind, id, op } = btn.dataset;
      const endpoint = kind === 'employee'
        ? `/api/v1/admin/employees/${encodeURIComponent(id)}/totp`
        : `/api/v1/admin/users/${encodeURIComponent(id)}/totp`;
      const res = await apiRequest('POST', endpoint, { action: op });
      if (op === 'disable') {
        closeModal();
        toast('Google Authenticator غیرفعال شد.', 'info');
      } else {
        showTotpQrResult(btn.dataset.name || id, res);
        toast(op === 'reset' ? 'کلید جدید تولید شد.' : 'Google Authenticator فعال شد.');
      }
      if (kind === 'employee') await loadAdminTab('employees');
      else await loadAdminTab('rbac_admin');
    } else if (a === 'emp-lifecycle') {
      const res = await apiRequest('POST', `/api/v1/admin/employees/${encodeURIComponent(btn.dataset.id)}/${btn.dataset.op}`);
      toast(`وضعیت تغییر یافت: ${res.status}`); await loadAdminTab('employees');
    } else if (a === 'open-alloc-modal') {
      const emp = state.adminEmployees.find((e) => e.id === btn.dataset.id);
      if (emp) {
        const entries = Object.entries(emp.shares || {});
        openModal(`سهمیه‌بندی اعتبار — ${emp.full_name}`, `
          <form id="allocForm" class="stack">
            <div class="text-xs text-muted">سقف کل مصوب: <strong class="tnum">${formatExactToman(emp.total_limit_toman)}</strong></div>
            <input type="hidden" id="alEmpId" value="${escapeHtml(emp.id)}" />
            ${entries.map(([pid, s]) => {
              const committed = (s.used_toman || 0) + (s.reserved_toman || 0);
              return `<div class="field"><label class="label">${escapeHtml(pid)} (حداقل: ${formatExactToman(committed)})</label><input class="input tnum" data-alloc-pid="${escapeHtml(pid)}" type="number" min="${committed}" max="${emp.total_limit_toman}" value="${s.allocated_toman}" required /></div>`;
            }).join('')}
          </form>
        `, `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="allocForm" class="btn btn-primary">ذخیره</button>`);
      }
    } else if (a === 'open-new-policy-modal') { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildNewPolicyModal()); }
    else if (a === 'open-policy-modal') {
      const p = state.adminPolicies.find((x) => x.id === btn.dataset.id);
      if (p) openModal(`ویرایش سیاست ${p.name}`, `
        <form id="policyForm" class="stack">
          <input type="hidden" id="pfId" value="${escapeHtml(p.id)}" />
          <div class="field"><label class="label">سقف اعتبار (تومان)</label><input id="pfLimit" class="input tnum" type="number" value="${p.max_limit_toman}" required /></div>
          <div class="field"><label class="label">مدت (ماه)</label><input id="pfMonths" class="input tnum" type="number" min="1" max="60" value="${p.duration_months}" required /></div>
          <div class="field"><label class="label">روش تسویه</label><select id="pfMode" class="select"><option value="payroll_deduction" ${p.settlement_mode === 'payroll_deduction' ? 'selected' : ''}>کسر از حقوق</option><option value="direct_payment" ${p.settlement_mode === 'direct_payment' ? 'selected' : ''}>پرداخت مستقیم</option></select></div>
        </form>
      `, `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="policyForm" class="btn btn-primary">ذخیره</button>`);
    } else if (a === 'del-policy') {
      await apiRequest('DELETE', `/api/v1/admin/policies/${encodeURIComponent(btn.dataset.id)}`);
      toast('سیاست حذف شد.'); await loadAdminTab('policies');
    } else if (a === 'admin-ledger-filter') { state.adminLedgerFilter = btn.dataset.filter; await loadAdminTab('ledger'); }
    else if (a === 'open-add-provider-modal') {
      openModal('اتصال تامین‌کننده جدید', `
        <form id="addProvForm" class="stack">
          <div class="grid-2"><div class="field"><label class="label">شناسه (id)</label><input id="apId" class="input mono" placeholder="azkivam" required /></div><div class="field"><label class="label">کد</label><input id="apCode" class="input mono" placeholder="AZKI-IR" required /></div></div>
          <div class="field"><label class="label">نام</label><input id="apName" class="input" required /></div>
          <div class="field"><label class="label">Base URL (HTTPS)</label><input id="apUrl" class="input mono" type="url" value="https://api.partner.ir/v1" required /></div>
          <div class="grid-2"><div class="field"><label class="label">کارمزد (bps)</label><input id="apFee" class="input tnum" type="number" value="120" required /></div><div class="field"><label class="label">احراز اصالت</label><input id="apAuth" class="input mono" value="OAuth2 + HMAC-SHA256" required /></div></div>
        </form>
      `, `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="addProvForm" class="btn btn-primary">ثبت آداپتور</button>`);
    } else if (a === 'edit-provider') {
      const pr = state.adminProviders.find((x) => x.id === btn.dataset.id);
      if (pr) { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildEditProviderModal(pr)); }
    } else if (a === 'del-provider') {
      const res = await apiRequest('DELETE', `/api/v1/admin/providers/${encodeURIComponent(btn.dataset.id)}`);
      toast(res.disabled ? 'تامین‌کننده دارای تراکنش است و غیرفعال شد.' : 'تامین‌کننده حذف شد.');
      await loadAdminTab('providers_api');
    } else if (a === 'admin-recon-filter') { state.adminReconFilter = btn.dataset.status; await loadAdminTab('reconciliation'); }
    else if (a === 'open-new-recon-modal') { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildNewReconModal()); }
    else if (a === 'resolve-recon') {
      await apiRequest('POST', `/api/v1/admin/reconciliations/${encodeURIComponent(btn.dataset.id)}/resolve`, { resolution_note: 'تطبیق نهایی' });
      toast('مغایرت بسته شد.'); await loadAdminTab('reconciliation');
    } else if (a === 'del-recon') {
      await apiRequest('DELETE', `/api/v1/admin/reconciliations/${encodeURIComponent(btn.dataset.id)}`);
      toast('رکورد مغایرت حذف شد.'); await loadAdminTab('reconciliation');
    } else if (a === 'settle-payroll') {
      const res = await apiRequest('POST', '/api/v1/admin/payroll/settle', { period_label: 'دی ۱۴۰۵' });
      toast(`بسته ${res.batch_id} تسویه شد.`); await loadAdminTab('payroll');
    } else if (a === 'open-new-appendix-modal') { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildNewAppendixModal()); }
    else if (a === 'edit-appendix') {
      const it = state.adminAppendix.find((x) => x.id === Number(btn.dataset.id));
      if (it) openModal(`ویرایش ردیف ${toFa(it.id)}`, `
        <form id="appendixForm" class="stack">
          <input type="hidden" id="axId" value="${it.id}" />
          <div class="field"><label class="label">مبلغ برآورد (تومان)</label><input id="axAmount" class="input tnum" type="number" min="0" value="${it.estimated_amount_toman}" required /></div>
          <div class="field"><label class="label">وضعیت</label><select id="axStatus" class="select"><option value="pending_rfq" ${it.status === 'pending_rfq' ? 'selected' : ''}>در انتظار استعلام</option><option value="estimated" ${it.status === 'estimated' ? 'selected' : ''}>برآورد اولیه</option><option value="approved" ${it.status === 'approved' ? 'selected' : ''}>تصویب‌شده</option></select></div>
          <div class="field"><label class="label">یادداشت</label><textarea id="axNotes" class="textarea">${escapeHtml(it.notes)}</textarea></div>
        </form>
      `, `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="appendixForm" class="btn btn-primary">ذخیره</button>`);
    } else if (a === 'del-appendix') {
      await apiRequest('DELETE', `/api/v1/admin/financial-appendix/${btn.dataset.id}`);
      toast('ردیف حذف شد.'); await loadAdminTab('financial_appendix');
    }
    // Reports Builder (A4 / A5)
    else if (a === 'select-report') { state.reportKey = btn.dataset.key; await loadAdminTab('reports'); }
    else if (a === 'rp-set') {
      const rp = await loadLazy('reports');
      const cfg = rp.ensureReportConfig(state);
      const { prop, val } = btn.dataset;
      if (['paper', 'orientation', 'margin', 'density', 'zoom'].includes(prop)) {
        cfg[prop] = val;
        render();
      }
    } else if (a === 'rp-toggle-sort') {
      const rp = await loadLazy('reports');
      const cfg = rp.ensureReportConfig(state);
      cfg.sortDir = cfg.sortDir === 'desc' ? 'asc' : 'desc';
      render();
    } else if (a === 'rp-cols-all') {
      const rp = await loadLazy('reports');
      const cfg = rp.ensureReportConfig(state);
      cfg.selectedCols = (state.reportData?.columns || []).map((_, i) => i);
      render();
    } else if (a === 'rp-autofit') {
      if (state.reportData) {
        const rp = await loadLazy('reports');
        const cfg = rp.ensureReportConfig(state);
        const spec = rp.getPaperSpec(cfg);
        cfg.selectedCols = rp.pickAutoFitColumns(state.reportData.columns || [], spec, cfg.showRowNo);
        cfg.density = 'auto';
        toast(`ستون‌ها برای چاپ تمیز در ${spec.label} تنظیم شدند.`);
        render();
      }
    } else if (a === 'rp-export-csv') {
      if (state.reportData) {
        const rp = await loadLazy('reports');
        const layout = rp.computeReportLayout(state.reportData, rp.ensureReportConfig(state), state.todayData);
        rp.downloadFilteredCsv(layout);
        toast('خروجی CSV گزارش دریافت شد.');
      }
    } else if (a === 'print-report') {
      if (state.reportData) {
        const rp = await loadLazy('reports');
        const layout = rp.computeReportLayout(state.reportData, rp.ensureReportConfig(state), state.todayData);
        await rp.printReportPages(layout);
      }
    }
    // SMS & Reminders & Notifications Admin
    else if (a === 'sms-subtab') { state.smsSubTab = btn.dataset.sub; render(); }
    else if (a === 'open-sms-tpl-modal') { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildSmsTplModal(null)); }
    else if (a === 'edit-sms-tpl') {
      const t = (state.smsData?.templates || []).find((x) => x.id === Number(btn.dataset.id));
      if (t) { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildSmsTplModal(t)); }
    } else if (a === 'del-sms-tpl') {
      await apiRequest('DELETE', `/api/v1/admin/sms/templates/${btn.dataset.id}`);
      toast('الگو حذف شد.'); await loadAdminTab('sms_notifications');
    } else if (a === 'open-reminder-modal') { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildReminderModal()); }
    else if (a === 'toggle-reminder') {
      await apiRequest('PUT', `/api/v1/admin/reminders/${btn.dataset.id}`, { is_active: btn.dataset.active === '1' });
      toast('وضعیت یادآور تغییر کرد.'); await loadAdminTab('sms_notifications');
    } else if (a === 'del-reminder') {
      await apiRequest('DELETE', `/api/v1/admin/reminders/${btn.dataset.id}`);
      toast('قاعده یادآور حذف شد.'); await loadAdminTab('sms_notifications');
    } else if (a === 'run-reminders-now') {
      const res = await apiRequest('POST', '/api/v1/admin/reminders/run');
      toast(`ارسال انجام شد: ${res.sms_sent} پیامک و ${res.notifications_created} اعلان.`);
      await loadAdminTab('sms_notifications');
    } else if (a === 'del-notif') {
      await apiRequest('DELETE', `/api/v1/admin/notifications/${encodeURIComponent(btn.dataset.id)}`);
      toast('اعلان حذف شد.'); await loadAdminTab('sms_notifications');
    }
    // Email Marketing Admin
    else if (a === 'email-subtab') { state.emailSubTab = btn.dataset.sub; render(); }
    else if (a === 'open-email-tpl-modal') { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildEmailTplModal(null)); }
    else if (a === 'edit-email-tpl') {
      const t = (state.emailData?.templates || []).find((x) => x.id === Number(btn.dataset.id));
      if (t) { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildEmailTplModal(t)); }
    } else if (a === 'del-email-tpl') {
      await apiRequest('DELETE', `/api/v1/admin/email/templates/${btn.dataset.id}`);
      toast('قالب ایمیل حذف شد.'); await loadAdminTab('email_marketing');
    } else if (a === 'open-campaign-modal') { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildCampaignModal(state.emailData?.templates || [], state.orgUnits)); }
    else if (a === 'send-campaign') {
      const res = await apiRequest('POST', `/api/v1/admin/email/campaigns/${encodeURIComponent(btn.dataset.id)}/send`);
      toast(`کمپین ارسال شد: ${res.sent} از ${res.recipients}`);
      await loadAdminTab('email_marketing');
    } else if (a === 'del-campaign') {
      await apiRequest('DELETE', `/api/v1/admin/email/campaigns/${encodeURIComponent(btn.dataset.id)}`);
      toast('کمپین حذف شد.'); await loadAdminTab('email_marketing');
    }
    // Support Admin
    else if (a === 'support-subtab') { state.supportSubTab = btn.dataset.sub; render(); }
    else if (a === 'open-faq-modal') { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildFaqModal(null)); }
    else if (a === 'edit-faq') {
      const f = (state.supportAdminData?.faqs || []).find((x) => x.id === Number(btn.dataset.id));
      if (f) { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildFaqModal(f)); }
    } else if (a === 'del-faq') {
      await apiRequest('DELETE', `/api/v1/admin/support/faqs/${btn.dataset.id}`);
      toast('پرسش حذف شد.'); await loadAdminTab('support_admin');
    } else if (a === 'open-ticket-modal') {
      const t = (state.supportAdminData?.tickets || []).find((x) => x.id === btn.dataset.id);
      if (t) { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildTicketModal(t)); }
    } else if (a === 'del-ticket') {
      await apiRequest('DELETE', `/api/v1/admin/support/tickets/${encodeURIComponent(btn.dataset.id)}`);
      toast('تیکت حذف شد.'); await loadAdminTab('support_admin');
    }
    // RBAC Admin
    else if (a === 'rbac-subtab') { state.rbacSubTab = btn.dataset.sub; render(); }
    else if (a === 'open-role-modal') { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildRoleModal(state.rbacData?.permission_catalog || [], null)); }
    else if (a === 'edit-role') {
      const r = (state.rbacData?.roles || []).find((x) => x.id === btn.dataset.id);
      if (r) { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildRoleModal(state.rbacData?.permission_catalog || [], r)); }
    } else if (a === 'del-role') {
      await apiRequest('DELETE', `/api/v1/admin/roles/${encodeURIComponent(btn.dataset.id)}`);
      toast('نقش حذف شد.'); await loadAdminTab('rbac_admin');
    } else if (a === 'open-admin-user-modal') { const mx = await loadLazy('modalsExt'); openModalObj(mx.buildAdminUserModal(state.rbacData?.roles || [], state.orgUnits)); }
    else if (a === 'unlock-admin-user') {
      await apiRequest('POST', `/api/v1/admin/users/${encodeURIComponent(btn.dataset.id)}/unlock`);
      toast('قفل حساب برداشته شد.'); await loadAdminTab('rbac_admin');
    } else if (a === 'del-admin-user') {
      await apiRequest('DELETE', `/api/v1/admin/users/${encodeURIComponent(btn.dataset.id)}`);
      toast('کاربر غیرفعال شد.'); await loadAdminTab('rbac_admin');
    }
    // Audit & Sandbox
    else if (a === 'admin-audit-filter') { state.adminAuditFilter = btn.dataset.level; await loadAdminTab('audit'); }
    else if (a === 'verify-audit-chain') {
      state.auditVerifyResult = await apiRequest('GET', '/api/v1/admin/audit/verify');
      toast(state.auditVerifyResult.valid ? 'زنجیره ممیزی سالم است.' : 'تغییر غیرمجاز شناسایی شد!', state.auditVerifyResult.valid ? 'success' : 'error');
      render();
    } else if (a === 'admin-sessions-filter') {
      state.adminSessionsFilter = btn.dataset.filter;
      render();
    } else if (a === 'revoke-admin-other-sessions') {
      const res = await apiRequest('POST', '/api/v1/admin/sessions/revoke-others', {});
      toast(`${toFa(res.revoked_count || 0)} نشست دیگر ابطال شد.`);
      await loadAdminTab(state.adminTab === 'audit' ? 'audit' : 'sessions_admin');
    } else if (a === 'revoke-admin-user-sessions') {
      const res = await apiRequest('POST', '/api/v1/admin/sessions/revoke-user', {
        principal_type: btn.dataset.ptype,
        principal_id: btn.dataset.pid,
      });
      toast(`${toFa(res.revoked_count || 0)} نشست کاربر ابطال شد.`);
      await loadAdminTab(state.adminTab === 'audit' ? 'audit' : 'sessions_admin');
    } else if (a === 'revoke-admin-session') {
      await apiRequest('POST', `/api/v1/admin/sessions/${encodeURIComponent(btn.dataset.id)}/revoke`);
      toast('نشست باطل شد.'); await loadAdminTab(state.adminTab === 'audit' ? 'audit' : 'sessions_admin');
    } else if (a === 'revoke-group-sessions') {
      const grp = btn.dataset.group;
      const res = await apiRequest('POST', '/api/v1/admin/sessions/revoke-group', { group: grp });
      const label = grp === 'employees' ? 'کارکنان' : 'مدیران سطح ۲';
      toast(`${toFa(res.revoked_count || 0)} نشست فعال ${label} ابطال شد.`);
      await loadAdminTab('sessions_admin');
    } else if (a === 'save-session-policy-group') {
      const grp = btn.dataset.group;
      const inp = document.getElementById(btn.dataset.input);
      const mins = Number(inp?.value || 10);
      const res = await apiRequest('PUT', '/api/v1/admin/sessions/policies', {
        target: 'group', group: grp, timeout_minutes: mins, apply_to_active: true,
      });
      toast(`مهلت نشست به ${toFa(res.timeout_minutes)} دقیقه تغییر کرد (${toFa(res.updated_sessions || 0)} نشست به‌روز شد).`);
      await loadAdminTab('sessions_admin');
    } else if (a === 'save-session-policy-role') {
      const rk = btn.dataset.role;
      const inp = document.getElementById(`spRole_${rk}`);
      const mins = Number(inp?.value || 10);
      const res = await apiRequest('PUT', '/api/v1/admin/sessions/policies', {
        target: 'role', role: rk, timeout_minutes: mins, apply_to_active: true,
      });
      toast(`مهلت نقش به ${toFa(res.timeout_minutes)} دقیقه تغییر کرد.`);
      await loadAdminTab('sessions_admin');
    } else if (a === 'save-ui-design') {
      const design = btn.dataset.design === 'modern' ? 'modern' : 'classic';
      const res = await apiRequest('PUT', '/api/v1/admin/ui-settings', { ui_design_mode: design });
      if (!state.publicData) state.publicData = {};
      state.publicData.ui_design_mode = res.ui_design_mode;
      applyDesignMode(res.ui_design_mode);
      toast(design === 'modern' ? 'طرح مدرن روی کل سامانه فعال شد.' : 'طرح کلاسیک روی کل سامانه فعال شد.');
      render();
    } else if (a === 'save-login-anim') {
      const model = btn.dataset.model === 'flip' ? 'flip' : 'glass';
      const res = await apiRequest('PUT', '/api/v1/admin/ui-settings', { login_animation_model: model });
      if (!state.publicData) state.publicData = {};
      state.publicData.login_animation_model = res.login_animation_model;
      toast(model === 'flip' ? 'مدل ۲ (چرخش سه‌بعدی ساتن) فعال شد.' : 'مدل ۱ (شیشه‌ای روشن مینیمال) فعال شد.');
      render();
    } else if (a === 'preview-login-anim') {
      const model = btn.dataset.model === 'flip' ? 'flip' : 'glass';
      await playLoginCelebration(state.user || {
        full_name: 'امیرحسین رضایی',
        department: 'فناوری و محصول',
        principal_type: 'employee',
        rasa_id: '6219-8610-4428-9104',
      }, model);
    } else if (a === 'sb-tab') {
      state.sandboxTab = btn.dataset.tab;
      state.sidebarOpen = false;
      render();
    } else if (a === 'toggle-sb-group') {
      toggleSidebarGroupDom(btn, state.openSandboxGroups);
    } else if (a === 'sb-fill-alias') {
      state.sandbox.providerId = btn.dataset.prov;
      state.sandbox.aliasId = btn.dataset.alias;
      state.sandbox.idempotencyKey = `INQ-${Math.floor(100000 + Math.random() * 899999)}`;
      render();
    } else if (a === 'sb-run') await runSandboxInquiry(btn.dataset.mode);
  } catch (e) {
    toast(e.message || 'خطا در اجرای عملیات', 'error');
  }
});

// Delegated Form Submissions
document.addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const f = ev.target;
  try {
    if (f.id === 'supportChatForm') {
      const inp = document.getElementById('supportChatInput');
      const msg = inp.value.trim();
      if (!msg) return;
      state.supportChat.push({ sender_type: 'user', body: msg });
      inp.value = '';
      renderWidgets();
      const res = await apiRequest('POST', '/api/v1/support/chat', { message: msg });
      state.supportChat.push({ sender_type: 'auto', body: res.answer, suggest_escalate: res.suggest_escalate });
      renderWidgets();
    } else if (f.id === 'supportEscalateForm') {
      const res = await apiRequest('POST', '/api/v1/support/tickets', {
        requester_name: document.getElementById('supName').value.trim(),
        contact_phone: document.getElementById('supPhone').value.trim(),
        contact_email: document.getElementById('supEmail').value.trim(),
        subject: document.getElementById('supSubject').value.trim(),
        priority: document.getElementById('supPriority').value,
        message: document.getElementById('supMessage').value.trim(),
        transcript: state.supportChat,
      });
      state.supportChat = [];
      state.supportMode = 'chat';
      state.supportOpen = false;
      toast(`درخواست ثبت و با کد ${res.ticket_id} به پشتیبانی ارجاع شد.`);
      renderWidgets();
    } else if (f.id === 'empForgotReqForm') {
      const mobile = document.getElementById('fpMobile').value.trim();
      const res = await apiRequest('POST', '/api/v1/auth/employee/forgot-password/request', { mobile });
      state.empLogin = {
        ...state.empLogin,
        mode: 'forgot',
        step: 2,
        forgotMobile: mobile,
        challengeId: res.challenge_id,
        maskedMobile: res.masked_mobile || mobile,
        devOtp: res.dev_otp_code || '',
        otpExpireLeft: Number(res.expires_in_seconds || 120),
        otpResendsRemaining: res.otp_resends_remaining ?? 3,
        otpLockLeft: 0,
      };
      toast(res.message || 'کد بازیابی پیامک شد.');
      render();
      startAuthCountdownTimer();
    } else if (f.id === 'empForgotConfirmForm') {
      const otpCode = document.getElementById('fpOtp').value.trim();
      const newPw = document.getElementById('fpNewPw').value;
      const newPw2 = document.getElementById('fpNewPw2').value;
      if (newPw !== newPw2) {
        toast('تکرار رمز عبور جدید با مقدار واردشده مطابقت ندارد.', 'error');
        return;
      }
      const res = await apiRequest('POST', '/api/v1/auth/employee/forgot-password/confirm', {
        challenge_id: state.empLogin.challengeId,
        mobile: state.empLogin.forgotMobile,
        otp_code: otpCode,
        new_password: newPw,
      });
      toast(res.message || 'رمز عبور جدید با موفقیت ثبت شد.');
      stopAuthCountdownTimer();
      state.empLogin = {
        ...state.empLogin,
        mode: 'login',
        step: 1,
        challengeId: '',
        devOtp: '',
        forgotMobile: '',
        otpExpireLeft: 0,
        otpLockLeft: 0,
      };
      render();
    } else if (f.id === 'empRegisterForm') {
      const res = await apiRequest('POST', '/api/v1/auth/employee/register', {
        full_name: document.getElementById('regName').value.trim(),
        national_id: document.getElementById('regNat').value.trim(),
        mobile: document.getElementById('regMob').value.trim(),
        department: document.getElementById('regDept').value.trim(),
        job_title: document.getElementById('regTitle').value.trim(),
      });
      toast(`درخواست ثبت شد (${res.request_id}).`);
      state.empLogin.mode = 'login';
      render();
    } else if (f.id === 'empOtpReqForm') {
      const identifier = document.getElementById('empIdentifier').value.trim();
      const res = await apiRequest('POST', '/api/v1/auth/employee/request-otp', { identifier });
      state.empLogin = {
        mode: 'login',
        step: 2,
        identifier,
        challengeId: res.challenge_id,
        maskedMobile: res.masked_mobile,
        devOtp: res.dev_otp_code || '',
        totpEnabled: Boolean(res.totp_enabled),
        fallbackLeft: Number(res.totp_fallback_after_seconds || 60),
        fallbackMode: false,
        otpExpireLeft: Number(res.expires_in_seconds || 120),
        otpResendsRemaining: res.otp_resends_remaining ?? 3,
        otpLockLeft: 0,
      };
      toast('کد یکبار مصرف صادر شد.', 'info');
      render();
      startAuthCountdownTimer();
      if (state.empLogin.totpEnabled) startEmpFallbackTimer();
    } else if (f.id === 'empOtpVerifyForm') {
      const res = await apiRequest('POST', '/api/v1/auth/employee/verify-otp', {
        challenge_id: state.empLogin.challengeId,
        otp_code: document.getElementById('empOtpCode').value.trim(),
      });
      if (res.require_totp) {
        stopEmpFallbackTimer();
        stopAuthCountdownTimer();
        state.empLogin.step = 3;
        state.empLogin.fallbackMode = false;
        state.empLogin.devOtp = '';
        toast('کد پیامکی تایید شد؛ کد Google Authenticator را وارد کنید.', 'info');
        render();
        const inp = document.getElementById('empTotpCode');
        if (inp) inp.focus();
        return;
      }
      stopEmpFallbackTimer();
      stopAuthCountdownTimer();
      state.empLogin.step = 1; state.empLogin.devOtp = ''; state.empLogin.otpExpireLeft = 0; state.empLogin.otpLockLeft = 0;
      applySessionFromUser(res.user);
      await playLoginCelebration(res.user);
      await navigate('employee');
      showSwipeHint();
    } else if (f.id === 'empTotpVerifyForm') {
      const res = await apiRequest('POST', '/api/v1/auth/employee/verify-totp', {
        challenge_id: state.empLogin.challengeId,
        totp_code: document.getElementById('empTotpCode').value.trim(),
        fallback: Boolean(state.empLogin.fallbackMode),
      });
      stopEmpFallbackTimer();
      stopAuthCountdownTimer();
      state.empLogin.step = 1; state.empLogin.devOtp = ''; state.empLogin.fallbackMode = false; state.empLogin.otpExpireLeft = 0; state.empLogin.otpLockLeft = 0;
      applySessionFromUser(res.user);
      await playLoginCelebration(res.user);
      await navigate('employee');
      showSwipeHint();
    } else if (f.id === 'adminForgotForm') {
      const res = await apiRequest('POST', '/api/v1/auth/admin/forgot-password', { email: document.getElementById('afEmail').value.trim() });
      if (res.dev_reset_token) state.adminLogin.resetToken = res.dev_reset_token;
      toast(res.message, 'info'); render();
    } else if (f.id === 'adminResetForm') {
      const res = await apiRequest('POST', '/api/v1/auth/admin/reset-password', { token: document.getElementById('arToken').value.trim(), new_password: document.getElementById('arPwd').value });
      state.adminLogin.mode = 'login'; state.adminLogin.resetToken = '';
      toast(res.message); render();
    } else if (f.id === 'adminLoginStep1Form') {
      const email = document.getElementById('adminEmail').value.trim();
      const password = document.getElementById('adminPassword').value;
      const res = await apiRequest('POST', '/api/v1/auth/admin/login/step1', { email, password });
      if (res.require_totp) {
        state.adminLogin = {
          ...state.adminLogin,
          step: 2,
          email,
          password,
          challengeId: res.challenge_id,
          maskedEmail: res.masked_email || email,
          devTotp: res.dev_totp_code || '',
          totp: '',
          mfaExpireLeft: Number(res.expires_in_seconds || 120),
        };
        toast('رمز عبور تایید شد؛ کد Google Authenticator را وارد کنید.', 'info');
        render();
        startAuthCountdownTimer();
        const inp = document.getElementById('adminTotp');
        if (inp) inp.focus();
        return;
      }
      stopAuthCountdownTimer();
      applySessionFromUser(res.user);
      const adm = await loadLazy('admin');
      state.adminTab = adm.getAllowedAdminTabs(res.user)[0]?.id || 'dashboard';
      await playLoginCelebration(res.user);
      await navigate('admin');
      showSwipeHint();
    } else if (f.id === 'adminLoginStep2Form') {
      const totpEl = document.getElementById('adminTotp');
      const res = await apiRequest('POST', '/api/v1/auth/admin/login/step2', {
        challenge_id: state.adminLogin.challengeId,
        totp_code: totpEl ? totpEl.value.trim() : '',
      });
      stopAuthCountdownTimer();
      state.adminLogin.step = 1;
      state.adminLogin.challengeId = '';
      state.adminLogin.devTotp = '';
      state.adminLogin.totp = '';
      state.adminLogin.mfaExpireLeft = 0;
      applySessionFromUser(res.user);
      const adm = await loadLazy('admin');
      state.adminTab = adm.getAllowedAdminTabs(res.user)[0]?.id || 'dashboard';
      await playLoginCelebration(res.user);
      await navigate('admin');
      showSwipeHint();
    } else if (f.id === 'adminLoginForm') {
      const totpEl = document.getElementById('adminTotp');
      const res = await apiRequest('POST', '/api/v1/auth/admin/login', {
        email: document.getElementById('adminEmail').value.trim(),
        password: document.getElementById('adminPassword').value,
        totp_code: totpEl ? totpEl.value.trim() : '',
      });
      applySessionFromUser(res.user);
      const adm = await loadLazy('admin');
      state.adminTab = adm.getAllowedAdminTabs(res.user)[0]?.id || 'dashboard';
      await playLoginCelebration(res.user);
      await navigate('admin');
      showSwipeHint();
    } else if (f.id === 'purchaseInitForm') {
      const res = await apiRequest('POST', '/api/v1/employee/purchase/initiate', {
        provider_id: document.getElementById('pProviderId').value,
        merchant_name: document.getElementById('pMerchant').value.trim(),
        merchandise_group: document.getElementById('pGroup').value,
        channel: document.getElementById('pChannel').value,
        amount_toman: Number(document.getElementById('pAmount').value),
        installment_count: Number(document.getElementById('pInst').value),
      }, { 'Idempotency-Key': `EMP-PUR-${Date.now()}` });
      closeModal(); state.empTab = 'transactions';
      toast(`رزرو ثبت شد — تیکت: ${res.adapter_trace.ticket_or_token}`);
      await loadEmployeeData();
    } else if (f.id === 'empNewTicketForm') {
      const res = await apiRequest('POST', '/api/v1/employee/tickets', {
        subject: document.getElementById('etSubj').value.trim(),
        category: document.getElementById('etCat').value,
        priority: document.getElementById('etPrio').value,
        message: document.getElementById('etMsg').value.trim(),
      });
      f.reset();
      toast(`تیکت ${res.ticket_id} ثبت شد.`);
      await loadEmployeeData();
    } else if (f.id === 'empTicketReplyForm') {
      await apiRequest('POST', `/api/v1/employee/tickets/${encodeURIComponent(document.getElementById('etrId').value)}/reply`, {
        body: document.getElementById('etrBody').value.trim(),
      });
      closeModal();
      toast('پاسخ شما ثبت شد.');
      await loadEmployeeData();
    } else if (f.id === 'addEventForm') {
      await apiRequest('POST', '/api/v1/admin/calendar/events', {
        jalali_month: Number(document.getElementById('evMonth').value),
        jalali_day: Number(document.getElementById('evDay').value),
        event_type: document.getElementById('evType').value,
        title: document.getElementById('evTitle').value.trim(),
      });
      toast('مناسبت ثبت شد.');
      await loadAdminTab('calendar_admin');
      await loadPublicData();
    } else if (f.id === 'addHadithForm') {
      await apiRequest('POST', '/api/v1/admin/calendar/hadiths', {
        text: document.getElementById('hdText').value.trim(),
        source: document.getElementById('hdSource').value.trim(),
      });
      toast('حدیث ثبت شد.');
      await loadAdminTab('calendar_admin');
      await loadPublicData();
    } else if (f.id === 'empDisputeForm') {
      const res = await apiRequest('POST', '/api/v1/employee/disputes', {
        provider_id: document.getElementById('disputeProvider').value,
        tx_id: document.getElementById('disputeTxId').value.trim() || undefined,
        reason: document.getElementById('disputeReason').value.trim(),
      });
      f.reset(); toast(`گزارش مغایرت ثبت شد (${res.reconciliation_id}).`);
    } else if (f.id === 'orgUnitForm') {
      const oid = document.getElementById('ouId').value.trim();
      const payload = {
        name: document.getElementById('ouName').value.trim(),
        code: document.getElementById('ouCode').value.trim().toUpperCase(),
        unit_type: document.getElementById('ouType').value,
        parent_id: document.getElementById('ouParent').value,
        manager_name: document.getElementById('ouMgr').value.trim(),
        sort_order: Number(document.getElementById('ouSort').value || 10),
        description: document.getElementById('ouDesc').value.trim(),
      };
      if (oid) {
        const res = await apiRequest('PUT', `/api/v1/admin/org-units/${encodeURIComponent(oid)}`, payload);
        toast(res.synced_employees > 0 ? `واحد ویرایش و ${toFa(res.synced_employees)} کارمند همگام‌سازی شدند.` : 'واحد سازمانی به‌روزرسانی شد.');
      } else {
        await apiRequest('POST', '/api/v1/admin/org-units', payload);
        toast('واحد سازمانی جدید ثبت شد.');
      }
      closeModal();
      await loadAdminTab('org_chart');
    } else if (f.id === 'addEmpForm') {
      await apiRequest('POST', '/api/v1/admin/employees', {
        full_name: document.getElementById('aeName').value.trim(),
        national_id: document.getElementById('aeNat').value.trim(),
        mobile: document.getElementById('aeMob').value.trim(),
        department: document.getElementById('aeDept').value.trim(),
        policy_id: document.getElementById('aePolicy').value,
        total_limit_toman: Number(document.getElementById('aeLimit').value),
      });
      closeModal(); toast('کارمند جدید ثبت شد.'); await loadAdminTab('employees');
    } else if (f.id === 'editEmpForm') {
      await apiRequest('PUT', `/api/v1/admin/employees/${encodeURIComponent(document.getElementById('eeId').value)}`, {
        full_name: document.getElementById('eeName').value.trim(),
        department: document.getElementById('eeDept').value.trim(),
        job_title: document.getElementById('eeTitle').value.trim(),
        valid_until: document.getElementById('eeValid').value.trim(),
        policy_id: document.getElementById('eePol').value,
        total_limit_toman: Number(document.getElementById('eeLimit').value),
      });
      closeModal(); toast('مشخصات کارمند به‌روزرسانی شد.'); await loadAdminTab('employees');
    } else if (f.id === 'allocForm') {
      const allocations = {};
      f.querySelectorAll('[data-alloc-pid]').forEach((i) => { allocations[i.dataset.allocPid] = Number(i.value); });
      await apiRequest('PUT', `/api/v1/admin/employees/${encodeURIComponent(document.getElementById('alEmpId').value)}/allocations`, { allocations });
      closeModal(); toast('سهمیه‌بندی ذخیره شد.'); await loadAdminTab('employees');
    } else if (f.id === 'newPolicyForm') {
      await apiRequest('POST', '/api/v1/admin/policies', {
        id: document.getElementById('npId').value.trim(),
        name: document.getElementById('npName').value.trim(),
        max_limit_toman: Number(document.getElementById('npLimit').value),
        duration_months: Number(document.getElementById('npDur').value),
        legal_model: document.getElementById('npLegal').value.trim(),
        settlement_mode: document.getElementById('npMode').value,
      });
      closeModal(); toast('سیاست جدید ایجاد شد.'); await loadAdminTab('policies');
    } else if (f.id === 'policyForm') {
      await apiRequest('PUT', `/api/v1/admin/policies/${encodeURIComponent(document.getElementById('pfId').value)}`, {
        max_limit_toman: Number(document.getElementById('pfLimit').value),
        duration_months: Number(document.getElementById('pfMonths').value),
        settlement_mode: document.getElementById('pfMode').value,
      });
      closeModal(); toast('سیاست به‌روزرسانی شد.'); await loadAdminTab('policies');
    } else if (f.id === 'addProvForm') {
      await apiRequest('POST', '/api/v1/admin/providers', {
        id: document.getElementById('apId').value.trim().toLowerCase(),
        code: document.getElementById('apCode').value.trim().toUpperCase(),
        name: document.getElementById('apName').value.trim(),
        base_url: document.getElementById('apUrl').value.trim(),
        fee_bps: Number(document.getElementById('apFee').value),
        auth_scheme: document.getElementById('apAuth').value.trim(),
      });
      closeModal(); toast('تامین‌کننده جدید افزوده شد.'); await loadAdminTab('providers_api');
    } else if (f.id === 'editProvForm') {
      const feePctVal = Number(document.getElementById('epFeePct').value);
      const cats = Array.from(document.querySelectorAll('.ep-cat-cb:checked')).map((el) => el.value);
      const tagsRaw = document.getElementById('epTags').value.trim();
      await apiRequest('PUT', `/api/v1/admin/providers/${encodeURIComponent(document.getElementById('epId').value)}`, {
        name: document.getElementById('epName').value.trim(),
        status: document.getElementById('epStatus').value,
        base_url: document.getElementById('epUrl').value.trim(),
        fee_bps: Math.max(0, Math.min(2500, Math.round((Number.isFinite(feePctVal) ? feePctVal : 0) * 100))),
        max_installments: Number(document.getElementById('epMaxInst').value || 12),
        color_hex: document.getElementById('epColor').value,
        card_subtitle: document.getElementById('epSub').value.trim(),
        card_description: document.getElementById('epDesc').value.trim(),
        card_tags: tagsRaw,
        card_categories: cats,
        auth_scheme: document.getElementById('epAuth').value.trim(),
        requires_delivery_confirm: document.getElementById('epDeliv').checked,
      });
      closeModal(); toast('تامین‌کننده و کارت نمایشی به‌روزرسانی شد.');
      await Promise.all([loadAdminTab('providers_api'), loadPublicData()]);
    } else if (f.id === 'newReconForm') {
      await apiRequest('POST', '/api/v1/admin/reconciliations', {
        provider_id: document.getElementById('nrProv').value,
        tx_id: document.getElementById('nrTx').value.trim(),
        rasa_amount_toman: Number(document.getElementById('nrRasa').value),
        provider_amount_toman: Number(document.getElementById('nrProvAmt').value),
        reason: document.getElementById('nrReason').value.trim(),
      });
      closeModal(); toast('مورد مغایرت ثبت شد.'); await loadAdminTab('reconciliation');
    } else if (f.id === 'newAppendixForm') {
      await apiRequest('POST', '/api/v1/admin/financial-appendix', {
        item_title: document.getElementById('naTitle').value.trim(),
        estimation_basis: document.getElementById('naBasis').value.trim(),
        owner_unit: document.getElementById('naOwner').value.trim(),
        estimated_amount_toman: Number(document.getElementById('naAmt').value),
      });
      closeModal(); toast('قلم مالی اضافه شد.'); await loadAdminTab('financial_appendix');
    } else if (f.id === 'appendixForm') {
      await apiRequest('PUT', `/api/v1/admin/financial-appendix/${document.getElementById('axId').value}`, {
        estimated_amount_toman: Number(document.getElementById('axAmount').value),
        status: document.getElementById('axStatus').value,
        notes: document.getElementById('axNotes').value.trim(),
      });
      closeModal(); toast('ردیف مالی به‌روزرسانی شد.'); await loadAdminTab('financial_appendix');
    } else if (f.id === 'smsSettingsForm') {
      await apiRequest('PUT', '/api/v1/admin/sms/settings', {
        active_provider: document.getElementById('smsProvider').value,
        mode: document.getElementById('smsMode').value,
        enabled: document.getElementById('smsEnabled').checked,
        kavenegar_api_key: document.getElementById('smsKvnKey').value.trim(),
        kavenegar_sender: document.getElementById('smsKvnSender').value.trim(),
        melipayamak_username: document.getElementById('smsMpyUser').value.trim(),
        melipayamak_password: document.getElementById('smsMpyPass').value.trim(),
        melipayamak_sender: document.getElementById('smsMpySender').value.trim(),
      });
      toast('تنظیمات درگاه پیامک ذخیره شد.'); await loadAdminTab('sms_notifications');
    } else if (f.id === 'smsTestForm') {
      const toks = document.getElementById('smsTestTokens').value.split(';').map((s) => s.trim()).filter(Boolean);
      state.smsTestResult = await apiRequest('POST', '/api/v1/admin/sms/test', {
        receptor: document.getElementById('smsTestPhone').value.trim(),
        event_key: document.getElementById('smsTestEvent').value,
        tokens: toks,
      });
      toast('آزمون پیامک اجرا شد.'); await loadAdminTab('sms_notifications');
    } else if (f.id === 'smsTplForm') {
      const tid = document.getElementById('stId').value;
      const payload = {
        event_key: document.getElementById('stKey').value.trim(),
        title: document.getElementById('stTitle').value.trim(),
        kavenegar_template: document.getElementById('stKvn').value.trim(),
        melipayamak_body_id: document.getElementById('stMpy').value.trim(),
        raw_text: document.getElementById('stRaw').value.trim(),
        use_pattern: document.getElementById('stPattern').checked,
        is_active: document.getElementById('stActive').checked,
      };
      if (tid) await apiRequest('PUT', `/api/v1/admin/sms/templates/${tid}`, payload);
      else await apiRequest('POST', '/api/v1/admin/sms/templates', payload);
      closeModal(); toast('الگوی پیامک ذخیره شد.'); await loadAdminTab('sms_notifications');
    } else if (f.id === 'reminderForm') {
      await apiRequest('POST', '/api/v1/admin/reminders', {
        title: document.getElementById('rmTitle').value.trim(),
        trigger_type: document.getElementById('rmType').value,
        offset_days: Number(document.getElementById('rmDays').value),
        channel_sms: document.getElementById('rmSms').checked,
        channel_email: document.getElementById('rmEmail').checked,
        channel_inapp: document.getElementById('rmInApp').checked,
      });
      closeModal(); toast('قاعده یادآور ثبت شد.'); await loadAdminTab('sms_notifications');
    } else if (f.id === 'notifBroadcastForm') {
      await apiRequest('POST', '/api/v1/admin/notifications/broadcast', {
        recipient_type: document.getElementById('nbType').value,
        recipient_id: document.getElementById('nbTarget').value.trim(),
        category: document.getElementById('nbCat').value.trim(),
        severity: document.getElementById('nbSev').value,
        title: document.getElementById('nbTitle').value.trim(),
        body: document.getElementById('nbBody').value.trim(),
      });
      toast('اعلان منتشر شد.'); await loadAdminTab('sms_notifications');
    } else if (f.id === 'emailSettingsForm') {
      await apiRequest('PUT', '/api/v1/admin/email/settings', {
        smtp_host: document.getElementById('emHost').value.trim(),
        smtp_port: Number(document.getElementById('emPort').value),
        username: document.getElementById('emUser').value.trim(),
        password: document.getElementById('emPass').value.trim(),
        from_name: document.getElementById('emFromName').value.trim(),
        from_email: document.getElementById('emFromEmail').value.trim(),
        mode: document.getElementById('emMode').value,
        use_tls: document.getElementById('emTls').checked,
        enabled: document.getElementById('emEnabled').checked,
      });
      toast('تنظیمات SMTP ذخیره شد.'); await loadAdminTab('email_marketing');
    } else if (f.id === 'emailTestForm') {
      const res = await apiRequest('POST', '/api/v1/admin/email/test', {
        to_email: document.getElementById('emTestTo').value.trim(),
        subject: document.getElementById('emTestSubj').value.trim(),
      });
      toast(`ایمیل آزمایشی ثبت شد (${res.message_id}).`); await loadAdminTab('email_marketing');
    } else if (f.id === 'emailTplForm') {
      const tid = document.getElementById('etId').value;
      const payload = {
        template_key: document.getElementById('etKey').value.trim(),
        name: document.getElementById('etName').value.trim(),
        subject: document.getElementById('etSubj').value.trim(),
        body_html: document.getElementById('etHtml').value,
      };
      if (tid) await apiRequest('PUT', `/api/v1/admin/email/templates/${tid}`, payload);
      else await apiRequest('POST', '/api/v1/admin/email/templates', payload);
      closeModal(); toast('قالب ایمیل ذخیره شد.'); await loadAdminTab('email_marketing');
    } else if (f.id === 'campaignForm') {
      await apiRequest('POST', '/api/v1/admin/email/campaigns', {
        name: document.getElementById('cpName').value.trim(),
        template_id: Number(document.getElementById('cpTpl').value),
        segment_type: document.getElementById('cpSeg').value,
        segment_value: document.getElementById('cpVal').value.trim(),
      });
      closeModal(); toast('کمپین ذخیره شد.'); await loadAdminTab('email_marketing');
    } else if (f.id === 'supportSettingsForm') {
      await apiRequest('PUT', '/api/v1/admin/support/settings', {
        responder_title: document.getElementById('ssTitle').value.trim(),
        working_hours: document.getElementById('ssHours').value.trim(),
        welcome_message: document.getElementById('ssWelcome').value.trim(),
        fallback_message: document.getElementById('ssFallback').value.trim(),
        enabled: document.getElementById('ssEnabled').checked,
      });
      toast('تنظیمات پشتیبانی ذخیره شد.'); await loadAdminTab('support_admin');
    } else if (f.id === 'faqForm') {
      const fid = document.getElementById('fqId').value;
      const payload = {
        category: document.getElementById('fqCat').value.trim(),
        keywords: document.getElementById('fqKeys').value.trim(),
        question: document.getElementById('fqQ').value.trim(),
        answer: document.getElementById('fqA').value.trim(),
        is_public: document.getElementById('fqPub').checked,
        is_active: document.getElementById('fqAct').checked,
      };
      if (fid) await apiRequest('PUT', `/api/v1/admin/support/faqs/${fid}`, payload);
      else await apiRequest('POST', '/api/v1/admin/support/faqs', payload);
      closeModal(); toast('پرسش متداول ذخیره شد.'); await loadAdminTab('support_admin');
    } else if (f.id === 'ticketReplyForm') {
      await apiRequest('POST', `/api/v1/admin/support/tickets/${encodeURIComponent(document.getElementById('trId').value)}/reply`, {
        status: document.getElementById('trStatus').value,
        body: document.getElementById('trBody').value.trim(),
      });
      closeModal(); toast('پاسخ ثبت شد.'); await loadAdminTab('support_admin');
    } else if (f.id === 'roleForm') {
      const isEdit = document.getElementById('rlIsEdit').value === '1';
      const perms = Array.from(f.querySelectorAll('input[name="rlPerm"]:checked')).map((c) => c.value);
      const rid = document.getElementById('rlId').value.trim();
      const payload = {
        id: rid,
        name: document.getElementById('rlName').value.trim(),
        description: document.getElementById('rlDesc').value.trim(),
        permissions: perms,
      };
      if (isEdit) await apiRequest('PUT', `/api/v1/admin/roles/${encodeURIComponent(rid)}`, payload);
      else await apiRequest('POST', '/api/v1/admin/roles', payload);
      closeModal(); toast('نقش و مجوزها ذخیره شد.'); await loadAdminTab('rbac_admin');
    } else if (f.id === 'adminUserForm') {
      const createdName = document.getElementById('auName').value.trim();
      const res = await apiRequest('POST', '/api/v1/admin/users', {
        full_name: createdName,
        email: document.getElementById('auEmail').value.trim(),
        role: document.getElementById('auRole').value,
        department: document.getElementById('auDept').value.trim(),
        password: document.getElementById('auPwd').value,
      });
      toast('کاربر مدیریتی با کلید دوعاملی اختصاصی ایجاد شد.');
      showTotpQrResult(createdName, res);
      await loadAdminTab('rbac_admin');
    }
  } catch (e) {
    if (e.code === 'OTP_RESEND_LIMITED') {
      state.empLogin.otpLockLeft = Number(e.payload?.retry_after_seconds || 300);
      state.empLogin.otpResendsRemaining = 0;
      state.empLogin.otpExpireLeft = 0;
      render();
      startAuthCountdownTimer();
    }
    toast(e.message || 'خطا در ثبت اطلاعات', 'error');
  }
});

window.addEventListener('resize', () => {
  if (state.portal === 'admin' && state.adminTab === 'reports' && state.reportData && lazy.reports) {
    lazy.reports.scalePreviewSheets();
  }
  if (state.portal === 'landing') {
    syncProviderCarouselOverflow();
  }
});

let rpInputTimer = null;
document.addEventListener('input', (ev) => {
  const el = ev.target;
  if (!(el instanceof HTMLInputElement) || !el.dataset.rpInput || !state.reportData || !lazy.reports) return;
  const key = el.dataset.rpInput;
  const val = el.value;
  const pos = el.selectionStart;
  const cfg = lazy.reports.ensureReportConfig(state);
  cfg[key] = val;
  if (rpInputTimer) clearTimeout(rpInputTimer);
  rpInputTimer = setTimeout(() => {
    render();
    const next = document.querySelector(`[data-rp-input="${key}"]`);
    if (next) {
      next.focus();
      try { if (typeof pos === 'number') next.setSelectionRange(pos, pos); } catch { /* ignore */ }
    }
  }, 160);
});

document.addEventListener('change', (ev) => {
  const el = ev.target;
  if (!(el instanceof HTMLElement) || !state.reportData || !lazy.reports) return;
  const cfg = lazy.reports.ensureReportConfig(state);
  if (el.dataset.rpSelect === 'sortCol') {
    cfg.sortCol = Number(el.value);
    render();
  } else if (el.dataset.rpToggle) {
    cfg[el.dataset.rpToggle] = Boolean(el.checked);
    render();
  } else if (el.dataset.rpCol !== undefined) {
    const colIdx = Number(el.dataset.rpCol);
    const totalCols = (state.reportData.columns || []).length;
    const set = new Set(Array.isArray(cfg.selectedCols) ? cfg.selectedCols : Array.from({ length: totalCols }, (_, i) => i));
    if (el.checked) set.add(colIdx);
    else if (set.size > 1) set.delete(colIdx);
    else {
      el.checked = true;
      toast('حداقل یک ستون باید در گزارش انتخاب شده باشد.', 'warning');
      return;
    }
    cfg.selectedCols = [...set].sort((a, b) => a - b);
    render();
  }
});

let empFallbackTimer = null;
let authCountdownTimer = null;

function _fmtMmSsFa(sec) {
  const s = Math.max(0, Math.floor(Number(sec || 0)));
  const mm = String(Math.floor(s / 60)).padStart(2, '0');
  const ss = String(s % 60).padStart(2, '0');
  return toFa(`${mm}:${ss}`);
}

function stopAuthCountdownTimer() {
  if (authCountdownTimer) {
    clearInterval(authCountdownTimer);
    authCountdownTimer = null;
  }
}

function startAuthCountdownTimer() {
  stopAuthCountdownTimer();
  authCountdownTimer = setInterval(() => {
    let keepRunning = false;

    if (state.portal === 'login-employee') {
      if ((state.empLogin.otpLockLeft || 0) > 0) {
        state.empLogin.otpLockLeft = Math.max(0, state.empLogin.otpLockLeft - 1);
        keepRunning = true;
        const lockEl = document.getElementById('empOtpLockTimer');
        if (lockEl) lockEl.textContent = _fmtMmSsFa(state.empLogin.otpLockLeft);
        if (state.empLogin.otpLockLeft <= 0) {
          state.empLogin.otpResendsRemaining = 3;
          render();
          return;
        }
      }
      if (state.empLogin.step === 2 && (state.empLogin.otpExpireLeft || 0) > 0) {
        state.empLogin.otpExpireLeft = Math.max(0, state.empLogin.otpExpireLeft - 1);
        keepRunning = true;
        const isForgot = state.empLogin.mode === 'forgot';
        const timerEl = document.getElementById(isForgot ? 'empForgotOtpTimer' : 'empOtpTimer');
        const wrapEl = document.getElementById(isForgot ? 'empForgotOtpTimerWrap' : 'empOtpTimerWrap');
        const resendBtn = document.getElementById(isForgot ? 'empForgotResendBtn' : 'empOtpResendBtn');
        if (state.empLogin.otpExpireLeft > 0) {
          if (timerEl) timerEl.textContent = `اعتبار کد: ${_fmtMmSsFa(state.empLogin.otpExpireLeft)}`;
        } else {
          if (timerEl) timerEl.textContent = 'کد منقضی شده است';
          if (wrapEl) wrapEl.classList.add('is-expired');
          if (resendBtn && (state.empLogin.otpResendsRemaining ?? 3) > 0 && (state.empLogin.otpLockLeft || 0) <= 0) {
            resendBtn.disabled = false;
          }
        }
      }
    } else if (state.portal === 'login-admin' && state.adminLogin.step === 2) {
      if ((state.adminLogin.mfaExpireLeft || 0) > 0) {
        state.adminLogin.mfaExpireLeft = Math.max(0, state.adminLogin.mfaExpireLeft - 1);
        keepRunning = true;
        const timerEl = document.getElementById('adminMfaTimer');
        const wrapEl = document.getElementById('adminMfaTimerWrap');
        const submitBtn = document.getElementById('adminMfaSubmitBtn');
        if (state.adminLogin.mfaExpireLeft > 0) {
          if (timerEl) timerEl.textContent = `مهلت ورود کد: ${_fmtMmSsFa(state.adminLogin.mfaExpireLeft)}`;
        } else {
          if (timerEl) timerEl.textContent = 'مهلت منقضی شده — به مرحله قبل بازگردید';
          if (wrapEl) wrapEl.classList.add('is-expired');
          if (submitBtn) submitBtn.disabled = true;
        }
      }
    }

    if (!keepRunning) {
      stopAuthCountdownTimer();
    }
  }, 1000);
}

function stopEmpFallbackTimer() {
  if (empFallbackTimer) {
    clearInterval(empFallbackTimer);
    empFallbackTimer = null;
  }
}

function startEmpFallbackTimer() {
  stopEmpFallbackTimer();
  empFallbackTimer = setInterval(() => {
    if (state.portal !== 'login-employee' || state.empLogin.step !== 2 || !state.empLogin.totpEnabled) {
      stopEmpFallbackTimer();
      return;
    }
    state.empLogin.fallbackLeft = Math.max(0, (state.empLogin.fallbackLeft || 0) - 1);
    const numEl = document.getElementById('empFallbackTimer');
    if (numEl) numEl.textContent = toFa(state.empLogin.fallbackLeft);
    if (state.empLogin.fallbackLeft <= 0) {
      stopEmpFallbackTimer();
      render();
    }
  }, 1000);
}

function openDeleteEmpModal(emp) {
  const hasDebt = (emp.debt_toman || 0) > 0 || (emp.used_toman || 0) > 0 || (emp.reserved_toman || 0) > 0;
  const hasHistory = (emp.tx_count || 0) > 0 || (emp.ledger_count || 0) > 0;
  const body = `
    <div class="stack-sm">
      <div class="text-sm">کارمند: <strong>${escapeHtml(emp.full_name)}</strong> (${escapeHtml(emp.department)})</div>
      ${hasDebt ? `
        <div class="rp-warn-banner" style="border-radius:10px;border:1px solid #fcd34d;">
          ${icon('alert', 'icon-sm')}
          <span>این کارمند دارای بدهی یا اعتبار درگیر است و تا تسویه کامل امکان حذف ندارد.</span>
        </div>
        <div class="grid-3 text-xs tnum" style="gap:8px;">
          <div class="card card-pad" style="padding:10px;"><div class="text-muted">بدهی</div><div class="fw-700">${formatExactToman(emp.debt_toman || 0)}</div></div>
          <div class="card card-pad" style="padding:10px;"><div class="text-muted">مصرف‌شده</div><div class="fw-700">${formatExactToman(emp.used_toman || 0)}</div></div>
          <div class="card card-pad" style="padding:10px;"><div class="text-muted">رزروشده</div><div class="fw-700">${formatExactToman(emp.reserved_toman || 0)}</div></div>
        </div>
      ` : hasHistory ? `
        <p class="text-xs text-muted" style="margin:0;line-height:1.8;">
          این کارمند بدهی فعالی ندارد اما دارای سابقه مالی در دفتر مرکزی غیرقابل‌حذف است (${toFa(emp.tx_count || 0)} تراکنش). با بایگانی، حساب فوراً خارج‌شده، همه نشست‌های فعال ابطال و از فهرست فعال حذف می‌شود.
        </p>
      ` : `
        <p class="text-xs text-muted" style="margin:0;line-height:1.8;">
          این کارمند هیچ بدهی یا سابقه مالی ندارد. می‌توانید حساب را <strong>بایگانی ایمن</strong> کنید یا به‌طور <strong>کامل از دیتابیس حذف</strong> نمایید.
        </p>
      `}
    </div>
  `;
  const foot = hasDebt
    ? `<button type="button" class="btn btn-outline" data-action="close-modal">متوجه شدم</button>`
    : hasHistory
      ? `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="button" class="btn btn-danger" data-action="confirm-del-emp" data-id="${escapeHtml(emp.id)}" data-mode="archive">${icon('trash', 'icon-sm')} بایگانی و حذف از فهرست</button>`
      : `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="button" class="btn btn-soft-warn" data-action="confirm-del-emp" data-id="${escapeHtml(emp.id)}" data-mode="archive">بایگانی ایمن</button><button type="button" class="btn btn-danger" data-action="confirm-del-emp" data-id="${escapeHtml(emp.id)}" data-mode="hard">${icon('trash', 'icon-sm')} حذف کامل</button>`;
  openModal(`حذف کارمند — ${emp.full_name}`, body, foot);
}

function openTotpSetupModal({ kind, id, name, enabled }) {
  const body = `
    <div class="stack-sm">
      <div class="row-between">
        <span class="text-sm">کاربر: <strong>${escapeHtml(name)}</strong></span>
        <span class="badge ${enabled ? 'badge-success' : 'badge-neutral'}">${enabled ? 'Google Authenticator فعال' : 'غیرفعال'}</span>
      </div>
      <p class="text-xs text-muted" style="margin:0;line-height:1.8;">
        با فعال‌سازی، کلید اختصاصی تصادفی با رمزنگاری <code>Encrypt-then-MAC</code> در سرور ذخیره شده و کد QR به‌صورت محلی (بدون ارسال کلید به سرویس خارجی) تولید می‌شود.
        ${kind === 'employee' ? 'پس از فعال‌سازی، کارمند بعد از کد پیامکی باید کد گوگل را هم وارد کند و در صورت عدم دریافت پیامک بعد از ۶۰ ثانیه می‌تواند مستقیم با کد گوگل وارد شود.' : ''}
      </p>
    </div>
  `;
  const foot = `
    <button type="button" class="btn btn-outline" data-action="close-modal">بستن</button>
    ${enabled ? `
      <button type="button" class="btn btn-soft-danger" data-action="totp-manage-action" data-kind="${kind}" data-id="${escapeHtml(id)}" data-name="${escapeHtml(name)}" data-op="disable">غیرفعال‌سازی</button>
      <button type="button" class="btn btn-primary" data-action="totp-manage-action" data-kind="${kind}" data-id="${escapeHtml(id)}" data-name="${escapeHtml(name)}" data-op="reset">بازتولید کلید و QR</button>
    ` : `
      <button type="button" class="btn btn-success" data-action="totp-manage-action" data-kind="${kind}" data-id="${escapeHtml(id)}" data-name="${escapeHtml(name)}" data-op="enable">${icon('shield', 'icon-sm')} فعال‌سازی و نمایش QR</button>
    `}
  `;
  openModal('تنظیمات Google Authenticator', body, foot);
}

function showTotpQrResult(name, res) {
  const body = `
    <div class="stack-sm" style="align-items:center;text-align:center;">
      <div class="text-sm fw-700">اسکن با Google Authenticator — ${escapeHtml(name)}</div>
      <div class="totp-qr-frame">${res.qr_svg || ''}</div>
      <div class="text-xs text-muted">کلید دستی (Base32):</div>
      <div class="row" style="gap:6px;justify-content:center;">
        <code class="code-mono totp-secret-pill">${escapeHtml(res.secret_b32 || '')}</code>
        <button type="button" class="btn btn-sm btn-outline" data-action="copy-text" data-label="کلید Base32" data-value="${escapeHtml(res.secret_b32 || '')}">${icon('copy', 'icon-sm')}</button>
      </div>
      ${res.dev_current_code ? `<div class="text-xs text-primary tnum">کد فعلی (تست): <strong class="id-ltr">${escapeHtml(toFa(res.dev_current_code))}</strong></div>` : ''}
      <div class="text-xs text-danger">این کلید فقط همین یک بار نمایش داده می‌شود و در سرور به‌صورت رمزنگاری‌شده نگهداری می‌شود.</div>
    </div>
  `;
  openModal('اتصال Google Authenticator', body, `<button type="button" class="btn btn-primary" data-action="close-modal">ذخیره و بستن</button>`);
}

function playLoginCelebration(user, forceModel = null) {
  return new Promise((resolve) => {
    const existing = document.getElementById('loginSplashOverlay');
    if (existing) existing.remove();

    const model = forceModel || (state.publicData?.login_animation_model === 'flip' ? 'flip' : 'glass');
    const isEmp = user?.principal_type === 'employee';
    const rawNum = isEmp && user?.rasa_id
      ? String(user.rasa_id)
      : `6219-8610-0000-${String((user?.id || '0000').replace(/\D/g, '').padStart(4, '0')).slice(-4)}`;
    const segs = rawNum.split('-');
    const fullName = String(user?.full_name || 'کاربر سامانه');
    const subRole = isEmp ? (user?.department || 'خدمات رفاهی کارکنان') : (user?.department || 'مدیریت سامانه سازمان');

    const overlay = document.createElement('div');
    overlay.id = 'loginSplashOverlay';
    overlay.className = `lc-overlay lc-mode-${model}`;

    if (model === 'flip') {
      overlay.innerHTML = `
        <div class="lc-wrap">
          <div class="lc-orb"></div>
          <div class="lc-flip-scene">
            <div class="lc-flipper">
              <div class="lc-face lc-back">
                <svg width="66" height="66" viewBox="0 0 64 64" aria-hidden="true">
                  <circle class="lc-ring" cx="32" cy="32" r="26" fill="rgba(16,185,129,0.14)" stroke="#34d399" stroke-width="3" />
                  <path class="lc-tick" d="M20 33l8 8 16-17" fill="none" stroke="#6ee7b7" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
                <div class="lc-back-txt">هویت تایید شد</div>
              </div>
              <div class="lc-face lc-front">
                <div class="row-between">
                  <span class="lc-front-brand">${icon('shield', 'icon-sm')} <span>اعتبار رفاهی سازمان</span></span>
                  <span class="lc-front-badge">فعال</span>
                </div>
                <div class="lc-front-num mono" dir="ltr">
                  ${segs.map((sg, i) => `<span class="lc-seg lc-seg-${i + 1}">${escapeHtml(sg)}</span>`).join('')}
                </div>
                <div class="row-between" style="align-items:flex-end;">
                  <div>
                    <div class="lc-lbl">${isEmp ? 'دارنده کارت' : 'کاربر مجاز'}</div>
                    <div class="lc-name">${escapeHtml(fullName)}</div>
                  </div>
                  <div class="lc-dept">${escapeHtml(subRole)}</div>
                </div>
              </div>
            </div>
          </div>
          <button type="button" class="splash-skip-btn" id="splashSkipBtn">ادامه به داشبورد</button>
        </div>
      `;
    } else {
      overlay.innerHTML = `
        <div class="lc-wrap">
          <div class="lc-glass-pill">
            <svg class="lc-glass-check" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 13l4 4L19 7"/></svg>
            <span>ورود تایید شد</span>
          </div>
          <div class="lc-glass-card">
            <div class="lc-glass-sheen"></div>
            <div class="row-between">
              <div class="row" style="gap:8px;">
                <span class="lc-glass-mark">ر</span>
                <span style="font-size:12.5px;font-weight:800;">کارت اعتبار سازمان</span>
              </div>
              <span class="splash-card-chip" style="width:32px;height:22px;"></span>
            </div>
            <div class="lc-glass-num mono" dir="ltr">${escapeHtml(segs.join('  '))}</div>
            <div class="row-between" style="align-items:flex-end;">
              <div>
                <div class="lc-glass-lbl">${isEmp ? 'دارنده کارت' : 'کاربر مجاز'}</div>
                <div class="lc-glass-name">${escapeHtml(fullName)}</div>
              </div>
              <span class="lc-glass-status">فعال</span>
            </div>
          </div>
          <button type="button" class="splash-skip-btn lc-skip-soft" id="splashSkipBtn">ادامه به داشبورد</button>
        </div>
      `;
    }
    document.body.appendChild(overlay);

    let done = false;
    const timers = [];
    const finish = () => {
      if (done) return;
      done = true;
      timers.forEach(clearTimeout);
      overlay.classList.add('is-leaving');
      setTimeout(() => {
        overlay.remove();
        resolve();
      }, 420);
    };

    const skipBtn = document.getElementById('splashSkipBtn');
    if (skipBtn) skipBtn.addEventListener('click', finish);
    overlay.addEventListener('click', (e) => { if (e.target === overlay) finish(); });

    if (model === 'flip') {
      timers.push(setTimeout(() => overlay.classList.add('is-in'), 60));
      timers.push(setTimeout(() => overlay.classList.add('is-flipped'), 920));
      timers.push(setTimeout(finish, 2850));
    } else {
      timers.push(setTimeout(() => overlay.classList.add('is-run'), 60));
      timers.push(setTimeout(() => overlay.classList.add('is-show'), 320));
      timers.push(setTimeout(finish, 2350));
    }
  });
}

function applySessionFromUser(user) {
  state.user = user;
  setCsrfToken(user?.csrf_token || '');
  const rem = Number(user?.session_remaining_seconds);
  const mins = Number(user?.session_timeout_minutes || 10);
  state.sessionTimeoutMin = Number.isFinite(mins) && mins >= 1 ? mins : 10;
  state.sessionExpiresAtMs = Number.isFinite(rem) && rem > 0
    ? Date.now() + rem * 1000
    : Date.now() + state.sessionTimeoutMin * 60 * 1000;
}

function clearSessionState() {
  state.user = null;
  state.sessionExpiresAtMs = null;
  state.empData = null;
  state.notifications = [];
  state.notifUnread = 0;
  setCsrfToken('');
}

let sessionExpiryHandling = false;

function startSessionTicker() {
  setInterval(async () => {
    if (!state.user || !state.sessionExpiresAtMs) return;
    const remSec = Math.max(0, Math.floor((state.sessionExpiresAtMs - Date.now()) / 1000));
    const totalSec = Math.max(60, Number(state.sessionTimeoutMin || 10) * 60);
    const pct = Math.max(0, Math.min(100, Math.round((remSec / totalSec) * 100)));
    const formatted = formatSessionCountdown(remSec);
    document.querySelectorAll('.js-session-timer').forEach((box) => {
      box.classList.toggle('is-warn', remSec > 60 && remSec <= 120);
      box.classList.toggle('is-danger', remSec <= 60);
      const tEl = box.querySelector('.js-st-time');
      if (tEl) tEl.textContent = formatted;
      const bEl = box.querySelector('.js-st-bar');
      if (bEl) bEl.style.transform = `scaleX(${(pct / 100).toFixed(4)})`;
    });
    if (remSec <= 0 && !sessionExpiryHandling) {
      sessionExpiryHandling = true;
      const wasAdmin = state.user.principal_type === 'admin';
      try { await apiRequest('POST', '/api/v1/auth/logout'); } catch { /* ignore */ }
      clearSessionState();
      toast('مهلت نشست شما به پایان رسید. لطفاً مجدداً وارد شوید.', 'warning');
      await navigate(wasAdmin ? 'login-admin' : 'login-employee');
      sessionExpiryHandling = false;
    }
  }, 1000);
}

const HERO_STAGES = {
  1: { chip: 'گام ۱ · انتخاب پذیرنده و سبد خرید', pill: 'انتخاب پذیرنده', pct: '0%' },
  2: { chip: 'گام ۲ · رزرو اعتبار (۴,۵۰۰,۰۰۰ تومان)', pill: 'رزرو موقت', pct: '33.33%' },
  3: { chip: 'گام ۳ · تایید خرید و ثبت دفتر مرکزی', pill: 'تاییدشده', pct: '66.66%' },
  4: { chip: 'گام ۴ · تحویل کالا و صدور فاکتور', pill: 'تحویل‌شده', pct: '100%' },
};
let heroStageIdx = 1;
let heroStagePaused = false;

function applyHeroScenarioStage(idx) {
  const stage = document.getElementById('heroScenarioStage');
  if (!stage) return;
  const meta = HERO_STAGES[idx] || HERO_STAGES[1];
  stage.dataset.stage = String(idx);
  const chipTxt = document.getElementById('heroScenarioText');
  if (chipTxt) chipTxt.textContent = meta.chip;
  const pill = document.getElementById('heroCardPill');
  if (pill) pill.textContent = meta.pill;
  const amtEl = document.getElementById('heroScenarioAmount');
  if (amtEl) amtEl.textContent = idx === 4 ? 'ثبت‌شده در کارتابل' : '۴,۵۰۰,۰۰۰ تومان';
  const beam = document.getElementById('heroFlowBeam');
  if (beam) beam.style.transform = `scaleX(${parseFloat(meta.pct) / 100})`;
  stage.querySelectorAll('.hf-step').forEach((el) => {
    const s = Number(el.dataset.stage || 0);
    el.classList.toggle('is-active', s === idx);
    el.classList.toggle('is-done', s < idx);
    const dot = el.querySelector('.hf-dot');
    if (dot) dot.textContent = s < idx ? '✓' : toFa(s);
  });
}

function startHeroScenarioLoop() {
  document.addEventListener('pointerover', (e) => {
    if (e.target.closest && e.target.closest('#heroScenarioStage')) heroStagePaused = true;
  });
  document.addEventListener('pointerout', (e) => {
    if (e.target.closest && e.target.closest('#heroScenarioStage')) heroStagePaused = false;
  });
  setInterval(() => {
    if (state.portal !== 'landing' || heroStagePaused || document.hidden) return;
    if (!document.getElementById('heroScenarioStage')) return;
    heroStageIdx = heroStageIdx >= 4 ? 1 : heroStageIdx + 1;
    applyHeroScenarioStage(heroStageIdx);
  }, 2400);
}

function syncProviderCarouselOverflow() {
  const wrap = document.getElementById('provCarouselWrap');
  const track = document.getElementById('provCarouselTrack');
  if (!wrap || !track) return;
  wrap.classList.toggle('has-overflow', track.scrollWidth > track.clientWidth + 4);
}

let lpRevealObserver = null;
function bindLandingInteractions() {
  // 1. 3D pointer tilt on interactive hero card shell
  const shell = document.getElementById('heroScenarioStage');
  if (shell && !shell.dataset.tiltBound) {
    shell.dataset.tiltBound = '1';
    shell.addEventListener('pointermove', (e) => {
      if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
      const r = shell.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width;
      const y = (e.clientY - r.top) / r.height;
      shell.style.setProperty('--mx', `${(x * 100).toFixed(1)}%`);
      shell.style.setProperty('--my', `${(y * 100).toFixed(1)}%`);
      shell.style.transform = `rotateY(${((x - 0.5) * 8).toFixed(2)}deg) rotateX(${((0.5 - y) * 6).toFixed(2)}deg)`;
    });
    shell.addEventListener('pointerleave', () => { shell.style.transform = ''; });
  }

  // 2. Real DB-connected Credit & Installment Simulator
  const slider = document.getElementById('lpSimSlider');
  if (slider && !slider.dataset.simBound) {
    slider.dataset.simBound = '1';
    let curFeeBps = Number(document.querySelector('#lpSimProvRow .lp-sel-pill.active')?.dataset.feeBps || 150);
    let curMonths = 6;
    const ceiling = 100000000;
    const updateSim = () => {
      const amt = Number(slider.value || 25000000);
      const fee = Math.round(amt * (curFeeBps / 10000));
      const total = amt + fee;
      const monthly = Math.round(total / curMonths);
      const pct = Math.min(100, Math.round((amt / ceiling) * 100));
      const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
      setTxt('lpSimAmountLabel', formatExactToman(amt));
      setTxt('lpSimMonthsLabel', `${toFa(curMonths)} ماهه`);
      setTxt('lpSimProvFee', `کارمزد کل ${toFa((curFeeBps / 100).toFixed(2).replace(/\.?0+$/, ''))}٪`);
      setTxt('lpSimMonthlyOut', toFa(monthly.toLocaleString('en-US')));
      setTxt('lpSimTotalOut', formatExactToman(total));
      setTxt('lpSimFeeOut', formatExactToman(fee));
      setTxt('lpSimRemainOut', formatExactToman(Math.max(0, ceiling - amt)));
      setTxt('lpSimPctText', `${toFa(pct)}٪`);
      const fill = document.getElementById('lpSimBarFill');
      if (fill) fill.style.transform = `scaleX(${(pct / 100).toFixed(3)})`;
    };
    slider.addEventListener('input', updateSim);
    document.querySelectorAll('.lp-preset-btn').forEach((b) => {
      b.addEventListener('click', () => { slider.value = b.dataset.lpAmt; updateSim(); });
    });
    document.querySelectorAll('#lpSimProvRow .lp-sel-pill').forEach((b) => {
      b.addEventListener('click', () => {
        document.querySelectorAll('#lpSimProvRow .lp-sel-pill').forEach((x) => x.classList.remove('active'));
        b.classList.add('active');
        curFeeBps = Number(b.dataset.feeBps || 100);
        const maxM = Number(b.dataset.max || 12);
        if (curMonths > maxM) curMonths = maxM;
        updateSim();
      });
    });
    document.querySelectorAll('#lpSimMonthsRow .lp-sel-pill').forEach((b) => {
      b.addEventListener('click', () => {
        document.querySelectorAll('#lpSimMonthsRow .lp-sel-pill').forEach((x) => x.classList.remove('active'));
        b.classList.add('active');
        curMonths = Number(b.dataset.lpM || 6);
        updateSim();
      });
    });
    updateSim();
  }

  // 3. Provider category filter
  const provFilter = document.getElementById('lpProvFilterRow');
  if (provFilter && !provFilter.dataset.bound) {
    provFilter.dataset.bound = '1';
    provFilter.querySelectorAll('.lp-sel-pill').forEach((b) => {
      b.addEventListener('click', () => {
        provFilter.querySelectorAll('.lp-sel-pill').forEach((x) => x.classList.remove('active'));
        b.classList.add('active');
        const cat = b.dataset.lpCat;
        document.querySelectorAll('.lp-prov-card').forEach((c) => {
          c.classList.toggle('is-filtered-out', cat !== 'all' && !(c.dataset.lpCats || '').includes(cat));
        });
        syncProviderCarouselOverflow();
      });
    });
  }

  // 4. Searchable + Category-filtered FAQ
  const faqSearch = document.getElementById('lpFaqSearch');
  const faqCats = document.getElementById('lpFaqCatRow');
  if (faqSearch && !faqSearch.dataset.bound) {
    faqSearch.dataset.bound = '1';
    let activeCat = 'all';
    const applyFaq = () => {
      const q = faqSearch.value.trim().toLowerCase();
      document.querySelectorAll('#lpFaqGrid .lp-faq-card').forEach((c) => {
        const okCat = activeCat === 'all' || c.dataset.lpFcat === activeCat;
        const okQ = !q || c.textContent.toLowerCase().includes(q);
        c.classList.toggle('is-filtered-out', !(okCat && okQ));
      });
    };
    faqSearch.addEventListener('input', applyFaq);
    if (faqCats) {
      faqCats.querySelectorAll('.lp-sel-pill').forEach((b) => {
        b.addEventListener('click', () => {
          faqCats.querySelectorAll('.lp-sel-pill').forEach((x) => x.classList.remove('active'));
          b.classList.add('active');
          activeCat = b.dataset.lpFcat || 'all';
          applyFaq();
        });
      });
    }
  }

  // 5. Smooth scroll-reveal observer
  const items = document.querySelectorAll('.lp-reveal');
  if (items.length) {
    if (!('IntersectionObserver' in window) || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      items.forEach((el) => el.classList.add('is-in'));
    } else {
      if (lpRevealObserver) lpRevealObserver.disconnect();
      lpRevealObserver = new IntersectionObserver((entries) => {
        entries.forEach((e) => {
          if (e.isIntersecting) { e.target.classList.add('is-in'); lpRevealObserver.unobserve(e.target); }
        });
      }, { threshold: 0.08 });
      items.forEach((el) => lpRevealObserver.observe(el));
    }
  }
}

let swipeHintTimer = null;

function syncStickyMobileMenuBtn() {
  const btn = document.querySelector('.page-header .mobile-menu-btn');
  if (!btn) return;
  const shouldPin = window.innerWidth <= 900 && (window.scrollY || 0) > 64;
  btn.classList.toggle('is-pinned', shouldPin);
  const ph = btn.closest('.page-header');
  if (ph) ph.classList.toggle('has-pinned-menu', shouldPin);
}

function dismissSwipeHint() {
  if (swipeHintTimer) {
    clearTimeout(swipeHintTimer);
    swipeHintTimer = null;
  }
  const el = document.getElementById('swipeHintToast');
  if (!el) return;
  el.classList.add('is-hiding');
  setTimeout(() => el.remove(), 340);
}

function showSwipeHint() {
  const isTouchOrNarrow = window.innerWidth <= 900 || (navigator.maxTouchPoints || 0) > 0;
  if (!isTouchOrNarrow) return;
  const existing = document.getElementById('swipeHintToast');
  if (existing) existing.remove();
  if (swipeHintTimer) clearTimeout(swipeHintTimer);

  const el = document.createElement('div');
  el.id = 'swipeHintToast';
  el.className = 'swipe-hint-toast';
  el.setAttribute('role', 'status');
  el.innerHTML = `
    <span class="swipe-hint-arrows" aria-hidden="true">
      <span class="sh-arr sh-a1">‹</span>
      <span class="sh-arr sh-a2">‹</span>
      <span class="sh-arr sh-a3">‹</span>
    </span>
    <span class="swipe-hint-text">با کشیدن انگشت از راست به چپ، منو باز و بسته می‌شود</span>
  `;
  el.addEventListener('click', dismissSwipeHint);
  document.body.appendChild(el);
  swipeHintTimer = setTimeout(dismissSwipeHint, 3000);
}

function closeRowDetailSheet() {
  const el = document.getElementById('rowDetailSheet');
  if (el) el.remove();
}

function openEmpDetailSheet(e) {
  closeRowDetailSheet();
  const hoverPill = document.getElementById('rowHoverNotif');
  if (hoverPill) hoverPill.classList.remove('show');
  const perms = new Set(state.user?.permissions || []);
  const el = document.createElement('div');
  el.id = 'rowDetailSheet';
  el.className = 'row-detail-sheet';
  el.innerHTML = `
    <div class="rds-head">
      <div>
        <div class="rds-title">${escapeHtml(e.full_name)}</div>
        <div class="rds-sub">${escapeHtml(e.department)} · ${escapeHtml(e.policy_name)}</div>
      </div>
      <button type="button" class="rds-close" data-action="close-row-detail" aria-label="بستن">✕</button>
    </div>
    <div class="rds-grid tnum">
      <div class="rds-kv"><span>کد ملی (ماسک)</span><bdi dir="ltr" class="id-ltr">${escapeHtml(toFa(e.national_id_masked))}</bdi></div>
      <div class="rds-kv"><span>موبایل (ماسک)</span><bdi dir="ltr" class="id-ltr">${escapeHtml(toFa(e.mobile_masked))}</bdi></div>
      <div class="rds-kv"><span>شناسه ۱۶ رقمی سازمان</span><bdi dir="ltr" class="id-ltr">${escapeHtml(toFa(e.rasa_id))}</bdi></div>
      <div class="rds-kv"><span>سقف مصوب</span><span>${formatExactToman(e.total_limit_toman)}</span></div>
      <div class="rds-kv"><span>مانده قابل استفاده</span><span class="rds-val-ok">${formatExactToman(e.available_toman)}</span></div>
      <div class="rds-kv"><span>مصرف / رزرو</span><span>${formatExactToman(e.used_toman || 0)} / ${formatExactToman(e.reserved_toman || 0)}</span></div>
      <div class="rds-kv"><span>بدهی فعلی</span><span>${formatExactToman(e.debt_toman || 0)}</span></div>
      <div class="rds-kv"><span>Google Auth</span><span>${e.totp_enabled ? 'فعال' : 'غیرفعال'}</span></div>
    </div>
    <div class="rds-actions">
      ${e.status === 'pending' && perms.has('employees:approve') ? `<button type="button" class="btn btn-sm btn-success" data-action="emp-lifecycle" data-op="approve" data-id="${escapeHtml(e.id)}">تایید عضویت</button>` : ''}
      ${perms.has('employees:allocate') && e.status !== 'exited' ? `<button type="button" class="btn btn-sm btn-primary" data-action="open-alloc-modal" data-id="${escapeHtml(e.id)}">سهمیه‌بندی</button>` : ''}
      ${perms.has('employees:edit') ? `<button type="button" class="btn btn-sm btn-outline rds-btn-ghost" data-action="open-emp-totp-modal" data-id="${escapeHtml(e.id)}">${e.totp_enabled ? 'گوگل فعال' : 'دوعاملی'}</button>` : ''}
      ${perms.has('employees:edit') ? `<button type="button" class="btn btn-sm btn-outline rds-btn-ghost" data-action="open-edit-emp-modal" data-id="${escapeHtml(e.id)}">ویرایش</button>` : ''}
      ${e.status === 'active' && perms.has('employees:suspend') ? `<button type="button" class="btn btn-sm btn-soft-warn" data-action="emp-lifecycle" data-op="suspend" data-id="${escapeHtml(e.id)}">تعلیق</button>` : ''}
      ${e.status === 'suspended' && perms.has('employees:reactivate') ? `<button type="button" class="btn btn-sm btn-success" data-action="emp-lifecycle" data-op="reactivate" data-id="${escapeHtml(e.id)}">فعال‌سازی</button>` : ''}
      ${(e.status === 'active' || e.status === 'suspended') && perms.has('employees:exit') ? `<button type="button" class="btn btn-sm btn-soft-danger" data-action="emp-lifecycle" data-op="exit" data-id="${escapeHtml(e.id)}">خروج</button>` : ''}
      ${perms.has('employees:delete') ? `<button type="button" class="btn btn-sm btn-danger" data-action="del-emp" data-id="${escapeHtml(e.id)}">حذف</button>` : ''}
    </div>
  `;
  document.body.appendChild(el);
  // Auto-close sheet when any action button inside it triggers
  el.querySelectorAll('.rds-actions button').forEach((b) => {
    b.addEventListener('click', () => setTimeout(closeRowDetailSheet, 80));
  });
}

function initRowHoverNotif() {
  let hoverEl = null;
  document.addEventListener('pointerenter', (ev) => {
    if (window.innerWidth <= 900 || document.getElementById('rowDetailSheet') || !ev.target || !ev.target.closest) return;
    const tr = ev.target.closest('tr[data-row-emp]');
    if (!tr) return;
    const emp = state.adminEmployees.find((x) => x.id === tr.dataset.rowEmp);
    if (!emp) return;
    if (!hoverEl) {
      hoverEl = document.createElement('div');
      hoverEl.id = 'rowHoverNotif';
      hoverEl.className = 'row-hover-notif';
      document.body.appendChild(hoverEl);
    }
    hoverEl.innerHTML = `
      <strong class="rhn-name">${escapeHtml(emp.full_name)}</strong>
      <span> · ${escapeHtml(emp.department)} · ${escapeHtml(emp.policy_name)}</span>
      <span class="rhn-meta"> · ملی: <bdi dir="ltr" class="id-ltr">${escapeHtml(toFa(emp.national_id_masked))}</bdi> · مصرف: ${formatExactToman(emp.used_toman || 0)} · رزرو: ${formatExactToman(emp.reserved_toman || 0)}</span>
    `;
    hoverEl.classList.add('show');
  }, true);

  document.addEventListener('pointerleave', (ev) => {
    if (!hoverEl || !ev.target || !ev.target.closest) return;
    const tr = ev.target.closest('tr[data-row-emp]');
    if (tr) hoverEl.classList.remove('show');
  }, true);

  document.addEventListener('pointerdown', (ev) => {
    const sheet = document.getElementById('rowDetailSheet');
    if (!sheet || !ev.target) return;
    if (sheet.contains(ev.target)) return;
    if (ev.target.closest && ev.target.closest('[data-action="emp-detail-sheet"], .emp-mobile-row')) return;
    closeRowDetailSheet();
  });

  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && document.getElementById('rowDetailSheet')) {
      closeRowDetailSheet();
    }
  });
}

function initDrawerSwipeGesture() {
  let startX = 0;
  let startY = 0;
  let tracking = false;
  let startedInteractive = false;

  document.addEventListener('touchstart', (ev) => {
    if (ev.touches.length !== 1) return;
    const inWs = state.portal === 'admin' || state.portal === 'employee' || state.portal === 'sandbox';
    if (!inWs || window.innerWidth > 1024) return;
    const target = ev.target;
    startedInteractive = Boolean(target && target.closest && target.closest('input, textarea, select, .table-wrap, .org-canvas, .prov-carousel-track, .rp-stage'));
    startX = ev.touches[0].clientX;
    startY = ev.touches[0].clientY;
    tracking = true;
  }, { passive: true });

  document.addEventListener('touchend', (ev) => {
    if (!tracking || startedInteractive || !ev.changedTouches.length) {
      tracking = false;
      return;
    }
    tracking = false;
    const endX = ev.changedTouches[0].clientX;
    const endY = ev.changedTouches[0].clientY;
    const dx = endX - startX;
    const dy = endY - startY;
    if (Math.abs(dx) < 58 || Math.abs(dx) < Math.abs(dy) * 1.35) return;

    // Swipe right -> left opens RTL drawer; swipe left -> right closes it
    if (dx < 0 && !state.sidebarOpen) {
      toggleMobileSidebarDom(true);
      dismissSwipeHint();
    } else if (dx > 0 && state.sidebarOpen) {
      toggleMobileSidebarDom(false);
      dismissSwipeHint();
    }
  }, { passive: true });
}

function startLiveClock() {
  setInterval(() => {
    const el = document.getElementById('liveTehranClock');
    if (!el) return;
    try {
      const nowStr = new Intl.DateTimeFormat('en-GB', {
        timeZone: 'Asia/Tehran',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
      }).format(new Date());
      el.textContent = toFa(nowStr);
    } catch { /* ignore */ }
  }, 1000);
}

async function boot() {
  startLiveClock();
  startSessionTicker();
  startHeroScenarioLoop();
  initDrawerSwipeGesture();
  initRowHoverNotif();
  render();
  await loadPublicData();
  try {
    const me = await apiRequest('GET', '/api/v1/auth/me');
    if (me?.user) {
      applySessionFromUser(me.user);
      await refreshNotifications();
    }
  } catch {
    clearSessionState();
  }
  render();
  if (state.portal === 'admin' || state.portal === 'employee') {
    showSwipeHint();
  }
}

boot();
