// Provider API & Webhook Sandbox workspace matching the unified portal layout.

import { icon } from './icons.js';
import { badge, escapeHtml, toFa } from './utils.js';

const PROVIDER_META = {
  digipay: { title: 'دیجی‌پی (DigiPay)', sub: 'UPG / BPG / CPG', color: '#0284c7' },
  tara: { title: 'تارا (Tara)', sub: 'Token / Barcode / BNPL', color: '#4f46e5' },
  nesiba: { title: 'نسیبا (Nesiba)', sub: 'Corporate Alias Wallet', color: '#059669' },
};

export function renderSandbox(state) {
  const wfList = state.sandboxWorkflows || [];
  const activeTab = state.sandboxTab || 'inquiry';
  const openGroups = state.openSandboxGroups || {};
  const grpOpen = openGroups.sb_protocols !== undefined
    ? openGroups.sb_protocols
    : ['digipay', 'tara', 'nesiba'].includes(activeTab);

  const tabTitles = {
    inquiry: { title: 'آزمون استعلام اعتبار', sub: 'POST /api/v1/provider/credit/inquiry' },
    protocols: { title: 'پروتکل‌های اتصال', sub: 'DigiPay · Tara · Nesiba' },
    digipay: { title: 'دیجی‌پی (DigiPay)', sub: 'UPG / BPG / CPG' },
    tara: { title: 'تارا (Tara)', sub: 'Token / Barcode / BNPL' },
    nesiba: { title: 'نسیبا (Nesiba)', sub: 'Corporate Alias Wallet' },
    openapi: { title: 'OpenAPI 3.0', sub: 'GET /api/v1/openapi.json' },
  };
  const meta = tabTitles[activeTab] || tabTitles.inquiry;

  let body = '';
  if (activeTab === 'inquiry') body = renderInquiryView(state);
  else if (activeTab === 'protocols') body = renderProtocolsGrid(wfList);
  else if (['digipay', 'tara', 'nesiba'].includes(activeTab)) {
    const wf = wfList.find((w) => w.provider_id === activeTab);
    body = wf ? renderSingleProtocol(wf) : renderProtocolsGrid(wfList);
  } else if (activeTab === 'openapi') body = renderOpenApiView();

  return `
    <div class="workspace">
      ${state.sidebarOpen ? `<div class="sidebar-backdrop" data-action="toggle-sidebar"></div>` : ''}
      <aside class="sidebar ${state.sidebarOpen ? 'open' : ''}">
        <div>
          <div class="sb-profile">
            <div class="avatar">${icon('terminal')}</div>
            <div style="min-width:0;flex:1;">
              <div class="fw-700 truncate">درگاه API</div>
              <div class="text-xs text-primary truncate">آزمون تامین‌کنندگان</div>
            </div>
            <button type="button" class="btn btn-sm btn-outline mobile-menu-btn" data-action="toggle-sidebar">${icon('x', 'icon-sm')}</button>
          </div>

          <nav class="sb-nav" style="margin-top:12px;">
            <div class="sb-card">
              <button type="button" class="sb-link ${activeTab === 'inquiry' ? 'active' : ''}" data-action="sb-tab" data-tab="inquiry">
                <span class="sb-item-main">${icon('activity')} <span>آزمون زنده استعلام</span></span>
              </button>
              <button type="button" class="sb-link ${activeTab === 'openapi' ? 'active' : ''}" data-action="sb-tab" data-tab="openapi">
                <span class="sb-item-main">${icon('file')} <span>OpenAPI 3.0</span></span>
              </button>
            </div>

            <div class="sb-card sb-group ${grpOpen ? 'open' : ''} ${['protocols', 'digipay', 'tara', 'nesiba'].includes(activeTab) ? 'has-active' : ''}">
              <button type="button" class="sb-group-btn" data-action="toggle-sb-group" data-group="sb_protocols" aria-expanded="${grpOpen ? 'true' : 'false'}">
                <span class="sb-group-label"><span>پروتکل‌های اتصال</span></span>
                <span class="sb-group-meta">${icon('chevronDown', 'sb-chevron')}</span>
              </button>
              <div class="sb-subnav">
                <button type="button" class="sb-sublink ${activeTab === 'protocols' ? 'active' : ''}" data-action="sb-tab" data-tab="protocols">
                  <span class="sb-item-main">${icon('globe', 'icon-sm')} <span>همه تامین‌کنندگان</span></span>
                </button>
                <button type="button" class="sb-sublink ${activeTab === 'digipay' ? 'active' : ''}" data-action="sb-tab" data-tab="digipay">
                  <span class="sb-item-main">${icon('shop', 'icon-sm')} <span>دیجی‌پی (DigiPay)</span></span>
                </button>
                <button type="button" class="sb-sublink ${activeTab === 'tara' ? 'active' : ''}" data-action="sb-tab" data-tab="tara">
                  <span class="sb-item-main">${icon('wallet', 'icon-sm')} <span>تارا (Tara)</span></span>
                </button>
                <button type="button" class="sb-sublink ${activeTab === 'nesiba' ? 'active' : ''}" data-action="sb-tab" data-tab="nesiba">
                  <span class="sb-item-main">${icon('shield', 'icon-sm')} <span>نسیبا (Nesiba)</span></span>
                </button>
              </div>
            </div>
          </nav>
        </div>

        <div class="sb-foot">
          <button type="button" class="sb-foot-link" data-action="nav" data-portal="landing">
            ${icon('globe', 'icon-sm')} <span>نمایش درگاه عمومی</span>
          </button>
          <button type="button" class="sb-foot-link" data-action="nav" data-portal="login-admin">
            ${icon('building', 'icon-sm')} <span>ورود به پنل سازمان</span>
          </button>
        </div>
      </aside>

      <main class="main-area">
        <div class="page-header">
          <div class="row">
            <button type="button" class="btn btn-outline btn-sm mobile-menu-btn" data-action="toggle-sidebar">${icon('menu')}</button>
            <div>
              <h1 class="page-title">${escapeHtml(meta.title)}</h1>
              <p class="page-sub">${escapeHtml(meta.sub)}</p>
            </div>
          </div>
          <a class="btn btn-sm btn-outline" href="/api/v1/openapi.json" target="_blank" rel="noopener">
            ${icon('download', 'icon-sm')} دریافت OpenAPI JSON
          </a>
        </div>
        ${body}
      </main>
    </div>
  `;
}

