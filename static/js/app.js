function todayISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const AppState = {
  month: todayISO().slice(0, 7),
  selectedDate: "",
  sankeyPeriod: "month",
  trendPeriod: "week",
  catPeriod: "month",
  categories: [],
  familyMembers: [],
  pendingUploadRows: [],
  user: null,
};

function showToast(message, isError = false) {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const el = document.createElement("div");
  el.className = `toast ${isError ? "error" : ""}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

function fmtMoney(val) {
  return Currency.format(val);
}

function fmtShortMoney(val) {
  return Currency.formatShort(val);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function switchPage(pageName) {
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.page === pageName);
  });
  document.querySelectorAll(".page-section").forEach((s) => {
    s.classList.toggle("active", s.id === `page-${pageName}`);
  });
  document.getElementById("sidebar")?.classList.remove("open");
  document.getElementById("sidebarBackdrop")?.classList.remove("open");

  if (pageName === "dashboard") refreshDashboard();
  if (pageName === "transactions") loadAllTransactions();
  if (pageName === "categories") loadCategoryAnalysisPage();
  if (pageName === "budgets") loadBudgetPlannerPage();
  if (pageName === "bills") loadBillsPage();
  if (pageName === "savings") loadSavingsPage();
  if (pageName === "family") loadFamilyPage();
  if (pageName === "reports") loadReportsPage();
}

async function loadCategoriesDropdowns() {
  const [cats, famData] = await Promise.all([
    API.getCategories(),
    API.getFamilyMembers(AppState.month).catch(() => ({ members: [] })),
  ]);
  AppState.categories = cats;
  AppState.familyMembers = famData.members || [];

  const selects = ["expCategory", "modalTxCategory", "txCategoryFilter", "budgetCategorySelect"];
  selects.forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    const prev = el.value;
    let html = "";
    if (id === "txCategoryFilter") html += `<option value="">All Categories</option>`;
    if (id === "budgetCategorySelect") html += `<option value="total">Total Monthly Budget</option>`;
    html += AppState.categories.map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("");
    el.innerHTML = html;
    if (prev) el.value = prev;
  });

  ["expMember", "modalTxMember"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    const prev = el.value;
    el.innerHTML = AppState.familyMembers
      .map((m) => `<option value="${escapeHtml(m.name)}">${escapeHtml(m.name)} (${escapeHtml(m.relation)})</option>`)
      .join("");
    if (prev) el.value = prev;
  });
}

async function refreshDashboard() {
  try {
    const [summary, sankey, trend, catAnalysis, stats, calData, insights, recentTx] = await Promise.all([
      API.getSummary(AppState.month),
      API.getSankey(AppState.month, AppState.sankeyPeriod),
      API.getTrend(AppState.month, AppState.trendPeriod),
      API.getCategoryAnalysis(AppState.month, AppState.catPeriod),
      API.getStatistics(AppState.month),
      API.getCalendar(AppState.month),
      API.getAiInsights(AppState.month),
      API.getTransactions(AppState.selectedDate ? { date: AppState.selectedDate, limit: 10 } : { month: AppState.month, limit: 5 }),
    ]);

    // Summary Cards
    const balEl = document.getElementById("cardBalance");
    const balDelta = document.getElementById("cardBalanceDelta");
    if (balEl && balDelta) {
      balEl.textContent = fmtMoney(summary.total_balance);
      balDelta.textContent = `${summary.balance_change_pct >= 0 ? "↑ +" : "↓ "}${summary.balance_change_pct}% vs last month`;
      balDelta.className = `stat-delta ${summary.balance_change_pct >= 0 ? "positive" : "negative"}`;
    }

    document.getElementById("cardIncome").textContent = fmtMoney(summary.income);
    const incDelta = document.getElementById("cardIncomeDelta");
    incDelta.textContent = `${summary.income_change_pct >= 0 ? "↑ +" : "↓ "}${summary.income_change_pct}% vs last month`;
    incDelta.className = `stat-delta ${summary.income_change_pct >= 0 ? "positive" : "negative"}`;

    document.getElementById("cardExpenses").textContent = fmtMoney(summary.expenses);
    const expDelta = document.getElementById("cardExpensesDelta");
    expDelta.textContent = `${summary.expenses_change_pct >= 0 ? "↑ +" : "↓ "}${summary.expenses_change_pct}% vs last month`;
    expDelta.className = `stat-delta ${summary.expenses_change_pct <= 0 ? "positive" : "negative"}`;

    document.getElementById("cardLimitBar").style.width = `${Math.min(100, summary.limit_pct)}%`;
    document.getElementById("cardLimitSpent").textContent = fmtMoney(summary.expenses);
    document.getElementById("cardLimitTotal").textContent = fmtMoney(summary.monthly_limit);

    // Sankey
    SankeyFlow.render("sankeyContainer", sankey);

    // AI Insights Card
    document.getElementById("aiInsightHeadline").textContent = insights.headline;
    document.getElementById("aiInsightStatus").textContent = insights.status;

    // Monthly Budget Overview
    const utilPct = Math.min(100, summary.budget_utilization_pct);
    document.getElementById("overviewProgressBar").style.width = `${utilPct}%`;
    document.getElementById("overviewPct").textContent = `${Math.round(summary.budget_utilization_pct)}%`;
    document.getElementById("overviewTotalBudget").textContent = fmtShortMoney(summary.monthly_budget);
    document.getElementById("overviewSpent").textContent = fmtShortMoney(summary.expenses);
    document.getElementById("overviewRemaining").textContent = fmtShortMoney(summary.remaining_budget);

    // Charts
    DashboardCharts.renderSpendingTrend(trend);
    DashboardCharts.renderCategoryRings(catAnalysis.categories);
    DashboardCharts.renderStatistics(stats);

    // Calendar
    CalendarWidget.render(AppState.month, calData.days || {});

    // Recent Transactions
    renderRecentTransactions(recentTx);

    // Update Bill Reminder 3-day urgent notification badge
    Promise.all([API.getBills(), API.getPredictiveAlerts(AppState.month)])
      .then(([bills, pred]) => updateBillNotificationBadge(bills, pred))
      .catch(() => {});
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderRecentTransactions(items) {
  const list = document.getElementById("recentTransactionsList");
  if (!list) return;
  if (!items.length) {
    list.innerHTML = `<p class="muted-text">No transactions this month.</p>`;
    return;
  }
  list.innerHTML = items
    .map((tx) => {
      const isInc = tx.type === "income";
      const iconChar = isInc ? "💼" : "🧾";
      return `
        <div class="tx-item">
          <div class="tx-left">
            <div class="tx-icon">${iconChar}</div>
            <div class="tx-meta">
              <div class="tx-name">${escapeHtml(tx.title)}</div>
              <div class="tx-cat">${escapeHtml(tx.category_name)}${tx.member_name ? ` • <span style="color:#c084fc">${escapeHtml(tx.member_name)}</span>` : ""}</div>
            </div>
          </div>
          <div class="tx-right">
            <div class="tx-amt ${isInc ? "income" : "expense"}">
              ${isInc ? "+" : "-"}${fmtMoney(tx.amount)}
            </div>
            <div class="tx-date">${escapeHtml(tx.date)}</div>
          </div>
        </div>
      `;
    })
    .join("");
}

/* ---------------- TRANSACTIONS PAGE ---------------- */
async function loadAllTransactions() {
  const search = document.getElementById("txSearchInput")?.value || "";
  const type = document.getElementById("txTypeFilter")?.value || "all";
  const category_id = document.getElementById("txCategoryFilter")?.value || "";
  const date = document.getElementById("txDateFilter")?.value || "";

  const items = await API.getTransactions({
    month: date ? "" : AppState.month,
    date,
    type,
    category_id,
    search,
  });

  const tbody = document.getElementById("allTransactionsBody");
  if (!tbody) return;
  if (!items.length) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:#94a3b8;padding:24px;">No matching transactions found.</td></tr>`;
    return;
  }

  tbody.innerHTML = items
    .map((tx) => {
      const isInc = tx.type === "income";
      return `
        <tr>
          <td>${escapeHtml(tx.date)}</td>
          <td><strong>${escapeHtml(tx.title)}</strong>${tx.member_name ? ` <span style="font-size:11px;color:#c084fc">(${escapeHtml(tx.member_name)})</span>` : ""}</td>
          <td><span class="badge-pill" style="background:${tx.category_color}28;color:${tx.category_color}">${escapeHtml(tx.category_name)}</span></td>
          <td>${isInc ? "Income" : "Expense"}</td>
          <td style="color:${isInc ? "#22c55e" : "#fb7185"};font-weight:700">${isInc ? "+" : "-"}${fmtMoney(tx.amount)}</td>
          <td>
            <button class="btn-edit-sm" onclick="openEditTxModal(${tx.id}, '${tx.type}')">Edit</button>
            <button class="btn-danger-sm" onclick="deleteTransaction(${tx.id}, '${tx.type}')">Delete</button>
          </td>
        </tr>
      `;
    })
    .join("");
}

