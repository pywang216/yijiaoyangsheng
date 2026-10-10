const { API_MODE, CLOUD_ENV_ID } = require('./utils/config');

App({
  onLaunch() {
    if (API_MODE === 'cloud') {
      wx.cloud.init({ env: CLOUD_ENV_ID });
    }
  }
});
