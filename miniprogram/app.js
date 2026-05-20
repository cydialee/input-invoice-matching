App({
  onLaunch() {
    if (wx.cloud) {
      wx.cloud.init({
        env: "your-cloudbase-env-id",
        traceUser: true
      });
    }
  },
  globalData: {
    apiBase: "http://127.0.0.1:8765",
    cloudEnv: "your-cloudbase-env-id"
  }
});
