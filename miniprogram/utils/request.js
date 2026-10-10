const { API_MODE, LOCAL_BASE_URL, CLOUD_SERVICE } = require('./config');

const TOKEN_KEY = 'jiaxiao_v2_access_token';
let redirectingToLogin = false;

function getToken() {
  return wx.getStorageSync(TOKEN_KEY) || '';
}

function setToken(token) {
  wx.setStorageSync(TOKEN_KEY, token);
}

function clearToken() {
  wx.removeStorageSync(TOKEN_KEY);
}

function apiError(message, statusCode) {
  const error = new Error(message);
  error.statusCode = statusCode;
  return error;
}

function redirectToLogin() {
  const pages = typeof getCurrentPages === 'function' ? getCurrentPages() : [];
  const current = pages.length ? pages[pages.length - 1].route : '';
  if (current === 'pages/login/login' || redirectingToLogin) return;
  redirectingToLogin = true;
  wx.reLaunch({
    url: '/pages/login/login',
    complete() { redirectingToLogin = false; }
  });
}

function localRequest({ url, method, data, header }) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: `${LOCAL_BASE_URL}${url}`,
      method,
      data,
      header,
      success: resolve,
      fail: reject
    });
  });
}

async function request({ url, method = 'GET', data, auth = false }) {
  const header = { 'content-type': 'application/json' };
  if (auth) {
    const token = getToken();
    if (!token) {
      redirectToLogin();
      throw apiError('请先登录。', 401);
    }
    header.Authorization = `Bearer ${token}`;
  }

  let response;
  try {
    response = API_MODE === 'local'
      ? await localRequest({ url, method, data, header })
      : await wx.cloud.callContainer({
        path: url,
        method,
        data,
        header: { ...header, 'X-WX-SERVICE': CLOUD_SERVICE }
      });
  } catch (_) {
    throw apiError('网络连接失败，请检查网络和后端服务后重试。');
  }

  if (response.statusCode === 401 && auth) {
    clearToken();
    redirectToLogin();
    throw apiError('登录已失效，请重新登录。', 401);
  }
  if (response.statusCode >= 200 && response.statusCode < 300) {
    return response.data;
  }
  const detail = response.data && response.data.detail;
  throw apiError(
    typeof detail === 'string' ? detail : '请求未成功，请稍后重试。',
    response.statusCode
  );
}

function loginUser(username, password) {
  return request({ url: '/auth/login', method: 'POST', data: { username, password } });
}

function getCurrentUser() {
  return request({ url: '/auth/me', auth: true });
}

function getParentStudents() {
  return request({ url: '/parent/students', auth: true });
}

function getStudentTeachers(studentId) {
  return request({ url: `/parent/students/${studentId}/teachers`, auth: true });
}

function getTeacherClasses() {
  return request({ url: '/teacher/classes', auth: true });
}

// V1 方法保持原有路径与调用方式；V2 留言接口留待第四阶段 B 接入。

function sendMessage(data) {
  return request({ url: '/message/send', method: 'POST', data });
}

function getMessageList() {
  return request({ url: '/message/list' });
}

function getMessageDetail(messageId) {
  return request({ url: `/message/${messageId}/detail` });
}

function updateMessageStatus(messageId, status) {
  return request({
    url: `/message/${messageId}/status`,
    method: 'PUT',
    data: { status }
  });
}

function createReply(messageId, content) {
  return request({
    url: `/message/${messageId}/reply`,
    method: 'POST',
    data: { content }
  });
}

module.exports = {
  getToken,
  setToken,
  clearToken,
  loginUser,
  getCurrentUser,
  getParentStudents,
  getStudentTeachers,
  getTeacherClasses,
  sendMessage,
  getMessageList,
  getMessageDetail,
  updateMessageStatus,
  createReply
};
