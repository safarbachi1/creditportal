// Bright minimal employee-facing landing page and split-screen emerald/white login gates.

import { icon } from './icons.js';
import { escapeHtml, ROLE_LABELS, toFa } from './utils.js';

function getLiveHijriLabel() {
  try {
    return new Intl.DateTimeFormat('fa-IR-u-ca-islamic-umalqura', {
      timeZone: 'Asia/Tehran',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    }).format(new Date());
  } catch {
    return '';
  }
}

function getLiveClockLabel(fallbackHms = '') {
  try {
    const t = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Tehran',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    }).format(new Date());
    return toFa(t);
  } catch {
    return toFa(fallbackHms || '00:00:00');
  }
}

function renderDailyCard(todayData, compact = false) {
  const t = todayData?.today;
  const todayEvents = todayData?.today_events || [];
  const ev = todayData?.nearest_event;
  const h = todayData?.hadith;
  if (!t) return '';
  const hijriLabel = getLiveHijriLabel();
  const clockLabel = getLiveClockLabel(t.time_hms);

  return `
    <div class="daily-card ${compact ? 'daily-card-ribbon' : ''}">
      <div class="daily-main-row">
        <div class="daily-jalali" id="liveJalaliLabel">${escapeHtml(toFa(t.jalali_label))}</div>
        <div class="daily-dates-row">
          <span class="daily-date-chip">${escapeHtml(toFa(t.gregorian_label))}</span>
          ${hijriLabel ? `<span class="daily-date-chip">${escapeHtml(hijriLabel)}</span>` : ''}
        </div>
        <span class="daily-clock">
          <span class="daily-clock-dot"></span>
          <span id="liveTehranClock">${escapeHtml(clockLabel)}</span>
        </span>
      </div>
      ${(todayEvents.length || ev || h) ? `
        <div class="daily-sub-row">
          ${todayEvents.length ? todayEvents.map((te) => `
            <span class="daily-event today">
              <span>${escapeHtml(te.title)}</span>
              ${te.is_holiday ? `<span class="daily-event-badge">تعطیل</span>` : ''}
            </span>
          `).join('') : (ev ? `
            <span class="daily-event">
              <span>نزدیک‌ترین مناسبت: <strong>${escapeHtml(ev.title)}</strong> (${escapeHtml(toFa(ev.date_label))})</span>
              <span class="daily-event-badge tnum">${ev.days_until === 0 ? 'امروز' : `${toFa(ev.days_until)} روز دیگر`}</span>
            </span>
          ` : '')}
          ${h ? `
            <span class="daily-hadith-inline">
              «${escapeHtml(h.text)}» <span class="daily-hadith-src">— ${escapeHtml(h.source)}</span>
            </span>
          ` : ''}
        </div>
      ` : ''}
    </div>
  `;
}

