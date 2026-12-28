// Modal builders for extended CRUD, RBAC permissions, SMS/Email templates, campaigns, and support tickets.

import { escapeHtml, formatExactToman, formatToman, toFa } from './utils.js';

export function buildSmsTplModal(tpl = null) {
  return {
    title: tpl ? `ویرایش الگوی پیامک: ${tpl.event_key}` : 'افزودن الگوی پیامک جدید',
    body: `
      <form id="smsTplForm" class="stack">
        <input type="hidden" id="stId" value="${tpl ? tpl.id : ''}" />
        <div class="grid-2">
          <div class="field"><label class="label">کلید رویداد</label><input id="stKey" class="input mono" value="${escapeHtml(tpl?.event_key || '')}" ${tpl ? 'readonly' : 'required'} /></div>
          <div class="field"><label class="label">عنوان فارسی</label><input id="stTitle" class="input" value="${escapeHtml(tpl?.title || '')}" required /></div>
        </div>
        <div class="grid-2">
          <div class="field"><label class="label">نام template در کاوه‌نگار</label><input id="stKvn" class="input mono" value="${escapeHtml(tpl?.kavenegar_template || '')}" /></div>
          <div class="field"><label class="label">کد bodyId در ملی‌پیامک</label><input id="stMpy" class="input mono" value="${escapeHtml(tpl?.melipayamak_body_id || '')}" /></div>
        </div>
        <div class="field"><label class="label">متن ساده (در صورت ارسال خطی)</label><textarea id="stRaw" class="textarea">${escapeHtml(tpl?.raw_text || '')}</textarea></div>
        <div class="row">
          <label class="row text-sm"><input id="stPattern" type="checkbox" ${!tpl || tpl.use_pattern ? 'checked' : ''} /> ارسال مبتنی بر الگو (Pattern)</label>
          <label class="row text-sm"><input id="stActive" type="checkbox" ${!tpl || tpl.is_active ? 'checked' : ''} /> فعال</label>
        </div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="smsTplForm" class="btn btn-primary">ذخیره الگو</button>`,
  };
}

export function buildReminderModal() {
  return {
    title: 'تعریف قاعده یادآور جدید',
    body: `
      <form id="reminderForm" class="stack">
        <div class="field"><label class="label">عنوان یادآور</label><input id="rmTitle" class="input" required /></div>
        <div class="grid-2">
          <div class="field">
            <label class="label">نوع محرک</label>
            <select id="rmType" class="select">
              <option value="installment_due_before">پیش از سررسید قسط</option>
              <option value="installment_overdue">قسط معوق</option>
              <option value="credit_expiry">انقضای اعتبار</option>
              <option value="ticket_sla">تاخیر SLA تیکت</option>
            </select>
          </div>
          <div class="field"><label class="label">فاصله زمانی (روز)</label><input id="rmDays" class="input tnum" type="number" min="0" max="90" value="3" required /></div>
        </div>
        <div class="row">
          <label class="row text-sm"><input id="rmSms" type="checkbox" checked /> پیامک</label>
          <label class="row text-sm"><input id="rmEmail" type="checkbox" checked /> ایمیل</label>
          <label class="row text-sm"><input id="rmInApp" type="checkbox" checked /> اعلان پنل</label>
        </div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="reminderForm" class="btn btn-primary">ثبت قاعده</button>`,
  };
}

export function buildEmailTplModal(tpl = null) {
  return {
    title: tpl ? `ویرایش قالب ایمیل: ${tpl.name}` : 'افزودن قالب ایمیل جدید',
    body: `
      <form id="emailTplForm" class="stack">
        <input type="hidden" id="etId" value="${tpl ? tpl.id : ''}" />
        <div class="grid-2">
          <div class="field"><label class="label">کلید قالب</label><input id="etKey" class="input mono" value="${escapeHtml(tpl?.template_key || '')}" ${tpl ? 'readonly' : 'required'} /></div>
          <div class="field"><label class="label">نام قالب</label><input id="etName" class="input" value="${escapeHtml(tpl?.name || '')}" required /></div>
        </div>
        <div class="field"><label class="label">موضوع ایمیل (Subject)</label><input id="etSubj" class="input" value="${escapeHtml(tpl?.subject || '')}" required /></div>
        <div class="field"><label class="label">محتوای HTML (متغیرها: {{name}} {{amount}} {{due_date}} {{period}})</label><textarea id="etHtml" class="textarea mono" style="min-height:140px;" required>${escapeHtml(tpl?.body_html || "<div dir='rtl'><h3>{{name}} گرامی</h3><p></p></div>")}</textarea></div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="emailTplForm" class="btn btn-primary">ذخیره قالب</button>`,
  };
}