window.deleteTransaction = async function (id, type) {
  try {
    if (type === "income") {
      await API.deleteIncome(id);
    } else {
      await API.deleteExpense(id);
    }
    showToast("Transaction deleted");
    await loadAllTransactions();
    await refreshDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
};

window.openEditTxModal = async function (id, type) {
  const items = await API.getTransactions({ type });
  const tx = items.find((x) => x.id === id && x.type === type);
  if (!tx) return;
  document.getElementById("txModalTitle").textContent = `Edit ${type === "income" ? "Income" : "Expense"}`;
  document.getElementById("modalTxId").value = tx.id;
  document.getElementById("modalTxType").value = type;
  document.getElementById("modalTxType").disabled = true;
  document.getElementById("modalTxTitle").value = tx.title;
  document.getElementById("modalTxAmount").value = tx.amount;
  document.getElementById("modalTxDate").value = tx.date;
  document.getElementById("modalTxNotes").value = tx.notes || "";
  document.getElementById("modalTxCategoryGroup").classList.toggle("hidden", type === "income");
  document.getElementById("modalTxMemberGroup").classList.toggle("hidden", type === "income");
  if (tx.category_id) document.getElementById("modalTxCategory").value = tx.category_id;
  if (tx.member_name) document.getElementById("modalTxMember").value = tx.member_name;
  document.getElementById("txModal").classList.remove("hidden");
};

function openAddTxModal() {
  document.getElementById("txModalTitle").textContent = "Add Transaction";
  document.getElementById("modalTxId").value = "";
  document.getElementById("modalTxType").disabled = false;
  document.getElementById("modalTxType").value = "expense";
  document.getElementById("modalTxCategoryGroup").classList.remove("hidden");
  document.getElementById("modalTxMemberGroup").classList.remove("hidden");
  document.getElementById("modalTxTitle").value = "";
  document.getElementById("modalTxAmount").value = "";
  document.getElementById("modalTxDate").value = todayISO();
  document.getElementById("modalTxNotes").value = "";
  document.getElementById("txModal").classList.remove("hidden");
}

/* ---------------- CATEGORY ANALYSIS PAGE ---------------- */
async function loadCategoryAnalysisPage() {
  const data = await API.getCategoryAnalysis(AppState.month, "month");
  const topWrap = document.getElementById("catAnalysisHighlight");
  const high = data.highest_category;
  if (topWrap) {
    topWrap.innerHTML = `
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Monthly Total Spent</span><h2 class="stat-value">${fmtMoney(data.total_spent)}</h2></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Highest Spending Category</span><h2 class="stat-value">${high ? escapeHtml(high.name) : "N/A"}</h2><span class="stat-delta negative">${high ? fmtMoney(high.amount) + " (" + high.percentage + "%)" : ""}</span></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Active Categories</span><h2 class="stat-value">${data.categories.length}</h2></div></div>
    `;
  }

  const tbody = document.getElementById("catAnalysisTableBody");
  if (tbody) {
    tbody.innerHTML = data.categories
      .map(
        (c) => `
        <tr>
          <td><span class="badge-pill" style="background:${c.color}28;color:${c.color}">${escapeHtml(c.name)}</span></td>
          <td>${fmtMoney(c.amount)}</td>
          <td>${c.percentage}%</td>
          <td>${fmtMoney(c.prev_month_amount)}</td>
          <td style="color:${c.mom_change_pct > 0 ? "#fb7185" : "#22c55e"}">${c.mom_change_pct >= 0 ? "+" : ""}${c.mom_change_pct}%</td>
        </tr>`
      )
      .join("");
  }

  const badges = document.getElementById("categoryBadgesList");
  if (badges) {
    badges.innerHTML = AppState.categories
      .map((c) => `<span class="badge-pill" style="background:${c.color}25;color:${c.color};border:1px solid ${c.color}55">${escapeHtml(c.name)}</span>`)
      .join("");
  }
}

/* ---------------- BUDGET PLANNER PAGE ---------------- */
async function loadBudgetPlannerPage() {
  const planMonth = document.getElementById("planMonthInput")?.value || "2027-01";
  const [budgets, plan] = await Promise.all([
    API.getBudgets(AppState.month),
    API.getPlannedExpenses(planMonth),
  ]);

  // Future Month Planner Summary Cards
  const sumGrid = document.getElementById("plannerSummaryGrid");
  if (sumGrid) {
    const top = plan.top_item;
    sumGrid.innerHTML = `
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Planning Month</span><h2 class="stat-value">${escapeHtml(plan.month)}</h2><span class="stat-delta positive">Isolated from current expenses</span></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Total Needed for ${escapeHtml(plan.month)}</span><h2 class="stat-value">${fmtMoney(plan.total_planned)}</h2><span class="stat-delta negative">${plan.count} planned item(s)</span></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Highest Planned Expense</span><h2 class="stat-value" style="font-size:18px;">${top ? escapeHtml(top.title) : "None"}</h2><span class="stat-delta positive">${top ? fmtMoney(top.amount) : "Add items below"}</span></div></div>
    `;
  }

  const headEl = document.getElementById("planMonthHeading");
  if (headEl) headEl.textContent = plan.month;
  const badgeEl = document.getElementById("planTotalBadge");
  if (badgeEl) badgeEl.textContent = `Total: ${fmtMoney(plan.total_planned)}`;

  const planBody = document.getElementById("plannedExpensesBody");
  if (planBody) {
    if (!plan.items.length) {
      planBody.innerHTML = `<tr><td colspan="4" style="text-align:center;color:#94a3b8;padding:24px;">No planned expenses for ${escapeHtml(plan.month)} yet. Pick a preset on the left (Rent, Electricity, Gas, Food, Transportation).</td></tr>`;
    } else {
      planBody.innerHTML = plan.items
        .map(
          (p) => `
          <tr>
            <td><strong>${escapeHtml(p.title)}</strong>${p.notes ? `<div style="font-size:11px;color:#94a3b8">${escapeHtml(p.notes)}</div>` : ""}</td>
            <td><span class="badge-pill" style="background:rgba(139,92,246,0.2);color:#e9d5ff">${escapeHtml(p.category_name)}</span></td>
            <td style="font-weight:700;color:#fb7185">${fmtMoney(p.amount)}</td>
            <td><button class="btn-danger-sm" onclick="deletePlannedExpenseItem(${p.id})">Remove</button></td>
          </tr>`
        )
        .join("");
    }
  }

  const container = document.getElementById("budgetsListContainer");
  if (!container) return;

  if (!budgets.length) {
    container.innerHTML = `<p class="muted-text">No budgets set for ${AppState.month}.</p>`;
    return;
  }

  container.innerHTML = budgets
    .map((b) => {
      const pct = Math.min(100, b.utilization_pct);
      return `
        <div class="budget-item-row">
          <div class="budget-item-top">
            <span>${escapeHtml(b.category_name)}</span>
            <span>${fmtMoney(b.spent)} / ${fmtMoney(b.amount)} (${b.utilization_pct}%)</span>
          </div>
          <div class="limit-bar-track">
            <div class="limit-bar-fill" style="width:${pct}%;${b.over_budget ? "background:#fb7185;" : ""}"></div>
          </div>
          <div style="display:flex;justify-content:space-between;font-size:11.5px;color:${b.over_budget ? "#fda4af" : "#94a3b8"}">
            <span>${b.over_budget ? "⚠ Over budget!" : "On track"}</span>
            <span>Remaining: ${fmtMoney(b.remaining)}</span>
          </div>
        </div>
      `;
    })
    .join("");
}

window.deletePlannedExpenseItem = async function (id) {
  try {
    await API.deletePlannedExpense(id);
    showToast("Planned expense removed");
    await loadBudgetPlannerPage();
  } catch (err) {
    showToast(err.message, true);
  }
};

/* ---------------- BILL REMINDER PAGE ---------------- */
let billsViewMode = "upcoming";

function updateBillNotificationBadge(bills, pred) {
  const pendingUrgent = (bills || []).filter((b) => b.status !== "paid" && b.days_left <= 3);
  const predUrgent = ((pred && pred.predictions) || []).filter((p) => typeof p.days_left === "number" && p.days_left <= 3);
  const urgentCount = pendingUrgent.length + predUrgent.length;

  const pendingAny = (bills || []).filter((b) => b.status !== "paid").length;
  const predWithin30 = ((pred && pred.predictions) || []).filter((p) => typeof p.days_left === "number" && p.days_left <= 30).length;

  const navBadge = document.getElementById("billNavBadge");
  if (navBadge) {
    if (urgentCount > 0) {
      navBadge.textContent = urgentCount;
      navBadge.classList.remove("hidden");
    } else if (pendingAny + predWithin30 > 0) {
      navBadge.textContent = pendingAny + predWithin30;
      navBadge.classList.remove("hidden");
    } else {
      navBadge.classList.add("hidden");
    }
  }
  return pendingUrgent;
}

async function loadBillsPage() {
  const [bills, pred] = await Promise.all([API.getBills(), API.getPredictiveAlerts(AppState.month)]);
  const urgentBills = updateBillNotificationBadge(bills, pred);
  const pending = bills.filter((b) => b.status !== "paid");
  const dueSoon = pending.filter((b) => b.urgency === "overdue" || b.urgency === "due_soon");
  const pendingTotal = pending.reduce((sum, b) => sum + b.amount, 0);

  const urgentBanner = document.getElementById("billUrgentBanner");
  if (urgentBanner) {
    if (urgentBills.length > 0) {
      const names = urgentBills.map((b) => `${b.title} (${b.days_left < 0 ? "Overdue" : b.days_left === 0 ? "Today" : `in ${b.days_left}d`})`).join(", ");
      urgentBanner.textContent = `🔔 Urgent Bill Notification: ${urgentBills.length} bill(s) due within 3 days — ${names}`;
      urgentBanner.classList.remove("hidden");
    } else {
      urgentBanner.classList.add("hidden");
    }
  }

  const grid = document.getElementById("billsSummaryGrid");
  if (grid) {
    grid.innerHTML = `
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Pending Bills Total</span><h2 class="stat-value">${fmtMoney(pendingTotal)}</h2><span class="stat-delta negative">${pending.length} unpaid bill(s)</span></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Due in Next 30 Days</span><h2 class="stat-value">${dueSoon.length}</h2><span class="stat-delta ${dueSoon.length ? "negative" : "positive"}">${dueSoon.length ? "Reserve from salary" : "All clear"}</span></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Next Month Predicted</span><h2 class="stat-value">${fmtMoney(pred.total_predicted)}</h2><span class="stat-delta positive">${pred.next_month_label} (${pred.count} items)</span></div></div>
    `;
  }

  const tbody = document.getElementById("billsTableBody");
  if (!tbody) return;

  const badgeStyle = {
    overdue: "background:rgba(239,68,68,0.28);color:#fecaca;border:1px solid rgba(239,68,68,0.6)",
    urgent_3d: "background:rgba(239,68,68,0.28);color:#fecaca;border:1px solid rgba(239,68,68,0.6);box-shadow:0 0 10px rgba(239,68,68,0.35)",
    due_soon: "background:rgba(245,158,11,0.2);color:#fcd34d",
    upcoming: "background:rgba(139,92,246,0.2);color:#e9d5ff",
    predicted: "background:rgba(6,182,212,0.2);color:#67e8f9",
    paid: "background:rgba(34,197,94,0.2);color:#86efac",
  };
  const badgeText = (b) => {
    if (b.urgency === "paid") return "Paid";
    if (b.urgency === "overdue") return `🔔 Overdue (${Math.abs(b.days_left)}d)`;
    if (b.days_left === 0) return "🔔 Due Today";
    if (b.days_left <= 3) return `🔔 Due in ${b.days_left}d`;
    return `Due in ${b.days_left}d`;
  };

  let rows = [];
  if (billsViewMode === "upcoming") {
    const existingKeys = new Set(pending.map((b) => `${b.title.toLowerCase()}|${b.due_date}`));
    const predictedRows = (pred.predictions || [])
      .filter((p) => !existingKeys.has(`${p.title.toLowerCase()}|${p.predicted_date}`))
      .map((p) => {
        const dLeft = typeof p.days_left === "number" ? p.days_left : 30;
        const urg = dLeft < 0 ? "overdue" : dLeft <= 30 ? "due_soon" : "upcoming";
        return {
          id: null,
          title: p.title,
          bill_type: p.category,
          frequency: p.source,
          due_date: p.predicted_date,
          amount: p.predicted_amount,
          days_left: dLeft,
          urgency: urg,
          isPredicted: true,
        };
      });
    rows = [...pending, ...predictedRows].sort((a, b) => a.due_date.localeCompare(b.due_date));
  } else {
    rows = bills;
  }

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:#94a3b8;padding:24px;">No bills to show. Add Water, Mobile, Rent, Electricity, Fuels, Wi-Fi, or Mutual Funds on the left.</td></tr>`;
    return;
  }

  tbody.innerHTML = rows
    .map(
      (b) => `
      <tr>
        <td>
          <strong>${escapeHtml(b.title)}</strong>
          <div style="font-size:11px;color:#94a3b8">${escapeHtml(b.bill_type)} • ${escapeHtml(b.frequency)}</div>
        </td>
        <td>${escapeHtml(b.due_date)}</td>
        <td style="font-weight:700">${fmtMoney(b.amount)}</td>
        <td><span class="badge-pill" style="${(!b.isPredicted && b.status !== "paid" && b.days_left <= 3) ? badgeStyle.urgent_3d : (badgeStyle[b.urgency] || "")}">${badgeText(b)}</span></td>
        <td>
          ${
            b.isPredicted
              ? `<span style="font-size:11.5px;color:#94a3b8">Auto-forecast</span>`
              : `${b.status !== "paid" ? `<button class="btn-edit-sm" onclick="markBillPaid(${b.id})">Mark Paid</button>` : ""}
                 <button class="btn-danger-sm" onclick="deleteBillReminder(${b.id})">Delete</button>`
          }
        </td>
      </tr>`
    )
    .join("");
}

