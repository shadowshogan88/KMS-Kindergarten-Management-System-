import { lazy } from 'react';
import { Navigate } from 'react-router';

// admin Ecommerce

const Cart = lazy(() => import('@/app/(admin)/(app)/(ecommerce)/cart'));
const Checkout = lazy(() => import('@/app/(admin)/(app)/(ecommerce)/checkout'));
const OrderOverview = lazy(() => import('@/app/(admin)/(app)/(ecommerce)/order-overview'));
const Orders = lazy(() => import('@/app/(admin)/(app)/(ecommerce)/orders'));
const ProductCreate = lazy(() => import('@/app/(admin)/(app)/(ecommerce)/product-create'));
const ProductGrid = lazy(() => import('@/app/(admin)/(app)/(ecommerce)/product-grid'));
const ProductList = lazy(() => import('@/app/(admin)/(app)/(ecommerce)/product-list'));
const ProductOverview = lazy(() => import('@/app/(admin)/(app)/(ecommerce)/product-overview'));
const Sellers = lazy(() => import('@/app/(admin)/(app)/(ecommerce)/sellers'));

// admin Hr

const Attendances = lazy(() => import('@/app/(admin)/(app)/(hr)/attendance'));
const AttemdanceMain = lazy(() => import('@/app/(admin)/(app)/(hr)/attendance-main'));
const CreateLeave = lazy(() => import('@/app/(admin)/(app)/(hr)/create-leave'));
const CreateLeaveEmployee = lazy(() => import('@/app/(admin)/(app)/(hr)/create-leave-employee'));
const CreatePayslip = lazy(() => import('@/app/(admin)/(app)/(hr)/create-payslip'));
const Department = lazy(() => import('@/app/(admin)/(app)/(hr)/department'));
const Employee = lazy(() => import('@/app/(admin)/(app)/(hr)/employee'));
const Holidays = lazy(() => import('@/app/(admin)/(app)/(hr)/holidays'));
const Leave = lazy(() => import('@/app/(admin)/(app)/(hr)/leave'));
const LeaveEmployee = lazy(() => import('@/app/(admin)/(app)/(hr)/leave-employee'));
const PayrollEmplyoeeSalary = lazy(() => import('@/app/(admin)/(app)/(hr)/payroll-employee-salary'));
const PayRollSlip = lazy(() => import('@/app/(admin)/(app)/(hr)/payroll-payslip'));
const SalesEstimate = lazy(() => import('@/app/(admin)/(app)/(hr)/sales-estimates'));
const SalesExpense = lazy(() => import('@/app/(admin)/(app)/(hr)/sales-expenses'));
const SalePayment = lazy(() => import('@/app/(admin)/(app)/(hr)/sales-payments'));

// admin invoice

const InvoiceAddNew = lazy(() => import('@/app/(admin)/(app)/(invoice)/add-new'));
const InvoiceList = lazy(() => import('@/app/(admin)/(app)/(invoice)/list'));
const InvoiceOverview = lazy(() => import('@/app/(admin)/(app)/(invoice)/overview'));

// USers

const UserGrid = lazy(() => import('@/app/(admin)/(app)/(users)/users-grid'));
const UserList = lazy(() => import('@/app/(admin)/(app)/(users)/users-list'));
const Calender = lazy(() => import('@/app/(admin)/(app)/calendar'));
const Chat = lazy(() => import('@/app/(admin)/(app)/chat'));
const MailBox = lazy(() => import('@/app/(admin)/(app)/mailbox'));
const Notes = lazy(() => import('@/app/(admin)/(app)/notes'));

// dashboard
const Analytics = lazy(() => import('@/app/(admin)/(dashboards)/analytics'));
const Email = lazy(() => import('@/app/(admin)/(dashboards)/email'));
const Hr = lazy(() => import('@/app/(admin)/(dashboards)/hr'));
const Ecommerce = lazy(() => import('@/app/(admin)/(dashboards)/index'));