function renderHeroCardStage() {
  return `
    <div class="hero-stage" id="heroScenarioStage" data-stage="1">
      <div class="hero-wallet-scene">
        <div class="hero-scenario-chip" id="heroScenarioChip">
          <span class="hsc-dot"></span>
          <span id="heroScenarioText">گام ۱ · انتخاب پذیرنده و سبد خرید</span>
        </div>

        <div class="hero-wallet-back"></div>
        <div class="hero-credit-card">
          <div class="hero-card-sheen"></div>
          <div class="hero-card-top">
            <div class="hero-card-brand">
              <span class="hero-card-chip"></span>
              <div>
                <div class="hero-card-title">کارت اعتبار سازمانی</div>
                <div class="hero-card-sub">سامانه رفاهی رسا</div>
              </div>
            </div>
            <span class="hero-card-pill" id="heroCardPill">انتخاب پذیرنده</span>
          </div>
          <div class="hero-card-number-wrap">
            <div class="hero-card-number id-ltr">۶۲۱۹ ۸۶۱۰ •••• ۹۱۰۴</div>
          </div>
          <div class="hero-card-foot">
            <span class="hero-prov-pills">
              <span class="hp-tag hp-tara">تارا</span>
              <span class="hp-tag hp-dgp">دیجی‌پی</span>
              <span class="hp-tag hp-nsb">نسیبا</span>
            </span>
            <span class="id-ltr">۱۴۰۶/۱۲</span>
          </div>
        </div>
        <div class="hero-wallet-pocket">
          <span class="hero-pocket-label">کیف اعتبار یکپارچه رسا</span>
        </div>
      </div>

      <div class="hero-flow-strip">
        <div class="hero-flow-rail"><div class="hero-flow-beam" id="heroFlowBeam"></div></div>
        <div class="hero-flow-steps">
          <button type="button" class="hf-step hf-1" data-action="hero-set-stage" data-stage="1"><span class="hf-dot">۱</span><span>انتخاب</span></button>
          <button type="button" class="hf-step hf-2" data-action="hero-set-stage" data-stage="2"><span class="hf-dot">۲</span><span>رزرو</span></button>
          <button type="button" class="hf-step hf-3" data-action="hero-set-stage" data-stage="3"><span class="hf-dot">۳</span><span>تایید</span></button>
          <button type="button" class="hf-step hf-4" data-action="hero-set-stage" data-stage="4"><span class="hf-dot">۴</span><span>تحویل</span></button>
        </div>
      </div>
    </div>
  `;
}

function renderWelfareIllustration() {
  return `
    <svg class="anim-float" width="210" height="168" viewBox="0 0 210 168" fill="none" aria-hidden="true">
      <rect x="24" y="34" width="162" height="104" rx="18" fill="rgba(255,255,255,0.18)" stroke="rgba(255,255,255,0.45)" stroke-width="2"/>
      <rect x="38" y="20" width="134" height="90" rx="15" fill="#ffffff"/>
      <rect x="52" y="38" width="44" height="9" rx="4.5" fill="#0d9488"/>
      <rect x="52" y="55" width="96" height="7" rx="3.5" fill="#cbd5e1"/>
      <rect x="52" y="69" width="72" height="7" rx="3.5" fill="#e2e8f0"/>
      <rect x="52" y="88" width="106" height="10" rx="5" fill="#d1fae5"/>
      <circle cx="164" cy="40" r="21" fill="#f59e0b"/>
      <path d="M155 40.5l5.5 5.5 11-11" stroke="#ffffff" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
      <rect x="52" y="120" width="106" height="6" rx="3" fill="rgba(255,255,255,0.55)"/>
    </svg>
  `;
}

