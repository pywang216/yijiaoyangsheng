const {
  clearToken,
  getCurrentUser,
  getToken,
  loginUser,
  setToken
} = require('../../utils/request');
const { openRoleHome } = require('../../utils/session');

Page({
  data: {
    username: '',
    password: '',
    isChecking: false,
    isSubmitting: false,
    canRetrySession: false,
    error: ''
  },

  async onLoad() {
    if (!getToken()) return;
    this.setData({ isChecking: true, canRetrySession: false, error: '' });
    try {
      const user = await getCurrentUser();
      if (!openRoleHome(user)) {
        clearToken();
        this.setData({ error: '当前账号角色暂不支持，请联系管理员。' });
      }
    } catch (error) {
      if (error.statusCode !== 401) {
        this.setData({ error: error.message, canRetrySession: true });
      }
    } finally {
      this.setData({ isChecking: false });
    }
  },

  onUsernameInput(event) {
    this.setData({ username: event.detail.value });
  },

  onPasswordInput(event) {
    this.setData({ password: event.detail.value });
  },

  async submitLogin() {
    const { username, password, isChecking, isSubmitting } = this.data;
    if (isChecking || isSubmitting) return;
    if (!username.trim() || !password) {
      this.setData({ error: '请输入账号和密码。' });
      return;
    }

    this.setData({ isSubmitting: true, canRetrySession: false, error: '' });
    clearToken();
    try {
      const result = await loginUser(username.trim(), password);
      if (!result.access_token) throw new Error('登录响应缺少令牌，请稍后重试。');
      setToken(result.access_token);
      const user = await getCurrentUser();
      if (!openRoleHome(user)) {
        clearToken();
        this.setData({ error: '当前账号角色暂不支持，请联系管理员。' });
      }
    } catch (error) {
      clearToken();
      this.setData({
        error: error.statusCode === 401 ? '账号或密码错误，或账号已停用。' : error.message
      });
    } finally {
      this.setData({ password: '', isSubmitting: false });
    }
  }
});
