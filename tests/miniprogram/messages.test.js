const assert = require('node:assert/strict');
const { test } = require('node:test');
const { readFileSync } = require('node:fs');

const requestPath = require.resolve('../../miniprogram/utils/request');
const sessionPath = require.resolve('../../miniprogram/utils/session');

function loadPage(path, requestApi) {
  require.cache[requestPath] = { id: requestPath, filename: requestPath, loaded: true, exports: requestApi };
  require.cache[sessionPath] = {
    id: sessionPath, filename: sessionPath, loaded: true,
    exports: { logout() {}, openRoleHome() { return true; } }
  };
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

const parentPath = '../../miniprogram/pages/v2-parent/home';
const teacherPath = '../../miniprogram/pages/v2-teacher/home';
const students = [
  { student_id: 1, name: '王强', class_info: { id: 2, grade: 3, name: '2班' } },
  { student_id: 2, name: '王小禾', class_info: { id: 3, grade: 3, name: '3班' } }
];
const assignments = [
  { class_info: { id: 2, grade: 3, name: '2班' }, subject: '数学', is_head_teacher: false },
  { class_info: { id: 3, grade: 3, name: '3班' }, subject: '数学', is_head_teacher: false }
];

function item(id, status = 'pending', classId = 2, teacherId = 8) {
  return {
    id, sender_user_id: 1, student_id: classId === 2 ? 1 : 2,
    student_name: classId === 2 ? '王强' : '王小禾',
    class_id: classId, class_name: classId === 2 ? '2班' : '3班',
    recipient_teacher_id: teacherId, recipient_teacher_name: '王老师',
    message: '请老师关注孩子的学习情况。', status,
    create_time: '2026-10-10T10:00:00', priority: 'medium',
    summary: '家长希望教师关注学习情况', emotion: 'normal', need_teacher: true
  };
}

test('切换孩子立即清除原教师，再加载新班级任课教师', async () => {
  let finishSecond;
  const page = loadPage(parentPath, {
    getCurrentUser: async () => ({ name: '王强父亲', role: 'parent' }),
    getParentStudents: async () => students,
    getStudentTeachers: (id) => id === 1
      ? Promise.resolve([{ teacher_id: 8, name: '王老师', subject: '数学' }])
      : new Promise((resolve) => { finishSecond = resolve; }),
    getParentMessages: async () => []
  });
  await page.onShow();
  page.selectTeacher({ currentTarget: { dataset: { key: '8:数学' } } });
  const switching = page.selectStudent({ currentTarget: { dataset: { id: 2 } } });
  assert.equal(page.data.selectedTeacherId, null);
  assert.deepEqual(page.data.teachers, []);
  finishSecond([{ teacher_id: 9, name: '陈老师', subject: '语文', is_head_teacher: true }]);
  await switching;
  assert.deepEqual(page.data.teachers.map((teacher) => teacher.name), ['陈老师']);
  assert.equal(page.data.selectedStudent.class_info.name, '3班');
});

test('家长选择王老师发送留言，只提交三个字段，成功后刷新本人列表和详情', async () => {
  const sent = [];
  const record = item(21);
  const page = loadPage(parentPath, {
    getCurrentUser: async () => ({ name: '王强父亲', role: 'parent' }),
    getParentStudents: async () => students,
    getStudentTeachers: async () => [{ teacher_id: 8, name: '王老师', subject: '数学' }],
    getParentMessages: async () => sent.length ? [record] : [],
    sendDirectedMessage: async (payload) => { sent.push(payload); return record; },
    getDirectedMessageDetail: async () => ({ message: record, ai_result: null, auto_reply: null, replies: [] })
  });
  await page.onShow();
  page.selectTeacher({ currentTarget: { dataset: { key: '8:数学' } } });
  page.onMessageInput({ detail: { value: '  请老师关注孩子的学习情况。  ' } });
  await page.sendMessage();
  assert.deepEqual(sent, [{ student_id: 1, recipient_teacher_id: 8, message: '请老师关注孩子的学习情况。' }]);
  assert.equal(page.data.messages[0].id, 21);
  assert.equal(page.data.detail.message.statusText, '待处理');
  assert.equal(page.data.message, '');
});

test('未选择教师或留言为空时不发送', async () => {
  let sent = 0;
  const page = loadPage(parentPath, {
    getCurrentUser: async () => ({ name: '家长', role: 'parent' }),
    getParentStudents: async () => students,
    getStudentTeachers: async () => [{ teacher_id: 8, name: '王老师', subject: '数学' }],
    getParentMessages: async () => [],
    sendDirectedMessage: async () => { sent += 1; }
  });
  await page.onShow();
  page.setData({ message: '请老师关注' });
  await page.sendMessage();
  assert.match(page.data.sendError, /选择孩子和接收教师/);
  page.selectTeacher({ currentTarget: { dataset: { key: '8:数学' } } });
  page.setData({ message: '  ' });
  await page.sendMessage();
  assert.match(page.data.sendError, /请输入留言/);
  assert.equal(sent, 0);
});

test('教师收件箱使用指定教师接口，并可筛选两个班级', async () => {
  const calls = [];
  const records = [item(1), item(2, 'pending', 3)];
  const page = loadPage(teacherPath, {
    getCurrentUser: async () => ({ name: '王老师', role: 'teacher' }),
    getTeacherClasses: async () => assignments,
    getTeacherMessages: async (classId) => {
      calls.push(classId);
      return classId ? records.filter((message) => message.class_id === classId) : records;
    }
  });
  await page.onShow();
  assert.deepEqual(page.data.classFilters.map((entry) => entry.id), [2, 3]);
  assert.deepEqual(page.data.messages.map((message) => message.id), [1, 2]);
  await page.selectClass({ currentTarget: { dataset: { id: 2 } } });
  assert.deepEqual(page.data.messages.map((message) => message.id), [1]);
  await page.selectClass({ currentTarget: { dataset: { id: 3 } } });
  assert.deepEqual(page.data.messages.map((message) => message.id), [2]);
  assert.deepEqual(calls, [undefined, 2, 3]);
});

test('教师回复 pending 后刷新为已处理，家长刷新可见教师回复', async () => {
  const record = item(31);
  const replies = [];
  const api = {
    getCurrentUser: async () => ({ name: '王老师', role: 'teacher' }),
    getTeacherClasses: async () => assignments,
    getTeacherMessages: async () => [record],
    getDirectedMessageDetail: async () => ({ message: { ...record }, ai_result: null, auto_reply: null, replies: [...replies] }),
    createDirectedReply: async (_, content) => {
      replies.push({ id: 1, message_id: record.id, content, create_time: '2026-10-10T11:00:00' });
      if (record.status === 'pending') record.status = 'processed';
      return replies[0];
    }
  };
  const teacher = loadPage(teacherPath, api);
  await teacher.onShow();
  await teacher.openDetail({ currentTarget: { dataset: { id: 31 } } });
  teacher.onReplyInput({ detail: { value: '已收到，我会关注。' } });
  await teacher.sendReply();
  assert.equal(teacher.data.messages[0].statusText, '已处理');
  assert.equal(teacher.data.detail.message.statusText, '已处理');
  assert.equal(teacher.data.detail.replies[0].content, '已收到，我会关注。');

  const parent = loadPage(parentPath, {
    ...api,
    getCurrentUser: async () => ({ name: '王强父亲', role: 'parent' }),
    getParentStudents: async () => students,
    getStudentTeachers: async () => [{ teacher_id: 8, name: '王老师', subject: '数学' }],
    getParentMessages: async () => [record]
  });
  await parent.onShow();
  await parent.openDetail({ currentTarget: { dataset: { id: 31 } } });
  await parent.refreshDetail();
  assert.equal(parent.data.detail.message.statusText, '已处理');
  assert.deepEqual(parent.data.detail.replies.map((reply) => reply.content), ['已收到，我会关注。']);
});

test('教师对已同意、已拒绝、待家长补充留言回复，不覆盖原状态', async () => {
  for (const status of ['approved', 'rejected', 'waiting_parent']) {
    const record = item(40, status);
    const page = loadPage(teacherPath, {
      getCurrentUser: async () => ({ name: '王老师', role: 'teacher' }),
      getTeacherClasses: async () => assignments,
      getTeacherMessages: async () => [record],
      getDirectedMessageDetail: async () => ({ message: { ...record }, ai_result: null, auto_reply: null, replies: [] }),
      createDirectedReply: async () => ({ id: 1, content: '已回复' })
    });
    await page.onShow();
    await page.openDetail({ currentTarget: { dataset: { id: 40 } } });
    page.setData({ replyContent: '已回复' });
    await page.sendReply();
    assert.equal(page.data.messages[0].status, status);
    assert.equal(page.data.detail.message.status, status);
  }
});

test('家长主动刷新处理结果时，详情和列表状态一起更新', async () => {
  const record = item(45);
  const page = loadPage(parentPath, {
    getCurrentUser: async () => ({ name: '王强父亲', role: 'parent' }),
    getParentStudents: async () => students,
    getStudentTeachers: async () => [{ teacher_id: 8, name: '王老师', subject: '数学' }],
    getParentMessages: async () => [{ ...record }],
    getDirectedMessageDetail: async () => ({ message: { ...record }, ai_result: null, auto_reply: null, replies: [] })
  });
  await page.onShow();
  await page.openDetail({ currentTarget: { dataset: { id: 45 } } });
  assert.equal(page.data.messages[0].statusText, '待处理');
  record.status = 'processed';
  await page.refreshDetail();
  assert.equal(page.data.messages[0].statusText, '已处理');
  assert.equal(page.data.detail.message.statusText, '已处理');
});

test('状态修改后重新读取列表与详情，页面没有手动 processed 按钮', async () => {
  const record = item(51);
  const page = loadPage(teacherPath, {
    getCurrentUser: async () => ({ name: '王老师', role: 'teacher' }),
    getTeacherClasses: async () => assignments,
    getTeacherMessages: async () => [record],
    getDirectedMessageDetail: async () => ({ message: { ...record }, ai_result: null, auto_reply: null, replies: [] }),
    updateDirectedMessageStatus: async (_, status) => { record.status = status; return record; }
  });
  await page.onShow();
  await page.openDetail({ currentTarget: { dataset: { id: 51 } } });
  await page.changeStatus({ currentTarget: { dataset: { status: 'approved' } } });
  assert.equal(page.data.messages[0].statusText, '已同意');
  assert.equal(page.data.detail.message.statusText, '已同意');
  const wxml = readFileSync(require.resolve('../../miniprogram/pages/v2-teacher/home.wxml'), 'utf8');
  assert.doesNotMatch(wxml, /data-status="processed"/);
});

test('网络失败有错误和重试；发送中的重复点击只创建一条留言', async () => {
  let fail = true;
  let sends = 0;
  let finishSend;
  const page = loadPage(parentPath, {
    getCurrentUser: async () => ({ name: '王强父亲', role: 'parent' }),
    getParentStudents: async () => students,
    getStudentTeachers: async () => [{ teacher_id: 8, name: '王老师', subject: '数学' }],
    getParentMessages: async () => {
      if (fail) throw new Error('网络连接失败，请重试。');
      return [item(61)];
    },
    sendDirectedMessage: () => {
      sends += 1;
      return new Promise((resolve) => { finishSend = resolve; });
    },
    getDirectedMessageDetail: async () => ({ message: item(61), ai_result: null, auto_reply: null, replies: [] })
  });
  await page.onShow();
  assert.match(page.data.messageError, /网络连接失败/);
  fail = false;
  await page.loadMessages();
  assert.equal(page.data.messageError, '');
  page.selectTeacher({ currentTarget: { dataset: { key: '8:数学' } } });
  page.setData({ message: '请老师关注' });
  const first = page.sendMessage();
  await page.sendMessage();
  assert.equal(sends, 1);
  finishSend(item(61));
  await first;
  assert.equal(page.data.messages.length, 1);
});

test('连续刷新留言列表时只采用最后一次请求结果', async () => {
  let finishOld;
  let requests = 0;
  const page = loadPage(parentPath, {
    getParentMessages: () => {
      requests += 1;
      return requests === 1
        ? new Promise((resolve) => { finishOld = resolve; })
        : Promise.resolve([item(72)]);
    }
  });
  const oldRequest = page.loadMessages();
  await page.loadMessages();
  finishOld([item(71)]);
  await oldRequest;
  assert.deepEqual(page.data.messages.map((message) => message.id), [72]);
});
