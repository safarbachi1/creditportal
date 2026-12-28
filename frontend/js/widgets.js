// Global floating Support widget ("ارجاع به کارشناس"), circular Scroll-Progress Ring,
// compact Accessibility toolbar (matching reference design), and Notification Bell.

import { renderRoleGuideDrawer } from './guide.js';
import { icon } from './icons.js';
import { escapeHtml, formatDateTimeFa, toFa } from './utils.js';

export function renderNotifBell(state) {
  if (!state.user) return '';
  const unread = state.notifUnread || 0;
  const items = state.notifications || [];
  return `
    <button type="button" class="notif-btn" data-action="toggle-notif-menu" aria-label="اعلان‌ها">
      ${icon('bell', 'icon-sm')}
      ${unread > 0 ? `<span class="notif-badge tnum">${toFa(unread)}</span>` : ''}
    </button>
    ${state.notifOpen ? `
      <div class="notif-panel">
        <div class="notif-head">
          <span class="fw-700 text-sm">اعلان‌ها (${toFa(unread)})</span>
          ${unread > 0 ? `<button type="button" class="btn btn-sm btn-outline" data-action="notif-read-all">خواندن همه</button>` : ''}
        </div>
        <div class="notif-list">
          ${items.length ? items.slice(0, 12).map((n) => `
            <div class="notif-item ${n.is_read ? '' : 'unread'}" data-action="notif-read" data-id="${escapeHtml(n.id)}">
              <div class="row-between">
                <span class="fw-700 text-xs">${escapeHtml(n.title)}</span>
                <span class="badge ${n.severity === 'danger' ? 'badge-danger' : n.severity === 'warning' ? 'badge-warning' : n.severity === 'success' ? 'badge-success' : 'badge-info'}" style="font-size:10px;padding:1px 6px;">${escapeHtml(n.category)}</span>
              </div>
              <div class="text-xs text-muted" style="margin-top:3px;">${escapeHtml(n.body)}</div>
              <div class="text-xs" style="color:var(--text-soft);margin-top:4px;">${formatDateTimeFa(n.created_at)}</div>
            </div>
          `).join('') : '<div class="text-xs text-muted" style="padding:20px;text-align:center;">اعلانی وجود ندارد.</div>'}
        </div>
      </div>
    ` : ''}
  `;
}

