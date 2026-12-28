// Adaptive A4 / A5 report builder, live paper preview, and true-dimension print engine.

import { icon } from './icons.js';
import {
  EMP_STATUS_MAP,
  escapeHtml,
  formatDateTimeFa,
  MISMATCH_LABELS,
  RECON_STATUS_MAP,
  ROLE_LABELS,
  toFa,
  TX_STATE_MAP,
} from './utils.js';

export const REPORT_SOURCES = [
  { id: 'credit_balances', label: 'مصرف و مانده اعتبار' },
  { id: 'transactions', label: 'تراکنش‌ها و رهگیری' },
  { id: 'installments', label: 'اقساط و کسر از حقوق' },
  { id: 'reconciliations', label: 'مغایرت‌های مالی' },
  { id: 'communications', label: 'پیامک و ایمیل' },
  { id: 'support', label: 'تیکت‌های پشتیبانی' },
  { id: 'audit', label: 'امنیت و ممیزی' },
];

const PAPER_DIMS = {
  A4: { w: 210, h: 297, label: 'A4', margins: { compact: 8, normal: 12, wide: 16 } },
  A5: { w: 148, h: 210, label: 'A5', margins: { compact: 6, normal: 8, wide: 11 } },
};

const CURRENCY_COLS = new Set([
  'سقف کل', 'تخصیص‌یافته', 'مصرف', 'رزرو', 'بدهی',
  'مبلغ', 'کارمزد', 'ثبت سازمان', 'گزارش تامین‌کننده', 'اختلاف',
]);

const COMPACT_COLS = new Set([
  'ردیف', 'شناسه', 'شناسه قسط', 'کد تیکت', 'نوبت', 'اقساط',
  'کانال', 'درگاه', 'حالت', 'سطح', 'اولویت', 'وضعیت', 'نتیجه',
  'نوع مغایرت', 'نقش', 'شیوه تسویه', 'تاریخ', 'سررسید', 'زمان',
]);

const WIDE_COLS = new Set([
  'نام و نام خانوادگی', 'کارمند', 'متقاضی', 'موضوع', 'موضوع/رویداد',
  'شرح', 'پذیرنده', 'عملیات', 'گیرنده (ماسک)', 'کد رهگیری', 'سیاست',
  'تراکنش', 'هدف', 'واحد', 'تامین‌کننده', 'اقدام‌کننده',
]);

const EXTRA_STATUS_LABELS = {
  open: 'باز',
  in_progress: 'در حال پیگیری',
  answered: 'پاسخ‌داده‌شده',
  closed: 'بسته',
  resolved: 'تطبیق‌شده',
  sent: 'ارسال‌شده',
  delivered: 'تحویل‌شده',
  simulated: 'آزمایشی',
  queued: 'در صف',
  failed: 'ناموفق',
  error: 'خطا',
  success: 'موفق',
  blocked: 'مسدودشده',
  denied: 'غیرمجاز',
  ok: 'موفق',
  low: 'کم',
  normal: 'عادی',
  medium: 'متوسط',
  high: 'بالا',
  urgent: 'فوری',
  info: 'اطلاع',
  warning: 'هشدار',
  critical: 'بحرانی',
  paid: 'پرداخت‌شده',
  deducted: 'کسر‌شده',
  upcoming: 'سررسید آتی',
  overdue: 'معوق',
  scheduled: 'زمان‌بندی‌شده',
  payroll: 'کسر از حقوق',
  direct: 'پرداخت مستقیم',
  manual: 'دستی',
  api: 'وب‌سرویس',
  sandbox: 'آزمایشی',
  live: 'عملیاتی',
  online: 'آنلاین',
  in_store: 'حضوری',
  barcode: 'بارکد',
};

const PRIORITY_KEEP_RULES = [
  'نام', 'کارمند', 'متقاضی', 'موضوع', 'تامین‌کننده', 'مبلغ',
  'سقف کل', 'مصرف', 'رزرو', 'بدهی', 'اختلاف', 'وضعیت',
  'سررسید', 'تاریخ', 'زمان', 'عملیات', 'کد تیکت', 'کانال',
  'گیرنده', 'اقدام‌کننده', 'نوع مغایرت', 'نوبت',
];

const ISO_RE = /^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2})/;
const LTR_TOKEN_RE = /^[A-Za-z0-9._:@/+\-]+$/;
const MM_TO_PX = 96 / 25.4;

export function createDefaultReportConfig() {
  return {
    paper: 'A4',
    orientation: 'portrait',
    margin: 'normal',
    density: 'auto',
    zoom: 'fit',
    showHeader: true,
    showSummary: true,
    showRowNo: true,
    showFooter: true,
    showSignatures: true,
    showGuides: false,
    customTitle: '',
    customSubtitle: '',
    footerNote: 'سند رسمی گزارش‌ساز سامانه اعتبار و خدمات رفاهی سازمان',
    search: '',
    sortCol: -1,
    sortDir: 'asc',
    selectedCols: null, // null means all columns active
    reportKeyForCols: null,
  };
}

export function ensureReportConfig(state) {
  if (!state.reportCfg) {
    state.reportCfg = createDefaultReportConfig();
  }
  const r = state.reportData;
  if (r && state.reportCfg.reportKeyForCols !== r.report_key) {
    state.reportCfg.reportKeyForCols = r.report_key;
    state.reportCfg.selectedCols = (r.columns || []).map((_, idx) => idx);
    state.reportCfg.customTitle = '';
    state.reportCfg.sortCol = -1;
    state.reportCfg.sortDir = 'asc';
    state.reportCfg.search = '';
  }
  return state.reportCfg;
}

