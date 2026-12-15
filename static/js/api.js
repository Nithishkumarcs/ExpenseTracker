const Currency = {
  options: {
    INR: { code: "INR", symbol: "₹", locale: "en-IN", rate: 1 },
    USD: { code: "USD", symbol: "$", locale: "en-US", rate: 1 / 84.5 },
    EUR: { code: "EUR", symbol: "€", locale: "en-IE", rate: 1 / 91.5 },
    GBP: { code: "GBP", symbol: "£", locale: "en-GB", rate: 1 / 107.0 },
    AED: { code: "AED", symbol: "AED ", locale: "en-AE", rate: 1 / 23.0 },
    SGD: { code: "SGD", symbol: "S$", locale: "en-SG", rate: 1 / 63.0 },
  },
  current: localStorage.getItem("et_currency") || "INR",

  get() {
    return this.options[this.current] || this.options.INR;
  },
  set(code) {
    if (this.options[code]) {
      this.current = code;
      localStorage.setItem("et_currency", code);
    }
  },
  convert(inrVal) {
    return Number(inrVal || 0) * this.get().rate;
  },
  format(inrVal) {
    const c = this.get();
    const v = this.convert(inrVal);
    return `${c.symbol}${v.toLocaleString(c.locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  },
  formatShort(inrVal) {
    const c = this.get();
    const v = this.convert(inrVal);
    return `${c.symbol}${v.toLocaleString(c.locale, { maximumFractionDigits: 0 })}`;
  },
};

const API = {
  getActiveUserId() {
    return localStorage.getItem("et_user_id") || "1";
  },
  setActiveUserId(id) {
    localStorage.setItem("et_user_id", String(id));
  },

  async request(url, options = {}) {
    const headers = {
      ...(options.headers || {}),
      "X-User-Id": this.getActiveUserId(),
    };
    const res = await fetch(url, { ...options, headers });
    const contentType = res.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await res.json() : await res.text();
    if (!res.ok) {
      throw new Error((data && data.error) || `Request failed (${res.status})`);
    }
    return data;
  },

  getCurrentUser() {
    return this.request("/api/users/current");
  },
  getUsers() {
    return this.request("/api/users");
  },
  registerUser(payload) {
    return this.request("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  loginUser(payload) {
    return this.request("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  updateUser(payload) {
    return this.request("/api/users/current", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  getScope() {
    return localStorage.getItem("et_scope") || "family";
  },
  setScope(scope) {
    localStorage.setItem("et_scope", scope === "individual" ? "individual" : "family");
  },

  getSummary(month) {
    return this.request(`/api/dashboard/summary?month=${encodeURIComponent(month)}&scope=${this.getScope()}`);
  },
  getSankey(month, period = "month") {
    return this.request(`/api/dashboard/sankey?month=${encodeURIComponent(month)}&period=${encodeURIComponent(period)}&scope=${this.getScope()}`);
  },
  getTrend(month, period = "week") {
    return this.request(`/api/dashboard/trend?month=${encodeURIComponent(month)}&period=${encodeURIComponent(period)}&scope=${this.getScope()}`);
  },
  getCategoryAnalysis(month, period = "month") {
    return this.request(`/api/dashboard/categories?month=${encodeURIComponent(month)}&period=${encodeURIComponent(period)}&scope=${this.getScope()}`);
  },
  getStatistics(month) {
    return this.request(`/api/dashboard/statistics?month=${encodeURIComponent(month)}&scope=${this.getScope()}`);
  },
  getCalendar(month) {
    return this.request(`/api/dashboard/calendar?month=${encodeURIComponent(month)}&scope=${this.getScope()}`);
  },

  getTransactions(params = {}) {
    const merged = { scope: this.getScope(), ...params };
    const qs = new URLSearchParams(
      Object.entries(merged).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return this.request(`/api/transactions${qs ? "?" + qs : ""}`);
  },
  createExpense(payload) {
    return this.request("/api/expenses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  updateExpense(id, payload) {
    return this.request(`/api/expenses/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  deleteExpense(id) {
    return this.request(`/api/expenses/${id}`, { method: "DELETE" });
  },

  createIncome(payload) {
    return this.request("/api/income", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  updateIncome(id, payload) {
    return this.request(`/api/income/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  deleteIncome(id) {
    return this.request(`/api/income/${id}`, { method: "DELETE" });
  },

  getCategories() {
    return this.request("/api/categories");
  },
  createCategory(payload) {
    return this.request("/api/categories", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  getBudgets(month) {
    return this.request(`/api/budgets?month=${encodeURIComponent(month)}`);
  },
  saveBudget(payload) {
    return this.request("/api/budgets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  previewUpload(formData) {
    return this.request("/api/upload/preview", { method: "POST", body: formData });
  },
  confirmUpload(rows) {
    return this.request("/api/upload/confirm", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ rows }),
    });
  },

  getAiInsights(month) {
    return this.request(`/api/ai/insights?month=${encodeURIComponent(month)}`);
  },
  askAiAdvisor(month, question, preview_rows = null) {
    return this.request("/api/ai/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ month, question, preview_rows }),
    });
  },

  getReports(month) {
    return this.request(`/api/reports?month=${encodeURIComponent(month)}`);
  },

  getBills() {
    return this.request("/api/bills");
  },
  createBill(payload) {
    return this.request("/api/bills", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  payBill(id) {
    return this.request(`/api/bills/${id}/pay`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ log_expense: true }),
    });
  },
  deleteBill(id) {
    return this.request(`/api/bills/${id}`, { method: "DELETE" });
  },
  getPredictiveAlerts(month) {
    return this.request(`/api/predictive-alerts?month=${encodeURIComponent(month)}`);
  },

  getSavings(month) {
    return this.request(`/api/savings?month=${encodeURIComponent(month)}`);
  },
  createSavings(payload) {
    return this.request("/api/savings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  deleteSavings(id) {
    return this.request(`/api/savings/${id}`, { method: "DELETE" });
  },

  getPlannedExpenses(month) {
    return this.request(`/api/planned-expenses?month=${encodeURIComponent(month)}`);
  },
  createPlannedExpense(payload) {
    return this.request("/api/planned-expenses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  deletePlannedExpense(id) {
    return this.request(`/api/planned-expenses/${id}`, { method: "DELETE" });
  },

  getFamilyMembers(month) {
    return this.request(`/api/family-members?month=${encodeURIComponent(month)}`);
  },
  addFamilyMember(payload) {
    return this.request("/api/family-members", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  deleteFamilyMember(id) {
    return this.request(`/api/family-members/${id}`, { method: "DELETE" });
  },
};
