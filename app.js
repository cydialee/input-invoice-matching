const emptyReport = {
  summary: {
    invoice_count: 0,
    ledger_line_count: 0,
    matched_count: 0,
    review_count: 0,
    auto_match_rate: 0,
    rework_rate: 0,
    status_counts: {},
    combo_group_count: 0,
    split_group_count: 0,
    unmatched_count: 0
  },
  matches: [],
  period: "",
  download_url: ""
};

const initialReport = window.SAMPLE_REPORT || emptyReport;
let currentReport = initialReport;
let selectedId = "";
let activeFilter = "all";
let activePreview = "details";

const statusClass = {
  精确匹配: "exact",
  税额唯一匹配: "exact",
  摘要号码匹配: "exact",
  辅助映射匹配: "helper",
  同摘要批量匹配: "helper",
  同销方合并匹配: "helper",
  同凭证拆分匹配: "merge",
  候选凑数匹配: "review",
  候选拆分匹配: "review",
  凑数合并匹配: "amount",
  一票多分录匹配: "merge",
  未匹配: "unmatched",
  需复核: "review",
  辅助表命中: "helper",
  金额唯一匹配: "amount"
};

const currency = new Intl.NumberFormat("zh-CN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2
});

const percent = new Intl.NumberFormat("zh-CN", {
  style: "percent",
  minimumFractionDigits: 1,
  maximumFractionDigits: 1
});

const navButtons = document.querySelectorAll(".nav-item");
const views = document.querySelectorAll(".view");
const rowsBody = document.getElementById("matchRows");
const evalRowsBody = document.getElementById("evalRows");
const filterButtons = document.querySelectorAll("[data-filter]");
const certFile = document.getElementById("certFile");
const ledgerFile = document.getElementById("ledgerFile");
const uploadStatus = document.getElementById("uploadStatus");
const currentPeriod = document.getElementById("currentPeriod");
const exportPreview = document.getElementById("exportPreview");

function setView(viewId) {
  navButtons.forEach((button) => {
    button.classList.toggle("active", button.dataset.view === viewId);
  });
  views.forEach((view) => {
    view.classList.toggle("active", view.id === viewId);
  });
}

function normalizedMatches() {
  return [...(currentReport.matches || [])].sort((a, b) => {
    const orderA = Number(a.invoice_order || 0);
    const orderB = Number(b.invoice_order || 0);
    if (orderA || orderB) return orderA - orderB;
    return 0;
  });
}

function getStatusClass(status) {
  return statusClass[status] || "review";
}

function filteredMatches() {
  const rows = normalizedMatches();
  if (activeFilter === "review") {
    return rows.filter((row) => row.review_required || row.status !== "精确匹配");
  }
  if (activeFilter === "unmatched") {
    return rows.filter((row) => row.review_required || row.status === "未匹配");
  }
  return rows;
}

function setStatus(message, type = "") {
  uploadStatus.textContent = message;
  uploadStatus.className = `upload-status ${type}`.trim();
}

function renderMetrics() {
  const summary = currentReport.summary || {};
  const rows = normalizedMatches();
  const totalTax = rows.reduce((sum, row) => sum + Number(row.tax || 0), 0);
  const matched = summary.matched_count ?? rows.filter((row) => row.status !== "未匹配").length;
  const review = summary.review_count ?? rows.filter((row) => row.review_required || row.status === "未匹配").length;
  const unmatched = summary.unmatched_count ?? rows.filter((row) => row.status === "未匹配").length;
  const scoreRows = rows.filter((row) => Number(row.confidence || 0) > 0);
  const avgScore = scoreRows.length
    ? Math.round(scoreRows.reduce((sum, row) => sum + Number(row.confidence || 0), 0) / scoreRows.length)
    : 0;

  document.getElementById("invoiceCount").textContent = summary.invoice_count ?? rows.length;
  document.querySelector("#invoiceCount + .metric-note").textContent = `税额合计 ${currency.format(totalTax)}`;
  document.getElementById("matchedCount").textContent = matched;
  document.querySelector("#matchedCount + .metric-note").textContent = `平均置信度 ${avgScore}%`;
  document.getElementById("reviewCount").textContent = review;
  document.getElementById("unmatchedCount").textContent = unmatched;
}

