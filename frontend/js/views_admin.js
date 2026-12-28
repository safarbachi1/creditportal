// Organization Admin Console views (9 RBAC-scoped modules).

import { icon } from './icons.js';
import { getGuideConfig } from './guide.js';
import { formatSessionCountdown, renderSessionTimerBox } from './widgets.js';
import {
  badge,
  EMP_STATUS_MAP,
  escapeHtml,
  formatDateTimeFa,
  formatExactToman,
  formatToman,
  LEDGER_ACTION_MAP,
  MISMATCH_LABELS,
  RECON_STATUS_MAP,
  ROLE_LABELS,
  toFa,
} from './utils.js';
import {
  renderCalendarAdmin,
  renderEmailMarketing,
  renderOrgChartAdmin,
  renderRbacAdmin,
  renderReportsCenter,
  renderSmsNotifications,
  renderSupportAdmin,
} from './views_admin_ext.js';

const ADMIN_TABS = [
  { id: 'dashboard', label: 'داشبورد', icon: 'dashboard', perm: 'dashboard:read' },
  { id: 'org_chart', label: 'چارت سازمانی', icon: 'building', perm: 'org_chart:read' },
  { id: 'employees', label: 'کارکنان و عضویت', icon: 'users', perm: 'employees:read' },
  { id: 'policies', label: 'سیاست‌های اعتبار', icon: 'sliders', perm: 'policies:read' },
  { id: 'ledger', label: 'دفتر مرکزی اعتبار', icon: 'book', perm: 'ledger:read' },
  { id: 'providers_api', label: 'تامین‌کنندگان', icon: 'plug', perm: 'providers:read' },
  { id: 'reconciliation', label: 'تطبیق مالی و مغایرت‌ها', icon: 'compare', perm: 'reconciliation:read' },
  { id: 'payroll', label: 'کسر از حقوق و تسویه', icon: 'calendar', perm: 'payroll:read' },
  { id: 'financial_appendix', label: 'اقلام بودجه و تعهد مالی', icon: 'file', perm: 'financial_appendix:read' },
  { id: 'reports', label: 'گزارشات جامع', icon: 'barChart', perm: 'reports:read' },
  { id: 'sms_notifications', label: 'پیامک، یادآور و اعلان‌ها', icon: 'sms', perm: 'sms:manage' },
  { id: 'email_marketing', label: 'ایمیل و کمپین‌ها', icon: 'mail', perm: 'email:manage' },
  { id: 'support_admin', label: 'پشتیبانی و پایگاه دانش', icon: 'chat', perm: 'support:manage' },
  { id: 'calendar_admin', label: 'تقویم، مناسبت‌ها و احادیث', icon: 'calendar', perm: 'calendar:manage' },
  { id: 'rbac_admin', label: 'نقش‌ها و کاربران', icon: 'key', perm: 'roles:manage' },
  { id: 'sessions_admin', label: 'مدیریت نشست‌ها', icon: 'monitor', perm: 'sessions:read' },
  { id: 'display_settings', label: 'تنظیمات نمایش', icon: 'sliders', perm: 'ui:manage' },
  { id: 'audit', label: 'ممیزی و امنیت', icon: 'shield', perm: 'audit:read' },
];

export function getAllowedAdminTabs(user) {
  const perms = new Set(user?.permissions || []);
  return ADMIN_TABS.filter((t) => perms.has(t.perm));
}

const ADMIN_PINNED_TABS = [
  'employees',
  'reconciliation',
  'support_admin',
  'reports',
];

const ADMIN_MENU_GROUPS = [
  {
    id: 'grp_hr_credit',
    label: 'پرسنل و سیاست اعتبار',
    icon: 'users',
    items: ['org_chart', 'policies'],
  },
  {
    id: 'grp_finance',
    label: 'امور مالی و تسویه',
    icon: 'bank',
    items: ['ledger', 'payroll', 'financial_appendix'],
  },
  {
    id: 'grp_providers',
    label: 'تامین‌کنندگان',
    icon: 'plug',
    items: ['providers_api'],
  },
  {
    id: 'grp_comms',
    label: 'اطلاع‌رسانی و تقویم',
    icon: 'sms',
    items: ['sms_notifications', 'email_marketing', 'calendar_admin'],
  },
  {
    id: 'grp_display',
    label: 'تنظیمات نمایش',
    icon: 'sliders',
    items: ['display_settings'],
  },
  {
    id: 'grp_security',
    label: 'امنیت و دسترسی',
    icon: 'shield',
    items: ['rbac_admin', 'sessions_admin', 'audit'],
  },
];