function renderInquiryView(state) {
  const resp = state.sandboxResponse;
  const provId = state.sandbox.providerId || 'tara';
  const okResp = resp && resp.status >= 200 && resp.status < 300;
  const jsonText = resp
    ? JSON.stringify(resp.body, null, 2)
    : '{ "status": "idle" }';

  return `
    <div class="stack">
      <div class="grid-3">
        <div class="kpi-card sb-mini-kpi">
          <div class="kpi-top"><span class="kpi-label">Signature</span><span class="kpi-icon">${icon('shield', 'icon-sm')}</span></div>
          <div class="code-mono fw-700" style="font-size:14.5px;">HMAC-SHA256</div>
        </div>
        <div class="kpi-card sb-mini-kpi">
          <div class="kpi-top"><span class="kpi-label">Replay Window</span><span class="kpi-icon">${icon('activity', 'icon-sm')}</span></div>
          <div class="code-mono fw-700 text-warning" style="font-size:14.5px;">±300s</div>
        </div>
        <div class="kpi-card sb-mini-kpi">
          <div class="kpi-top"><span class="kpi-label">PII Transfer</span><span class="kpi-icon">${icon('lock', 'icon-sm')}</span></div>
          <div class="code-mono fw-700 text-success" style="font-size:14.5px;">pii_shared: false</div>
        </div>
      </div>

      <div class="grid-12">
        <div class="col-span-5">
          <div class="card card-pad stack-sm">
            <div class="row-between">
              <h2 class="card-title">ارسال درخواست استعلام</h2>
              <span class="http-verb-light">POST</span>
            </div>
            <div class="code-mono text-xs endpoint-chip">/api/v1/provider/credit/inquiry</div>

            <div class="field">
              <label class="label" for="sbProvider">تامین‌کننده</label>
              <select id="sbProvider" class="select">
                <option value="tara" ${provId === 'tara' ? 'selected' : ''}>تارا (Tara)</option>
                <option value="digipay" ${provId === 'digipay' ? 'selected' : ''}>دیجی‌پی (DigiPay)</option>
                <option value="nesiba" ${provId === 'nesiba' ? 'selected' : ''}>نسیبا (Nesiba)</option>
              </select>
            </div>

            <div class="field">
              <label class="label" for="sbAlias">شناسه مستعار ارسالی</label>
              <input id="sbAlias" class="input mono" type="text" value="${escapeHtml(state.sandbox.aliasId)}" />
              <div class="pills" style="margin-top:3px;">
                <button type="button" class="pill" style="font-size:11px;padding:4px 9px;" data-action="sb-fill-alias" data-prov="tara" data-alias="TRS-89F4-2A1C-7701">تارا فعال</button>
                <button type="button" class="pill" style="font-size:11px;padding:4px 9px;" data-action="sb-fill-alias" data-prov="digipay" data-alias="DGP-31C7-94M2-6014">دیجی‌پی فعال</button>
                <button type="button" class="pill" style="font-size:11px;padding:4px 9px;" data-action="sb-fill-alias" data-prov="nesiba" data-alias="NSB-44K9-8812-3B0E">نسیبا فعال</button>
                <button type="button" class="pill" style="font-size:11px;padding:4px 9px;" data-action="sb-fill-alias" data-prov="tara" data-alias="TRS-REVOKED-0001">تعلیق‌شده</button>
              </div>
            </div>

            <div class="field">
              <label class="label" for="sbIdemp">کلید یکتای درخواست (Idempotency-Key)</label>
              <input id="sbIdemp" class="input mono" type="text" value="${escapeHtml(state.sandbox.idempotencyKey)}" />
            </div>

            <div class="grid-2" style="gap:8px;margin-top:4px;">
              <button type="button" class="btn btn-success btn-sm" data-action="sb-run" data-mode="valid">${icon('check', 'icon-sm')} استعلام معتبر</button>
              <button type="button" class="btn btn-soft-warn btn-sm" data-action="sb-run" data-mode="duplicate">تست تکرار کلید</button>
              <button type="button" class="btn btn-soft-danger btn-sm" data-action="sb-run" data-mode="bad_sig">امضای نامعتبر</button>
              <button type="button" class="btn btn-soft-danger btn-sm" data-action="sb-run" data-mode="stale_ts">زمان منقضی</button>
            </div>
          </div>
        </div>

        <div class="col-span-7">
          <div class="card card-pad stack-sm" style="height:100%;">
            <div class="row-between">
              <h2 class="card-title">پاسخ API</h2>
              <div class="row" style="gap:6px;">
                ${resp ? `<button type="button" class="btn btn-sm btn-outline" data-action="copy-text" data-value="${escapeHtml(jsonText)}" data-label="پاسخ JSON">${icon('copy', 'icon-sm')} کپی</button>` : ''}
                ${resp ? badge(`HTTP ${resp.status}`, okResp ? 'badge-success' : 'badge-danger') : badge('idle', 'badge-neutral')}
              </div>
            </div>
            <div class="sb-terminal">
              <div class="sb-terminal-bar">
                <span class="sb-term-dots"><i></i><i></i><i></i></span>
                <span class="code-mono text-xs" style="color:#94a3b8;">response.json</span>
              </div>
              <pre class="sb-terminal-body">${escapeHtml(jsonText)}</pre>
            </div>
          </div>
        </div>
      </div>
    </div>
  `;
}

