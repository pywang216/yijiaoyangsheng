const { getMessageDetail, sendMessage } = require('../../utils/request');

const STATUS_LABELS = {
  pending: '待处理',
  approved: '已同意',
  rejected: '已拒绝',
  waiting_parent: '待家长补充',
  processed: '已处理'
};

Page({
  data: {
    parentId: '',
    studentName: '',
    message: '',
    messageId: null,
    detail: null,
    isSubmitting: false,
    isRefreshing: false,
    submitSuccess: false,
    submitError: '',
    detailError: ''
  },

  onParentIdInput(event) {
    this.setData({ parentId: event.detail.value });
  },

  onStudentNameInput(event) {
    this.setData({ studentName: event.detail.value });
  },

  onMessageInput(event) {
    this.setData({ message: event.detail.value });
  },

  async submitMessage() {
    const { parentId, studentName, message, isSubmitting } = this.data;
    if (isSubmitting) return;

    if (!parentId.trim() || !studentName.trim() || !message.trim()) {
      wx.showToast({ title: '请填写完整信息', icon: 'none' });
      return;
    }

    this.setData({ isSubmitting: true, submitSuccess: false, submitError: '' });
    wx.showLoading({ title: '正在提交' });

    try {
      const result = await sendMessage({
        parent_id: parentId.trim(),
        student_name: studentName.trim(),
        message: message.trim()
      });
      this.setData({
        message: '',
        messageId: result.message_id,
        detail: null,
        detailError: '',
        submitSuccess: true
      });
      wx.showToast({ title: '提交成功', icon: 'success' });
      await this.loadDetail(result.message_id);
    } catch (error) {
      if (!this.data.submitSuccess) {
        this.setData({ submitError: error.message });
        wx.showToast({ title: '提交失败', icon: 'none' });
      }
    } finally {
      wx.hideLoading();
      this.setData({ isSubmitting: false });
    }
  },

  async loadDetail(messageId) {
    try {
      const detail = await getMessageDetail(messageId);
      this.setData({
        detail: {
          ...detail,
          message: {
            ...detail.message,
            statusText: STATUS_LABELS[detail.message.status] || detail.message.status
          }
        },
        detailError: ''
      });
    } catch (error) {
      this.setData({ detailError: error.message });
    }
  },

  async refreshDetail() {
    const { messageId, isRefreshing } = this.data;
    if (!messageId || isRefreshing) return;

    this.setData({ isRefreshing: true, detailError: '' });
    wx.showLoading({ title: '正在刷新' });
    await this.loadDetail(messageId);
    wx.hideLoading();
    this.setData({ isRefreshing: false });
  }
});
