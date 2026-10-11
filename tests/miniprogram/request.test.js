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
      CLOUD_ENV_ID: 'test-cloud-env',
      CLOUD_SERVICE: 'jiaxiao-api-v2'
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
    cloud: { init() {} }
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
  const initCalls = [];
  wx.cloud.init = (options) => { initCalls.push(options); };
  wx.cloud.callContainer = async (options) => {
    calls.push(options);
    return { statusCode: 200, data: [] };
  };
  const api = loadRequest('cloud');
  api.setToken('cloud-test-token');
  await api.getTeacherClasses();
  await api.getTeacherMessages(7);
  assert.equal(calls[0].path, '/teacher/classes');
  assert.equal(calls[0].header['X-WX-SERVICE'], 'jiaxiao-api-v2');
  assert.deepEqual(calls[0].config, { env: 'test-cloud-env' });
  assert.deepEqual(initCalls, [{ env: 'test-cloud-env' }]);
  assert.equal(calls[0].header.Authorization, 'Bearer cloud-test-token');
  assert.equal(calls[1].path, '/v2/teacher/messages?class_id=7');
  assert.equal(calls[1].header.Authorization, 'Bearer cloud-test-token');
});

test('SERVICE_NOT_READY 仅重试 GET 一次，POST 留言不自动重发', async () => {
  mockWx();
  let calls = 0;
  const warnings = [];
  const oldWarn = console.warn;
  console.warn = (...values) => { warnings.push(values); };
  try {
    wx.cloud.callContainer = async () => {
      calls += 1;
      if (calls === 1) {
        throw { errCode: -500001, errMsg: 'SERVICE_NOT_READY Bearer secret-token private-message' };
      }
      return { statusCode: 200, data: [] };
    };
    const api = loadRequest('cloud');
    api.setToken('secret-token');
    assert.deepEqual(await api.getParentMessages(), []);
    assert.equal(calls, 2);
    assert.equal(warnings[0][1].errMsg, 'SERVICE_NOT_READY');
    assert.equal(warnings[0][1].errCode, -500001);
    assert.doesNotMatch(JSON.stringify(warnings), /secret-token|private-message/);

    calls = 0;
    wx.cloud.callContainer = async () => {
      calls += 1;
      throw { errMsg: 'SERVICE_NOT_READY' };
    };
    await assert.rejects(api.sendDirectedMessage({ student_id: 1, recipient_teacher_id: 6, message: '私密留言' }),
      /先刷新“我的留言”检查/);
    assert.equal(calls, 1);

    calls = 0;
    wx.cloud.callContainer = async () => {
      calls += 1;
      throw { errMsg: 'SERVICE_TIMEOUT' };
    };
    await assert.rejects(api.sendDirectedMessage({ student_id: 1, recipient_teacher_id: 6, message: '私密留言' }),
      /避免重复提交/);
    assert.equal(calls, 1);
  } finally {
    console.warn = oldWarn;
  }
});

test('超时、403、500 与云服务访问限制给出不同提示', async () => {
  mockWx();
  const api = loadRequest('cloud');
  api.setToken('test-token');
  let calls = 0;
  wx.cloud.callContainer = async () => {
    calls += 1;
    throw { errMsg: 'SERVICE_TIMEOUT' };
  };
  await assert.rejects(api.getParentStudents(), (error) => error.code === 'SERVICE_TIMEOUT');
  assert.equal(calls, 2);

  wx.cloud.callContainer = async () => ({ statusCode: 403, data: {} });
  await assert.rejects(api.getParentStudents(), (error) => error.statusCode === 403 && /无权限/.test(error.message));
  wx.cloud.callContainer = async () => ({ statusCode: 500, data: {} });
  await assert.rejects(api.getParentStudents(), (error) => error.statusCode === 500 && /服务处理失败/.test(error.message));
  wx.cloud.callContainer = async () => { throw { errCode: -501000, errMsg: 'cloud.callContainer:fail' }; };
  await assert.rejects(api.getParentStudents(), /云服务访问受限/);
  assert.equal(api.getToken(), 'test-token');
});

test('不同体验账号使用同一云服务配置，仅 Bearer Token 不同', async () => {
  mockWx();
  const calls = [];
  wx.cloud.callContainer = async (options) => {
    calls.push(options);
    return { statusCode: 200, data: [] };
  };
  const api = loadRequest('cloud');
  api.setToken('parent-test-token');
  await api.getParentStudents();
  api.setToken('teacher-test-token');
  await api.getTeacherClasses();
  assert.deepEqual(calls.map((call) => call.config), [
    { env: 'test-cloud-env' }, { env: 'test-cloud-env' }
  ]);
  assert.deepEqual(calls.map((call) => call.header['X-WX-SERVICE']), [
    'jiaxiao-api-v2', 'jiaxiao-api-v2'
  ]);
  assert.deepEqual(calls.map((call) => call.header.Authorization), [
    'Bearer parent-test-token', 'Bearer teacher-test-token'
  ]);
});

test('云网关用 HTTP 响应返回 SERVICE_NOT_READY 时也只重试 GET 一次', async () => {
  mockWx();
  let calls = 0;
  wx.cloud.callContainer = async () => {
    calls += 1;
    return calls === 1
      ? { statusCode: 503, data: { code: 'SERVICE_NOT_READY' } }
      : { statusCode: 200, data: [] };
  };
  const api = loadRequest('cloud');
  api.setToken('test-token');
  assert.deepEqual(await api.getTeacherClasses(), []);
  assert.equal(calls, 2);
});

test('callContainer 抛出 HTTP 401 时清除会话，登录接口 403 不误报密码错误', async () => {
  const { redirects } = mockWx();
  wx.cloud.callContainer = async () => { throw { statusCode: 401 }; };
  const api = loadRequest('cloud');
  api.setToken('expired-token');
  await assert.rejects(api.getParentStudents(), (error) => error.statusCode === 401);
  assert.equal(api.getToken(), '');
  assert.deepEqual(redirects, ['/pages/login/login']);

  wx.cloud.callContainer = async () => ({ statusCode: 403, data: {} });
  await assert.rejects(api.loginUser('demo', 'example-password'), /云服务访问受限/);
});

test('身份复核遇连接失败时返回登录页并保留 Token 以便重试', async () => {
  const { redirects } = mockWx();
  wx.cloud.callContainer = async () => { throw { errCode: -1, errMsg: 'network fail' }; };
  const api = loadRequest('cloud');
  api.setToken('still-valid-token');
  await assert.rejects(api.getCurrentUser(), /网络连接失败/);
  assert.deepEqual(redirects, ['/pages/login/login']);
  assert.equal(api.getToken(), 'still-valid-token');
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
