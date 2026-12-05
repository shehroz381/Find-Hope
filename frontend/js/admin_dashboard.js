// ==========================================================================
// Admin Dashboard & Analytics Javascript
// ==========================================================================

async function initAdminCharts() {
    if (typeof Chart !== 'undefined') {
        Chart.defaults.font.family = "'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif";
        Chart.defaults.color = '#64748b';
    }

    try {
        // 1. Fetch Area-wise data
        const areaRes = await fetch('/api/analytics/area-wise');
        const areaJson = await areaRes.json();
        if (areaJson.success && document.getElementById('areaChart')) {
            new Chart(document.getElementById('areaChart'), {
                type: 'bar',
                data: {
                    labels: areaJson.data.labels,
                    datasets: [{
                        label: 'Reported Missing Cases',
                        data: areaJson.data.data,
                        backgroundColor: 'rgba(29, 78, 216, 0.85)',
                        hoverBackgroundColor: '#1d4ed8',
                        borderRadius: 8,
                        borderSkipped: false
                    }]
                },
                options: {
                    responsive: true,
                    plugins: { legend: { display: false } },
                    scales: {
                        y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: 'rgba(148, 163, 184, 0.14)' } },
                        x: { grid: { display: false } }
                    }
                }
            });
        }

        // 2. Fetch Gender Breakdown
        const genderRes = await fetch('/api/analytics/gender');
        const genderJson = await genderRes.json();
        if (genderJson.success && document.getElementById('genderChart')) {
            new Chart(document.getElementById('genderChart'), {
                type: 'doughnut',
                data: {
                    labels: genderJson.data.labels,
                    datasets: [{
                        data: genderJson.data.data,
                        backgroundColor: ['#2563eb', '#ec4899', '#64748b'],
                        borderWidth: 2,
                        borderColor: '#ffffff'
                    }]
                },
                options: {
                    responsive: true,
                    cutout: '64%',
                    plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, padding: 16 } } }
                }
            });
        }

        // 3. Fetch Monthly Case Trends
        const monthlyRes = await fetch('/api/analytics/monthly');
        const monthlyJson = await monthlyRes.json();
        if (monthlyJson.success && document.getElementById('monthlyChart')) {
            new Chart(document.getElementById('monthlyChart'), {
                type: 'line',
                data: {
                    labels: monthlyJson.data.labels,
                    datasets: [
                        {
                            label: 'Registered Reports',
                            data: monthlyJson.data.registered,
                            borderColor: '#2563eb',
                            backgroundColor: 'rgba(37, 99, 235, 0.1)',
                            fill: true,
                            tension: 0.35,
                            pointRadius: 4,
                            pointBackgroundColor: '#2563eb'
                        },
                        {
                            label: 'Resolved / Closed',
                            data: monthlyJson.data.resolved,
                            borderColor: '#059669',
                            backgroundColor: 'rgba(5, 150, 105, 0.1)',
                            fill: true,
                            tension: 0.35,
                            pointRadius: 4,
                            pointBackgroundColor: '#059669'
                        }
                    ]
                },
                options: {
                    responsive: true,
                    plugins: { legend: { labels: { usePointStyle: true } } },
                    scales: {
                        y: { beginAtZero: true, grid: { color: 'rgba(148, 163, 184, 0.14)' } },
                        x: { grid: { display: false } }
                    }
                }
            });
        }

        // 4. Fetch CCTV Verification breakdown
        const cctvRes = await fetch('/api/analytics/cctv');
        const cctvJson = await cctvRes.json();
        if (cctvJson.success && document.getElementById('cctvChart')) {
            new Chart(document.getElementById('cctvChart'), {
                type: 'doughnut',
                data: {
                    labels: cctvJson.data.labels,
                    datasets: [{
                        data: cctvJson.data.data,
                        backgroundColor: ['#f59e0b', '#3b82f6', '#10b981', '#ef4444'],
                        borderWidth: 2,
                        borderColor: '#ffffff'
                    }]
                },
                options: {
                    responsive: true,
                    cutout: '58%',
                    plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, padding: 14 } } }
                }
            });
        }
    } catch (e) {
        console.error('Error rendering analytics charts:', e);
    }
}

document.addEventListener('DOMContentLoaded', () => {
    if (typeof Chart !== 'undefined') {
        initAdminCharts();
    }
});
