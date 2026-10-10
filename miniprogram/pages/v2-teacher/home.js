const { getCurrentUser, getTeacherClasses } = require('../../utils/request');
const { logout, openRoleHome } = require('../../utils/session');

Page({
  data: {
    userName: '',
    classes: [],
    isLoading: false,
    loadError: ''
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
      this.setData({
        userName: user.name,
        classes: assignments.map((item) => ({
          ...item,
          key: `${item.class_info.id}:${item.subject}`
        }))
      });
    } catch (error) {
      if (error.statusCode !== 401) this.setData({ loadError: error.message });
    } finally {
      this.setData({ isLoading: false });
    }
  },

  logout() {
    logout();
  }
});
