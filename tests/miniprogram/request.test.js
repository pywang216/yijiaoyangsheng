const assert = require('node:assert/strict');
const { test } = require('node:test');

const configPath = require.resolve('../../miniprogram/utils/config');
const requestPath = require.resolve('../../miniprogram/utils/request');

function loadRequest(mode) {
  delete require.cache[requestPath];
  require.cache[configPath] = {
    id: configPath,
    filename: configPath,
    loaded: true,
    exports: {
      API_MODE: mode,
      LOCAL_BASE_URL: 'http://127.0.0.1:8000',
      CLOUD_SERVICE: 'jiaxiao-api'
    }
  };
  return require(requestPath);
}

function mockWx() {
  const storage = new Map();
  const redirects = [];
  global.getCurrentPages = () => [{ route: 'pages/v2-parent/home' }];
  global.wx = {
    getStorageSync: (key) => storage.get(key),
    setStorageSync: (key, value) => storage.set(key, value),
    removeStorageSync: (key) => storage.delete(key),
    reLaunch: (options) => {
      redirects.push(options.url);
      if (options.complete) options.complete();
    },
    cloud: {}
  };
  return { storage, redirects };
}

test('本地请求复用封装，登录不带 Token，受保护请求自动带 Bearer', async () => {
  mockWx();
  const calls = [];
  wx.request = (options) => {
    calls.push(options);
    options.success({ statusCode: 200, data: { ok: true } });
  };
  const api = loadRequest('local');
  await api.loginUser('demo_user', 'demo_password');
  api.setToken('test-token');
  await api.getParentStudents();
  await api.getStudentTeachers(3);
  await api.sendMessage({ message: '旧接口仍可调用' });
  assert.equal(calls[0].url, 'http://127.0.0.1:8000/auth/login');
  assert.equal(calls[0].header.Authorization, undefined);
  assert.deepEqual(calls[0].data, { username: 'demo_user', password: 'demo_password' });
  assert.equal(calls[1].header.Authorization, 'Bearer test-token');
  assert.equal(calls[2].url, 'http://127.0.0.1:8000/parent/students/3/teachers');
  assert.equal(calls[3].header.Authorization, undefined);
});

test('云端模式继续使用 callContainer 和 X-WX-SERVICE', async () => {
  mockWx();
  const calls = [];
  wx.cloud.callContainer = async (options) => {
    calls.push(options);
    return { statusCode: 200, data: [] };
  };
  const api = loadRequest('cloud');
  api.setToken('cloud-test-token');
  await api.getTeacherClasses();
  await api.getTeacherMessages(7);
  assert.equal(calls[0].path, '/teacher/classes');
  assert.equal(calls[0].header['X-WX-SERVICE'], 'jiaxiao-api');
  assert.equal(calls[0].header.Authorization, 'Bearer cloud-test-token');
  assert.equal(calls[1].path, '/v2/teacher/messages?class_id=7');
  assert.equal(calls[1].header.Authorization, 'Bearer cloud-test-token');
});

test('受保护接口返回 401 时清除 Token 并进入登录页', async () => {
  const { redirects } = mockWx();
  wx.request = (options) => options.success({ statusCode: 401, data: {} });
  const api = loadRequest('local');
  api.setToken('expired-token');
  await assert.rejects(api.getCurrentUser(), (error) => error.statusCode === 401);
  assert.equal(api.getToken(), '');
  assert.deepEqual(redirects, ['/pages/login/login']);
});

test('缺少 Token 时不发请求，直接回登录页', async () => {
  const { redirects } = mockWx();
  let requestCount = 0;
  wx.request = () => { requestCount += 1; };
  const api = loadRequest('local');
  await assert.rejects(api.getParentStudents(), (error) => error.statusCode === 401);
  assert.equal(requestCount, 0);
  assert.deepEqual(redirects, ['/pages/login/login']);
});

test('错误密码的登录 401 不触发自动跳转', async () => {
  const { redirects } = mockWx();
  wx.request = (options) => options.success({ statusCode: 401, data: { detail: '身份验证失败' } });
  const api = loadRequest('local');
  await assert.rejects(api.loginUser('demo_user', 'wrong'), (error) => error.statusCode === 401);
  assert.deepEqual(redirects, []);
});

test('网络失败给出可重试提示，不误删 Token', async () => {
  mockWx();
  wx.request = (options) => options.fail(new Error('offline'));
  const api = loadRequest('local');
  api.setToken('still-valid-token');
  await assert.rejects(api.getTeacherClasses(), /网络连接失败/);
  assert.equal(api.getToken(), 'still-valid-token');
});

test('六个 V2 留言接口均走统一请求层并携带 Token', async () => {
  mockWx();
  const calls = [];
  wx.request = (options) => {
    calls.push(options);
    options.success({ statusCode: 200, data: {} });
  };
  const api = loadRequest('local');
  api.setToken('v2-token');
  await api.sendDirectedMessage({ student_id: 1, recipient_teacher_id: 6, message: '请老师关注' });
  await api.getParentMessages();
  await api.getTeacherMessages(2);
  await api.getDirectedMessageDetail(9);
  await api.updateDirectedMessageStatus(9, 'approved');
  await api.createDirectedReply(9, '已收到');
  assert.deepEqual(calls.map((call) => [call.method, call.url]), [
    ['POST', 'http://127.0.0.1:8000/v2/messages'],
    ['GET', 'http://127.0.0.1:8000/v2/parent/messages'],
    ['GET', 'http://127.0.0.1:8000/v2/teacher/messages?class_id=2'],
    ['GET', 'http://127.0.0.1:8000/v2/messages/9'],
    ['PUT', 'http://127.0.0.1:8000/v2/messages/9/status'],
    ['POST', 'http://127.0.0.1:8000/v2/messages/9/reply']
  ]);
  assert.ok(calls.every((call) => call.header.Authorization === 'Bearer v2-token'));
  assert.deepEqual(calls[0].data, { student_id: 1, recipient_teacher_id: 6, message: '请老师关注' });
  assert.deepEqual(calls[4].data, { status: 'approved' });
  assert.deepEqual(calls[5].data, { content: '已收到' });
});

test('V2 403 显示无权限，401 清除会话并跳转', async () => {
  const { redirects } = mockWx();
  let statusCode = 403;
  wx.request = (options) => options.success({ statusCode, data: { detail: 'hidden' } });
  const api = loadRequest('local');
  api.setToken('v2-token');
  await assert.rejects(api.getDirectedMessageDetail(8), /无权限/);
  assert.equal(api.getToken(), 'v2-token');
  statusCode = 401;
  await assert.rejects(api.getTeacherMessages(), (error) => error.statusCode === 401);
  assert.equal(api.getToken(), '');
  assert.deepEqual(redirects, ['/pages/login/login']);
});
