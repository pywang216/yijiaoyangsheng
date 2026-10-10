const {
  getCurrentUser,
  getParentStudents,
  getStudentTeachers,
  sendDirectedMessage,
  getParentMessages,
  getDirectedMessageDetail
} = require('../../utils/request');
const { displayMessage, formatTime } = require('../../utils/message-view');
const { logout, openRoleHome } = require('../../utils/session');

function parentDisplayName(students, fallbackName) {
  if (students.length === 0) return fallbackName;
  const relation = students[0].relation;
  const title = relation && students.every((item) => item.relation === relation)
    ? relation : '家长';
  return `${students.map((item) => item.name).join('/')}${title}`;
}

Page({
  data: {
    userName: '',
    students: [],
    selectedStudentId: null,
    selectedStudent: null,
    teachers: [],
    selectedTeacherKey: '',
    selectedTeacherId: null,
    message: '',
    messages: [],
    selectedMessageId: null,
    detail: null,
    isLoading: false,
    isLoadingTeachers: false,
    isLoadingMessages: false,
    isLoadingDetail: false,
    isSending: false,
    loadError: '',
    teacherError: '',
    messageError: '',
    detailError: '',
    sendError: '',
    sendSuccess: ''
  },

  onShow() {
    return this.loadPage();
  },

  async loadPage() {
    if (this.data.isLoading) return;
    this.setData({ isLoading: true, loadError: '' });
    try {
      const user = await getCurrentUser();
      if (user.role !== 'parent') {
        if (!openRoleHome(user)) logout();
        return;
      }
      const students = await getParentStudents();
      const selected = students.find(
        (item) => item.student_id === this.data.selectedStudentId
      ) || students[0] || null;
      const changed = (selected ? selected.student_id : null) !== this.data.selectedStudentId;
      this.setData({
        userName: parentDisplayName(students, user.name),
        students,
        selectedStudentId: selected ? selected.student_id : null,
        selectedStudent: selected,
        teachers: changed ? [] : this.data.teachers,
        selectedTeacherKey: changed ? '' : this.data.selectedTeacherKey,
        selectedTeacherId: changed ? null : this.data.selectedTeacherId,
        teacherError: ''
      });
      await Promise.all([
        selected ? this.loadTeachers(selected.student_id) : Promise.resolve(),
        this.loadMessages()
      ]);
    } catch (error) {
      if (error.statusCode !== 401) this.setData({ loadError: error.message });
    } finally {
      this.setData({ isLoading: false });
    }
  },

  async loadTeachers(studentId) {
    const requestId = (this.teacherRequestId || 0) + 1;
    this.teacherRequestId = requestId;
    this.setData({ isLoadingTeachers: true, teacherError: '', teachers: [] });
    try {
      const teachers = (await getStudentTeachers(studentId)).map((item) => ({
        ...item,
        key: `${item.teacher_id}:${item.subject}`
      }));
      if (requestId !== this.teacherRequestId) return;
      const selected = teachers.find((item) => item.key === this.data.selectedTeacherKey);
      this.setData({
        teachers,
        selectedTeacherKey: selected ? selected.key : '',
        selectedTeacherId: selected ? selected.teacher_id : null
      });
    } catch (error) {
      if (requestId === this.teacherRequestId && error.statusCode !== 401) {
        this.setData({ teacherError: error.message });
      }
    } finally {
      if (requestId === this.teacherRequestId) this.setData({ isLoadingTeachers: false });
    }
  },

  selectStudent(event) {
    const studentId = Number(event.currentTarget.dataset.id);
    const selected = this.data.students.find((item) => item.student_id === studentId);
    if (!selected || studentId === this.data.selectedStudentId) return;
    this.setData({
      selectedStudentId: studentId,
      selectedStudent: selected,
      selectedTeacherKey: '',
      selectedTeacherId: null,
      sendError: ''
    });
    return this.loadTeachers(studentId);
  },

  selectTeacher(event) {
    const selected = this.data.teachers.find((item) => item.key === event.currentTarget.dataset.key);
    if (selected) {
      this.setData({ selectedTeacherKey: selected.key, selectedTeacherId: selected.teacher_id, sendError: '' });
    }
  },

  onMessageInput(event) {
    this.setData({ message: event.detail.value });
  },

  async sendMessage() {
    if (this.data.isSending) return;
    const content = this.data.message.trim();
    if (!this.data.selectedStudentId || !this.data.selectedTeacherId || this.data.isLoadingTeachers) {
      this.setData({ sendError: '请先选择孩子和接收教师。', sendSuccess: '' });
      return;
    }
    if (!content) {
      this.setData({ sendError: '请输入留言内容。', sendSuccess: '' });
      return;
    }
    this.setData({ isSending: true, sendError: '', sendSuccess: '' });
    try {
      const result = await sendDirectedMessage({
        student_id: this.data.selectedStudentId,
        recipient_teacher_id: this.data.selectedTeacherId,
        message: content
      });
      this.setData({ message: '', sendSuccess: '留言已发送，可在下方查看处理结果。' });
      await Promise.all([this.loadMessages(), this.loadDetail(result.id)]);
    } catch (error) {
      if (error.statusCode !== 401) this.setData({ sendError: error.message });
    } finally {
      this.setData({ isSending: false });
    }
  },

  async loadMessages() {
    const requestId = (this.messageRequestId || 0) + 1;
    this.messageRequestId = requestId;
    this.setData({ isLoadingMessages: true, messageError: '' });
    try {
      const messages = await getParentMessages();
      if (requestId === this.messageRequestId) {
        this.setData({ messages: messages.map(displayMessage) });
      }
    } catch (error) {
      if (requestId === this.messageRequestId && error.statusCode !== 401) {
        this.setData({ messageError: error.message });
      }
    } finally {
      if (requestId === this.messageRequestId) this.setData({ isLoadingMessages: false });
    }
  },

  async loadDetail(messageId) {
    const requestId = (this.detailRequestId || 0) + 1;
    this.detailRequestId = requestId;
    this.setData({ selectedMessageId: messageId, detail: null, isLoadingDetail: true, detailError: '' });
    try {
      const detail = await getDirectedMessageDetail(messageId);
      if (requestId !== this.detailRequestId) return;
      this.setData({
        detail: {
          ...detail,
          message: displayMessage(detail.message),
          replies: detail.replies.map((item) => ({ ...item, createTimeText: formatTime(item.create_time) }))
        }
      });
    } catch (error) {
      if (requestId === this.detailRequestId && error.statusCode !== 401) {
        this.setData({ detailError: error.message });
      }
    } finally {
      if (requestId === this.detailRequestId) this.setData({ isLoadingDetail: false });
    }
  },

  openDetail(event) {
    return this.loadDetail(Number(event.currentTarget.dataset.id));
  },

  refreshDetail() {
    if (!this.data.selectedMessageId || this.data.isLoadingDetail) return;
    return Promise.all([
      this.loadDetail(this.data.selectedMessageId),
      this.loadMessages()
    ]);
  },

  closeDetail() {
    this.detailRequestId = (this.detailRequestId || 0) + 1;
    this.setData({ selectedMessageId: null, detail: null, detailError: '', isLoadingDetail: false });
  },

  retryTeachers() {
    if (this.data.selectedStudentId) return this.loadTeachers(this.data.selectedStudentId);
  },

  logout() {
    logout();
  }
});
