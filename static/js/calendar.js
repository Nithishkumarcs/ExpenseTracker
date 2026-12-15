function _localTodayISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const CalendarWidget = {
  currentMonth: _localTodayISO().slice(0, 7),
  selectedDate: _localTodayISO(),
  activityDays: {},

  init(onMonthChange, onDateSelect) {
    this.onMonthChange = onMonthChange;
    this.onDateSelect = onDateSelect;

    document.getElementById("calPrevBtn")?.addEventListener("click", () => this.shiftMonth(-1));
    document.getElementById("calNextBtn")?.addEventListener("click", () => this.shiftMonth(1));
    document.getElementById("calDrawerClose")?.addEventListener("click", () => {
      document.getElementById("calendarDateDrawer")?.classList.add("hidden");
    });
  },

  shiftMonth(delta) {
    const [y, m] = this.currentMonth.split("-").map(Number);
    const dt = new Date(y, m - 1 + delta, 1);
    const nextStr = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}`;
    this.currentMonth = nextStr;
    if (this.onMonthChange) this.onMonthChange(nextStr);
  },

  render(monthStr, activityDays = {}) {
    this.currentMonth = monthStr;
    this.activityDays = activityDays;

    const [year, month] = monthStr.split("-").map(Number);
    const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const labelEl = document.getElementById("calMonthLabel");
    if (labelEl) labelEl.textContent = `${monthNames[month - 1]} ${year}`;

    const grid = document.getElementById("calendarGrid");
    if (!grid) return;
    grid.innerHTML = "";

    const firstDay = new Date(year, month - 1, 1);
    const startOffset = (firstDay.getDay() + 6) % 7; // Mon=0 .. Sun=6
    const daysInMonth = new Date(year, month, 0).getDate();
    const prevMonthDays = new Date(year, month - 1, 0).getDate();

    // Leading muted days
    for (let i = startOffset - 1; i >= 0; i--) {
      const btn = document.createElement("button");
      btn.className = "cal-day muted";
      btn.textContent = prevMonthDays - i;
      btn.disabled = true;
      grid.appendChild(btn);
    }

    // Current month days
    for (let d = 1; d <= daysInMonth; d++) {
      const dateStr = `${year}-${String(month).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
      const btn = document.createElement("button");
      btn.className = "cal-day";
      if (dateStr === this.selectedDate) btn.classList.add("selected");
      btn.textContent = d;

      if (activityDays[dateStr]) {
        const dot = document.createElement("span");
        dot.className = "cal-dot";
        btn.appendChild(dot);
      }

      btn.addEventListener("click", () => {
        this.selectedDate = dateStr;
        this.render(this.currentMonth, this.activityDays);
        if (this.onDateSelect) this.onDateSelect(dateStr);
      });
      grid.appendChild(btn);
    }

    // Trailing muted days to complete grid
    const totalCells = startOffset + daysInMonth;
    const trailing = (7 - (totalCells % 7)) % 7;
    for (let i = 1; i <= trailing; i++) {
      const btn = document.createElement("button");
      btn.className = "cal-day muted";
      btn.textContent = i;
      btn.disabled = true;
      grid.appendChild(btn);
    }
  },

  showDateTransactions(dateStr, items) {
    const drawer = document.getElementById("calendarDateDrawer");
    const title = document.getElementById("calDrawerDate");
    const list = document.getElementById("calDrawerList");
    if (!drawer || !title || !list) return;

    title.textContent = `Activity on ${dateStr}`;
    if (!items.length) {
      list.innerHTML = `<div class="cal-drawer-item"><span>No transactions</span><span>${Currency.format(0)}</span></div>`;
    } else {
      list.innerHTML = items
        .map(
          (tx) => `
          <div class="cal-drawer-item">
            <span>${tx.title} (${tx.category_name})</span>
            <span style="color:${tx.type === "income" ? "#22c55e" : "#fb7185"};font-weight:600">
              ${tx.type === "income" ? "+" : "-"}${Currency.format(tx.amount)}
            </span>
          </div>`
        )
        .join("");
    }
    drawer.classList.remove("hidden");
  },
};