function renderDeptSelect(id, currentVal = '', orgUnits = []) {
  const units = (orgUnits || []).filter((u) => u.unit_type !== 'executive');
  if (!units.length) {
    return `<input id="${escapeHtml(id)}" class="input" value="${escapeHtml(currentVal)}" required />`;
  }
  const hasCurrent = !currentVal || units.some((u) => u.name === currentVal);
  return `
    <select id="${escapeHtml(id)}" class="select" required>
      ${!hasCurrent ? `<option value="${escapeHtml(currentVal)}" selected>${escapeHtml(currentVal)}</option>` : ''}
      ${units.map((u) => `<option value="${escapeHtml(u.name)}" ${u.name === currentVal ? 'selected' : ''}>${escapeHtml(u.name)}</option>`).join('')}
    </select>
  `;
}

export function buildOrgUnitModal(units = [], unit = null, defaultParentId = '') {
  const typeOptions = [
    { id: 'executive', label: 'مدیریت ارشد (ریشه)' },
    { id: 'deputy', label: 'معاونت' },
    { id: 'directorate', label: 'مدیریت' },
    { id: 'department', label: 'واحد / دپارتمان' },
    { id: 'team', label: 'تیم کاری' },
  ];
  const parentId = unit ? (unit.parent_id || '') : (defaultParentId || '');
  const availParents = (units || []).filter((u) => !unit || u.id !== unit.id);
  return {
    title: unit ? `ویرایش واحد: ${unit.name}` : 'افزودن واحد سازمانی جدید',
    body: `
      <form id="orgUnitForm" class="stack">
        <input type="hidden" id="ouId" value="${unit ? escapeHtml(unit.id) : ''}" />
        <div class="grid-2">
          <div class="field"><label class="label">نام واحد سازمانی</label><input id="ouName" class="input" value="${escapeHtml(unit?.name || '')}" required maxlength="80" /></div>
          <div class="field"><label class="label">کد واحد</label><input id="ouCode" class="input mono" value="${escapeHtml(unit?.code || '')}" placeholder="UNIT-NEW" required maxlength="24" /></div>
        </div>
        <div class="grid-2">
          <div class="field">
            <label class="label">نوع واحد</label>
            <select id="ouType" class="select">
              ${typeOptions.map((t) => `<option value="${t.id}" ${(unit?.unit_type || 'department') === t.id ? 'selected' : ''}>${t.label}</option>`).join('')}
            </select>
          </div>
          <div class="field">
            <label class="label">واحد بالادستی</label>
            <select id="ouParent" class="select">
              <option value="">بدون بالادستی (ریشه)</option>
              ${availParents.map((u) => `<option value="${escapeHtml(u.id)}" ${parentId === u.id ? 'selected' : ''}>${escapeHtml(u.name)}</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="grid-2">
          <div class="field"><label class="label">نام مدیر / مسئول واحد</label><input id="ouMgr" class="input" value="${escapeHtml(unit?.manager_name || '')}" maxlength="80" /></div>
          <div class="field"><label class="label">ترتیب نمایش</label><input id="ouSort" class="input tnum" type="number" min="0" max="999" value="${unit?.sort_order ?? 10}" /></div>
        </div>
        <div class="field"><label class="label">توضیح کوتاه (نمایش هنگام هاور)</label><input id="ouDesc" class="input" value="${escapeHtml(unit?.description || '')}" maxlength="240" /></div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="orgUnitForm" class="btn btn-primary">${unit ? 'ذخیره تغییرات' : 'ثبت واحد'}</button>`,
  };
}

export function buildCampaignModal(templates, orgUnits = []) {
  return {
    title: 'ایجاد کمپین ایمیل سازمانی',
    body: `
      <form id="campaignForm" class="stack">
        <div class="field"><label class="label">عنوان کمپین</label><input id="cpName" class="input" required /></div>
        <div class="field">
          <label class="label">قالب ایمیل</label>
          <select id="cpTpl" class="select">
            ${(templates || []).map((t) => `<option value="${t.id}">${escapeHtml(t.name)} — ${escapeHtml(t.subject)}</option>`).join('')}
          </select>
        </div>
        <div class="grid-2">
          <div class="field">
            <label class="label">گروه هدف</label>
            <select id="cpSeg" class="select">
              <option value="all_active">همه کارکنان فعال</option>
              <option value="department">واحد سازمانی مشخص</option>
              <option value="policy">سطح سیاست اعتباری</option>
              <option value="provider">کاربران تامین‌کننده</option>
            </select>
          </div>
          <div class="field">
            <label class="label">مقدار فیلتر (اختیاری)</label>
            <input id="cpVal" class="input" list="cpOrgUnitsList" placeholder="نام واحد یا POL-GOLD" />
            <datalist id="cpOrgUnitsList">${(orgUnits || []).map((u) => `<option value="${escapeHtml(u.name)}"></option>`).join('')}</datalist>
          </div>
        </div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="campaignForm" class="btn btn-primary">ذخیره پیش‌نویس</button>`,
  };
}

export function buildFaqModal(faq = null) {
  return {
    title: faq ? 'ویرایش پرسش پایگاه دانش' : 'افزودن پرسش متداول جدید',
    body: `
      <form id="faqForm" class="stack">
        <input type="hidden" id="fqId" value="${faq ? faq.id : ''}" />
        <div class="grid-2">
          <div class="field"><label class="label">دسته‌بندی</label><input id="fqCat" class="input" value="${escapeHtml(faq?.category || 'عمومی')}" required /></div>
          <div class="field"><label class="label">کلیدواژه‌ها (برای تطبیق)</label><input id="fqKeys" class="input" value="${escapeHtml(faq?.keywords || '')}" /></div>
        </div>
        <div class="field"><label class="label">پرسش</label><input id="fqQ" class="input" value="${escapeHtml(faq?.question || '')}" required /></div>
        <div class="field"><label class="label">پاسخ (فقط داده غیرمحرمانه و عمومی)</label><textarea id="fqA" class="textarea" required>${escapeHtml(faq?.answer || '')}</textarea></div>
        <div class="row">
          <label class="row text-sm"><input id="fqPub" type="checkbox" ${!faq || faq.is_public ? 'checked' : ''} /> عمومی</label>
          <label class="row text-sm"><input id="fqAct" type="checkbox" ${!faq || faq.is_active ? 'checked' : ''} /> فعال</label>
        </div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="faqForm" class="btn btn-primary">ذخیره</button>`,
  };
}

export function buildTicketModal(ticket) {
  return {
    title: `تیکت ${ticket.id} — ${ticket.subject}`,
    body: `
      <div class="stack">
        <div class="grid-2 text-xs">
          <div>متقاضی: <strong>${escapeHtml(ticket.requester_name)}</strong></div>
          <div>تماس: <span class="mono">${escapeHtml(ticket.contact_phone || ticket.contact_email || '—')}</span></div>
        </div>
        <div class="stack-sm" style="max-height:220px;overflow-y:auto;border:1px solid var(--border);border-radius:10px;padding:10px;background:var(--surface-alt);">
          ${(ticket.messages || []).map((m) => `
            <div class="chat-bubble ${m.sender_type === 'agent' ? 'chat-user' : 'chat-auto'}" style="max-width:100%;">
              <div class="text-xs" style="opacity:0.75;margin-bottom:2px;">${escapeHtml(m.sender_name)} (${escapeHtml(m.sender_type)})</div>
              <div>${escapeHtml(m.body)}</div>
            </div>
          `).join('')}
        </div>
        <form id="ticketReplyForm" class="stack-sm">
          <input type="hidden" id="trId" value="${escapeHtml(ticket.id)}" />
          <div class="field">
            <label class="label">تغییر وضعیت تیکت</label>
            <select id="trStatus" class="select">
              <option value="open" ${ticket.status === 'open' ? 'selected' : ''}>باز</option>
              <option value="in_progress" ${ticket.status === 'in_progress' ? 'selected' : ''}>در حال بررسی</option>
              <option value="waiting_user" ${ticket.status === 'waiting_user' ? 'selected' : ''}>در انتظار کاربر</option>
              <option value="resolved" ${ticket.status === 'resolved' ? 'selected' : ''}>حل‌شده</option>
              <option value="closed" ${ticket.status === 'closed' ? 'selected' : ''}>بسته</option>
            </select>
          </div>
          <div class="field"><label class="label">پاسخ کارشناس</label><textarea id="trBody" class="textarea" required></textarea></div>
        </form>
      </div>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">بستن</button><button type="submit" form="ticketReplyForm" class="btn btn-primary">ثبت پاسخ</button>`,
  };
}