export function getPaperSpec(cfg) {
  const base = PAPER_DIMS[cfg.paper === 'A5' ? 'A5' : 'A4'];
  const isLand = cfg.orientation === 'landscape';
  const widthMm = isLand ? base.h : base.w;
  const heightMm = isLand ? base.w : base.h;
  const marginMm = base.margins[cfg.margin] ?? base.margins.normal;
  const printWidthMm = widthMm - marginMm * 2;
  const printHeightMm = heightMm - marginMm * 2;
  // Minimum comfortable column width in mm so Persian headers/values stay crisp
  const minColMm = cfg.paper === 'A5' ? 18.0 : 18.5;
  const recommendedMaxCols = Math.max(3, Math.floor(printWidthMm / minColMm));
  return {
    paper: cfg.paper === 'A5' ? 'A5' : 'A4',
    orientation: isLand ? 'landscape' : 'portrait',
    label: `${base.label} ${isLand ? 'افقی' : 'عمودی'}`,
    widthMm,
    heightMm,
    marginMm,
    printWidthMm,
    printHeightMm,
    recommendedMaxCols,
    sizeCss: `${widthMm}mm ${heightMm}mm`,
  };
}

export function pickAutoFitColumns(columns, spec, includeRowNo) {
  const maxDataCols = Math.max(2, spec.recommendedMaxCols - (includeRowNo ? 1 : 0));
  if (columns.length <= maxDataCols) {
    return columns.map((_, i) => i);
  }
  const scored = columns.map((name, idx) => {
    const ruleIdx = PRIORITY_KEEP_RULES.findIndex((p) => String(name).includes(p));
    const score = ruleIdx >= 0 ? 100 - ruleIdx : 10;
    return { idx, score };
  });
  return scored
    .sort((a, b) => b.score - a.score || a.idx - b.idx)
    .slice(0, maxDataCols)
    .map((x) => x.idx)
    .sort((a, b) => a - b);
}

function isCurrencyCol(name) {
  return CURRENCY_COLS.has(String(name || '').trim());
}

function formatCellDisplay(raw, colName) {
  if (raw === null || raw === undefined || raw === '') return { text: '—', kind: 'text' };
  const name = String(colName || '').trim();
  const str = String(raw);

  if (isCurrencyCol(name)) {
    const num = Number(raw);
    if (!Number.isNaN(num)) {
      const sign = num < 0 ? '−' : '';
      return { text: `${sign}${toFa(Math.abs(Math.round(num)).toLocaleString('en-US'))}`, kind: 'num' };
    }
  }
  if (name === 'وضعیت' || name === 'نتیجه' || name === 'اولویت' || name === 'سطح' || name === 'شیوه تسویه' || name === 'حالت' || name === 'کانال') {
    const low = str.toLowerCase();
    const mapped =
      TX_STATE_MAP[str]?.label
      || EMP_STATUS_MAP[low]?.label
      || RECON_STATUS_MAP[low]?.label
      || EXTRA_STATUS_LABELS[low];
    if (mapped) return { text: mapped, kind: 'badge' };
  }
  if (name === 'نوع مغایرت') {
    if (MISMATCH_LABELS[str]) return { text: MISMATCH_LABELS[str], kind: 'text' };
  }
  if (name === 'نقش') {
    if (ROLE_LABELS[str]) return { text: ROLE_LABELS[str], kind: 'text' };
  }
  if (ISO_RE.test(str)) {
    const formatted = formatDateTimeFa(str).replace(' - ', '\n');
    return { text: formatted, kind: 'date' };
  }
  if (LTR_TOKEN_RE.test(str) && /[A-Za-z0-9]/.test(str)) {
    return { text: str, kind: 'ltr' };
  }
  if (typeof raw === 'number' || /^\d+$/.test(str)) {
    return { text: toFa(str), kind: 'num' };
  }
  return { text: str, kind: 'text' };
}

function getColumnWeight(name, sampleRows, colIdx) {
  const n = String(name || '').trim();
  if (n === 'ردیف') return 0.55;
  if (n === 'نوبت' || n === 'اقساط' || n === 'کانال' || n === 'سطح' || n === 'اولویت') return 0.85;
  if (isCurrencyCol(n)) return 1.3;
  if (n === 'شناسه' || n === 'شناسه قسط' || n === 'کد تیکت') return 0.95;
  if (n === 'زمان' || n === 'تاریخ' || n === 'سررسید') return 1.08;
  if (n === 'وضعیت' || n === 'نتیجه') return 0.98;

  let maxLen = n.length;
  for (let i = 0; i < Math.min(sampleRows.length, 40); i += 1) {
    const s = String(sampleRows[i]?.[colIdx] ?? '');
    if (s.length > maxLen) maxLen = s.length;
  }
  if (WIDE_COLS.has(n)) return Math.min(1.78, Math.max(1.2, maxLen / 12));
  if (COMPACT_COLS.has(n)) return Math.min(1.18, Math.max(0.84, maxLen / 14));
  return Math.min(1.62, Math.max(0.92, maxLen / 13));
}