// portal
const PortalDashboard = lazy(() => import('@/app/(portal)/dashboard'));
const PortalProfile = lazy(() => import('@/app/(portal)/profile'));
const PortalChangePassword = lazy(() => import('@/app/(portal)/change-password'));
const PortalLogout = lazy(() => import('@/app/(portal)/logout'));
const PortalDepartment = lazy(() => import('@/app/(portal)/department'));
const PortalClass = lazy(() => import('@/app/(portal)/class'));
const PortalSection = lazy(() => import('@/app/(portal)/section'));
const PortalSubject = lazy(() => import('@/app/(portal)/subject'));
const PortalClassroom = lazy(() => import('@/app/(portal)/classroom'));
const PortalDesignation = lazy(() => import('@/app/(portal)/designation'));
const PortalSubjectTeachers = lazy(() => import('@/app/(portal)/subject-teachers'));
const PortalTeachers = lazy(() => import('@/app/(portal)/teachers'));
const PortalClassTeachers = lazy(() => import('@/app/(portal)/class-teachers'));
const PortalHolidays = lazy(() => import('@/app/(portal)/holidays'));
const PortalWeeklyHolidays = lazy(() => import('@/app/(portal)/weekly-holidays'));
const PortalClassRoutine = lazy(() => import('@/app/(portal)/class-routine'));
const PortalLiveClass = lazy(() => import('@/app/(portal)/live-class'));
const PortalNotices = lazy(() => import('@/app/(portal)/notices'));
const PortalNotifications = lazy(() => import('@/app/(portal)/notifications'));
const PortalNoticeDetail = lazy(() => import('@/app/(portal)/notices/detail'));
const PortalRoles = lazy(() => import('@/app/(portal)/roles'));
const PortalRolePermissions = lazy(() => import('@/app/(portal)/roles/permissions'));
const PortalSyllabus = lazy(() => import('@/app/(portal)/syllabus'));
const PortalSyllabusDetail = lazy(() => import('@/app/(portal)/syllabus/detail'));
const PortalSpecialClasses = lazy(() => import('@/app/(portal)/special-classes'));
const PortalSpecialClassesSetting = lazy(() => import('@/app/(portal)/special-classes-setting'));
const PortalStudents = lazy(() => import('@/app/(portal)/students'));
const PortalAcademicAttendance = lazy(() => import('@/app/(portal)/attendance'));
const PortalAcademicAttendanceReport = lazy(() => import('@/app/(portal)/attendance-report'));
const PortalExams = lazy(() => import('@/app/(portal)/exam/exams'));
const PortalExamTypes = lazy(() => import('@/app/(portal)/exam/types'));
const PortalGradeScales = lazy(() => import('@/app/(portal)/exam/grade-scales'));
const PortalExamMarks = lazy(() => import('@/app/(portal)/exam/marks'));
const PortalExamResults = lazy(() => import('@/app/(portal)/exam/results'));
const PortalExamRankings = lazy(() => import('@/app/(portal)/exam/rankings'));
const PortalExamPromotions = lazy(() => import('@/app/(portal)/exam/promotions'));
const PortalExamAnalytics = lazy(() => import('@/app/(portal)/exam/analytics'));
const PortalExamAuditLogs = lazy(() => import('@/app/(portal)/exam/audit-logs'));
const PortalHomework = lazy(() => import('@/app/(portal)/homework'));
const PortalHomeworkCreate = lazy(() => import('@/app/(portal)/homework/create'));
const PortalHomeworkSubmissions = lazy(() => import('@/app/(portal)/homework/submissions'));
const PortalHomeworkSubmit = lazy(() => import('@/app/(portal)/homework/submit'));
const PortalHomeworkSubmissionDetail = lazy(() => import('@/app/(portal)/homework/submissions/detail'));
const PortalAssignment = lazy(() => import('@/app/(portal)/assignment'));
const PortalAssignmentCreate = lazy(() => import('@/app/(portal)/assignment/create'));
const PortalAssignmentSubmissions = lazy(() => import('@/app/(portal)/assignment/submissions'));

