const {
  getCurrentUser,
  getTeacherClasses,
  getTeacherMessages,
  getDirectedMessageDetail,
  updateDirectedMessageStatus,
  createDirectedReply
} = require('../../utils/request');
const { displayMessage, formatTime } = require('../../utils/message-view');
const { logout, openRoleHome } = require('../../utils/session');

Page({
  data: {
    userName: '',
    classes: [],
    classFilters: [],
    selectedClassId: 0,
    messages: [],
    selectedMessageId: null,
    detail: null,
    replyContent: '',
    isLoading: false,
    isLoadingMessages: false,
    isLoadingDetail: false,
    isUpdating: false,
    loadError: '',
    messageError: '',
    detailError: '',
    actionError: '',
    actionSuccess: ''
  },

  onShow() {
    return this.loadPage();
  },

  async loadPage() {
    if (this.data.isLoading) return;
    this.setData({ isLoading: true, loadError: '' });
    try {
      const user = await getCurrentUser();
      if (user.role !== 'teacher') {
        if (!openRoleHome(user)) logout();
        return;
      }
      const assignments = await getTeacherClasses();
      const classFilters = [];
      const seen = new Set();
      assignments.forEach((item) => {
        const schoolClass = item.class_info;
        if (!seen.has(schoolClass.id)) {
          seen.add(schoolClass.id);
          classFilters.push({ id: schoolClass.id, label: `${schoolClass.grade}年级${schoolClass.name}` });
        }
      });
      const selectedClassId = seen.has(this.data.selectedClassId) ? this.data.selectedClassId : 0;
      this.setData({
        userName: user.name,
        classes: assignments.map((item) => ({
          ...item,
          key: `${item.class_info.id}:${item.subject}`
        })),
        classFilters,
        selectedClassId
      });
      await Promise.all([
        this.loadMessages(),
        this.data.selectedMessageId ? this.loadDetail(this.data.selectedMessageId) : Promise.resolve()
      ]);
    } catch (error) {
      if (error.statusCode !== 401) this.setData({ loadError: error.message });
    } finally {
      this.setData({ isLoading: false });
    }
  },

  selectClass(event) {
    const classId = Number(event.currentTarget.dataset.id);
    if (classId === this.data.selectedClassId) return;
    if (classId && !this.data.classFilters.some((item) => item.id === classId)) return;
    this.closeDetail();
    this.setData({ selectedClassId: classId, actionError: '', actionSuccess: '' });
    return this.loadMessages();
  },

  async loadMessages() {
    const requestId = (this.messageRequestId || 0) + 1;
    this.messageRequestId = requestId;
    this.setData({ isLoadingMessages: true, messageError: '' });
    try {
      const messages = await getTeacherMessages(this.data.selectedClassId || undefined);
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
    this.setData({ actionError: '', actionSuccess: '', replyContent: '' });
    return this.loadDetail(Number(event.currentTarget.dataset.id));
  },

  closeDetail() {
    this.detailRequestId = (this.detailRequestId || 0) + 1;
    this.setData({ selectedMessageId: null, detail: null, detailError: '', isLoadingDetail: false, replyContent: '' });
  },

  refreshDetail() {
    if (!this.data.selectedMessageId || this.data.isLoadingDetail) return;
    return Promise.all([
      this.loadDetail(this.data.selectedMessageId),
      this.loadMessages()
    ]);
  },

  async changeStatus(event) {
    if (this.data.isUpdating || !this.data.selectedMessageId) return;
    const status = event.currentTarget.dataset.status;
    const messageId = this.data.selectedMessageId;
    this.setData({ isUpdating: true, actionError: '', actionSuccess: '' });
    try {
      await updateDirectedMessageStatus(messageId, status);
      this.setData({ actionSuccess: '状态已更新。' });
      await Promise.all([this.loadMessages(), this.loadDetail(messageId)]);
    } catch (error) {
      if (error.statusCode !== 401) this.setData({ actionError: error.message });
    } finally {
      this.setData({ isUpdating: false });
    }
  },

  onReplyInput(event) {
    this.setData({ replyContent: event.detail.value });
  },

  async sendReply() {
    if (this.data.isUpdating || !this.data.selectedMessageId) return;
    const content = this.data.replyContent.trim();
    if (!content) {
      this.setData({ actionError: '请输入回复内容。', actionSuccess: '' });
      return;
    }
    const messageId = this.data.selectedMessageId;
    this.setData({ isUpdating: true, actionError: '', actionSuccess: '' });
    try {
      await createDirectedReply(messageId, content);
      this.setData({ replyContent: '', actionSuccess: '回复已发送。' });
      await Promise.all([this.loadMessages(), this.loadDetail(messageId)]);
    } catch (error) {
      if (error.statusCode !== 401) this.setData({ actionError: error.message });
    } finally {
      this.setData({ isUpdating: false });
    }
  },

  logout() {
    logout();
  }
});