window.markBillPaid = async function (id) {
  try {
    const res = await API.payBill(id);
    if (res.next_bill) {
      showToast(`Bill paid & next 30-day due scheduled for ${res.next_bill.due_date}!`);
    } else {
      showToast("Bill marked as paid & logged to expenses!");
    }
    await loadBillsPage();
    await refreshDashboard();
  } catch (err) {
    showToast(err.message, true);
  }
};

window.deleteBillReminder = async function (id) {
  try {
    await API.deleteBill(id);
    showToast("Bill reminder deleted");
    await loadBillsPage();
  } catch (err) {
    showToast(err.message, true);
  }
};

/* ---------------- SAVINGS PAGE ---------------- */
async function loadSavingsPage() {
  const data = await API.getSavings(AppState.month);
  const grid = document.getElementById("savingsSummaryGrid");
  if (grid) {
    grid.innerHTML = `
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Total Saved</span><h2 class="stat-value">${fmtMoney(data.total_saved)}</h2><span class="stat-delta positive">${data.items.length} savings record(s)</span></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Saved in ${escapeHtml(AppState.month)}</span><h2 class="stat-value">${fmtMoney(data.month_saved)}</h2><span class="stat-delta positive">Kept aside safely</span></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Top Savings Bucket</span><h2 class="stat-value" style="font-size:18px;">${escapeHtml(data.top_type)}</h2><span class="stat-delta positive">${data.top_type !== "None" ? fmtMoney(data.by_type[data.top_type]) : "Add your first entry"}</span></div></div>
    `;
  }

  const pillsEl = document.getElementById("savingsTypePills");
  if (pillsEl) {
    const entries = Object.entries(data.by_type || {});
    pillsEl.innerHTML = entries.length
      ? entries
          .map(
            ([k, v]) =>
              `<span class="badge-pill" style="background:rgba(139,92,246,0.2);color:#e9d5ff;border:1px solid rgba(168,85,247,0.35)">${escapeHtml(k)}: ${fmtMoney(v)}</span>`
          )
          .join("")
      : "";
  }

  const tbody = document.getElementById("savingsTableBody");
  if (!tbody) return;
  if (!data.items.length) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;color:#94a3b8;padding:24px;">No savings recorded yet. Use a preset on the left (e.g., Monthly ₹1,000 Savings or Mutual Funds SIP).</td></tr>`;
    return;
  }

  tbody.innerHTML = data.items
    .map((s) => {
      const goalHtml = s.target_amount
        ? `<div style="font-size:11px;color:#cbd5e1;margin-bottom:3px">${s.progress_pct}% of ${fmtMoney(s.target_amount)}</div>
           <div class="limit-bar-track" style="margin:0;height:6px"><div class="limit-bar-fill" style="width:${s.progress_pct}%"></div></div>`
        : `<span style="font-size:11.5px;color:#64748b">—</span>`;
      return `
        <tr>
          <td>${escapeHtml(s.savings_date)}</td>
          <td><strong>${escapeHtml(s.title)}</strong><div style="font-size:11px;color:#94a3b8">${escapeHtml(s.frequency)}</div></td>
          <td><span class="badge-pill" style="background:rgba(34,197,94,0.18);color:#86efac">${escapeHtml(s.savings_type)}</span></td>
          <td style="font-weight:700;color:#22c55e">${fmtMoney(s.amount)}</td>
          <td style="min-width:110px">${goalHtml}</td>
          <td><button class="btn-danger-sm" onclick="deleteSavingsEntry(${s.id})">Delete</button></td>
        </tr>
      `;
    })
    .join("");
}

