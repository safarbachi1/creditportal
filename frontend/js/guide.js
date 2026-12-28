// Role-specific interactive Guide Drawer with inline SVG motion graphics.

import { icon } from './icons.js';
import { escapeHtml, ROLE_LABELS, toFa } from './utils.js';

function motionGraphic(kind) {
  if (kind === 'card') {
    return `
      <svg class="gd-svg" viewBox="0 0 220 96" fill="none" aria-hidden="true">
        <rect x="26" y="16" width="168" height="68" rx="12" fill="url(#gdGrad1)" class="gd-card-float"/>
        <rect x="42" y="30" width="26" height="18" rx="4" fill="#fde68a"/>
        <rect x="42" y="58" width="108" height="8" rx="4" fill="rgba(255,255,255,0.85)" class="gd-pulse-bar"/>
        <circle cx="174" cy="36" r="10" fill="#34d399" class="gd-ping-dot"/>
        <defs><linearGradient id="gdGrad1" x1="0" y1="0" x2="220" y2="96" gradientUnits="userSpaceOnUse"><stop stop-color="#0f766e"/><stop offset="1" stop-color="#059669"/></linearGradient></defs>
      </svg>`;
  }
  if (kind === 'shop') {
    return `
      <svg class="gd-svg" viewBox="0 0 220 96" fill="none" aria-hidden="true">
        <rect x="18" y="22" width="52" height="52" rx="10" fill="#e0f2fe" stroke="#0284c7" stroke-width="1.5" class="gd-seq-1"/>
        <rect x="84" y="22" width="52" height="52" rx="10" fill="#ecfdf5" stroke="#059669" stroke-width="1.5" class="gd-seq-2"/>
        <rect x="150" y="22" width="52" height="52" rx="10" fill="#eef2ff" stroke="#4f46e5" stroke-width="1.5" class="gd-seq-3"/>
        <path d="M70 48h14M136 48h14" stroke="#0d9488" stroke-width="2" stroke-dasharray="4 3" class="gd-dash-move"/>
        <circle cx="44" cy="48" r="8" fill="#0284c7"/><circle cx="110" cy="48" r="8" fill="#059669"/><circle cx="176" cy="48" r="8" fill="#4f46e5"/>
      </svg>`;
  }
  if (kind === 'ledger') {
    return `
      <svg class="gd-svg" viewBox="0 0 220 96" fill="none" aria-hidden="true">
        <rect x="28" y="18" width="164" height="60" rx="10" fill="var(--surface)" stroke="#0d9488" stroke-width="1.5"/>
        <rect x="44" y="30" width="90" height="7" rx="3.5" fill="#cbd5e1"/>
        <rect x="44" y="45" width="132" height="7" rx="3.5" fill="#a7f3d0" class="gd-pulse-bar"/>
        <rect x="44" y="60" width="110" height="7" rx="3.5" fill="#99e2d8"/>
        <circle cx="174" cy="33" r="5" fill="#059669" class="gd-ping-dot"/>
      </svg>`;
  }
  if (kind === 'org') {
    return `
      <svg class="gd-svg" viewBox="0 0 220 96" fill="none" aria-hidden="true">
        <path d="M110 34v14M58 48h104M58 48v12M110 48v12M162 48v12" stroke="#0d9488" stroke-width="2"/>
        <rect x="78" y="12" width="64" height="22" rx="6" fill="#047857"/>
        <rect x="34" y="60" width="48" height="22" rx="6" fill="#d1fae5" stroke="#059669" class="gd-seq-1"/>
        <rect x="86" y="60" width="48" height="22" rx="6" fill="#e0f2fe" stroke="#0284c7" class="gd-seq-2"/>
        <rect x="138" y="60" width="48" height="22" rx="6" fill="#d1fae5" stroke="#059669" class="gd-seq-3"/>
      </svg>`;
  }
  if (kind === 'shield') {
    return `
      <svg class="gd-svg" viewBox="0 0 220 96" fill="none" aria-hidden="true">
        <rect x="26" y="34" width="44" height="28" rx="7" fill="#ecfdf5" stroke="#059669" stroke-width="1.5" class="gd-seq-1"/>
        <rect x="88" y="34" width="44" height="28" rx="7" fill="#ecfdf5" stroke="#059669" stroke-width="1.5" class="gd-seq-2"/>
        <rect x="150" y="34" width="44" height="28" rx="7" fill="#ecfdf5" stroke="#059669" stroke-width="1.5" class="gd-seq-3"/>
        <path d="M70 48h18M132 48h18" stroke="#047857" stroke-width="2.5" stroke-dasharray="4 3" class="gd-dash-move"/>
        <path d="M103 48l5 5 10-10" stroke="#047857" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>`;
  }
  return `
    <svg class="gd-svg" viewBox="0 0 220 96" fill="none" aria-hidden="true">
      <rect x="34" y="20" width="152" height="56" rx="12" fill="var(--primary-soft)" stroke="#0d9488" stroke-width="1.5"/>
      <rect x="52" y="34" width="84" height="8" rx="4" fill="#0d9488" class="gd-pulse-bar"/>
      <rect x="52" y="50" width="116" height="7" rx="3.5" fill="#99e2d8"/>
      <circle cx="164" cy="38" r="8" fill="#059669" class="gd-ping-dot"/>
    </svg>`;
}

