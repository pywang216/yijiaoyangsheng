const STATUS_LABELS = {
  pending: '待处理',
  approved: '已同意',
  rejected: '已拒绝',
  waiting_parent: '待家长补充',
  processed: '已处理'
};

const PRIORITY_LABELS = { low: '低', medium: '中', high: '高' };
const EMOTION_LABELS = { normal: '情绪平稳', angry: '情绪较强' };

function formatTime(value) {
  return value ? value.replace('T', ' ').slice(0, 16) : '';
}

function displayMessage(message) {
  return {
    ...message,
    createTimeText: formatTime(message.create_time),
    statusText: STATUS_LABELS[message.status] || message.status,
    priorityText: PRIORITY_LABELS[message.priority] || '暂无',
    emotionText: EMOTION_LABELS[message.emotion] || '暂无分析',
    needTeacherText: message.need_teacher === true
      ? '需要教师处理'
      : (message.need_teacher === false ? '系统可处理' : '暂无分析')
  };
}

module.exports = { displayMessage, formatTime };