window.deleteSavingsEntry = async function (id) {
  try {
    await API.deleteSavings(id);
    showToast("Savings entry deleted");
    await loadSavingsPage();
  } catch (err) {
    showToast(err.message, true);
  }
};

/* ---------------- FAMILY MEMBERS PAGE ---------------- */
async function loadFamilyPage() {
  const data = await API.getFamilyMembers(AppState.month);
  AppState.familyMembers = data.members || [];

  const grid = document.getElementById("familySummaryGrid");
  if (grid) {
    const sorted = [...AppState.familyMembers].sort((a, b) => b.spent - a.spent);
    const top = sorted[0];
    grid.innerHTML = `
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Family Members</span><h2 class="stat-value">${data.total_members}</h2><span class="stat-delta positive">${API.getScope() === "family" ? "Combined Family Mode ON" : "Individual Mode ONLY"}</span></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Combined Spent (${escapeHtml(data.month)})</span><h2 class="stat-value">${fmtMoney(data.total_family_spent)}</h2><span class="stat-delta negative">Uncovered by members: ${fmtMoney(data.total_from_owner)}</span></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Owner Effective Total</span><h2 class="stat-value">${fmtMoney(data.owner_effective_total)}</h2><span class="stat-delta positive">Top: ${top ? escapeHtml(top.name) + " (" + top.share_pct + "%)" : "N/A"}</span></div></div>
    `;
  }

  const tbody = document.getElementById("familyMembersTableBody");
  if (!tbody) return;
  tbody.innerHTML = AppState.familyMembers
    .map(
      (m) => `
      <tr>
        <td>
          <span class="badge-pill" style="background:${m.avatar_color}28;color:${m.avatar_color};border:1px solid ${m.avatar_color}55">${escapeHtml(m.name)}</span>
        </td>
        <td>${escapeHtml(m.relation)}</td>
        <td style="font-weight:700">${fmtMoney(m.spent)}</td>
        <td style="color:#22c55e;font-weight:600">${m.is_owner ? "—" : fmtMoney(m.monthly_contribution)}</td>
        <td style="color:${m.from_owner > 0 ? "#fb7185" : "#94a3b8"};font-weight:700">${fmtMoney(m.from_owner)}</td>
        <td>${m.share_pct}%</td>
        <td>
          ${m.is_owner ? `<span style="font-size:11px;color:#94a3b8">Owner</span>` : `<button class="btn-danger-sm" onclick="removeFamilyMember(${m.id})">Remove</button>`}
        </td>
      </tr>`
    )
    .join("");
}