function getTypography(spec, totalCols, density) {
  const avgMm = spec.printWidthMm / Math.max(1, totalCols);
  let fontPt;
  let padYmm;
  let padXmm;
  let lineHeight;

  if (density === 'compact') {
    fontPt = spec.paper === 'A5' ? 6.0 : 6.7;
    padYmm = 1.05;
    padXmm = 1.1;
    lineHeight = 1.32;
  } else if (density === 'comfortable') {
    fontPt = spec.paper === 'A5' ? 7.3 : 8.5;
    padYmm = 2.0;
    padXmm = 1.8;
    lineHeight = 1.5;
  } else if (density === 'normal') {
    fontPt = spec.paper === 'A5' ? 6.8 : 7.8;
    padYmm = 1.45;
    padXmm = 1.4;
    lineHeight = 1.4;
  } else {
    // Auto density tailored to exact physical mm per column
    if (avgMm >= 28) { fontPt = spec.paper === 'A5' ? 7.5 : 8.6; padYmm = 1.85; padXmm = 1.7; }
    else if (avgMm >= 22) { fontPt = spec.paper === 'A5' ? 6.9 : 7.9; padYmm = 1.5; padXmm = 1.35; }
    else if (avgMm >= 17) { fontPt = spec.paper === 'A5' ? 6.3 : 7.1; padYmm = 1.25; padXmm = 1.05; }
    else { fontPt = spec.paper === 'A5' ? 5.6 : 6.3; padYmm = 1.0; padXmm = 0.85; }
    lineHeight = 1.38;
  }

  return {
    fontPt,
    headerFontPt: Math.min(fontPt + 0.2, 8.8),
    padYmm,
    padXmm,
    lineHeight,
    avgColMm: avgMm,
  };
}

function estimateRowHeightMm(displayCells, colWidthsMm, typo) {
  // Approximate character width in mm for IRANSansFaNum at fontPt (1pt ≈ 0.3528mm; avg glyph ≈ 0.56em)
  const charWidthMm = typo.fontPt * 0.3528 * 0.58;
  const lineHeightMm = typo.fontPt * 0.3528 * typo.lineHeight;
  let maxLines = 1;

  for (let i = 0; i < displayCells.length; i += 1) {
    const innerW = Math.max(4, colWidthsMm[i] - typo.padXmm * 2 - 0.6);
    const charsPerLine = Math.max(3, Math.floor(innerW / charWidthMm));
    const parts = String(displayCells[i].text || '').split('\n');
    let lines = 0;
    for (const part of parts) {
      lines += Math.max(1, Math.ceil((part.length || 1) / charsPerLine));
    }
    if (lines > maxLines) maxLines = lines;
  }
  return maxLines * lineHeightMm + typo.padYmm * 2 + 0.7;
}

function getTodayLabel(todayData) {
  if (todayData?.jalali_formatted) return todayData.jalali_formatted;
  try {
    return new Intl.DateTimeFormat('fa-IR-u-ca-persian', {
      year: 'numeric', month: 'long', day: 'numeric',
    }).format(new Date());
  } catch {
    return new Date().toLocaleDateString('fa-IR');
  }
}

