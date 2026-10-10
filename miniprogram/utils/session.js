const { clearToken } = require('./request');

function openRoleHome(user) {
  const path = user.role === 'parent'
    ? '/pages/v2-parent/home'
    : (user.role === 'teacher' ? '/pages/v2-teacher/home' : '');
  if (!path) return false;
  wx.reLaunch({ url: path });
  return true;
}

function logout() {
  clearToken();
  wx.reLaunch({ url: '/pages/login/login' });
}

module.exports = { openRoleHome, logout };