export function renderAdminPortal(state) {
  const user = state.user;
  const visibleTabs = getAllowedAdminTabs(user);
  const tabById = new Map(visibleTabs.map((t) => [t.id, t]));
  const activeTab = tabById.has(state.adminTab)
    ? state.adminTab
    : (visibleTabs[0]?.id || 'dashboard');
  state.adminTab = activeTab;
  const activeMeta = tabById.get(activeTab) || ADMIN_TABS[0];
  const perms = new Set(user?.permissions || []);
  const openGroups = state.openAdminGroups || {};
  const badges = state.sidebarBadges || {};
  const guideHighlightTab = state.guideOpen ? (getGuideConfig(state).steps[state.guideStep || 0]?.tab || null) : null;
  const bHtml = (n) => (n > 0 ? `<span class="sb-badge tnum">${toFa(n)}</span>` : '');

  const dashboardItem = tabById.get('dashboard');
  const pinnedItems = ADMIN_PINNED_TABS.map((id) => tabById.get(id)).filter(Boolean);
  const hasTopCard = Boolean(dashboardItem || pinnedItems.length);
  const navHtml = `
    ${hasTopCard ? `
      <div class="sb-card">
        ${dashboardItem ? `
          <button type="button" class="sb-link ${activeTab === 'dashboard' ? 'active' : ''} ${guideHighlightTab === 'dashboard' ? 'guide-spotlight' : ''}" data-action="admin-tab" data-tab="dashboard">
            <span class="sb-item-main">${icon('home')} <span>${escapeHtml(dashboardItem.label)}</span></span>
            ${bHtml(badges.dashboard || 0)}
          </button>
        ` : ''}
        ${dashboardItem && pinnedItems.length ? `<div class="sb-divider" role="separator"></div>` : ''}
        ${pinnedItems.map((t) => `
          <button type="button" class="sb-link ${activeTab === t.id ? 'active' : ''} ${guideHighlightTab === t.id ? 'guide-spotlight' : ''}" data-action="admin-tab" data-tab="${t.id}">
            <span class="sb-item-main">${icon(t.icon)} <span>${escapeHtml(t.label)}</span></span>
            ${bHtml(badges[t.id] || 0)}
          </button>
        `).join('')}
      </div>
    ` : ''}
    ${ADMIN_MENU_GROUPS.map((grp) => {
      const children = grp.items.map((id) => tabById.get(id)).filter(Boolean);
      if (!children.length) return '';
      if (children.length === 1) {
        const only = children[0];
        return `
          <div class="sb-card">
            <button type="button" class="sb-link ${activeTab === only.id ? 'active' : ''} ${guideHighlightTab === only.id ? 'guide-spotlight' : ''}" data-action="admin-tab" data-tab="${only.id}">
              <span class="sb-item-main">${icon(only.icon)} <span>${escapeHtml(only.label)}</span></span>
              ${bHtml(badges[only.id] || 0)}
            </button>
          </div>
        `;
      }
      const hasActive = children.some((c) => c.id === activeTab);
      const hasGuideTarget = children.some((c) => c.id === guideHighlightTab);
      const isOpen = hasGuideTarget || (openGroups[grp.id] !== undefined ? openGroups[grp.id] : hasActive);
      const groupSum = children.reduce((acc, c) => acc + Number(badges[c.id] || 0), 0);
      return `
        <div class="sb-card sb-group ${isOpen ? 'open' : ''} ${hasActive ? 'has-active' : ''}">
          <button type="button" class="sb-group-btn" data-action="toggle-admin-group" data-group="${grp.id}" aria-expanded="${isOpen ? 'true' : 'false'}">
            <span class="sb-group-label"><span>${escapeHtml(grp.label)}</span></span>
            <span class="sb-group-meta">
              ${!isOpen ? bHtml(groupSum) : ''}
              ${icon('chevronDown', 'sb-chevron')}
            </span>
          </button>
          <div class="sb-subnav">
            ${children.map((t) => `
              <button type="button" class="sb-sublink ${activeTab === t.id ? 'active' : ''} ${guideHighlightTab === t.id ? 'guide-spotlight' : ''}" data-action="admin-tab" data-tab="${t.id}">
                <span class="sb-item-main">${icon(t.icon, 'icon-sm')} <span>${escapeHtml(t.label)}</span></span>
                ${bHtml(badges[t.id] || 0)}
              </button>
            `).join('')}
          </div>
        </div>
      `;
    }).join('')}
  `;

  let body = '';
  if (activeTab === 'dashboard') body = renderDashboard(state);
  else if (activeTab === 'org_chart') body = renderOrgChartAdmin(state);
  else if (activeTab === 'employees') body = renderEmployees(state, perms);
  else if (activeTab === 'policies') body = renderPolicies(state, perms);
  else if (activeTab === 'ledger') body = renderLedger(state);
  else if (activeTab === 'providers_api') body = renderProviders(state, perms);
  else if (activeTab === 'reconciliation') body = renderReconciliation(state, perms);
  else if (activeTab === 'payroll') body = renderPayroll(state, perms);
  else if (activeTab === 'financial_appendix') body = renderFinancialAppendix(state, perms);
  else if (activeTab === 'reports') body = renderReportsCenter(state);
  else if (activeTab === 'sms_notifications') body = renderSmsNotifications(state);
  else if (activeTab === 'email_marketing') body = renderEmailMarketing(state);
  else if (activeTab === 'support_admin') body = renderSupportAdmin(state);
  else if (activeTab === 'calendar_admin') body = renderCalendarAdmin(state);
  else if (activeTab === 'rbac_admin') body = renderRbacAdmin(state);
  else if (activeTab === 'sessions_admin') body = renderSessionsAdmin(state, perms);
  else if (activeTab === 'display_settings') body = renderDisplaySettings(state);
  else if (activeTab === 'audit') body = renderAudit(state, perms);

  return `
    <div class="workspace">
      ${state.sidebarOpen ? `<div class="sidebar-backdrop" data-action="toggle-sidebar"></div>` : ''}
      <aside class="sidebar ${state.sidebarOpen ? 'open' : ''}">
        <div>
          <div class="sb-profile">
            <div class="avatar">${icon('building')}</div>
            <div style="min-width:0;flex:1;">
              <div class="fw-700 truncate">${escapeHtml(user?.full_name || 'مدیر سامانه')}</div>
              <div class="text-xs text-primary truncate">${escapeHtml(ROLE_LABELS[user?.role] || user?.role)}</div>
            </div>
            <button type="button" class="btn btn-sm btn-outline mobile-menu-btn" data-action="toggle-sidebar">${icon('x', 'icon-sm')}</button>
          </div>
          <nav class="sb-nav" style="margin-top:8px;">
            ${navHtml}
          </nav>
        </div>

        <div class="sb-foot">
          ${renderSessionTimerBox(state)}
          <button type="button" class="sb-foot-link" data-action="nav" data-portal="landing">
            ${icon('globe', 'icon-sm')} <span>نمایش درگاه عمومی</span>
          </button>
          <button type="button" class="sb-foot-link sb-foot-logout" data-action="logout">
            ${icon('logout', 'icon-sm')} <span>خروج از حساب کاربری</span>
          </button>
        </div>
      </aside>

      <main class="main-area">
        <div class="session-timer-mobile">${renderSessionTimerBox(state, true)}</div>
        <div class="page-header">
          <div class="row">
            <button type="button" class="btn btn-outline btn-sm mobile-menu-btn" data-action="toggle-sidebar">${icon('menu')}</button>
            <div>
              <h1 class="page-title">${escapeHtml(activeMeta.label)}</h1>
              <p class="page-sub">نقش فعال: <strong>${escapeHtml(ROLE_LABELS[user?.role] || '')}</strong> · واحد ${escapeHtml(user?.department || '')}</p>
            </div>
          </div>
          <div class="row" style="flex-wrap:wrap;">
            ${activeTab === 'org_chart' && perms.has('employees:edit') ? `
              <button type="button" class="btn btn-primary" data-action="open-org-unit-modal">${icon('plus', 'icon-sm')} افزودن واحد سازمانی</button>
            ` : ''}
            ${activeTab === 'employees' ? `
              <a class="btn btn-outline" href="/api/v1/admin/employees/export">${icon('download', 'icon-sm')} خروجی CSV</a>
              ${perms.has('employees:create') ? `<button type="button" class="btn btn-primary" data-action="open-add-emp-modal">${icon('plus', 'icon-sm')} ثبت کارمند</button>` : ''}
            ` : ''}
            ${activeTab === 'policies' && perms.has('policies:write') ? `
              <button type="button" class="btn btn-primary" data-action="open-new-policy-modal">${icon('plus', 'icon-sm')} سیاست جدید</button>
            ` : ''}
            ${activeTab === 'ledger' ? `
              <a class="btn btn-outline" href="/api/v1/admin/ledger/export">${icon('download', 'icon-sm')} خروجی CSV</a>
            ` : ''}
            ${activeTab === 'providers_api' && perms.has('providers:manage') ? `
              <button type="button" class="btn btn-primary" data-action="open-add-provider-modal">${icon('plus', 'icon-sm')} افزودن تامین‌کننده</button>
            ` : ''}
            ${activeTab === 'reconciliation' ? `
              ${perms.has('reconciliation:write') ? `<button type="button" class="btn btn-primary" data-action="open-new-recon-modal">${icon('plus', 'icon-sm')} ثبت مغایرت</button>` : ''}
              ${perms.has('reconciliation:export') ? `<a class="btn btn-success" href="/api/v1/admin/reconciliations/export">${icon('download', 'icon-sm')} خروجی CSV</a>` : ''}
            ` : ''}
            ${activeTab === 'financial_appendix' && perms.has('financial_appendix:write') ? `
              <button type="button" class="btn btn-primary" data-action="open-new-appendix-modal">${icon('plus', 'icon-sm')} افزودن قلم مالی</button>
            ` : ''}
            ${activeTab === 'payroll' && perms.has('payroll:export') ? `
              <a class="btn btn-outline" href="/api/v1/admin/payroll/export">${icon('download', 'icon-sm')} خروجی لیست کسر</a>
            ` : ''}
            ${activeTab === 'sessions_admin' && perms.has('sessions:revoke') ? `
              <button type="button" class="btn btn-soft-danger" data-action="revoke-admin-other-sessions">${icon('logout', 'icon-sm')} ابطال سایر نشست‌ها</button>
            ` : ''}
            ${activeTab === 'audit' && perms.has('audit:verify') ? `
              <button type="button" class="btn btn-primary" data-action="verify-audit-chain">${icon('shield', 'icon-sm')} بررسی تمامیت زنجیره</button>
            ` : ''}
          </div>
        </div>
        ${body}
      </main>
    </div>
  `;
}

