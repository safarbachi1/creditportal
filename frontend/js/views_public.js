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

function renderDailyCard(todayData) {
  const t = todayData?.today;
  const todayEvents = todayData?.today_events || [];
  const ev = todayData?.nearest_event;
  const h = todayData?.hadith;
  const hadithsCount = (todayData?.hadiths || []).length;
  if (!t) return '';
  const hijriLabel = getLiveHijriLabel();
  const clockLabel = getLiveClockLabel(t.time_hms);
  const dayNum = toFa(String(t.jalali_day || '').padStart(2, '0'));

  return `
    <div class="lp-daily-bento">
      <div class="lp-daily-date-block">
        <div class="lp-daily-day-num tnum">${escapeHtml(dayNum || '—')}</div>
        <div>
          <div class="lp-daily-j-title" id="liveJalaliLabel">${escapeHtml(toFa(t.jalali_label))}</div>
          <div class="lp-daily-j-sub">${escapeHtml(toFa(t.gregorian_label))}${hijriLabel ? ` · ${escapeHtml(hijriLabel)}` : ''}</div>
        </div>
      </div>
      <div class="lp-daily-middle">
        ${todayEvents.length ? todayEvents.map((te) => `
          <span class="lp-event-pill">${escapeHtml(te.title)}${te.is_holiday ? ' · تعطیل' : ''}</span>
        `).join('') : (ev ? `
          <span class="lp-event-pill tnum">مناسبت نزدیک: ${escapeHtml(ev.title)} · ${ev.days_until === 0 ? 'امروز' : `${toFa(ev.days_until)} روز دیگر`}</span>
        ` : '')}
        ${h ? `
          <div class="lp-hadith-ticker" id="lpHadithBox">
            «${escapeHtml(h.text)}» <span class="lp-hadith-src">— ${escapeHtml(h.source)}</span>
          </div>
        ` : ''}
        ${hadithsCount > 1 ? `<button type="button" class="btn btn-outline btn-sm" data-action="lp-next-hadith">حدیث بعدی</button>` : ''}
      </div>
      <div class="lp-clock-chip">
        <span class="lp-kicker-dot"></span>
        <span class="id-ltr" id="liveTehranClock">${escapeHtml(clockLabel)}</span>
      </div>
    </div>
  `;
}

