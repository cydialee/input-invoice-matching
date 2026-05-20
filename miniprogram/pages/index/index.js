const app = getApp();

const emptyReport = {
  summary: {
    invoice_count: 0,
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

const demoReport = {
  summary: {
    invoice_count: 191,
    matched_count: 136,
    review_count: 55,
    candidate_count: 16,
    auto_match_rate: 0.712,
    rework_rate: 0.288,
    status_counts: {
      税额唯一匹配: 124,
      摘要号码匹配: 5,
      同摘要批量匹配: 4,
      同销方合并匹配: 2,
      同凭证拆分匹配: 1,
      候选凑数匹配: 16,
      未匹配: 39
    },
    combo_group_count: 5,
    split_group_count: 1,
    unmatched_count: 39,
    duplicate_tax_invoice_count: 40
  },
  period: "2026-04",
  download_url: "/download/match_result_1778577026.xlsx",
  matches: [
    {
      invoice_uid: "I1",
      invoice_order: 1,
      invoice_no: "26442000003905776741",
      vendor: "广州市越秀区明丽电子元件商店",
      tax: "1207.96",
      status: "税额唯一匹配",
      method: "单笔税额",
      confidence: 88,
      reason: "认证清单税额与明细账税额在剩余数据中均唯一",
      review_required: false,
      voucher: "记-250",
      ledger_source: "待认证进项税额明细账"
    },
    {
      invoice_uid: "I11",
      invoice_order: 11,
      invoice_no: "26518876211019646973",
      vendor: "四川航空股份有限公司",
      tax: "71.83",
      status: "候选凑数匹配",
      method: "受约束跨销售方税额组合",
      confidence: 58,
      reason: "4 张低冲突剩余发票税额组合等于该明细账税额，需人工确认业务合理性",
      review_required: true,
      voucher: "记-193",
      ledger_source: "待认证进项税额明细账"
    },
    {
      invoice_uid: "I50",
      invoice_order: 50,
      invoice_no: "26519146608000044112",
      vendor: "中国铁路成都局集团有限公司",
      tax: "89.17",
      status: "同凭证拆分匹配",
      method: "单票拆分到同一凭证",
      confidence: 80,
      reason: "该发票税额等于凭证内 2 条明细税额合计",
      review_required: false,
      voucher: "记-195",
      ledger_source: "待认证进项税额明细账"
    },
    {
      invoice_uid: "I6",
      invoice_order: 6,
      invoice_no: "26519129957000107901",
      vendor: "中国铁路成都局集团有限公司达州车务段",
      tax: "4.05",
      status: "未匹配",
      method: "人工复核",
      confidence: 0,
      reason: "税额、同销售方合并、凑数组合、拆分入账均未找到可用候选",
      review_required: true,
      voucher: "-",
      ledger_source: ""
    }
  ]
};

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

function currency(value) {
  const number = Number(value || 0);
  return number.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  });
}

function percent(value) {
  return `${((Number(value || 0)) * 100).toFixed(1)}%`;
}

function cloudFunctionErrorMessage(error, functionName) {
  const message = error?.errMsg || "";
  if (message.includes("DATABASE_COLLECTION_NOT_EXIST") || message.includes("collection not exists")) {
    return "云数据库集合未创建：请在云开发数据库中创建 users、match_jobs、file_assets、review_actions。";
  }
  if (message.includes("FunctionType parameter is invalid")) {
    return `${functionName} 云函数类型不匹配：小程序 wx.cloud.callFunction 只能调用普通云函数/Event Function。请确认云端 ${functionName} 不是 HTTP 函数或云托管入口。`;
  }
  if (message.includes("-5010001") || message.includes("resource system error")) {
    return `${functionName} 云函数调用失败：请确认函数已部署到 cloud1-d9gplh0t75a05042b，且 AppID 已绑定该云环境。`;
  }
  return `云端登录失败：${message || `请检查云函数 ${functionName}`}`;
}

