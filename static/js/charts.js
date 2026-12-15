const DashboardCharts = {
  trendChart: null,
  statsChart: null,

  renderSpendingTrend(data) {
    const ctx = document.getElementById("spendingTrendChart");
    if (!ctx) return;

    if (this.trendChart) {
      this.trendChart.destroy();
    }

    const c2d = ctx.getContext("2d");
    const gradient = c2d.createLinearGradient(0, 0, 0, 160);
    gradient.addColorStop(0, "rgba(168, 85, 247, 0.42)");
    gradient.addColorStop(1, "rgba(168, 85, 247, 0.0)");

    this.trendChart = new Chart(ctx, {
      type: "line",
      data: {
        labels: data.labels || [],
        datasets: [
          {
            label: "Spending",
            data: data.values || [],
            borderColor: "#a855f7",
            backgroundColor: gradient,
            borderWidth: 2.5,
            fill: true,
            tension: 0.42,
            pointRadius: 4,
            pointHoverRadius: 6,
            pointBackgroundColor: "#e9d5ff",
            pointBorderColor: "#9333ea",
            pointBorderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#ffffff",
            titleColor: "#1e1b4b",
            bodyColor: "#1e1b4b",
            padding: 10,
            cornerRadius: 10,
            displayColors: false,
            callbacks: {
              label: (item) => Currency.format(item.raw),
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: "#64748b", font: { size: 10 }, maxTicksLimit: 7 },
          },
          y: {
            grid: { color: "rgba(255,255,255,0.05)" },
            ticks: {
              color: "#64748b",
              font: { size: 10 },
              callback: (v) => {
                const cv = Currency.convert(v);
                return cv >= 1000 ? `${Currency.get().symbol}${(cv / 1000).toFixed(1)}k` : `${Currency.get().symbol}${Math.round(cv)}`;
              },
            },
          },
        },
      },
    });
  },

  renderStatistics(data) {
    const ctx = document.getElementById("statisticsChart");
    if (!ctx) return;

    if (this.statsChart) {
      this.statsChart.destroy();
    }

    this.statsChart = new Chart(ctx, {
      type: "bar",
      data: {
        labels: data.labels || ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        datasets: [
          {
            label: "Expenses",
            data: data.expenses || [],
            backgroundColor: "#a855f7",
            borderRadius: 6,
            barPercentage: 0.72,
            categoryPercentage: 0.65,
          },
          {
            label: "Income",
            data: data.income || [],
            backgroundColor: "#5b21b6",
            borderRadius: 6,
            barPercentage: 0.72,
            categoryPercentage: 0.65,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#1e1b4b",
            titleColor: "#fff",
            bodyColor: "#e9d5ff",
            padding: 9,
            cornerRadius: 8,
            callbacks: {
              label: (item) => `${item.dataset.label}: ${Currency.formatShort(item.raw)}`,
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: "#94a3b8", font: { size: 11 } },
          },
          y: {
            grid: { color: "rgba(255,255,255,0.05)" },
            ticks: {
              color: "#64748b",
              font: { size: 10 },
              callback: (v) => {
                const cv = Currency.convert(v);
                return cv >= 1000 ? `${Currency.get().symbol}${(cv / 1000).toFixed(1)}k` : `${Currency.get().symbol}${Math.round(cv)}`;
              },
            },
          },
        },
      },
    });
  },

  renderCategoryRings(categories) {
    const grid = document.getElementById("categoryRingsGrid");
    if (!grid) return;

    const top4 = (categories || []).slice(0, 4);
    if (!top4.length) {
      grid.innerHTML = `<p class="muted-text" style="grid-column:1/-1">No category expenses yet.</p>`;
      return;
    }

    const r = 26;
    const circ = 2 * Math.PI * r;

    grid.innerHTML = top4
      .map((c, idx) => {
        const pct = Math.min(100, Math.max(0, c.percentage));
        const offset = circ - (pct / 100) * circ;
        const gradId = `ringGrad-${idx}`;
        return `
          <div class="cat-ring-item">
            <div class="cat-ring-svg">
              <svg viewBox="0 0 68 68">
                <defs>
                  <linearGradient id="${gradId}" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="#c084fc"/>
                    <stop offset="100%" stop-color="${c.color || "#7c3aed"}"/>
                  </linearGradient>
                </defs>
                <circle cx="34" cy="34" r="${r}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-width="7"/>
                <circle cx="34" cy="34" r="${r}" fill="none" stroke="url(#${gradId})" stroke-width="7"
                        stroke-linecap="round" stroke-dasharray="${circ}" stroke-dashoffset="${offset}"/>
              </svg>
              <div class="cat-ring-pct">${Math.round(pct)}%</div>
            </div>
            <span class="cat-ring-name" title="${c.name}">${c.name}</span>
            <span class="cat-ring-amt">${Currency.formatShort(c.amount)}</span>
          </div>
        `;
      })
      .join("");
  },
};
