// Chart rendering using Chart.js with full Light/Dark theme readability.

let activeCharts = [];

export function destroyCharts() {
  for (const ch of activeCharts) {
    try { ch.destroy(); } catch { /* ignore */ }
  }
  activeCharts = [];
}

export function renderAdminCharts(dashboardData, opts = {}) {
  destroyCharts();
  if (!dashboardData || typeof window.Chart === 'undefined') return;
  const skipAnim = Boolean(opts.skipAnim);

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
        },
        scales: {
          y: {
            beginAtZero: true,
            grid: { color: gridColor },
            ticks: { color: tickColor, font: { family: 'IRANSansFaNum', size: 11 } },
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
        },
      },
    }));
  }
}