function renderDashboard(state) {
  const d = state.adminDashboard;
  if (!d) return `<div class="card card-pad">در حال بارگذاری شاخص‌ها...</div>`;
  const t = d.totals;
  const k = d.kpis;
  const utilPct = t.allocated_toman > 0 ? Math.round(((t.used_toman + t.reserved_toman) / t.allocated_toman) * 100) : 0;

  return `
    <div class="grid-4">
      <div class="kpi-card">
        <div class="kpi-top"><span class="kpi-label">کل اعتبار تخصیص‌یافته</span><span class="kpi-icon" style="background:#eef2ff;color:#3730a3;">${icon('bank')}</span></div>
        <div class="kpi-value">${formatToman(t.allocated_toman)}</div>
        <div class="kpi-meta tnum">مانده قابل استفاده: ${formatToman(t.available_toman)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span class="kpi-label">مصرف و رزرو ثبت‌شده</span><span class="kpi-icon" style="background:#f0f9ff;color:#0369a1;">${icon('activity')}</span></div>
        <div class="kpi-value">${formatToman(t.used_toman + t.reserved_toman)}</div>
        <div class="kpi-meta tnum">${toFa(utilPct)}٪ از کل سقف تخصیص‌یافته</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span class="kpi-label">مغایرت‌های باز مالی</span><span class="kpi-icon" style="background:#fffbeb;color:#b45309;">${icon('compare')}</span></div>
        <div class="kpi-value ${t.open_reconciliations > 0 ? 'text-warning' : 'text-success'}">${toFa(t.open_reconciliations)} مورد</div>
        <div class="kpi-meta tnum">میانگین زمان رسیدگی: ${toFa(k.avg_dispute_resolution_hours)} ساعت</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span class="kpi-label">نرخ موفقیت استعلام شناسه</span><span class="kpi-icon" style="background:#ecfdf5;color:#047857;">${icon('shield')}</span></div>
        <div class="kpi-value text-success">${toFa(k.id_inquiry_success_rate_pct)}٪</div>
        <div class="kpi-meta tnum">تراکنش‌های ثبت‌شده: ${toFa(t.total_transactions)} مورد</div>
      </div>
    </div>

    <div class="grid-12">
      <div class="col-span-8">
        <div class="card card-pad">
          <h3 class="card-title">روند ماهانه مصرف اعتبار به تفکیک تامین‌کننده</h3>
          <p class="card-subtitle" style="margin-bottom:14px;">ارقام به میلیون تومان — نیم‌سال دوم ۱۴۰۵</p>
          <div class="chart-box"><canvas id="chartMonthly"></canvas></div>
        </div>
      </div>
      <div class="col-span-4">
        <div class="card card-pad">
          <h3 class="card-title">سهم مصرف و رزرو تامین‌کنندگان</h3>
          <p class="card-subtitle" style="margin-bottom:14px;">توزیع فعلی تعهدات در دفتر مرکزی</p>
          <div class="chart-box"><canvas id="chartProviderShare"></canvas></div>
        </div>
      </div>
    </div>

    <div class="card card-pad">
      <h3 class="card-title" style="margin-bottom:14px;">شاخص‌های عملکرد سامانه</h3>
      <div class="grid-4 tnum">
        <div style="padding:13px;border-radius:11px;background:var(--surface-alt);border:1px solid var(--border);">
          <div class="text-xs text-muted">دقت اطلاعات مالی (تطبیق)</div>
          <div class="fw-800 text-success" style="font-size:18px;margin-top:4px;">${toFa(k.financial_accuracy_pct)}٪</div>
        </div>
        <div style="padding:13px;border-radius:11px;background:var(--surface-alt);border:1px solid var(--border);">
          <div class="text-xs text-muted">میانگین زمان فعال‌سازی</div>
          <div class="fw-800 text-primary" style="font-size:18px;margin-top:4px;">${toFa(k.avg_activation_minutes)} دقیقه</div>
        </div>
        <div style="padding:13px;border-radius:11px;background:var(--surface-alt);border:1px solid var(--border);">
          <div class="text-xs text-muted">کامل بودن برنامه اقساط</div>
          <div class="fw-800" style="font-size:18px;margin-top:4px;">${toFa(k.installment_completeness_pct)}٪</div>
        </div>
        <div style="padding:13px;border-radius:11px;background:var(--surface-alt);border:1px solid var(--border);">
          <div class="text-xs text-muted">رخداد افشای داده</div>
          <div class="fw-800 text-success" style="font-size:18px;margin-top:4px;">${toFa(k.security_data_leak_incidents)} مورد</div>
        </div>
        <div style="padding:13px;border-radius:11px;background:var(--surface-alt);border:1px solid var(--border);">
          <div class="text-xs text-muted">درخواست تکراری مسدودشده</div>
          <div class="fw-800 text-warning" style="font-size:18px;margin-top:4px;">${toFa(k.blocked_duplicate_requests)} مورد</div>
        </div>
        <div style="padding:13px;border-radius:11px;background:var(--surface-alt);border:1px solid var(--border);">
          <div class="text-xs text-muted">کارکنان فعال</div>
          <div class="fw-800" style="font-size:18px;margin-top:4px;">${toFa(d.employee_counts.active || 0)} نفر</div>
        </div>
        <div style="padding:13px;border-radius:11px;background:var(--surface-alt);border:1px solid var(--border);">
          <div class="text-xs text-muted">در انتظار احراز عضویت</div>
          <div class="fw-800 text-warning" style="font-size:18px;margin-top:4px;">${toFa(d.employee_counts.pending || 0)} نفر</div>
        </div>
        <div style="padding:13px;border-radius:11px;background:var(--surface-alt);border:1px solid var(--border);">
          <div class="text-xs text-muted">رخدادهای امنیتی مسدودشده</div>
          <div class="fw-800 text-danger" style="font-size:18px;margin-top:4px;">${toFa(k.security_events_logged)} مورد</div>
        </div>
      </div>
    </div>
  `;
}

function renderEmployees(state, perms) {
  const rows = state.adminEmployees || [];
  const f = state.adminEmpStatus || 'all';
  return `
    <div class="card">
      <div class="toolbar">
        <div class="pills">
          ${[
            { id: 'all', label: 'همه' },
            { id: 'active', label: 'فعال' },
            { id: 'pending', label: 'در انتظار احراز' },
            { id: 'suspended', label: 'تعلیق‌شده' },
            { id: 'exited', label: 'خارج‌شده' },
          ].map((s) => `
            <button type="button" class="pill ${f === s.id ? 'active' : ''}" data-action="admin-emp-filter" data-status="${s.id}">${s.label}</button>
          `).join('')}
        </div>
        <span class="text-xs text-muted tnum">تعداد: ${toFa(rows.length)} نفر</span>
      </div>
      <div class="table-wrap emp-desktop-wrap">
        <table class="table emp-compact-table">
          <thead>
            <tr>
              <th>نام و واحد</th>
              <th>موبایل / کد ملی</th>
              <th>شناسه سازمان</th>
              <th>سقف / مانده</th>
              <th>بدهی</th>
              <th>وضعیت</th>
              <th>عملیات</th>
            </tr>
          </thead>
          <tbody class="tnum">
            ${rows.map((e) => {
              const st = EMP_STATUS_MAP[e.status] || { label: e.status, cls: 'badge-neutral' };
              return `
                <tr class="emp-hover-row" data-row-emp="${escapeHtml(e.id)}">
                  <td>
                    <div class="fw-700 cell-ellipsis" title="${escapeHtml(e.full_name)}">${escapeHtml(e.full_name)}</div>
                    <div class="text-xs text-muted cell-ellipsis" title="${escapeHtml(e.department)} · ${escapeHtml(e.policy_name)}">${escapeHtml(e.department)}</div>
                  </td>
                  <td class="id-ltr text-xs" style="white-space:nowrap;">
                    <div>${escapeHtml(toFa(e.mobile_masked))}</div>
                  </td>
                  <td class="id-ltr text-xs" style="white-space:nowrap;">${escapeHtml(toFa(e.rasa_id))}</td>
                  <td style="white-space:nowrap;">
                    <span class="fw-700">${formatToman(e.total_limit_toman)}</span>
                    <div class="text-xs text-success">مانده: ${formatToman(e.available_toman)}</div>
                  </td>
                  <td class="text-xs" style="white-space:nowrap;">${formatToman(e.debt_toman)}</td>
                  <td>${badge(st.label, st.cls)}</td>
                  <td>
                    <div class="table-actions compact-actions">
                      <button type="button" class="btn btn-sm btn-outline" data-action="emp-detail-sheet" data-id="${escapeHtml(e.id)}" title="جزئیات کامل">${icon('info', 'icon-sm')}</button>
                      ${e.status === 'pending' && perms.has('employees:approve') ? `
                        <button type="button" class="btn btn-sm btn-success" data-action="emp-lifecycle" data-op="approve" data-id="${escapeHtml(e.id)}">تایید</button>
                      ` : ''}
                      ${perms.has('employees:allocate') && e.status !== 'exited' ? `
                        <button type="button" class="btn btn-sm btn-soft-primary" data-action="open-alloc-modal" data-id="${escapeHtml(e.id)}">سهمیه</button>
                      ` : ''}
                      ${e.status === 'active' && perms.has('employees:suspend') ? `
                        <button type="button" class="btn btn-sm btn-soft-warn" data-action="emp-lifecycle" data-op="suspend" data-id="${escapeHtml(e.id)}">تعلیق</button>
                      ` : ''}
                      ${e.status === 'suspended' && perms.has('employees:reactivate') ? `
                        <button type="button" class="btn btn-sm btn-outline" data-action="emp-lifecycle" data-op="reactivate" data-id="${escapeHtml(e.id)}">فعال</button>
                      ` : ''}
                      ${perms.has('employees:edit') ? `
                        <button type="button" class="btn btn-sm ${e.totp_enabled ? 'btn-success' : 'btn-outline'}" data-action="open-emp-totp-modal" data-id="${escapeHtml(e.id)}" title="Google Authenticator">${icon('shield', 'icon-sm')}</button>
                        <button type="button" class="btn btn-sm btn-outline" data-action="open-edit-emp-modal" data-id="${escapeHtml(e.id)}" title="ویرایش">${icon('edit', 'icon-sm')}</button>
                      ` : ''}
                      ${perms.has('employees:delete') ? `
                        <button type="button" class="btn btn-sm btn-soft-danger" data-action="del-emp" data-id="${escapeHtml(e.id)}" title="حذف">${icon('trash', 'icon-sm')}</button>
                      ` : ''}
                    </div>
                  </td>
                </tr>
              `;
            }).join('') || '<tr><td colspan="7" class="text-muted" style="text-align:center;padding:20px;">رکوردی یافت نشد.</td></tr>'}
          </tbody>
        </table>
      </div>

      <div class="emp-mobile-list">
        <div class="emp-mobile-head">
          <span>فهرست کارکنان (${toFa(rows.length)})</span>
          <span class="text-primary">برای جزئیات لمس کنید</span>
        </div>
        ${rows.map((e) => {
          const st = EMP_STATUS_MAP[e.status] || { label: e.status, cls: 'badge-neutral' };
          return `
            <button type="button" class="emp-mobile-row" data-action="emp-detail-sheet" data-id="${escapeHtml(e.id)}">
              <div class="emp-mr-main">
                <div class="emp-mr-name">${escapeHtml(e.full_name)}</div>
                <div class="emp-mr-sub">${escapeHtml(e.department)}</div>
              </div>
              <div class="emp-mr-meta tnum">
                ${badge(st.label, st.cls)}
                <span class="emp-mr-limit">${formatToman(e.total_limit_toman)}</span>
              </div>
            </button>
          `;
        }).join('') || '<div class="text-xs text-muted" style="text-align:center;padding:18px;">رکوردی یافت نشد.</div>'}
      </div>
    </div>
  `;
}