function renderPeriod() {
  const period = currentReport.period || currentReport.summary?.period || "";
  currentPeriod.textContent = period || "待识别";
}

function renderRows() {
  const rows = filteredMatches();
  rowsBody.innerHTML = rows
    .map((row) => {
      const selected = row.invoice_uid === selectedId ? "selected" : "";
      return `
        <tr class="${selected}" data-id="${row.invoice_uid}">
          <td><span class="table-pill ${getStatusClass(row.status)}">${row.status}</span></td>
          <td>${row.invoice_no || "-"}</td>
          <td>${row.vendor || "-"}</td>
          <td class="num">${currency.format(Number(row.tax || 0))}</td>
          <td>${row.voucher || "-"}</td>
          <td>${row.method || "-"}</td>
          <td class="num">${row.confidence ? `${row.confidence}%` : "-"}</td>
        </tr>
      `;
    })
    .join("");
}

function renderDetail() {
  const rows = normalizedMatches();
  const item = rows.find((row) => row.invoice_uid === selectedId) || rows[0];
  if (!item) {
    document.getElementById("detailInvoice").textContent = "暂无数据";
    document.getElementById("detailStatus").textContent = "待上传";
    document.getElementById("detailStatus").className = "status-pill";
    document.getElementById("detailVendor").textContent = "-";
    document.getElementById("detailTotal").textContent = "-";
    document.getElementById("detailVoucher").textContent = "-";
    document.getElementById("detailSubject").textContent = "-";
    document.getElementById("detailProject").textContent = "-";
    document.getElementById("detailScore").textContent = "0%";
    document.getElementById("detailBar").style.width = "0%";
    document.getElementById("detailReasons").innerHTML = "";
    return;
  }
  selectedId = item.invoice_uid;
  document.getElementById("detailInvoice").textContent = item.invoice_no || item.invoice_uid;
  document.getElementById("detailStatus").textContent = item.status;
  document.getElementById("detailStatus").className = `status-pill ${getStatusClass(item.status)}`;
  document.getElementById("detailVendor").textContent = item.vendor || "-";
  document.getElementById("detailTotal").textContent = currency.format(Number(item.tax || 0));
  document.getElementById("detailVoucher").textContent = item.voucher || "-";
  document.getElementById("detailSubject").textContent = item.method || "-";
  document.getElementById("detailProject").textContent = item.ledger_source || "-";
  document.getElementById("detailScore").textContent = item.confidence ? `${item.confidence}%` : "0%";
  document.getElementById("detailBar").style.width = `${Number(item.confidence || 0)}%`;
  document.getElementById("detailReasons").innerHTML = [item.reason, item.ledger_summary ? `账务摘要：${item.ledger_summary}` : ""]
    .filter(Boolean)
    .map((reason) => `<li>${reason}</li>`)
    .join("");
}

