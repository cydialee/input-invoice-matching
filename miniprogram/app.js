App({
  onLaunch() {
    if (wx.cloud) {
      wx.cloud.init({
        env: "cloud1-d9gplh0t75a05042b",
        traceUser: true
      });
    }
  },
  globalData: {
    apiBase: "http://127.0.0.1:8765",
    cloudEnv: "cloud1-d9gplh0t75a05042b",
    cloudConfig: {
      env: "cloud1-d9gplh0t75a05042b"
    },
    functions: {
      userLogin: "userLogin",
      createMatchJob: "createMatchJob",
      saveReportAsset: "saveReportAsset"
    }
  }
});