function renderPolicies(state, perms) {
  const rows = state.adminPolicies || [];
  return `
    <div class="stack">
      <div class="grid-3">
        ${rows.map((p) => `
          <div class="card card-pad stack" style="justify-content:space-between;">
            <div class="stack-sm">
              <div class="row-between">
                <span class="badge badge-primary mono">${escapeHtml(p.id)}</span>
                <span class="text-xs text-muted tnum">${toFa(p.member_count || 0)} کارمند</span>
              </div>
              <h3 class="card-title">${escapeHtml(p.name)}</h3>
              <div class="divider"></div>
              <div class="row-between text-sm"><span class="text-muted">سقف اعتبار مصوب:</span><strong class="tnum">${formatToman(p.max_limit_toman)}</strong></div>
              <div class="row-between text-sm"><span class="text-muted">مدت اعتبار:</span><strong class="tnum">${toFa(p.duration_months)} ماه</strong></div>
              <div class="row-between text-sm"><span class="text-muted">شیوه تسویه:</span><strong>${p.settlement_mode === 'payroll_deduction' ? 'کسر از حقوق' : 'پرداخت مستقیم'}</strong></div>
              <div class="row-between text-sm"><span class="text-muted">افزایش سقف با بازپرداخت:</span><strong>${p.repayment_increases_limit ? 'بله' : 'خیر'}</strong></div>
              <div class="text-xs text-muted" style="margin-top:6px;">
                مدل حقوقی: <strong style="color:var(--text);">${escapeHtml(p.legal_model)}</strong>
              </div>
            </div>
            ${perms.has('policies:write') ? `
              <div class="row" style="gap:6px;">
                <button type="button" class="btn btn-outline btn-sm" style="flex:1;" data-action="open-policy-modal" data-id="${escapeHtml(p.id)}">ویرایش</button>
                <button type="button" class="btn btn-soft-danger btn-sm" data-action="del-policy" data-id="${escapeHtml(p.id)}">${icon('trash', 'icon-sm')}</button>
              </div>
            ` : ''}
          </div>
        `).join('')}
      </div>
      <div class="card card-pad">
        <h3 class="card-title" style="margin-bottom:10px;">قواعد اجباری هسته اعتبار (اعمال‌شده در سطح تراکنش پایگاه داده)</h3>
        <div class="grid-2 text-sm">
          <div class="banner banner-success">${icon('check', 'icon-sm')} <span>قید CHECK در پایگاه داده مانع از تجاوز مجموع مصرف و رزرو از سهمیه مصوب می‌شود.</span></div>
          <div class="banner banner-success">${icon('check', 'icon-sm')} <span>رزرو اعتبار پیش از تایید نهایی خرید یا ارسال تیکت به تامین‌کننده انجام می‌گیرد.</span></div>
          <div class="banner banner-success">${icon('check', 'icon-sm')} <span>آزادسازی مرجوعی تنها پس از رویداد معتبر تامین‌کننده با کنترل امضا و Idempotency مجاز است.</span></div>
          <div class="banner banner-success">${icon('check', 'icon-sm')} <span>مجموع سهمیه‌های تارا، دیجی‌پی و نسیبا در کنترل سرور از سقف مصوب کارمند تجاوز نمی‌کند.</span></div>
        </div>
      </div>
    </div>
  `;
}

