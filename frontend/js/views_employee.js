// Employee portal views (7 modules).

import { icon } from './icons.js';
import { getGuideConfig } from './guide.js';
import { renderSessionTimerBox } from './widgets.js';
import {
  badge,
  escapeHtml,
  formatDateTimeFa,
  formatExactToman,
  formatToman,
  toFa,
  TX_STATE_MAP,
} from './utils.js';

const EMP_TABS = [
  { id: 'overview', label: 'داشبورد اعتبار من', icon: 'dashboard' },
  { id: 'providers', label: 'تامین‌کنندگان و خرید', icon: 'shop' },
  { id: 'transactions', label: 'تراکنش‌ها و چرخه خرید', icon: 'receipt' },
  { id: 'installments', label: 'اقساط و سررسیدها', icon: 'calendar' },
  { id: 'privacy', label: 'حریم خصوصی و شناسه‌ها', icon: 'shield' },
  { id: 'tickets', label: 'تیکت‌های من', icon: 'chat' },
  { id: 'support', label: 'ثبت مغایرت مالی', icon: 'life' },
  { id: 'sessions', label: 'مدیریت نشست‌ها', icon: 'monitor' },
];

const EMP_MENU_GROUPS = [
  { id: 'emp_grp_purchase', label: 'خرید و تراکنش‌ها', icon: 'shop', items: ['providers', 'transactions', 'installments'] },
  { id: 'emp_grp_security', label: 'حریم خصوصی و امنیت', icon: 'shield', items: ['privacy', 'sessions'] },
  { id: 'emp_grp_support', label: 'پشتیبانی و پیگیری', icon: 'life', items: ['tickets', 'support'] },
];