function renderHeroCardStage() {
  return `
    <div class="lp-stage-wrap">
      <div class="lp-card-shell" id="heroScenarioStage" data-stage="1">
        <div class="lp-stage-chip">
          <span class="lp-stage-chip-dot"></span>
          <span id="heroScenarioText">گام ۱ · انتخاب پذیرنده و سبد خرید</span>
        </div>
        <div class="lp-credit-card">
          <div class="lp-card-sheen"></div>
          <div class="lp-cc-check" aria-hidden="true">
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 13l4 4L19 7"/></svg>
          </div>
          <div class="lp-cc-top">
            <div class="lp-cc-chip"></div>
            <span class="lp-cc-badge" id="heroCardPill">انتخاب پذیرنده</span>
          </div>
          <div class="lp-cc-num id-ltr">۶۲۱۹  ۸۶۱۰  ••••  ۹۱۰۴</div>
          <div class="lp-cc-meta">
            <div>
              <span class="lp-cc-meta-lbl">مبلغ سناریو</span>
              <span class="lp-cc-live-amount tnum" id="heroScenarioAmount">۴,۵۰۰,۰۰۰ تومان</span>
            </div>
            <div class="lp-cc-tags">
              <span class="lp-cc-tag">تارا</span>
              <span class="lp-cc-tag">دیجی‌پی</span>
              <span class="lp-cc-tag">نسیبا</span>
            </div>
          </div>
        </div>
        <div class="lp-rail-wrap">
          <div class="lp-rail-bg"><span class="lp-rail-fill" id="heroFlowBeam"></span></div>
          <div class="lp-rail-steps">
            <button type="button" class="hf-step lp-rail-btn is-active" data-action="hero-set-stage" data-stage="1"><span class="hf-dot lp-rail-dot">۱</span><span>انتخاب</span></button>
            <button type="button" class="hf-step lp-rail-btn" data-action="hero-set-stage" data-stage="2"><span class="hf-dot lp-rail-dot">۲</span><span>رزرو</span></button>
            <button type="button" class="hf-step lp-rail-btn" data-action="hero-set-stage" data-stage="3"><span class="hf-dot lp-rail-dot">۳</span><span>تایید</span></button>
            <button type="button" class="hf-step lp-rail-btn" data-action="hero-set-stage" data-stage="4"><span class="hf-dot lp-rail-dot">۴</span><span>تحویل</span></button>
          </div>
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

function getProviderMeta(p) {
  const id = String(p?.id || '').toLowerCase();
  const defaults = {
    digipay: {
      cats: 'online store',
      sub: 'خرید اقساطی آنلاین و پذیرندگان',
      desc: 'اتصال مستقیم به دیجی‌کالا و شبکه فروشگاه‌های آنلاین و حضوری طرف قرارداد با تایید تحویل خودکار.',
      tags: ['دیجی‌کالا', 'کالای دیجیتال', 'لوازم خانگی'],
      logoBg: 'linear-gradient(135deg,#0284c7,#0369a1)',
      glyph: 'د',
      maxMonths: 12,
    },
    tara: {
      cats: 'online store',
      sub: 'بارکد حضوری و خرید آنلاین',
      desc: 'خرید سریع از فروشگاه‌های زنجیره‌ای، پوشاک، لوازم خانگی و خدمات درمانی با بارکد یک‌بارمصرف.',
      tags: ['هایپرمارکت', 'پوشاک', 'درمانی'],
      logoBg: 'linear-gradient(135deg,#7c3aed,#5b21b6)',
      glyph: 'ت',
      maxMonths: 10,
    },
    nesiba: {
      cats: 'welfare online',
      sub: 'کیف اعتبار رفاهی سازمانی',
      desc: 'بهره‌مندی از خدمات رفاهی، بیمه تکمیلی، گردشگری و رزرو هتل‌های طرف قرارداد با شناسه مستعار.',
      tags: ['بیمه', 'گردشگری', 'رفاهی'],
      logoBg: 'linear-gradient(135deg,#0f766e,#047857)',
      glyph: 'ن',
      maxMonths: 12,
    },
  };
  const base = defaults[id] || {
    cats: 'online store',
    sub: p?.integration_pattern || 'پذیرنده طرف قرارداد',
    desc: p?.stores_summary || 'خدمات اعتباری قابل دسترس از کارتابل کارکنان.',
    tags: ['اعتباری', 'سازمانی'],
    logoBg: `linear-gradient(135deg,${p?.color_hex || '#0f766e'},#047857)`,
    glyph: (p?.name || 'ر').trim().charAt(0),
    maxMonths: 12,
  };
  const feeBps = Number.isFinite(Number(p?.fee_bps)) ? Number(p.fee_bps) : 100;
  // Convert total fee_bps from DB cleanly to monthly estimate percentage (minimum 0.1% display precision)
  const monthlyRate = Math.max(0, feeBps / 10000);
  return { ...base, feeBps, monthlyRate };
}

