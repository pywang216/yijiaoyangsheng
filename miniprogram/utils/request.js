const { API_BASE_URL } = require('../config');

function request({ url, method = 'GET', data }) {
  return new Promise((resolve, reject) => {
    wx.request({
      url: `${API_BASE_URL}${url}`,
      method,
      data,
      header: {
        'content-type': 'application/json'
      },
      success(response) {
        if (response.statusCode >= 200 && response.statusCode < 300) {
          resolve(response.data);
          return;
        }

        const detail = response.data && response.data.detail;
        reject({
          message: typeof detail === 'string' ? detail : '请求未成功，请稍后重试。'
        });
      },
      fail() {
        reject({ message: '无法连接后端服务，请检查网络和服务状态。' });
      }
    });
  });
}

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
  sendMessage,
  getMessageList,
  getMessageDetail,
  updateMessageStatus,
  createReply
};
