const assert = require('node:assert/strict');
const { test } = require('node:test');

const requestPath = require.resolve('../../miniprogram/utils/request');
const sessionPath = require.resolve('../../miniprogram/utils/session');

test('V2 从登录页启动且不暴露可切换角色的 tabBar 或旧页面', () => {
  const appConfig = require('../../miniprogram/app.json');
  assert.equal(appConfig.pages[0], 'pages/login/login');
  assert.equal(appConfig.tabBar, undefined);
  assert.deepEqual(appConfig.pages, [
    'pages/login/login', 'pages/v2-parent/home', 'pages/v2-teacher/home'
  ]);
});

function mockModule(path, exports) {
  require.cache[path] = { id: path, filename: path, loaded: true, exports };
}

function loadPage(path, requestApi, sessionApi) {
  mockModule(requestPath, requestApi);
  mockModule(sessionPath, sessionApi);
  const pagePath = require.resolve(path);
  delete require.cache[pagePath];
  let definition;
  global.Page = (value) => { definition = value; };
  require(pagePath);
  const page = {
    data: structuredClone(definition.data),
    setData(update) { Object.assign(this.data, update); }
  };
  for (const [name, value] of Object.entries(definition)) {
    if (typeof value === 'function') page[name] = value.bind(page);
  }
  return page;
}

test('正确登录后保存 Token，身份由 /auth/me 确认再进入家长页', async () => {
  let savedToken = '';
  let openedRole = '';
  const page = loadPage('../../miniprogram/pages/login/login', {
    getToken: () => '',
    clearToken: () => { savedToken = ''; },
    setToken: (value) => { savedToken = value; },
    loginUser: async () => ({ access_token: 'test-token' }),
    getCurrentUser: async () => ({ id: 1, name: '演示家长', role: 'parent' })
  }, {
    openRoleHome: (user) => { openedRole = user.role; return true; }
  });
  page.setData({ username: 'demo_parent', password: 'password' });
  await page.submitLogin();
  assert.equal(savedToken, 'test-token');
  assert.equal(openedRole, 'parent');
  assert.equal(page.data.password, '');
  assert.equal(page.data.error, '');
});

test('错误密码停留登录页并提示，不保存 Token', async () => {
  let saved = false;
  const page = loadPage('../../miniprogram/pages/login/login', {
    getToken: () => '',
    clearToken: () => {},
    setToken: () => { saved = true; },
    loginUser: async () => { throw Object.assign(new Error('失败'), { statusCode: 401 }); }
  }, { openRoleHome: () => { throw new Error('不应跳转'); } });
  page.setData({ username: 'demo_parent', password: 'wrong' });
  await page.submitLogin();
  assert.equal(saved, false);
  assert.match(page.data.error, /账号或密码错误/);
});

test('重启时复核已有 Token，并按后端教师角色进入', async () => {
  let openedRole = '';
  const page = loadPage('../../miniprogram/pages/login/login', {
    getToken: () => 'stored-token',
    getCurrentUser: async () => ({ id: 6, name: '演示教师', role: 'teacher' }),
    clearToken: () => {}
  }, { openRoleHome: (user) => { openedRole = user.role; return true; } });
  await page.onLoad();
  assert.equal(openedRole, 'teacher');
  assert.equal(page.data.isChecking, false);
});

test('家长切换两个孩子时，只显示接口返回的对应班级和教师', async () => {
  const seenStudentIds = [];
  const students = [
    { student_id: 1, name: '孩子甲', class_info: { grade: 3, name: '2班' } },
    { student_id: 3, name: '孩子乙', class_info: { grade: 3, name: '3班' } }
  ];
  const page = loadPage('../../miniprogram/pages/v2-parent/home', {
    getCurrentUser: async () => ({ name: '家长甲', role: 'parent' }),
    getParentStudents: async () => students,
    getStudentTeachers: async (id) => {
      seenStudentIds.push(id);
      return [{ teacher_id: id, name: `教师${id}`, subject: '数学', is_head_teacher: false }];
    },
    getParentMessages: async () => []
  }, { logout: () => {}, openRoleHome: () => true });
  await page.onShow();
  assert.equal(page.data.selectedStudent.name, '孩子甲');
  assert.equal(page.data.teachers[0].name, '教师1');
  await page.selectStudent({ currentTarget: { dataset: { id: 3 } } });
  assert.equal(page.data.selectedStudent.class_info.name, '3班');
  assert.equal(page.data.teachers[0].name, '教师3');
  assert.deepEqual(seenStudentIds, [1, 3]);
});

test('家长关系页只呈现后端返回的关联学生', async () => {
  const page = loadPage('../../miniprogram/pages/v2-parent/home', {
    getCurrentUser: async () => ({ name: '家长乙', role: 'parent' }),
    getParentStudents: async () => [
      { student_id: 2, name: '仅关联的孩子', class_info: { grade: 3, name: '2班' } }
    ],
    getStudentTeachers: async () => [
      { teacher_id: 5, name: '任课教师', subject: '语文', is_head_teacher: true }
    ],
    getParentMessages: async () => []
  }, { logout: () => {}, openRoleHome: () => true });
  await page.onShow();
  assert.deepEqual(page.data.students.map((item) => item.name), ['仅关联的孩子']);
  assert.deepEqual(page.data.teachers.map((item) => item.name), ['任课教师']);
});

test('教师页展示同一教师的两个班级，不写死班级数据', async () => {
  const page = loadPage('../../miniprogram/pages/v2-teacher/home', {
    getCurrentUser: async () => ({ name: '王老师', role: 'teacher' }),
    getTeacherClasses: async () => [
      { class_info: { id: 1, grade: 3, name: '2班' }, subject: '数学', is_head_teacher: false },
      { class_info: { id: 2, grade: 3, name: '3班' }, subject: '数学', is_head_teacher: false }
    ],
    getTeacherMessages: async () => []
  }, { logout: () => {}, openRoleHome: () => true });
  await page.onShow();
  assert.deepEqual(page.data.classes.map((item) => item.class_info.name), ['2班', '3班']);
  assert.deepEqual(page.data.classes.map((item) => item.key), ['1:数学', '2:数学']);
});

test('网络失败显示可重试错误；退出清除 Token 并回登录页', async () => {
  let fail = true;
  const page = loadPage('../../miniprogram/pages/v2-teacher/home', {
    getCurrentUser: async () => ({ name: '王老师', role: 'teacher' }),
    getTeacherClasses: async () => {
      if (fail) throw new Error('网络连接失败，请重试。');
      return [];
    },
    getTeacherMessages: async () => []
  }, { logout: () => {}, openRoleHome: () => true });
  await page.onShow();
  assert.match(page.data.loadError, /网络连接失败/);
  fail = false;
  await page.loadPage();
  assert.equal(page.data.loadError, '');
  assert.deepEqual(page.data.classes, []);

  let cleared = false;
  let destination = '';
  mockModule(requestPath, { clearToken: () => { cleared = true; } });
  delete require.cache[sessionPath];
  global.wx = { reLaunch: ({ url }) => { destination = url; } };
  require(sessionPath).logout();
  assert.equal(cleared, true);
  assert.equal(destination, '/pages/login/login');
});