function renderProtocolsGrid(wfList) {
  return `
    <div class="grid-3">
      ${wfList.map((wf) => {
        const meta = PROVIDER_META[wf.provider_id] || { title: wf.provider_id, sub: '', color: '#0d9488' };
        return `
          <div class="card card-pad stack-sm sb-proto-card">
            <div class="row-between">
              <div class="row" style="gap:9px;">
                <span class="sb-prov-dot" style="background:${meta.color};"></span>
                <div>
                  <div class="fw-700 text-sm">${escapeHtml(meta.title)}</div>
                  <div class="text-xs text-muted mono">${escapeHtml(meta.sub)}</div>
                </div>
              </div>
              ${wf.requires_delivery_confirm ? badge('Deliver الزامی', 'badge-warning') : badge('استاندارد', 'badge-success')}
            </div>
            <div class="divider"></div>
            <div class="stack-sm">
              ${(wf.steps || []).slice(0, 4).map((st, i) => `
                <div class="sb-step-clean">
                  <span class="sb-step-num">${toFa(i + 1)}</span>
                  <div style="min-width:0;flex:1;">
                    <div class="code-mono text-xs truncate fw-700">${escapeHtml(st.path)}</div>
                    <div class="text-xs text-muted truncate">${escapeHtml(st.label)}</div>
                  </div>
                  <span class="http-verb-light sm">${escapeHtml(st.method)}</span>
                </div>
              `).join('')}
            </div>
            <button type="button" class="btn btn-sm btn-soft-primary btn-full" style="margin-top:auto;" data-action="sb-tab" data-tab="${escapeHtml(wf.provider_id)}">
              مشاهده چرخه کامل (${toFa((wf.steps || []).length)} گام)
            </button>
          </div>
        `;
      }).join('')}
    </div>
  `;
}