Page({
  data: {
    tabs: [
      { id: "upload", no: "01", label: "上传" },
      { id: "mapping", no: "02", label: "映射" },
      { id: "matching", no: "03", label: "匹配" },
      { id: "evaluation", no: "04", label: "评估" },
      { id: "exceptions", no: "05", label: "差异" },
      { id: "export", no: "06", label: "导出" }
    ],
    activeView: "upload",
    activeFilter: "all",
    isLoggedIn: false,
    demoMode: false,
    userProfile: null,
    userDisplayName: "未登录",
    openid: "",
    loginStatus: "请使用微信登录进入你的专属匹配工作台。",
    loginStatusType: "",
    primaryActionText: "RUN 匹配",
    secondaryActionText: "DEMO 示例",
    certCloudFileID: "",
    ledgerCloudFileID: "",
    currentJobId: "",
    report: emptyReport,
    summary: emptyReport.summary,
    matches: [],
    filteredMatches: [],
    selectedId: "",
    selectedMatch: {},
    taxTotalText: "0.00",
    avgScore: 0,
    autoRateText: "0.0%",
    reworkRateText: "0.0%",
    statusBars: [],
    insights: [],
    certFile: null,
    ledgerFile: null,
    certFileName: "点击选择 Excel / CSV",
    ledgerFileName: "点击选择 Excel / CSV",
    uploadStatus: "可先载入示例数据，也可选择两份文件后运行匹配。",
    statusType: "",
    exportPreview: "点选上方报告类型预览内容。",
    certMappings: [
      { label: "发票号码", value: "发票号码" },
      { label: "销方名称", value: "销方名称" },
      { label: "不含税金额", value: "金额" },
      { label: "税额", value: "税额" },
      { label: "价税合计", value: "价税合计" }
    ],
    ledgerMappings: [
      { label: "凭证号", value: "凭证号" },
      { label: "供应商", value: "往来单位 / 摘要" },
      { label: "科目", value: "会计科目" },
      { label: "金额", value: "借方金额" },
      { label: "项目", value: "辅助核算" }
    ],
    rules: [
      { text: "供应商简称与全称模糊匹配", enabled: true },
      { text: "允许 0.02 元以内尾差", enabled: true },
      { text: "支持多票合并为一张凭证", enabled: true },
      { text: "允许跨月入账候选", enabled: false },
      { text: "红字发票独立归类", enabled: true }
    ],
    exceptions: [
      {
        level: "高",
        levelClass: "high",
        title: "票有账无",
        copy: "上海启辰信息技术有限公司 23,850.00，未找到同供应商或同金额凭证。"
      },
      {
        level: "中",
        levelClass: "medium",
        title: "合并凭证需确认",
        copy: "北京华采材料有限公司 3 张发票合计 128,700.00，对应 记-0418-023。"
      },
      {
        level: "中",
        levelClass: "medium",
        title: "摘要供应商不一致",
        copy: "账务摘要为办公耗材采购，未出现供应商简称，但金额和税额一致。"
      },
      {
        level: "低",
        levelClass: "low",
        title: "金额尾差",
        copy: "杭州云维服务有限公司存在 0.01 元差异，疑似四舍五入造成。"
      }
    ]
  },

  onLoad() {
    this.applyReport(demoReport);
  },

  loginWithWechat() {
    if (!wx.cloud) {
      this.setData({
        loginStatus: "当前基础库未启用 wx.cloud，请在开发者工具开启云开发后重试。",
        loginStatusType: "error"
      });
      return;
    }

    this.setData({
      loginStatus: "正在连接 CloudBase 工作区...",
      loginStatusType: ""
    });
    let loginDone = false;
    const loginTimer = setTimeout(() => {
      if (loginDone) return;
      this.setData({
        loginStatus: "CloudBase 登录超时，请确认 userLogin 云函数已部署且当前 AppID 已绑定该环境。",
        loginStatusType: "error"
      });
    }, 8000);
    wx.cloud.callFunction({
      name: app.globalData.functions.userLogin,
      config: app.globalData.cloudConfig,
      data: {
        profile: {
          nickName: "微信用户",
          avatarUrl: ""
        }
      },
      success: (res) => {
        loginDone = true;
        clearTimeout(loginTimer);
        const result = res.result || {};
        if (result.ok === false) {
          this.setData({
            loginStatus: result.message || "云端登录失败，请检查云数据库集合配置。",
            loginStatusType: "error"
          });
          return;
        }
        this.setData({
          isLoggedIn: true,
          demoMode: false,
          openid: result.openid || "",
          userDisplayName: result.user?.nickName || "微信用户",
          loginStatus: "登录成功，工作区已就绪。",
          loginStatusType: "success",
          uploadStatus: "已登录，可选择表格并上传到云端。",
          statusType: "success"
        });
      },
      fail: (error) => {
        loginDone = true;
        clearTimeout(loginTimer);
        this.setData({
          loginStatus: cloudFunctionErrorMessage(error, app.globalData.functions.userLogin),
          loginStatusType: "error"
        });
      }
    });
  },

  enterDemoMode() {
    this.setData({
      isLoggedIn: true,
      demoMode: true,
      userDisplayName: "演示用户",
      openid: "demo-openid",
      loginStatus: "已进入演示模式。",
      loginStatusType: "success",
      uploadStatus: "演示模式不会写入云端，可体验完整界面。",
      statusType: "success"
    });
  },

  setView(event) {
    this.setData({ activeView: event.currentTarget.dataset.view }, () => {
      this.refreshDockActions();
    });
  },

  chooseCertFile() {
    this.chooseFile("certFile", "certFileName");
  },

  chooseLedgerFile() {
    this.chooseFile("ledgerFile", "ledgerFileName");
  },

  chooseFile(fileKey, nameKey) {
    wx.chooseMessageFile({
      count: 1,
      type: "file",
      extension: ["xlsx", "xls", "csv"],
      success: (res) => {
        const file = res.tempFiles[0];
        this.setData({
          [fileKey]: file,
          [nameKey]: file.name,
          uploadStatus: "文件已选择，可继续选择另一份或运行匹配。",
          statusType: "success"
        });
        this.uploadChosenFile(fileKey, file);
      },
      fail: () => {
        this.setData({
          uploadStatus: "未选择文件。",
          statusType: ""
        });
      }
    });
  },

  uploadChosenFile(fileKey, file) {
    if (this.data.demoMode || !wx.cloud || !this.data.openid) return;
    const kind = fileKey === "certFile" ? "cert" : "ledger";
    const safeName = (file.name || `${kind}.xlsx`).replace(/[\\/:*?"<>|]/g, "_");
    const cloudPath = `users/${this.data.openid}/uploads/${Date.now()}-${kind}-${safeName}`;
    wx.cloud.uploadFile({
      config: app.globalData.cloudConfig,
      cloudPath,
      filePath: file.path,
      success: (res) => {
        const updates = {
          uploadStatus: `${safeName} 已上传到云端。`,
          statusType: "success"
        };
        if (kind === "cert") updates.certCloudFileID = res.fileID;
        if (kind === "ledger") updates.ledgerCloudFileID = res.fileID;
        this.setData(updates);
      },
      fail: (error) => {
        this.setData({
          uploadStatus: `云端上传失败：${error.errMsg || "请检查云存储权限"}`,
          statusType: "error"
        });
      }
    });
  },

  loadDemo() {
    this.applyReport(demoReport);
    this.setData({
      activeView: "evaluation",
      uploadStatus: "已载入示例数据。",
      statusType: "success"
    });
  },

  clearData() {
    this.applyReport(emptyReport);
    this.setData({
      activeView: "upload",
      certFile: null,
      ledgerFile: null,
      certFileName: "点击选择 Excel / CSV",
      ledgerFileName: "点击选择 Excel / CSV",
      uploadStatus: "已清空当前数据，请重新选择文件或载入示例。",
      statusType: ""
    });
  },

  runMatch() {
    const { certFile, ledgerFile } = this.data;
    if (!certFile || !ledgerFile) {
      wx.showToast({ title: "先选择两份文件", icon: "none" });
      this.setData({
        activeView: "upload",
        uploadStatus: "请先选择认证清单和进项税明细账两个文件。",
        statusType: "error"
      });
      return;
    }

    wx.showLoading({ title: "匹配中" });
    try {
      const fs = wx.getFileSystemManager();
      const certBase64 = fs.readFileSync(certFile.path, "base64");
      const ledgerBase64 = fs.readFileSync(ledgerFile.path, "base64");
      wx.request({
        url: `${app.globalData.apiBase}/api/match-base64`,
        method: "POST",
        header: {
          "content-type": "application/json"
        },
        data: {
          certFile: {
            name: certFile.name,
            contentBase64: certBase64
          },
          ledgerFile: {
            name: ledgerFile.name,
            contentBase64: ledgerBase64
          }
        },
        success: (res) => {
          if (res.statusCode < 200 || res.statusCode >= 300) {
            wx.hideLoading();
            this.applyReport(demoReport);
            this.setData({
              activeView: "evaluation",
              uploadStatus: res.data?.message || "匹配失败，已载入示例结果供演示。",
              statusType: "error"
            });
            return;
          }
          wx.hideLoading();
          this.applyReport(res.data);
          this.createCloudMatchJob(res.data);
          this.setData({
            activeView: "evaluation",
            uploadStatus: `匹配完成：已匹配 ${res.data.summary.matched_count} 张，需复核 ${res.data.summary.review_count} 张。`,
            statusType: "success"
          });
        },
        fail: () => {
          wx.hideLoading();
          this.applyReport(demoReport);
          this.setData({
            activeView: "evaluation",
            uploadStatus: "本地服务未响应，已载入示例结果供演示。",
            statusType: "error"
          });
        }
      });
    } catch (error) {
      wx.hideLoading();
      wx.showToast({ title: "读取文件失败", icon: "none" });
      this.setData({
        uploadStatus: error.message || "读取文件失败。",
        statusType: "error"
      });
    }
  },

  createCloudMatchJob(report) {
    if (this.data.demoMode || !wx.cloud || !this.data.openid) return;
    wx.cloud.callFunction({
      name: app.globalData.functions.createMatchJob,
      config: app.globalData.cloudConfig,
      data: {
        period: report.period || report.summary?.period || "",
        files: {
          certification: {
            fileID: this.data.certCloudFileID,
            name: this.data.certFileName
          },
          ledger: {
            fileID: this.data.ledgerCloudFileID,
            name: this.data.ledgerFileName
          }
        },
        summary: report.summary || {},
        downloadUrl: report.download_url || ""
      },
      success: (res) => {
        const jobId = res.result?.jobId || "";
        if (res.result?.ok === false) {
          this.setData({
            uploadStatus: res.result.message || "匹配任务登记失败，请检查云数据库集合。",
            statusType: "error"
          });
          return;
        }
        this.setData({ currentJobId: jobId });
      }
    });
  },

  confirmMapping() {
    wx.showToast({ title: "映射已确认", icon: "success" });
  },

  confirmSelectedMatch() {
    wx.showToast({ title: "已确认匹配", icon: "success" });
  },

  handlePrimaryAction() {
    const actionMap = {
      upload: "runMatch",
      mapping: "confirmMapping",
      matching: "confirmSelectedMatch",
      evaluation: "openReview",
      exceptions: "makeReviewTask",
      export: "exportExcel"
    };
    const method = actionMap[this.data.activeView] || "runMatch";
    this[method]();
  },

  handleSecondaryAction() {
    const actionMap = {
      upload: "loadDemo",
      mapping: "loadDemo",
      matching: "openReview",
      evaluation: "loadDemo",
      exceptions: "openReview",
      export: "previewDefaultExport"
    };
    const method = actionMap[this.data.activeView] || "loadDemo";
    this[method]();
  },

  previewDefaultExport() {
    this.setData({ exportPreview: "匹配明细表：包含发票、凭证、科目、差异与确认状态。" });
  },

  setFilter(event) {
    this.setData({ activeFilter: event.currentTarget.dataset.filter }, () => {
      this.refreshDerived();
    });
  },

  openReview() {
    this.setData({ activeView: "matching", activeFilter: "unmatched" }, () => {
      this.refreshDerived();
    });
  },

  selectInvoice(event) {
    const selectedId = event.currentTarget.dataset.id;
    this.setData({ selectedId }, () => this.refreshDerived());
  },

  makeReviewTask() {
    wx.showToast({ title: "复核任务已生成", icon: "success" });
  },

  previewExport(event) {
    const type = event.currentTarget.dataset.type;
    const summary = this.data.summary;
    const textMap = {
      details: `匹配明细表：当前 ${summary.invoice_count || 0} 张发票，已匹配 ${summary.matched_count || 0} 张。`,
      exceptions: `差异清单：需复核 ${summary.review_count || 0} 张，未匹配 ${summary.unmatched_count || 0} 张。`,
      rules: "规则留痕：字段映射、供应商模糊匹配、尾差、合并与拆分规则均已记录。"
    };
    this.setData({ exportPreview: textMap[type] || "暂无预览。" });
  },

  exportExcel() {
    const { report } = this.data;
    if (!report.download_url) {
      wx.showToast({ title: "暂无可导出结果", icon: "none" });
      this.setData({ activeView: "export" });
      return;
    }

    const url = `${app.globalData.apiBase}${report.download_url}`;
    wx.showToast({ title: "准备导出", icon: "none" });
    wx.downloadFile({
      url,
      success: (res) => {
        if (res.statusCode === 200) {
          wx.openDocument({ filePath: res.tempFilePath, showMenu: true });
        }
      },
      fail: () => {
        wx.showModal({
          title: "导出提示",
          content: "当前是演示下载地址。正式环境需先运行匹配生成可下载文件。",
          showCancel: false
        });
      }
    });
  },

  applyReport(report) {
    const cloned = {
      ...report,
      summary: { ...(report.summary || {}) },
      matches: [...(report.matches || [])]
    };
    this.setData({
      report: cloned,
      summary: cloned.summary,
      matches: this.decorateMatches(cloned.matches),
      selectedId: cloned.matches[0]?.invoice_uid || "",
      activeFilter: "all"
    }, () => this.refreshDerived());
  },

  decorateMatches(matches) {
    return matches
      .slice()
      .sort((a, b) => Number(a.invoice_order || 0) - Number(b.invoice_order || 0))
      .map((item) => ({
        ...item,
        uiClass: statusClass[item.status] || "review",
        taxText: currency(item.tax)
      }));
  },

  refreshDerived() {
    const { matches, activeFilter, selectedId, summary } = this.data;
    let filtered = matches;
    if (activeFilter === "review") {
      filtered = matches.filter((item) => item.review_required || item.status !== "精确匹配");
    }
    if (activeFilter === "unmatched") {
      filtered = matches.filter((item) => item.review_required || item.status === "未匹配");
    }

    const selectedMatch = matches.find((item) => item.invoice_uid === selectedId) || filtered[0] || matches[0] || {};
    const totalTax = matches.reduce((sum, item) => sum + Number(item.tax || 0), 0);
    const scoreRows = matches.filter((item) => Number(item.confidence || 0) > 0);
    const avgScore = scoreRows.length
      ? Math.round(scoreRows.reduce((sum, item) => sum + Number(item.confidence || 0), 0) / scoreRows.length)
      : 0;
    const statusBars = Object.entries(summary.status_counts || {}).map(([label, count]) => ({
      label,
      count,
      uiClass: statusClass[label] || "review",
      width: summary.invoice_count ? Math.round((count / summary.invoice_count) * 100) : 0
    }));
    const insights = [
      `已匹配 ${summary.matched_count || 0} 张，自动可确定率 ${percent(summary.auto_match_rate)}。`,
      `需人工复核 ${summary.review_count || 0} 张，预计返工率 ${percent(summary.rework_rate)}。`,
      `组合/拆分匹配组 ${summary.combo_group_count || 0} 个，其中一票多分录 ${summary.split_group_count || 0} 个。`,
      `重复税额发票 ${summary.duplicate_tax_invoice_count || 0} 张，不直接进入自由凑数。`
    ];

    this.setData({
      filteredMatches: filtered,
      selectedMatch,
      taxTotalText: currency(totalTax),
      avgScore,
      autoRateText: percent(summary.auto_match_rate),
      reworkRateText: percent(summary.rework_rate),
      statusBars,
      insights
    }, () => {
      this.refreshDockActions();
    });
  },

  refreshDockActions() {
    const dockMap = {
      upload: ["DEMO 示例", "RUN 匹配"],
      mapping: ["DEMO 示例", "OK 映射"],
      matching: ["SCAN 复核", "OK 确认"],
      evaluation: ["DEMO 示例", "SCAN 处理"],
      exceptions: ["SCAN 复核", "TASK 生成"],
      export: ["VIEW 预览", "OUT 导出"]
    };
    const [secondaryActionText, primaryActionText] = dockMap[this.data.activeView] || dockMap.upload;
    this.setData({ secondaryActionText, primaryActionText });
  }
});