const PortalProgressNotes = lazy(() => import('@/app/(portal)/reports/progress'));
const PortalDailyReports = lazy(() => import('@/app/(portal)/reports/daily'));
const PortalFeeManagement = lazy(() => import('@/app/(portal)/accounts/fees'));
const PortalFinancialReports = lazy(() => import('@/app/(portal)/accounts/reports'));

// layouts
const SideNavCompact = lazy(() => import('@/app/(admin)/(layouts)/sidenav-compact'));
const SideNavDark = lazy(() => import('@/app/(admin)/(layouts)/sidenav-dark'));
const SideNavHidden = lazy(() => import('@/app/(admin)/(layouts)/sidenav-hidden'));
const SideNavHover = lazy(() => import('@/app/(admin)/(layouts)/sidenav-hover'));
const SideNavHoverActive = lazy(() => import('@/app/(admin)/(layouts)/sidenav-hover-active'));
const SideOffcanvas = lazy(() => import('@/app/(admin)/(layouts)/sidenav-offcanvas'));
const SideNavSmall = lazy(() => import('@/app/(admin)/(layouts)/sidenav-small'));

//Pages

const Faq = lazy(() => import('@/app/(admin)/(pages)/faqs'));
const Pricing = lazy(() => import('@/app/(admin)/(pages)/pricing'));
const Starter = lazy(() => import('@/app/(admin)/(pages)/starter'));
const Timeline = lazy(() => import('@/app/(admin)/(pages)/timeline'));

//auth
const BasicCreatePassword = lazy(() => import('@/app/(auth)/basic-create-password'));
const BasicLogin = lazy(() => import('@/app/(auth)/basic-login'));
const PortalLogin = lazy(() => import('@/app/(auth)/portal'));
const BasicRegister = lazy(() => import('@/app/(auth)/basic-register'));
const BasicResetPassword = lazy(() => import('@/app/(auth)/basic-reset-password'));
const BasicVerifyEmail = lazy(() => import('@/app/(auth)/basic-verify-email'));
const BasicLogout = lazy(() => import('@/app/(auth)/basic-logout'));
const BasicTwoStep = lazy(() => import('@/app/(auth)/basic-two-steps'));
const BoxedCreatePassword = lazy(() => import('@/app/(auth)/boxed-create-password'));
const BoxedLogin = lazy(() => import('@/app/(auth)/boxed-login'));
const BoxedRegister = lazy(() => import('@/app/(auth)/boxed-register'));
const BoxedResetPassword = lazy(() => import('@/app/(auth)/boxed-reset-password'));
const BoxedLogout = lazy(() => import('@/app/(auth)/boxed-logout'));
const BoxedTwoStep = lazy(() => import('@/app/(auth)/boxed-two-steps'));
const CoverCreatePassword = lazy(() => import('@/app/(auth)/cover-create-password'));
const CoverLogin = lazy(() => import('@/app/(auth)/cover-login'));
const CoverRegister = lazy(() => import('@/app/(auth)/cover-register'));
const CoverResetPassword = lazy(() => import('@/app/(auth)/cover-reset-password'));
const CoverLogout = lazy(() => import('@/app/(auth)/cover-logout'));
const CoverTwoStep = lazy(() => import('@/app/(auth)/cover-two-steps'));
const CoverVerifyEmail = lazy(() => import('@/app/(auth)/cover-verify-email'));
const ModernCreatePassword = lazy(() => import('@/app/(auth)/modern-create-password'));
const ModernLogin = lazy(() => import('@/app/(auth)/modern-login'));
const ModernRegister = lazy(() => import('@/app/(auth)/modern-register'));
const ModernResetPassword = lazy(() => import('@/app/(auth)/modern-reset-password'));
const ModernLogout = lazy(() => import('@/app/(auth)/modern-logout'));
const ModernTwoStep = lazy(() => import('@/app/(auth)/modern-two-steps'));
const ModernVerifyEmail = lazy(() => import('@/app/(auth)/modern-verify-email'));

