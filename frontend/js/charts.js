// Chart rendering using Chart.js with full Light/Dark theme readability and IRANSansFaNum digits.

import { toFa } from './utils.js';

let activeCharts = [];
let chartJsPromise = null;

export function ensureChartJs() {
  if (typeof window.Chart !== 'undefined') return Promise.resolve(window.Chart);
  if (chartJsPromise) return chartJsPromise;
  chartJsPromise = new Promise((resolve, reject) => {
    const s = document.createElement('script');
    s.src = '/vendor/chart.umd.min.js?v=4.4.1';
    s.async = true;
    s.onload = () => resolve(window.Chart);
    s.onerror = (err) => { chartJsPromise = null; reject(err); };
    document.head.appendChild(s);
  });
  return chartJsPromise;
}

export function destroyCharts() {
  for (const ch of activeCharts) {
    try { ch.destroy(); } catch { /* ignore */ }
  }
  activeCharts = [];
}

export async function renderAdminCharts(dashboardData, opts = {}) {
  destroyCharts();
  if (!dashboardData) return;
  if (typeof window.Chart === 'undefined') {
    try {
      await ensureChartJs();
    } catch {
      return;
    }
  }
  if (typeof window.Chart === 'undefined') return;
  const skipAnim = Boolean(opts.skipAnim);

  if (window.Chart.defaults?.font) {
    window.Chart.defaults.font.family = 'IRANSansFaNum, system-ui, sans-serif';
  }

  const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
  const tickColor = isDark ? '#cbd5e1' : '#334155';
  const gridColor = isDark ? 'rgba(148, 163, 184, 0.14)' : '#eef2f6';
  const borderColor = isDark ? '#101a2e' : '#ffffff';

  const monthlyEl = document.getElementById('chartMonthly');
  if (monthlyEl && dashboardData.monthly_series) {
    const ms = dashboardData.monthly_series;
    activeCharts.push(new window.Chart(monthlyEl, {
      type: 'bar',
      data: {
        labels: ms.labels,
        datasets: ms.datasets.map((ds) => ({
          label: ds.label,
          data: ds.data_millions,
          backgroundColor: ds.color,
          borderRadius: 6,
          maxBarThickness: 36,
        })),
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: skipAnim ? false : { duration: 420 },
        plugins: {
          legend: {
            position: 'bottom',
            labels: { color: tickColor, font: { family: 'IRANSansFaNum', size: 12 }, boxWidth: 12 },
          },
          tooltip: {
            titleFont: { family: 'IRANSansFaNum', size: 12 },
            bodyFont: { family: 'IRANSansFaNum', size: 12 },
            callbacks: {
              label: (ctx) => `${ctx.dataset.label || ''}: ${toFa(Number(ctx.parsed?.y ?? 0).toLocaleString('en-US'))} میلیون تومان`,
            },
          },
        },
        scales: {
          y: {
            beginAtZero: true,
            grid: { color: gridColor },
            ticks: {
              color: tickColor,
              font: { family: 'IRANSansFaNum', size: 11 },
              callback: (val) => toFa(Number(val).toLocaleString('en-US')),
            },
          },
          x: {
            grid: { display: false },
            ticks: { color: tickColor, font: { family: 'IRANSansFaNum', size: 11 } },
          },
        },
      },
    }));
  }

  const donutEl = document.getElementById('chartProviderShare');
  if (donutEl && dashboardData.provider_breakdown) {
    const items = dashboardData.provider_breakdown;
    const values = items.map((p) => Math.max(0, Number(p.used_toman || 0) + Number(p.reserved_toman || 0)));
    const safeValues = values.some((v) => v > 0) ? values : items.map(() => 1);
    activeCharts.push(new window.Chart(donutEl, {
      type: 'doughnut',
      data: {
        labels: items.map((p) => p.name),
        datasets: [{
          data: safeValues,
          backgroundColor: items.map((p) => p.color_hex),
          borderWidth: 2,
          borderColor,
          hoverOffset: 6,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: skipAnim ? false : { duration: 420 },
        cutout: '66%',
        plugins: {
          legend: {
            position: 'bottom',
            labels: { color: tickColor, font: { family: 'IRANSansFaNum', size: 12 }, boxWidth: 12 },
          },
          tooltip: {
            titleFont: { family: 'IRANSansFaNum', size: 12 },
            bodyFont: { family: 'IRANSansFaNum', size: 12 },
            callbacks: {
              label: (ctx) => `${ctx.label || ''}: ${toFa(Number(ctx.parsed ?? 0).toLocaleString('en-US'))} تومان`,
            },
          },
        },
      },
    }));
  }
}