export function renderLanding(state) {
  const pub = state.publicData || {};
  const providers = pub.providers || [];
  const faqs = state.supportPublic?.quick_faqs || [];
  const openFaqId = state.landingOpenFaq;

  const providerFriendly = {
    tara: 'خرید حضوری و آنلاین از فروشگاه‌های زنجیره‌ای، پوشاک، لوازم دیجیتال و خدمات درمانی.',
    digipay: 'خرید اعتباری اقساطی از دیجی‌کالا و شبکه پذیرندگان طرف قرارداد.',
    nesiba: 'بهره‌مندی از خدمات رفاهی، بیمه، گردشگری و فروشگاه‌های همکار.',
  };

  return `
    <section class="landing-hero">
      <div class="container">
        <div class="landing-hero-grid">
          <div class="anim-up">
            <div class="hero-kicker">درگاه رفاهی کارکنان سازمان رسا</div>
            <h1 class="hero-title-lg">
              دسترسی ساده و یکپارچه به <span>اعتبارات رفاهی</span>
            </h1>
            <p class="hero-lead">
              مشاهده مانده اعتبار، انتخاب فروشگاه‌های طرف قرارداد، پیگیری خریدها و برنامه اقساط شما در یک محیط منظم و شفاف.
            </p>
            <div class="row" style="flex-wrap:wrap;gap:10px;">
              <button type="button" class="btn btn-primary btn-lg" data-action="nav" data-portal="login-employee">
                ${icon('wallet')} ورود به پنل کارکنان
              </button>
              <button type="button" class="btn btn-outline btn-lg" data-action="nav" data-portal="login-admin">
                ${icon('building')} پنل مدیران
              </button>
            </div>
            <div class="text-xs text-muted" style="margin-top:10px;">
              عضویت و فعال‌سازی اعتبار برای کارکنان تاییدشده سازمان رسا فراهم است.
            </div>
          </div>

          ${renderHeroCardStage()}
        </div>
        ${renderDailyCard(state.todayData, true)}
      </div>
    </section>

    <section class="section-pad">
      <div class="container">
        <div class="section-head anim-up">
          <h2 class="section-h2">نحوه استفاده از سامانه</h2>
          <p class="card-subtitle">مراحل دریافت و استفاده از اعتبار خرید در سه گام کوتاه</p>
        </div>
        <div class="steps-flow-wrap">
          <div class="steps-track" aria-hidden="true">
            <div class="steps-track-fill"></div>
          </div>
          <div class="grid-3 steps-flow-grid">
            <div class="step-card step-flow-1">
              <div class="step-card-head">
                <div class="step-num-pill">۰۱</div>
                <span class="step-status-label">شروع</span>
              </div>
              <div class="fw-700" style="font-size:14.2px;margin-bottom:3px;">ثبت‌نام و تایید عضویت</div>
              <div class="text-xs text-muted" style="line-height:1.7;">درخواست عضویت خود را ثبت کنید تا پس از تایید منابع انسانی، حساب اعتباری فعال شود.</div>
            </div>
            <div class="step-card step-flow-2">
              <div class="step-card-head">
                <div class="step-num-pill">۰۲</div>
                <span class="step-status-label">خرید</span>
              </div>
              <div class="fw-700" style="font-size:14.2px;margin-bottom:3px;">انتخاب تامین‌کننده و خرید</div>
              <div class="text-xs text-muted" style="line-height:1.7;">از میان تامین‌کنندگان طرف قرارداد، سهمیه مجاز خود را مشاهده و خرید را آغاز نمایید.</div>
            </div>
            <div class="step-card step-flow-3">
              <div class="step-card-head">
                <div class="step-num-pill">۰۳</div>
                <span class="step-status-label">پیگیری</span>
              </div>
              <div class="fw-700" style="font-size:14.2px;margin-bottom:3px;">پیگیری اقساط و پشتیبانی</div>
              <div class="text-xs text-muted" style="line-height:1.7;">تاریخ سررسید اقساط، سوابق خرید و پاسخ درخواست‌های پشتیبانی همیشه در دسترس شماست.</div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="section-pad">
      <div class="container">
        <div class="section-head">
          <h2 class="section-h2">تامین‌کنندگان طرف قرارداد</h2>
          <p class="card-subtitle">خدمات اعتباری قابل دسترس از طریق کارتابل کارکنان</p>
        </div>
        <div class="prov-carousel-wrap" id="provCarouselWrap">
          <button type="button" class="prov-scroll-btn prov-scroll-prev" data-action="prov-scroll" data-dir="right" aria-label="قبلی">
            ${icon('arrowRight', 'icon-sm')}
          </button>
          <div class="prov-carousel-track providers-spotlight-grid" id="provCarouselTrack">
            ${providers.map((p, idx) => `
              <div class="provider-fade-card prov-fade-${(idx % 3) + 1}">
                <div class="row-between" style="margin-bottom:6px;">
                  <div class="fw-700" style="font-size:14.2px;">${escapeHtml(p.name)}</div>
                  <span class="badge badge-success prov-live-badge"><span class="prov-pulse-dot"></span>فعال</span>
                </div>
                <div class="text-xs text-muted" style="line-height:1.7;">
                  ${escapeHtml(providerFriendly[p.id] || p.stores_summary || '')}
                </div>
              </div>
            `).join('')}
          </div>
          <button type="button" class="prov-scroll-btn prov-scroll-next" data-action="prov-scroll" data-dir="left" aria-label="بعدی">
            ${icon('arrowLeft', 'icon-sm')}
          </button>
        </div>
      </div>
    </section>

    ${faqs.length ? `
      <section class="section-pad">
        <div class="container">
          <div class="section-head">
            <h2 class="section-h2">پرسش‌های متداول کارکنان</h2>
            <p class="card-subtitle">برای مشاهده پاسخ، نشانگر را روی هر سوال نگه دارید یا کلیک کنید</p>
          </div>
          <div class="faq-grid-modern">
            ${faqs.slice(0, 6).map((f) => `
              <div class="faq-modern-card ${openFaqId === f.id ? 'open' : ''}">
                <button type="button" class="faq-modern-btn" data-action="landing-toggle-faq" data-id="${f.id}">
                  <span class="faq-modern-title">
                    <span class="faq-cat-pill">${escapeHtml(f.category || 'عمومی')}</span>
                    <span>${escapeHtml(f.question)}</span>
                  </span>
                  ${icon('chevronDown', 'sb-chevron')}
                </button>
                <div class="faq-modern-collapse">
                  <div class="faq-modern-body" id="landingFaqBody-${f.id}">
                    ${escapeHtml(f.answer || state.landingFaqAnswers?.[f.id] || 'برای مشاهده پاسخ کلیک کنید.')}
                  </div>
                </div>
              </div>
            `).join('')}
          </div>
        </div>
      </section>
    ` : ''}

    <footer class="site-footer">
      <div class="container row-between" style="gap:10px;">
        <div class="row" style="gap:10px;flex-wrap:wrap;">
          <strong style="color:var(--text);">سامانه اعتبار و خدمات رفاهی رسا</strong>
          <span class="text-xs text-muted">· ساعات پاسخگویی: شنبه تا چهارشنبه ۰۸:۳۰ تا ۱۷:۰۰</span>
        </div>
        <div class="row" style="gap:6px;flex-wrap:wrap;">
          <button type="button" class="btn btn-sm btn-outline" data-action="nav" data-portal="login-employee">پنل کارکنان</button>
          <button type="button" class="btn btn-sm btn-outline" data-action="nav" data-portal="login-admin">پنل مدیران</button>
          <button type="button" class="btn btn-sm btn-outline" data-action="nav" data-portal="sandbox">درگاه وب‌سرویس</button>
        </div>
      </div>
    </footer>
  `;
}