export function computeReportLayout(reportData, cfg, todayData) {
  const spec = getPaperSpec(cfg);
  const rawCols = reportData?.columns || [];
  const rawRows = reportData?.rows || [];

  const validSelected = (Array.isArray(cfg.selectedCols) && cfg.selectedCols.length)
    ? cfg.selectedCols.filter((i) => i >= 0 && i < rawCols.length)
    : rawCols.map((_, i) => i);
  const activeColIdx = validSelected.length ? validSelected : (rawCols.length ? [0] : []);
  const activeColNames = activeColIdx.map((i) => rawCols[i]);

  // Filter rows via instant search
  const q = String(cfg.search || '').trim().toLowerCase();
  let filtered = rawRows.filter((row) => {
    if (!q) return true;
    return activeColIdx.some((ci) => {
      const raw = row[ci];
      const disp = formatCellDisplay(raw, rawCols[ci]).text;
      return String(raw ?? '').toLowerCase().includes(q) || disp.toLowerCase().includes(q);
    });
  });

  // Sort rows if requested
  if (cfg.sortCol >= 0 && cfg.sortCol < rawCols.length) {
    const sc = cfg.sortCol;
    const dir = cfg.sortDir === 'desc' ? -1 : 1;
    filtered = [...filtered].sort((a, b) => {
      const va = a[sc];
      const vb = b[sc];
      const na = Number(va);
      const nb = Number(vb);
      if (va !== '' && vb !== '' && !Number.isNaN(na) && !Number.isNaN(nb)) {
        return (na - nb) * dir;
      }
      return String(va ?? '').localeCompare(String(vb ?? ''), 'fa') * dir;
    });
  }

  // Build visible columns + weights normalized strictly to 100% (avoid duplicate `ردیف`)
  const hasNativeRowNo = activeColNames.some((n) => String(n).trim() === 'ردیف');
  const includeRowNo = Boolean(cfg.showRowNo && !hasNativeRowNo);
  const displayCols = includeRowNo ? ['ردیف', ...activeColNames] : [...activeColNames];
  const rawWeights = displayCols.map((name, idx) => {
    if (includeRowNo && idx === 0) return getColumnWeight('ردیف', filtered, -1);
    const origIdx = activeColIdx[includeRowNo ? idx - 1 : idx];
    return getColumnWeight(name, filtered, origIdx);
  });
  const totalWeight = rawWeights.reduce((acc, w) => acc + w, 0) || 1;
  const colWidthsPct = rawWeights.map((w) => Number(((w / totalWeight) * 100).toFixed(2)));
  // Correct rounding remainder on widest column so sum === 100.00 exactly
  const pctSum = colWidthsPct.reduce((a, b) => a + b, 0);
  if (colWidthsPct.length) {
    const widestIdx = colWidthsPct.indexOf(Math.max(...colWidthsPct));
    colWidthsPct[widestIdx] = Number((colWidthsPct[widestIdx] + (100 - pctSum)).toFixed(2));
  }
  const colWidthsMm = colWidthsPct.map((p) => (p / 100) * spec.printWidthMm);
  const typo = getTypography(spec, displayCols.length, cfg.density);

  // Format rows once
  const formattedRows = filtered.map((row, rowIndex) => {
    const cells = activeColIdx.map((ci) => formatCellDisplay(row[ci], rawCols[ci]));
    if (includeRowNo) {
      cells.unshift({ text: toFa(rowIndex + 1), kind: 'num' });
    }
    const rawCells = activeColIdx.map((ci) => row[ci]);
    if (includeRowNo) rawCells.unshift(rowIndex + 1);
    return {
      cells,
      rawCells,
      estMm: estimateRowHeightMm(cells, colWidthsMm, typo),
    };
  });

  // Compute vertical mm budgets per sheet (conservative safety margin = zero bottom clipping)
  const headerMm = cfg.showHeader ? (spec.paper === 'A5' ? 16.5 : 19.5) : 0;
  const summaryMm = cfg.showSummary ? (spec.paper === 'A5' ? 13.5 : 15.5) : 0;
  const footerMm = cfg.showFooter ? (spec.paper === 'A5' ? 7.5 : 9.0) : 0;
  const sigMm = cfg.showSignatures ? (spec.paper === 'A5' ? 17.5 : 22.0) : 0;
  const theadMm = typo.headerFontPt * 0.3528 * 1.45 + typo.padYmm * 2 + 2.0;
  const safetyMm = 3.5;

  const usableBaseMm = spec.printHeightMm - headerMm - footerMm - theadMm - safetyMm;
  const pages = [];

  if (!formattedRows.length) {
    pages.push({ rows: [], showSummary: cfg.showSummary, showSignatures: cfg.showSignatures });
  } else {
    let cursor = 0;
    while (cursor < formattedRows.length) {
      const isFirst = pages.length === 0;
      const avail = Math.max(18, usableBaseMm - (isFirst ? summaryMm : 0));
      let used = 0;
      const pageRows = [];

      while (cursor < formattedRows.length) {
        const h = formattedRows[cursor].estMm;
        if (pageRows.length > 0 && used + h > avail) break;
        pageRows.push(formattedRows[cursor]);
        used += h;
        cursor += 1;
      }
      pages.push({
        rows: pageRows,
        showSummary: isFirst && cfg.showSummary,
        showSignatures: false,
        usedMm: used,
        availMm: avail,
      });
    }

    // Reserve clean room for signature block on last page (or add a compact signature page if tight)
    if (cfg.showSignatures) {
      const last = pages[pages.length - 1];
      if (last.usedMm + sigMm <= last.availMm) {
        last.showSignatures = true;
      } else {
        pages.push({ rows: [], showSummary: false, showSignatures: true, usedMm: 0, availMm: usableBaseMm });
      }
    }
  }

  // Automatic KPI summary totals from filtered dataset
  const summaryMetrics = [
    { label: 'تعداد رکورد', value: `${toFa(filtered.length)} مورد` },
  ];
  const currencyTotals = [];
  for (let i = 0; i < activeColIdx.length; i += 1) {
    const ci = activeColIdx[i];
    const name = rawCols[ci];
    if (isCurrencyCol(name)) {
      const sum = filtered.reduce((acc, row) => acc + (Number(row[ci]) || 0), 0);
      currencyTotals.push({ label: `جمع ${name}`, value: `${toFa(Math.round(sum).toLocaleString('en-US'))} تومان` });
    }
  }
  const maxKpis = spec.paper === 'A5' ? 3 : 4;
  summaryMetrics.push(...currencyTotals.slice(0, maxKpis - 1));

  // Fit warning diagnostics (ignore intentionally narrow row-index column `ردیف`)
  const dataColWidthsMm = colWidthsMm.filter((_, idx) => String(displayCols[idx]).trim() !== 'ردیف');
  const narrowestColMm = Math.min(...(dataColWidthsMm.length ? dataColWidthsMm : [spec.printWidthMm]));
  const tooManyCols = displayCols.length > spec.recommendedMaxCols || narrowestColMm < 11.5;
  const fitStatus = tooManyCols
    ? {
      ok: false,
      level: 'warn',
      message: `تعداد ${toFa(displayCols.length)} ستون برای ${spec.label} فشرده است (پیشنهاد: حداکثر ${toFa(spec.recommendedMaxCols)} ستون یا تغییر به حالت افقی / تنظیم خودکار).`,
    }
    : {
      ok: true,
      level: 'ok',
      message: `منطبق بر ${spec.label} (${toFa(spec.widthMm)}×${toFa(spec.heightMm)} mm) · بدون بیرون‌زدگی · ${toFa(pages.length)} صفحه`,
    };

  const title = (cfg.customTitle || '').trim() || reportData?.title || 'گزارش جامع';
  const subtitle = (cfg.customSubtitle || '').trim() || (
    cfg.search ? `فیلتر فعال: «${cfg.search}»` : 'سامانه یکپارچه اعتبار و خدمات رفاهی سازمان'
  );
  const now = new Date();
  const timeStr = `${toFa(String(now.getHours()).padStart(2, '0'))}:${toFa(String(now.getMinutes()).padStart(2, '0'))}`;
  const generatedLabel = `${getTodayLabel(todayData)} · ساعت ${timeStr}`;
  const hasCurrencyCol = activeColNames.some((c) => isCurrencyCol(c));

  return {
    spec,
    cfg,
    title,
    subtitle,
    generatedLabel,
    displayCols,
    includeRowNo,
    activeColIdx,
    activeColNames,
    colWidthsPct,
    typo,
    pages,
    totalRows: filtered.length,
    rawTotalRows: rawRows.length,
    summaryMetrics,
    hasCurrencyCol,
    fitStatus,
    reportKey: reportData?.report_key || 'report',
  };
}