export function buildRoleModal(catalog, role = null) {
  const assigned = new Set(role?.permissions || []);
  return {
    title: role ? `ویرایش مجوزهای نقش: ${role.name}` : 'ایجاد نقش سفارشی جدید',
    body: `
      <form id="roleForm" class="stack">
        <input type="hidden" id="rlIsEdit" value="${role ? '1' : '0'}" />
        <div class="grid-2">
          <div class="field"><label class="label">شناسه انگلیسی نقش</label><input id="rlId" class="input mono" value="${escapeHtml(role?.id || '')}" ${role ? 'readonly' : 'required'} placeholder="ops_manager" /></div>
          <div class="field"><label class="label">نام فارسی</label><input id="rlName" class="input" value="${escapeHtml(role?.name || '')}" required /></div>
        </div>
        <div class="field"><label class="label">توضیحات</label><input id="rlDesc" class="input" value="${escapeHtml(role?.description || '')}" /></div>
        <div class="field">
          <label class="label">مجوزها (${toFa(catalog.length)} مورد)</label>
          <div class="perm-grid" style="max-height:260px;overflow-y:auto;">
            ${catalog.map((p) => `
              <label class="perm-item">
                <input type="checkbox" name="rlPerm" value="${escapeHtml(p.key)}" ${assigned.has(p.key) ? 'checked' : ''} />
                <span><strong>${escapeHtml(p.group)}:</strong> ${escapeHtml(p.label)}</span>
              </label>
            `).join('')}
          </div>
        </div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="roleForm" class="btn btn-primary">ذخیره نقش</button>`,
  };
}

