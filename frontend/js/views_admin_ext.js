// Extended Admin Console modules: SMS (Kavenegar/Melipayamak) & Reminders & Notifications,
// Email Marketing & SMTP, Support/FAQ Admin, Dynamic RBAC Roles & Users, and Reports Center.

import { icon } from './icons.js';
import { badge, escapeHtml, formatDateTimeFa, formatToman, ROLE_LABELS, toFa } from './utils.js';

export function renderSmsNotifications(state) {
  const sub = state.smsSubTab || 'gateway';
  const cfg = state.smsData?.settings || {};
  const tpls = state.smsData?.templates || [];
  const logs = state.smsLogs || [];
  const reminders = state.reminders || [];
  const notifs = state.adminNotifs || [];

  return `
    <div class="stack">
      <div class="tab-bar">
        ${[
          { id: 'gateway', label: 'درگاه کاوه‌نگار و ملی‌پیامک' },
          { id: 'templates', label: 'الگوها و پترن‌ها' },
          { id: 'reminders', label: 'یادآورهای خودکار' },
          { id: 'broadcast', label: 'اعلان‌های درون‌برنامه‌ای' },
          { id: 'logs', label: 'گزارش ارسال پیامک' },
        ].map((t) => `
          <button type="button" class="pill ${sub === t.id ? 'active' : ''}" data-action="sms-subtab" data-sub="${t.id}">${t.label}</button>
        `).join('')}
      </div>

      ${sub === 'gateway' ? `
        <div class="grid-12">
          <div class="col-span-7">
            <form id="smsSettingsForm" class="card card-pad stack">
              <div class="row-between">
                <h3 class="card-title">پیکربندی درگاه پیامک</h3>
                <span class="badge ${cfg.mode === 'live' ? 'badge-success' : 'badge-warning'}">${cfg.mode === 'live' ? 'عملیاتی (Live)' : 'آزمایشی (Sandbox)'}</span>
              </div>
              <div class="grid-2">
                <div class="field">
                  <label class="label">درگاه فعال</label>
                  <select id="smsProvider" class="select">
                    <option value="kavenegar" ${cfg.active_provider === 'kavenegar' ? 'selected' : ''}>کاوه‌نگار (Kavenegar)</option>
                    <option value="melipayamak" ${cfg.active_provider === 'melipayamak' ? 'selected' : ''}>ملی‌پیامک (Melipayamak)</option>
                  </select>
                </div>
                <div class="field">
                  <label class="label">حالت اجرا</label>
                  <select id="smsMode" class="select">
                    <option value="sandbox" ${cfg.mode === 'sandbox' ? 'selected' : ''}>Sandbox (ثبت لاگ بدون ارسال واقعی)</option>
                    <option value="live" ${cfg.mode === 'live' ? 'selected' : ''}>Live (اتصال مستقیم REST API)</option>
                  </select>
                </div>
              </div>
              <div class="divider"></div>
              <div class="fw-700 text-sm">کاوه‌نگار — <span class="mono text-xs text-muted">/v1/{API-KEY}/verify/lookup.json</span></div>
              <div class="grid-2">
                <div class="field">
                  <label class="label">API Key ${cfg.kavenegar_api_key_set ? '(ثبت‌شده — رمزنگاری)' : ''}</label>
                  <input id="smsKvnKey" class="input mono" type="password" placeholder="برای تغییر وارد کنید" />
                </div>
                <div class="field">
                  <label class="label">خط فرستنده (اختیاری در الگو)</label>
                  <input id="smsKvnSender" class="input mono" value="${escapeHtml(cfg.kavenegar_sender || '')}" />
                </div>
              </div>
              <div class="divider"></div>
              <div class="fw-700 text-sm">ملی‌پیامک — <span class="mono text-xs text-muted">/api/SendSMS/BaseServiceNumber</span></div>
              <div class="grid-3">
                <div class="field">
                  <label class="label">نام کاربری</label>
                  <input id="smsMpyUser" class="input mono" value="${escapeHtml(cfg.melipayamak_username || '')}" />
                </div>
                <div class="field">
                  <label class="label">رمز عبور / ApiKey ${cfg.melipayamak_password_set ? '(ثبت‌شده)' : ''}</label>
                  <input id="smsMpyPass" class="input mono" type="password" placeholder="برای تغییر وارد کنید" />
                </div>
                <div class="field">
                  <label class="label">خط فرستنده</label>
                  <input id="smsMpySender" class="input mono" value="${escapeHtml(cfg.melipayamak_sender || '')}" />
                </div>
              </div>
              <div class="row-between">
                <label class="row text-sm" style="cursor:pointer;">
                  <input id="smsEnabled" type="checkbox" ${cfg.enabled ? 'checked' : ''} /> فعال‌سازی ارسال پیامک
                </label>
                <button type="submit" class="btn btn-primary">ذخیره تنظیمات درگاه</button>
              </div>
            </form>
          </div>
          <div class="col-span-5">
            <form id="smsTestForm" class="card card-pad stack">
              <h3 class="card-title">آزمون ارسال پیامک</h3>
              <div class="field">
                <label class="label">شماره گیرنده</label>
                <input id="smsTestPhone" class="input mono" placeholder="09123456789" required />
              </div>
              <div class="field">
                <label class="label">رویداد / الگو</label>
                <select id="smsTestEvent" class="select">
                  ${tpls.map((t) => `<option value="${escapeHtml(t.event_key)}">${escapeHtml(t.title)} (${escapeHtml(t.event_key)})</option>`).join('')}
                </select>
              </div>
              <div class="field">
                <label class="label">مقادیر متغیر (جداشده با ;)</label>
                <input id="smsTestTokens" class="input mono" value="482910" />
              </div>
              <button type="submit" class="btn btn-success btn-full">${icon('send', 'icon-sm')} اجرای آزمون ارسال</button>
              ${state.smsTestResult ? `<pre class="code-box" style="font-size:11px;">${escapeHtml(JSON.stringify(state.smsTestResult, null, 2))}</pre>` : ''}
            </form>
          </div>
        </div>
      ` : sub === 'templates' ? `
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">الگوهای پیامک (کاوه‌نگار template / ملی‌پیامک bodyId)</h3>
            <button type="button" class="btn btn-sm btn-primary" data-action="open-sms-tpl-modal">${icon('plus', 'icon-sm')} افزودن الگو</button>
          </div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>کلید رویداد</th><th>عنوان</th><th>کاوه‌نگار template</th><th>ملی‌پیامک bodyId</th><th>نوع</th><th>وضعیت</th><th>عملیات</th></tr></thead>
              <tbody>
                ${tpls.map((t) => `
                  <tr>
                    <td class="mono text-xs fw-700">${escapeHtml(t.event_key)}</td>
                    <td>${escapeHtml(t.title)}</td>
                    <td class="mono text-xs">${escapeHtml(t.kavenegar_template || '—')}</td>
                    <td class="mono text-xs">${escapeHtml(t.melipayamak_body_id || '—')}</td>
                    <td>${badge(t.use_pattern ? 'پترن خدماتی' : 'خط ساده', t.use_pattern ? 'badge-primary' : 'badge-neutral')}</td>
                    <td>${badge(t.is_active ? 'فعال' : 'غیرفعال', t.is_active ? 'badge-success' : 'badge-danger')}</td>
                    <td>
                      <div class="table-actions">
                        <button type="button" class="btn btn-sm btn-outline" data-action="edit-sms-tpl" data-id="${t.id}">${icon('edit', 'icon-sm')}</button>
                        <button type="button" class="btn btn-sm btn-soft-danger" data-action="del-sms-tpl" data-id="${t.id}">${icon('trash', 'icon-sm')}</button>
                      </div>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      ` : sub === 'reminders' ? `
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">قواعد یادآور اقساط، انقضا و SLA</h3>
            <div class="row">
              <button type="button" class="btn btn-sm btn-success" data-action="run-reminders-now">${icon('send', 'icon-sm')} اجرای دستی یادآورها</button>
              <button type="button" class="btn btn-sm btn-primary" data-action="open-reminder-modal">${icon('plus', 'icon-sm')} قاعده جدید</button>
            </div>
          </div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>عنوان</th><th>نوع محرک</th><th>فاصله (روز)</th><th>کانال‌ها</th><th>آخرین اجرا</th><th>وضعیت</th><th>عملیات</th></tr></thead>
              <tbody class="tnum">
                ${reminders.map((r) => `
                  <tr>
                    <td class="fw-700">${escapeHtml(r.title)}</td>
                    <td class="mono text-xs">${escapeHtml(r.trigger_type)}</td>
                    <td>${toFa(r.offset_days)} روز</td>
                    <td class="text-xs">${[r.channel_sms ? 'SMS' : '', r.channel_email ? 'Email' : '', r.channel_inapp ? 'In-App' : ''].filter(Boolean).join(' · ')}</td>
                    <td class="text-xs text-muted">${r.last_run_at ? formatDateTimeFa(r.last_run_at) : '—'}</td>
                    <td>${badge(r.is_active ? 'فعال' : 'غیرفعال', r.is_active ? 'badge-success' : 'badge-neutral')}</td>
                    <td>
                      <div class="table-actions">
                        <button type="button" class="btn btn-sm btn-outline" data-action="toggle-reminder" data-id="${r.id}" data-active="${r.is_active ? 0 : 1}">${r.is_active ? 'توقف' : 'فعال'}</button>
                        <button type="button" class="btn btn-sm btn-soft-danger" data-action="del-reminder" data-id="${r.id}">${icon('trash', 'icon-sm')}</button>
                      </div>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      ` : sub === 'broadcast' ? `
        <div class="grid-12">
          <div class="col-span-5">
            <form id="notifBroadcastForm" class="card card-pad stack">
              <h3 class="card-title">ارسال اعلان درون‌برنامه‌ای</h3>
              <div class="grid-2">
                <div class="field">
                  <label class="label">نوع مخاطب</label>
                  <select id="nbType" class="select">
                    <option value="all">همه کاربران</option>
                    <option value="role">نقش مشخص</option>
                    <option value="department">واحد سازمانی</option>
                    <option value="employee">کارمند مشخص</option>
                  </select>
                </div>
                <div class="field">
                  <label class="label">شناسه مخاطب (مثلاً finance یا نام واحد)</label>
                  <input id="nbTarget" class="input mono" value="*" list="orgUnitsDatalist" />
                  <datalist id="orgUnitsDatalist">
                    ${(state.orgUnits || []).map((u) => `<option value="${escapeHtml(u.name)}"></option>`).join('')}
                  </datalist>
                </div>
              </div>
              <div class="grid-2">
                <div class="field"><label class="label">دسته</label><input id="nbCat" class="input" value="announcement" /></div>
                <div class="field">
                  <label class="label">سطح اهمیت</label>
                  <select id="nbSev" class="select">
                    <option value="info">اطلاعات</option>
                    <option value="success">موفقیت</option>
                    <option value="warning">هشدار</option>
                    <option value="danger">بحرانی</option>
                  </select>
                </div>
              </div>
              <div class="field"><label class="label">عنوان</label><input id="nbTitle" class="input" required /></div>
              <div class="field"><label class="label">متن اعلان</label><textarea id="nbBody" class="textarea" required></textarea></div>
              <button type="submit" class="btn btn-primary btn-full">${icon('bell', 'icon-sm')} انتشار اعلان</button>
            </form>
          </div>
          <div class="col-span-7">
            <div class="card">
              <div class="card-head"><h3 class="card-title">اعلان‌های ثبت‌شده</h3></div>
              <div class="table-wrap">
                <table class="table">
                  <thead><tr><th>عنوان</th><th>مخاطب</th><th>سطح</th><th>زمان</th><th>حذف</th></tr></thead>
                  <tbody>
                    ${notifs.map((n) => `
                      <tr>
                        <td><div class="fw-700 text-xs">${escapeHtml(n.title)}</div><div class="text-xs text-muted truncate" style="max-width:220px;">${escapeHtml(n.body)}</div></td>
                        <td class="mono text-xs">${escapeHtml(n.recipient_type)}:${escapeHtml(n.recipient_id)}</td>
                        <td>${badge(n.severity, n.severity === 'danger' ? 'badge-danger' : n.severity === 'warning' ? 'badge-warning' : n.severity === 'success' ? 'badge-success' : 'badge-info')}</td>
                        <td class="text-xs text-muted">${formatDateTimeFa(n.created_at)}</td>
                        <td><button type="button" class="btn btn-sm btn-soft-danger" data-action="del-notif" data-id="${escapeHtml(n.id)}">${icon('trash', 'icon-sm')}</button></td>
                      </tr>
                    `).join('')}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      ` : `
        <div class="card">
          <div class="card-head"><h3 class="card-title">تاریخچه ارسال پیامک‌ها</h3></div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>زمان</th><th>درگاه</th><th>حالت</th><th>رویداد</th><th>گیرنده (ماسک)</th><th>الگو</th><th>شناسه پیام</th><th>وضعیت</th></tr></thead>
              <tbody>
                ${logs.map((l) => `
                  <tr>
                    <td class="text-xs text-muted">${formatDateTimeFa(l.created_at)}</td>
                    <td class="mono text-xs fw-700">${escapeHtml(l.provider)}</td>
                    <td>${badge(l.mode, l.mode === 'live' ? 'badge-success' : 'badge-warning')}</td>
                    <td class="mono text-xs">${escapeHtml(l.event_key)}</td>
                    <td class="mono text-xs">${escapeHtml(l.recipient_masked)}</td>
                    <td class="mono text-xs">${escapeHtml(l.template_ref)}</td>
                    <td class="mono text-xs">${escapeHtml(l.provider_message_id || '—')}</td>
                    <td>${badge(l.status, l.status === 'sent' ? 'badge-success' : 'badge-danger')}</td>
                  </tr>
                `).join('') || '<tr><td colspan="8" class="text-muted" style="text-align:center;padding:24px;">رکورد ارسالی ثبت نشده است.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      `}
    </div>
  `;
}

export function renderEmailMarketing(state) {
  const sub = state.emailSubTab || 'campaigns';
  const cfg = state.emailData?.settings || {};
  const tpls = state.emailData?.templates || [];
  const camps = state.emailData?.campaigns || [];
  const logs = state.emailData?.logs || [];

  return `
    <div class="stack">
      <div class="tab-bar">
        ${[
          { id: 'campaigns', label: 'کمپین‌های اطلاع‌رسانی' },
          { id: 'templates', label: 'قالب‌های ایمیل' },
          { id: 'smtp', label: 'تنظیمات SMTP' },
          { id: 'logs', label: 'تاریخچه ارسال' },
        ].map((t) => `
          <button type="button" class="pill ${sub === t.id ? 'active' : ''}" data-action="email-subtab" data-sub="${t.id}">${t.label}</button>
        `).join('')}
      </div>

      ${sub === 'campaigns' ? `
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">کمپین‌های ایمیل سازمانی</h3>
            <button type="button" class="btn btn-sm btn-primary" data-action="open-campaign-modal">${icon('plus', 'icon-sm')} کمپین جدید</button>
          </div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>کد</th><th>عنوان کمپین</th><th>قالب</th><th>گروه هدف</th><th>گیرنده / ارسال‌شده</th><th>وضعیت</th><th>عملیات</th></tr></thead>
              <tbody class="tnum">
                ${camps.map((c) => `
                  <tr>
                    <td class="mono text-xs fw-700">${escapeHtml(c.id)}</td>
                    <td class="fw-700">${escapeHtml(c.name)}</td>
                    <td class="text-xs">${escapeHtml(c.template_name || '—')}</td>
                    <td class="mono text-xs">${escapeHtml(c.segment_type)}${c.segment_value ? `:${escapeHtml(c.segment_value)}` : ''}</td>
                    <td>${toFa(c.sent_count)} / ${toFa(c.recipient_count)}</td>
                    <td>${badge(c.status === 'sent' ? 'ارسال‌شده' : 'پیش‌نویس', c.status === 'sent' ? 'badge-success' : 'badge-warning')}</td>
                    <td>
                      <div class="table-actions">
                        <button type="button" class="btn btn-sm btn-success" data-action="send-campaign" data-id="${escapeHtml(c.id)}">${icon('send', 'icon-sm')} ارسال</button>
                        <button type="button" class="btn btn-sm btn-soft-danger" data-action="del-campaign" data-id="${escapeHtml(c.id)}">${icon('trash', 'icon-sm')}</button>
                      </div>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      ` : sub === 'templates' ? `
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">قالب‌های HTML ایمیل</h3>
            <button type="button" class="btn btn-sm btn-primary" data-action="open-email-tpl-modal">${icon('plus', 'icon-sm')} قالب جدید</button>
          </div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>کلید</th><th>نام قالب</th><th>موضوع</th><th>متغیرها</th><th>وضعیت</th><th>عملیات</th></tr></thead>
              <tbody>
                ${tpls.map((t) => `
                  <tr>
                    <td class="mono text-xs fw-700">${escapeHtml(t.template_key)}</td>
                    <td class="fw-700">${escapeHtml(t.name)}</td>
                    <td class="text-xs">${escapeHtml(t.subject)}</td>
                    <td class="mono text-xs">${escapeHtml((t.variables || []).join(', '))}</td>
                    <td>${badge(t.is_active ? 'فعال' : 'غیرفعال', t.is_active ? 'badge-success' : 'badge-neutral')}</td>
                    <td>
                      <div class="table-actions">
                        <button type="button" class="btn btn-sm btn-outline" data-action="edit-email-tpl" data-id="${t.id}">${icon('edit', 'icon-sm')}</button>
                        <button type="button" class="btn btn-sm btn-soft-danger" data-action="del-email-tpl" data-id="${t.id}">${icon('trash', 'icon-sm')}</button>
                      </div>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      ` : sub === 'smtp' ? `
        <div class="grid-12">
          <div class="col-span-7">
            <form id="emailSettingsForm" class="card card-pad stack">
              <h3 class="card-title">تنظیمات سرور ایمیل (SMTP)</h3>
              <div class="grid-2">
                <div class="field"><label class="label">آدرس SMTP Host</label><input id="emHost" class="input mono" value="${escapeHtml(cfg.smtp_host || '')}" /></div>
                <div class="field"><label class="label">پورت</label><input id="emPort" class="input mono" type="number" value="${cfg.smtp_port || 587}" /></div>
              </div>
              <div class="grid-2">
                <div class="field"><label class="label">نام کاربری SMTP</label><input id="emUser" class="input mono" value="${escapeHtml(cfg.username || '')}" /></div>
                <div class="field"><label class="label">رمز عبور SMTP ${cfg.password_set ? '(ثبت‌شده)' : ''}</label><input id="emPass" class="input mono" type="password" placeholder="برای تغییر وارد کنید" /></div>
              </div>
              <div class="grid-3">
                <div class="field"><label class="label">نام فرستنده</label><input id="emFromName" class="input" value="${escapeHtml(cfg.from_name || '')}" /></div>
                <div class="field"><label class="label">ایمیل فرستنده</label><input id="emFromEmail" class="input mono" value="${escapeHtml(cfg.from_email || '')}" /></div>
                <div class="field">
                  <label class="label">حالت</label>
                  <select id="emMode" class="select">
                    <option value="sandbox" ${cfg.mode === 'sandbox' ? 'selected' : ''}>Sandbox</option>
                    <option value="live" ${cfg.mode === 'live' ? 'selected' : ''}>Live SMTP</option>
                  </select>
                </div>
              </div>
              <div class="row-between">
                <div class="row">
                  <label class="row text-sm"><input id="emTls" type="checkbox" ${cfg.use_tls ? 'checked' : ''} /> STARTTLS</label>
                  <label class="row text-sm"><input id="emEnabled" type="checkbox" ${cfg.enabled ? 'checked' : ''} /> فعال</label>
                </div>
                <button type="submit" class="btn btn-primary">ذخیره تنظیمات SMTP</button>
              </div>
            </form>
          </div>
          <div class="col-span-5">
            <form id="emailTestForm" class="card card-pad stack">
              <h3 class="card-title">آزمون ارسال ایمیل</h3>
              <div class="field"><label class="label">ایمیل گیرنده</label><input id="emTestTo" class="input mono" type="email" placeholder="admin@rasa.ir" required /></div>
              <div class="field"><label class="label">موضوع</label><input id="emTestSubj" class="input" value="آزمون اتصال SMTP سامانه رسا" required /></div>
              <button type="submit" class="btn btn-success btn-full">${icon('mail', 'icon-sm')} ارسال ایمیل آزمایشی</button>
            </form>
          </div>
        </div>
      ` : `
        <div class="card">
          <div class="card-head"><h3 class="card-title">تاریخچه ارسال ایمیل‌ها</h3></div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>زمان</th><th>کمپین</th><th>گیرنده</th><th>موضوع</th><th>حالت</th><th>شناسه</th><th>وضعیت</th></tr></thead>
              <tbody>
                ${logs.map((l) => `
                  <tr>
                    <td class="text-xs text-muted">${formatDateTimeFa(l.created_at)}</td>
                    <td class="mono text-xs">${escapeHtml(l.campaign_id || 'transactional')}</td>
                    <td class="mono text-xs">${escapeHtml(l.recipient_masked)}</td>
                    <td class="text-xs">${escapeHtml(l.subject)}</td>
                    <td>${badge(l.mode, l.mode === 'live' ? 'badge-success' : 'badge-warning')}</td>
                    <td class="mono text-xs">${escapeHtml(l.message_id || '—')}</td>
                    <td>${badge(l.status, l.status === 'sent' ? 'badge-success' : 'badge-danger')}</td>
                  </tr>
                `).join('') || '<tr><td colspan="7" class="text-muted" style="text-align:center;padding:24px;">رکوردی ثبت نشده است.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      `}
    </div>
  `;
}

export function renderSupportAdmin(state) {
  const sub = state.supportSubTab || 'tickets';
  const cfg = state.supportAdminData?.settings || {};
  const faqs = state.supportAdminData?.faqs || [];
  const tickets = state.supportAdminData?.tickets || [];
  const stLabels = { open: 'باز', in_progress: 'در حال بررسی', waiting_user: 'در انتظار کاربر', resolved: 'حل‌شده', closed: 'بسته' };
  const stCls = { open: 'badge-danger', in_progress: 'badge-warning', waiting_user: 'badge-info', resolved: 'badge-success', closed: 'badge-neutral' };

  return `
    <div class="stack">
      <div class="tab-bar">
        <button type="button" class="pill ${sub === 'tickets' ? 'active' : ''}" data-action="support-subtab" data-sub="tickets">تیکت‌ها و ارجاعات (${toFa(tickets.length)})</button>
        <button type="button" class="pill ${sub === 'faqs' ? 'active' : ''}" data-action="support-subtab" data-sub="faqs">پایگاه دانش و پاسخگو (${toFa(faqs.length)})</button>
        <button type="button" class="pill ${sub === 'settings' ? 'active' : ''}" data-action="support-subtab" data-sub="settings">تنظیمات ویجت پشتیبانی</button>
      </div>

      ${sub === 'tickets' ? `
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">کارتابل تیکت‌های ارجاع‌شده از ویجت و پنل</h3>
            <a class="btn btn-sm btn-success" href="/api/v1/admin/support/tickets/export">${icon('download', 'icon-sm')} خروجی CSV</a>
          </div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>کد</th><th>متقاضی / تماس</th><th>موضوع</th><th>اولویت</th><th>وضعیت</th><th>کارشناس</th><th>عملیات</th></tr></thead>
              <tbody>
                ${tickets.map((t) => `
                  <tr>
                    <td class="mono text-xs fw-700">${escapeHtml(t.id)}</td>
                    <td><div class="fw-700 text-xs">${escapeHtml(t.requester_name)}</div><div class="mono text-xs text-muted">${escapeHtml(t.contact_phone || t.contact_email || '—')}</div></td>
                    <td><div class="fw-700 text-xs">${escapeHtml(t.subject)}</div><div class="text-xs text-muted">${formatDateTimeFa(t.updated_at)}</div></td>
                    <td>${badge(t.priority, t.priority === 'high' ? 'badge-danger' : t.priority === 'low' ? 'badge-neutral' : 'badge-warning')}</td>
                    <td>${badge(stLabels[t.status] || t.status, stCls[t.status] || 'badge-neutral')}</td>
                    <td class="text-xs">${escapeHtml(t.assigned_to || '—')}</td>
                    <td>
                      <div class="table-actions">
                        <button type="button" class="btn btn-sm btn-soft-primary" data-action="open-ticket-modal" data-id="${escapeHtml(t.id)}">مشاهده / پاسخ</button>
                        <button type="button" class="btn btn-sm btn-soft-danger" data-action="del-ticket" data-id="${escapeHtml(t.id)}">${icon('trash', 'icon-sm')}</button>
                      </div>
                    </td>
                  </tr>
                `).join('') || '<tr><td colspan="7" class="text-muted" style="text-align:center;padding:24px;">تیکتی ثبت نشده است.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      ` : sub === 'faqs' ? `
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">پرسش‌های متداول و پاسخ‌های عمومی (بدون داده محرمانه)</h3>
            <button type="button" class="btn btn-sm btn-primary" data-action="open-faq-modal">${icon('plus', 'icon-sm')} افزودن پرسش</button>
          </div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>دسته</th><th>پرسش</th><th>کلیدواژه‌ها</th><th>بازدید</th><th>وضعیت</th><th>عملیات</th></tr></thead>
              <tbody class="tnum">
                ${faqs.map((f) => `
                  <tr>
                    <td>${badge(f.category, 'badge-info')}</td>
                    <td class="fw-700 text-xs">${escapeHtml(f.question)}</td>
                    <td class="text-xs text-muted">${escapeHtml(f.keywords)}</td>
                    <td>${toFa(f.hit_count)}</td>
                    <td>${badge(f.is_active ? 'فعال' : 'غیرفعال', f.is_active ? 'badge-success' : 'badge-neutral')}</td>
                    <td>
                      <div class="table-actions">
                        <button type="button" class="btn btn-sm btn-outline" data-action="edit-faq" data-id="${f.id}">${icon('edit', 'icon-sm')}</button>
                        <button type="button" class="btn btn-sm btn-soft-danger" data-action="del-faq" data-id="${f.id}">${icon('trash', 'icon-sm')}</button>
                      </div>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      ` : `
        <form id="supportSettingsForm" class="card card-pad stack" style="max-width:720px;">
          <h3 class="card-title">تنظیمات پاسخگوی خودکار و ویجت پشتیبانی</h3>
          <div class="grid-2">
            <div class="field"><label class="label">عنوان نمایشی هدر</label><input id="ssTitle" class="input" value="${escapeHtml(cfg.responder_title || '')}" /></div>
            <div class="field"><label class="label">ساعات پاسخگویی</label><input id="ssHours" class="input" value="${escapeHtml(cfg.working_hours || '')}" /></div>
          </div>
          <div class="field"><label class="label">پیام آغازین</label><textarea id="ssWelcome" class="textarea">${escapeHtml(cfg.welcome_message || '')}</textarea></div>
          <div class="field"><label class="label">پیام عدم تطابق (پیشنهاد ارجاع)</label><textarea id="ssFallback" class="textarea">${escapeHtml(cfg.fallback_message || '')}</textarea></div>
          <div class="row-between">
            <label class="row text-sm"><input id="ssEnabled" type="checkbox" ${cfg.enabled ? 'checked' : ''} /> فعال‌سازی پاسخگوی خودکار</label>
            <button type="submit" class="btn btn-primary">ذخیره تنظیمات</button>
          </div>
        </form>
      `}
    </div>
  `;
}

export function renderRbacAdmin(state) {
  const sub = state.rbacSubTab || 'roles';
  const roles = state.rbacData?.roles || [];
  const catalog = state.rbacData?.permission_catalog || [];
  const users = state.rbacData?.users || [];

  return `
    <div class="stack">
      <div class="tab-bar">
        <button type="button" class="pill ${sub === 'roles' ? 'active' : ''}" data-action="rbac-subtab" data-sub="roles">نقش‌ها و ماتریس مجوزها (${toFa(roles.length)})</button>
        <button type="button" class="pill ${sub === 'users' ? 'active' : ''}" data-action="rbac-subtab" data-sub="users">کاربران مدیریتی (${toFa(users.length)})</button>
      </div>

      ${sub === 'roles' ? `
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">نقش‌های سیستم و دسترسی‌های پویا</h3>
            <button type="button" class="btn btn-sm btn-primary" data-action="open-role-modal">${icon('plus', 'icon-sm')} نقش جدید</button>
          </div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>شناسه</th><th>نام نقش</th><th>تعداد مجوز</th><th>نوع</th><th>عملیات</th></tr></thead>
              <tbody class="tnum">
                ${roles.map((r) => `
                  <tr>
                    <td class="mono text-xs fw-700">${escapeHtml(r.id)}</td>
                    <td><div class="fw-700">${escapeHtml(r.name)}</div><div class="text-xs text-muted">${escapeHtml(r.description)}</div></td>
                    <td>${toFa((r.permissions || []).length)} / ${toFa(catalog.length)}</td>
                    <td>${badge(r.is_system ? 'سیستمی' : 'سفارشی', r.is_system ? 'badge-primary' : 'badge-info')}</td>
                    <td>
                      <div class="table-actions">
                        <button type="button" class="btn btn-sm btn-soft-primary" data-action="edit-role" data-id="${escapeHtml(r.id)}">ویرایش مجوزها</button>
                        ${r.is_system ? '' : `<button type="button" class="btn btn-sm btn-soft-danger" data-action="del-role" data-id="${escapeHtml(r.id)}">${icon('trash', 'icon-sm')}</button>`}
                      </div>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      ` : `
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">حساب‌های مدیریتی و کارشناسان</h3>
            <button type="button" class="btn btn-sm btn-primary" data-action="open-admin-user-modal">${icon('plus', 'icon-sm')} افزودن کاربر مدیریتی</button>
          </div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>نام</th><th>ایمیل</th><th>نقش</th><th>واحد</th><th>وضعیت</th><th>ورود ناموفق</th><th>عملیات</th></tr></thead>
              <tbody class="tnum">
                ${users.map((u) => `
                  <tr>
                    <td class="fw-700">${escapeHtml(u.full_name)}</td>
                    <td class="mono text-xs">${escapeHtml(u.email)}</td>
                    <td>${badge(ROLE_LABELS[u.role] || u.role, 'badge-primary')}</td>
                    <td class="text-xs">${escapeHtml(u.department)}</td>
                    <td>${badge(u.is_active ? 'فعال' : 'غیرفعال', u.is_active ? 'badge-success' : 'badge-danger')}</td>
                    <td>${toFa(u.failed_attempts || 0)}</td>
                    <td>
                      <div class="table-actions">
                        <button type="button" class="btn btn-sm btn-outline" data-action="unlock-admin-user" data-id="${escapeHtml(u.id)}">رفع قفل</button>
                        <button type="button" class="btn btn-sm btn-soft-danger" data-action="del-admin-user" data-id="${escapeHtml(u.id)}">${icon('trash', 'icon-sm')}</button>
                      </div>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `}
    </div>
  `;
}

export function renderReportsCenter(state) {
  const keys = [
    { id: 'credit_balances', label: 'مصرف و مانده اعتبار' },
    { id: 'transactions', label: 'تراکنش‌ها و رهگیری' },
    { id: 'installments', label: 'اقساط و کسر از حقوق' },
    { id: 'reconciliations', label: 'مغایرت‌های مالی' },
    { id: 'communications', label: 'پیامک و ایمیل' },
    { id: 'support', label: 'تیکت‌های پشتیبانی' },
    { id: 'audit', label: 'امنیت و ممیزی' },
  ];
  const activeKey = state.reportKey || 'credit_balances';
  const r = state.reportData;

  return `
    <div class="stack">
      <div class="card card-pad no-print">
        <div class="row-between" style="margin-bottom:12px;">
          <h3 class="card-title">مرکز گزارش‌گیری جامع</h3>
          <div class="row">
            <a class="btn btn-sm btn-success" href="/api/v1/admin/reports/${encodeURIComponent(activeKey)}?format=csv">${icon('download', 'icon-sm')} خروجی CSV</a>
            <button type="button" class="btn btn-sm btn-outline" data-action="print-report">${icon('printer', 'icon-sm')} چاپ / PDF</button>
          </div>
        </div>
        <div class="pills">
          ${keys.map((k) => `
            <button type="button" class="pill ${activeKey === k.id ? 'active' : ''}" data-action="select-report" data-key="${k.id}">${k.label}</button>
          `).join('')}
        </div>
      </div>

      ${r ? `
        <div class="card">
          <div class="card-head">
            <h3 class="card-title">${escapeHtml(r.title)}</h3>
            <span class="badge badge-info tnum">${toFa(r.row_count)} رکورد</span>
          </div>
          <div class="table-wrap">
            <table class="table">
              <thead>
                <tr>${(r.columns || []).map((c) => `<th>${escapeHtml(c)}</th>`).join('')}</tr>
              </thead>
              <tbody class="tnum">
                ${(r.rows || []).map((row) => `
                  <tr>${row.map((cell) => `<td class="text-xs">${escapeHtml(cell)}</td>`).join('')}</tr>
                `).join('') || `<tr><td colspan="${(r.columns || []).length}" class="text-muted" style="text-align:center;padding:24px;">داده‌ای برای نمایش وجود ندارد.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      ` : '<div class="card card-pad">در حال بارگذاری گزارش...</div>'}
    </div>
  `;
}

export function renderOrgChartAdmin(state) {
  const data = state.orgChartData;
  const mode = state.orgViewMode || 'tree';
  const typeLabels = {
    executive: 'مدیریت ارشد',
    deputy: 'معاونت',
    directorate: 'مدیریت',
    department: 'واحد / دپارتمان',
    team: 'تیم کاری',
  };
  if (!data) {
    return `<div class="card card-pad">در حال بارگذاری چارت سازمانی...</div>`;
  }
  const summary = data.summary || {};
  const units = data.units || [];
  const tree = data.tree || [];

  const renderNode = (node) => {
    const kids = node.children || [];
    const totalStaff = Number(node.total_employees ?? node.direct_employees ?? 0);
    const directStaff = Number(node.direct_employees ?? 0);
    const totalLimit = Number(node.total_limit_toman ?? node.direct_limit_toman ?? 0);
    return `
      <li>
        <div class="org-node" tabindex="0">
          <div class="org-tooltip" role="tooltip">
            <div class="fw-700" style="color:#fff;margin-bottom:4px;">${escapeHtml(node.name)}</div>
            <div class="org-tt-row"><span>مسئول واحد:</span><span class="org-tt-val" style="color:#e2e8f0;">${escapeHtml(node.manager_name || 'تعیین‌نشده')}</span></div>
            <div class="org-tt-row"><span>پرسنل مستقیم:</span><span class="org-tt-val">${toFa(directStaff)} نفر</span></div>
            <div class="org-tt-row"><span>کل پرسنل زیرمجموعه:</span><span class="org-tt-val">${toFa(totalStaff)} نفر</span></div>
            <div class="org-tt-row"><span>مجموع سقف اعتبار:</span><span class="org-tt-val">${formatToman(totalLimit)}</span></div>
            ${node.description ? `<div style="margin-top:5px;padding-top:5px;border-top:1px solid rgba(255,255,255,0.14);color:#cbd5e1;font-size:10.5px;">${escapeHtml(node.description)}</div>` : ''}
          </div>
          <div class="org-card type-${escapeHtml(node.unit_type)}">
            <div class="org-card-top">
              <span class="org-type-badge">${escapeHtml(typeLabels[node.unit_type] || node.unit_type)}</span>
              <span class="org-code mono">${escapeHtml(node.code)}</span>
            </div>
            <div class="org-title">${escapeHtml(node.name)}</div>
            <div class="org-mgr">${escapeHtml(node.manager_name || 'بدون مسئول')}</div>
            <div class="org-metrics">
              <span>${toFa(directStaff)} نفر مستقیم</span>
              <span>کل: ${toFa(totalStaff)}</span>
            </div>
            <div class="org-actions-inline">
              <button type="button" class="org-mini-btn" title="افزودن زیرواحد" data-action="open-org-unit-modal" data-parent-id="${escapeHtml(node.id)}">${icon('plus', 'icon-sm')}</button>
              <button type="button" class="org-mini-btn" title="ویرایش واحد" data-action="edit-org-unit" data-id="${escapeHtml(node.id)}">${icon('edit', 'icon-sm')}</button>
              ${node.unit_type !== 'executive' ? `<button type="button" class="org-mini-btn danger" title="حذف واحد" data-action="del-org-unit" data-id="${escapeHtml(node.id)}">${icon('trash', 'icon-sm')}</button>` : ''}
            </div>
          </div>
        </div>
        ${kids.length ? `<ul>${kids.map(renderNode).join('')}</ul>` : ''}
      </li>
    `;
  };

  return `
    <div class="stack">
      <div class="grid-4">
        <div class="kpi-card">
          <div class="kpi-label">کل واحدهای فعال</div>
          <div class="kpi-value text-primary">${toFa(summary.total_units || units.length)} واحد</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">تعداد معاونت‌ها</div>
          <div class="kpi-value">${toFa(summary.deputies || 0)} معاونت</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">مدیریت‌ها و دپارتمان‌ها</div>
          <div class="kpi-value">${toFa(summary.departments || 0)} بخش</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">پرسنل متصل به چارت</div>
          <div class="kpi-value text-success">${toFa(summary.total_employees || 0)} نفر</div>
        </div>
      </div>

      <div class="card">
        <div class="toolbar">
          <div class="pills">
            <button type="button" class="pill ${mode === 'tree' ? 'active' : ''}" data-action="org-view-mode" data-mode="tree">نمایش درختی</button>
            <button type="button" class="pill ${mode === 'table' ? 'active' : ''}" data-action="org-view-mode" data-mode="table">نمایش جدولی</button>
          </div>
          <span class="text-xs text-muted">با نگه داشتن نشانگر روی هر واحد، تعداد پرسنل و جزئیات آن نمایش داده می‌شود.</span>
        </div>

        ${mode === 'tree' ? `
          <div class="card-pad">
            <div class="org-canvas">
              <div class="org-tree">
                <ul>${tree.map(renderNode).join('')}</ul>
              </div>
            </div>
          </div>
        ` : `
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>کد</th><th>نام واحد</th><th>نوع</th><th>مسئول</th><th>واحد بالادستی</th><th>پرسنل مستقیم / کل</th><th>عملیات</th></tr></thead>
              <tbody class="tnum">
                ${units.map((u) => {
                  const parent = units.find((p) => p.id === u.parent_id);
                  return `
                    <tr>
                      <td class="mono text-xs fw-700">${escapeHtml(u.code)}</td>
                      <td class="fw-700">${escapeHtml(u.name)}</td>
                      <td>${badge(typeLabels[u.unit_type] || u.unit_type, u.unit_type === 'executive' ? 'badge-success' : u.unit_type === 'deputy' ? 'badge-info' : 'badge-primary')}</td>
                      <td class="text-xs">${escapeHtml(u.manager_name || '—')}</td>
                      <td class="text-xs text-muted">${escapeHtml(parent?.name || 'ریشه')}</td>
                      <td class="fw-700">${toFa(u.direct_employees || 0)} / ${toFa(u.total_employees || 0)} نفر</td>
                      <td>
                        <div class="table-actions">
                          <button type="button" class="btn btn-sm btn-outline" data-action="open-org-unit-modal" data-parent-id="${escapeHtml(u.id)}" title="افزودن زیرواحد">${icon('plus', 'icon-sm')}</button>
                          <button type="button" class="btn btn-sm btn-outline" data-action="edit-org-unit" data-id="${escapeHtml(u.id)}" title="ویرایش">${icon('edit', 'icon-sm')}</button>
                          ${u.unit_type !== 'executive' ? `<button type="button" class="btn btn-sm btn-soft-danger" data-action="del-org-unit" data-id="${escapeHtml(u.id)}" title="حذف">${icon('trash', 'icon-sm')}</button>` : ''}
                        </div>
                      </td>
                    </tr>
                  `;
                }).join('')}
              </tbody>
            </table>
          </div>
        `}
      </div>
    </div>
  `;
}

export function renderCalendarAdmin(state) {
  const events = state.calendarData?.events || [];
  const hadiths = state.calendarData?.hadiths || [];
  const typeLabels = { national: 'ملی', religious: 'مذهبی', organization: 'سازمانی' };

  return `
    <div class="stack">
      <div class="grid-12">
        <div class="col-span-6">
          <div class="card">
            <div class="card-head">
              <h3 class="card-title">مناسبت‌های تقویم شمسی</h3>
              <span class="badge badge-info tnum">${toFa(events.length)} مورد</span>
            </div>
            <form id="addEventForm" class="card-pad stack-sm" style="border-bottom:1px solid var(--border);">
              <div class="grid-3" style="gap:8px;">
                <div class="field"><label class="label">ماه (۱ تا ۱۲)</label><input id="evMonth" class="input tnum" type="number" min="1" max="12" value="1" required /></div>
                <div class="field"><label class="label">روز (۱ تا ۳۱)</label><input id="evDay" class="input tnum" type="number" min="1" max="31" value="1" required /></div>
                <div class="field">
                  <label class="label">نوع</label>
                  <select id="evType" class="select">
                    <option value="national">ملی</option>
                    <option value="religious">مذهبی</option>
                    <option value="organization">سازمانی</option>
                  </select>
                </div>
              </div>
              <div class="row" style="gap:8px;">
                <input id="evTitle" class="input" placeholder="عنوان مناسبت" required />
                <button type="submit" class="btn btn-primary">${icon('plus', 'icon-sm')} ثبت</button>
              </div>
            </form>
            <div class="table-wrap">
              <table class="table">
                <thead><tr><th>تاریخ</th><th>عنوان</th><th>نوع</th><th>حذف</th></tr></thead>
                <tbody class="tnum">
                  ${events.map((e) => `
                    <tr>
                      <td class="mono text-xs">${toFa(e.jalali_month)}/${toFa(e.jalali_day)}</td>
                      <td class="fw-700 text-xs">${escapeHtml(e.title)}</td>
                      <td>${badge(typeLabels[e.event_type] || e.event_type, e.is_holiday ? 'badge-danger' : 'badge-info')}</td>
                      <td><button type="button" class="btn btn-sm btn-soft-danger" data-action="del-event" data-id="${e.id}">${icon('trash', 'icon-sm')}</button></td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="col-span-6">
          <div class="card">
            <div class="card-head">
              <h3 class="card-title">بانک احادیث و سخنان روز</h3>
              <span class="badge badge-success tnum">${toFa(hadiths.length)} مورد</span>
            </div>
            <form id="addHadithForm" class="card-pad stack-sm" style="border-bottom:1px solid var(--border);">
              <div class="field"><label class="label">متن حدیث</label><textarea id="hdText" class="textarea" style="min-height:60px;" required></textarea></div>
              <div class="row" style="gap:8px;">
                <input id="hdSource" class="input" placeholder="منبع (مثلاً امام علی (ع))" required />
                <button type="submit" class="btn btn-primary">${icon('plus', 'icon-sm')} ثبت</button>
              </div>
            </form>
            <div class="table-wrap">
              <table class="table">
                <thead><tr><th>متن</th><th>منبع</th><th>حذف</th></tr></thead>
                <tbody>
                  ${hadiths.map((h) => `
                    <tr>
                      <td class="text-xs">${escapeHtml(h.text)}</td>
                      <td class="fw-700 text-xs" style="white-space:nowrap;">${escapeHtml(h.source)}</td>
                      <td><button type="button" class="btn btn-sm btn-soft-danger" data-action="del-hadith" data-id="${h.id}">${icon('trash', 'icon-sm')}</button></td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;
}