export function renderEmployeePortal(state) {
  const data = state.empData;
  if (!data) {
    return `<div class="main-area"><div class="card card-pad">در حال بارگذاری اطلاعات اعتبار...</div></div>`;
  }
  const emp = data.employee;
  const activeTab = state.empTab || 'overview';
  const tabById = new Map(EMP_TABS.map((t) => [t.id, t]));
  const currentTabMeta = tabById.get(activeTab) || EMP_TABS[0];
  const openGroups = state.openEmpGroups || {};
  const badges = state.sidebarBadges || {};
  const guideHighlightTab = state.guideOpen ? (getGuideConfig(state).steps[state.guideStep || 0]?.tab || null) : null;
  const bHtml = (n) => (n > 0 ? `<span class="sb-badge tnum">${toFa(n)}</span>` : '');

  const empNavHtml = `
    <div class="sb-card">
      <button type="button" class="sb-link ${activeTab === 'overview' ? 'active' : ''} ${guideHighlightTab === 'overview' ? 'guide-spotlight' : ''}" data-action="emp-tab" data-tab="overview">
        <span class="sb-item-main">${icon('home')} <span>داشبورد</span></span>
        ${bHtml(badges.overview || 0)}
      </button>
    </div>
    ${EMP_MENU_GROUPS.map((grp) => {
      const children = grp.items.map((id) => tabById.get(id)).filter(Boolean);
      const hasActive = children.some((c) => c.id === activeTab);
      const hasGuideTarget = children.some((c) => c.id === guideHighlightTab);
      const isOpen = hasGuideTarget || (openGroups[grp.id] !== undefined ? openGroups[grp.id] : hasActive);
      const groupSum = children.reduce((acc, c) => acc + Number(badges[c.id] || 0), 0);
      return `
        <div class="sb-card sb-group ${isOpen ? 'open' : ''} ${hasActive ? 'has-active' : ''}">
          <button type="button" class="sb-group-btn" data-action="toggle-emp-group" data-group="${grp.id}" aria-expanded="${isOpen ? 'true' : 'false'}">
            <span class="sb-group-label"><span>${escapeHtml(grp.label)}</span></span>
            <span class="sb-group-meta">
              ${!isOpen ? bHtml(groupSum) : ''}
              ${icon('chevronDown', 'sb-chevron')}
            </span>
          </button>
          <div class="sb-subnav">
            ${children.map((t) => `
              <button type="button" class="sb-sublink ${activeTab === t.id ? 'active' : ''} ${guideHighlightTab === t.id ? 'guide-spotlight' : ''}" data-action="emp-tab" data-tab="${t.id}">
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
  if (activeTab === 'overview') body = renderOverview(state, data);
  else if (activeTab === 'providers') body = renderProviders(data);
  else if (activeTab === 'transactions') body = renderTransactions(state, data);
  else if (activeTab === 'installments') body = renderInstallments(data);
  else if (activeTab === 'privacy') body = renderPrivacy(data);
  else if (activeTab === 'tickets') body = renderEmployeeTickets(state);
  else if (activeTab === 'support') body = renderSupport(data);
  else if (activeTab === 'sessions') body = renderSessions(state);

  const initials = (emp.full_name || 'ک').split(' ').slice(0, 2).map((p) => p[0] || '').join('');

  return `
    <div class="workspace">
      ${state.sidebarOpen ? `<div class="sidebar-backdrop" data-action="toggle-sidebar"></div>` : ''}
      <aside class="sidebar ${state.sidebarOpen ? 'open' : ''}">
        <div>
          <div class="sb-profile">
            <div class="avatar">${escapeHtml(initials)}</div>
            <div style="min-width:0;flex:1;">
              <div class="fw-700 truncate">${escapeHtml(emp.full_name)}</div>
              <div class="text-xs text-muted truncate">${escapeHtml(emp.job_title)}</div>
            </div>
            <button type="button" class="btn btn-sm btn-outline mobile-menu-btn" data-action="toggle-sidebar">${icon('x', 'icon-sm')}</button>
          </div>
          <nav class="sb-nav" style="margin-top:12px;">
            ${empNavHtml}
          </nav>
        </div>

        <div class="sb-foot">
          ${renderSessionTimerBox(state)}
          <div class="sb-meta-box">
            <div class="text-muted">انقضای اعتبار مصوب</div>
            <div class="fw-700 tnum" style="margin-top:2px;">${escapeHtml(emp.valid_until)}</div>
            <div class="text-muted" style="margin-top:4px;">قرارداد: ${escapeHtml(emp.policy_name)}</div>
          </div>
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
              <h1 class="page-title">${escapeHtml(currentTabMeta.label)}</h1>
              <p class="page-sub">واحد ${escapeHtml(emp.department)} · وضعیت حساب: ${escapeHtml(emp.status === 'active' ? 'فعال' : 'تعلیق‌شده')}</p>
            </div>
          </div>
          <button type="button" class="btn btn-primary" data-action="emp-tab" data-tab="providers">
            ${icon('plus', 'icon-sm')} شروع خرید / صدور مجوز
          </button>
        </div>
        ${body}
      </main>
    </div>
  `;
}

function renderOverview(state, data) {
  const emp = data.employee;
  const sum = data.summary;
  const cardId = state.showCardUnmasked ? emp.rasa_id : emp.rasa_id_masked;
  const totalLimit = Number(sum.total_limit_toman || 0);
  const usedPlusRes = Number(sum.total_used_toman || 0) + Number(sum.total_reserved_toman || 0);
  const pct = totalLimit > 0 ? Math.min(100, Math.round((usedPlusRes / totalLimit) * 100)) : 0;
  const availPct = totalLimit > 0 ? Math.max(0, Math.min(100, Math.round((Number(sum.total_available_toman || 0) / totalLimit) * 100))) : 0;

  return `
    ${emp.status === 'suspended' ? `
      <div class="banner banner-danger">
        ${icon('alert')}
        <div>اعتبار شما در وضعیت <strong>تعلیق‌شده</strong> قرار دارد و تمامی شناسه‌های مستعار در تامین‌کنندگان باطل شده‌اند. مشاهده سوابق و اقساط کماکان مجاز است.</div>
      </div>
    ` : ''}

    <div class="grid-4 emp-kpi-grid">
      <div class="kpi-card emp-kpi is-avail">
        <div class="kpi-top">
          <span class="kpi-label">مانده اعتبار قابل استفاده</span>
          <span class="kpi-icon emp-kpi-ic-avail">${icon('wallet')}</span>
        </div>
        <div class="kpi-value emp-kpi-val-avail">${formatToman(sum.total_available_toman)}</div>
        <div class="kpi-meta tnum">${toFa(availPct)}٪ از سقف مصوب ${formatToman(sum.total_limit_toman)}${sum.total_reserved_toman ? ` · رزرو: ${formatToman(sum.total_reserved_toman)}` : ''}</div>
      </div>
      <div class="kpi-card emp-kpi is-debt">
        <div class="kpi-top">
          <span class="kpi-label">مانده بدهی فعلی</span>
          <span class="kpi-icon emp-kpi-ic-debt">${icon('bank')}</span>
        </div>
        <div class="kpi-value">${formatToman(sum.debt_toman)}</div>
        <div class="kpi-meta">شاخص مجزا از مانده اعتبار قابل خرید</div>
      </div>
      <div class="kpi-card emp-kpi is-inst">
        <div class="kpi-top">
          <span class="kpi-label">مجموع اقساط سررسید بعدی</span>
          <span class="kpi-icon emp-kpi-ic-inst">${icon('calendar')}</span>
        </div>
        <div class="kpi-value emp-kpi-val-inst">${formatToman(sum.next_installment_toman)}</div>
        <div class="kpi-meta tnum">تاریخ سررسید: ${escapeHtml(toFa(sum.next_due_date))}</div>
      </div>
      <div class="kpi-card emp-kpi is-used">
        <div class="kpi-top">
          <span class="kpi-label">مصرف ثبت‌شده دوره</span>
          <span class="kpi-icon emp-kpi-ic-used">${icon('activity')}</span>
        </div>
        <div class="kpi-value">${formatToman(sum.total_used_toman)}</div>
        <div class="emp-kpi-prog-row">
          <div class="progress" style="flex:1;"><div class="progress-bar emp-kpi-bar" style="width:${pct}%;"></div></div>
          <span class="text-xs fw-700 tnum text-muted">${toFa(pct)}٪</span>
        </div>
      </div>
    </div>

    <div class="grid-12 emp-hero-row">
      <div class="col-span-5">
        <div class="virtual-card emp-vcard-glass" tabindex="0" aria-label="کارت اعتبار سازمانی ${escapeHtml(emp.full_name)}">
          <div class="emp-vcard-orb emp-vcard-orb-a" aria-hidden="true"></div>
          <div class="emp-vcard-orb emp-vcard-orb-b" aria-hidden="true"></div>
          <div class="emp-vcard-sheen" aria-hidden="true"></div>

          <div class="emp-vcard-top">
            <div class="emp-vcard-holder">
              <div class="emp-vcard-kicker">شناسه اعتبار سازمانی</div>
              <div class="emp-vcard-name">${escapeHtml(emp.full_name)}</div>
            </div>
            <div class="emp-vcard-badges">
              <span class="emp-vcard-chip-wrap" aria-hidden="true">
                <svg width="34" height="24" viewBox="0 0 36 26" fill="none">
                  <rect x="0.75" y="0.75" width="34.5" height="24.5" rx="5.25" fill="url(#empChipGrad)" stroke="rgba(255,255,255,0.45)" stroke-width="1"/>
                  <path d="M12 1V25M24 1V25M1 9H12M24 9H35M1 17H12M24 17H35M12 13H24" stroke="rgba(90,62,12,0.38)" stroke-width="1"/>
                  <defs>
                    <linearGradient id="empChipGrad" x1="0" y1="0" x2="36" y2="26" gradientUnits="userSpaceOnUse">
                      <stop stop-color="#fef3c7"/>
                      <stop offset="0.52" stop-color="#eab308"/>
                      <stop offset="1" stop-color="#ca8a04"/>
                    </linearGradient>
                  </defs>
                </svg>
              </span>
              <span class="emp-vcard-status ${emp.status === 'active' ? 'is-active' : 'is-suspended'}">
                <span class="emp-vcard-dot"></span>${emp.status === 'active' ? 'فعال' : 'تعلیق'}
              </span>
            </div>
          </div>

          <div class="emp-vcard-avail-box">
            <div class="emp-vcard-avail-label">اعتبار قابل استفاده</div>
            <div class="emp-vcard-avail-val tnum">${formatToman(sum.total_available_toman)}</div>
          </div>

          <div class="emp-vcard-number-row">
            <div class="emp-vcard-num-meta">
              <span class="emp-vcard-kicker">شناسه اصلی ۱۶ رقمی (داخلی)</span>
              <div class="vcard-num emp-vcard-num">${escapeHtml(toFa(cardId))}</div>
            </div>
            <div class="emp-vcard-actions">
              <button type="button" class="emp-vcard-icon-btn" data-action="toggle-card-mask" title="${state.showCardUnmasked ? 'مخفی‌سازی شماره' : 'نمایش شماره'}" aria-label="نمایش یا مخفی‌سازی شماره">${icon('eye', 'icon-sm')}</button>
              <button type="button" class="emp-vcard-icon-btn" data-action="copy-text" data-value="${escapeHtml(emp.rasa_id)}" data-label="شناسه ۱۶ رقمی" title="کپی شناسه" aria-label="کپی شناسه">${icon('copy', 'icon-sm')}</button>
            </div>
          </div>

          <div class="emp-vcard-foot">
            <div class="emp-vcard-foot-meta">
              <span>سقف کل: <strong class="tnum">${formatToman(emp.total_limit_toman)}</strong></span>
              <span>انقضا: <strong class="tnum">${escapeHtml(toFa(emp.valid_until))}</strong></span>
            </div>
            <div class="emp-vcard-meter" title="میزان مصرف دوره: ${toFa(pct)}٪">
              <div class="emp-vcard-meter-fill" style="width:${availPct}%;"></div>
            </div>
          </div>
        </div>
      </div>

      <div class="col-span-7">
        <div class="card emp-share-card" style="height:100%;">
          <div class="card-head">
            <div>
              <h3 class="card-title">تفکیک سهمیه اعتبار نزد تامین‌کنندگان مجاز</h3>
              <p class="card-subtitle">مجموع سهمیه‌ها هرگز از سقف مصوب کل (${formatToman(sum.total_limit_toman)}) تجاوز نمی‌کند.</p>
            </div>
          </div>
          <div class="table-wrap">
            <table class="table emp-share-table">
              <thead>
                <tr>
                  <th>تامین‌کننده</th>
                  <th>سهم مصوب</th>
                  <th>مصرف + رزرو</th>
                  <th>مانده قابل استفاده</th>
                  <th>عملیات</th>
                </tr>
              </thead>
              <tbody class="tnum">
                ${data.shares.map((s) => {
                  const sAlloc = Number(s.allocated_toman || 0);
                  const sUsed = Number(s.used_toman || 0) + Number(s.reserved_toman || 0);
                  const sPct = sAlloc > 0 ? Math.min(100, Math.round((sUsed / sAlloc) * 100)) : 0;
                  return `
                    <tr>
                      <td>
                        <div class="emp-prov-cell">
                          <span class="emp-prov-dot" style="background:${escapeHtml(s.color_hex)};box-shadow:0 0 0 3px ${escapeHtml(s.color_hex)}22;"></span>
                          <div class="emp-prov-meta">
                            <span class="fw-700">${escapeHtml(s.provider_name)}</span>
                            <div class="emp-prov-bar"><span style="width:${sPct}%;background:${escapeHtml(s.color_hex)};"></span></div>
                          </div>
                        </div>
                      </td>
                      <td>${formatToman(s.allocated_toman)}</td>
                      <td class="text-muted">${formatToman(sUsed)}</td>
                      <td class="fw-700 text-success">${formatToman(s.available_toman)}</td>
                      <td>
                        <button type="button" class="btn btn-sm btn-soft-primary emp-issue-btn" ${emp.status !== 'active' || s.available_toman < 100000 ? 'disabled' : ''}
                          data-action="open-purchase-modal" data-provider-id="${escapeHtml(s.provider_id)}">
                          صدور مجوز
                        </button>
                      </td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>

    <div class="card emp-tx-card">
      <div class="card-head">
        <div>
          <h3 class="card-title">آخرین تراکنش‌ها و وضعیت چرخه اعتبار</h3>
        </div>
        <button type="button" class="btn btn-sm btn-outline" data-action="emp-tab" data-tab="transactions">مشاهده همه</button>
      </div>
      <div class="table-wrap">
        <table class="table emp-tx-table">
          <thead>
            <tr>
              <th>شناسه</th>
              <th>تامین‌کننده</th>
              <th>پذیرنده</th>
              <th>مبلغ</th>
              <th>تاریخ</th>
              <th>وضعیت</th>
            </tr>
          </thead>
          <tbody class="tnum">
            ${data.transactions.slice(0, 5).map((tx) => {
              const st = TX_STATE_MAP[tx.state] || { label: tx.state, cls: 'badge-neutral' };
              return `
                <tr>
                  <td><bdi dir="ltr" class="id-ltr text-xs text-muted">${escapeHtml(toFa(tx.id))}</bdi></td>
                  <td>${escapeHtml(tx.provider_name)}</td>
                  <td class="fw-700">${escapeHtml(tx.merchant_name)}</td>
                  <td class="fw-700">${formatExactToman(tx.amount_toman)}</td>
                  <td class="text-xs text-muted">${formatDateTimeFa(tx.created_at)}</td>
                  <td>${badge(st.label, st.cls)}</td>
                </tr>
              `;
            }).join('') || '<tr><td colspan="6" class="text-muted" style="text-align:center;padding:24px;">تراکنشی ثبت نشده است.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderProviders(data) {
  const emp = data.employee;
  return `
    <div class="grid-3">
      ${data.shares.map((s) => {
        const pct = s.allocated_toman > 0 ? Math.round(((s.used_toman + s.reserved_toman) / s.allocated_toman) * 100) : 0;
        return `
          <div class="card card-pad stack" style="justify-content:space-between;">
            <div class="stack">
              <div class="row-between">
                <div class="row">
                  <div style="width:40px;height:40px;border-radius:11px;background:${escapeHtml(s.color_hex)};color:#fff;display:flex;align-items:center;justify-content:center;font-weight:800;">
                    ${escapeHtml(s.provider_code.slice(0, 2))}
                  </div>
                  <div>
                    <div class="fw-700">${escapeHtml(s.provider_name)}</div>
                    <div class="text-xs mono text-muted">${escapeHtml(s.provider_code)}</div>
                  </div>
                </div>
                ${badge(s.alias_status === 'active' ? 'متصل' : 'غیرفعال', s.alias_status === 'active' ? 'badge-success' : 'badge-danger')}
              </div>

              <p class="text-xs text-muted" style="margin:0;line-height:1.7;">${escapeHtml(s.description)}</p>

              <div class="grid-3" style="background:var(--surface-alt);border:1px solid var(--border);border-radius:11px;padding:10px;text-align:center;gap:8px;">
                <div>
                  <div class="text-xs text-muted">سهمیه</div>
                  <div class="fw-700 text-xs tnum" style="margin-top:2px;">${formatToman(s.allocated_toman)}</div>
                </div>
                <div>
                  <div class="text-xs text-muted">مصرف/رزرو</div>
                  <div class="fw-700 text-xs text-warning tnum" style="margin-top:2px;">${formatToman(s.used_toman + s.reserved_toman)}</div>
                </div>
                <div>
                  <div class="text-xs text-muted">مانده</div>
                  <div class="fw-700 text-xs text-success tnum" style="margin-top:2px;">${formatToman(s.available_toman)}</div>
                </div>
              </div>

              <div>
                <div class="row-between text-xs text-muted" style="margin-bottom:4px;">
                  <span>نرخ بهره‌برداری سهمیه</span>
                  <span class="tnum">${toFa(pct)}٪</span>
                </div>
                <div class="progress"><div class="progress-bar" style="width:${pct}%;background:${escapeHtml(s.color_hex)};"></div></div>
              </div>

              <div class="text-xs text-muted">
                <div>کارمزد: <strong class="tnum">${toFa((s.fee_bps / 100).toFixed(2))}٪</strong> · تحویل اجباری: <strong>${s.requires_delivery_confirm ? 'بله (Deliver)' : 'خیر'}</strong></div>
                <div style="margin-top:3px;">شناسه مستعار: <span class="mono fw-700">${escapeHtml(s.alias_id)}</span></div>
              </div>
            </div>

            <button type="button" class="btn btn-primary btn-full" ${emp.status !== 'active' || s.available_toman < 100000 ? 'disabled' : ''}
              data-action="open-purchase-modal" data-provider-id="${escapeHtml(s.provider_id)}">
              ${icon('shop', 'icon-sm')} صدور مجوز و شروع جریان خرید
            </button>
          </div>
        `;
      }).join('')}
    </div>
  `;
}

function renderTransactions(state, data) {
  const filter = state.empTxFilter || 'all';
  const rows = data.transactions.filter((t) => filter === 'all' || t.provider_id === filter);

  return `
    <div class="card">
      <div class="toolbar">
        <div class="pills">
          ${[
            { id: 'all', label: 'همه تامین‌کنندگان' },
            { id: 'tara', label: 'تارا' },
            { id: 'digipay', label: 'دیجی‌پی' },
            { id: 'nesiba', label: 'نسیبا' },
          ].map((f) => `
            <button type="button" class="pill ${filter === f.id ? 'active' : ''}" data-action="emp-tx-filter" data-filter="${f.id}">${f.label}</button>
          `).join('')}
        </div>
        <span class="text-xs text-muted tnum">تعداد: ${toFa(rows.length)} تراکنش</span>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>شناسه</th>
              <th>تامین‌کننده</th>
              <th>پذیرنده</th>
              <th>مبلغ / کارمزد</th>
              <th>وضعیت چرخه</th>
              <th>تیکت / رهگیری</th>
              <th>عملیات چرخه عمر</th>
            </tr>
          </thead>
          <tbody class="tnum">
            ${rows.map((tx) => {
              const st = TX_STATE_MAP[tx.state] || { label: tx.state, cls: 'badge-neutral' };
              const canVerify = tx.state === 'RESERVED' || tx.state === 'AUTHORIZED';
              const canDeliver = tx.provider_id === 'digipay' && tx.state === 'VERIFIED';
              const canRefund = tx.state === 'RESERVED' || tx.state === 'VERIFIED' || tx.state === 'DELIVERED';
              return `
                <tr>
                  <td class="mono text-xs">${escapeHtml(tx.id)}</td>
                  <td>${escapeHtml(tx.provider_name)}</td>
                  <td>
                    <div class="fw-700">${escapeHtml(tx.merchant_name)}</div>
                    <div class="text-xs text-muted">${formatDateTimeFa(tx.created_at)}</div>
                  </td>
                  <td>
                    <div class="fw-700">${formatExactToman(tx.amount_toman)}</div>
                    <div class="text-xs text-muted">کارمزد: ${formatExactToman(tx.fee_toman)}</div>
                  </td>
                  <td>${badge(st.label, st.cls)}</td>
                  <td class="mono text-xs">
                    <div>${escapeHtml(tx.provider_ticket || '—')}</div>
                    <div class="text-muted">${escapeHtml(tx.provider_trace_id || '')}</div>
                  </td>
                  <td>
                    <div class="table-actions">
                      <button type="button" class="btn btn-sm btn-outline" data-action="view-tx-detail" data-tx-id="${escapeHtml(tx.id)}">جزئیات</button>
                      ${canVerify ? `<button type="button" class="btn btn-sm btn-success" data-action="tx-verify" data-tx-id="${escapeHtml(tx.id)}">Verify</button>` : ''}
                      ${canDeliver ? `<button type="button" class="btn btn-sm btn-primary" data-action="tx-deliver" data-tx-id="${escapeHtml(tx.id)}">Deliver</button>` : ''}
                      ${canRefund ? `<button type="button" class="btn btn-sm btn-soft-danger" data-action="tx-refund" data-tx-id="${escapeHtml(tx.id)}">${tx.state === 'RESERVED' ? 'آزادسازی' : 'مرجوعی'}</button>` : ''}
                    </div>
                  </td>
                </tr>
              `;
            }).join('') || '<tr><td colspan="7" class="text-muted" style="text-align:center;padding:28px;">موردی یافت نشد.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderInstallments(data) {
  const emp = data.employee;
  return `
    <div class="stack">
      <div class="banner banner-info">
        ${icon('info')}
        <div>
          <strong>قاعده بازپرداخت و سقف اعتبار:</strong>
          ${emp.repayment_increases_limit
            ? 'در سیاست فعلی، بازپرداخت اقساط می‌تواند سقف قابل استفاده را بازیابی کند.'
            : 'طبق قرارداد فعلی سازمان، پرداخت هر قسط از مانده بدهی کسر می‌شود اما به تنهایی باعث افزایش مجدد سقف اعتبار قابل استفاده در دوره جاری نمی‌گردد.'}
          روش تسویه: <strong>${emp.settlement_mode === 'payroll_deduction' ? 'کسر مستقیم از حقوق' : 'پرداخت مستقیم توسط کارمند'}</strong>
        </div>
      </div>

      <div class="card">
        <div class="table-wrap">
          <table class="table">
            <thead>
              <tr>
                <th>تامین‌کننده</th>
                <th>تراکنش مرجع</th>
                <th>شماره قسط</th>
                <th>مبلغ قسط</th>
                <th>سررسید</th>
                <th>شیوه تسویه</th>
                <th>وضعیت</th>
              </tr>
            </thead>
            <tbody class="tnum">
              ${data.installments.map((ins) => `
                <tr>
                  <td class="fw-700">${escapeHtml(ins.provider_name)}</td>
                  <td class="mono text-xs">${escapeHtml(ins.tx_id)}</td>
                  <td>قسط ${toFa(ins.installment_no)} از ${toFa(ins.installment_total)}</td>
                  <td class="fw-700">${formatExactToman(ins.amount_toman)}</td>
                  <td>${escapeHtml(ins.due_date)}</td>
                  <td class="text-xs">${ins.settlement_mode === 'payroll_deduction' ? 'کسر از حقوق' : 'پرداخت مستقیم'}</td>
                  <td>${badge(ins.status === 'paid' ? 'تسویه‌شده' : 'در انتظار سررسید', ins.status === 'paid' ? 'badge-success' : 'badge-warning')}</td>
                </tr>
              `).join('') || '<tr><td colspan="7" class="text-muted" style="text-align:center;padding:24px;">قسطی ثبت نشده است.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

function renderPrivacy(data) {
  return `
    <div class="stack">
      <div class="card card-pad stack">
        <div>
          <h3 class="card-title">مدیریت شناسه‌های مستعار اختصاصی هر تامین‌کننده</h3>
          <p class="card-subtitle">برای جلوگیری از ردیابی متقابل، هر تامین‌کننده یک شناسه مستعار تصادفی، غیرقابل‌حدس و قابل ابطال دریافت می‌کند.</p>
        </div>
        <div class="grid-3">
          ${data.shares.map((s) => `
            <div style="border:1px solid var(--border);border-radius:14px;padding:15px;background:var(--surface-alt);" class="stack-sm">
              <div class="row-between">
                <span class="fw-700">${escapeHtml(s.provider_name)}</span>
                ${badge(s.alias_status === 'active' ? 'ایزوله و فعال' : 'باطل‌شده', s.alias_status === 'active' ? 'badge-success' : 'badge-danger')}
              </div>
              <div class="mono" style="background:var(--surface);border:1px solid var(--border-strong);border-radius:9px;padding:10px;text-align:center;font-weight:700;font-size:12.5px;">
                ${escapeHtml(s.alias_id)}
              </div>
              <button type="button" class="btn btn-outline btn-sm btn-full" ${data.employee.status !== 'active' ? 'disabled' : ''}
                data-action="rotate-alias" data-provider-id="${escapeHtml(s.provider_id)}">
                ${icon('refresh', 'icon-sm')} ابطال و صدور شناسه جدید
              </button>
            </div>
          `).join('')}
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <h3 class="card-title">ماتریس تفکیک محل نگهداری و تبادل داده‌ها</h3>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead>
              <tr>
                <th>دسته اطلاعات</th>
                <th>محل نگهداری</th>
                <th>سیاست حفاظت و تبادل</th>
              </tr>
            </thead>
            <tbody>
              <tr><td class="fw-700">نام، کد ملی و شماره موبایل</td><td><span class="badge badge-primary">صرفاً سامانه سازمان</span></td><td class="text-sm text-muted">رمزنگاری‌شده در پایگاه داده؛ عدم ارسال در استعلام استاندارد تامین‌کننده</td></tr>
              <tr><td class="fw-700">شناسه ۱۶ رقمی داخلی</td><td><span class="badge badge-primary">صرفاً سامانه سازمان</span></td><td class="text-sm text-muted">مستقل از داده‌های هویتی؛ غیرمجاز به عنوان رمز عبور یا توکن خرید</td></tr>
              <tr><td class="fw-700">شناسه مستعار تامین‌کننده</td><td>سازمان و همان تامین‌کننده</td><td class="text-sm text-muted">مجزا بین تارا، دیجی‌پی و نسیبا؛ قابل ابطال فوری</td></tr>
              <tr><td class="fw-700">سقف، مانده سهمیه و مدت</td><td>سازمان و همان تامین‌کننده</td><td class="text-sm text-muted">کنترل‌شده در دفتر مرکزی سازمان بر اساس سیاست مصوب</td></tr>
              <tr><td class="fw-700">شناسه و مبلغ تراکنش</td><td>سازمان و تامین‌کننده</td><td class="text-sm text-muted">جهت تطبیق مالی، رسیدگی به مغایرت و برنامه اقساط</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

function renderSupport(data) {
  return `
    <div class="grid-12">
      <div class="col-span-7">
        <div class="card card-pad">
          <h3 class="card-title">ثبت درخواست پیگیری مغایرت یا مرجوعی</h3>
          <p class="card-subtitle" style="margin-bottom:16px;">مورد ثبت‌شده مستقیماً وارد کارتابل تطبیق مالی می‌شود و در دفتر ممیزی قابل رهگیری است.</p>
          <form id="empDisputeForm" class="stack">
            <div class="grid-2">
              <div class="field">
                <label class="label" for="disputeProvider">تامین‌کننده</label>
                <select id="disputeProvider" class="select">
                  ${data.shares.map((s) => `<option value="${escapeHtml(s.provider_id)}">${escapeHtml(s.provider_name)}</option>`).join('')}
                </select>
              </div>
              <div class="field">
                <label class="label" for="disputeTxId">شناسه تراکنش (اختیاری)</label>
                <input id="disputeTxId" class="input mono" type="text" placeholder="TX-90471" />
              </div>
            </div>
            <div class="field">
              <label class="label" for="disputeReason">شرح دقیق مغایرت</label>
              <textarea id="disputeReason" class="textarea" required placeholder="شرح اختلاف مبلغ، تاخیر در آزادسازی مرجوعی یا مغایرت قسط..."></textarea>
            </div>
            <div>
              <button type="submit" class="btn btn-primary">ثبت و ارجاع به واحد مالی</button>
            </div>
          </form>
        </div>
      </div>
      <div class="col-span-5">
        <div class="card card-pad stack">
          <h3 class="card-title">روال آزادسازی اعتبار در لغو و مرجوعی</h3>
          <div class="text-sm text-muted" style="line-height:1.8;">
            <p style="margin:0 0 8px;">۱. پذیرنده درخواست ابطال یا مرجوعی را به تامین‌کننده (دیجی‌پی، تارا یا نسیبا) اعلام می‌کند.</p>
            <p style="margin:0 0 8px;">۲. تامین‌کننده رویداد امضاشده (HMAC-SHA256) را به وب‌هوک سازمان ارسال می‌نماید.</p>
            <p style="margin:0;">۳. اعتبار تنها پس از تایید امضا، زمان اعتبار و کنترل عدم تکرار (Idempotency) در دفتر مرکزی آزاد می‌شود.</p>
          </div>
        </div>
      </div>
    </div>
  `;
}

function renderEmployeeTickets(state) {
  const tickets = state.empTickets || [];
  const stLabels = { open: 'باز', in_progress: 'در حال بررسی', waiting_user: 'در انتظار پاسخ', resolved: 'حل‌شده', closed: 'بسته' };
  const stCls = { open: 'badge-danger', in_progress: 'badge-warning', waiting_user: 'badge-info', resolved: 'badge-success', closed: 'badge-neutral' };

  return `
    <div class="stack">
      <div class="grid-12">
        <div class="col-span-5">
          <form id="empNewTicketForm" class="card card-pad stack">
            <h3 class="card-title">ثبت تیکت جدید</h3>
            <div class="field"><label class="label">موضوع</label><input id="etSubj" class="input" required /></div>
            <div class="grid-2" style="gap:8px;">
              <div class="field">
                <label class="label">دسته</label>
                <select id="etCat" class="select">
                  <option value="credit">اعتبار و سهمیه</option>
                  <option value="installment">اقساط</option>
                  <option value="refund">مرجوعی و لغو</option>
                  <option value="general">عمومی</option>
                </select>
              </div>
              <div class="field">
                <label class="label">اولویت</label>
                <select id="etPrio" class="select">
                  <option value="normal">عادی</option>
                  <option value="high">فوری</option>
                  <option value="low">کم</option>
                </select>
              </div>
            </div>
            <div class="field"><label class="label">شرح درخواست</label><textarea id="etMsg" class="textarea" required></textarea></div>
            <button type="submit" class="btn btn-primary btn-full">${icon('send', 'icon-sm')} ثبت و ارسال</button>
          </form>
        </div>

        <div class="col-span-7">
          <div class="card">
            <div class="card-head">
              <h3 class="card-title">سابقه تیکت‌های من</h3>
              <span class="badge badge-info tnum">${toFa(tickets.length)} تیکت</span>
            </div>
            <div class="table-wrap">
              <table class="table">
                <thead><tr><th>کد</th><th>موضوع</th><th>وضعیت</th><th>آخرین تغییر</th><th>مشاهده</th></tr></thead>
                <tbody>
                  ${tickets.map((t) => `
                    <tr>
                      <td class="mono text-xs fw-700">${escapeHtml(t.id)}</td>
                      <td class="fw-700 text-xs">${escapeHtml(t.subject)}</td>
                      <td>${badge(stLabels[t.status] || t.status, stCls[t.status] || 'badge-neutral')}</td>
                      <td class="text-xs text-muted">${formatDateTimeFa(t.updated_at)}</td>
                      <td><button type="button" class="btn btn-sm btn-soft-primary" data-action="open-emp-ticket-modal" data-id="${escapeHtml(t.id)}">مشاهده / پاسخ</button></td>
                    </tr>
                  `).join('') || '<tr><td colspan="5" class="text-muted" style="text-align:center;padding:24px;">تیکتی ثبت نشده است.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;
}

function renderSessions(state) {
  const sessions = state.empSessions || [];
  const otherCount = sessions.filter((s) => !s.current).length;
  return `
    <div class="card">
      <div class="card-head">
        <div>
          <h3 class="card-title">مدیریت نشست‌های فعال حساب من</h3>
          <p class="card-subtitle">امکان ابطال فوری دستگاه‌های دیگر یا نشست‌های ناشناس در سرور.</p>
        </div>
        <div class="row" style="gap:8px;flex-wrap:wrap;">
          ${otherCount > 0 ? `<button type="button" class="btn btn-sm btn-soft-danger" data-action="revoke-emp-other-sessions">${icon('logout', 'icon-sm')} خروج از سایر دستگاه‌ها (${toFa(otherCount)})</button>` : ''}
          <button type="button" class="btn btn-sm btn-outline" data-action="reload-emp-sessions">${icon('refresh', 'icon-sm')} به‌روزرسانی</button>
        </div>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>شناسه نشست</th>
              <th>آدرس IP</th>
              <th>مرورگر / کلاینت</th>
              <th>آخرین فعالیت</th>
              <th>وضعیت</th>
              <th>عملیات</th>
            </tr>
          </thead>
          <tbody>
            ${sessions.map((s) => `
              <tr>
                <td class="mono text-xs">${escapeHtml(s.id)}</td>
                <td class="mono text-xs">${escapeHtml(s.ip_address)}</td>
                <td class="text-xs text-muted truncate" style="max-width:220px;">${escapeHtml(s.user_agent)}</td>
                <td class="text-xs">${formatDateTimeFa(s.last_seen_at)}</td>
                <td>${s.current ? badge('نشست فعلی', 'badge-success') : badge('فعال', 'badge-info')}</td>
                <td>
                  ${s.current ? '<span class="text-xs text-muted">—</span>' : `<button type="button" class="btn btn-sm btn-soft-danger" data-action="revoke-emp-session" data-id="${escapeHtml(s.id)}">ابطال نشست</button>`}
                </td>
              </tr>
            `).join('') || '<tr><td colspan="6" class="text-muted" style="text-align:center;padding:24px;">نشست فعالی ثبت نشده است.</td></tr>'}
          </tbody>
        </table>
      </div>
    </div>
  `;
}
