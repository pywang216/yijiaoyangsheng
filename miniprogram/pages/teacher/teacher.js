const {
  createReply,
  getMessageDetail,
  getMessageList,
  updateMessageStatus
} = require('../../utils/request');

const STATUS_LABELS = {
  pending: '待处理',
  approved: '已同意',
  rejected: '已拒绝',
  waiting_parent: '待家长补充',
  processed: '已处理'
};

const PRIORITY_LABELS = {
  low: '低优先级',
  medium: '中优先级',
  high: '高优先级'
};

const EMOTION_LABELS = {
  normal: '情绪平稳',
  angry: '情绪较强'
};

Page({
  data: {
    messages: [],
    isLoading: false,
    loadError: '',
    updatingId: null,
    activeReplyId: null,
    replyContent: '',
    lastVerifiedReplyMessageId: null
  },

  onShow() {
    this.loadMessages();
  },

  formatTime(value) {
    return value ? value.replace('T', ' ').slice(0, 16) : '';
  },

  formatMessage(message) {
    return {
      ...message,
      createTimeText: this.formatTime(message.create_time),
      statusText: STATUS_LABELS[message.status] || message.status,
      priorityText: PRIORITY_LABELS[message.priority] || '暂无分析',
      emotionText: EMOTION_LABELS[message.emotion] || '暂无分析',
      needTeacherText:
        typeof message.need_teacher === 'boolean'
          ? (message.need_teacher ? '需要教师处理' : '系统可处理')
          : '暂无分析',
      needTeacherClass:
        message.need_teacher === true
          ? 'need-teacher'
          : (message.need_teacher === false ? 'system-handled' : '')
    };
  },

  async loadMessages() {
    if (this.data.isLoading) return;

    this.setData({ isLoading: true, loadError: '' });
    wx.showLoading({ title: '正在加载' });
    try {
      const messages = await getMessageList();
      this.setData({ messages: messages.map((message) => this.formatMessage(message)) });
    } catch (error) {
      this.setData({ loadError: error.message });
    } finally {
      wx.hideLoading();
      this.setData({ isLoading: false });
    }
  },

  async changeStatus(event) {
    const { id, status } = event.currentTarget.dataset;
    if (this.data.updatingId) return;

    this.setData({ updatingId: id });
    wx.showLoading({ title: '正在更新' });
    try {
      await updateMessageStatus(id, status);
      wx.showToast({ title: '状态已更新', icon: 'success' });
      await this.loadMessages();
    } catch (error) {
      wx.showToast({ title: error.message || '更新失败', icon: 'none' });
    } finally {
      wx.hideLoading();
      this.setData({ updatingId: null });
    }
  },

  openReply(event) {
    this.setData({ activeReplyId: event.currentTarget.dataset.id, replyContent: '' });
  },

  closeReply() {
    this.setData({ activeReplyId: null, replyContent: '' });
  },

  onReplyInput(event) {
    this.setData({ replyContent: event.detail.value });
  },

  async submitReply(event) {
    const messageId = event.currentTarget.dataset.id;
    const content = this.data.replyContent.trim();
    if (!content) {
      wx.showToast({ title: '请输入回复内容', icon: 'none' });
      return;
    }
    if (this.data.updatingId) return;

    this.setData({ updatingId: messageId });
    wx.showLoading({ title: '正在发送' });
    let replyCreated = false;
    try {
      const reply = await createReply(messageId, content);
      replyCreated = true;
      const detail = await getMessageDetail(messageId);
      const replySaved = detail.replies.some((item) => item.id === reply.id);
      if (!replySaved) {
        throw new Error('回复已发送，但详情中暂未确认。');
      }
      await this.loadMessages();
      this.setData({ lastVerifiedReplyMessageId: messageId });
      wx.showToast({ title: '回复已发送', icon: 'success' });
      this.closeReply();
    } catch (error) {
      if (replyCreated) {
        this.closeReply();
      }
      wx.showToast({
        title: replyCreated ? '回复已保存，详情确认失败' : (error.message || '发送失败'),
        icon: 'none'
      });
    } finally {
      wx.hideLoading();
      this.setData({ updatingId: null });
    }
  }
});