function renderEvaluation() {
  const summary = currentReport.summary || {};
  const statusCounts = summary.status_counts || {};
  document.getElementById("evalInvoiceCount").textContent = summary.invoice_count ?? 0;
  document.getElementById("evalAutoRate").textContent = percent.format(summary.auto_match_rate || 0);
  document.getElementById("evalReworkRate").textContent = percent.format(summary.rework_rate || 0);
  document.getElementById("evalExactCount").textContent = summary.combo_group_count ?? 0;

  const distribution = Object.entries(statusCounts);
  document.getElementById("statusBars").innerHTML = distribution.length
    ? distribution
        .map(([label, count]) => {
          const width = summary.invoice_count ? (count / summary.invoice_count) * 100 : 0;
          return `
            <div class="bar-row">
              <span>${label}</span>
              <div class="bar-track"><span class="bar-fill ${getStatusClass(label)}" style="width:${width}%"></span></div>
              <strong>${count}</strong>
            </div>
          `;
        })
        .join("")
    : "<p class=\"metric-note\">上传两份 Excel 后生成匹配分布。</p>";

  document.getElementById("qualityInsights").innerHTML = [
    `已匹配 ${summary.matched_count || 0} 张发票，自动可确定率 ${percent.format(summary.auto_match_rate || 0)}。`,
  `需人工复核 ${summary.review_count || 0} 张，其中候选匹配 ${summary.candidate_count || 0} 张，预计返工率 ${percent.format(summary.rework_rate || 0)}。`,
  `组合/拆分匹配组 ${summary.combo_group_count || 0} 个，其中一票多分录 ${summary.split_group_count || 0} 个。`,
  `重复税额发票 ${summary.duplicate_tax_invoice_count || 0} 张；重复或冲突税额不会直接进入自由凑数。`,
    "当前真实准确率仍需用户确认正确/错误后统计，自动可确定率不等于最终准确率。"
  ]
    .map((text) => `<li>${text}</li>`)
    .join("");

  const reviewRows = normalizedMatches()
    .filter((row) => row.review_required || row.status !== "精确匹配")
    .slice(0, 22);

  evalRowsBody.innerHTML = reviewRows
    .map((row) => `
      <tr>
        <td><span class="table-pill ${getStatusClass(row.status)}">${row.status}</span></td>
        <td>${row.invoice_no || "-"}</td>
        <td>${row.vendor || "-"}</td>
        <td class="num">${currency.format(Number(row.tax || 0))}</td>
        <td>${row.reason || "-"}</td>
        <td>${row.voucher || "-"}</td>
      </tr>
    `)
    .join("");
}

function tableHtml(headers, rows) {
  if (!rows.length) {
    return "<p class=\"empty-preview\">暂无可预览数据。</p>";
  }
  return `
    <div class="table-wrap compact">
      <table>
        <thead><tr>${headers.map((header) => `<th>${header}</th>`).join("")}</tr></thead>
        <tbody>${rows.join("")}</tbody>
      </table>
    </div>
  `;
}

function renderExportPreview(type = activePreview) {
  activePreview = type;
  const rows = normalizedMatches();
  const summary = currentReport.summary || {};

  if (type === "details") {
    const previewRows = rows.slice(0, 12).map((row) => `
      <tr>
        <td>${row.invoice_order || "-"}</td>
        <td>${row.invoice_source_sheet || "-"}</td>
        <td>${row.invoice_row || "-"}</td>
        <td>${row.status}</td>
        <td>${row.invoice_no || "-"}</td>
        <td>${row.vendor || "-"}</td>
        <td class="num">${currency.format(Number(row.tax || 0))}</td>
        <td>${row.voucher || "-"}</td>
        <td>${row.decision || (row.review_required ? "候选复核" : "自动确认")}</td>
      </tr>
    `);
    exportPreview.innerHTML = `<h3>匹配明细表预览</h3>${tableHtml(["认证序号", "来源Sheet", "清单行号", "状态", "发票号码", "销售方", "税额", "凭证号", "处理结论"], previewRows)}`;
    return;
  }

  if (type === "exceptions") {
    const previewRows = rows
      .filter((row) => row.review_required || row.status === "未匹配")
      .slice(0, 12)
      .map((row) => `
        <tr>
          <td>${row.status}</td>
          <td>${row.invoice_no || "-"}</td>
          <td>${row.vendor || "-"}</td>
          <td class="num">${currency.format(Number(row.tax || 0))}</td>
          <td>${row.reason || "-"}</td>
        </tr>
      `);
    exportPreview.innerHTML = `<h3>差异清单预览</h3>${tableHtml(["状态", "发票号码", "销售方", "税额", "原因"], previewRows)}`;
    return;
  }

  const statusRows = Object.entries(summary.status_counts || {}).map(([status, count]) => `
    <tr>
      <td>${status}</td>
      <td class="num">${count}</td>
      <td>${status.includes("候选") || status === "未匹配" ? "候选复核/人工处理" : "自动确认"}</td>
    </tr>
  `);
  exportPreview.innerHTML = `<h3>规则留痕预览</h3>${tableHtml(["匹配状态", "发票数", "处理策略"], statusRows)}`;
}