export function renderLanding(state) {
  const pub = state.publicData || {};
  const providers = pub.providers || [];
  const faqs = state.supportPublic?.quick_faqs || [];
  const openFaqId = state.landingOpenFaq;
  const faqCats = ['همه', ...Array.from(new Set(faqs.map((f) => f.category || 'عمومی')))];
  const simProviders = providers.length ? providers : [
    { id: 'digipay', name: 'دیجی‌پی (DigiPay)', fee_bps: 150 },
    { id: 'tara', name: 'تارا (Tara)', fee_bps: 100 },
    { id: 'nesiba', name: 'نسیبا (Nesiba)', fee_bps: 120 },
  ];
  const firstProv = simProviders[0];
  const firstMeta = getProviderMeta(firstProv);
  const initAmt = 25000000;
  const initMonths = 6;
  const initFee = Math.round(initAmt * firstMeta.monthlyRate);
  const initTotal = initAmt + initFee;
  const initMonthly = Math.round(initTotal / initMonths);

  return `
    <section class="lp-hero">
      <div class="container">
        <div class="lp-hero-grid">
          <div class="anim-up">
            <div class="lp-kicker"><span class="lp-kicker-dot"></span> درگاه یکپارچه رفاهی کارکنان سازمان رسا</div>
            <h1 class="lp-title">دسترسی سریع، امن و شفاف به <span class="lp-grad">اعتبار خرید سازمانی</span></h1>
            <p class="lp-lead">
              مانده اعتبار خود را ببینید، قسط‌ها را پیش از خرید شبیه‌سازی کنید و از شبکه‌ی پذیرندگان طرف قرارداد در یک محیط منظم و یکپارچه خرید نمایید.
            </p>
            <div class="lp-hero-cta">
              <button type="button" class="btn btn-primary btn-lg" data-action="nav" data-portal="login-employee">
                ${icon('wallet')} ورود به پنل کارکنان
              </button>
              <a class="btn btn-outline btn-lg" href="#lpSimulator">
                محاسبه سریع اقساط
              </a>
            </div>
            <div class="lp-trust-row">
              <span class="lp-trust-item">${icon('shield', 'icon-sm')} ورود دوعاملی امن</span>
              <span class="lp-trust-item">${icon('clock', 'icon-sm')} یادآوری سررسید اقساط</span>
              <span class="lp-trust-item">${icon('check', 'icon-sm')} ${toFa(Math.max(providers.length, 3))} تامین‌کننده فعال</span>
            </div>
          </div>

          ${renderHeroCardStage()}
        </div>

        ${renderDailyCard(state.todayData)}
      </div>
    </section>

    <section class="lp-section lp-reveal" id="lpSimulator">
      <div class="container">
        <div class="lp-section-head">
          <div>
            <h2>شبیه‌ساز تعاملی خرید و اقساط</h2>
            <p>بر اساس نرخ کارمزد ثبت‌شده تامین‌کنندگان در سامانه روی سقف نمونه ۱۰۰ میلیون تومان</p>
          </div>
        </div>
        <div class="lp-sim-card">
          <div class="lp-sim-controls">
            <div>
              <div class="lp-sim-group-label">
                <span>انتخاب تامین‌کننده</span>
                <span class="lp-sim-val-pill tnum" id="lpSimProvFee">کارمزد کل ${toFa((firstMeta.feeBps / 100).toFixed(2).replace(/\.?0+$/, ''))}٪</span>
              </div>
              <div class="lp-pill-row" id="lpSimProvRow">
                ${simProviders.map((p, idx) => {
                  const pm = getProviderMeta(p);
                  return `<button type="button" class="lp-sel-pill ${idx === 0 ? 'active' : ''}" data-lp-prov="${escapeHtml(p.id)}" data-fee-bps="${pm.feeBps}" data-max="${pm.maxMonths}">${escapeHtml(p.name)}</button>`;
                }).join('')}
              </div>
            </div>

            <div>
              <div class="lp-sim-group-label">
                <span>مبلغ خرید مورد نظر</span>
                <span class="lp-sim-val-pill tnum" id="lpSimAmountLabel">${toFa(initAmt.toLocaleString('en-US'))} تومان</span>
              </div>
              <input type="range" id="lpSimSlider" class="lp-sim-slider" min="1000000" max="100000000" step="1000000" value="${initAmt}" aria-label="مبلغ خرید" />
              <div class="lp-sim-presets">
                <button type="button" class="lp-preset-btn" data-lp-amt="10000000">۱۰ میلیون</button>
                <button type="button" class="lp-preset-btn" data-lp-amt="25000000">۲۵ میلیون</button>
                <button type="button" class="lp-preset-btn" data-lp-amt="50000000">۵۰ میلیون</button>
                <button type="button" class="lp-preset-btn" data-lp-amt="80000000">۸۰ میلیون</button>
              </div>
            </div>

            <div>
              <div class="lp-sim-group-label">
                <span>تعداد اقساط</span>
                <span class="lp-sim-val-pill tnum" id="lpSimMonthsLabel">${toFa(initMonths)} ماهه</span>
              </div>
              <div class="lp-pill-row" id="lpSimMonthsRow">
                ${[3, 6, 9, 12].map((m) => `<button type="button" class="lp-sel-pill ${m === initMonths ? 'active' : ''}" data-lp-m="${m}">${toFa(m)} ماه</button>`).join('')}
              </div>
            </div>
          </div>

          <div class="lp-sim-output">
            <div>
              <div class="lp-sim-out-label">مبلغ تقریبی هر قسط ماهانه</div>
              <div class="lp-sim-out-big tnum" id="lpSimMonthlyOut">${toFa(initMonthly.toLocaleString('en-US'))}</div>
              <div class="lp-sim-out-unit">تومان · تسویه از حقوق یا پرداخت مستقیم</div>
            </div>

            <div class="lp-sim-bar-box">
              <div class="lp-sim-bar-head">
                <span>سهم استفاده‌شده از سقف ۱۰۰ میلیون</span>
                <strong class="tnum" id="lpSimPctText">۲۵٪</strong>
              </div>
              <div class="lp-sim-bar-track"><span class="lp-sim-bar-fill" id="lpSimBarFill" style="transform:scaleX(0.25);"></span></div>
              <div class="lp-sim-bar-sub">مانده اعتبار پس از خرید: <strong class="tnum" id="lpSimRemainOut">${toFa((100000000 - initAmt).toLocaleString('en-US'))} تومان</strong></div>
            </div>

            <div class="lp-sim-kv-grid">
              <div class="lp-sim-kv"><span>جمع کل بازپرداخت</span><strong class="tnum" id="lpSimTotalOut">${toFa(initTotal.toLocaleString('en-US'))} تومان</strong></div>
              <div class="lp-sim-kv"><span>کارمزد برآوردی</span><strong class="tnum" id="lpSimFeeOut">${toFa(initFee.toLocaleString('en-US'))} تومان</strong></div>
            </div>

            <button type="button" class="btn lp-btn-white btn-lg" data-action="nav" data-portal="login-employee">شروع خرید از پنل کارکنان</button>
          </div>
        </div>
      </div>
    </section>

    <section class="lp-section lp-reveal" id="lpSteps">
      <div class="container">
        <div class="lp-section-head">
          <div>
            <h2>مسیر استفاده در ۳ گام</h2>
            <p>فرایند استاندارد دریافت اعتبار تا ثبت تحویل و پیگیری اقساط</p>
          </div>
        </div>
        <div class="lp-steps-grid">
          <div class="lp-step-card">
            <div class="lp-step-top"><span class="lp-step-num tnum">۰۱</span><span class="lp-step-tag">احراز و فعال‌سازی</span></div>
            <h3>ثبت‌نام و تایید عضویت</h3>
            <p>پس از ثبت درخواست و تایید منابع انسانی، سقف اعتبار سازمانی و شناسه ۱۶ رقمی شما فعال می‌شود.</p>
          </div>
          <div class="lp-step-card">
            <div class="lp-step-top"><span class="lp-step-num tnum">۰۲</span><span class="lp-step-tag">رزرو تا تحویل</span></div>
            <h3>انتخاب پذیرنده و خرید</h3>
            <p>از میان تامین‌کنندگان طرف قرارداد سهمیه مجاز را انتخاب کنید؛ وضعیت رزرو، تایید و تحویل به‌صورت زنده ثبت می‌شود.</p>
          </div>
          <div class="lp-step-card">
            <div class="lp-step-top"><span class="lp-step-num tnum">۰۳</span><span class="lp-step-tag">شفافیت کامل</span></div>
            <h3>پیگیری اقساط و پشتیبانی</h3>
            <p>سررسید اقساط، سوابق دفتر کل و تیکت‌های پشتیبانی در هر لحظه در کارتابل شما در دسترس است.</p>
          </div>
        </div>
      </div>
    </section>

    <section class="lp-section lp-reveal" id="lpProviders">
      <div class="container">
        <div class="lp-section-head">
          <div>
            <h2>تامین‌کنندگان طرف قرارداد</h2>
            <p>شبکه فعال خرید آنلاین، حضوری و خدمات رفاهی</p>
          </div>
          <div class="lp-pill-row" id="lpProvFilterRow">
            <button type="button" class="lp-sel-pill active" data-lp-cat="all">همه</button>
            <button type="button" class="lp-sel-pill" data-lp-cat="online">خرید آنلاین</button>
            <button type="button" class="lp-sel-pill" data-lp-cat="store">حضوری</button>
            <button type="button" class="lp-sel-pill" data-lp-cat="welfare">رفاهی و بیمه</button>
          </div>
        </div>
        <div class="prov-carousel-wrap" id="provCarouselWrap">
          <button type="button" class="prov-scroll-btn prov-scroll-prev" data-action="prov-scroll" data-dir="right" aria-label="قبلی">
            ${icon('arrowRight', 'icon-sm')}
          </button>
          <div class="prov-carousel-track lp-prov-grid" id="provCarouselTrack">
            ${providers.map((p) => {
              const pm = getProviderMeta(p);
              return `
                <div class="lp-prov-card" data-lp-cats="${escapeHtml(pm.cats)}">
                  <div class="lp-prov-top">
                    <div class="lp-prov-ident">
                      <span class="lp-prov-logo" style="background:${pm.logoBg};">${escapeHtml(pm.glyph)}</span>
                      <div>
                        <div class="fw-700">${escapeHtml(p.name)}</div>
                        <div class="lp-prov-sub">${escapeHtml(pm.sub)}</div>
                      </div>
                    </div>
                    <span class="lp-live-pill"><span class="lp-live-dot"></span>فعال</span>
                  </div>
                  <p class="lp-prov-desc">${escapeHtml(pm.desc)}</p>
                  <div class="lp-prov-cats">
                    ${pm.tags.map((tag) => `<span class="lp-cat-chip">${escapeHtml(tag)}</span>`).join('')}
                    <span class="lp-cat-chip lp-cat-fee tnum">کارمزد: ${toFa((pm.feeBps / 100).toFixed(2).replace(/\.?0+$/, ''))}٪</span>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
          <button type="button" class="prov-scroll-btn prov-scroll-next" data-action="prov-scroll" data-dir="left" aria-label="بعدی">
            ${icon('arrowLeft', 'icon-sm')}
          </button>
        </div>
      </div>
    </section>

    ${faqs.length ? `
      <section class="lp-section lp-reveal" id="lpFaq">
        <div class="container">
          <div class="lp-section-head">
            <div>
              <h2>پرسش‌های متداول کارکنان</h2>
              <p>برای جستجو تایپ کنید یا نشانگر را روی هر سوال نگه دارید</p>
            </div>
          </div>
          <div class="lp-faq-toolbar">
            <input type="search" id="lpFaqSearch" class="lp-faq-search" placeholder="جستجو در سوالات (مثلاً: دیجی‌پی، قسط، مرجوعی، شناسه ۱۶ رقمی)..." aria-label="جستجو در سوالات متداول" />
            <div class="lp-pill-row" id="lpFaqCatRow">
              ${faqCats.slice(0, 5).map((cat, idx) => `<button type="button" class="lp-sel-pill ${idx === 0 ? 'active' : ''}" data-lp-fcat="${escapeHtml(cat === 'همه' ? 'all' : cat)}">${escapeHtml(cat)}</button>`).join('')}
            </div>
          </div>
          <div class="lp-faq-grid" id="lpFaqGrid">
            ${faqs.slice(0, 8).map((f) => {
              const cat = f.category || 'عمومی';
              return `
                <div class="lp-faq-card faq-modern-card ${openFaqId === f.id ? 'open' : ''}" data-lp-fcat="${escapeHtml(cat)}">
                  <button type="button" class="lp-faq-btn" data-action="landing-toggle-faq" data-id="${f.id}">
                    <span class="lp-faq-title">
                      <span class="lp-faq-cat">${escapeHtml(cat)}</span>
                      <span>${escapeHtml(f.question)}</span>
                    </span>
                    ${icon('chevronDown', 'lp-faq-chev sb-chevron')}
                  </button>
                  <div class="lp-faq-collapse">
                    <div class="lp-faq-body">
                      <div class="lp-faq-body-inner" id="landingFaqBody-${f.id}">
                        ${escapeHtml(f.answer || state.landingFaqAnswers?.[f.id] || 'برای مشاهده پاسخ کلیک کنید.')}
                      </div>
                    </div>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      </section>
    ` : ''}

    <footer class="site-footer">
      <div class="container row-between" style="gap:10px;flex-wrap:wrap;">
        <div class="row" style="gap:10px;flex-wrap:wrap;">
          <strong style="color:var(--text);">سامانه اعتبار و خدمات رفاهی رسا</strong>
          <span class="text-xs text-muted tnum">· ساعات پاسخگویی: شنبه تا چهارشنبه ۰۸:۳۰ تا ۱۷:۰۰</span>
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