export function getGuideConfig(state) {
  const portal = state.portal;
  const user = state.user;
  const perms = new Set(user?.permissions || []);

  if (portal === 'employee') {
    return {
      roleTitle: 'راهنمای نقش کارکنان',
      roleSummary: 'دسترسی امن به اعتبار رفاهی، خرید از تامین‌کنندگان، مدیریت اقساط و پیگیری تیکت‌ها.',
      steps: [
        { tab: 'overview', portal: 'employee', title: 'داشبورد و مشاهده اعتبار', desc: 'پس از ورود با OTP، مانده قابل استفاده، بدهی جاری، سررسید بعدی و شناسه ۱۶ رقمی داخلی را اینجا بررسی کنید.', graphic: 'card' },
        { tab: 'providers', portal: 'employee', title: 'انتخاب تامین‌کننده و خرید', desc: 'سهمیه مجاز نزد دیجی‌پی، تارا و نسیبا را ببینید و مجوز خرید یا بارکد حضوری صادر کنید.', graphic: 'shop' },
        { tab: 'transactions', portal: 'employee', title: 'چرخه تراکنش و تایید تحویل', desc: 'وضعیت رزرو، تایید (Verify)، اعلام تحویل (Deliver در دیجی‌پی) و مرجوعی‌ها را لحظه‌ای دنبال کنید.', graphic: 'ledger' },
        { tab: 'installments', portal: 'employee', title: 'اقساط و سررسیدها', desc: 'جدول کامل اقساط کسر از حقوق یا پرداخت مستقیم همراه با تاریخ سررسید نمایش داده می‌شود.', graphic: 'ledger' },
        { tab: 'tickets', portal: 'employee', title: 'تیکت‌های من و پشتیبانی', desc: 'سابقه تیکت‌های پشتیبانی و پاسخ کارشناسان در همین بخش نگهداری می‌شود.', graphic: 'default' },
      ],
    };
  }

  if (portal === 'admin') {
    const roleName = ROLE_LABELS[user?.role] || user?.role || 'مدیر';
    const rawSteps = [
      { tab: 'dashboard', perm: 'dashboard:read', title: 'داشبورد و شاخص‌ها', desc: 'روند ماهانه مصرف، سهم تامین‌کنندگان، مغایرت‌های باز و وضعیت فعال‌سازی کارکنان را پایش کنید.', graphic: 'card' },
      { tab: 'org_chart', perm: 'employees:read', title: 'چارت سازمانی و همگام‌سازی', desc: 'معاونت‌ها و واحدها را به‌صورت درختی مدیریت کنید؛ تغییر نام واحد در کل سامانه اعمال می‌شود.', graphic: 'org' },
      { tab: 'employees', perm: 'employees:read', title: 'کارکنان و سهمیه‌بندی', desc: 'درخواست‌های عضویت جدید را تایید، شناسه ۱۶ رقمی صادر و سقف هر تامین‌کننده را تعیین کنید.', graphic: 'org' },
      { tab: 'ledger', perm: 'ledger:read', title: 'دفتر مرکزی اعتبار', desc: 'ثبت‌های غیرقابل‌تغییر تخصیص، رزرو، مصرف، آزادسازی و بازپرداخت با کنترل کلید یکتا.', graphic: 'ledger' },
      { tab: 'reconciliation', perm: 'reconciliation:read', title: 'تطبیق مالی و مغایرت‌ها', desc: 'اختلاف مبالغ سازمان با گزارش تامین‌کنندگان را بررسی، بسته‌بندی و خروجی CSV دریافت کنید.', graphic: 'shop' },
      { tab: 'payroll', perm: 'payroll:read', title: 'کسر از حقوق و تسویه', desc: 'لیست اقساط دوره را دریافت کرده و پس از تایید، بسته تسویه گروهی ثبت نمایید.', graphic: 'ledger' },
      { tab: 'support_admin', perm: 'support:manage', title: 'پشتیبانی و پایگاه دانش', desc: 'به تیکت‌های ارجاع‌شده پاسخ دهید و پرسش‌های متداول عمومی را مدیریت کنید.', graphic: 'default' },
      { tab: 'sms_notifications', perm: 'sms:manage', title: 'پیامک، یادآور و اعلان', desc: 'تنظیم درگاه کاوه‌نگار و ملی‌پیامک، الگوهای پترن، یادآور اقساط و اعلان‌های درون‌پنلی.', graphic: 'default' },
      { tab: 'sessions_admin', perm: 'sessions:read', title: 'مدیریت نشست‌ها', desc: 'مشاهده دستگاه‌های فعال کل سامانه، ابطال نشست یک کاربر یا بستن سایر نشست‌ها.', graphic: 'shield' },
      { tab: 'audit', perm: 'audit:read', title: 'ممیزی و امنیت زنجیره', desc: 'کنترل تمامیت زنجیره SHA-256 و ماتریس ASVS/STRIDE.', graphic: 'shield' },
    ];
    const filtered = rawSteps.filter((s) => !s.perm || perms.has(s.perm));
    return {
      roleTitle: `راهنمای نقش: ${roleName}`,
      roleSummary: 'آشنایی گام‌به‌گام با ماژول‌های مجاز این نقش و نحوه پیگیری اعلان‌های عددی کنار منوها.',
      steps: filtered.length ? filtered : [{ tab: 'dashboard', title: 'داشبورد', desc: 'نمایش وضعیت کلی سامانه.', graphic: 'card' }],
    };
  }

  if (portal === 'sandbox') {
    return {
      roleTitle: 'راهنمای درگاه API تامین‌کنندگان',
      roleSummary: 'آزمون امضای HMAC-SHA256، پنجره زمانی ضدتکرار و بررسی قرارداد پروتکل‌های اتصال.',
      steps: [
        { tab: 'inquiry', portal: 'sandbox', title: 'آزمون استعلام اعتبار', desc: 'درخواست معتبر، کلید تکراری، امضای نامعتبر و زمان منقضی را مستقیماً تست کنید.', graphic: 'shield' },
        { tab: 'digipay', portal: 'sandbox', title: 'پروتکل دیجی‌پی', desc: 'چرخه oauth/token → tickets → callback → verify → deliver → refunds.', graphic: 'shop' },
        { tab: 'tara', portal: 'sandbox', title: 'پروتکل تارا', desc: 'چرخه access/token → clubGroups → purchase → verify → trace → reverse.', graphic: 'shop' },
        { tab: 'nesiba', portal: 'sandbox', title: 'پروتکل نسیبا', desc: 'چرخه verify-alias → reserve → confirm → release بدون انتقال داده هویتی.', graphic: 'shield' },
        { tab: 'openapi', portal: 'sandbox', title: 'OpenAPI 3.0.3', desc: 'مشخصات استاندارد جهت اتصال اپلیکیشن موبایل و سرویس‌های همکار.', graphic: 'ledger' },
      ],
    };
  }

  return {
    roleTitle: 'راهنمای درگاه رفاهی سازمان',
    roleSummary: 'معرفی سریع نحوه ورود کارکنان، استفاده از اعتبار خرید و دسترسی مدیران.',
    steps: [
      { portal: 'login-employee', title: 'ورود کارکنان', desc: 'با شناسه رسا، کد ملی یا موبایل و دریافت کد یکبار مصرف (OTP) وارد کارتابل شوید.', graphic: 'card' },
      { portal: 'login-admin', title: 'ورود مدیران', desc: 'احراز هویت دوعاملی (رمز عبور + TOTP) برای مدیریت چارت، کارکنان، تطبیق و امنیت.', graphic: 'shield' },
      { portal: 'sandbox', title: 'درگاه API تامین‌کنندگان', desc: 'آزمون زنده استعلام شناسه مستعار و بررسی پروتکل‌های دیجی‌پی، تارا و نسیبا.', graphic: 'shop' },
    ],
  };
}