//  landing

const OnePageLanding = lazy(() => import('@/app/(landing)/onepage-landing'));
const ProductLanding = lazy(() => import('@/app/(landing)/product-landing'));

//Other

const Error404 = lazy(() => import('@/app/(others)/404'));
const CommingSoon = lazy(() => import('@/app/(others)/coming-soon'));
const Maintenance = lazy(() => import('@/app/(others)/maintenance'));
const Offline = lazy(() => import('@/app/(others)/offline'));
export const layoutsRoutes = [{
  path: '/',
  name: 'Ecommerce',
  element: <Ecommerce />
}, {
  path: '/index',
  name: 'Ecommerce',
  element: <Ecommerce />
}, {
  path: '/cart',
  name: 'Cart',
  element: <Cart />
}, {
  path: '/checkout',
  name: 'Checkout',
  element: <Checkout />
}, {
  path: '/order-overview',
  name: 'OrderOverview',
  element: <OrderOverview />
}, {
  path: '/orders',
  name: 'Orders',
  element: <Orders />
}, {
  path: '/product-create',
  name: 'ProductCreate',
  element: <ProductCreate />
}, {
  path: '/product-grid',
  name: 'ProductGrid',
  element: <ProductGrid />
}, {
  path: '/product-list',
  name: 'ProductList',
  element: <ProductList />
}, {
  path: '/product-overview',
  name: 'ProductOverview',
  element: <ProductOverview />
}, {
  path: '/sellers',
  name: 'Sellers',
  element: <Sellers />
}, {
  path: '/attendance',
  name: 'Attendances',
  element: <Navigate to="/portal/staff-attendance" replace />
}, {
  path: '/attendance-main',
  name: 'AttemdanceMain',
  element: <Navigate to="/portal/staff-attendance-main" replace />
}, {
  path: '/create-leave',
  name: 'CreateLeave',
  element: <Navigate to="/portal/create-leave" replace />
}, {
  path: '/create-leave-employee',
  name: 'CreateLeaveEmployee',
  element: <Navigate to="/portal/create-leave-employee" replace />
}, {
  path: '/create-payslip',
  name: 'CreatePayslip',
  element: <Navigate to="/portal/create-payslip" replace />
}, {
  path: '/portal/staff-attendance',
  name: 'PortalStaffAttendance',
  element: <Attendances />
}, {
  path: '/portal/staff-attendance-main',
  name: 'PortalStaffAttendanceMain',
  element: <AttemdanceMain />
}, {
  path: '/portal/create-leave',
  name: 'PortalCreateLeave',
  element: <CreateLeave />
}, {
  path: '/portal/create-leave-employee',
  name: 'PortalCreateLeaveEmployee',
  element: <CreateLeaveEmployee />
}, {
  path: '/portal/create-payslip',
  name: 'PortalCreatePayslip',
  element: <CreatePayslip />
}, {
  path: '/portal/employee',
  name: 'PortalEmployee',
  element: <Employee />
}, {
  path: '/portal/staff-holidays',
  name: 'PortalStaffHolidays',
  element: <Holidays />
}, {
  path: '/portal/leave',
  name: 'PortalLeave',
  element: <Leave />
}, {
  path: '/portal/leave-employee',
  name: 'PortalLeaveEmployee',
  element: <LeaveEmployee />
}, {
  path: '/portal/reports/progress',
  name: 'PortalProgressNotes',
  element: <PortalProgressNotes />
}, {
  path: '/portal/reports/daily',
  name: 'PortalDailyReports',
  element: <PortalDailyReports />
}, {
  path: '/portal/payroll-employee-salary',
  name: 'PortalPayrollEmployeeSalary',
  element: <PayrollEmplyoeeSalary />
}, {
  path: '/portal/payroll-payslip',
  name: 'PortalPayrollPayslip',
  element: <PayRollSlip />
}, {
  path: '/portal/sales-estimates',
  name: 'PortalSalesEstimate',
  element: <SalesEstimate />
}, {
  path: '/portal/sales-expenses',
  name: 'PortalSalesExpense',
  element: <SalesExpense />
}, {
  path: '/portal/sales-payments',
  name: 'PortalSalePayment',
  element: <SalePayment />
}, {
  path: '/portal/accounts/fees',
  name: 'PortalFeeManagement',
  element: <PortalFeeManagement />
}, {
  path: '/portal/accounts/reports',
  name: 'PortalFinancialReports',
  element: <PortalFinancialReports />
}, {
  path: '/portal/department',
  name: 'PortalDepartment',
  element: <PortalDepartment />
}, {
  path: '/portal/class',
  name: 'PortalClass',
  element: <PortalClass />
}, {
  path: '/portal/section',
  name: 'PortalSection',
  element: <PortalSection />
}, {
  path: '/portal/subject',
  name: 'PortalSubject',
  element: <PortalSubject />
}, {
  path: '/portal/subject-teachers',
  name: 'PortalSubjectTeachers',
  element: <PortalSubjectTeachers />
}, {
  path: '/portal/teachers',
  name: 'PortalTeachers',
  element: <PortalTeachers />
}, {
  path: '/portal/class-teachers',
  name: 'PortalClassTeachers',
  element: <PortalClassTeachers />
}, {
  path: '/portal/holidays',
  name: 'PortalHolidays',
  element: <PortalHolidays />
}, {
  path: '/portal/weekly-holidays',
  name: 'PortalWeeklyHolidays',
  element: <PortalWeeklyHolidays />
}, {
  path: '/portal/notices',
  name: 'PortalNotices',
  element: <PortalNotices />
}, {
  path: '/portal/notifications',
  name: 'PortalNotifications',
  element: <PortalNotifications />
}, {
  path: '/portal/notices/:id',
  name: 'PortalNoticeDetail',
  element: <PortalNoticeDetail />
}, {
  path: '/portal/roles',
  name: 'PortalRoles',
  element: <PortalRoles />
}, {
  path: '/portal/roles/:id/permissions',
  name: 'PortalRolePermissions',
  element: <PortalRolePermissions />
}, {
  path: '/portal/syllabus',
  name: 'PortalSyllabus',
  element: <PortalSyllabus />
}, {
  path: '/portal/syllabus/:id',
  name: 'PortalSyllabusDetail',
  element: <PortalSyllabusDetail />
}, {
  path: '/portal/special-classes',
  name: 'PortalSpecialClasses',
  element: <PortalSpecialClasses />
}, {
  path: '/portal/special-classes-setting',
  name: 'PortalSpecialClassesSetting',
  element: <PortalSpecialClassesSetting />
}, {
  path: '/portal/class-routine',
  name: 'PortalClassRoutine',
  element: <PortalClassRoutine />
}, {
  path: '/portal/live-class',
  name: 'PortalLiveClass',
  element: <PortalLiveClass />
}, {
  path: '/portal/students',
  name: 'PortalStudents',
  element: <PortalStudents />
}, {
  path: '/portal/attendance',
  name: 'PortalAcademicAttendance',
  element: <PortalAcademicAttendance />
}, {
  path: '/portal/attendance-report',
  name: 'PortalAcademicAttendanceReport',
  element: <PortalAcademicAttendanceReport />
}, {
  path: '/portal/exam/types',
  name: 'PortalExamTypes',
  element: <PortalExamTypes />
}, {
  path: '/portal/exam/grade-scales',
  name: 'PortalGradeScales',
  element: <PortalGradeScales />
}, {
  path: '/portal/exam/exams',
  name: 'PortalExams',
  element: <PortalExams />
}, {
  path: '/portal/exam/marks',
  name: 'PortalExamMarks',
  element: <PortalExamMarks />
}, {
  path: '/portal/exam/results',
  name: 'PortalExamResults',
  element: <PortalExamResults />
}, {
  path: '/portal/exam/rankings',
  name: 'PortalExamRankings',
  element: <PortalExamRankings />
}, {
  path: '/portal/exam/promotions',
  name: 'PortalExamPromotions',
  element: <PortalExamPromotions />
}, {
  path: '/portal/exam/analytics',
  name: 'PortalExamAnalytics',
  element: <PortalExamAnalytics />
}, {
  path: '/portal/exam/audit-logs',
  name: 'PortalExamAuditLogs',
  element: <PortalExamAuditLogs />
}, {
  path: '/portal/homework',
  name: 'PortalHomework',
  element: <PortalHomework />
}, {
  path: '/portal/homework/create',
  name: 'PortalHomeworkCreate',
  element: <PortalHomeworkCreate />
}, {
  path: '/portal/homework/submissions',
  name: 'PortalHomeworkSubmissions',
  element: <PortalHomeworkSubmissions />
}, {
  path: '/portal/homework/:homeworkId/submit',
  name: 'PortalHomeworkSubmit',
  element: <PortalHomeworkSubmit />
}, {
  path: '/portal/assignment/:homeworkId/submit',
  name: 'PortalAssignmentSubmit',
  element: <PortalHomeworkSubmit />
}, {
  path: '/portal/homework/submissions/:submissionId',
  name: 'PortalHomeworkSubmissionDetail',
  element: <PortalHomeworkSubmissionDetail />
}, {
  path: '/portal/assignment/submissions/:submissionId',
  name: 'PortalAssignmentSubmissionDetail',
  element: <PortalHomeworkSubmissionDetail />
}, {
  path: '/portal/assignment',
  name: 'PortalAssignment',
  element: <PortalAssignment />
}, {
  path: '/portal/assignment/create',
  name: 'PortalAssignmentCreate',
  element: <PortalAssignmentCreate />
}, {
  path: '/portal/assignment/submissions',
  name: 'PortalAssignmentSubmissions',
  element: <PortalAssignmentSubmissions />
}, {
  path: '/portal/classroom',
  name: 'PortalClassroom',
  element: <PortalClassroom />
}, {
  path: '/portal/designation',
  name: 'PortalDesignation',
  element: <PortalDesignation />
}, {
  path: '/department',
  name: 'DepartmentRedirect',
  element: <Navigate to="/portal/department" replace />
}, {
  path: '/class',
  name: 'ClassRedirect',
  element: <Navigate to="/portal/class" replace />
}, {
  path: '/section',
  name: 'SectionRedirect',
  element: <Navigate to="/portal/section" replace />
}, {
  path: '/subject',
  name: 'SubjectRedirect',
  element: <Navigate to="/portal/subject" replace />
}, {
  path: '/subject-teachers',
  name: 'SubjectTeachersRedirect',
  element: <Navigate to="/portal/teachers" replace />
}, {
  path: '/teachers',
  name: 'TeachersRedirect',
  element: <Navigate to="/portal/teachers" replace />
}, {
  path: '/class-teachers',
  name: 'ClassTeachersRedirect',
  element: <Navigate to="/portal/class-teachers" replace />
}, {
  path: '/weekly-holidays',
  name: 'WeeklyHolidaysRedirect',
  element: <Navigate to="/portal/weekly-holidays" replace />
}, {
  path: '/syllabus',
  name: 'SyllabusRedirect',
  element: <Navigate to="/portal/syllabus" replace />
}, {
  path: '/class-routine',
  name: 'ClassRoutineRedirect',
  element: <Navigate to="/portal/class-routine" replace />
}, {
  path: '/live-class',
  name: 'LiveClassRedirect',
  element: <Navigate to="/portal/live-class" replace />
}, {
  path: '/students',
  name: 'StudentsRedirect',
  element: <Navigate to="/portal/students" replace />
}, {
  path: '/classroom',
  name: 'ClassroomRedirect',
  element: <Navigate to="/portal/classroom" replace />
}, {
  path: '/designation',
  name: 'DesignationRedirect',
  element: <Navigate to="/portal/designation" replace />
}, {
  path: '/employee',
  name: 'Employee',
  element: <Navigate to="/portal/employee" replace />
}, {
  path: '/holidays',
  name: 'Holidays',
  element: <Navigate to="/portal/staff-holidays" replace />
}, {
  path: '/leave',
  name: 'Leave',
  element: <Navigate to="/portal/leave" replace />
}, {
  path: '/leave-employee',
  name: 'LeaveEmployee',
  element: <Navigate to="/portal/leave-employee" replace />
}, {
  path: '/payroll-employee-salary',
  name: 'PayrollEmplyoeeSalary',
  element: <Navigate to="/portal/payroll-employee-salary" replace />
}, {
  path: '/payroll-payslip',
  name: 'PayRollSlip',
  element: <Navigate to="/portal/payroll-payslip" replace />
}, {
  path: '/sales-estimates',
  name: 'SalesEstimate',
  element: <Navigate to="/portal/sales-estimates" replace />
}, {
  path: '/sales-expenses',
  name: 'SalesExpense',
  element: <Navigate to="/portal/sales-expenses" replace />
}, {
  path: '/sales-payments',
  name: 'SalePayment',
  element: <Navigate to="/portal/sales-payments" replace />
}, {
  path: '/add-new',
  name: 'InvoiceAddNew',
  element: <InvoiceAddNew />
}, {
  path: '/list',
  name: 'InvoiceList',
  element: <InvoiceList />
}, {
  path: '/overview',
  name: 'InvoiceOverview',
  element: <InvoiceOverview />
}, {
  path: '/users-grid',
  name: 'UserGrid',
  element: <UserGrid />
}, {
  path: '/users-list',
  name: 'UserList',
  element: <UserList />
}, {
  path: '/calendar',
  name: 'Calender',
  element: <Calender />
}, {
  path: '/chat',
  name: 'Chat',
  element: <Chat />
}, {
  path: '/mailbox',
  name: 'MailBox',
  element: <MailBox />
}, {
  path: '/notes',
  name: 'Notes',
  element: <Notes />
}, {
  path: '/analytics',
  name: 'Analytics',
  element: <Analytics />
}, {
  path: '/',
  name: 'Ecommerce',
  element: <Ecommerce />
}, {
  path: '/email',
  name: 'Email',
  element: <Email />
}, {
  path: '/hr',
  name: 'Hr',
  element: <Hr />
  }, {
    path: '/portal/dashboard',
    name: 'PortalDashboard',
    element: <PortalDashboard />
  }, {
    path: '/portal/profile',
    name: 'PortalProfile',
    element: <PortalProfile />
  }, {
    path: '/portal/change-password',
    name: 'PortalChangePassword',
    element: <PortalChangePassword />
  }, {
    path: '/sidenav-compact',
    name: 'SideNavCompact',
    element: <SideNavCompact />
  }, {
  path: '/sidenav-dark',
  name: 'SideNavDark',
  element: <SideNavDark />
}, {
  path: '/sidenav-hidden',
  name: 'SideNavHidden',
  element: <SideNavHidden />
}, {
  path: '/sidenav-hover',
  name: 'SideNavHover',
  element: <SideNavHover />
}, {
  path: '/sidenav-offcanvas',
  name: 'SideNavOffcanvas',
  element: <SideOffcanvas />
}, {
  path: '/sidenav-small',
  name: 'SideNavSmall',
  element: <SideNavSmall />
}, {
  path: '/sidenav-hover-active',
  name: 'SideNavHoverActive',
  element: <SideNavHoverActive />
}, {
  path: '/faqs',
  name: 'Faqs',
  element: <Faq />
}, {
  path: '/pricing',
  name: 'Pricing',
  element: <Pricing />
}, {
  path: '/starter',
  name: 'Starter',
  element: <Starter />
}, {
  path: '/timeline',
  name: 'Timeline',
  element: <Timeline />
}];
export const singlePageRoutes = [{
  path: '/portal',
  name: 'PortalLogin',
  element: <PortalLogin />
}, {
  path: '/portal/logout',
  name: 'PortalLogout',
  element: <PortalLogout />
}, {
  path: '/basic-login',
  name: 'BasicLogin',
  element: <BasicLogin />
}, {
  path: '/basic-register',
  name: 'BasicRegister',
  element: <BasicRegister />
}, {
  path: '/basic-create-password',
  name: 'BasicCreatePassword',
  element: <BasicCreatePassword />
}, {
  path: '/basic-reset-password',
  name: 'BasicResetPassword',
  element: <BasicResetPassword />
}, {
  path: '/basic-verify-email',
  name: 'BasicVerifyEmail',
  element: <BasicVerifyEmail />
}, {
  path: '/basic-logout',
  name: 'BasicLogout',
  element: <BasicLogout />
}, {
  path: '/basic-two-steps',
  name: 'BasicTwoStep',
  element: <BasicTwoStep />
}, {
  path: '/boxed-login',
  name: 'BoxedLogin',
  element: <BoxedLogin />
}, {
  path: '/boxed-register',
  name: 'BoxedRegister',
  element: <BoxedRegister />
}, {
  path: '/boxed-create-password',
  name: 'BoxedCreatePassword',
  element: <BoxedCreatePassword />
}, {
  path: '/boxed-reset-password',
  name: 'BoxedResetPassword',
  element: <BoxedResetPassword />
}, {
  path: '/boxed-logout',
  name: 'BoxedLogout',
  element: <BoxedLogout />
}, {
  path: '/boxed-two-steps',
  name: 'BoxedTwoStep',
  element: <BoxedTwoStep />
}, {
  path: '/cover-login',
  name: 'CoverLogin',
  element: <CoverLogin />
}, {
  path: '/cover-register',
  name: 'CoverRegister',
  element: <CoverRegister />
}, {
  path: '/cover-create-password',
  name: 'CoverCreatePassword',
  element: <CoverCreatePassword />
}, {
  path: '/cover-reset-password',
  name: 'CoverResetPassword',
  element: <CoverResetPassword />
}, {
  path: '/cover-logout',
  name: 'CoverLogout',
  element: <CoverLogout />
}, {
  path: '/cover-two-steps',
  name: 'CoverTwoStep',
  element: <CoverTwoStep />
}, {
  path: '/cover-verify-email',
  name: 'CoverVerifyEmail',
  element: <CoverVerifyEmail />
}, {
  path: '/modern-create-password',
  name: 'ModernCreatePassword',
  element: <ModernCreatePassword />
}, {
  path: '/modern-login',
  name: 'ModernLogin',
  element: <ModernLogin />
}, {
  path: '/modern-register',
  name: 'ModernRegister',
  element: <ModernRegister />
}, {
  path: '/modern-reset-password',
  name: 'ModernResetPassword',
  element: <ModernResetPassword />
}, {
  path: '/modern-logout',
  name: 'ModernLogout',
  element: <ModernLogout />
}, {
  path: '/modern-verify-email',
  name: 'ModernVerifyEmail',
  element: <ModernVerifyEmail />
}, {
  path: '/modern-two-steps',
  name: 'ModernTwoStep',
  element: <ModernTwoStep />
}, {
  path: '/onepage-landing',
  name: 'OnePageLanding',
  element: <OnePageLanding />
}, {
  path: '/product-landing',
  name: 'ProductLanding',
  element: <ProductLanding />
}, {
  path: '/404',
  name: '404',
  element: <Error404 />
}, {
  path: '/coming-soon',
  name: 'ComingSoon',
  element: <CommingSoon />
}, {
  path: '/maintenance',
  name: 'Maintenance',
  element: <Maintenance />
}, {
  path: '/offline',
  name: 'Offline',
  element: <Offline />
}];