function renderLedger(state) {
  const rows = state.adminLedger || [];
  const f = state.adminLedgerFilter || 'all';
  return `
    <div class="card">
      <div class="toolbar">
        <div class="pills">
          ${['all', 'ALLOCATE', 'REALLOCATE', 'RESERVE', 'CAPTURE', 'RELEASE', 'REFUND', 'REVERSE', 'REPAYMENT'].map((a) => `
            <button type="button" class="pill ${f === a ? 'active' : ''}" data-action="admin-ledger-filter" data-filter="${a}">
              ${a === 'all' ? 'همه' : (LEDGER_ACTION_MAP[a]?.label || a)}
            </button>
          `).join('')}
        </div>
        <span class="badge badge-primary">سابقه غیرقابل‌ویرایش</span>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>سند</th>
              <th>زمان</th>
              <th>کارمند</th>
              <th>تامین‌کننده</th>
              <th>عملیات</th>
              <th>مبلغ</th>
              <th>مانده سهم پس از ثبت</th>
              <th>اقدام‌کننده / توضیح</th>
            </tr>
          </thead>
          <tbody class="tnum">
            ${rows.map((r) => {
              const meta = LEDGER_ACTION_MAP[r.action] || { label: r.action, cls: 'badge-neutral' };
              return `
                <tr>
                  <td class="mono text-xs">${escapeHtml(r.entry_id)}</td>
                  <td class="text-xs text-muted">${formatDateTimeFa(r.created_at)}</td>
                  <td class="fw-700">${escapeHtml(r.employee_name)}</td>
                  <td>${escapeHtml(r.provider_name)}</td>
                  <td>${badge(meta.label, meta.cls)}</td>
                  <td class="fw-700">${formatExactToman(r.amount_toman)}</td>
                  <td class="fw-700 text-success">${formatExactToman(r.share_available_after_toman)}</td>
                  <td class="text-xs">
                    <div class="mono text-muted">${escapeHtml(r.actor)}</div>
                    <div>${escapeHtml(r.note)}</div>
                  </td>
                </tr>
              `;
            }).join('') || '<tr><td colspan="8" class="text-muted" style="text-align:center;padding:24px;">سندی یافت نشد.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderProviders(state, perms) {
  const rows = state.adminProviders || [];
  return `
    <div class="grid-3">
      ${rows.map((p) => `
        <div class="card card-pad stack">
          <div class="row-between">
            <div class="row">
              <div style="width:40px;height:40px;border-radius:11px;background:${escapeHtml(p.color_hex)};color:#fff;display:flex;align-items:center;justify-content:center;font-weight:800;">
                ${escapeHtml(p.code.slice(0, 2))}
              </div>
              <div>
                <div class="fw-700">${escapeHtml(p.name)}</div>
                <div class="text-xs mono text-muted">${escapeHtml(p.code)}</div>
              </div>
            </div>
            ${badge(p.status === 'active' ? 'فعال' : 'پایلوت', p.status === 'active' ? 'badge-success' : 'badge-info')}
          </div>
          <div class="code-box" style="padding:9px 11px;font-size:11px;">${escapeHtml(p.base_url)}</div>
          <div class="grid-3 tnum" style="background:var(--surface-alt);border-radius:10px;padding:10px;text-align:center;gap:6px;">
            <div><div class="text-xs text-muted">آپتایم</div><div class="fw-700 text-success text-xs">${escapeHtml(p.uptime_pct)}</div></div>
            <div><div class="text-xs text-muted">تاخیر</div><div class="fw-700 text-xs">${toFa(p.avg_latency_ms)} ms</div></div>
            <div><div class="text-xs text-muted">کاربر فعال</div><div class="fw-700 text-primary text-xs">${toFa(p.active_users)}</div></div>
          </div>
          <div class="text-xs text-muted">
            <div>احراز هویت: <strong class="mono">${escapeHtml(p.auth_scheme)}</strong></div>
            <div style="margin-top:3px;">کارمزد: <strong class="tnum">${toFa((p.fee_bps / 100).toFixed(2))}٪</strong> · تحویل اجباری: <strong>${p.requires_delivery_confirm ? 'بله' : 'خیر'}</strong></div>
          </div>
          <div class="stack-sm">
            ${(p.endpoints || []).map((ep) => `<div class="mono text-xs endpoint-chip" style="background:var(--surface-alt);border:1px solid var(--border);border-radius:7px;padding:4px 8px;">${escapeHtml(ep)}</div>`).join('')}
          </div>
          ${perms.has('providers:manage') ? `
            <div class="row" style="gap:6px;">
              <button type="button" class="btn btn-sm btn-outline" style="flex:1;" data-action="edit-provider" data-id="${escapeHtml(p.id)}">ویرایش</button>
              <button type="button" class="btn btn-sm btn-soft-danger" data-action="del-provider" data-id="${escapeHtml(p.id)}">${icon('trash', 'icon-sm')}</button>
            </div>
          ` : ''}
        </div>
      `).join('')}
    </div>
  `;
}

function renderReconciliation(state, perms) {
  const rows = state.adminReconciliations || [];
  const f = state.adminReconFilter || 'all';
  return `
    <div class="card">
      <div class="toolbar">
        <div class="pills">
          ${[
            { id: 'all', label: 'همه موارد' },
            { id: 'open', label: 'مغایرت باز' },
            { id: 'investigating', label: 'در حال بررسی' },
            { id: 'resolved', label: 'تطبیق‌شده' },
          ].map((s) => `
            <button type="button" class="pill ${f === s.id ? 'active' : ''}" data-action="admin-recon-filter" data-status="${s.id}">${s.label}</button>
          `).join('')}
        </div>
        <span class="text-xs text-muted">تطبیق روزانه دفتر مرکزی سازمان با گزارش تامین‌کنندگان</span>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>کد / تاریخ</th>
              <th>تامین‌کننده / کارمند</th>
              <th>نوع مغایرت</th>
              <th>ثبت سازمان</th>
              <th>گزارش تامین‌کننده</th>
              <th>اختلاف</th>
              <th>وضعیت / علت</th>
              <th>اقدام</th>
            </tr>
          </thead>
          <tbody class="tnum">
            ${rows.map((r) => {
              const st = RECON_STATUS_MAP[r.status] || { label: r.status, cls: 'badge-neutral' };
              return `
                <tr>
                  <td>
                    <div class="mono text-xs fw-700">${escapeHtml(r.id)}</div>
                    <div class="text-xs text-muted">${escapeHtml(r.recon_date)}</div>
                  </td>
                  <td>
                    <div class="fw-700">${escapeHtml(r.provider_name)}</div>
                    <div class="text-xs text-muted">${escapeHtml(r.employee_name || '—')} · ${escapeHtml(r.tx_id || '—')}</div>
                  </td>
                  <td class="text-xs">${escapeHtml(MISMATCH_LABELS[r.mismatch_type] || r.mismatch_type)}</td>
                  <td>${formatExactToman(r.rasa_amount_toman)}</td>
                  <td>${formatExactToman(r.provider_amount_toman)}</td>
                  <td class="fw-700 ${r.diff_toman !== 0 ? 'text-danger' : 'text-success'}">${formatExactToman(Math.abs(r.diff_toman))}</td>
                  <td>
                    ${badge(st.label, st.cls)}
                    <div class="text-xs text-muted" style="margin-top:3px;max-width:220px;">${escapeHtml(r.reason)}</div>
                  </td>
                  <td>
                    <div class="table-actions">
                      ${r.status !== 'resolved' && perms.has('reconciliation:write') ? `<button type="button" class="btn btn-sm btn-success" data-action="resolve-recon" data-id="${escapeHtml(r.id)}">بستن</button>` : ''}
                      ${perms.has('reconciliation:write') ? `<button type="button" class="btn btn-sm btn-soft-danger" data-action="del-recon" data-id="${escapeHtml(r.id)}">${icon('trash', 'icon-sm')}</button>` : ''}
                    </div>
                  </td>
                </tr>
              `;
            }).join('') || '<tr><td colspan="8" class="text-muted" style="text-align:center;padding:24px;">موردی یافت نشد.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderPayroll(state, perms) {
  const data = state.adminPayroll;
  if (!data) return `<div class="card card-pad">در حال بارگذاری...</div>`;
  return `
    <div class="stack">
      <div class="grid-3">
        <div class="kpi-card">
          <div class="kpi-label">مجموع اقساط آماده کسر از حقوق</div>
          <div class="kpi-value text-primary">${formatExactToman(data.pending_total_toman)}</div>
          <div class="kpi-meta tnum">${toFa(data.pending_installments.length)} قسط سررسیدنشده</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">بسته‌های تسویه‌شده</div>
          <div class="kpi-value text-success">${toFa(data.batches.length)} بسته</div>
          <div class="kpi-meta">ثبت‌شده در دفتر مرکزی (REPAYMENT)</div>
        </div>
        <div class="kpi-card" style="justify-content:center;">
          ${perms.has('payroll:settle') && data.pending_installments.length > 0 ? `
            <button type="button" class="btn btn-success btn-full" data-action="settle-payroll">
              ${icon('check', 'icon-sm')} ثبت تسویه گروهی کسر از حقوق
            </button>
          ` : '<span class="text-sm text-muted">قسط آماده‌ای برای تسویه گروهی نیست.</span>'}
        </div>
      </div>

      <div class="card">
        <div class="card-head"><h3 class="card-title">اقساط جاری (مدل کسر از حقوق)</h3></div>
        <div class="table-wrap">
          <table class="table">
            <thead>
              <tr><th>شناسه قسط</th><th>کارمند</th><th>واحد</th><th>تامین‌کننده</th><th>شماره قسط</th><th>مبلغ</th><th>سررسید</th></tr>
            </thead>
            <tbody class="tnum">
              ${data.pending_installments.map((i) => `
                <tr>
                  <td class="mono text-xs">${escapeHtml(i.id)}</td>
                  <td class="fw-700">${escapeHtml(i.employee_name)}</td>
                  <td class="text-xs text-muted">${escapeHtml(i.department)}</td>
                  <td>${escapeHtml(i.provider_name)}</td>
                  <td>${toFa(i.installment_no)} / ${toFa(i.installment_total)}</td>
                  <td class="fw-700">${formatExactToman(i.amount_toman)}</td>
                  <td>${escapeHtml(i.due_date)}</td>
                </tr>
              `).join('') || '<tr><td colspan="7" class="text-muted" style="text-align:center;padding:24px;">قسط سررسیدنشده‌ای وجود ندارد.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-head"><h3 class="card-title">سوابق بسته‌های تسویه‌شده</h3></div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>کد بسته</th><th>دوره</th><th>تعداد اقساط</th><th>جمع مبلغ</th><th>تاییدکننده</th><th>تاریخ تسویه</th></tr></thead>
            <tbody class="tnum">
              ${data.batches.map((b) => `
                <tr>
                  <td class="mono text-xs fw-700">${escapeHtml(b.id)}</td>
                  <td>${escapeHtml(b.period_label)}</td>
                  <td>${toFa(b.installment_count)}</td>
                  <td class="fw-700 text-success">${formatExactToman(b.total_amount_toman)}</td>
                  <td class="text-xs">${escapeHtml(b.settled_by || '—')}</td>
                  <td class="text-xs text-muted">${formatDateTimeFa(b.settled_at)}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

function renderFinancialAppendix(state, perms) {
  const items = state.adminAppendix || [];
  const statusMap = {
    pending_rfq: { label: 'در انتظار استعلام', cls: 'badge-warning' },
    estimated: { label: 'برآورد اولیه', cls: 'badge-info' },
    approved: { label: 'تصویب‌شده', cls: 'badge-success' },
  };
  const total = items.reduce((acc, x) => acc + Number(x.estimated_amount_toman || 0), 0);

  return `
    <div class="stack">
      <div class="banner banner-info">
        ${icon('info')}
        <div>مطابق پیوست مالی صفحه ۹ سند طرح، پیش از تصویب بودجه نهایی باید اقلام هشت‌گانه زیر از تامین‌کنندگان و واحدهای مسئول استعلام شوند. مجموع برآورد ثبت‌شده فعلی: <strong class="tnum">${formatExactToman(total)}</strong></div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>ردیف</th><th>قلم هزینه / تعهد</th><th>مبنای برآورد</th><th>واحد مسئول</th><th>مبلغ برآورد</th><th>وضعیت</th><th>عملیات</th></tr></thead>
            <tbody class="tnum">
              ${items.map((it) => {
                const st = statusMap[it.status] || { label: it.status, cls: 'badge-neutral' };
                return `
                  <tr>
                    <td class="fw-700">${toFa(it.id)}</td>
                    <td class="fw-700">${escapeHtml(it.item_title)}</td>
                    <td class="text-xs text-muted" style="max-width:250px;">${escapeHtml(it.estimation_basis)}</td>
                    <td class="text-xs">${escapeHtml(it.owner_unit)}</td>
                    <td class="fw-700">${it.estimated_amount_toman > 0 ? formatExactToman(it.estimated_amount_toman) : 'نامشخص'}</td>
                    <td>${badge(st.label, st.cls)}</td>
                    <td>
                      ${perms.has('financial_appendix:write') ? `
                        <div class="table-actions">
                          <button type="button" class="btn btn-sm btn-outline" data-action="edit-appendix" data-id="${it.id}">${icon('edit', 'icon-sm')}</button>
                          <button type="button" class="btn btn-sm btn-soft-danger" data-action="del-appendix" data-id="${it.id}">${icon('trash', 'icon-sm')}</button>
                        </div>
                      ` : '<span class="text-xs text-muted">—</span>'}
                    </td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

function renderDisplaySettings(state) {
  const loginAnim = state.publicData?.login_animation_model === 'flip' ? 'flip' : 'glass';
  const uiDesignMode = state.publicData?.ui_design_mode === 'modern' ? 'modern' : 'classic';
  const isDark = state.theme === 'dark';

  return `
    <div class="stack">
      <div class="card card-pad">
        <div class="row-between" style="flex-wrap:wrap;gap:8px;margin-bottom:10px;">
          <div>
            <h3 class="card-title">قالب و طرح ظاهری کل سامانه</h3>
            <p class="card-subtitle">انتخاب طرح یکپارچه برای صفحه اصلی، صفحات ورود، پنل کارکنان، پنل مدیران و درگاه وب‌سرویس</p>
          </div>
          <span class="badge ${uiDesignMode === 'modern' ? 'badge-success' : 'badge-primary'}">طرح فعال: ${uiDesignMode === 'modern' ? 'طرح مدرن (تعاملی)' : 'طرح کلاسیک (رسمی)'}</span>
        </div>
        <div class="anim-picker-grid">
          <div class="anim-picker-card ${uiDesignMode === 'classic' ? 'is-active' : ''}">
            <div class="row-between">
              <div class="fw-700 text-sm">طرح کلاسیک</div>
              ${uiDesignMode === 'classic' ? badge('فعال', 'badge-success') : ''}
            </div>
            <div class="text-xs text-muted" style="margin:6px 0 10px;line-height:1.65;">
              نمای قبلی، ساده و رسمی در صفحه اصلی و تمامی داشبوردهای مدیریتی و کارکنان با تمرکز بر خوانایی و سبکی.
            </div>
            <div class="row" style="gap:6px;flex-wrap:wrap;">
              <button type="button" class="btn btn-sm ${uiDesignMode === 'classic' ? 'btn-success' : 'btn-primary'}" data-action="save-ui-design" data-design="classic">${uiDesignMode === 'classic' ? 'انتخاب‌شده' : 'فعال‌سازی طرح کلاسیک'}</button>
            </div>
          </div>

          <div class="anim-picker-card ${uiDesignMode === 'modern' ? 'is-active' : ''}">
            <div class="row-between">
              <div class="fw-700 text-sm">طرح مدرن (تعاملی و بنتو)</div>
              ${uiDesignMode === 'modern' ? badge('فعال', 'badge-success') : ''}
            </div>
            <div class="text-xs text-muted" style="margin:6px 0 10px;line-height:1.65;">
              طرح جدید یکپارچه در کل سامانه شامل کارت اعتباری سه‌بعدی، شبیه‌ساز اقساط، فیلتر پذیرندگان، جستجوی سوالات متداول و کارت‌های بنتو در داشبوردها.
            </div>
            <div class="row" style="gap:6px;flex-wrap:wrap;">
              <button type="button" class="btn btn-sm ${uiDesignMode === 'modern' ? 'btn-success' : 'btn-primary'}" data-action="save-ui-design" data-design="modern">${uiDesignMode === 'modern' ? 'انتخاب‌شده' : 'فعال‌سازی طرح مدرن'}</button>
            </div>
          </div>
        </div>
      </div>

      <div class="card card-pad">
        <div class="row-between" style="flex-wrap:wrap;gap:8px;margin-bottom:10px;">
          <div>
            <h3 class="card-title">مدل انیمیشن ورود و نمایش کارت</h3>
            <p class="card-subtitle">انتخاب نمایش گرافیکی پس از تایید هویت در ورود کارکنان و مدیران</p>
          </div>
          <span class="badge badge-primary">مدل فعال: ${loginAnim === 'flip' ? 'مدل ۲ (چرخش سه‌بعدی)' : 'مدل ۱ (شیشه‌ای روشن)'}</span>
        </div>
        <div class="anim-picker-grid">
          <div class="anim-picker-card ${loginAnim === 'glass' ? 'is-active' : ''}">
            <div class="row-between">
              <div class="fw-700 text-sm">مدل ۱ — شیشه‌ای روشن مینیمال</div>
              ${loginAnim === 'glass' ? badge('فعال', 'badge-success') : ''}
            </div>
            <div class="text-xs text-muted" style="margin:6px 0 10px;line-height:1.65;">
              سبک Apple Card: کپسول تایید هویت بالای کارت، کارت شیشه‌ای شفاف با عبور لطیف نور، نمایش شماره ۱۶ رقمی و محو شدن نرم روی داشبورد.
            </div>
            <div class="row" style="gap:6px;flex-wrap:wrap;">
              <button type="button" class="btn btn-sm ${loginAnim === 'glass' ? 'btn-success' : 'btn-primary'}" data-action="save-login-anim" data-model="glass">${loginAnim === 'glass' ? 'انتخاب‌شده' : 'فعال‌سازی مدل ۱'}</button>
              <button type="button" class="btn btn-sm btn-outline" data-action="preview-login-anim" data-model="glass">${icon('play', 'icon-sm')} پیش‌نمایش زنده</button>
            </div>
          </div>

          <div class="anim-picker-card ${loginAnim === 'flip' ? 'is-active' : ''}">
            <div class="row-between">
              <div class="fw-700 text-sm">مدل ۲ — چرخش سه‌بعدی ساتن</div>
              ${loginAnim === 'flip' ? badge('فعال', 'badge-success') : ''}
            </div>
            <div class="text-xs text-muted" style="margin:6px 0 10px;line-height:1.65;">
              سبک BluBank / Revolut: ترسیم تیک سبز روی پشت کارت، چرخش سه‌بعدی به روی کارت شفاف و ظاهر شدن دسته‌ای ۴×۴ شماره کارت و نام کاربر.
            </div>
            <div class="row" style="gap:6px;flex-wrap:wrap;">
              <button type="button" class="btn btn-sm ${loginAnim === 'flip' ? 'btn-success' : 'btn-primary'}" data-action="save-login-anim" data-model="flip">${loginAnim === 'flip' ? 'انتخاب‌شده' : 'فعال‌سازی مدل ۲'}</button>
              <button type="button" class="btn btn-sm btn-outline" data-action="preview-login-anim" data-model="flip">${icon('play', 'icon-sm')} پیش‌نمایش زنده</button>
            </div>
          </div>
        </div>
      </div>

      <div class="card card-pad">
        <div class="row-between" style="flex-wrap:wrap;gap:10px;">
          <div>
            <h3 class="card-title">پوسته روشنایی (لایت / دارک)</h3>
            <p class="card-subtitle">تغییر سریع حالت روشن یا تیره برای بررسی خوانایی هر دو طرح کلاسیک و مدرن</p>
          </div>
          <button type="button" class="btn btn-outline btn-sm" data-action="toggle-theme">
            ${icon(isDark ? 'sun' : 'moon', 'icon-sm')}
            ${isDark ? 'تغییر به حالت روشن' : 'تغییر به حالت تیره'}
          </button>
        </div>
      </div>
    </div>
  `;
}

function renderSessionsAdmin(state, perms) {
  const all = state.adminSessions || [];
  const policies = state.adminSessionPolicies || [];
  const flt = state.adminSessionsFilter || 'all';
  const rows = all.filter((s) => flt === 'all' || s.principal_type === flt);
  const adminCnt = all.filter((s) => s.principal_type === 'admin').length;
  const level2Cnt = all.filter((s) => s.principal_type === 'admin' && s.role !== 'superadmin' && !s.current).length;
  const empCnt = all.filter((s) => s.principal_type === 'employee').length;
  const canRevoke = perms.has('sessions:revoke');
  const canPolicy = perms.has('sessions:policy') || canRevoke;
  const canUiManage = perms.has('ui:manage') || canRevoke;
  const empPolicyMin = policies.find((p) => p.role === 'employee')?.timeout_minutes ?? 10;
  const l2PolicyMin = policies.find((p) => p.group === 'level2_admins')?.timeout_minutes ?? 10;
  const saPolicyMin = policies.find((p) => p.role === 'superadmin')?.timeout_minutes ?? 10;

  return `
    <div class="stack">
      <div class="grid-4">
        <div class="kpi-card">
          <div class="kpi-label">کل نشست‌های فعال</div>
          <div class="kpi-value text-primary">${toFa(all.length)} نشست</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">مدیران و کارشناسان</div>
          <div class="kpi-value">${toFa(adminCnt)} نشست</div>
          <div class="kpi-sub text-xs text-muted">سطح ۲ قابل ابطال: ${toFa(level2Cnt)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">نشست‌های کارکنان</div>
          <div class="kpi-value text-success">${toFa(empCnt)} نشست</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">مهلت نشست فعلی شما</div>
          <div class="kpi-value text-primary tnum">${toFa(state.sessionTimeoutMin || 10)} دقیقه</div>
        </div>
      </div>

      ${canPolicy ? `
        <div class="card card-pad">
          <div class="row-between" style="flex-wrap:wrap;gap:10px;margin-bottom:12px;">
            <div>
              <h3 class="card-title">تنظیم زمان انقضای نشست (گروهی و به تفکیک نقش)</h3>
              <p class="card-subtitle">مقدار پیش‌فرض تمام نقش‌ها ۱۰ دقیقه است (مجاز: ۱ تا ۱۴۴۰ دقیقه). اعمال تغییرات روی نشست‌های فعال نیز انجام می‌شود.</p>
            </div>
          </div>

          <div class="sp-group-grid">
            <div class="sp-group-card">
              <div class="fw-700 text-sm">گروه کارکنان</div>
              <div class="text-xs text-muted">اعمال روی تمام کارکنان (${toFa(empCnt)} نشست فعال)</div>
              <div class="row" style="gap:6px;margin-top:8px;">
                <input id="spGrpEmployees" class="input tnum" type="number" min="1" max="1440" value="${empPolicyMin}" style="max-width:92px;" />
                <span class="text-xs text-muted">دقیقه</span>
                <button type="button" class="btn btn-sm btn-primary" data-action="save-session-policy-group" data-group="employees" data-input="spGrpEmployees">اعمال</button>
              </div>
            </div>
            <div class="sp-group-card">
              <div class="fw-700 text-sm">مدیران سطح ۲ و کارشناسان</div>
              <div class="text-xs text-muted">تمام نقش‌های اداری غیر از مدیر کل</div>
              <div class="row" style="gap:6px;margin-top:8px;">
                <input id="spGrpLevel2" class="input tnum" type="number" min="1" max="1440" value="${l2PolicyMin}" style="max-width:92px;" />
                <span class="text-xs text-muted">دقیقه</span>
                <button type="button" class="btn btn-sm btn-primary" data-action="save-session-policy-group" data-group="level2_admins" data-input="spGrpLevel2">اعمال</button>
              </div>
            </div>
            <div class="sp-group-card">
              <div class="fw-700 text-sm">همه مدیران (شامل مدیر کل)</div>
              <div class="text-xs text-muted">اعمال یکجا روی کل پنل مدیریت</div>
              <div class="row" style="gap:6px;margin-top:8px;">
                <input id="spGrpAdmins" class="input tnum" type="number" min="1" max="1440" value="${saPolicyMin}" style="max-width:92px;" />
                <span class="text-xs text-muted">دقیقه</span>
                <button type="button" class="btn btn-sm btn-primary" data-action="save-session-policy-group" data-group="all_admins" data-input="spGrpAdmins">اعمال</button>
              </div>
            </div>
          </div>

          ${policies.length ? `
            <div class="table-wrap" style="margin-top:12px;">
              <table class="table">
                <thead><tr><th>نقش / گروه</th><th>شناسه نقش</th><th>نشست فعال</th><th>مهلت انقضا (دقیقه)</th><th>عملیات</th></tr></thead>
                <tbody class="tnum">
                  ${policies.map((p) => `
                    <tr>
                      <td class="fw-700 text-xs">${escapeHtml(p.label)}</td>
                      <td class="mono text-xs text-muted">${escapeHtml(p.role)}</td>
                      <td class="text-xs">${toFa(p.active_count || 0)}</td>
                      <td>
                        <input id="spRole_${escapeHtml(p.role)}" class="input tnum" type="number" min="1" max="1440" value="${p.timeout_minutes}" style="width:92px;padding:5px 8px;" />
                      </td>
                      <td>
                        <button type="button" class="btn btn-sm btn-outline" data-action="save-session-policy-role" data-role="${escapeHtml(p.role)}">ذخیره</button>
                      </td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          ` : ''}
        </div>
      ` : ''}

      <div class="card">
        <div class="toolbar" style="flex-wrap:wrap;gap:8px;">
          <div class="pills">
            <button type="button" class="pill ${flt === 'all' ? 'active' : ''}" data-action="admin-sessions-filter" data-filter="all">همه (${toFa(all.length)})</button>
            <button type="button" class="pill ${flt === 'admin' ? 'active' : ''}" data-action="admin-sessions-filter" data-filter="admin">مدیران (${toFa(adminCnt)})</button>
            <button type="button" class="pill ${flt === 'employee' ? 'active' : ''}" data-action="admin-sessions-filter" data-filter="employee">کارکنان (${toFa(empCnt)})</button>
          </div>
          <div class="row" style="gap:6px;flex-wrap:wrap;">
            ${canRevoke ? `
              <button type="button" class="btn btn-sm btn-soft-danger" data-action="revoke-group-sessions" data-group="employees">ابطال گروهی کارکنان (${toFa(empCnt)})</button>
              <button type="button" class="btn btn-sm btn-soft-warn" data-action="revoke-group-sessions" data-group="level2_admins">ابطال گروهی مدیران سطح ۲ (${toFa(level2Cnt)})</button>
            ` : ''}
            <button type="button" class="btn btn-sm btn-outline" data-action="admin-tab" data-tab="sessions_admin">${icon('refresh', 'icon-sm')} به‌روزرسانی</button>
          </div>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>کاربر / نقش</th><th>شناسه نشست</th><th>آدرس IP</th><th>مرورگر / دستگاه</th><th>باقی‌مانده</th><th>وضعیت</th><th>عملیات</th></tr></thead>
            <tbody>
              ${rows.map((s) => `
                <tr>
                  <td>
                    <div class="fw-700 text-xs">${escapeHtml(s.display_name || s.principal_id)}</div>
                    <div class="text-xs text-muted">${escapeHtml(ROLE_LABELS[s.role] || s.role)} · <span class="mono">${escapeHtml(s.principal_id)}</span></div>
                  </td>
                  <td class="mono text-xs">${escapeHtml(s.id)}</td>
                  <td class="mono text-xs">${escapeHtml(s.ip_address)}</td>
                  <td class="text-xs text-muted truncate" style="max-width:190px;">${escapeHtml(s.user_agent)}</td>
                  <td class="mono text-xs fw-700 tnum">${formatSessionCountdown(s.remaining_seconds || 0)}</td>
                  <td>${s.current ? badge('نشست فعلی', 'badge-success') : badge(s.principal_type === 'admin' ? (s.role === 'superadmin' ? 'مدیر کل' : 'مدیر سطح ۲') : 'کارکنان', s.principal_type === 'admin' ? 'badge-primary' : 'badge-info')}</td>
                  <td>
                    ${!canRevoke || s.current ? '<span class="text-xs text-muted">—</span>' : `
                      <div class="table-actions">
                        <button type="button" class="btn btn-sm btn-soft-danger" data-action="revoke-admin-session" data-id="${escapeHtml(s.id)}">ابطال</button>
                        <button type="button" class="btn btn-sm btn-outline" data-action="revoke-admin-user-sessions" data-ptype="${escapeHtml(s.principal_type)}" data-pid="${escapeHtml(s.principal_id)}">همه کاربر</button>
                      </div>
                    `}
                  </td>
                </tr>
              `).join('') || '<tr><td colspan="7" class="text-muted" style="text-align:center;padding:24px;">نشست فعالی یافت نشد.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

function renderAudit(state, perms) {
  const logs = state.adminAudit || [];
  const controls = state.adminSecurityControls || [];
  const sessions = state.adminSessions || [];
  const f = state.adminAuditFilter || 'all';
  const lvlMap = {
    info: { label: 'عملیاتی', cls: 'badge-info' },
    warning: { label: 'حساس', cls: 'badge-warning' },
    security: { label: 'امنیتی', cls: 'badge-danger' },
    error: { label: 'خطا', cls: 'badge-danger' },
  };

  return `
    <div class="stack">
      ${state.auditVerifyResult ? `
        <div class="banner ${state.auditVerifyResult.valid ? 'banner-success' : 'banner-danger'}">
          ${icon(state.auditVerifyResult.valid ? 'check' : 'alert')}
          <div>
            <strong>${state.auditVerifyResult.valid ? 'تمامیت زنجیره ممیزی SHA-256 تایید شد.' : 'هشدار: شکستگی در زنجیره ممیزی شناسایی شد!'}</strong>
            <div class="text-xs mono" style="margin-top:3px;">
              checked=${state.auditVerifyResult.checked_entries} · head=${escapeHtml((state.auditVerifyResult.head_hash || '').slice(0, 24))}...
            </div>
          </div>
        </div>
      ` : ''}

      <div class="card">
        <div class="toolbar">
          <div class="pills">
            ${['all', 'info', 'warning', 'security', 'error'].map((l) => `
              <button type="button" class="pill ${f === l ? 'active' : ''}" data-action="admin-audit-filter" data-level="${l}">
                ${l === 'all' ? 'همه رخدادها' : lvlMap[l].label}
              </button>
            `).join('')}
          </div>
          <span class="badge badge-success">دفتر ممیزی محافظت‌شده</span>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>ترتیب</th><th>زمان</th><th>اقدام‌کننده</th><th>رویداد</th><th>هدف</th><th>IP</th><th>نتیجه</th><th>سطح</th></tr></thead>
            <tbody class="tnum">
              ${logs.slice(0, 40).map((a) => {
                const lm = lvlMap[a.level] || lvlMap.info;
                return `
                  <tr>
                    <td class="mono text-xs">#${a.seq}</td>
                    <td class="text-xs text-muted">${formatDateTimeFa(a.created_at)}</td>
                    <td class="text-xs">
                      <div class="fw-700">${escapeHtml(a.actor_name)}</div>
                      <div class="mono text-muted">${escapeHtml(a.actor_role)}</div>
                    </td>
                    <td class="mono text-xs">${escapeHtml(a.action)}</td>
                    <td class="mono text-xs">${escapeHtml(a.target_id)}</td>
                    <td class="mono text-xs text-muted">${escapeHtml(a.ip_address)}</td>
                    <td class="text-xs">${escapeHtml(a.outcome)}</td>
                    <td>${badge(lm.label, lm.cls)}</td>
                  </tr>
                `;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div>
            <h3 class="card-title">ماتریس کنترل‌های امنیتی (STRIDE + OWASP ASVS 5.0 L2/L3)</h3>
            <p class="card-subtitle">نگاشت کنترل‌های پیاده‌سازی‌شده به فایل‌های واقعی کد و زیرساخت</p>
          </div>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>کد</th><th>دسته تهدید</th><th>کنترل</th><th>مرجع ASVS</th><th>مسیر پیاده‌سازی</th><th>وضعیت</th></tr></thead>
            <tbody>
              ${controls.map((c) => `
                <tr>
                  <td class="mono text-xs fw-700">${escapeHtml(c.id)}</td>
                  <td class="text-xs fw-700">${escapeHtml(c.stride_category)}</td>
                  <td class="text-xs">${escapeHtml(c.control_name)}</td>
                  <td class="mono text-xs text-muted">${escapeHtml(c.asvs_ref)}</td>
                  <td class="mono text-xs">${escapeHtml(c.implementation_ref)}</td>
                  <td>${badge(c.status === 'implemented' ? 'پیاده‌سازی در کد' : 'زیرساخت/استقرار', c.status === 'implemented' ? 'badge-success' : 'badge-info')}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>

      ${perms.has('sessions:read') ? `
        <div class="card">
          <div class="card-head"><h3 class="card-title">نشست‌های فعال کل سامانه</h3></div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>شناسه</th><th>نوع / کاربر</th><th>نقش</th><th>IP</th><th>آخرین فعالیت</th><th>عملیات</th></tr></thead>
              <tbody>
                ${sessions.map((s) => `
                  <tr>
                    <td class="mono text-xs">${escapeHtml(s.id)}</td>
                    <td class="mono text-xs">${escapeHtml(s.principal_type)}:${escapeHtml(s.principal_id)}</td>
                    <td class="text-xs">${escapeHtml(ROLE_LABELS[s.role] || s.role)}</td>
                    <td class="mono text-xs">${escapeHtml(s.ip_address)}</td>
                    <td class="text-xs text-muted">${formatDateTimeFa(s.last_seen_at)}</td>
                    <td>
                      ${perms.has('sessions:revoke') ? `<button type="button" class="btn btn-sm btn-soft-danger" data-action="revoke-admin-session" data-id="${escapeHtml(s.id)}">ابطال</button>` : '—'}
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      ` : ''}
    </div>
  `;
}