export function renderRoleGuideDrawer(state) {
  if (!state.guideOpen) return '';
  const cfg = getGuideConfig(state);
  const steps = cfg.steps || [];
  const idx = Math.max(0, Math.min(steps.length - 1, Number(state.guideStep || 0)));
  const cur = steps[idx] || steps[0];

  return `
    <aside class="guide-drawer" aria-label="راهنمای نقش">
      <div class="gd-head">
        <div>
          <div class="gd-title">${icon('bookOpen', 'icon-sm')} <span>${escapeHtml(cfg.roleTitle)}</span></div>
          <div class="gd-sub">${escapeHtml(cfg.roleSummary)}</div>
        </div>
        <button type="button" class="btn btn-sm btn-ghost-dark" data-action="toggle-guide-drawer" aria-label="بستن راهنما">${icon('x', 'icon-sm')}</button>
      </div>

      <div class="gd-progress">
        <div class="gd-progress-bar" style="width:${Math.round(((idx + 1) / Math.max(1, steps.length)) * 100)}%;"></div>
      </div>

      <div class="gd-body">
        <div class="gd-stage">
          ${motionGraphic(cur.graphic)}
          <div class="gd-step-meta">
            <span class="badge badge-primary tnum">گام ${toFa(idx + 1)} از ${toFa(steps.length)}</span>
            ${cur.tab ? `<button type="button" class="btn btn-sm btn-soft-primary" data-action="guide-jump" data-idx="${idx}">رفتن به بخش</button>` : ''}
          </div>
          <h3 class="gd-step-title">${escapeHtml(cur.title)}</h3>
          <p class="gd-step-desc">${escapeHtml(cur.desc)}</p>
        </div>

        <div class="gd-list">
          ${steps.map((s, i) => `
            <button type="button" class="gd-list-item ${i === idx ? 'active' : i < idx ? 'done' : ''}" data-action="guide-set-step" data-idx="${i}">
              <span class="gd-item-num">${i < idx ? icon('check', 'icon-sm') : toFa(i + 1)}</span>
              <span class="truncate">${escapeHtml(s.title)}</span>
            </button>
          `).join('')}
        </div>
      </div>

      <div class="gd-foot">
        <button type="button" class="btn btn-sm btn-outline" data-action="guide-prev" ${idx === 0 ? 'disabled' : ''}>قبلی</button>
        <button type="button" class="btn btn-sm ${state.guideAuto ? 'btn-soft-warn' : 'btn-soft-primary'}" data-action="guide-toggle-auto">
          ${icon(state.guideAuto ? 'pause' : 'play', 'icon-sm')} ${state.guideAuto ? 'توقف' : 'پخش'}
        </button>
        <button type="button" class="btn btn-sm btn-primary" data-action="guide-next" ${idx === steps.length - 1 ? 'disabled' : ''}>بعدی</button>
      </div>
    </aside>
  `;
}