function renderSingleProtocol(wf) {
  const meta = PROVIDER_META[wf.provider_id] || { title: wf.provider_id, sub: '', color: '#0d9488' };
  return `
    <div class="card">
      <div class="card-head">
        <div class="row" style="gap:10px;">
          <span class="sb-prov-dot lg" style="background:${meta.color};"></span>
          <div>
            <h2 class="card-title">${escapeHtml(meta.title)}</h2>
            <p class="card-subtitle mono">${escapeHtml(meta.sub)}</p>
          </div>
        </div>
        <div class="row" style="gap:6px;">
          ${wf.requires_delivery_confirm ? badge('اعلام تحویل الزامی', 'badge-warning') : badge('تایید استاندارد', 'badge-success')}
          <button type="button" class="btn btn-sm btn-outline" data-action="sb-tab" data-tab="protocols">همه تامین‌کنندگان</button>
        </div>
      </div>
      <div class="card-pad">
        <div class="sb-flow-list">
          ${(wf.steps || []).map((st, idx) => `
            <div class="sb-flow-item">
              <div class="sb-flow-badge" style="background:${meta.color};">${toFa(idx + 1)}</div>
              <div style="min-width:0;flex:1;">
                <div class="row-between" style="gap:8px;">
                  <span class="fw-700 text-sm">${escapeHtml(st.label)}</span>
                  <span class="http-verb-light">${escapeHtml(st.method)}</span>
                </div>
                <div class="row-between" style="margin-top:5px;gap:8px;">
                  <code class="code-mono text-xs endpoint-chip" style="flex:1;">${escapeHtml(st.path)}</code>
                  <button type="button" class="btn btn-sm btn-outline" data-action="copy-text" data-value="${escapeHtml(st.path)}" data-label="مسیر API">${icon('copy', 'icon-sm')}</button>
                </div>
              </div>
            </div>
          `).join('')}
        </div>
      </div>
    </div>
  `;
}

function renderOpenApiView() {
  const headers = [
    { key: 'Authorization', val: 'Bearer <access_token>', desc: 'توکن دسترسی کلاینت' },
    { key: 'X-CSRF-Token', val: '<csrf_token>', desc: 'اعتبارسنجی CSRF در نشست وب' },
    { key: 'X-Signature', val: 'HMAC-SHA256(secret, ts + "." + body)', desc: 'امضای درخواست وب‌سرویس' },
    { key: 'X-Timestamp', val: 'Unix Epoch (seconds)', desc: 'محدوده مجاز ±300 ثانیه' },
    { key: 'Idempotency-Key', val: 'UUID', desc: 'کلید جلوگیری از تکرار' },
  ];
  return `
    <div class="grid-12">
      <div class="col-span-5">
        <div class="card card-pad stack-sm">
          <h2 class="card-title">OpenAPI 3.0.3</h2>
          <div class="code-mono text-xs endpoint-chip">/api/v1/openapi.json</div>
          <div class="row" style="gap:8px;margin-top:4px;">
            <a class="btn btn-primary btn-sm" href="/api/v1/openapi.json" target="_blank" rel="noopener">${icon('globe', 'icon-sm')} JSON</a>
            <button type="button" class="btn btn-outline btn-sm" data-action="copy-text" data-value="/api/v1/openapi.json" data-label="نشانی OpenAPI">${icon('copy', 'icon-sm')} کپی</button>
          </div>
        </div>
      </div>
      <div class="col-span-7">
        <div class="card">
          <div class="card-head"><h2 class="card-title">Headers</h2></div>
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>Header</th><th>الگو</th><th>کاربرد</th></tr></thead>
              <tbody>
                ${headers.map((h) => `
                  <tr>
                    <td class="code-mono text-xs fw-700 text-primary">${escapeHtml(h.key)}</td>
                    <td class="code-mono text-xs">${escapeHtml(h.val)}</td>
                    <td class="text-xs text-muted">${escapeHtml(h.desc)}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  `;
}
