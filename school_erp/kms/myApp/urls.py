from django.urls import path
from rest_framework.routers import DefaultRouter

from .api_views import (
    AcademicAttendanceViewSet,
    AcademicClassRoutineViewSet,
    AnnouncementViewSet,
    AnnotationViewSet,
    AuditLogViewSet,
    AttendanceViewSet,
    ClassRoutineViewSet,
    ClassTeacherViewSet,
    ClassroomViewSet,
    DailyReportViewSet,
    DepartmentViewSet,
    DesignationViewSet,
    EmployeeViewSet,
    ExamViewSet,
    ExamTypeViewSet,
    FeeHeadViewSet,
    FeeInvoiceViewSet,
    FeePaymentViewSet,
    FinanceTransactionViewSet,
    GradeScaleViewSet,
    GradeLogViewSet,
    HolidayViewSet,
    HomeworkViewSet,
    LeaveRequestViewSet,
    LiveClassViewSet,
    NotificationInboxViewSet,
    ParentProfileViewSet,
    PayrollSalaryViewSet,
    PayslipViewSet,
    PortalRolePermissionViewSet,
    PortalRoleViewSet,
    ProgressNoteViewSet,
    PromotionViewSet,
    RankingViewSet,
    ResultViewSet,
    RoomViewSet,
    RoutineOverrideViewSet,
    SchoolClassViewSet,
    SectionViewSet,
    SpecialLiveClassViewSet,
    StaffAttendanceViewSet,
    StudentExamMarkViewSet,
    StudentViewSet,
    SubjectTeacherViewSet,
    SubjectViewSet,
    SubmissionImageViewSet,
    SubmissionViewSet,
    SyllabusViewSet,
    UserViewSet,
    WeeklyHolidayViewSet,
    change_password,
    dashboard,
    finance_reports_summary,
    google_oauth_callback,
    google_oauth_start,
    google_oauth_status,
    holiday_calendar,
    live_calendar,
    me,
    profile_picture,
    server_time,
    teachers,
    NoticeViewSet,
    EnrollmentViewSet,
)

try:
    from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
except Exception:
    TokenObtainPairView = None
    TokenRefreshView = None

router = DefaultRouter()
router.register(r"portal-roles", PortalRoleViewSet, basename="portal_role")
router.register(r"portal-role-permissions", PortalRolePermissionViewSet, basename="portal_role_permission")
router.register(r"users", UserViewSet, basename="user_admin")
router.register(r"departments", DepartmentViewSet, basename="department")
router.register(r"academic-classes", SchoolClassViewSet, basename="academic_class")
router.register(r"sections", SectionViewSet, basename="section")
router.register(r"subjects", SubjectViewSet, basename="subject")
router.register(r"subject-teachers", SubjectTeacherViewSet, basename="subject_teacher")
router.register(r"class-teachers", ClassTeacherViewSet, basename="class_teacher")
router.register(r"rooms", RoomViewSet, basename="room")
router.register(r"designations", DesignationViewSet, basename="designation")
router.register(r"students", StudentViewSet, basename="student")
router.register(r"parents", ParentProfileViewSet, basename="parent_profile")
router.register(r"classrooms", ClassroomViewSet, basename="classroom")
router.register(r"enrollments", EnrollmentViewSet, basename="enrollment")
router.register(r"live-classes", LiveClassViewSet, basename="live_class")
router.register(r"special-live-classes", SpecialLiveClassViewSet, basename="special_live_class")
router.register(r"attendance", AttendanceViewSet, basename="attendance")
router.register(r"academic-attendance", AcademicAttendanceViewSet, basename="academic_attendance")
router.register(r"exams", ExamViewSet, basename="exam")
router.register("exam-types", ExamTypeViewSet, basename="exam-type")
router.register("grade-scales", GradeScaleViewSet, basename="grade-scale")
router.register(r"marks", StudentExamMarkViewSet, basename="exam_mark")
router.register(r"results", ResultViewSet, basename="exam_result")
router.register(r"rankings", RankingViewSet, basename="exam_ranking")
router.register(r"promotions", PromotionViewSet, basename="promotion")
router.register(r"audit-logs", AuditLogViewSet, basename="exam_audit_log")
router.register(r"homeworks", HomeworkViewSet, basename="homework")
router.register(r"submissions", SubmissionViewSet, basename="homework_submission")
router.register(r"submission-images", SubmissionImageViewSet, basename="submission_image")
router.register(r"annotations", AnnotationViewSet, basename="submission_annotation")
router.register(r"grades", GradeLogViewSet, basename="homework_grade_log")
router.register(r"announcements", AnnouncementViewSet, basename="announcement")
router.register(r"notices", NoticeViewSet, basename="notice")
router.register(r"inbox-notifications", NotificationInboxViewSet, basename="inbox_notification")
router.register(r"daily-reports", DailyReportViewSet, basename="daily_report")
router.register(r"progress-notes", ProgressNoteViewSet, basename="progress_note")
router.register(r"routines", ClassRoutineViewSet, basename="routine")
router.register(r"academic-routines", AcademicClassRoutineViewSet, basename="academic_routine")
router.register(r"routine-overrides", RoutineOverrideViewSet, basename="routine_override")
router.register(r"holidays", HolidayViewSet, basename="holiday")
router.register(r"weekly-holidays", WeeklyHolidayViewSet, basename="weekly_holiday")
router.register(r"syllabus", SyllabusViewSet, basename="syllabus")
router.register(r"employees", EmployeeViewSet, basename="employee")
router.register(r"staff-attendance", StaffAttendanceViewSet, basename="staff_attendance")
router.register(r"leave-requests", LeaveRequestViewSet, basename="leave_request")
router.register(r"payroll-salaries", PayrollSalaryViewSet, basename="payroll_salary")
router.register(r"payslips", PayslipViewSet, basename="payslip")
router.register(r"finance-transactions", FinanceTransactionViewSet, basename="finance_transaction")
router.register(r"fee-heads", FeeHeadViewSet, basename="fee_head")
router.register(r"fee-invoices", FeeInvoiceViewSet, basename="fee_invoice")
router.register(r"fee-payments", FeePaymentViewSet, basename="fee_payment")

urlpatterns = [
    path("dashboard/", dashboard, name="dashboard"),
    path("time/", server_time, name="server_time"),
    path("auth/me/", me, name="me"),
    path("auth/change-password/", change_password, name="change_password"),
    path("auth/profile-picture/", profile_picture, name="profile_picture"),
    path("users/teachers/", teachers, name="teachers"),
    path("live-calendar/", live_calendar, name="live_calendar"),
    path("holiday-calendar/", holiday_calendar, name="holiday_calendar"),
    path("finance-reports/summary/", finance_reports_summary, name="finance_reports_summary"),
    path("google/oauth/status/", google_oauth_status, name="google_oauth_status"),
    path("google/oauth/start/", google_oauth_start, name="google_oauth_start"),
    path("google/oauth/callback/", google_oauth_callback, name="google_oauth_callback"),
]

if TokenObtainPairView and TokenRefreshView:
    urlpatterns += [
        path("auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
        path("auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    ]

urlpatterns += router.urls