export function buildAdminUserModal(roles, orgUnits = []) {
  return {
    title: 'افزودن کاربر مدیریتی جدید',
    body: `
      <form id="adminUserForm" class="stack">
        <div class="grid-2">
          <div class="field"><label class="label">نام و نام خانوادگی</label><input id="auName" class="input" required /></div>
          <div class="field"><label class="label">ایمیل سازمانی</label><input id="auEmail" class="input mono" type="email" required /></div>
        </div>
        <div class="grid-2">
          <div class="field">
            <label class="label">نقش</label>
            <select id="auRole" class="select">
              ${(roles || []).map((r) => `<option value="${escapeHtml(r.id)}">${escapeHtml(r.name)}</option>`).join('')}
            </select>
          </div>
          <div class="field"><label class="label">واحد سازمانی</label>${renderDeptSelect('auDept', '', orgUnits)}</div>
        </div>
        <div class="field"><label class="label">رمز عبور اولیه (حداقل ۱۰ کاراکتر)</label><input id="auPwd" class="input ltr" type="password" minlength="10" required /></div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="adminUserForm" class="btn btn-primary">ثبت کاربر</button>`,
  };
}

export function buildEditEmpModal(emp, policies, orgUnits = []) {
  return {
    title: `ویرایش مشخصات: ${emp.full_name}`,
    body: `
      <form id="editEmpForm" class="stack">
        <input type="hidden" id="eeId" value="${escapeHtml(emp.id)}" />
        <div class="grid-2">
          <div class="field"><label class="label">نام و نام خانوادگی</label><input id="eeName" class="input" value="${escapeHtml(emp.full_name)}" required /></div>
          <div class="field"><label class="label">واحد سازمانی</label>${renderDeptSelect('eeDept', emp.department, orgUnits)}</div>
        </div>
        <div class="grid-2">
          <div class="field"><label class="label">عنوان شغلی</label><input id="eeTitle" class="input" value="${escapeHtml(emp.job_title)}" required /></div>
          <div class="field"><label class="label">تاریخ انقضا</label><input id="eeValid" class="input mono" value="${escapeHtml(emp.valid_until)}" required /></div>
        </div>
        <div class="grid-2">
          <div class="field">
            <label class="label">سیاست اعتبار</label>
            <select id="eePol" class="select">
              ${(policies || []).map((p) => `<option value="${escapeHtml(p.id)}" ${p.id === emp.policy_id ? 'selected' : ''}>${escapeHtml(p.name)}</option>`).join('')}
            </select>
          </div>
          <div class="field"><label class="label">سقف اعتبار (حداقل تخصیصی: ${formatExactToman(emp.allocated_toman)})</label><input id="eeLimit" class="input tnum" type="number" min="${emp.allocated_toman}" value="${emp.total_limit_toman}" required /></div>
        </div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="editEmpForm" class="btn btn-primary">ذخیره تغییرات</button>`,
  };
}