function renderAll() {
  const first = normalizedMatches()[0];
  if (first && !normalizedMatches().some((row) => row.invoice_uid === selectedId)) {
    selectedId = first.invoice_uid;
  }
  renderMetrics();
  renderRows();
  renderDetail();
  renderEvaluation();
  renderPeriod();
  renderExportPreview();
}

function selectInvoice(id) {
  selectedId = id;
  renderRows();
  renderDetail();
}

async function runUploadMatch() {
  if (!certFile.files[0] || !ledgerFile.files[0]) {
    setStatus("请先选择认证清单和进项税明细账两个文件。", "error");
    setView("upload");
    return;
  }
  const formData = new FormData();
  formData.append("certFile", certFile.files[0]);
  formData.append("ledgerFile", ledgerFile.files[0]);
  setStatus("正在解析 Excel 并运行匹配，请稍等。", "");
  try {
    const response = await fetch("/api/match", {
      method: "POST",
      body: formData
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.message || "匹配失败");
    }
    currentReport = payload;
    activeFilter = "all";
    selectedId = normalizedMatches()[0]?.invoice_uid || "";
    setStatus(`匹配完成：已匹配 ${payload.summary.matched_count} 张，需人工复核 ${payload.summary.review_count} 张。`, "success");
    filterButtons.forEach((button) => button.classList.toggle("active", button.dataset.filter === "all"));
    renderAll();
    setView("evaluation");
  } catch (error) {
    setStatus(`匹配失败：${error.message}`, "error");
  }
}

function clearData() {
  currentReport = {
    ...emptyReport,
    summary: { ...emptyReport.summary },
    matches: []
  };
  selectedId = "";
  activeFilter = "all";
  activePreview = "details";
  certFile.value = "";
  ledgerFile.value = "";
  document.getElementById("certFileName").textContent = "Excel / CSV";
  document.getElementById("ledgerFileName").textContent = "Excel / CSV";
  filterButtons.forEach((button) => button.classList.toggle("active", button.dataset.filter === "all"));
  setStatus("已清空当前数据，请重新上传认证清单和进项税明细账。");
  renderAll();
  setView("upload");
}

function exportExcel() {
  if (!currentReport.download_url) {
    setStatus("还没有可导出的匹配结果，请先上传并运行匹配。", "error");
    setView("upload");
    return;
  }
  window.location.href = currentReport.download_url;
}

navButtons.forEach((button) => {
  button.addEventListener("click", () => setView(button.dataset.view));
});

filterButtons.forEach((button) => {
  button.addEventListener("click", () => {
    activeFilter = button.dataset.filter;
    filterButtons.forEach((item) => item.classList.toggle("active", item === button));
    selectedId = filteredMatches()[0]?.invoice_uid || normalizedMatches()[0]?.invoice_uid || "";
    renderRows();
    renderDetail();
  });
});

rowsBody.addEventListener("click", (event) => {
  const row = event.target.closest("tr[data-id]");
  if (row) {
    selectInvoice(row.dataset.id);
  }
});

certFile.addEventListener("change", () => {
  document.getElementById("certFileName").textContent = certFile.files[0]?.name || "Excel / CSV";
});

ledgerFile.addEventListener("change", () => {
  document.getElementById("ledgerFileName").textContent = ledgerFile.files[0]?.name || "Excel / CSV";
});

document.getElementById("runMatch").addEventListener("click", runUploadMatch);
document.getElementById("loadDemo").addEventListener("click", () => setView("evaluation"));
document.getElementById("openReview").addEventListener("click", () => {
  activeFilter = "unmatched";
  filterButtons.forEach((item) => item.classList.toggle("active", item.dataset.filter === "unmatched"));
  selectedId = filteredMatches()[0]?.invoice_uid || normalizedMatches()[0]?.invoice_uid || "";
  renderRows();
  renderDetail();
  setView("matching");
});
document.getElementById("exportExcel").addEventListener("click", exportExcel);
document.getElementById("exportExcelBottom").addEventListener("click", exportExcel);
document.getElementById("clearData").addEventListener("click", clearData);
document.querySelectorAll("[data-preview]").forEach((button) => {
  button.addEventListener("click", () => renderExportPreview(button.dataset.preview));
});

renderAll();
