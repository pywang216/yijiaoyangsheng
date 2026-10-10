const { getCurrentUser, getParentStudents, getStudentTeachers } = require('../../utils/request');
const { logout, openRoleHome } = require('../../utils/session');

Page({
  data: {
    userName: '',
    students: [],
    selectedStudentId: null,
    selectedStudent: null,
    teachers: [],
    isLoading: false,
    isLoadingTeachers: false,
    loadError: '',
    teacherError: ''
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
      this.setData({
        userName: user.name,
        students,
        selectedStudentId: selected ? selected.student_id : null,
        selectedStudent: selected,
        teachers: selected ? this.data.teachers : [],
        teacherError: ''
      });
      if (selected) await this.loadTeachers(selected.student_id);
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
      const teachers = await getStudentTeachers(studentId);
      if (requestId !== this.teacherRequestId) return;
      this.setData({
        teachers: teachers.map((item) => ({
          ...item,
          key: `${item.teacher_id}:${item.subject}`
        }))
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
    this.setData({ selectedStudentId: studentId, selectedStudent: selected });
    return this.loadTeachers(studentId);
  },

  retryTeachers() {
    if (this.data.selectedStudentId) return this.loadTeachers(this.data.selectedStudentId);
  },

  logout() {
    logout();
  }
});
