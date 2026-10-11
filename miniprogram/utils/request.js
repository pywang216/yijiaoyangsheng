const { API_MODE, LOCAL_BASE_URL, CLOUD_ENV_ID, CLOUD_SERVICE } = require('./config');

const TOKEN_KEY = 'jiaxiao_v2_access_token';
let redirectingToLogin = false;
let cloudInitialized = false;

function getToken() {
  return wx.getStorageSync(TOKEN_KEY) || '';
}

function setToken(token) {
  wx.setStorageSync(TOKEN_KEY, token);
}

function clearToken() {
  wx.removeStorageSync(TOKEN_KEY);
}

function apiError(message, statusCode, code, retryable = false) {
  const error = new Error(message);
  error.statusCode = statusCode;
  error.code = code;
  error.retryable = retryable;
  return error;
}

function serviceCode(error) {
  const values = [error && error.code, error && error.errCode, error && error.errMsg];
  const match = values.join(' ').match(/SERVICE_[A-Z_]+/);
  return match ? match[0] : '';
}

function diagnosticMessage(error) {
  const code = serviceCode(error);
  if (code) return code;
  if (error && error.errCode === -501000) return 'forbidden';
  const message = String((error && (error.errMsg || error.message)) || '');
  if (/timeout|timed out|超时/i.test(message)) return 'timeout';
  if (/forbidden|permission|权限/i.test(message)) return 'forbidden';
  if (/network|offline|fail|网络/i.test(message)) return 'request failed';
  return 'other';
}

function logFailure(method, url, error, statusCode) {
  const rawCode = error && error.errCode;
  const errCode = typeof rawCode === 'number' || (
    typeof rawCode === 'string' && /^[A-Z_0-9-]{1,48}$/.test(rawCode)
  ) ? rawCode : undefined;
  console.warn('[API]', {
    method,
    path: url.split('?')[0],
    errCode,
    errMsg: diagnosticMessage(error),
    statusCode
  });
}

function initCloud() {
  if (API_MODE !== 'cloud' || cloudInitialized) return;
  if (!wx.cloud || typeof wx.cloud.init !== 'function' || typeof wx.cloud.callContainer !== 'function') {
    throw apiError('当前微信版本暂不支持云服务，请更新微信后重试。', undefined, 'CLOUD_UNAVAILABLE');
  }
  wx.cloud.init({ env: CLOUD_ENV_ID });
  cloudInitialized = true;
}

function classifyTransportError(error) {
  if (error && error.code === 'CLOUD_UNAVAILABLE') return error;
  const code = serviceCode(error);
  const message = String((error && (error.errMsg || error.message)) || '');
  if (code === 'SERVICE_NOT_READY') {
    return apiError('云服务正在启动，请稍后重试。', undefined, code, true);
  }
  if (code === 'SERVICE_TIMEOUT' || /timeout|timed out|超时/i.test(message)) {
    return apiError('连接超时，请稍后重试。', undefined, code || 'TIMEOUT', true);
  }
  if (code === 'SERVICE_FORBIDDEN' || (error && error.errCode === -501000)
      || /forbidden|permission|权限/i.test(message)) {
    return apiError('云服务访问受限，请检查体验版环境配置。', undefined, code || 'CLOUD_FORBIDDEN');
  }
  if (code === 'SERVICE_NOT_FOUND' || code === 'SERVICE_VERSION_NOT_FOUND'
      || code === 'SERVICE_ENDPOINT_NOT_FOUND') {
    return apiError('云服务配置有误，请联系开发者。', undefined, code);
  }
  if ((error && error.errCode === -1) || /network|offline/i.test(message)) {
    return apiError('网络连接失败，请检查网络后重试。', undefined, 'NETWORK', true);
  }
  return apiError('请求失败，请稍后重试。', undefined, code || 'REQUEST_FAILED');
}

