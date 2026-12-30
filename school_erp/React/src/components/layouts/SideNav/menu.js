import { LuClipboardList, LuFileText, LuLayoutPanelLeft, LuMonitorDot, LuPictureInPicture2, LuShieldCheck, LuSquareUserRound } from 'react-icons/lu';
export const menuItemsData = [{
  key: 'Overview',
  label: 'Overview',
  isTitle: true
}, {
  key: 'Dashboard',
  label: 'Dashboard',
  icon: LuLayoutPanelLeft,
  href: '/portal/dashboard'
}, {
  key: 'Academics',
  label: 'Academics',
  icon: LuMonitorDot,
  children: [{
    key: 'StudentsMenu',
    label: 'Students',
    href: '#',
    children: [{
      key: 'Students',
      label: 'Student List',
      href: '/portal/students'
    }, {
      key: 'StudentRollManagement',
      label: 'Roll Management',
      href: '/portal/students?tab=roll'
    }]
  }, {
    key: 'AcademicAttendance',
    label: 'Attendance',
    href: '#',
    children: [{
      key: 'AcademicAttendanceEntry',
      label: 'Attendance Entry',
      href: '/portal/attendance'
    }, {
      key: 'AcademicAttendanceReport',
      label: 'Attendance Report',
      href: '/portal/attendance-report'
    }]
  }, {
    key: 'ClassRoutine',
    label: 'Class Routine',
    href: '/portal/class-routine'
  }, {
    key: 'Classes',
    label: 'Classes',
    href: '/portal/class'
  }, {
    key: 'Sections',
    label: 'Sections',
    href: '/portal/section'
  }, {
    key: 'Subjects',
    label: 'Subjects',
    href: '/portal/subject'
  }, {
    key: 'Teachers',
    label: 'Teachers',
    href: '/portal/teachers'
  }, {
    key: 'Class Teachers',
    label: 'Class Teachers',
    href: '/portal/class-teachers'
  }, {
    key: 'Classrooms',
    label: 'Classrooms',
    href: '/portal/classroom'
  }, {
    key: 'Holidays',
    label: 'Holidays',
    href: '/portal/holidays'
  }, {
    key: 'Weekly Holidays',
    label: 'Weekly Holidays',
    href: '/portal/weekly-holidays'
  }]
}, {
  key: 'Homework',
  label: 'Homework',
  icon: LuFileText,
  children: [{
    key: 'Syllabus',
    label: 'Syllabus',
    href: '/portal/syllabus'
  }, {
    key: 'HomeworkMenu',
    label: 'Homework',
    href: '#',
    children: [{
      key: 'HomeworkList',
      label: 'Homework List',
      href: '/portal/homework'
    }, {
      key: 'HomeworkCreate',
      label: 'Create Homework',
      href: '/portal/homework/create',
      permissionAction: 'create'
    }, {
      key: 'HomeworkSubmissions',
      label: 'Submissions',
      href: '/portal/homework/submissions'
    }]
  }, {
    key: 'AssignmentMenu',
    label: 'Assignment',
    href: '#',
    children: [{
      key: 'AssignmentList',
      label: 'Assignment List',
      href: '/portal/assignment'
    }, {
      key: 'AssignmentCreate',
      label: 'Create Assignment',
      href: '/portal/assignment/create',
      permissionAction: 'create'
    }, {
      key: 'AssignmentSubmissions',
      label: 'Submissions',
      href: '/portal/assignment/submissions'
    }]
  }]
}, {
  key: 'Exam',
  label: 'Exam',
  icon: LuClipboardList,
  children: [{
    key: 'ExamTypes',
    label: 'Exam Types',
    href: '/portal/exam/types'
  }, {
    key: 'GradeScales',
    label: 'Grade Scales',
    href: '/portal/exam/grade-scales'
  }, {
    key: 'ExamList',
    label: 'Exams',
    href: '/portal/exam/exams'
  }, {
    key: 'ExamMarks',
    label: 'Marks Entry',
    href: '/portal/exam/marks',
    permissionAction: 'edit'
  }, {
    key: 'ExamResults',
    label: 'Results',
    href: '/portal/exam/results'
  }, {
    key: 'ExamRankings',
    label: 'Merit Ranking',
    href: '/portal/exam/rankings'
  }, {
    key: 'ExamPromotions',
    label: 'Promotions',
    href: '/portal/exam/promotions'
  }, {
    key: 'ExamAnalytics',
    label: 'Analytics',
    href: '/portal/exam/analytics'
  }, {
    key: 'ExamAuditLogs',
    label: 'Audit Logs',
    href: '/portal/exam/audit-logs'
  }]
}, {
  key: 'LiveClasses',
  label: 'Live Classes',
  icon: LuPictureInPicture2,
  children: [{
    key: 'Live Class Settings',
    label: 'Live Class Settings',
    href: '/portal/live-class'
  }, {
    key: 'SpecialClasses',
    label: 'Special Classes',
    href: '/portal/special-classes'
  }, {
    key: 'Special Classes Settings',
    label: 'Special Classes Settings',
    href: '/portal/special-classes-setting'
  }]
}, {
  key: 'NoticesMenu',
  label: 'Notices',
  icon: LuFileText,
  children: [{
    key: 'Notices',
    label: 'Notices',
    href: '/portal/notices'
  }]
  }, {
    key: 'ProgressNotes',
    label: 'Progress Notes',
    href: '/portal/reports/progress'
  }, {
    key: 'DailyReports',
    label: 'Daily Reports',
    href: '/portal/reports/daily'

}, {
  key: 'HRFinance',
  label: 'HR & Finance',
  icon: LuSquareUserRound,
  children: [{
    key: 'Staff List',
    label: 'Staff List',
    href: '/portal/employee'
  }, {
    key: 'Departments',
    label: 'Departments',
    href: '/portal/department'
  }, {
    key: 'Designation',
    label: 'Designations',
    href: '/portal/designation'
  }, {
    key: 'Staff Holidays',
    label: 'Staff Holidays',
    href: '/portal/staff-holidays'
  }, {
    key: 'Leave Management',
    label: 'Leave Management',
    href: '#',
    children: [{
      key: 'Employee Leave',
      label: 'Employee Leave',
      href: '/portal/leave-employee'
    }, {
      key: 'Add Leave (Employee)',
      label: 'Create Employee Leave',
      href: '/portal/create-leave-employee',
      permissionAction: 'create'
    }, {
      key: 'Admin Leave',
      label: 'Admin Leave',
      href: '/portal/leave'
    }, {
      key: 'Add Leave (Admin)',
      label: 'Create Admin Leave',
      href: '/portal/create-leave',
      permissionAction: 'create'
    }]
  }, {
    key: 'Staff Attendance',
    label: 'Staff Attendance',
    href: '#',
    children: [{
      key: 'Attendance Entry',
      label: 'Attendance Entry',
      href: '/portal/staff-attendance'
    }, {
      key: 'Attendance Summary',
      label: 'Attendance Summary',
      href: '/portal/staff-attendance-main'
    }]
  }, {
    key: 'StudentAccounts',
    label: 'Student Accounts',
    icon: LuSquareUserRound,
    href: '#',
    children: [{
      key: 'Fee Management',
      label: 'Fee Management',
      href: '/portal/accounts/fees'
    }]
  }, {
    key: 'Accounts',
    label: 'Accounts',
    href: '#',
    children: [{
      key: 'Financial Reports',
      label: 'Financial Reports',
      href: '/portal/accounts/reports'
    }, {
      key: 'Estimates',
      label: 'Estimates',
      href: '/portal/sales-estimates'
    }, {
      key: 'Payments',
      label: 'Payments',
      href: '/portal/sales-payments'
    }, {
      key: 'Expenses',
      label: 'Expenses',
      href: '/portal/sales-expenses'
    }]
  }, {
    key: 'Payroll',
    label: 'Payroll',
    href: '#',
    children: [{
      key: 'Staff Salary',
      label: 'Staff Salary',
      href: '/portal/payroll-employee-salary'
    }, {
      key: 'Payslip',
      label: 'Payslip',
      href: '/portal/payroll-payslip'
    }, {
      key: 'Create Payslip',
      label: 'Create Payslip',
      href: '/portal/create-payslip',
      permissionAction: 'create'
    }]
  }]
}, {
  key: 'Settings',
  label: 'Settings',
  icon: LuShieldCheck,
  children: [{
    key: 'MyProfile',
    label: 'My Profile',
    href: '/portal/profile'
  }, {
    key: 'ChangePassword',
    label: 'Change Password',
    href: '/portal/change-password'
  }, {
    key: 'Roles',
    label: 'Roles',
    href: '/portal/roles'
  }]
}];