window.removeFamilyMember = async function (id) {
  try {
    await API.deleteFamilyMember(id);
    showToast("Family member removed");
    await loadCategoriesDropdowns();
    await loadFamilyPage();
  } catch (err) {
    showToast(err.message, true);
  }
};

/* ---------------- REPORTS PAGE ---------------- */
async function loadReportsPage() {
  const report = await API.getReports(AppState.month);
  const s = report.summary;
  const grid = document.getElementById("reportsSummaryGrid");
  if (grid) {
    grid.innerHTML = `
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Total Balance</span><h2 class="stat-value">${fmtMoney(s.total_balance)}</h2></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Monthly Income</span><h2 class="stat-value">${fmtMoney(s.income)}</h2></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Monthly Expenses</span><h2 class="stat-value">${fmtMoney(s.expenses)}</h2></div></div>
      <div class="glass-card stat-card"><div class="stat-info"><span class="stat-label">Budget Utilization</span><h2 class="stat-value">${s.budget_utilization_pct}%</h2></div></div>
    `;
  }

  const tbody = document.getElementById("reportTransactionsBody");
  if (tbody) {
    tbody.innerHTML = report.expenses.length
      ? report.expenses
          .map((e) => `<tr><td>${escapeHtml(e.date)}</td><td>${escapeHtml(e.title)}</td><td>${escapeHtml(e.category)}</td><td>${fmtMoney(e.amount)}</td></tr>`)
          .join("")
      : `<tr><td colspan="4" style="text-align:center;color:#94a3b8;padding:20px">No expenses for ${AppState.month}</td></tr>`;
  }
}

/* ---------------- UPLOAD EXPENSES ---------------- */
async function handleFileSelect(file) {
  if (!file) return;
  document.getElementById("selectedFileName").textContent = file.name;
  const fd = new FormData();
  fd.append("file", file);

  const banner = document.getElementById("uploadStatusBanner");
  try {
    const res = await API.previewUpload(fd);
    AppState.pendingUploadRows = res.valid_rows || [];

    banner.className = "status-banner success";
    banner.textContent = `Parsed ${res.total_rows} rows: ${res.valid_count} valid, ${res.invalid_count} invalid.`;
    banner.classList.remove("hidden");

    const allRows = [...(res.valid_rows || []), ...(res.invalid_rows || [])].sort((a, b) => a.row - b.row);
    const tbody = document.querySelector("#uploadPreviewTable tbody");
    tbody.innerHTML = allRows
      .map(
        (r) => `
        <tr>
          <td>${r.row}</td>
          <td>${escapeHtml(r.date)}</td>
          <td>${escapeHtml(r.title)}</td>
          <td>${escapeHtml(r.category)}</td>
          <td>${escapeHtml(r.amount)}</td>
          <td style="color:${r.valid ? "#22c55e" : "#fb7185"}">${r.valid ? "Valid" : escapeHtml(r.errors.join(", "))}</td>
        </tr>`
      )
      .join("");
    document.getElementById("uploadPreviewSummary").textContent = `Ready to import ${res.valid_count} valid expenses.`;
    document.getElementById("uploadPreviewWrap").classList.remove("hidden");
    const upBadge = document.getElementById("uploadAdvisorBadge");
    if (upBadge) upBadge.textContent = `Analyzing ${res.valid_count} read rows`;
  } catch (err) {
    banner.className = "status-banner error";
    banner.textContent = err.message;
    banner.classList.remove("hidden");
    document.getElementById("uploadPreviewWrap").classList.add("hidden");
  }
}

/* ---------------- VOICE ASSISTANT (STT + TTS) ---------------- */
const VoiceAssistant = {
  speak(rawText) {
    const toggle = document.getElementById("voiceReplyToggle");
    if (toggle && !toggle.checked) return;
    if (!("speechSynthesis" in window)) return;

    window.speechSynthesis.cancel();
    const clean = String(rawText || "")
      .replace(/\*\*/g, "")
      .replace(/[#_`]/g, "")
      .replace(/₹\s?([\d,]+(?:\.\d+)?)/g, "$1 rupees")
      .replace(/\$/g, "dollars ")
      .replace(/\n+/g, ". ");

    const utter = new SpeechSynthesisUtterance(clean);
    utter.lang = "en-IN";
    utter.rate = 1.0;
    utter.pitch = 1.0;
    window.speechSynthesis.speak(utter);
  },

  startListening(inputEl, btnEl, onResult) {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      showToast("Voice input is supported in Chrome or Edge browsers.", true);
      return;
    }
    const rec = new SpeechRec();
    rec.lang = "en-IN";
    rec.interimResults = false;
    rec.maxAlternatives = 1;

    btnEl?.classList.add("listening");
    showToast("Listening... Speak your question now");

    rec.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      if (inputEl) inputEl.value = transcript;
      if (onResult) onResult(transcript);
    };
    rec.onerror = (event) => {
      showToast(`Voice error: ${event.error}`, true);
    };
    rec.onend = () => {
      btnEl?.classList.remove("listening");
    };
    rec.start();
  },
};

/* ---------------- UPLOAD FILE AI ADVISOR ---------------- */
async function sendUploadAdvisorQuestion(q) {
  if (!q.trim()) return;
  const box = document.getElementById("uploadAdvisorMessages");
  if (!box) return;
  box.innerHTML += `<div class="advisor-msg user"><div class="msg-avatar">You</div><div class="msg-bubble">${escapeHtml(q)}</div></div>`;
  box.scrollTop = box.scrollHeight;

  try {
    const rows = AppState.pendingUploadRows && AppState.pendingUploadRows.length ? AppState.pendingUploadRows : null;
    const res = await API.askAiAdvisor(AppState.month, q, rows);
    const formatted = escapeHtml(res.answer).replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
    box.innerHTML += `<div class="advisor-msg bot"><div class="msg-avatar">✦</div><div class="msg-bubble">${formatted}</div></div>`;
    box.scrollTop = box.scrollHeight;
    VoiceAssistant.speak(res.answer);
  } catch (err) {
    showToast(err.message, true);
  }
}

