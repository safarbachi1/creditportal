// Formatting, status labels, and strict HTML/text escaping helpers.

const FA_DIGITS = ['۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹'];

export function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

export function toFa(value) {
  return String(value ?? '').replace(/\d/g, (d) => FA_DIGITS[Number(d)]);
}

export function formatIdFa(value) {
  if (value === null || value === undefined || value === '') return '—';
  return `<bdi dir="ltr" class="id-ltr">${escapeHtml(toFa(value))}</bdi>`;
}

export function formatToman(amount) {
  const n = Math.round(Number(amount || 0));
  if (Math.abs(n) >= 1_000_000_000) {
    return `${toFa((n / 1_000_000_000).toFixed(2).replace(/\.?0+$/, ''))} میلیارد تومان`;
  }
  if (Math.abs(n) >= 1_000_000 && n % 100_000 === 0) {
    return `${toFa((n / 1_000_000).toFixed(1).replace(/\.0$/, ''))} میلیون تومان`;
  }
  return `${toFa(n.toLocaleString('en-US'))} تومان`;
}

export function formatExactToman(amount) {
  const n = Math.round(Number(amount || 0));
  return `${toFa(n.toLocaleString('en-US'))} تومان`;
}

export function formatDateTimeFa(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return escapeHtml(iso);
  const hh = String(d.getHours()).padStart(2, '0');
  const mm = String(d.getMinutes()).padStart(2, '0');
  try {
    const datePart = new Intl.DateTimeFormat('fa-IR-u-ca-persian', {
      year: 'numeric', month: '2-digit', day: '2-digit',
    }).format(d);
    return `${datePart} - ${toFa(hh)}:${toFa(mm)}`;
  } catch {
    return escapeHtml(iso.slice(0, 16).replace('T', ' '));
  }
}

export const ROLE_LABELS = {
  superadmin: 'مدیر کل سامانه',
  hr: 'منابع انسانی',
  finance: 'مالی و تطبیق',
  it: 'فناوری اطلاعات و امنیت',
  auditor: 'بازرسی و حسابرسی',
  employee: 'کارمند',
};

export const EMP_STATUS_MAP = {
  active: { label: 'فعال', cls: 'badge-success' },
  pending: { label: 'در انتظار احراز', cls: 'badge-warning' },
  suspended: { label: 'تعلیق‌شده', cls: 'badge-danger' },
  exited: { label: 'خروج از سازمان', cls: 'badge-neutral' },
};

export const TX_STATE_MAP = {
  INITIATED: { label: 'شروع‌شده', cls: 'badge-neutral' },
  RESERVED: { label: 'رزرو موقت', cls: 'badge-warning' },
  AUTHORIZED: { label: 'مجوز صادرشده', cls: 'badge-info' },
  VERIFIED: { label: 'تاییدشده (Verify)', cls: 'badge-success' },
  DELIVERED: { label: 'تحویل‌ثبت‌شده (Deliver)', cls: 'badge-primary' },
  RELEASED: { label: 'آزادسازی رزرو', cls: 'badge-info' },
  REVERSED: { label: 'برگشت‌خورده (Reverse)', cls: 'badge-info' },
  REFUNDED: { label: 'عودت‌یافته (Refund)', cls: 'badge-info' },
  FAILED: { label: 'ناموفق', cls: 'badge-danger' },
  CANCELLED: { label: 'لغوشده', cls: 'badge-neutral' },
  EXPIRED: { label: 'منقضی', cls: 'badge-neutral' },
};

export const LEDGER_ACTION_MAP = {
  ALLOCATE: { label: 'تخصیص اولیه', cls: 'badge-primary' },
  REALLOCATE: { label: 'اصلاح سهمیه', cls: 'badge-info' },
  RESERVE: { label: 'رزرو اعتبار', cls: 'badge-warning' },
  CAPTURE: { label: 'مصرف قطعی', cls: 'badge-danger' },
  RELEASE: { label: 'آزادسازی رزرو', cls: 'badge-success' },
  REFUND: { label: 'عودت وجه', cls: 'badge-success' },
  REVERSE: { label: 'برگشت تراکنش', cls: 'badge-success' },
  REPAYMENT: { label: 'بازپرداخت قسط', cls: 'badge-neutral' },
  ADJUSTMENT: { label: 'اصلاح دستی', cls: 'badge-warning' },
};

export const RECON_STATUS_MAP = {
  open: { label: 'مغایرت باز', cls: 'badge-danger' },
  investigating: { label: 'در حال بررسی', cls: 'badge-warning' },
  resolved: { label: 'تطبیق‌شده', cls: 'badge-success' },
};

export const MISMATCH_LABELS = {
  fee_variance: 'اختلاف کارمزد',
  missing_webhook: 'تاخیر/نبود وب‌هوک',
  refund_delay: 'تاخیر مرجوعی',
  status_drift: 'اختلاف وضعیت',
  employee_dispute: 'گزارش کارمند',
  matched: 'تطبیق کامل',
};

export function badge(label, cls = 'badge-neutral') {
  return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
}