function classifyResponse(response, auth) {
  const statusCode = response.statusCode;
  const code = serviceCode(response.data || response);
  if (code) return classifyTransportError({ code });
  if (statusCode === 401) {
    return apiError(auth ? '登录已失效，请重新登录。' : '账号或密码错误。', 401, 'UNAUTHORIZED');
  }
  if (statusCode === 403) {
    return apiError(auth ? '无权限访问或处理这条信息。'
      : '云服务访问受限，请检查体验版环境配置。', 403, 'FORBIDDEN');
  }
  if (statusCode === 500) {
    return apiError('服务处理失败，请稍后重试。', 500, 'SERVER_ERROR');
  }
  if ([502, 503, 504].includes(statusCode)) {
    return apiError('云服务暂时不可用，请稍后重试。', statusCode, 'SERVICE_UNAVAILABLE');
  }
  const detail = response.data && response.data.detail;
  return apiError(typeof detail === 'string' ? detail : '请求未成功，请稍后重试。', statusCode);
}

function clarifyMessageSendError(url, method, error) {
  if (url === '/v2/messages' && method === 'POST'
      && (error.retryable || error.statusCode >= 500)) {
    error.message = '发送结果未确认，请先刷新“我的留言”检查，避免重复提交。';
  }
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

function sendRequest({ url, method, data, header }) {
  if (API_MODE === 'local') return localRequest({ url, method, data, header });
  initCloud();
  return wx.cloud.callContainer({
    config: { env: CLOUD_ENV_ID },
    path: url,
    method,
    data,
    header: { ...header, 'X-WX-SERVICE': CLOUD_SERVICE }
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

  for (let attempt = 0; attempt < 2; attempt += 1) {
    let response;
    try {
      response = await sendRequest({ url, method, data, header });
    } catch (rawError) {
      logFailure(method, url, rawError, rawError && rawError.statusCode);
      const error = rawError && rawError.statusCode
        ? classifyResponse(rawError, auth) : classifyTransportError(rawError);
      if (method === 'GET' && attempt === 0 && error.retryable) {
        await new Promise((resolve) => setTimeout(resolve, 800));
        continue;
      }
      if (error.statusCode === 401 && auth) clearToken();
      if (url === '/auth/me' || (error.statusCode === 401 && auth)) redirectToLogin();
      throw clarifyMessageSendError(url, method, error);
    }

    if (response && response.statusCode >= 200 && response.statusCode < 300
        && !serviceCode(response.data)) {
      return response.data;
    }
    const error = classifyResponse(response || {}, auth);
    logFailure(method, url, response && (response.data || response), response && response.statusCode);
    if (method === 'GET' && attempt === 0 && error.retryable) {
      await new Promise((resolve) => setTimeout(resolve, 800));
      continue;
    }
    if (error.statusCode === 401 && auth) {
      clearToken();
      redirectToLogin();
    } else if (url === '/auth/me' && error.statusCode !== 403) {
      redirectToLogin();
    }
    throw clarifyMessageSendError(url, method, error);
  }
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

function sendDirectedMessage(data) {
  return request({ url: '/v2/messages', method: 'POST', data, auth: true });
}

function getParentMessages() {
  return request({ url: '/v2/parent/messages', auth: true });
}

function getTeacherMessages(classId) {
  const query = classId ? `?class_id=${classId}` : '';
  return request({ url: `/v2/teacher/messages${query}`, auth: true });
}

function getDirectedMessageDetail(messageId) {
  return request({ url: `/v2/messages/${messageId}`, auth: true });
}

function updateDirectedMessageStatus(messageId, status) {
  return request({ url: `/v2/messages/${messageId}/status`, method: 'PUT', data: { status }, auth: true });
}

function createDirectedReply(messageId, content) {
  return request({ url: `/v2/messages/${messageId}/reply`, method: 'POST', data: { content }, auth: true });
}

// V1 方法保留供旧页面源码使用；V2 页面不调用未鉴权接口。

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
  initCloud,
  getToken,
  setToken,
  clearToken,
  loginUser,
  getCurrentUser,
  getParentStudents,
  getStudentTeachers,
  getTeacherClasses,
  sendDirectedMessage,
  getParentMessages,
  getTeacherMessages,
  getDirectedMessageDetail,
  updateDirectedMessageStatus,
  createDirectedReply,
  sendMessage,
  getMessageList,
  getMessageDetail,
  updateMessageStatus,
  createReply
};