export function buildNewPolicyModal() {
  return {
    title: 'تعریف سیاست اعتبار جدید',
    body: `
      <form id="newPolicyForm" class="stack">
        <div class="grid-2">
          <div class="field"><label class="label">کد سیاست</label><input id="npId" class="input mono" placeholder="POL-INTERN" required /></div>
          <div class="field"><label class="label">نام سیاست</label><input id="npName" class="input" required /></div>
        </div>
        <div class="grid-2">
          <div class="field"><label class="label">سقف اعتبار (تومان)</label><input id="npLimit" class="input tnum" type="number" value="40000000" required /></div>
          <div class="field"><label class="label">مدت (ماه)</label><input id="npDur" class="input tnum" type="number" value="10" required /></div>
        </div>
        <div class="field"><label class="label">مدل حقوقی</label><input id="npLegal" class="input" value="اعتبار سازمانی با تعهد اصلی سازمان" required /></div>
        <div class="field">
          <label class="label">روش تسویه</label>
          <select id="npMode" class="select">
            <option value="payroll_deduction">کسر از حقوق</option>
            <option value="direct_payment">پرداخت مستقیم</option>
          </select>
        </div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="newPolicyForm" class="btn btn-primary">ثبت سیاست</button>`,
  };
}

export function buildEditProviderModal(prov) {
  let tags = [];
  let cats = [];
  try { tags = Array.isArray(prov.card_tags) ? prov.card_tags : JSON.parse(prov.card_tags_json || '[]'); } catch { tags = []; }
  try { cats = Array.isArray(prov.card_categories) ? prov.card_categories : JSON.parse(prov.card_categories_json || '[]'); } catch { cats = []; }
  const feePct = (Number(prov.fee_bps || 0) / 100).toFixed(2).replace(/\.?0+$/, '');
  const catSet = new Set(cats);
  const subVal = prov.card_subtitle || '';
  const descVal = prov.card_description || prov.stores_summary || '';
  const colorVal = /^#[0-9a-fA-F]{6}$/.test(prov.color_hex || '') ? prov.color_hex : '#0f766e';

  return {
    title: `ویرایش تامین‌کننده و کارت نمایشی: ${prov.name}`,
    body: `
      <form id="editProvForm" class="stack">
        <input type="hidden" id="epId" value="${escapeHtml(prov.id)}" />
        <div class="grid-2">
          <div class="field"><label class="label">نام تامین‌کننده</label><input id="epName" class="input" value="${escapeHtml(prov.name)}" required /></div>
          <div class="field">
            <label class="label">وضعیت نمایش و فعالیت</label>
            <select id="epStatus" class="select">
              <option value="active" ${prov.status === 'active' ? 'selected' : ''}>فعال</option>
              <option value="pilot" ${prov.status === 'pilot' ? 'selected' : ''}>پایلوت</option>
              <option value="disabled" ${prov.status === 'disabled' ? 'selected' : ''}>غیرفعال</option>
            </select>
          </div>
        </div>
        <div class="grid-3">
          <div class="field"><label class="label">درصد کارمزد (٪)</label><input id="epFeePct" class="input tnum" type="number" step="0.01" min="0" max="25" value="${escapeHtml(feePct)}" required /></div>
          <div class="field"><label class="label">حداکثر اقساط (ماه)</label><input id="epMaxInst" class="input tnum" type="number" min="1" max="36" value="${Number(prov.max_installments || 12)}" required /></div>
          <div class="field"><label class="label">رنگ شاخص کارت</label><input id="epColor" class="input" type="color" value="${escapeHtml(colorVal)}" style="padding:3px;height:40px;" /></div>
        </div>
        <div class="field"><label class="label">زیرعنوان روی کارت صفحه اصلی</label><input id="epSub" class="input" maxlength="100" value="${escapeHtml(subVal)}" placeholder="مثلاً: خرید اقساطی آنلاین و پذیرندگان" /></div>
        <div class="field"><label class="label">توضیح نمایشی روی کارت</label><textarea id="epDesc" class="textarea" maxlength="320" rows="2" placeholder="توضیح کوتاه خدمات پذیرنده روی صفحه اصلی">${escapeHtml(descVal)}</textarea></div>
        <div class="field"><label class="label">برچسب‌ها / دسته‌های روی کارت (با ویرگول جدا کنید)</label><input id="epTags" class="input" value="${escapeHtml(tags.join('، '))}" placeholder="دیجی‌کالا، کالای دیجیتال، لوازم خانگی" /></div>
        <div class="field">
          <label class="label">تخصیص به فیلترهای صفحه اصلی</label>
          <div class="row" style="gap:14px;flex-wrap:wrap;padding:6px 0;">
            <label class="row text-sm" style="gap:6px;"><input type="checkbox" class="ep-cat-cb" value="online" ${catSet.has('online') ? 'checked' : ''} /> خرید آنلاین</label>
            <label class="row text-sm" style="gap:6px;"><input type="checkbox" class="ep-cat-cb" value="store" ${catSet.has('store') ? 'checked' : ''} /> حضوری</label>
            <label class="row text-sm" style="gap:6px;"><input type="checkbox" class="ep-cat-cb" value="welfare" ${catSet.has('welfare') ? 'checked' : ''} /> رفاهی و بیمه</label>
          </div>
        </div>
        <div class="field"><label class="label">Base URL (HTTPS)</label><input id="epUrl" class="input mono" type="url" value="${escapeHtml(prov.base_url)}" required /></div>
        <div class="grid-2">
          <div class="field"><label class="label">احراز اصالت</label><input id="epAuth" class="input mono" value="${escapeHtml(prov.auth_scheme)}" required /></div>
          <label class="row text-sm" style="align-self:end;padding-bottom:8px;"><input id="epDeliv" type="checkbox" ${prov.requires_delivery_confirm ? 'checked' : ''} /> نیازمند اعلام تحویل (deliver)</label>
        </div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="editProvForm" class="btn btn-primary">ذخیره تغییرات</button>`,
  };
}