export function renderReportSheetHtml(layout, pageIdx, opts = {}) {
  const { spec, cfg, title, subtitle, generatedLabel, displayCols, colWidthsPct, typo, pages, summaryMetrics, hasCurrencyCol } = layout;
  const page = pages[pageIdx];
  const isPreview = Boolean(opts.forPreview);
  const showMarks = isPreview && cfg.showGuides;

  const sheetStyle = [
    `width:${spec.widthMm}mm`,
    `height:${spec.heightMm}mm`,
    `padding:${spec.marginMm}mm`,
    `--rp-font:${typo.fontPt}pt`,
    `--rp-hfont:${typo.headerFontPt}pt`,
    `--rp-py:${typo.padYmm}mm`,
    `--rp-px:${typo.padXmm}mm`,
    `--rp-lh:${typo.lineHeight}`,
  ].join(';');

  const safeGuideStyle = `top:${spec.marginMm}mm;right:${spec.marginMm}mm;bottom:${spec.marginMm}mm;left:${spec.marginMm}mm;`;

  return `
    <section class="rp-sheet ${spec.paper === 'A5' ? 'is-a5' : 'is-a4'} ${spec.orientation === 'landscape' ? 'is-land' : 'is-port'} ${showMarks ? 'has-guides' : ''}" style="${sheetStyle}">
      ${showMarks ? `
        <span class="rp-crop tl"></span><span class="rp-crop tr"></span>
        <span class="rp-crop bl"></span><span class="rp-crop br"></span>
        <div class="rp-safe-guide" style="${safeGuideStyle}"></div>
      ` : ''}

      <div class="rp-sheet-inner">
        ${cfg.showHeader ? `
          <header class="rp-doc-head">
            <div class="rp-brand">
              <div class="rp-brand-mark">${icon('shield', 'icon-sm')}</div>
              <div>
                <div class="rp-doc-title">${escapeHtml(title)}</div>
                <div class="rp-doc-sub">${escapeHtml(subtitle)}</div>
              </div>
            </div>
            <div class="rp-doc-meta tnum">
              <div><strong>تاریخ:</strong> ${escapeHtml(generatedLabel)}</div>
              <div><strong>کاغذ:</strong> ${escapeHtml(spec.label)} (${toFa(spec.widthMm)}×${toFa(spec.heightMm)}mm)${hasCurrencyCol ? ' · تومان' : ''}</div>
            </div>
          </header>
        ` : ''}

        ${page.showSummary ? `
          <div class="rp-kpis" style="grid-template-columns:repeat(${summaryMetrics.length}, minmax(0, 1fr));">
            ${summaryMetrics.map((m) => `
              <div class="rp-kpi">
                <span class="rp-kpi-lbl">${escapeHtml(m.label)}</span>
                <span class="rp-kpi-val tnum">${escapeHtml(m.value)}</span>
              </div>
            `).join('')}
          </div>
        ` : ''}

        ${page.rows.length || pageIdx === 0 ? `
          <div class="rp-table-box">
            <table class="rp-table">
              <colgroup>
                ${colWidthsPct.map((pct) => `<col style="width:${pct}%;" />`).join('')}
              </colgroup>
              <thead>
                <tr>
                  ${displayCols.map((col, idx) => `<th class="${layout.includeRowNo && idx === 0 ? 'rp-col-idx' : ''}">${escapeHtml(col)}</th>`).join('')}
                </tr>
              </thead>
              <tbody class="tnum">
                ${page.rows.length ? page.rows.map((r) => `
                  <tr>
                    ${r.cells.map((cell, ci) => {
                      const cls = [
                        (layout.includeRowNo && ci === 0) || String(displayCols[ci]).trim() === 'ردیف' ? 'rp-col-idx' : '',
                        cell.kind === 'num' ? 'rp-cell-num' : '',
                        cell.kind === 'ltr' ? 'rp-cell-ltr' : '',
                        cell.kind === 'date' ? 'rp-cell-date' : '',
                        cell.kind === 'badge' ? 'rp-cell-status' : '',
                      ].filter(Boolean).join(' ');
                      const text = escapeHtml(cell.text).replaceAll('\n', '<br>');
                      return `<td class="${cls}">${text}</td>`;
                    }).join('')}
                  </tr>
                `).join('') : `
                  <tr>
                    <td colspan="${displayCols.length}" class="rp-empty">داده‌ای با فیلتر انتخاب‌شده یافت نشد.</td>
                  </tr>
                `}
              </tbody>
            </table>
          </div>
        ` : ''}

        ${page.showSignatures ? `
          <div class="rp-sigs">
            <div class="rp-sig-box">
              <div class="rp-sig-role">تنظیم‌کننده گزارش</div>
              <div class="rp-sig-line">نام و امضا / تاریخ</div>
            </div>
            <div class="rp-sig-box">
              <div class="rp-sig-role">تاییدکننده مالی و تطبیق</div>
              <div class="rp-sig-line">نام و امضا / مهر</div>
            </div>
            <div class="rp-sig-box">
              <div class="rp-sig-role">مدیر مربوطه</div>
              <div class="rp-sig-line">نام و امضا / تاریخ</div>
            </div>
          </div>
        ` : ''}

        ${cfg.showFooter ? `
          <footer class="rp-doc-foot">
            <span>${escapeHtml(cfg.footerNote || 'سامانه اعتبار و خدمات رفاهی سازمان')}</span>
            <span class="tnum">صفحه ${toFa(pageIdx + 1)} از ${toFa(pages.length)}</span>
          </footer>
        ` : ''}
      </div>
    </section>
  `;
}