export function renderFloatingWidgets(state) {
  const cfg = state.supportPublic?.settings || {};
  const faqs = state.supportPublic?.quick_faqs || [];
  const messages = state.supportChat || [];
  const showEscalate = state.supportMode === 'escalate';
  const a11y = state.a11y;
  const inWs = state.portal === 'admin' || state.portal === 'employee' || state.portal === 'sandbox';
  const wsCls = inWs ? 'fab-in-workspace' : '';

  const pct = Math.max(0, Math.min(100, Math.round(state.scrollPct || 0)));
  const r = 18;
  const circ = 2 * Math.PI * r;
  const offset = circ - (pct / 100) * circ;

  return `
    ${inWs ? `
      <!-- Sticky Floating Mobile Menu Button (stays pinned while scrolling on phones/tablets) -->
      <button type="button" id="mobileFloatingMenuBtn" class="mobile-float-menu-btn" data-action="toggle-sidebar" aria-label="باز کردن منوی سامانه" title="منو">
        ${icon('menu', 'icon-sm')}
        <span>منو</span>
      </button>
    ` : ''}

    <!-- Vertical Pill Dock (Right edge on public pages, dedicated right gutter inside dashboards) -->
    <div class="fab-stack fab-right ${wsCls}" aria-label="ابزارهای پشتیبانی و پیمایش">
      <div class="fab-dock">
        <button type="button" class="dock-btn dock-btn-chat" data-action="toggle-support-widget" title="پاسخگوی پشتیبانی" aria-label="پشتیبانی">
          ${state.supportOpen && !showEscalate ? icon('x', 'icon-sm') : icon('chatDots')}
        </button>

        <button type="button" class="dock-btn dock-btn-call" data-action="support-open-escalate" title="ارجاع به کارشناس / ثبت تیکت" aria-label="ارجاع به کارشناس">
          ${state.supportOpen && showEscalate ? icon('x', 'icon-sm') : icon('phone', 'icon-sm')}
        </button>

        <button type="button" class="dock-btn dock-btn-scroll scroll-ring-btn" data-action="scroll-top" title="پرش به بالای صفحه (${toFa(pct)}٪)" aria-label="پرش به بالای صفحه">
          <svg class="scroll-ring-svg" viewBox="0 0 40 40" aria-hidden="true">
            <circle class="scroll-ring-track" cx="20" cy="20" r="${r}" />
            <circle class="scroll-ring-prog" cx="20" cy="20" r="${r}" stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}" />
          </svg>
          <span class="dock-scroll-inner">
            ${icon('arrowUp', 'dock-up-icon')}
            <span class="scroll-ring-label">${toFa(pct)}٪</span>
          </span>
        </button>
      </div>
    </div>

    ${state.supportOpen ? `
      <aside class="float-panel float-panel-right ${wsCls}" aria-label="پشتیبانی رسا">
        <div class="fp-head">
          <div class="row" style="gap:9px;">
            <span class="fp-dot"></span>
            <div>
              <div class="fw-700 text-sm">${escapeHtml(cfg.responder_title || 'پشتیبانی رسا')}</div>
              <div class="text-xs" style="color:#d1fae5;">${escapeHtml(cfg.working_hours || 'شنبه تا چهارشنبه ۰۸:۳۰ تا ۱۷:۰۰')}</div>
            </div>
          </div>
          <div class="row" style="gap:5px;">
            <button type="button" class="btn btn-sm btn-ghost-dark" data-action="support-switch-mode" data-mode="${showEscalate ? 'chat' : 'escalate'}">
              ${showEscalate ? 'گفتگو' : 'ارجاع به کارشناس'}
            </button>
            <button type="button" class="btn btn-sm btn-ghost-dark" data-action="toggle-support-widget">${icon('x', 'icon-sm')}</button>
          </div>
        </div>

        ${showEscalate ? `
          <form id="supportEscalateForm" class="fp-body stack-sm">
            <div class="text-xs text-muted fw-700">ثبت درخواست برای کارشناس پشتیبانی</div>
            <div class="field"><label class="label">نام و نام خانوادگی</label><input id="supName" class="input" required value="${escapeHtml(state.user?.full_name || '')}" /></div>
            <div class="grid-2" style="gap:8px;">
              <div class="field"><label class="label">شماره تماس</label><input id="supPhone" class="input mono" placeholder="0912..." /></div>
              <div class="field"><label class="label">ایمیل</label><input id="supEmail" class="input mono" type="email" placeholder="name@rasa.ir" /></div>
            </div>
            <div class="field"><label class="label">موضوع</label><input id="supSubject" class="input" required /></div>
            <div class="field">
              <label class="label">اولویت</label>
              <select id="supPriority" class="select">
                <option value="normal">عادی</option>
                <option value="high">فوری</option>
                <option value="low">کم</option>
              </select>
            </div>
            <div class="field"><label class="label">شرح درخواست</label><textarea id="supMessage" class="textarea" required style="min-height:68px;"></textarea></div>
            <button type="submit" class="btn btn-primary btn-full">${icon('send', 'icon-sm')} ثبت و ارجاع به کارشناس</button>
          </form>
        ` : `
          <div class="fp-body" id="supportChatScroll">
            <div class="chat-bubble chat-auto">${escapeHtml(cfg.welcome_message || 'پرسش خود را انتخاب کنید یا بنویسید.')}</div>
            ${faqs.length ? `
              <div class="faq-chips">
                ${faqs.slice(0, 5).map((f) => `
                  <button type="button" class="faq-chip" data-action="support-ask-faq" data-faq-id="${f.id}" data-q="${escapeHtml(f.question)}">${escapeHtml(f.question)}</button>
                `).join('')}
              </div>
            ` : ''}
            ${messages.map((m) => `
              <div class="chat-bubble ${m.sender_type === 'user' ? 'chat-user' : 'chat-auto'}">
                <div>${escapeHtml(m.body)}</div>
                ${m.suggest_escalate ? `<button type="button" class="btn btn-sm btn-soft-primary" style="margin-top:8px;" data-action="support-switch-mode" data-mode="escalate">ارجاع به کارشناس</button>` : ''}
              </div>
            `).join('')}
          </div>
          <form id="supportChatForm" class="fp-foot">
            <input id="supportChatInput" class="input" type="text" placeholder="پرسش خود را بنویسید..." maxlength="400" required />
            <button type="submit" class="btn btn-primary" aria-label="ارسال">${icon('send', 'icon-sm')}</button>
          </form>
        `}
      </aside>
    ` : ''}

    <!-- Bottom-Left: Emphasized Guide Button (above A11y) + Accessibility Button & Guide Drawer -->
    ${state.guideOpen ? '' : ''}
    <div class="fab-stack fab-left ${state.guideOpen ? 'left-shifted' : ''}">
      <button type="button" class="guide-fab-btn" data-action="toggle-guide-drawer" title="راهنمای نقش و مراحل کار" aria-label="راهنما">
        <span class="guide-fab-ring" aria-hidden="true"></span>
        ${state.guideOpen ? icon('x', 'icon-sm') : icon('bookOpen', 'icon-sm')}
        <span class="guide-fab-label">راهنما</span>
      </button>
      <button type="button" class="fab-btn fab-dark" data-action="toggle-a11y-panel" title="دسترسی‌پذیری" aria-label="دسترسی‌پذیری">
        ${state.a11yOpen ? icon('x') : icon('a11y')}
      </button>
    </div>

    ${renderRoleGuideDrawer(state)}

    ${state.a11yOpen ? `
      <aside class="float-panel float-panel-left ${state.guideOpen ? 'left-shifted' : ''}" aria-label="تنظیمات دسترسی‌پذیری">
        <div class="a11y-card">
          <div class="a11y-section">
            <div class="a11y-sec-title">اندازه فونت</div>
            <div class="a11y-sizes">
              <button type="button" class="a11y-a-btn ${a11y.fontScale === 118 ? 'active' : ''}" style="font-size:24px;" data-action="a11y-set-font" data-val="118">A</button>
              <button type="button" class="a11y-a-btn ${a11y.fontScale === 100 ? 'active' : ''}" style="font-size:19px;" data-action="a11y-set-font" data-val="100">A</button>
              <button type="button" class="a11y-a-btn ${a11y.fontScale === 88 ? 'active' : ''}" style="font-size:14px;" data-action="a11y-set-font" data-val="88">A</button>
            </div>
          </div>

          <div class="a11y-section">
            <div class="a11y-sec-title">ضخامت فونت</div>
            <div class="a11y-weights">
              <button type="button" class="a11y-w-btn ${a11y.fontWeight === 'bold' ? 'active' : ''}" style="font-weight:800;" data-action="a11y-set-weight" data-val="bold">ضخیم</button>
              <button type="button" class="a11y-w-btn ${a11y.fontWeight === 'thin' ? 'active' : ''}" style="font-weight:300;" data-action="a11y-set-weight" data-val="thin">نازک</button>
            </div>
          </div>

          <div class="a11y-section">
            <div class="a11y-sec-title">رنگ پس زمینه</div>
            <div class="a11y-swatches">
              ${[
                { val: '#fef3c7', label: 'زرد ملایم' },
                { val: '#fecaca', label: 'مرجانی روشن' },
                { val: '#a5f3fc', label: 'فیروزه‌ای روشن' },
              ].map((c) => `
                <button type="button" class="a11y-dot ${a11y.bgColor === c.val ? 'active' : ''}" style="background:${c.val};" title="${c.label}" data-action="a11y-set-bg" data-val="${c.val}"></button>
              `).join('')}
            </div>
          </div>

          <div class="a11y-section">
            <div class="a11y-sec-title">تغییر رنگ فونت</div>
            <div class="a11y-swatches">
              ${[
                { val: '#15803d', label: 'سبز' },
                { val: '#ffffff', label: 'سفید' },
                { val: '#ea580c', label: 'نارنجی' },
                { val: '#0f172a', label: 'مشکی' },
                { val: '#be185d', label: 'ارغوانی' },
                { val: '#1e1b4b', label: 'سرمه‌ای' },
              ].map((c) => `
                <button type="button" class="a11y-dot ${a11y.textColor === c.val ? 'active' : ''}" style="background:${c.val};" title="${c.label}" data-action="a11y-set-color" data-val="${c.val}"></button>
              `).join('')}
            </div>
          </div>

          <button type="button" class="a11y-reset-btn" data-action="a11y-reset">
            ${icon('refresh', 'icon-sm')} بازنشانی
          </button>
        </div>
      </aside>
    ` : ''}
  `;
}