/* ---------------- AI ADVISOR ---------------- */
async function sendAdvisorQuestion(q) {
  if (!q.trim()) return;
  const box = document.getElementById("advisorMessages");
  box.innerHTML += `<div class="advisor-msg user"><div class="msg-avatar">You</div><div class="msg-bubble">${escapeHtml(q)}</div></div>`;
  box.scrollTop = box.scrollHeight;

  try {
    const res = await API.askAiAdvisor(AppState.month, q);
    const formatted = escapeHtml(res.answer).replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
    box.innerHTML += `<div class="advisor-msg bot"><div class="msg-avatar">✦</div><div class="msg-bubble">${formatted}</div></div>`;
    box.scrollTop = box.scrollHeight;
    VoiceAssistant.speak(res.answer);
  } catch (err) {
    showToast(err.message, true);
  }
}

/* ---------------- INIT ---------------- */
document.addEventListener("DOMContentLoaded", async () => {
  // Navigation
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchPage(btn.dataset.page));
  });
  document.getElementById("menuToggle")?.addEventListener("click", () => {
    document.getElementById("sidebar")?.classList.toggle("open");
    document.getElementById("sidebarBackdrop")?.classList.toggle("open");
  });
  document.getElementById("sidebarBackdrop")?.addEventListener("click", () => {
    document.getElementById("sidebar")?.classList.remove("open");
    document.getElementById("sidebarBackdrop")?.classList.remove("open");
  });

  // Topbar controls
  const mpEl = document.getElementById("globalMonthPicker");
  if (mpEl) mpEl.value = AppState.month;
  const dpEl = document.getElementById("globalDatePicker");
  if (dpEl) dpEl.value = todayISO();
  const curSelect = document.getElementById("currencySelector");
  if (curSelect) {
    curSelect.value = Currency.current;
    curSelect.addEventListener("change", (e) => {
      Currency.set(e.target.value);
      refreshDashboard();
      if (document.getElementById("page-transactions")?.classList.contains("active")) loadAllTransactions();
      if (document.getElementById("page-categories")?.classList.contains("active")) loadCategoryAnalysisPage();
      if (document.getElementById("page-budgets")?.classList.contains("active")) loadBudgetPlannerPage();
      if (document.getElementById("page-bills")?.classList.contains("active")) loadBillsPage();
      if (document.getElementById("page-savings")?.classList.contains("active")) loadSavingsPage();
      if (document.getElementById("page-reports")?.classList.contains("active")) loadReportsPage();
      showToast(`Display currency switched to ${Currency.get().code} (${Currency.get().symbol.trim()})`);
    });
  }

  document.getElementById("globalMonthPicker")?.addEventListener("change", (e) => {
    AppState.month = e.target.value || "2026-12";
    AppState.selectedDate = "";
    const dp = document.getElementById("globalDatePicker");
    if (dp) dp.value = "";
    document.getElementById("budgetMonthInput").value = AppState.month;
    refreshDashboard();
    if (document.getElementById("page-transactions")?.classList.contains("active")) loadAllTransactions();
    if (document.getElementById("page-categories")?.classList.contains("active")) loadCategoryAnalysisPage();
    if (document.getElementById("page-budgets")?.classList.contains("active")) loadBudgetPlannerPage();
    if (document.getElementById("page-bills")?.classList.contains("active")) loadBillsPage();
    if (document.getElementById("page-savings")?.classList.contains("active")) loadSavingsPage();
    if (document.getElementById("page-family")?.classList.contains("active")) loadFamilyPage();
    if (document.getElementById("page-reports")?.classList.contains("active")) loadReportsPage();
  });

  document.getElementById("globalDatePicker")?.addEventListener("change", async (e) => {
    const dt = e.target.value;
    AppState.selectedDate = dt;
    if (dt) {
      AppState.month = dt.slice(0, 7);
      document.getElementById("globalMonthPicker").value = AppState.month;
      CalendarWidget.selectedDate = dt;
      const items = await API.getTransactions({ date: dt });
      CalendarWidget.showDateTransactions(dt, items);
      const txDateEl = document.getElementById("txDateFilter");
      if (txDateEl) txDateEl.value = dt;
    } else {
      document.getElementById("calendarDateDrawer")?.classList.add("hidden");
      const txDateEl = document.getElementById("txDateFilter");
      if (txDateEl) txDateEl.value = "";
    }
    await refreshDashboard();
    if (document.getElementById("page-transactions")?.classList.contains("active")) await loadAllTransactions();
  });

  document.getElementById("globalSearch")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      document.getElementById("txSearchInput").value = e.target.value;
      switchPage("transactions");
    }
  });

  document.getElementById("viewAllTxBtn")?.addEventListener("click", () => switchPage("transactions"));
  document.getElementById("optimizeBudgetBtn")?.addEventListener("click", () => {
    switchPage("advisor");
    sendAdvisorQuestion("How can I reduce my expenses?");
  });

  // Dashboard filters
  document.getElementById("sankeyPeriodSelect")?.addEventListener("change", (e) => {
    AppState.sankeyPeriod = e.target.value;
    refreshDashboard();
  });
  document.getElementById("sankeyViewAll")?.addEventListener("click", () => {
    AppState.sankeyPeriod = "all";
    document.getElementById("sankeyPeriodSelect").value = "all";
    refreshDashboard();
  });
  document.getElementById("sankeyBudgetBtn")?.addEventListener("click", () => switchPage("budgets"));
  document.getElementById("sankeyFilterBtn")?.addEventListener("click", () => switchPage("categories"));

  document.getElementById("trendPeriodSelect")?.addEventListener("change", (e) => {
    AppState.trendPeriod = e.target.value;
    refreshDashboard();
  });
  document.getElementById("catWidgetPeriod")?.addEventListener("change", (e) => {
    AppState.catPeriod = e.target.value;
    refreshDashboard();
  });

  // Calendar
  CalendarWidget.init(
    (nextMonth) => {
      AppState.month = nextMonth;
      document.getElementById("globalMonthPicker").value = nextMonth;
      refreshDashboard();
    },
    async (dateStr) => {
      const items = await API.getTransactions({ date: dateStr });
      CalendarWidget.showDateTransactions(dateStr, items);
    }
  );

  // Modals
  document.getElementById("openQuickAddBtn")?.addEventListener("click", openAddTxModal);
  document.getElementById("txPageAddBtn")?.addEventListener("click", openAddTxModal);
  document.getElementById("closeTxModal")?.addEventListener("click", () => document.getElementById("txModal").classList.add("hidden"));
  document.getElementById("modalTxType")?.addEventListener("change", (e) => {
    const isInc = e.target.value === "income";
    document.getElementById("modalTxCategoryGroup").classList.toggle("hidden", isInc);
    document.getElementById("modalTxMemberGroup").classList.toggle("hidden", isInc);
  });

  document.getElementById("modalTxForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("modalTxId").value;
    const type = document.getElementById("modalTxType").value;
    const payload = {
      title: document.getElementById("modalTxTitle").value,
      source: document.getElementById("modalTxTitle").value,
      amount: parseFloat(document.getElementById("modalTxAmount").value),
      date: document.getElementById("modalTxDate").value,
      category_id: document.getElementById("modalTxCategory").value,
      member_name: document.getElementById("modalTxMember")?.value || "",
      notes: document.getElementById("modalTxNotes").value,
    };
    try {
      if (id) {
        if (type === "income") await API.updateIncome(id, payload);
        else await API.updateExpense(id, payload);
        showToast("Transaction updated");
      } else {
        if (type === "income") await API.createIncome(payload);
        else await API.createExpense(payload);
        showToast("Transaction saved");
      }
      document.getElementById("txModal").classList.add("hidden");
      await refreshDashboard();
      if (document.getElementById("page-transactions").classList.contains("active")) {
        await loadAllTransactions();
      }
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // User Settings & Multi-User Auth Modals
  document.getElementById("userProfileBtn")?.addEventListener("click", () => {
    if (AppState.user) {
      document.getElementById("userSettingsName").value = AppState.user.name;
      document.getElementById("userSettingsLimit").value = AppState.user.monthly_limit;
      const badge = document.getElementById("userAccountBadge");
      if (badge) badge.textContent = `User ID #${AppState.user.id} • ${AppState.user.email}`;
    }
    document.getElementById("userModal").classList.remove("hidden");
  });
  document.getElementById("closeUserModal")?.addEventListener("click", () => document.getElementById("userModal").classList.add("hidden"));

  const openAuthModal = (mode = "register") => {
    document.getElementById("userModal").classList.add("hidden");
    const isReg = mode === "register";
    document.getElementById("authTabRegister").classList.toggle("active", isReg);
    document.getElementById("authTabLogin").classList.toggle("active", !isReg);
    document.getElementById("registerAccountForm").classList.toggle("hidden", !isReg);
    document.getElementById("loginAccountForm").classList.toggle("hidden", isReg);
    document.getElementById("authModal").classList.remove("hidden");
  };

  document.getElementById("openFamilyFromUserBtn")?.addEventListener("click", () => {
    document.getElementById("userModal").classList.add("hidden");
    switchPage("family");
  });
  document.getElementById("openAuthModalBtn")?.addEventListener("click", () => openAuthModal("register"));
  document.getElementById("logoutBtn")?.addEventListener("click", () => {
    showToast(`Logged out of ${AppState.user?.name || "account"}`);
    openAuthModal("login");
  });
  document.getElementById("closeAuthModal")?.addEventListener("click", () => document.getElementById("authModal").classList.add("hidden"));
  document.getElementById("authTabRegister")?.addEventListener("click", () => openAuthModal("register"));
  document.getElementById("authTabLogin")?.addEventListener("click", () => openAuthModal("login"));

  async function switchActiveUser(userObj) {
    API.setActiveUserId(userObj.id);
    AppState.user = userObj;
    document.getElementById("currentUserName").textContent = userObj.name;
    document.getElementById("authModal").classList.add("hidden");
    await loadCategoriesDropdowns();
    await refreshDashboard();
    switchPage("dashboard");
  }

  document.getElementById("registerAccountForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const userObj = await API.registerUser({
        name: document.getElementById("regName").value,
        email: document.getElementById("regEmail").value,
        password: document.getElementById("regPassword").value,
        monthly_salary: parseFloat(document.getElementById("regSalary").value),
        monthly_limit: parseFloat(document.getElementById("regLimit").value),
        month: AppState.month,
      });
      e.target.reset();
      await switchActiveUser(userObj);
      showToast(`Welcome ${userObj.name}! Assigned User ID #${userObj.id}`);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("loginAccountForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const userObj = await API.loginUser({
        identifier: document.getElementById("loginIdentifier").value,
        password: document.getElementById("loginPassword").value,
      });
      e.target.reset();
      await switchActiveUser(userObj);
      showToast(`Signed in as ${userObj.name} (ID #${userObj.id})`);
    } catch (err) {
      showToast(err.message, true);
    }
  });
  document.getElementById("userSettingsForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      AppState.user = await API.updateUser({
        name: document.getElementById("userSettingsName").value,
        monthly_limit: parseFloat(document.getElementById("userSettingsLimit").value),
      });
      document.getElementById("currentUserName").textContent = AppState.user.name;
      document.getElementById("userModal").classList.add("hidden");
      showToast("Profile updated");
      refreshDashboard();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Upload AI Advisor form, mic & chips
  document.getElementById("uploadAdvisorMicBtn")?.addEventListener("click", () => {
    const inp = document.getElementById("uploadAdvisorInput");
    const btn = document.getElementById("uploadAdvisorMicBtn");
    VoiceAssistant.startListening(inp, btn, (q) => {
      inp.value = "";
      sendUploadAdvisorQuestion(q);
    });
  });
  document.getElementById("uploadAdvisorForm")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const inp = document.getElementById("uploadAdvisorInput");
    const q = inp.value;
    inp.value = "";
    sendUploadAdvisorQuestion(q);
  });
  document.querySelectorAll(".upload-advisor-chip").forEach((chip) => {
    chip.addEventListener("click", () => sendUploadAdvisorQuestion(chip.dataset.q));
  });

  // File Upload handlers
  const dropZone = document.getElementById("dropZone");
  const fileInput = document.getElementById("uploadFileInput");
  document.getElementById("browseFileBtn")?.addEventListener("click", () => fileInput.click());
  fileInput?.addEventListener("change", (e) => handleFileSelect(e.target.files[0]));
  dropZone?.addEventListener("dragover", (e) => { e.preventDefault(); dropZone.classList.add("dragover"); });
  dropZone?.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));
  dropZone?.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
    handleFileSelect(e.dataTransfer.files[0]);
  });

  document.getElementById("confirmImportBtn")?.addEventListener("click", async () => {
    try {
      const res = await API.confirmUpload(AppState.pendingUploadRows);
      const dupNote = res.skipped_duplicates ? ` (${res.skipped_duplicates} duplicate(s) skipped)` : "";
      showToast(`Imported ${res.inserted_count} expenses!${dupNote}`);
      document.getElementById("uploadPreviewWrap").classList.add("hidden");
      await loadCategoriesDropdowns();
      await refreshDashboard();
    } catch (err) {
      showToast(err.message, true);
    }
  });
  document.getElementById("clearUploadBtn")?.addEventListener("click", () => {
    AppState.pendingUploadRows = [];
    document.getElementById("uploadPreviewWrap").classList.add("hidden");
    document.getElementById("uploadStatusBanner").classList.add("hidden");
    document.getElementById("selectedFileName").textContent = "No file selected";
    const upBadge = document.getElementById("uploadAdvisorBadge");
    if (upBadge) upBadge.textContent = "No file read yet";
  });

  // Transactions filters
  ["txSearchInput", "txTypeFilter", "txCategoryFilter", "txDateFilter"].forEach((id) => {
    document.getElementById(id)?.addEventListener("input", loadAllTransactions);
    document.getElementById(id)?.addEventListener("change", loadAllTransactions);
  });
  document.getElementById("txResetFilters")?.addEventListener("click", () => {
    document.getElementById("txSearchInput").value = "";
    document.getElementById("txTypeFilter").value = "all";
    document.getElementById("txCategoryFilter").value = "";
    document.getElementById("txDateFilter").value = "";
    loadAllTransactions();
  });

  // Create Category
  document.getElementById("createCategoryForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await API.createCategory({
        name: document.getElementById("newCatName").value,
        color: document.getElementById("newCatColor").value,
        icon: document.getElementById("newCatIcon").value,
      });
      e.target.reset();
      showToast("Category created");
      await loadCategoriesDropdowns();
      await loadCategoryAnalysisPage();
      await refreshDashboard();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Future Month Budget Planner presets & form
  document.getElementById("planMonthInput")?.addEventListener("change", loadBudgetPlannerPage);
  document.querySelectorAll(".plan-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("planTitle").value = btn.dataset.title;
      document.getElementById("planCategory").value = btn.dataset.cat;
    });
  });
  document.getElementById("plannedExpenseForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await API.createPlannedExpense({
        month: document.getElementById("planMonthInput").value || "2027-01",
        title: document.getElementById("planTitle").value,
        category_name: document.getElementById("planCategory").value,
        amount: parseFloat(document.getElementById("planAmount").value),
        notes: document.getElementById("planNotes").value,
      });
      e.target.reset();
      showToast("Added to future month plan (isolated from current expenses)");
      await loadBudgetPlannerPage();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Budget Form
  document.getElementById("budgetForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await API.saveBudget({
        category_id: document.getElementById("budgetCategorySelect").value,
        month: document.getElementById("budgetMonthInput").value,
        amount: parseFloat(document.getElementById("budgetAmountInput").value),
      });
      showToast("Budget saved");
      await loadBudgetPlannerPage();
      await refreshDashboard();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // AI Advisor Form, Mic & Prompt Chips
  document.getElementById("advisorMicBtn")?.addEventListener("click", () => {
    const inp = document.getElementById("advisorQuestionInput");
    const btn = document.getElementById("advisorMicBtn");
    VoiceAssistant.startListening(inp, btn, (q) => {
      inp.value = "";
      sendAdvisorQuestion(q);
    });
  });
  document.getElementById("voiceReplyToggle")?.addEventListener("change", (e) => {
    if (!e.target.checked && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  });
  document.getElementById("advisorForm")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const inp = document.getElementById("advisorQuestionInput");
    const q = inp.value;
    inp.value = "";
    sendAdvisorQuestion(q);
  });
  document.querySelectorAll(".prompt-chip").forEach((chip) => {
    chip.addEventListener("click", () => sendAdvisorQuestion(chip.dataset.q));
  });

  // Bill Reminder presets, tabs & form
  document.getElementById("billsTabUpcoming")?.addEventListener("click", () => {
    billsViewMode = "upcoming";
    document.getElementById("billsTabUpcoming").classList.add("active");
    document.getElementById("billsTabAll").classList.remove("active");
    loadBillsPage();
  });
  document.getElementById("billsTabAll")?.addEventListener("click", () => {
    billsViewMode = "all";
    document.getElementById("billsTabAll").classList.add("active");
    document.getElementById("billsTabUpcoming").classList.remove("active");
    loadBillsPage();
  });
  document.getElementById("billDueDate").value = todayISO();
  document.querySelectorAll(".bill-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("billTitle").value = btn.dataset.title;
      document.getElementById("billType").value = btn.dataset.type;
    });
  });
  document.getElementById("billReminderForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await API.createBill({
        title: document.getElementById("billTitle").value,
        bill_type: document.getElementById("billType").value,
        amount: parseFloat(document.getElementById("billAmount").value),
        due_date: document.getElementById("billDueDate").value,
        frequency: document.getElementById("billFrequency").value,
        notes: document.getElementById("billNotes").value,
      });
      e.target.reset();
      document.getElementById("billDueDate").value = todayISO();
      showToast("Bill reminder saved");
      await loadBillsPage();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Savings presets & form
  document.getElementById("savDate").value = todayISO();
  document.querySelectorAll(".savings-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("savTitle").value = btn.dataset.title;
      document.getElementById("savType").value = btn.dataset.type;
      document.getElementById("savAmount").value = btn.dataset.amount;
    });
  });
  document.getElementById("savingsForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await API.createSavings({
        title: document.getElementById("savTitle").value,
        savings_type: document.getElementById("savType").value,
        amount: parseFloat(document.getElementById("savAmount").value),
        target_amount: document.getElementById("savTarget").value || null,
        date: document.getElementById("savDate").value,
        frequency: document.getElementById("savFrequency").value,
        notes: document.getElementById("savNotes").value,
      });
      e.target.reset();
      document.getElementById("savDate").value = todayISO();
      showToast("Saved to your Savings Vault!");
      await loadSavingsPage();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Family Scope Toggle (Family + Individual vs Individual Only)
  const scopeToggle = document.getElementById("familyScopeToggle");
  const scopeLabel = document.getElementById("familyScopeLabel");
  if (scopeToggle) {
    const isFamily = API.getScope() === "family";
    scopeToggle.checked = isFamily;
    if (scopeLabel) scopeLabel.textContent = isFamily ? "Mode: Family + Individual" : "Mode: Individual Only";
    scopeToggle.addEventListener("change", async (e) => {
      const nextScope = e.target.checked ? "family" : "individual";
      API.setScope(nextScope);
      if (scopeLabel) scopeLabel.textContent = e.target.checked ? "Mode: Family + Individual" : "Mode: Individual Only";
      showToast(e.target.checked ? "Showing Combined Family + Individual expenses" : "Showing Individual expenses only");
      await loadFamilyPage();
      await refreshDashboard();
    });
  }

  // Family Member presets & form
  document.querySelectorAll(".family-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("famRelation").value = btn.dataset.relation;
    });
  });
  document.getElementById("familyMemberForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await API.addFamilyMember({
        name: document.getElementById("famName").value,
        relation: document.getElementById("famRelation").value,
        avatar_color: document.getElementById("famColor").value,
        initial_spent: parseFloat(document.getElementById("famSpent").value || "0"),
        monthly_contribution: parseFloat(document.getElementById("famContrib").value || "0"),
        month: AppState.month,
      });
      e.target.reset();
      showToast("Family member added & share calculated!");
      await loadCategoriesDropdowns();
      await loadFamilyPage();
      await refreshDashboard();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Reports Export
  document.getElementById("exportCsvBtn")?.addEventListener("click", () => {
    window.location.href = `/api/reports/export/csv?month=${encodeURIComponent(AppState.month)}&user_id=${encodeURIComponent(API.getActiveUserId())}`;
  });
  document.getElementById("exportPdfBtn")?.addEventListener("click", () => {
    window.location.href = `/api/reports/export/pdf?month=${encodeURIComponent(AppState.month)}&user_id=${encodeURIComponent(API.getActiveUserId())}`;
  });

  // Initial Load
  AppState.user = await API.getCurrentUser();
  document.getElementById("currentUserName").textContent = AppState.user.name;
  await loadCategoriesDropdowns();
  await refreshDashboard();
});