export function renderReportsBuilder(state) {
  const activeKey = state.reportKey || 'credit_balances';
  const r = state.reportData;
  const cfg = ensureReportConfig(state);
  const spec = getPaperSpec(cfg);
  const layout = r ? computeReportLayout(r, cfg, state.todayData) : null;
  const cols = r?.columns || [];
  const selectedSet = new Set(layout ? layout.activeColIdx : cols.map((_, i) => i));

  return `
    <div class="stack rp-studio no-print">
      <div class="card card-pad rp-toolbar">
        <div class="row-between" style="gap:12px;flex-wrap:wrap;margin-bottom:10px;">
          <div class="row" style="gap:10px;flex-wrap:wrap;">
            <h3 class="card-title">گزارش‌ساز جامع و چاپ استاندارد</h3>
            ${layout ? `
              <span class="badge ${layout.fitStatus.ok ? 'badge-success' : 'badge-warning'} tnum">
                ${escapeHtml(layout.fitStatus.ok ? `سازگار با ${spec.label} · ${toFa(layout.pages.length)} صفحه` : `توصیه تنظیم ستون‌ها (${toFa(layout.displayCols.length)} ستون)`)}
              </span>
            ` : ''}
          </div>
          <div class="row" style="gap:8px;flex-wrap:wrap;">
            <button type="button" class="btn btn-sm btn-outline" data-action="rp-autofit" title="انتخاب خودکار ستون‌های مناسب اندازه کاغذ">
              ${icon('sliders', 'icon-sm')} تنظیم خودکار ستون‌ها
            </button>
            <button type="button" class="btn btn-sm btn-success" data-action="rp-export-csv">
              ${icon('download', 'icon-sm')} خروجی CSV
            </button>
            <button type="button" class="btn btn-sm btn-primary" data-action="print-report">
              ${icon('printer', 'icon-sm')} چاپ / ذخیره PDF (${escapeHtml(spec.label)})
            </button>
          </div>
        </div>
        <div class="pills">
          ${REPORT_SOURCES.map((k) => `
            <button type="button" class="pill ${activeKey === k.id ? 'active' : ''}" data-action="select-report" data-key="${k.id}">${k.label}</button>
          `).join('')}
        </div>
      </div>

      ${!r ? '<div class="card card-pad">در حال بارگذاری داده‌های گزارش...</div>' : `
        <div class="rp-grid">
          <aside class="rp-controls stack">
            <div class="card card-pad rp-ctrl-card">
              <div class="rp-ctrl-title">${icon('file', 'icon-sm')} <span>قالب و ابعاد کاغذ</span></div>
              <div class="rp-seg-label">سایز واقعی کاغذ</div>
              <div class="rp-seg-group">
                <button type="button" class="rp-seg ${cfg.paper === 'A4' ? 'active' : ''}" data-action="rp-set" data-prop="paper" data-val="A4">
                  <span>A4</span><small class="tnum">۲۱۰×۲۹۷</small>
                </button>
                <button type="button" class="rp-seg ${cfg.paper === 'A5' ? 'active' : ''}" data-action="rp-set" data-prop="paper" data-val="A5">
                  <span>A5</span><small class="tnum">۱۴۸×۲۱۰</small>
                </button>
              </div>

              <div class="rp-seg-label">جهت صفحه</div>
              <div class="rp-seg-group">
                <button type="button" class="rp-seg ${cfg.orientation === 'portrait' ? 'active' : ''}" data-action="rp-set" data-prop="orientation" data-val="portrait">عمودی</button>
                <button type="button" class="rp-seg ${cfg.orientation === 'landscape' ? 'active' : ''}" data-action="rp-set" data-prop="orientation" data-val="landscape">افقی</button>
              </div>

              <div class="rp-seg-label">حاشیه برش / ایمنی</div>
              <div class="rp-seg-group">
                <button type="button" class="rp-seg ${cfg.margin === 'compact' ? 'active' : ''}" data-action="rp-set" data-prop="margin" data-val="compact">فشرده</button>
                <button type="button" class="rp-seg ${cfg.margin === 'normal' ? 'active' : ''}" data-action="rp-set" data-prop="margin" data-val="normal">عادی</button>
                <button type="button" class="rp-seg ${cfg.margin === 'wide' ? 'active' : ''}" data-action="rp-set" data-prop="margin" data-val="wide">وسیع</button>
              </div>

              <div class="rp-seg-label">چگالی فونت و ردیف</div>
              <div class="rp-seg-group">
                <button type="button" class="rp-seg ${cfg.density === 'auto' ? 'active' : ''}" data-action="rp-set" data-prop="density" data-val="auto">خودکار</button>
                <button type="button" class="rp-seg ${cfg.density === 'compact' ? 'active' : ''}" data-action="rp-set" data-prop="density" data-val="compact">متراکم</button>
                <button type="button" class="rp-seg ${cfg.density === 'normal' ? 'active' : ''}" data-action="rp-set" data-prop="density" data-val="normal">متوسط</button>
                <button type="button" class="rp-seg ${cfg.density === 'comfortable' ? 'active' : ''}" data-action="rp-set" data-prop="density" data-val="comfortable">باز</button>
              </div>
            </div>

            <div class="card card-pad rp-ctrl-card">
              <div class="rp-ctrl-title">${icon('sliders', 'icon-sm')} <span>اجزای سند و فیلتر</span></div>
              <div class="field" style="margin-bottom:8px;">
                <label class="label">عنوان سفارشی گزارش</label>
                <input type="text" class="input" data-rp-input="customTitle" value="${escapeHtml(cfg.customTitle)}" placeholder="${escapeHtml(r.title)}" />
              </div>
              <div class="field" style="margin-bottom:8px;">
                <label class="label">زیرعنوان / شرح تکمیلی</label>
                <input type="text" class="input" data-rp-input="customSubtitle" value="${escapeHtml(cfg.customSubtitle)}" placeholder="سامانه اعتبار و خدمات رفاهی سازمان" />
              </div>
              <div class="field" style="margin-bottom:8px;">
                <label class="label">جست‌وجوی سریع در رکوردها</label>
                <input type="search" class="input" data-rp-input="search" value="${escapeHtml(cfg.search)}" placeholder="نام، کد، وضعیت یا پذیرنده..." />
              </div>
              <div class="row" style="gap:6px;margin-bottom:10px;">
                <select class="select" data-rp-select="sortCol" style="flex:1;">
                  <option value="-1" ${cfg.sortCol < 0 ? 'selected' : ''}>مرتب‌سازی پیش‌فرض</option>
                  ${cols.map((c, idx) => `<option value="${idx}" ${cfg.sortCol === idx ? 'selected' : ''}>${escapeHtml(c)}</option>`).join('')}
                </select>
                <button type="button" class="btn btn-sm btn-outline" data-action="rp-toggle-sort" title="تغییر جهت مرتب‌سازی">
                  ${cfg.sortDir === 'desc' ? 'نزولی' : 'صعودی'}
                </button>
              </div>
              <div class="rp-toggles">
                ${[
                  ['showHeader', 'سربرگ رسمی'],
                  ['showSummary', 'خلاصه آماری'],
                  ['showRowNo', 'ستون ردیف'],
                  ['showSignatures', 'کادر امضا'],
                  ['showFooter', 'پاورقی و شماره صفحه'],
                  ['showGuides', 'خطوط برش و حاشیه'],
                ].map(([k, lbl]) => `
                  <label class="rp-check">
                    <input type="checkbox" data-rp-toggle="${k}" ${cfg[k] ? 'checked' : ''} />
                    <span>${lbl}</span>
                  </label>
                `).join('')}
              </div>
            </div>

            <div class="card card-pad rp-ctrl-card">
              <div class="row-between" style="margin-bottom:8px;">
                <div class="rp-ctrl-title" style="margin:0;">${icon('check', 'icon-sm')} <span>انتخاب ستون‌ها</span></div>
                <div class="row" style="gap:4px;">
                  <button type="button" class="btn btn-sm btn-outline" style="padding:3px 7px;font-size:11px;" data-action="rp-cols-all">همه</button>
                  <button type="button" class="btn btn-sm btn-outline" style="padding:3px 7px;font-size:11px;" data-action="rp-autofit">تنظیم A4/A5</button>
                </div>
              </div>
              <div class="rp-col-chips">
                ${cols.map((c, idx) => `
                  <label class="rp-col-chip ${selectedSet.has(idx) ? 'checked' : ''}">
                    <input type="checkbox" data-rp-col="${idx}" ${selectedSet.has(idx) ? 'checked' : ''} />
                    <span>${escapeHtml(c)}</span>
                  </label>
                `).join('')}
              </div>
            </div>
          </aside>

          <section class="rp-stage-wrap">
            <div class="rp-stage-bar">
              <div class="row" style="gap:8px;flex-wrap:wrap;">
                <span class="rp-dim-pill tnum">${escapeHtml(spec.label)} · ${toFa(spec.widthMm)} × ${toFa(spec.heightMm)} mm</span>
                <span class="text-xs text-muted tnum">فونت ${toFa(layout.typo.fontPt.toFixed(1))}pt · حاشیه ${toFa(spec.marginMm)}mm · ${toFa(layout.totalRows)} از ${toFa(layout.rawTotalRows)} رکورد · ${toFa(layout.pages.length)} صفحه</span>
              </div>
              <div class="rp-zoom-group">
                ${[['fit', 'تطبیق'], ['0.75', '۷۵٪'], ['1', '۱۰۰٪']].map(([zv, zl]) => `
                  <button type="button" class="rp-zoom-btn ${String(cfg.zoom) === zv ? 'active' : ''}" data-action="rp-set" data-prop="zoom" data-val="${zv}">${zl}</button>
                `).join('')}
              </div>
            </div>

            ${!layout.fitStatus.ok ? `
              <div class="rp-warn-banner">${icon('alert', 'icon-sm')} <span>${escapeHtml(layout.fitStatus.message)}</span></div>
            ` : ''}

            <div class="rp-stage" id="rpPreviewStage" data-zoom="${escapeHtml(String(cfg.zoom))}">
              ${layout.pages.map((_, idx) => `
                <div class="rp-sheet-slot" data-w-mm="${spec.widthMm}" data-h-mm="${spec.heightMm}">
                  <div class="rp-sheet-scale">
                    ${renderReportSheetHtml(layout, idx, { forPreview: true })}
                  </div>
                </div>
              `).join('')}
            </div>
          </section>
        </div>
      `}
    </div>
  `;
}

