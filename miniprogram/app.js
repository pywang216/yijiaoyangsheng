const { API_MODE } = require('./utils/config');
const { initCloud } = require('./utils/request');

App({
  onLaunch() {
    if (API_MODE === 'cloud') {
      try {
        initCloud();
      } catch (error) {
        // 登录页仍可显示；请求时会再次尝试初始化并提示具体错误。
        console.warn('[cloud:init]', {
          errCode: typeof error.errCode === 'number' ? error.errCode : undefined,
          errMsg: 'init failed'
        });
      }
    }
  },

  onPageNotFound() {
    wx.reLaunch({ url: '/pages/login/login' });
  }
});