export function renderEmployeeLogin(state) {
  const mode = state.empLogin.mode || 'login';
  const step = state.empLogin.step;

  return `
    <div class="split-auth">
      <div class="split-auth-visual">
        <div class="row" style="z-index:1;">
          <div class="brand-mark" style="background:rgba(255,255,255,0.2);">${icon('shield')}</div>
          <div style="text-align:right;">
            <div class="fw-800" style="font-size:15px;">سامانه اعتبار رسا</div>
            <div class="text-xs" style="color:#d1fae5;">درگاه خدمات رفاهی کارکنان</div>
          </div>
        </div>

        <div style="z-index:1;max-width:360px;">
          ${renderWelfareIllustration()}
          <div class="split-visual-steps">
            <div class="split-step-dot"><div class="split-step-circle">۱</div><span>ورود</span></div>
            <div class="split-step-dot"><div class="split-step-circle">۲</div><span>اعتبار</span></div>
            <div class="split-step-dot"><div class="split-step-circle">۳</div><span>خرید</span></div>
          </div>
          <h2 style="font-size:22px;font-weight:800;margin:0 0 8px;">کیف اعتبار سازمانی</h2>
          <p class="text-sm" style="color:#d1fae5;margin:0;line-height:1.8;">
            مشاهده سهمیه تامین‌کنندگان، مدیریت اقساط و پیگیری تیکت‌های پشتیبانی در یک فضای ساده و یکپارچه.
          </p>
        </div>

        <div class="text-xs" style="color:#d1fae5;z-index:1;">سامانه اعتبار رسا · سال ۱۴۰۵</div>
      </div>

      <div class="split-auth-form-side">
        <div class="login-card-clean anim-up">
          <div class="login-emblem">${icon('wallet', 'icon-lg')}</div>
          <div style="text-align:center;margin-bottom:16px;">
            <div class="text-xs fw-700 text-primary">خوش آمدید</div>
            <h1 style="font-size:21px;font-weight:800;margin:4px 0;">
              ${mode === 'register' ? 'درخواست عضویت' : 'ورود به پنل کارکنان'}
            </h1>
            <p class="text-xs text-muted" style="margin:0;">
              ${mode === 'register' ? 'مشخصات خود را جهت بررسی منابع انسانی ثبت کنید.' : 'با شناسه رسا، کد ملی یا شماره همراه وارد شوید.'}
            </p>
          </div>

          <div class="segmented-tabs">
            <button type="button" class="seg-btn ${mode === 'login' ? 'active' : ''}" data-action="emp-auth-mode" data-mode="login">ورود پیامکی</button>
            <button type="button" class="seg-btn ${mode === 'register' ? 'active' : ''}" data-action="emp-auth-mode" data-mode="register">درخواست عضویت</button>
          </div>

          ${mode === 'register' ? `
            <form id="empRegisterForm" class="stack-sm">
              <div class="field"><label class="label">نام و نام خانوادگی</label><input id="regName" class="input" type="text" required maxlength="80" /></div>
              <div class="grid-2" style="gap:8px;">
                <div class="field"><label class="label">کد ملی</label><input id="regNat" class="input mono" type="text" required maxlength="10" /></div>
                <div class="field"><label class="label">شماره همراه</label><input id="regMob" class="input mono" type="text" required maxlength="11" placeholder="0912..." /></div>
              </div>
              <div class="grid-2" style="gap:8px;">
                <div class="field">
                  <label class="label">واحد سازمانی</label>
                  ${(state.orgUnits || []).length ? `
                    <select id="regDept" class="select" required>
                      ${(state.orgUnits || []).filter((u) => u.unit_type !== 'executive').map((u) => `<option value="${escapeHtml(u.name)}">${escapeHtml(u.name)}</option>`).join('')}
                    </select>
                  ` : `<input id="regDept" class="input" type="text" required maxlength="60" />`}
                </div>
                <div class="field"><label class="label">عنوان شغلی</label><input id="regTitle" class="input" type="text" value="کارشناس" maxlength="60" /></div>
              </div>
              <button type="submit" class="btn btn-primary btn-full btn-lg" style="margin-top:6px;">ثبت درخواست عضویت</button>
            </form>
          ` : step === 1 ? `
            <form id="empOtpReqForm" class="stack-sm">
              <div class="field">
                <label class="label" for="empIdentifier">شناسه رسا / کد ملی / شماره همراه</label>
                <input id="empIdentifier" class="input mono" type="text" value="${escapeHtml(state.empLogin.identifier)}" placeholder="6219-8610-4428-9104" required />
              </div>
              <button type="submit" class="btn btn-primary btn-full btn-lg" style="margin-top:4px;">دریافت کد ورود ${icon('arrowLeft', 'icon-sm')}</button>
              <button type="button" class="btn btn-outline btn-full" data-action="emp-sso-login" data-emp-id="EMP-1001">ورود یکپارچه سازمانی</button>
            </form>
          ` : step === 3 ? `
            <form id="empTotpVerifyForm" class="stack-sm">
              <div class="mfa-step-banner">
                ${icon('shield', 'icon-sm')}
                <span>${state.empLogin.fallbackMode ? 'ورود جایگزین بدون پیامک — کد Google Authenticator را وارد کنید.' : 'کد پیامکی تایید شد. لطفاً کد ۶ رقمی Google Authenticator را وارد کنید.'}</span>
              </div>
              <div class="field">
                <div class="row-between">
                  <label class="label" for="empTotpCode">کد ۶ رقمی Google Authenticator</label>
                  <button type="button" class="btn btn-sm btn-outline" data-action="emp-otp-back">بازگشت</button>
                </div>
                <input id="empTotpCode" class="input mono" style="text-align:center;font-size:18px;letter-spacing:0.35em;" type="text" inputmode="numeric" maxlength="6" placeholder="••••••" required />
              </div>
              <button type="submit" class="btn btn-success btn-full btn-lg">تایید نهایی و ورود</button>
            </form>
          ` : `
            <form id="empOtpVerifyForm" class="stack-sm">
              <div class="field">
                <div class="row-between">
                  <label class="label" for="empOtpCode">کد تایید (${escapeHtml(state.empLogin.maskedMobile)})</label>
                  <button type="button" class="btn btn-sm btn-outline" data-action="emp-otp-back">تغییر</button>
                </div>
                <input id="empOtpCode" class="input mono" style="text-align:center;font-size:18px;letter-spacing:0.35em;" type="text" inputmode="numeric" maxlength="6" value="${escapeHtml(state.empLogin.devOtp || '')}" required />
              </div>
              ${state.empLogin.devOtp ? `<div class="text-xs text-muted mono" style="text-align:center;">${escapeHtml(state.empLogin.devOtp)}</div>` : ''}
              <button type="submit" class="btn btn-success btn-full btn-lg">تایید کد پیامکی</button>
              ${state.empLogin.totpEnabled ? `
                <div id="empFallbackBox" class="mfa-fallback-box">
                  ${state.empLogin.fallbackLeft > 0 ? `
                    <div class="text-xs text-muted tnum">در صورت عدم دریافت پیامک، ورود با Google Authenticator تا <strong id="empFallbackTimer">${state.empLogin.fallbackLeft}</strong> ثانیه دیگر فعال می‌شود.</div>
                  ` : `
                    <button type="button" class="btn btn-sm btn-soft-primary btn-full" data-action="emp-totp-fallback">
                      ${icon('shield', 'icon-sm')} پیامک دریافت نشد؟ ورود با Google Authenticator
                    </button>
                  `}
                </div>
              ` : ''}
            </form>
          `}

          <div style="margin-top:16px;">${renderDailyCard(state.todayData)}</div>
          <div style="text-align:center;margin-top:14px;">
            <button type="button" class="btn btn-sm btn-outline" data-action="nav" data-portal="landing">بازگشت به صفحه اصلی</button>
          </div>
        </div>
      </div>
    </div>
  `;
}