export function scalePreviewSheets() {
  const stage = document.getElementById('rpPreviewStage');
  if (!stage) return;
  const zoomSetting = stage.dataset.zoom || 'fit';
  const availW = Math.max(260, stage.clientWidth - 36);
  const slots = stage.querySelectorAll('.rp-sheet-slot');
  let overflowDetected = false;

  slots.forEach((slot) => {
    const wPx = Number(slot.dataset.wMm || 210) * MM_TO_PX;
    const hPx = Number(slot.dataset.hMm || 297) * MM_TO_PX;
    let scale = zoomSetting === 'fit' ? Math.min(1, availW / wPx) : Number(zoomSetting) || 1;
    scale = Math.max(0.32, Math.min(1.25, scale));

    const inner = slot.querySelector('.rp-sheet-scale');
    slot.style.width = `${Math.round(wPx * scale)}px`;
    slot.style.height = `${Math.round(hPx * scale)}px`;
    if (inner) {
      inner.style.transform = `scale(${scale.toFixed(4)})`;
    }
    const sheetInner = slot.querySelector('.rp-sheet-inner');
    const tbl = slot.querySelector('.rp-table');
    if (sheetInner && (sheetInner.scrollWidth > sheetInner.clientWidth + 2 || sheetInner.scrollHeight > sheetInner.clientHeight + 2)) {
      overflowDetected = true;
    }
    if (tbl && tbl.scrollWidth > tbl.clientWidth + 2) {
      overflowDetected = true;
    }
  });
  stage.dataset.overflow = overflowDetected ? '1' : '0';
}