export function buildNewReconModal() {
  return {
    title: 'ثبت مورد مغایرت مالی جدید',
    body: `
      <form id="newReconForm" class="stack">
        <div class="grid-2">
          <div class="field">
            <label class="label">تامین‌کننده</label>
            <select id="nrProv" class="select">
              <option value="tara">تارا</option>
              <option value="digipay">دیجی‌پی</option>
              <option value="nesiba">نسیبا</option>
            </select>
          </div>
          <div class="field"><label class="label">شناسه تراکنش</label><input id="nrTx" class="input mono" placeholder="TX-..." /></div>
        </div>
        <div class="grid-2">
          <div class="field"><label class="label">مبلغ ثبت سازمان (تومان)</label><input id="nrRasa" class="input tnum" type="number" min="0" value="0" required /></div>
          <div class="field"><label class="label">مبلغ گزارش تامین‌کننده (تومان)</label><input id="nrProvAmt" class="input tnum" type="number" min="0" value="0" required /></div>
        </div>
        <div class="field"><label class="label">شرح مغایرت</label><textarea id="nrReason" class="textarea" required></textarea></div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="newReconForm" class="btn btn-primary">ثبت مغایرت</button>`,
  };
}

export function buildNewAppendixModal() {
  return {
    title: 'افزودن قلم هزینه / تعهد مالی',
    body: `
      <form id="newAppendixForm" class="stack">
        <div class="field"><label class="label">عنوان قلم</label><input id="naTitle" class="input" required /></div>
        <div class="field"><label class="label">مبنای برآورد</label><input id="naBasis" class="input" required /></div>
        <div class="grid-2">
          <div class="field"><label class="label">واحد مسئول</label><input id="naOwner" class="input" value="مالی و بازرگانی" required /></div>
          <div class="field"><label class="label">مبلغ برآورد (تومان)</label><input id="naAmt" class="input tnum" type="number" min="0" value="0" /></div>
        </div>
      </form>
    `,
    foot: `<button type="button" class="btn btn-outline" data-action="close-modal">انصراف</button><button type="submit" form="newAppendixForm" class="btn btn-primary">ثبت قلم</button>`,
  };
}