export function formatSessionCountdown(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${toFa(String(m).padStart(2, '0'))}:${toFa(String(r).padStart(2, '0'))}`;
}

export function renderSessionTimerBox(state, compact = false) {
  if (!state.user || !state.sessionExpiresAtMs) return '';
  const totalSec = Math.max(60, Number(state.sessionTimeoutMin || 10) * 60);
  const remSec = Math.max(0, Math.floor((state.sessionExpiresAtMs - Date.now()) / 1000));
  const pct = Math.max(0, Math.min(100, Math.round((remSec / totalSec) * 100)));
  const tone = remSec <= 60 ? 'is-danger' : (remSec <= 120 ? 'is-warn' : '');
  return `
    <div class="session-timer-box js-session-timer ${compact ? 'is-compact' : ''} ${tone}" role="status" aria-live="polite">
      <div class="st-top">
        <span class="st-label">${icon('clock', 'icon-sm')} <span>مهلت نشست فعال</span></span>
        <span class="st-time tnum js-st-time">${formatSessionCountdown(remSec)}</span>
      </div>
      <div class="st-track"><span class="st-bar js-st-bar" style="width:${pct}%;"></span></div>
      <div class="st-meta tnum">زمان پیش‌فرض/تنظیم‌شده: ${toFa(state.sessionTimeoutMin || 10)} دقیقه</div>
    </div>
  `;
}

export function applyA11yToDocument(a11y) {
  const html = document.documentElement;
  html.style.fontSize = `${((a11y.fontScale || 100) / 100) * 14}px`;
  html.classList.toggle('a11y-bold', a11y.fontWeight === 'bold');
  html.classList.toggle('a11y-thin', a11y.fontWeight === 'thin');
  if (a11y.bgColor) document.body.style.backgroundColor = a11y.bgColor;
  else document.body.style.backgroundColor = '';
  if (a11y.textColor) document.body.style.color = a11y.textColor;
  else document.body.style.color = '';
}