function csvSafeCell(value) {
  let s = String(value ?? '').replaceAll('\r\n', ' ').replaceAll('\n', ' ');
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return `"${s.replaceAll('"', '""')}"`;
}

export function buildFilteredCsv(layout) {
  const header = layout.displayCols.map(csvSafeCell).join(',');
  const lines = layout.pages.flatMap((p) => p.rows.map((r) => r.rawCells.map(csvSafeCell).join(',')));
  return `\uFEFF${[header, ...lines].join('\r\n')}`;
}

export function downloadFilteredCsv(layout) {
  const csv = buildFilteredCsv(layout);
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `rasa_report_${layout.reportKey}_${layout.spec.paper.toLowerCase()}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function printReportPages(layout) {
  if (!layout) return;
  const { spec, pages } = layout;

  let pageStyle = document.getElementById('rasaPrintPageStyle');
  if (!pageStyle) {
    pageStyle = document.createElement('style');
    pageStyle.id = 'rasaPrintPageStyle';
    document.head.appendChild(pageStyle);
  }
  pageStyle.textContent = `
    @page {
      size: ${spec.sizeCss};
      margin: 0;
    }
    @media print {
      html, body {
        width: ${spec.widthMm}mm !important;
        margin: 0 !important;
        padding: 0 !important;
        background: #ffffff !important;
      }
      body.is-printing-report .shell,
      body.is-printing-report #floatingWidgets,
      body.is-printing-report #modalBackdrop,
      body.is-printing-report #toastContainer {
        display: none !important;
      }
      body.is-printing-report #rasaPrintRoot {
        display: block !important;
      }
    }
  `;

  let root = document.getElementById('rasaPrintRoot');
  if (!root) {
    root = document.createElement('div');
    root.id = 'rasaPrintRoot';
    document.body.appendChild(root);
  }
  root.innerHTML = pages.map((_, idx) => renderReportSheetHtml(layout, idx, { forPreview: false })).join('');
  document.body.classList.add('is-printing-report');

  if (document.fonts && document.fonts.ready) {
    try { await document.fonts.ready; } catch { /* ignore */ }
  }

  const cleanup = () => {
    document.body.classList.remove('is-printing-report');
  };
  window.addEventListener('afterprint', cleanup, { once: true });

  requestAnimationFrame(() => {
    window.print();
    setTimeout(cleanup, 1200);
  });
}