export function renderAdminLogin(state) {
  const accounts = state.publicData?.dev_admin_accounts || [];
  const selectedRole = state.adminLogin.role || 'superadmin';
  const picked = accounts.find((a) => a.role === selectedRole) || accounts[0] || {};
  const mode = state.adminLogin.mode || 'login';

  return `
    <div class="split-auth">
      <div class="split-auth-visual">
        <div class="row" style="z-index:1;">
          <div class="brand-mark" style="background:rgba(255,255,255,0.2);">${icon('shield')}</div>
          <div style="text-align:right;">
            <div class="fw-800" style="font-size:15px;">پنل مدیریت رسا</div>
            <div class="text-xs" style="color:#d1fae5;">مختص مدیران و کارشناسان</div>
          </div>
        </div>

        <div style="z-index:1;max-width:360px;">
          ${renderWelfareIllustration()}
          <h2 style="font-size:22px;font-weight:800;margin:14px 0 8px;">مدیریت متمرکز اعتبار</h2>
          <p class="text-sm" style="color:#d1fae5;margin:0 0 18px;line-height:1.8;">
            پایش اعتبارات، تایید عضویت، تطبیق مالی، اطلاع‌رسانی و رسیدگی به درخواست‌های پشتیبانی.
          </p>
          ${accounts.length ? `
            <div class="stack-sm">
              ${accounts.map((a) => `
                <button type="button" class="btn btn-sm ${a.role === selectedRole ? 'btn-outline' : 'btn-ghost-dark'} btn-full" style="justify-content:space-between;" data-action="pick-admin-role" data-role="${escapeHtml(a.role)}">
                  <span>${escapeHtml(ROLE_LABELS[a.role] || a.role)}</span>
                  <span class="mono text-xs">${escapeHtml(a.email)}</span>
                </button>
              `).join('')}
            </div>
          ` : ''}
        </div>

        <div class="text-xs" style="color:#d1fae5;z-index:1;">دسترسی صرفاً برای کاربران مجاز سازمان</div>
      </div>

      <div class="split-auth-form-side">
        <div class="login-card-clean anim-up">
          <div class="login-emblem">${icon('building', 'icon-lg')}</div>
          <div style="text-align:center;margin-bottom:16px;">
            <h1 style="font-size:20px;font-weight:800;margin:0 0 4px;">ورود مدیران و کارشناسان</h1>
            <p class="text-xs text-muted" style="margin:0;">نقش انتخاب‌شده: <strong>${escapeHtml(ROLE_LABELS[selectedRole] || selectedRole)}</strong></p>
          </div>

          <div class="segmented-tabs cols-3">
            <button type="button" class="seg-btn ${mode === 'login' ? 'active' : ''}" data-action="admin-auth-mode" data-mode="login">ورود</button>
            <button type="button" class="seg-btn ${mode === 'forgot' ? 'active' : ''}" data-action="admin-auth-mode" data-mode="forgot">فراموشی رمز</button>
            <button type="button" class="seg-btn ${mode === 'reset' ? 'active' : ''}" data-action="admin-auth-mode" data-mode="reset">رمز جدید</button>
          </div>

          ${mode === 'forgot' ? `
            <form id="adminForgotForm" class="stack-sm">
              <div class="field"><label class="label">ایمیل سازمانی</label><input id="afEmail" class="input mono" type="email" value="${escapeHtml(state.adminLogin.email || picked.email || '')}" required /></div>
              <button type="submit" class="btn btn-primary btn-full btn-lg">ارسال کد بازیابی</button>
              ${state.adminLogin.resetToken ? `<div class="text-xs mono text-primary" style="text-align:center;">${escapeHtml(state.adminLogin.resetToken)}</div>` : ''}
            </form>
          ` : mode === 'reset' ? `
            <form id="adminResetForm" class="stack-sm">
              <div class="field"><label class="label">کد بازیابی</label><input id="arToken" class="input mono" type="text" value="${escapeHtml(state.adminLogin.resetToken || '')}" required /></div>
              <div class="field"><label class="label">رمز عبور جدید</label><input id="arPwd" class="input ltr" type="password" minlength="10" required /></div>
              <button type="submit" class="btn btn-success btn-full btn-lg">تغییر رمز عبور</button>
            </form>
          ` : `
            <form id="adminLoginForm" class="stack-sm">
              <div class="field"><label class="label" for="adminEmail">ایمیل سازمانی</label><input id="adminEmail" class="input mono" type="email" value="${escapeHtml(state.adminLogin.email || picked.email || '')}" required /></div>
              <div class="field"><label class="label" for="adminPassword">رمز عبور</label><input id="adminPassword" class="input ltr" type="password" value="${escapeHtml(state.adminLogin.password || picked.dev_password || '')}" required /></div>
              ${picked.totp_enabled === false ? `
                <div class="text-xs text-muted" style="text-align:center;">Google Authenticator برای این حساب غیرفعال است.</div>
                <input id="adminTotp" type="hidden" value="" />
              ` : `
                <div class="field"><label class="label" for="adminTotp">کد ۶ رقمی Google Authenticator</label><input id="adminTotp" class="input mono" style="text-align:center;font-size:17px;letter-spacing:0.3em;" maxlength="6" inputmode="numeric" type="text" value="${escapeHtml(state.adminLogin.totp || picked.dev_totp || '')}" required /></div>
                ${picked.dev_totp ? `<div class="text-xs text-muted mono" style="text-align:center;">${escapeHtml(picked.dev_totp)}</div>` : ''}
              `}
              <button type="submit" class="btn btn-primary btn-full btn-lg" style="margin-top:4px;">ورود به پنل مدیریت</button>
            </form>
          `}

          <div style="margin-top:16px;">${renderDailyCard(state.todayData)}</div>
        </div>
      </div>
    </div>
  `;
}
