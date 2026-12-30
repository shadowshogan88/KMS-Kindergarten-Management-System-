import datetime
import uuid
import secrets
import os
from io import BytesIO
from decimal import Decimal, InvalidOperation
from zipfile import BadZipFile

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, F, Q, Sum
from django.http import FileResponse, HttpResponse
from django.utils.dateparse import parse_date, parse_time
from django.utils.html import escape
from django.utils import timezone
from django.utils.crypto import get_random_string
from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import (
    AcademicAttendanceRecord,
    AcademicClassRoutine,
    AcademicClassRoutineOverride,
    Announcement,
    AttendanceRecord,
    AuditLog,
    ClassRoutine,
    ClassTeacher,
    Classroom,
    DailyActivityReport,
    Department,
    Designation,
    Employee,
    Enrollment,
    Exam,
    ExamType,
    FeeHead,
    FeeInvoice,
    FeePayment,
    FinanceTransaction,
    GradeScale,
    GoogleOAuthCredential,
    GoogleOAuthState,
    Holiday,
    Homework,
    HomeworkGradeLog,
    HomeworkSubmission,
    LeaveRequest,
    LiveClass,
    Notice,
    NotificationRecipient,
    ParentProfile,
    PayrollSalary,
    Payslip,
    PortalRole,
    PortalRolePermission,
    ProgressNote,
    Promotion,
    Result,
    ResultPublishLog,
    Room,
    SchoolClass,
    Section,
    SpecialLiveClass,
    StaffAttendanceRecord,
    Student,
    StudentExamMark,
    Subject,
    SubjectTeacher,
    SubmissionAnnotation,
    SubmissionImage,
    Syllabus,
    WeeklyHoliday,
)
from .serializers import (
    AcademicAttendanceRecordSerializer,
    AcademicClassRoutineOverrideSerializer,
    AcademicClassRoutineSerializer,
    AnnouncementSerializer,
    AttendanceRecordSerializer,
    AuditLogSerializer,
    ClassRoutineSerializer,
    ClassTeacherSerializer,
    ClassroomSerializer,
    DailyActivityReportSerializer,
    DepartmentSerializer,
    DesignationSerializer,
    EmployeeSerializer,
    EnrollmentSerializer,
    ExamSerializer,
    ExamTypeSerializer,
    FeeHeadSerializer,
    FeeInvoiceBulkGenerateSerializer,
    FeeInvoiceDiscountSerializer,
    FeeInvoiceSerializer,
    FeePaymentBulkCollectSerializer,
    FeePaymentSerializer,
    FinanceTransactionSerializer,
    GradeScaleSerializer,
    HolidaySerializer,
    HomeworkGradeLogSerializer,
    HomeworkSerializer,
    HomeworkSubmissionSerializer,
    LeaveRequestSerializer,
    LiveClassSerializer,
    MeSerializer,
    NoticeSerializer,
    NotificationRecipientSerializer,
    ParentProfileSerializer,
    PayrollSalarySerializer,
    PayslipSerializer,
    PortalRolePermissionSerializer,
    PortalRoleSerializer,
    ProgressNoteSerializer,
    PromotionSerializer,
    ResultSerializer,
    RoomSerializer,
    SchoolClassSerializer,
    SectionSerializer,
    SpecialLiveClassSerializer,
    StaffAttendanceRecordSerializer,
    StudentExamMarkSerializer,
    StudentSerializer,
    SubjectSerializer,
    SubjectTeacherSerializer,
    SubmissionAnnotationSerializer,
    SubmissionImageSerializer,
    SyllabusSerializer,
    UserAdminSerializer,
    WeeklyHolidaySerializer,
)
from .pdf_export import export_submission_images_pdf
from .google_calendar import (
    build_auth_url,
    create_calendar_event_with_meet,
    delete_calendar_event,
    exchange_code_for_tokens,
    get_oauth_config,
    patch_calendar_event,
)
from .emails import send_password_changed_email, send_student_credentials_email, send_teacher_credentials_email

User = get_user_model()


_DEFAULT_GRADE_SCALE = (
    ("A+", Decimal("80.00"), Decimal("100.00"), Decimal("5.00"), True),
    ("A", Decimal("70.00"), Decimal("80.00"), Decimal("4.00"), True),
    ("A-", Decimal("60.00"), Decimal("70.00"), Decimal("3.50"), True),
    ("B", Decimal("50.00"), Decimal("60.00"), Decimal("3.00"), True),
    ("C", Decimal("40.00"), Decimal("50.00"), Decimal("2.00"), True),
    ("D", Decimal("33.00"), Decimal("40.00"), Decimal("1.00"), True),
    ("F", Decimal("0.00"), Decimal("33.00"), Decimal("0.00"), False),
)


def _get_grade_scale(exam=None, exam_type=None):
    active_scales = GradeScale.objects.filter(is_active=True)
    scopes = []
    if exam is not None:
        scopes.append(active_scales.filter(exam=exam))
    if exam_type:
        scopes.append(active_scales.filter(exam__isnull=True, exam_type=exam_type))
    scopes.append(active_scales.filter(exam__isnull=True, exam_type=""))

    for queryset in scopes:
        grade_scale = list(
            queryset.order_by("-min_percent", "id").values_list(
                "grade", "min_percent", "max_percent", "gpa", "is_pass"
            )
        )
        if grade_scale:
            return grade_scale
    return list(_DEFAULT_GRADE_SCALE)


def _grade_for_percentage(percentage, grade_scale=None):
    percentage = Decimal(str(percentage))
    grade_scale = _get_grade_scale() if grade_scale is None else grade_scale
    for grade, min_percent, max_percent, gpa, is_pass in grade_scale:
        if min_percent <= percentage <= max_percent:
            return grade, gpa, is_pass
    raise ValidationError({"grade_scale": f"No active grade range covers {percentage}%."})


def _date_to_day_of_week(date_obj: datetime.date) -> int:
    # Python weekday: Mon=0..Sun=6, app weekday: Sat=0..Fri=6
    return (date_obj.weekday() + 2) % 7


def _get_holiday_for_date(date_obj: datetime.date):
    holiday = Holiday.objects.filter(date=date_obj, is_active=True).first()
    if holiday:
        return {
            "kind": "DATE",
            "date": str(holiday.date),
            "title": holiday.title,
            "description": holiday.description or "",
        }

    weekly = WeeklyHoliday.objects.filter(is_active=True, singleton_key=1).first()
    if not weekly:
        return None

    weekly_days = []
    for day in weekly.days or []:
        try:
            day = int(day)
        except Exception:
            continue
        if 0 <= day <= 6 and day not in weekly_days:
            weekly_days.append(day)

    if _date_to_day_of_week(date_obj) in weekly_days:
        return {
            "kind": "WEEKLY",
            "date": str(date_obj),
            "title": (weekly.title or "").strip() or "Weekly Holiday",
            "description": weekly.description or "",
        }

    return None


def _is_admin_user(user):
    return bool(user and (user.is_superuser or getattr(user, "role", "") == getattr(User, "ROLE_ADMIN", "ADMIN")))


def _resolve_subject_teacher_ids_for_user(user):
    user_id = getattr(user, "id", None)
    user_email = str(getattr(user, "email", "") or "").strip().lower()
    user_phone = str(getattr(user, "phone", "") or "").strip()

    teacher_filter = Q()
    if user_id:
        teacher_filter |= Q(user_id=user_id)
    if user_email:
        teacher_filter |= Q(email__iexact=user_email)
    if user_phone:
        teacher_filter |= Q(phone=user_phone)

    if not teacher_filter:
        return set()

    return {
        int(teacher_id)
        for teacher_id in SubjectTeacher.objects.filter(teacher_filter).values_list("id", flat=True)
        if teacher_id
    }


def _reset_linked_user_password(request, target_user, *, default_prefix):
    if not _is_admin_user(request.user):
        return Response({"detail": "Only admin can reset password."}, status=status.HTTP_403_FORBIDDEN)
    if not target_user:
        return Response({"detail": "No linked user account found."}, status=status.HTTP_400_BAD_REQUEST)

    password = (request.data.get("password") or "").strip()
    if password:
        try:
            validate_password(password, target_user)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0] if exc.messages else "Invalid password."}, status=status.HTTP_400_BAD_REQUEST)
        generated = False
    else:
        password = f"{default_prefix}{get_random_string(6, allowed_chars='0123456789')}"
        generated = True

    target_user.set_password(password)
    target_user.must_change_password = True
    target_user.save(update_fields=["password", "must_change_password"])
    if getattr(target_user, "role", "") == getattr(User, "ROLE_STUDENT", "STUDENT"):
        student = getattr(target_user, "student_profile", None)
        if student and getattr(student, "email", ""):
            send_student_credentials_email(student=student, username=target_user.username, password=password)
        else:
            send_password_changed_email(user=target_user)
    elif getattr(target_user, "role", "") == getattr(User, "ROLE_TEACHER", "TEACHER"):
        teacher = getattr(target_user, "subject_teacher_profile", None)
        if teacher and getattr(teacher, "email", ""):
            send_teacher_credentials_email(teacher=teacher, username=target_user.username, password=password)
        else:
            send_password_changed_email(user=target_user)
    else:
        send_password_changed_email(user=target_user)
    return Response(
        {
            "detail": "Password reset successfully.",
            "username": target_user.username,
            "generated_password": password if generated else "",
        }
    )


def _ensure_teacher_write_allowed(request, *, resource_label: str):
    user = getattr(request, "user", None)
    if getattr(user, "role", "") == getattr(User, "ROLE_TEACHER", "TEACHER") and not _is_admin_user(user):
        raise PermissionDenied(f"Teacher is not allowed to create, edit, or delete {resource_label}.")


def _ensure_holiday_write_allowed(request):
    user = getattr(request, "user", None)
    if not _is_admin_user(user):
        raise PermissionDenied("Only admin can create, edit, or delete holidays.")


def _ensure_syllabus_write_allowed(request):
    user = getattr(request, "user", None)
    if not _is_admin_user(user):
        raise PermissionDenied("Only admin can create, edit, or delete syllabus.")


def _get_student_for_user(user):
    if not user:
        return None
    return Student.objects.select_related("school_class").filter(user=user).first()


def _get_teacher_assignments(user):
    teacher_ids = _resolve_subject_teacher_ids_for_user(user)
    if not teacher_ids:
        return []
    return list(
        ClassTeacher.objects.select_related("school_class")
        .filter(teacher_id__in=teacher_ids)
        .order_by("school_class_id", "section", "id")
    )


def _serialize_notice_card(notice):
    class_labels = [row.name for row in notice.school_classes.all()]
    return {
        "id": notice.id,
        "title": notice.title,
        "description": (notice.description or "").strip(),
        "is_pinned": bool(notice.is_pinned),
        "created_at": notice.created_at,
        "audience": notice.audience,
        "classes": class_labels,
    }


def _serialize_exam_card(exam):
    return {
        "id": exam.id,
        "title": exam.exam_name,
        "classroom": exam.classroom_label,
        "subject": getattr(exam.subject, "name", "") if getattr(exam, "subject", None) else "",
        "start_date": exam.start_date,
        "end_date": exam.end_date,
        "status": exam.status,
    }


def _serialize_routine_card(routine):
    return {
        "id": routine.id,
        "title": routine.subject_label or routine.routine_type,
        "classroom": routine.school_class_label,
        "section": routine.section or "",
        "start_time": routine.start_time,
        "end_time": routine.end_time,
        "live_enabled": bool(routine.live_enabled),
        "meet_link": routine.meet_link or "",
    }


def _empty_student_like_dashboard_payload(role):
    return {
        "role": role or "",
        "stats": [],
        "today_classes": [],
        "pending_homeworks": [],
        "recent_notices": [],
        "upcoming_exams": [],
        "latest_results": [],
        "attendance_summary": {"present": 0, "absent": 0, "late": 0, "attendance_percent": 0},
        "daily_report": None,
        "safety_summary": None,
        "recent_progress_notes": [],
        "intervention_badges": [],
        "parent_digest": None,
        "profile": None,
    }


def _build_student_dashboard_payload(user, *, student=None, role_override=None):
    student = student or _get_student_for_user(user)
    effective_role = role_override or getattr(user, "role", "") or ""
    if not student or not student.school_class_id:
        return _empty_student_like_dashboard_payload(effective_role)

    today = timezone.localdate()
    weekday = (today.weekday() + 2) % 7
    section = (student.section or "").strip().upper()

    today_classes = list(
        AcademicClassRoutine.objects.select_related("school_class", "subject", "subject_teacher")
        .filter(school_class_id=student.school_class_id, section=section, day_of_week=weekday)
        .exclude(routine_type=AcademicClassRoutine.TYPE_BREAK)
        .order_by("start_time", "id")[:8]
    )

    published_homeworks = list(
        Homework.objects.select_related("class_name", "subject")
        .filter(
            class_name_id=student.school_class_id,
            section=section,
            status=Homework.STATUS_PUBLISHED,
        )
        .order_by("due_date", "id")[:20]
    )
    submission_map = {
        row.homework_id: row
        for row in HomeworkSubmission.objects.filter(student=student, homework_id__in=[row.id for row in published_homeworks])
    }
    pending_homeworks = []
    for homework in published_homeworks:
        submission = submission_map.get(homework.id)
        if submission and submission.status in {HomeworkSubmission.STATUS_SUBMITTED, HomeworkSubmission.STATUS_GRADED}:
            continue
        pending_homeworks.append(
            {
                "id": homework.id,
                "title": homework.title,
                "type": homework.homework_type,
                "subject": getattr(homework.subject, "name", "") if getattr(homework, "subject", None) else "",
                "due_date": homework.due_date,
                "class_date": homework.class_date,
            }
        )
        if len(pending_homeworks) >= 5:
            break

    notice_audiences = [Notice.AUDIENCE_ALL_SCHOOL]
    if effective_role == getattr(User, "ROLE_PARENT", "PARENT"):
        notice_audiences.append(Notice.AUDIENCE_PARENTS)

    recent_notices = list(
        Notice.objects.prefetch_related("school_classes")
        .filter(is_active=True)
        .filter(audience__in=notice_audiences)
        .filter(Q(school_classes__isnull=True) | Q(school_classes=student.school_class))
        .distinct()
        .order_by("-is_pinned", "-pinned_at", "-created_at")[:5]
    )

    upcoming_exams = list(
        Exam.objects.select_related("class_name", "subject")
        .filter(class_name_id=student.school_class_id, section=section, end_date__gte=today)
        .order_by("start_date", "id")[:5]
    )

    latest_results = list(
        Result.objects.select_related("exam")
        .filter(student=student, published_status=Result.STATUS_PUBLISHED)
        .order_by("-published_at", "-generated_at", "-id")[:5]
    )
    latest_daily_report = (
        DailyActivityReport.objects.select_related("classroom", "created_by")
        .filter(student=student)
        .order_by("-date", "-id")
        .first()
    )
    recent_progress_notes = list(
        ProgressNote.objects.select_related("classroom", "created_by")
        .filter(student=student)
        .order_by("-created_at", "-id")[:3]
    )

    attendance_rows = list(
        AcademicAttendanceRecord.objects.filter(student=student).values_list("status", flat=True)
    )
    present_count = sum(1 for status_value in attendance_rows if status_value == AcademicAttendanceRecord.STATUS_PRESENT)
    absent_count = sum(1 for status_value in attendance_rows if status_value == AcademicAttendanceRecord.STATUS_ABSENT)
    late_count = sum(1 for status_value in attendance_rows if status_value == AcademicAttendanceRecord.STATUS_LATE)
    total_attendance = present_count + absent_count + late_count
    attendance_percent = round(((present_count + late_count) / total_attendance) * 100, 1) if total_attendance else 0

    unread_notifications = NotificationRecipient.objects.filter(user=user, is_read=False).count()
    parent_user = getattr(student, "parent", None)
    parent_profile = getattr(parent_user, "parent_profile", None) if parent_user else None
    intervention_badges = []
    if attendance_percent and attendance_percent < 85:
        intervention_badges.append({"tone": "danger", "label": f"Attendance {attendance_percent}%"})
    if len(pending_homeworks) >= 3:
        intervention_badges.append({"tone": "warn", "label": f"{len(pending_homeworks)} pending tasks"})
    if latest_daily_report and latest_daily_report.mood in {DailyActivityReport.MOOD_SAD, DailyActivityReport.MOOD_SICK}:
        intervention_badges.append({"tone": "warn", "label": f"Mood {latest_daily_report.get_mood_display()}"})
    if student.medical_info:
        intervention_badges.append({"tone": "neutral", "label": "Medical note on file"})
    if unread_notifications:
        intervention_badges.append({"tone": "info", "label": f"{unread_notifications} unread updates"})
    intervention_badges = intervention_badges[:4]

    parent_name = (
        f"{getattr(parent_user, 'first_name', '')} {getattr(parent_user, 'last_name', '')}".strip()
        or getattr(parent_user, "username", "")
        if parent_user
        else ""
    )
    profile_name = f"{student.first_name} {student.last_name}".strip()
    if effective_role == getattr(User, "ROLE_PARENT", "PARENT") and parent_name:
        profile_name = parent_name

    return {
        "role": effective_role,
        "stats": [
            {"key": "pending_homeworks", "label": "Pending Homework", "value": len(pending_homeworks)},
            {"key": "today_classes", "label": "Today's Classes", "value": len(today_classes)},
            {"key": "attendance_percent", "label": "Attendance", "value": f"{attendance_percent}%"},
            {"key": "unread_notifications", "label": "Unread Notices", "value": unread_notifications},
        ],
        "today_classes": [_serialize_routine_card(row) for row in today_classes],
        "pending_homeworks": pending_homeworks,
        "recent_notices": [_serialize_notice_card(row) for row in recent_notices],
        "upcoming_exams": [_serialize_exam_card(row) for row in upcoming_exams],
        "latest_results": [
            {
                "id": row.id,
                "exam": getattr(row.exam, "exam_name", ""),
                "gpa": row.gpa,
                "grade": row.final_grade,
                "rank": row.rank,
                "total_marks": row.total_marks,
                "published_at": row.published_at,
            }
            for row in latest_results
        ],
        "attendance_summary": {
            "present": present_count,
            "absent": absent_count,
            "late": late_count,
            "attendance_percent": attendance_percent,
        },
        "daily_report": (
            {
                "date": latest_daily_report.date,
                "classroom": getattr(latest_daily_report.classroom, "name", ""),
                "mood": latest_daily_report.get_mood_display(),
                "food": latest_daily_report.food,
                "sleep": latest_daily_report.sleep,
                "learning": latest_daily_report.learning,
                "teacher_notes": latest_daily_report.teacher_notes,
                "created_by": (
                    f"{getattr(latest_daily_report.created_by, 'first_name', '')} "
                    f"{getattr(latest_daily_report.created_by, 'last_name', '')}"
                ).strip()
                or getattr(latest_daily_report.created_by, "username", ""),
            }
            if latest_daily_report
            else None
        ),
        "safety_summary": {
            "medical_info": student.medical_info or "",
            "pickup_authorized_people": student.pickup_authorized_people or "",
            "parent_name": (
                f"{getattr(parent_user, 'first_name', '')} {getattr(parent_user, 'last_name', '')}".strip()
                or getattr(parent_user, "username", "")
                if parent_user
                else ""
            ),
            "parent_phone": getattr(parent_user, "phone", "") if parent_user else "",
            "emergency_contact_name": getattr(parent_profile, "emergency_contact_name", "") if parent_profile else "",
            "emergency_contact_phone": getattr(parent_profile, "emergency_contact_phone", "") if parent_profile else "",
            "address": getattr(parent_profile, "address", "") if parent_profile else "",
        },
        "recent_progress_notes": [
            {
                "id": row.id,
                "title": row.title,
                "note": row.note,
                "classroom": getattr(row.classroom, "name", ""),
                "created_at": row.created_at,
                "created_by": (
                    f"{getattr(row.created_by, 'first_name', '')} {getattr(row.created_by, 'last_name', '')}"
                ).strip()
                or getattr(row.created_by, "username", ""),
            }
            for row in recent_progress_notes
        ],
        "intervention_badges": intervention_badges,
        "parent_digest": {
            "student_name": f"{student.first_name} {student.last_name}".strip(),
            "guardian_name": parent_name,
            "guardian_phone": getattr(parent_user, "phone", "") if parent_user else "",
            "unread_updates": unread_notifications,
            "pending_homeworks": len(pending_homeworks),
            "next_exam_title": upcoming_exams[0].exam_name if upcoming_exams else "",
            "next_exam_date": upcoming_exams[0].start_date if upcoming_exams else None,
            "latest_report_date": latest_daily_report.date if latest_daily_report else None,
            "latest_progress_title": recent_progress_notes[0].title if recent_progress_notes else "",
        },
        "profile": {
            "student_id": student.id,
            "name": profile_name,
            "classroom": student.classroom_label,
            "roll_no": student.roll_no,
            "username": getattr(user, "username", ""),
            "student_name": f"{student.first_name} {student.last_name}".strip(),
        },
    }


def _build_parent_dashboard_payload(user):
    student = (
        Student.objects.select_related("school_class", "parent")
        .filter(parent=user)
        .order_by("first_name", "last_name", "id")
        .first()
    )
    return _build_student_dashboard_payload(
        user,
        student=student,
        role_override=getattr(User, "ROLE_PARENT", "PARENT"),
    )


def _build_teacher_dashboard_payload(user):
    assignments = _get_teacher_assignments(user)
    today = timezone.localdate()
    weekday = (today.weekday() + 2) % 7

    clause = Q()
    for row in assignments:
        clause |= Q(school_class_id=row.school_class_id, section=(row.section or "").strip().upper())

    today_classes = []
    if clause:
        today_classes = list(
            AcademicClassRoutine.objects.select_related("school_class", "subject", "subject_teacher")
            .filter(clause, day_of_week=weekday)
            .exclude(routine_type=AcademicClassRoutine.TYPE_BREAK)
            .order_by("start_time", "id")[:8]
        )

    homework_ids = []
    if clause:
        homework_ids = list(
            Homework.objects.filter(clause, status=Homework.STATUS_PUBLISHED).values_list("id", flat=True)[:100]
        )
    submissions_to_review = HomeworkSubmission.objects.filter(homework_id__in=homework_ids).exclude(
        status=HomeworkSubmission.STATUS_GRADED
    ).count()

    recent_notices = list(
        Notice.objects.prefetch_related("school_classes")
        .filter(is_active=True, audience__in=[Notice.AUDIENCE_ALL_SCHOOL, Notice.AUDIENCE_TEACHERS])
        .order_by("-is_pinned", "-pinned_at", "-created_at")[:5]
    )

    upcoming_exams = list(
        Exam.objects.select_related("class_name", "subject")
        .filter(end_date__gte=today)
        .order_by("start_date", "id")[:5]
    )

    return {
        "role": getattr(user, "role", "") or "",
        "stats": [
            {"key": "assigned_classes", "label": "Assigned Classes", "value": len(assignments)},
            {"key": "today_classes", "label": "Today's Classes", "value": len(today_classes)},
            {"key": "review_queue", "label": "Review Queue", "value": submissions_to_review},
            {"key": "upcoming_exams", "label": "Upcoming Exams", "value": len(upcoming_exams)},
        ],
        "today_classes": [_serialize_routine_card(row) for row in today_classes],
        "pending_homeworks": [],
        "recent_notices": [_serialize_notice_card(row) for row in recent_notices],
        "upcoming_exams": [_serialize_exam_card(row) for row in upcoming_exams],
        "latest_results": [],
        "attendance_summary": None,
        "profile": {
            "name": f"{getattr(user, 'first_name', '')} {getattr(user, 'last_name', '')}".strip() or getattr(user, "username", ""),
            "assignments": [
                {
                    "id": row.id,
                    "classroom": getattr(row.school_class, "name", ""),
                    "section": row.section or "",
                }
                for row in assignments[:6]
            ],
        },
    }


def _build_admin_dashboard_payload(user):
    today = timezone.localdate()
    attendance_today = AcademicAttendanceRecord.objects.filter(date=today).count()
    pending_reviews = HomeworkSubmission.objects.exclude(status=HomeworkSubmission.STATUS_GRADED).count()
    recent_notices = list(
        Notice.objects.prefetch_related("school_classes").filter(is_active=True).order_by("-is_pinned", "-pinned_at", "-created_at")[:5]
    )
    upcoming_exams = list(
        Exam.objects.select_related("class_name", "subject").filter(end_date__gte=today).order_by("start_date", "id")[:6]
    )
    today_live = AcademicClassRoutine.objects.filter(day_of_week=(today.weekday() + 2) % 7, live_enabled=True).count()
    return {
        "role": getattr(user, "role", "") or "",
        "stats": [
            {"key": "students", "label": "Students", "value": Student.objects.count()},
            {"key": "teachers", "label": "Teachers", "value": SubjectTeacher.objects.count()},
            {"key": "classes", "label": "Classes", "value": SchoolClass.objects.count()},
            {"key": "attendance_today", "label": "Attendance Today", "value": attendance_today},
            {"key": "pending_reviews", "label": "Pending Reviews", "value": pending_reviews},
            {"key": "live_today", "label": "Live Classes", "value": today_live},
        ],
        "today_classes": [],
        "pending_homeworks": [],
        "recent_notices": [_serialize_notice_card(row) for row in recent_notices],
        "upcoming_exams": [_serialize_exam_card(row) for row in upcoming_exams],
        "latest_results": [
            {
                "id": row.id,
                "exam": row.exam.exam_name,
                "student": f"{row.student.first_name} {row.student.last_name}".strip(),
                "gpa": row.gpa,
                "rank": row.rank,
            }
            for row in Result.objects.select_related("exam", "student")
            .filter(published_status=Result.STATUS_PUBLISHED)
            .order_by("-published_at", "-id")[:5]
        ],
        "attendance_summary": None,
        "profile": {
            "name": f"{getattr(user, 'first_name', '')} {getattr(user, 'last_name', '')}".strip() or getattr(user, "username", ""),
        },
    }


class StandardModelViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]


class ReadOnlyModelViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]


class PortalRoleViewSet(StandardModelViewSet):
    queryset = PortalRole.objects.all()
    serializer_class = PortalRoleSerializer


class PortalRolePermissionViewSet(StandardModelViewSet):
    queryset = PortalRolePermission.objects.select_related("role").all()
    serializer_class = PortalRolePermissionSerializer


class UserViewSet(StandardModelViewSet):
    queryset = User.objects.select_related("portal_role").all().order_by("id")
    serializer_class = UserAdminSerializer


class DepartmentViewSet(StandardModelViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer


class SchoolClassViewSet(StandardModelViewSet):
    queryset = SchoolClass.objects.all()
    serializer_class = SchoolClassSerializer

    @action(detail=False, methods=["get"], url_path="simple")
    def simple(self, request):
        user = getattr(request, "user", None)
        role = getattr(user, "role", "")
        if role == getattr(User, "ROLE_TEACHER", "TEACHER") and not _is_admin_user(user):
            teacher_ids = _resolve_subject_teacher_ids_for_user(user)
            if not teacher_ids:
                return Response([])
            taught = (
                Subject.objects.filter(subject_teacher_id__in=teacher_ids, school_class__isnull=False)
                .values("school_class_id", "section")
                .distinct()
            )
            class_sections_map = {}
            for row in taught:
                class_id = int(row["school_class_id"])
                sec = str(row.get("section") or "").strip().upper()
                class_sections_map.setdefault(class_id, set())
                if sec:
                    class_sections_map[class_id].add(sec)

            rows = SchoolClass.objects.filter(id__in=class_sections_map.keys()).order_by("name")
            out = []
            for row in rows:
                class_sections = [str(s).strip().upper() for s in (row.sections or []) if str(s).strip()]
                taught_sections = class_sections_map.get(int(row.id), set())
                if class_sections:
                    sections = [s for s in class_sections if s in taught_sections]
                else:
                    sections = []
                out.append({"id": row.id, "name": row.name, "sections": sections})
            return Response(out)

        rows = SchoolClass.objects.all().order_by("name")
        return Response([{"id": row.id, "name": row.name, "sections": row.sections or []} for row in rows])

    @action(detail=False, methods=["get"], url_path="options")
    def options(self, request):
        user = getattr(request, "user", None)
        student = None
        rows = SchoolClass.objects.all().order_by("name")
        if getattr(user, "role", "") == getattr(User, "ROLE_STUDENT", "STUDENT"):
            student = Student.objects.filter(user=user).only("school_class_id", "section").first()
            if not student or not student.school_class_id:
                return Response([])
            rows = rows.filter(id=student.school_class_id)

        # If the logged-in user is assigned as a class teacher, restrict options to those assignments only.
        user_id = getattr(user, "id", None)
        user_email = str(getattr(user, "email", "") or "").strip().lower()
        user_phone = str(getattr(user, "phone", "") or "").strip()
        teacher_ids = set()
        teacher_filter = Q()
        if user_id:
            teacher_filter |= Q(user_id=user_id)
        if user_email:
            teacher_filter |= Q(email__iexact=user_email)
        if user_phone:
            teacher_filter |= Q(phone=user_phone)
        if teacher_filter:
            teacher_ids = {
                int(teacher_id)
                for teacher_id in SubjectTeacher.objects.filter(teacher_filter).values_list("id", flat=True)
                if teacher_id
            }

        assignment_rows = (
            ClassTeacher.objects.filter(teacher_id__in=teacher_ids).values_list("school_class_id", "section").distinct()
            if teacher_ids
            else []
        )
        assignment_keys = {(int(class_id), str(section or "").strip().upper()) for class_id, section in assignment_rows}
        assignment_class_ids = {class_id for class_id, _section in assignment_keys}
        if getattr(user, "role", "") == getattr(User, "ROLE_TEACHER", "TEACHER") and not assignment_keys:
            return Response([])
        if assignment_class_ids:
            rows = rows.filter(id__in=assignment_class_ids)

        out = []
        for row in rows:
            sections = row.sections or []
            if sections:
                for section in sections:
                    normalized_section = str(section).strip().upper()
                    if getattr(user, "role", "") == getattr(User, "ROLE_STUDENT", "STUDENT"):
                        student_section = (getattr(student, "section", "") or "").strip().upper()
                        if student_section and student_section != normalized_section:
                            continue
                    if assignment_keys and (int(row.id), normalized_section) not in assignment_keys:
                        continue
                    out.append(
                        {
                            "value": f"{row.id}:{normalized_section}",
                            "label": f"{row.name} ({normalized_section})",
                            "school_class": row.id,
                            "section": normalized_section,
                        }
                    )
            else:
                if assignment_keys and (int(row.id), "") not in assignment_keys:
                    continue
                out.append(
                    {
                        "value": f"{row.id}:",
                        "label": row.name,
                        "school_class": row.id,
                        "section": "",
                    }
                )
        return Response(out)


class SectionViewSet(StandardModelViewSet):
    queryset = Section.objects.all()
    serializer_class = SectionSerializer


class SubjectViewSet(StandardModelViewSet):
    queryset = Subject.objects.select_related("school_class", "subject_teacher").all()
    serializer_class = SubjectSerializer

    def _ensure_write_allowed(self):
        user = getattr(self.request, "user", None)
        if getattr(user, "role", "") == getattr(User, "ROLE_TEACHER", "TEACHER") and not _is_admin_user(user):
            raise PermissionDenied("Teacher is not allowed to create, edit, or delete subjects.")

    def get_queryset(self):
        user = getattr(self.request, "user", None)
        queryset = super().get_queryset()
        if getattr(user, "role", "") == getattr(User, "ROLE_TEACHER", "TEACHER") and not _is_admin_user(user):
            teacher_ids = _resolve_subject_teacher_ids_for_user(user)
            if not teacher_ids:
                return queryset.none()
            queryset = queryset.filter(subject_teacher_id__in=teacher_ids)
        school_class_id = self.request.query_params.get("school_class") or self.request.query_params.get("class")
        if school_class_id:
            queryset = queryset.filter(school_class_id=school_class_id)
        section = (self.request.query_params.get("section") or "").strip().upper()
        if section:
            queryset = queryset.filter(section=section)
        return queryset

    def perform_create(self, serializer):
        self._ensure_write_allowed()
        serializer.save()

    def perform_update(self, serializer):
        self._ensure_write_allowed()
        serializer.save()

    def perform_destroy(self, instance):
        self._ensure_write_allowed()
        instance.delete()

    @action(detail=False, methods=["get"], url_path="options")
    def options(self, request):
        queryset = self.get_queryset().order_by("code", "name")
        q = (request.query_params.get("q") or "").strip()
        if q:
            queryset = queryset.filter(Q(name__icontains=q) | Q(code__icontains=q))
        queryset = queryset[:50]
        data = [
            {
                "value": row.id,
                "label": f"{row.code} - {row.name}" if row.code else row.name,
                "subject_teacher": row.subject_teacher_id,
                "subject_teacher_label": row.subject_teacher_label,
            }
            for row in queryset
        ]
        return Response(data)


class SubjectTeacherViewSet(StandardModelViewSet):
    queryset = SubjectTeacher.objects.select_related("user").all()
    serializer_class = SubjectTeacherSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        q = (self.request.query_params.get("q") or "").strip()
        if q:
            queryset = queryset.filter(
                Q(name__icontains=q)
                | Q(teacher_code__icontains=q)
                | Q(email__icontains=q)
                | Q(phone__icontains=q)
                | Q(user__username__icontains=q)
                | Q(user__email__icontains=q)
            )
        return queryset.order_by("teacher_code", "name", "id")

    def perform_create(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="teachers")
        serializer.save()

    def perform_update(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="teachers")
        serializer.save()

    def perform_destroy(self, instance):
        _ensure_teacher_write_allowed(self.request, resource_label="teachers")
        instance.delete()

    @action(detail=False, methods=["get"], url_path="options")
    def options(self, request):
        rows = SubjectTeacher.objects.all().order_by("teacher_code", "name")
        return Response([{"value": row.id, "label": f"{row.teacher_code} - {row.name}"} for row in rows])

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        teacher = self.get_object()
        return _reset_linked_user_password(request, getattr(teacher, "user", None), default_prefix="Tea")


class ClassTeacherViewSet(StandardModelViewSet):
    queryset = ClassTeacher.objects.select_related("school_class", "teacher").all()
    serializer_class = ClassTeacherSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        q = (self.request.query_params.get("q") or "").strip()
        if q:
            queryset = queryset.filter(
                Q(school_class__name__icontains=q)
                | Q(section__icontains=q)
                | Q(teacher__name__icontains=q)
                | Q(teacher__teacher_code__icontains=q)
                | Q(teacher__email__icontains=q)
                | Q(teacher__phone__icontains=q)
            )
        return queryset.order_by("school_class_id", "section", "id")

    def perform_create(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="class teachers")
        serializer.save()

    def perform_update(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="class teachers")
        serializer.save()

    def perform_destroy(self, instance):
        _ensure_teacher_write_allowed(self.request, resource_label="class teachers")
        instance.delete()


class RoomViewSet(StandardModelViewSet):
    queryset = Room.objects.all()
    serializer_class = RoomSerializer


class DesignationViewSet(StandardModelViewSet):
    queryset = Designation.objects.all()
    serializer_class = DesignationSerializer


class StudentViewSet(StandardModelViewSet):
    queryset = Student.objects.select_related("user", "school_class", "parent").all()
    serializer_class = StudentSerializer

    def _ensure_student_write_allowed(self):
        user = getattr(self.request, "user", None)
        if not _is_admin_user(user):
            raise PermissionDenied("Only admin can create, edit, or delete students.")

    def get_queryset(self):
        queryset = super().get_queryset()
        user = getattr(self.request, "user", None)
        role = getattr(user, "role", "")
        is_admin = _is_admin_user(user)

        roll_mode = str(self.request.query_params.get("roll_mode") or "").strip()
        if roll_mode and role == getattr(User, "ROLE_TEACHER", "TEACHER") and not is_admin:
            teacher_ids = _resolve_subject_teacher_ids_for_user(user)
            assignments = list(
                ClassTeacher.objects.filter(teacher_id__in=teacher_ids).values_list("school_class_id", "section")
            )
            if not assignments:
                raise PermissionDenied("Only class teacher can access roll management.")
            scope_q = Q()
            for class_id, section_value in assignments:
                scope_q |= Q(school_class_id=class_id, section=(section_value or "").strip().upper())
            queryset = queryset.filter(scope_q)

        class_id = (self.request.query_params.get("class") or self.request.query_params.get("school_class") or "").strip()
        if class_id:
            queryset = queryset.filter(school_class_id=class_id)

        section = (self.request.query_params.get("section") or "").strip().upper()
        if section:
            queryset = queryset.filter(section=section)

        year = (self.request.query_params.get("year") or "").strip()
        if year.isdigit():
            queryset = queryset.filter(created_at__year=int(year))

        q = (self.request.query_params.get("q") or "").strip()
        if q:
            name_q = (
                Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(email__icontains=q)
                | Q(phone__icontains=q)
                | Q(user__username__icontains=q)
                | Q(user__email__icontains=q)
            )
            if q.isdigit():
                name_q |= Q(roll_no=int(q))
            queryset = queryset.filter(name_q)

        # Default ordering: class -> section -> roll (then name).
        return queryset.order_by("school_class_id", "section", F("roll_no").asc(nulls_last=True), "first_name", "last_name", "id")

    def perform_create(self, serializer):
        self._ensure_student_write_allowed()
        serializer.save()

    def perform_update(self, serializer):
        self._ensure_student_write_allowed()
        serializer.save()

    def perform_destroy(self, instance):
        self._ensure_student_write_allowed()
        instance.delete()

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        student = self.get_object()
        return _reset_linked_user_password(request, getattr(student, "user", None), default_prefix="Stu")

    @action(detail=True, methods=["post"], url_path="change-roll")
    def change_roll(self, request, pk=None):
        student = self.get_object()
        user = getattr(request, "user", None)
        if not user:
            return Response({"detail": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED)

        is_admin = _is_admin_user(user)
        if not is_admin:
            if getattr(user, "role", "") != getattr(User, "ROLE_TEACHER", "TEACHER"):
                return Response({"detail": "Only class teacher can change roll."}, status=status.HTTP_403_FORBIDDEN)
            teacher_ids = _resolve_subject_teacher_ids_for_user(user)
            section_value = (getattr(student, "section", "") or "").strip().upper()
            allowed = ClassTeacher.objects.filter(
                teacher_id__in=teacher_ids,
                school_class_id=getattr(student, "school_class_id", None),
                section=section_value,
            ).exists()
            if not allowed:
                return Response({"detail": "You can only change rolls for your assigned class."}, status=status.HTTP_403_FORBIDDEN)

        raw = request.data.get("roll_no")
        try:
            roll_no = int(raw)
        except Exception:
            return Response({"detail": "roll_no must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        if roll_no < 1:
            return Response({"detail": "roll_no must be a positive integer."}, status=status.HTTP_400_BAD_REQUEST)

        section_value = (getattr(student, "section", "") or "").strip().upper()
        exists = (
            Student.objects.filter(school_class_id=student.school_class_id, section=section_value, roll_no=roll_no)
            .exclude(id=student.id)
            .exists()
        )
        if exists:
            return Response({"detail": "This roll number is already used in the selected class/section."}, status=status.HTTP_400_BAD_REQUEST)

        student.roll_no = roll_no
        student.save(update_fields=["roll_no"])
        return Response(self.get_serializer(student).data)


class ParentProfileViewSet(StandardModelViewSet):
    queryset = ParentProfile.objects.select_related("user").all()
    serializer_class = ParentProfileSerializer


class ClassroomViewSet(StandardModelViewSet):
    queryset = Classroom.objects.select_related("teacher").all()
    serializer_class = ClassroomSerializer


class EnrollmentViewSet(StandardModelViewSet):
    queryset = Enrollment.objects.select_related("classroom", "student").all()
    serializer_class = EnrollmentSerializer


class LiveClassViewSet(StandardModelViewSet):
    queryset = LiveClass.objects.select_related("classroom", "created_by").all()
    serializer_class = LiveClassSerializer


class SpecialLiveClassViewSet(StandardModelViewSet):
    queryset = SpecialLiveClass.objects.select_related("school_class", "created_by").all()
    serializer_class = SpecialLiveClassSerializer

    def get_queryset(self):
        user = getattr(self.request, "user", None)
        role = getattr(user, "role", "")
        queryset = super().get_queryset()

        date_str = (self.request.query_params.get("date") or "").strip()
        from_str = (self.request.query_params.get("from") or "").strip()
        to_str = (self.request.query_params.get("to") or "").strip()
        class_id = (self.request.query_params.get("class") or self.request.query_params.get("school_class") or "").strip()
        section = (self.request.query_params.get("section") or "").strip().upper()
        q = (self.request.query_params.get("q") or "").strip()

        if date_str:
            dt = parse_date(date_str)
            if dt:
                queryset = queryset.filter(date=dt)
        else:
            d1 = parse_date(from_str) if from_str else None
            d2 = parse_date(to_str) if to_str else None
            if d1:
                queryset = queryset.filter(date__gte=d1)
            if d2:
                queryset = queryset.filter(date__lte=d2)

        if class_id:
            queryset = queryset.filter(school_class_id=class_id)
        if section:
            queryset = queryset.filter(section=section)
        if q:
            queryset = queryset.filter(Q(title__icontains=q) | Q(description__icontains=q))

        if role != getattr(User, "ROLE_ADMIN", "ADMIN"):
            queryset = queryset.filter(is_active=True)

        if role == getattr(User, "ROLE_PARENT", "PARENT"):
            class_ids = (
                Student.objects.filter(parent=user)
                .exclude(school_class__isnull=True)
                .values_list("school_class_id", flat=True)
                .distinct()
            )
            queryset = queryset.filter(school_class_id__in=class_ids) if class_ids else queryset.none()

        if role == getattr(User, "ROLE_STUDENT", "STUDENT"):
            student_class_id = (
                Student.objects.filter(user=user)
                .exclude(school_class__isnull=True)
                .values_list("school_class_id", flat=True)
                .first()
            )
            queryset = queryset.filter(school_class_id=student_class_id) if student_class_id else queryset.none()

        return queryset.order_by("date", "start_time", "id")

    def perform_create(self, serializer):
        _ensure_syllabus_write_allowed(self.request)
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        _ensure_syllabus_write_allowed(self.request)
        serializer.save()

    def perform_destroy(self, instance):
        _ensure_syllabus_write_allowed(self.request)
        instance.delete()

    @action(detail=True, methods=["post"], url_path="generate-meet")
    def generate_meet(self, request, pk=None):
        obj = self.get_object()
        if obj.meet_link:
            return Response({"detail": "Meet link already exists."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            return self._generate_meet_for_obj(obj, regenerate=False)
        except Exception as exc:
            return Response({"detail": str(exc) or "Failed to generate Meet link."}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="regenerate-meet")
    def regenerate_meet(self, request, pk=None):
        obj = self.get_object()
        try:
            return self._generate_meet_for_obj(obj, regenerate=True)
        except Exception as exc:
            return Response({"detail": str(exc) or "Failed to regenerate Meet link."}, status=status.HTTP_400_BAD_REQUEST)

    def _generate_meet_for_obj(self, obj, regenerate: bool):
        tz = timezone.get_current_timezone()
        start_dt = timezone.make_aware(datetime.datetime.combine(obj.date, obj.start_time), tz)
        end_dt = timezone.make_aware(datetime.datetime.combine(obj.date, obj.end_time), tz)

        payload = {
            "summary": obj.title or "Special Class",
            "description": f"Special Class: {obj.school_class.name}{f' ({obj.section})' if obj.section else ''}",
            "start": {"dateTime": start_dt.isoformat(), "timeZone": settings.TIME_ZONE},
            "end": {"dateTime": end_dt.isoformat(), "timeZone": settings.TIME_ZONE},
            "conferenceData": {
                "createRequest": {
                    "requestId": uuid.uuid4().hex,
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
        }

        if regenerate and obj.meet_event_id:
            try:
                delete_calendar_event(obj.meet_event_id)
            except Exception:
                pass
            obj.meet_event_id = ""
            obj.meet_link = ""

        created = create_calendar_event_with_meet(payload)
        meet_link = getattr(created, "meet_link", "") or ""
        event_id = getattr(created, "event_id", "") or ""
        if not meet_link:
            raise RuntimeError("Meet link not found in Google response.")

        obj.meet_link = meet_link
        obj.meet_event_id = event_id
        obj.save(update_fields=["meet_link", "meet_event_id", "updated_at"])
        return Response(self.get_serializer(obj).data)


class AttendanceViewSet(StandardModelViewSet):
    queryset = AttendanceRecord.objects.select_related("classroom", "student").all()
    serializer_class = AttendanceRecordSerializer


class AcademicAttendanceViewSet(StandardModelViewSet):
    queryset = AcademicAttendanceRecord.objects.select_related("school_class", "student", "student__parent", "student__user").all()
    serializer_class = AcademicAttendanceRecordSerializer

    def get_queryset(self):
        user = getattr(self.request, "user", None)
        queryset = super().get_queryset()

        school_class_id = self.request.query_params.get("class") or self.request.query_params.get("school_class")
        if school_class_id:
            queryset = queryset.filter(school_class_id=school_class_id)
        section = (self.request.query_params.get("section") or "").strip().upper()
        if section:
            queryset = queryset.filter(section=section)

        date_raw = self.request.query_params.get("date")
        if date_raw:
            dt = parse_date(date_raw) if isinstance(date_raw, str) else None
            if dt:
                queryset = queryset.filter(date=dt)
        start_raw = self.request.query_params.get("start")
        end_raw = self.request.query_params.get("end")
        if start_raw and end_raw:
            start = parse_date(start_raw) if isinstance(start_raw, str) else None
            end = parse_date(end_raw) if isinstance(end_raw, str) else None
            if start and end:
                queryset = queryset.filter(date__gte=start, date__lte=end)

        user_role = getattr(user, "role", "")
        if user_role == getattr(User, "ROLE_PARENT", "PARENT"):
            return queryset.filter(student__parent=user)
        if user_role == getattr(User, "ROLE_STUDENT", "STUDENT"):
            return queryset.filter(student__user=user)
        return queryset
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated_data = serializer.validated_data

        school_class = validated_data.get("school_class")
        section = (validated_data.get("section") or "").strip().upper()
        student = validated_data.get("student")
        date = validated_data.get("date")
        status_val = validated_data.get("status") or AcademicAttendanceRecord.STATUS_PRESENT
        note_val = validated_data.get("note") or ""

        if not school_class or not student or not date:
            return Response({"detail": "school_class, student, and date are required."}, status=status.HTTP_400_BAD_REQUEST)

        if not school_class.sections:
            section = ""

        holiday = _get_holiday_for_date(date)
        if holiday:
            return Response(
                {"detail": f"Attendance is disabled for holiday: {holiday.get('title') or 'Holiday'}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        obj, created = AcademicAttendanceRecord.objects.update_or_create(
            school_class=school_class,
            section=section,
            student=student,
            date=date,
            defaults={"status": status_val, "note": note_val},
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)



    @action(detail=False, methods=["get"], url_path="sheet")
    def sheet(self, request):
        school_class_id = request.query_params.get("class") or request.query_params.get("school_class")
        section = (request.query_params.get("section") or "").strip().upper()
        date_raw = request.query_params.get("date")
        dt = parse_date(date_raw) if isinstance(date_raw, str) else None
        if not school_class_id or not dt:
            return Response({"detail": "class and date are required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            school_class = SchoolClass.objects.get(id=school_class_id)
        except SchoolClass.DoesNotExist:
            return Response({"detail": "Class not found."}, status=status.HTTP_404_NOT_FOUND)

        holiday = _get_holiday_for_date(dt)

        students_queryset = Student.objects.filter(school_class_id=school_class_id)
        class_sections = school_class.sections or []
        if class_sections:
            if not section:
                return Response({"detail": "section is required for this class."}, status=status.HTTP_400_BAD_REQUEST)
            students_queryset = students_queryset.filter(section=section)
        else:
            section = ""
        students_queryset = students_queryset.order_by(F("roll_no").asc(nulls_last=True), "first_name", "last_name", "id")

        existing_records = AcademicAttendanceRecord.objects.filter(
            school_class=school_class,
            section=section,
            date=dt,
            student__in=students_queryset,
        )
        existing_map = {row.student_id: row for row in existing_records}

        class_teacher = ClassTeacher.objects.select_related("teacher", "teacher__user").filter(school_class_id=school_class.id, section=section).first()
        teacher_user = class_teacher.teacher.user if class_teacher and class_teacher.teacher_id and class_teacher.teacher.user_id else None
        teacher_payload = None
        if teacher_user:
            teacher_picture_url = ""
            try:
                if getattr(teacher_user, "profile_picture", None):
                    raw_url = teacher_user.profile_picture.url
                    teacher_picture_url = request.build_absolute_uri(raw_url) if raw_url else ""
            except Exception:
                teacher_picture_url = ""
            teacher_payload = {
                "id": teacher_user.id,
                "username": teacher_user.username,
                "name": (teacher_user.get_full_name() or "").strip() or teacher_user.username,
                "profile_picture_url": teacher_picture_url,
            }
        elif class_teacher and class_teacher.teacher_id:
            teacher_payload = {
                "id": class_teacher.teacher_id,
                "username": "",
                "name": class_teacher.teacher.name,
                "profile_picture_url": "",
            }

        student_rows = []
        for student in students_queryset:
            record = existing_map.get(student.id)
            student_rows.append(
                {
                    "id": student.id,
                    "roll_no": student.roll_no,
                    "name": f"{student.first_name} {student.last_name}".strip(),
                    "status": record.status if record else "",
                    "note": record.note if record else "",
                    "record_id": record.id if record else None,
                }
            )

        return Response(
            {
                "school_class": school_class.id,
                "school_class_label": school_class.name,
                "section": section,
                "date": str(dt),
                "is_holiday": bool(holiday),
                "holiday": holiday,
                "attendance_disabled": bool(holiday),
                "teacher": teacher_payload,
                "students": student_rows,
            }
        )

    @action(detail=False, methods=["post"], url_path="bulk")
    def bulk(self, request):
        school_class_id_raw = request.data.get("class") or request.data.get("school_class")
        section = (request.data.get("section") or "").strip().upper()
        date_raw = request.data.get("date")
        items = request.data.get("items", [])

        dt = parse_date(date_raw) if isinstance(date_raw, str) else None
        try:
            school_class_id = int(school_class_id_raw)
        except (TypeError, ValueError):
            school_class_id = None
        if not school_class_id or not dt:
            return Response({"detail": "class and date are required."}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(items, list):
            return Response({"detail": "items must be a list."}, status=status.HTTP_400_BAD_REQUEST)
        if not items:
            return Response({"detail": "At least one attendance item is required."}, status=status.HTTP_400_BAD_REQUEST)

        holiday = _get_holiday_for_date(dt)
        if holiday:
            return Response(
                {"detail": f"Attendance is disabled for holiday: {holiday.get('title') or 'Holiday'}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            school_class = SchoolClass.objects.get(id=school_class_id)
        except SchoolClass.DoesNotExist:
            return Response({"detail": "Class not found."}, status=status.HTTP_404_NOT_FOUND)

        if not school_class.sections:
            section = ""
        elif section not in school_class.sections:
            return Response(
                {"detail": f"section must be one of: {', '.join(school_class.sections)}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        normalized_items = []
        student_ids = set()
        valid_statuses = {
            AcademicAttendanceRecord.STATUS_PRESENT,
            AcademicAttendanceRecord.STATUS_ABSENT,
            AcademicAttendanceRecord.STATUS_LATE,
        }
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                return Response(
                    {"detail": f"items[{index}] must be an object."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                student_id = int(item.get("student"))
            except (TypeError, ValueError):
                return Response(
                    {"detail": f"items[{index}].student must be a valid student ID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if student_id in student_ids:
                return Response(
                    {"detail": f"Student {student_id} appears more than once."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            student_ids.add(student_id)

            status_value = str(item.get("status") or "").strip().upper()
            if status_value not in valid_statuses:
                return Response(
                    {"detail": f"items[{index}].status must be PRESENT, ABSENT, or LATE."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            note_value = item.get("note") or ""
            if not isinstance(note_value, str) or len(note_value) > 300:
                return Response(
                    {"detail": f"items[{index}].note must be a string of at most 300 characters."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            normalized_items.append(
                {
                    "student_id": student_id,
                    "status": status_value,
                    "note": note_value.strip(),
                }
            )

        student_sections = dict(
            Student.objects.filter(id__in=student_ids, school_class_id=school_class.id).values_list("id", "section")
        )
        for item in normalized_items:
            if item["student_id"] not in student_sections:
                return Response(
                    {"detail": f"Student {item['student_id']} does not belong to this class."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if school_class.sections and (student_sections[item["student_id"]] or "").strip().upper() != section:
                return Response(
                    {"detail": f"Student {item['student_id']} does not belong to section {section}."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        results = []
        with transaction.atomic():
            for item in normalized_items:
                row, _ = AcademicAttendanceRecord.objects.update_or_create(
                    school_class=school_class,
                    section=section,
                    student_id=item["student_id"],
                    date=dt,
                    defaults={"status": item["status"], "note": item["note"]},
                )
                results.append(row)

        return Response(AcademicAttendanceRecordSerializer(results, many=True).data)

    @action(detail=False, methods=["get"], url_path="calendar")
    def calendar(self, request):
        school_class_id = request.query_params.get("class") or request.query_params.get("school_class")
        section = (request.query_params.get("section") or "").strip().upper()
        start_raw = request.query_params.get("start")
        end_raw = request.query_params.get("end")
        start = parse_date(start_raw) if isinstance(start_raw, str) else None
        end = parse_date(end_raw) if isinstance(end_raw, str) else None
        if not school_class_id or not start or not end:
            return Response({"detail": "class, start, end are required."}, status=status.HTTP_400_BAD_REQUEST)

        queryset = AcademicAttendanceRecord.objects.filter(school_class_id=school_class_id, date__gte=start, date__lte=end)
        if section:
            queryset = queryset.filter(section=section)
        grouped = (
            queryset.values("date")
            .annotate(
                count=Count("id"),
                present=Count("id", filter=Q(status=AcademicAttendanceRecord.STATUS_PRESENT)),
                absent=Count("id", filter=Q(status=AcademicAttendanceRecord.STATUS_ABSENT)),
                late=Count("id", filter=Q(status=AcademicAttendanceRecord.STATUS_LATE)),
            )
            .order_by("date")
        )
        out = [
            {
                "date": str(row["date"]),
                "count": row["count"],
                "present": row["present"],
                "absent": row["absent"],
                "late": row["late"],
            }
            for row in grouped
        ]

        existing_dates = {row["date"] for row in out if row.get("date")}
        cur = start
        one_day = datetime.timedelta(days=1)
        while cur <= end:
            cur_key = str(cur)
            if cur_key not in existing_dates:
                hol = _get_holiday_for_date(cur)
                if hol:
                    out.append(
                        {
                            "date": cur_key,
                            "count": 1,
                            "present": 0,
                            "absent": 0,
                            "late": 0,
                            "is_holiday": True,
                            "holiday": hol,
                        }
                    )
            cur += one_day

        return Response(sorted(out, key=lambda row: row.get("date") or ""))

    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        user = getattr(request, "user", None)
        school_class_id = request.query_params.get("class") or request.query_params.get("school_class")
        section = (request.query_params.get("section") or "").strip().upper()
        month = (request.query_params.get("month") or "").strip()
        if not school_class_id or not month or len(month) != 7:
            return Response({"detail": "class and month (YYYY-MM) are required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            year = int(month[:4])
            mon = int(month[5:7])
            start = datetime.date(year, mon, 1)
            end = datetime.date(year, mon + 1, 1) - datetime.timedelta(days=1) if mon < 12 else datetime.date(year, 12, 31)
        except Exception:
            return Response({"detail": "Invalid month."}, status=status.HTTP_400_BAD_REQUEST)

        students_queryset = Student.objects.filter(school_class_id=school_class_id)
        if section:
            students_queryset = students_queryset.filter(section=section)
        if getattr(user, "role", "") == getattr(User, "ROLE_PARENT", "PARENT"):
            students_queryset = students_queryset.filter(parent=user)
        if getattr(user, "role", "") == getattr(User, "ROLE_STUDENT", "STUDENT"):
            students_queryset = students_queryset.filter(user=user)

        records = AcademicAttendanceRecord.objects.filter(school_class_id=school_class_id, date__gte=start, date__lte=end)
        if section:
            records = records.filter(section=section)
        if getattr(user, "role", "") == getattr(User, "ROLE_PARENT", "PARENT"):
            records = records.filter(student__parent=user)
        if getattr(user, "role", "") == getattr(User, "ROLE_STUDENT", "STUDENT"):
            records = records.filter(student__user=user)

        agg_rows = (
            records.values("student_id")
            .annotate(
                present=Count("id", filter=Q(status=AcademicAttendanceRecord.STATUS_PRESENT)),
                absent=Count("id", filter=Q(status=AcademicAttendanceRecord.STATUS_ABSENT)),
                late=Count("id", filter=Q(status=AcademicAttendanceRecord.STATUS_LATE)),
            )
        )
        agg_map = {row["student_id"]: row for row in agg_rows}

        out = []
        for student in students_queryset.order_by(F("roll_no").asc(nulls_last=True), "first_name", "last_name", "id"):
            agg = agg_map.get(student.id, {})
            out.append(
                {
                    "id": student.id,
                    "roll_no": student.roll_no,
                    "name": f"{student.first_name} {student.last_name}".strip(),
                    "present": agg.get("present", 0),
                    "absent": agg.get("absent", 0),
                    "late": agg.get("late", 0),
                }
            )

        return Response({"class": int(school_class_id), "section": section, "month": month, "students": out})

    @action(detail=False, methods=["get"], url_path="month-grid")
    def month_grid(self, request):
        school_class_id = request.query_params.get("class") or request.query_params.get("school_class")
        section = (request.query_params.get("section") or "").strip().upper()
        month = (request.query_params.get("month") or "").strip()
        if not school_class_id or not month or len(month) != 7:
            return Response({"detail": "class and month (YYYY-MM) are required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            year = int(month[:4])
            mon = int(month[5:7])
            start = datetime.date(year, mon, 1)
            end = datetime.date(year, mon + 1, 1) - datetime.timedelta(days=1) if mon < 12 else datetime.date(year, 12, 31)
        except Exception:
            return Response({"detail": "Invalid month."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            school_class = SchoolClass.objects.get(id=school_class_id)
        except SchoolClass.DoesNotExist:
            return Response({"detail": "Class not found."}, status=status.HTTP_404_NOT_FOUND)

        class_sections = school_class.sections or []
        if class_sections:
            if not section:
                return Response({"detail": "section is required for this class."}, status=status.HTTP_400_BAD_REQUEST)
        else:
            section = ""

        students_queryset = Student.objects.filter(school_class_id=school_class_id)
        if section:
            students_queryset = students_queryset.filter(section=section)
        students_queryset = students_queryset.order_by(F("roll_no").asc(nulls_last=True), "first_name", "last_name", "id")

        records = AcademicAttendanceRecord.objects.filter(
            school_class_id=school_class_id,
            section=section,
            date__gte=start,
            date__lte=end,
        ).values("student_id", "date", "status")

        by_student_day = {}
        for row in records:
            sid = row["student_id"]
            day = f"{int(row['date'].day):02d}"
            by_student_day.setdefault(sid, {})[day] = row["status"]

        days = [f"{d:02d}" for d in range(1, end.day + 1)]
        out_students = []
        for student in students_queryset:
            out_students.append(
                {
                    "id": student.id,
                    "roll_no": student.roll_no,
                    "name": f"{student.first_name} {student.last_name}".strip(),
                    "days": by_student_day.get(student.id, {}),
                }
            )

        return Response(
            {
                "class": int(school_class_id),
                "school_class_label": school_class.name,
                "section": section,
                "month": month,
                "days": days,
                "students": out_students,
            }
        )


class GradeScaleViewSet(StandardModelViewSet):
    queryset = GradeScale.objects.all()
    serializer_class = GradeScaleSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        active = self.request.query_params.get("active")
        if active is not None:
            active_value = active.strip().lower()
            if active_value in {"true", "1"}:
                queryset = queryset.filter(is_active=True)
            elif active_value in {"false", "0"}:
                queryset = queryset.filter(is_active=False)
            else:
                raise ValidationError({"active": "Use true or false."})

        exam_id = self.request.query_params.get("exam")
        if exam_id is not None:
            try:
                exam_id = int(exam_id)
            except (TypeError, ValueError):
                raise ValidationError({"exam": "Use a valid exam ID."})
            queryset = queryset.filter(exam_id=exam_id)

        exam_type = self.request.query_params.get("exam_type")
        if exam_type is not None:
            queryset = queryset.filter(exam_type=exam_type)
        return queryset

    def _ensure_admin_write_allowed(self):
        if not _is_admin_user(getattr(self.request, "user", None)):
            raise PermissionDenied("Only administrators can manage grade scales.")

    def perform_create(self, serializer):
        self._ensure_admin_write_allowed()
        serializer.save()

    def perform_update(self, serializer):
        self._ensure_admin_write_allowed()
        serializer.save()

    def perform_destroy(self, instance):
        self._ensure_admin_write_allowed()
        instance.delete()


class ExamTypeViewSet(StandardModelViewSet):
    queryset = ExamType.objects.all().order_by("name")
    serializer_class = ExamTypeSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        active = self.request.query_params.get("active")
        if active is None:
            return queryset
        active_value = active.strip().lower()
        if active_value in {"true", "1"}:
            return queryset.filter(is_active=True)
        if active_value in {"false", "0"}:
            return queryset.filter(is_active=False)
        raise ValidationError({"active": "Use true or false."})

    def _ensure_admin_write_allowed(self):
        if not _is_admin_user(getattr(self.request, "user", None)):
            raise PermissionDenied("Only administrators can manage exam types.")

    def perform_create(self, serializer):
        self._ensure_admin_write_allowed()
        serializer.save()

    def perform_update(self, serializer):
        self._ensure_admin_write_allowed()
        serializer.save()

    def perform_destroy(self, instance):
        self._ensure_admin_write_allowed()
        instance.delete()


class ExamViewSet(StandardModelViewSet):
    queryset = Exam.objects.select_related("class_name", "subject").all()
    serializer_class = ExamSerializer

    @action(detail=True, methods=["post"], url_path="generate-results")
    def generate_results(self, request, pk=None):
        exam = self.get_object()
        if exam.status == Exam.STATUS_PUBLISHED:
            return Response({"detail": "Published results cannot be regenerated."}, status=status.HTTP_400_BAD_REQUEST)

        students = list(
            Student.objects.filter(school_class_id=exam.class_name_id, section=exam.section).order_by(
                F("roll_no").asc(nulls_last=True), "first_name", "last_name", "id"
            )
        )
        if not students:
            return Response({"detail": "No students found for this exam's class and section."}, status=status.HTTP_400_BAD_REQUEST)

        mark_queryset = StudentExamMark.objects.filter(
            exam=exam,
            student__school_class_id=exam.class_name_id,
            student__section=exam.section,
        )
        if exam.subject_id:
            mark_queryset = mark_queryset.filter(subject_id=exam.subject_id)
        marks = list(mark_queryset.select_related("student", "subject"))
        if not marks:
            return Response({"detail": "No marks have been entered for this exam."}, status=status.HTTP_400_BAD_REQUEST)

        if exam.subject_id:
            subjects = [exam.subject]
        else:
            subjects = list(
                Subject.objects.filter(school_class_id=exam.class_name_id, section=exam.section).order_by("code", "id")
            )
            if not subjects:
                subjects = sorted({mark.subject_id: mark.subject for mark in marks}.values(), key=lambda subject: subject.code)

        marks_by_student = {}
        marks_by_student_subject = {}
        for mark in marks:
            marks_by_student.setdefault(mark.student_id, []).append(mark)
            marks_by_student_subject[(mark.student_id, mark.subject_id)] = mark

        if request.data.get("require_all_marks") is True:
            missing_count = sum(
                1
                for student in students
                for subject in subjects
                if (student.id, subject.id) not in marks_by_student_subject
                or marks_by_student_subject[(student.id, subject.id)].marks_obtained is None
            )
            if missing_count:
                return Response(
                    {"detail": f"Marks are missing for {missing_count} student/subject combinations."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        result_data = []
        grade_scale = _get_grade_scale(exam=exam, exam_type=exam.exam_type)
        student_by_id = {student.id: student for student in students}
        for student_id, student_marks in marks_by_student.items():
            student = student_by_id.get(student_id)
            if not student:
                continue
            scored_marks = [mark for mark in student_marks if mark.marks_obtained is not None]
            if not scored_marks:
                continue
            if any(mark.subject.full_marks <= 0 for mark in scored_marks):
                return Response(
                    {"detail": "Subject full marks must be greater than zero to generate results."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            total_marks = sum((mark.marks_obtained for mark in scored_marks), Decimal("0.00"))
            average_marks = total_marks / len(scored_marks)
            percentage = sum(
                (
                    Decimal(mark.marks_obtained) * Decimal("100")
                    / Decimal(str(mark.subject.full_marks))
                    for mark in scored_marks
                ),
                Decimal("0.00"),
            ) / len(scored_marks)
            subject_details = []
            grade_points = []
            graded_marks = []
            for mark in sorted(scored_marks, key=lambda row: row.subject_id):
                subject_percentage = (
                    Decimal(mark.marks_obtained) * Decimal("100") / Decimal(str(mark.subject.full_marks))
                )
                grade, points, grade_is_pass = _grade_for_percentage(subject_percentage, grade_scale)
                grade_points.append(points)
                graded_marks.append((mark, grade_is_pass))
                subject_details.append(
                    {
                        "subject_id": mark.subject_id,
                        "subject_name": mark.subject.name,
                        "marks_obtained": float(mark.marks_obtained),
                        "full_marks": mark.subject.full_marks,
                        "grade": grade,
                    }
                )
            is_passed = all(
                mark.marks_obtained >= mark.subject.pass_marks and grade_is_pass
                for mark, grade_is_pass in graded_marks
            )
            final_grade, _, final_grade_is_pass = _grade_for_percentage(percentage, grade_scale)
            if not is_passed and final_grade_is_pass:
                final_grade = next((row[0] for row in reversed(grade_scale) if not row[4]), "F")
            gpa = (
                (sum(grade_points, Decimal("0.00")) / len(grade_points)).quantize(Decimal("0.01"))
                if is_passed
                else Decimal("0.00")
            )
            result_data.append(
                {
                    "student": student,
                    "total_marks": total_marks.quantize(Decimal("0.01")),
                    "average_marks": average_marks.quantize(Decimal("0.01")),
                    "gpa": gpa,
                    "final_grade": final_grade,
                    "is_passed": is_passed,
                    "details": {"subjects": subject_details},
                }
            )

        if not result_data:
            return Response({"detail": "No scored marks are available to generate results."}, status=status.HTTP_400_BAD_REQUEST)

        result_data.sort(key=lambda row: (-row["total_marks"], row["student"].id))
        actor = request.user if request.user.is_authenticated else None
        created = 0
        updated = 0
        now = timezone.now()
        with transaction.atomic():
            previous_total = None
            current_rank = 0
            for index, row in enumerate(result_data, start=1):
                if row["total_marks"] != previous_total:
                    current_rank = index
                    previous_total = row["total_marks"]
                _, was_created = Result.objects.update_or_create(
                    student=row["student"],
                    exam=exam,
                    defaults={
                        "total_marks": row["total_marks"],
                        "average_marks": row["average_marks"],
                        "gpa": row["gpa"],
                        "final_grade": row["final_grade"],
                        "is_passed": row["is_passed"],
                        "rank": current_rank,
                        "published_status": Result.STATUS_GENERATED,
                        "details": row["details"],
                        "generated_at": now,
                        "published_at": None,
                    },
                )
                created += int(was_created)
                updated += int(not was_created)

            exam.status = Exam.STATUS_FINALIZED
            exam.save(update_fields=["status", "updated_at"])
            AuditLog.objects.create(
                action_type=AuditLog.ACTION_RESULT_GENERATE,
                user=actor,
                details={"exam_id": exam.id, "created": created, "updated": updated},
            )

        return Response({"created": created, "updated": updated, "status": exam.status})

    @action(detail=True, methods=["post"], url_path="publish")
    def publish(self, request, pk=None):
        exam = self.get_object()
        actor = request.user if request.user.is_authenticated else None
        if actor is None:
            raise PermissionDenied("Authentication is required to publish results.")

        note = request.data.get("note", "")
        if not isinstance(note, str):
            raise ValidationError({"note": "Note must be a string."})
        now = timezone.now()
        with transaction.atomic():
            published = Result.objects.filter(exam=exam).update(
                published_status=Result.STATUS_PUBLISHED,
                published_at=now,
            )
            exam.status = Exam.STATUS_PUBLISHED
            exam.save(update_fields=["status", "updated_at"])
            ResultPublishLog.objects.create(exam=exam, published_by=actor, note=note[:255])
            AuditLog.objects.create(
                action_type=AuditLog.ACTION_RESULT_PUBLISH,
                user=actor,
                details={"exam_id": exam.id, "published": published, "note": note[:255]},
            )
        return Response({"published": published, "status": exam.status})

    @action(detail=True, methods=["get"], url_path="analytics")
    def analytics(self, request, pk=None):
        exam = self.get_object()
        results = Result.objects.filter(exam=exam).select_related("student")
        students_total = results.count()
        passed = results.filter(is_passed=True).count()
        failed = results.filter(is_passed=False).count()
        pass_percentage = round((passed * 100 / students_total) if students_total else 0, 2)
        toppers = [
            {
                "student_id": result.student_id,
                "rank": result.rank,
                "first_name": result.student.first_name,
                "last_name": result.student.last_name,
                "total_marks": float(result.total_marks),
                "gpa": float(result.gpa),
            }
            for result in results.order_by("rank", "-total_marks", "student_id")[:5]
        ]
        subject_performance = [
            {
                "subject_id": row["subject_id"],
                "subject_code": row["subject__code"],
                "subject_name": row["subject__name"],
                "avg_marks": round(float(row["avg_marks"] or 0), 2),
                "count": row["count"],
            }
            for row in StudentExamMark.objects.filter(exam=exam)
            .values("subject_id", "subject__code", "subject__name")
            .annotate(avg_marks=Avg("marks_obtained"), count=Count("marks_obtained"))
            .order_by("subject__code")
        ]
        return Response(
            {
                "students_total": students_total,
                "pass_percentage": pass_percentage,
                "failed": failed,
                "toppers": toppers,
                "subject_performance": subject_performance,
            }
        )


class StudentExamMarkViewSet(StandardModelViewSet):
    queryset = StudentExamMark.objects.select_related("student", "exam", "subject").all()
    serializer_class = StudentExamMarkSerializer
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    @action(detail=False, methods=["get"], url_path="sheet")
    def sheet(self, request):
        raw_exam_id = request.query_params.get("exam")
        try:
            exam_id = int(raw_exam_id)
        except (TypeError, ValueError):
            raise ValidationError({"exam": "A valid exam ID is required."})
        try:
            exam = Exam.objects.select_related("class_name", "subject").get(pk=exam_id)
        except Exam.DoesNotExist:
            return Response({"detail": "Exam not found."}, status=status.HTTP_404_NOT_FOUND)

        students = list(
            Student.objects.filter(school_class_id=exam.class_name_id, section=exam.section).order_by(
                F("roll_no").asc(nulls_last=True), "first_name", "last_name", "id"
            )
        )
        if exam.subject_id:
            subjects = [exam.subject]
        else:
            subjects = list(
                Subject.objects.filter(
                    Q(school_class_id=exam.class_name_id, section=exam.section) | Q(school_class__isnull=True)
                ).order_by("code", "id")
            )
        student_ids = [student.id for student in students]
        mark_queryset = StudentExamMark.objects.filter(exam=exam, student_id__in=student_ids)
        if exam.subject_id:
            mark_queryset = mark_queryset.filter(subject_id=exam.subject_id)
        marks = mark_queryset.order_by("student_id", "subject_id")
        if not subjects:
            subjects = list(
                Subject.objects.filter(id__in=marks.values_list("subject_id", flat=True)).order_by("code", "id")
            )
        exam_data = dict(ExamSerializer(exam).data)
        exam_data["classroom_label"] = exam.classroom_label
        return Response(
            {
                "exam": exam_data,
                "students": [
                    {
                        "id": student.id,
                        "name": f"{student.first_name} {student.last_name}".strip(),
                        "roll_no": student.roll_no,
                    }
                    for student in students
                ],
                "subjects": [
                    {
                        "id": subject.id,
                        "name": subject.name,
                        "code": subject.code,
                        "full_marks": subject.full_marks,
                        "pass_marks": subject.pass_marks,
                    }
                    for subject in subjects
                ],
                "marks": [
                    {
                        "student_id": mark.student_id,
                        "subject_id": mark.subject_id,
                        "marks_obtained": mark.marks_obtained,
                        "grade": mark.grade,
                        "remarks": mark.remarks,
                    }
                    for mark in marks
                ],
            }
        )

    @action(detail=False, methods=["post"], url_path="bulk-upload")
    def bulk_upload(self, request):
        raw_exam_id = request.data.get("exam")
        try:
            exam_id = int(raw_exam_id)
        except (TypeError, ValueError):
            raise ValidationError({"exam": "A valid exam ID is required."})
        try:
            exam = Exam.objects.select_related("class_name").get(pk=exam_id)
        except Exam.DoesNotExist:
            return Response({"detail": "Exam not found."}, status=status.HTTP_404_NOT_FOUND)
        if exam.status == Exam.STATUS_PUBLISHED:
            return Response({"detail": "Marks are locked because results are published."}, status=status.HTTP_400_BAD_REQUEST)

        items = request.data.get("items")
        if not isinstance(items, list):
            raise ValidationError({"items": "Items must be a list."})

        grade_scale = _get_grade_scale(exam=exam, exam_type=exam.exam_type)
        created = 0
        updated = 0
        with transaction.atomic():
            for index, item in enumerate(items):
                if not isinstance(item, dict):
                    raise ValidationError({"items": f"Item {index} must be an object."})
                try:
                    student_id = int(item.get("student"))
                    subject_id = int(item.get("subject"))
                except (TypeError, ValueError):
                    raise ValidationError({"items": f"Item {index} requires valid student and subject IDs."})
                try:
                    student = Student.objects.get(pk=student_id)
                except Student.DoesNotExist:
                    raise ValidationError({"items": f"Student {student_id} was not found."})
                try:
                    subject = Subject.objects.get(pk=subject_id)
                except Subject.DoesNotExist:
                    raise ValidationError({"items": f"Subject {subject_id} was not found."})
                if student.school_class_id != exam.class_name_id or (student.section or "").strip().upper() != exam.section:
                    raise ValidationError({"items": f"Student {student_id} is not in this exam's class and section."})
                if exam.subject_id and subject.id != exam.subject_id:
                    raise ValidationError({"items": f"Subject {subject_id} does not belong to this exam."})
                if subject.full_marks <= 0:
                    raise ValidationError({"items": f"Subject {subject_id} must have full marks greater than zero."})

                raw_marks = item.get("marks_obtained")
                if raw_marks is None or raw_marks == "":
                    marks_obtained = None
                    grade = ""
                else:
                    try:
                        marks_obtained = Decimal(str(raw_marks))
                    except (InvalidOperation, TypeError, ValueError):
                        raise ValidationError({"items": f"Item {index} has invalid marks."})
                    if not marks_obtained.is_finite() or marks_obtained < 0:
                        raise ValidationError({"items": f"Item {index} marks must be a finite non-negative number."})
                    if marks_obtained > Decimal(str(subject.full_marks)):
                        raise ValidationError(
                            {"items": f"Item {index} marks cannot exceed the subject's full marks ({subject.full_marks})."}
                        )
                    grade, _, _ = _grade_for_percentage(
                        marks_obtained * Decimal("100") / Decimal(str(subject.full_marks)),
                        grade_scale,
                    )

                remarks = item.get("remarks", "") or ""
                if not isinstance(remarks, str) or len(remarks) > 255:
                    raise ValidationError({"items": f"Item {index} remarks must be a string of up to 255 characters."})
                try:
                    _, was_created = StudentExamMark.objects.update_or_create(
                        student=student,
                        exam=exam,
                        subject=subject,
                        defaults={
                            "marks_obtained": marks_obtained,
                            "grade": grade,
                            "remarks": remarks,
                        },
                    )
                except DjangoValidationError as exc:
                    raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
                created += int(was_created)
                updated += int(not was_created)

            AuditLog.objects.create(
                action_type=AuditLog.ACTION_MARKS_BULK_UPLOAD,
                user=request.user if request.user.is_authenticated else None,
                details={"exam_id": exam.id, "created": created, "updated": updated},
            )
        return Response({"created": created, "updated": updated})

    @action(detail=False, methods=["get"], url_path="sample-excel")
    def sample_excel(self, request):
        raw_exam_id = request.query_params.get("exam")
        try:
            exam_id = int(raw_exam_id)
        except (TypeError, ValueError):
            raise ValidationError({"exam": "A valid exam ID is required."})
        try:
            exam = Exam.objects.select_related("class_name", "subject").get(pk=exam_id)
        except Exam.DoesNotExist:
            return Response({"detail": "Exam not found."}, status=status.HTTP_404_NOT_FOUND)

        students = list(
            Student.objects.filter(school_class_id=exam.class_name_id, section=exam.section).order_by(
                F("roll_no").asc(nulls_last=True), "first_name", "last_name", "id"
            )
        )
        if exam.subject_id:
            subjects = [exam.subject]
        else:
            subjects = list(
                Subject.objects.filter(
                    Q(school_class_id=exam.class_name_id, section=exam.section) | Q(school_class__isnull=True)
                ).order_by("code", "id")
            )

        student_ids = [student.id for student in students]
        mark_queryset = StudentExamMark.objects.filter(exam=exam, student_id__in=student_ids)
        if exam.subject_id:
            mark_queryset = mark_queryset.filter(subject_id=exam.subject_id)
        marks = list(mark_queryset.order_by("student_id", "subject_id"))
        if not subjects:
            subjects = list(
                Subject.objects.filter(id__in=[mark.subject_id for mark in marks]).order_by("code", "id")
            )

        marks_by_pair = {
            (mark.student_id, mark.subject_id): mark.marks_obtained
            for mark in marks
        }
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Marks"
        worksheet.freeze_panes = "D2"
        worksheet.append(
            ["student_id", "roll_no", "student_name"]
            + [f"subject_{subject.id}_{subject.code}" for subject in subjects]
        )
        for student in students:
            worksheet.append(
                [
                    student.id,
                    student.roll_no,
                    f"{student.first_name} {student.last_name}".strip(),
                    *[
                        (
                            float(marks_by_pair[(student.id, subject.id)])
                            if marks_by_pair.get((student.id, subject.id)) is not None
                            else None
                        )
                        for subject in subjects
                    ],
                ]
            )

        output = BytesIO()
        workbook.save(output)
        workbook.close()
        response = HttpResponse(
            output.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="marks_upload_exam_{exam.id}.xlsx"'
        return response

    @action(detail=False, methods=["post"], url_path="import-excel")
    def import_excel(self, request):
        raw_exam_id = request.data.get("exam")
        try:
            exam_id = int(raw_exam_id)
        except (TypeError, ValueError):
            raise ValidationError({"exam": "A valid exam ID is required."})
        try:
            exam = Exam.objects.select_related("class_name", "subject").get(pk=exam_id)
        except Exam.DoesNotExist:
            return Response({"detail": "Exam not found."}, status=status.HTTP_404_NOT_FOUND)
        if exam.status == Exam.STATUS_PUBLISHED:
            return Response(
                {"detail": "Marks are locked because results are published."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        uploaded_file = request.FILES.get("file")
        if uploaded_file is None:
            raise ValidationError({"file": "An .xlsx file is required."})
        if not str(getattr(uploaded_file, "name", "")).lower().endswith(".xlsx"):
            raise ValidationError({"file": "Only .xlsx files are supported."})

        try:
            uploaded_file.seek(0)
            workbook = load_workbook(uploaded_file, read_only=True, data_only=True)
        except (BadZipFile, InvalidFileException, OSError, ValueError) as exc:
            raise ValidationError({"file": "The uploaded file is not a valid .xlsx workbook."}) from exc

        try:
            worksheet = workbook.active
            rows = worksheet.iter_rows(values_only=True)
            header_row = next(rows, None)
            if not header_row:
                raise ValidationError({"file": "The workbook is empty."})
            headers = [str(value).strip().lower() if value is not None else "" for value in header_row]
            try:
                student_column = headers.index("student_id")
            except ValueError:
                raise ValidationError({"file": "The workbook must include a student_id column."})

            if exam.subject_id:
                subjects = [exam.subject]
            else:
                subjects = list(
                    Subject.objects.filter(
                        Q(school_class_id=exam.class_name_id, section=exam.section) | Q(school_class__isnull=True)
                    ).order_by("code", "id")
                )
            students = list(
                Student.objects.filter(school_class_id=exam.class_name_id, section=exam.section)
            )
            student_ids = [student.id for student in students]
            existing_mark_queryset = StudentExamMark.objects.filter(exam=exam, student_id__in=student_ids)
            if exam.subject_id:
                existing_mark_queryset = existing_mark_queryset.filter(subject_id=exam.subject_id)
            existing_marks = list(existing_mark_queryset)
            if not subjects:
                subjects = list(
                    Subject.objects.filter(
                        id__in=[mark.subject_id for mark in existing_marks]
                    ).order_by("code", "id")
                )

            subject_header_map = {}
            for subject in subjects:
                for alias in (
                    f"subject_{subject.id}_{subject.code}",
                    f"subject_{subject.id}",
                    subject.code,
                    subject.name,
                ):
                    normalized_alias = str(alias).strip().lower()
                    if normalized_alias:
                        subject_header_map.setdefault(normalized_alias, subject)
            subject_columns = {}
            seen_subject_ids = set()
            for column, header in enumerate(headers):
                subject = subject_header_map.get(header)
                if subject is None:
                    continue
                if subject.id in seen_subject_ids:
                    raise ValidationError({"file": f"Subject {subject.code} appears in more than one column."})
                subject_columns[column] = subject
                seen_subject_ids.add(subject.id)
            if not subject_columns:
                raise ValidationError({"file": "No subject columns matched this exam."})

            student_by_id = {student.id: student for student in students}
            grade_scale = _get_grade_scale(exam=exam, exam_type=exam.exam_type)
            pending_marks = []
            for row_number, row in enumerate(rows, start=2):
                raw_student_id = row[student_column] if student_column < len(row) else None
                populated_marks = []
                for column, subject in subject_columns.items():
                    value = row[column] if column < len(row) else None
                    if value is None or (isinstance(value, str) and not value.strip()):
                        continue
                    populated_marks.append((subject, value))

                if raw_student_id is None and not populated_marks:
                    continue
                try:
                    student_number = Decimal(str(raw_student_id))
                    if not student_number.is_finite() or student_number != student_number.to_integral_value():
                        raise ValueError
                    student_id = int(student_number)
                except (InvalidOperation, TypeError, ValueError):
                    raise ValidationError({"file": f"Row {row_number} has an invalid student_id."})
                if student_id not in student_by_id:
                    raise ValidationError(
                        {"file": f"Row {row_number} student {student_id} is not in this exam's class and section."}
                    )

                for subject, raw_marks in populated_marks:
                    if subject.full_marks <= 0:
                        raise ValidationError(
                            {"file": f"Subject {subject.code} must have full marks greater than zero."}
                        )
                    try:
                        marks_obtained = Decimal(str(raw_marks).strip())
                    except (InvalidOperation, TypeError, ValueError):
                        raise ValidationError(
                            {"file": f"Row {row_number} has invalid marks for subject {subject.code}."}
                        )
                    if not marks_obtained.is_finite() or marks_obtained < 0:
                        raise ValidationError(
                            {"file": f"Row {row_number} marks for {subject.code} must be finite and non-negative."}
                        )
                    if marks_obtained > Decimal(str(subject.full_marks)):
                        raise ValidationError(
                            {
                                "file": (
                                    f"Row {row_number} marks for {subject.code} cannot exceed "
                                    f"{subject.full_marks}."
                                )
                            }
                        )
                    grade, _, _ = _grade_for_percentage(
                        marks_obtained * Decimal("100") / Decimal(str(subject.full_marks)),
                        grade_scale,
                    )
                    pending_marks.append((student_by_id[student_id], subject, marks_obtained, grade))
        finally:
            workbook.close()

        created = 0
        updated = 0
        with transaction.atomic():
            for student, subject, marks_obtained, grade in pending_marks:
                try:
                    _, was_created = StudentExamMark.objects.update_or_create(
                        student=student,
                        exam=exam,
                        subject=subject,
                        defaults={"marks_obtained": marks_obtained, "grade": grade},
                    )
                except DjangoValidationError as exc:
                    raise ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
                created += int(was_created)
                updated += int(not was_created)

            AuditLog.objects.create(
                action_type=AuditLog.ACTION_MARKS_BULK_UPLOAD,
                user=request.user if request.user.is_authenticated else None,
                details={"exam_id": exam.id, "created": created, "updated": updated, "source": "excel"},
            )
        return Response({"created": created, "updated": updated})


class ResultViewSet(StandardModelViewSet):
    queryset = Result.objects.select_related("student", "exam").all()
    serializer_class = ResultSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        exam_id = self.request.query_params.get("exam")
        if exam_id is not None:
            try:
                exam_id = int(exam_id)
            except (TypeError, ValueError):
                raise ValidationError({"exam": "Use a valid exam ID."})
            queryset = queryset.filter(exam_id=exam_id)

        query = self.request.query_params.get("q", "").strip()
        if query:
            student_filter = Q(student__first_name__icontains=query) | Q(student__last_name__icontains=query)
            if query.isdigit():
                student_filter |= Q(student__roll_no=int(query))
            queryset = queryset.filter(student_filter)
        return queryset


class RankingViewSet(ReadOnlyModelViewSet):
    queryset = Result.objects.select_related("student", "exam").order_by("exam_id", "rank", "-total_marks")
    serializer_class = ResultSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        exam_id = self.request.query_params.get("exam")
        if exam_id is not None:
            try:
                exam_id = int(exam_id)
            except (TypeError, ValueError):
                raise ValidationError({"exam": "Use a valid exam ID."})
            queryset = queryset.filter(exam_id=exam_id)

        query = self.request.query_params.get("q", "").strip()
        if query:
            student_filter = Q(student__first_name__icontains=query) | Q(student__last_name__icontains=query)
            if query.isdigit():
                student_filter |= Q(student__roll_no=int(query))
            queryset = queryset.filter(student_filter)
        return queryset


class PromotionViewSet(StandardModelViewSet):
    queryset = Promotion.objects.select_related("student", "from_class", "to_class", "promoted_by").all()
    serializer_class = PromotionSerializer

    @action(detail=False, methods=["post"], url_path="bulk")
    def bulk(self, request):
        actor = request.user if request.user.is_authenticated else None
        if actor is None:
            raise PermissionDenied("Authentication is required to promote students.")

        academic_year = request.data.get("academic_year")
        if not isinstance(academic_year, str) or not academic_year.strip() or len(academic_year.strip()) > 20:
            raise ValidationError({"academic_year": "Provide an academic year of up to 20 characters."})
        academic_year = academic_year.strip()
        try:
            from_class = SchoolClass.objects.get(pk=int(request.data.get("from_class")))
            to_class = SchoolClass.objects.get(pk=int(request.data.get("to_class")))
        except (SchoolClass.DoesNotExist, TypeError, ValueError):
            raise ValidationError({"from_class": "Valid source and target classes are required."})

        def normalize_section(school_class, raw_section, field):
            section = (raw_section or "").strip().upper()
            valid_sections = school_class.sections or []
            if valid_sections and section not in valid_sections:
                raise ValidationError({field: f"Section must be one of: {', '.join(valid_sections)}."})
            if not valid_sections and section:
                raise ValidationError({field: "This class has no sections; leave section empty."})
            return section

        from_section = normalize_section(from_class, request.data.get("from_section", ""), "from_section")
        to_section = normalize_section(to_class, request.data.get("to_section", ""), "to_section")
        raw_student_ids = request.data.get("student_ids")
        if not isinstance(raw_student_ids, list) or not raw_student_ids:
            raise ValidationError({"student_ids": "Provide a non-empty list of student IDs."})
        try:
            student_ids = [int(student_id) for student_id in raw_student_ids]
        except (TypeError, ValueError):
            raise ValidationError({"student_ids": "Student IDs must be integers."})
        if len(set(student_ids)) != len(student_ids):
            raise ValidationError({"student_ids": "Student IDs must not contain duplicates."})

        exam = None
        raw_exam_id = request.data.get("exam")
        if raw_exam_id not in (None, ""):
            try:
                exam = Exam.objects.get(pk=int(raw_exam_id))
            except (Exam.DoesNotExist, TypeError, ValueError):
                raise ValidationError({"exam": "The selected exam was not found."})
            if exam.class_name_id != from_class.id or exam.section != from_section:
                raise ValidationError({"exam": "The selected exam must belong to the source class and section."})

        with transaction.atomic():
            students_by_id = {
                student.id: student
                for student in Student.objects.select_for_update().filter(pk__in=student_ids)
            }
            if len(students_by_id) != len(student_ids):
                raise ValidationError({"student_ids": "One or more students were not found."})
            for student_id in student_ids:
                student = students_by_id[student_id]
                if student.school_class_id != from_class.id or (student.section or "").strip().upper() != from_section:
                    raise ValidationError(
                        {"student_ids": f"Student {student_id} is not in the source class and section."}
                    )

            for student_id in student_ids:
                student = students_by_id[student_id]
                Promotion.objects.create(
                    student=student,
                    from_class=from_class,
                    from_section=from_section,
                    to_class=to_class,
                    to_section=to_section,
                    promoted_by=actor,
                    academic_year=academic_year,
                    exam=exam,
                )
                student.school_class = to_class
                student.section = to_section
                student.roll_no = None
                student.save(update_fields=["school_class", "section", "roll_no"])

            AuditLog.objects.create(
                action_type=AuditLog.ACTION_PROMOTION_BULK,
                user=actor,
                details={
                    "academic_year": academic_year,
                    "from_class": from_class.id,
                    "from_section": from_section,
                    "to_class": to_class.id,
                    "to_section": to_section,
                    "student_ids": student_ids,
                    "exam_id": exam.id if exam else None,
                },
            )
        return Response({"promoted": len(student_ids), "created": len(student_ids)})


class AuditLogViewSet(ReadOnlyModelViewSet):
    queryset = AuditLog.objects.select_related("user").all()
    serializer_class = AuditLogSerializer


class HomeworkViewSet(StandardModelViewSet):
    queryset = Homework.objects.select_related("class_name", "subject", "created_by", "special_live_class").all()
    serializer_class = HomeworkSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        q = (self.request.query_params.get("q") or "").strip()
        class_id = self.request.query_params.get("class") or self.request.query_params.get("class_name")
        section = (self.request.query_params.get("section") or "").strip().upper()
        subject_id = self.request.query_params.get("subject")
        homework_type = (self.request.query_params.get("type") or "").strip().upper()
        special_live_class_id = (self.request.query_params.get("special_live_class") or "").strip()

        date_str = (self.request.query_params.get("date") or "").strip()
        from_str = (self.request.query_params.get("from") or "").strip()
        to_str = (self.request.query_params.get("to") or "").strip()

        if class_id:
            queryset = queryset.filter(class_name_id=class_id)
        if section:
            queryset = queryset.filter(section=section)
        if subject_id:
            queryset = queryset.filter(subject_id=subject_id)
        if homework_type in {Homework.TYPE_HOMEWORK, Homework.TYPE_ASSIGNMENT}:
            queryset = queryset.filter(homework_type=homework_type)
        if special_live_class_id:
            queryset = queryset.filter(special_live_class_id=special_live_class_id)
        if q:
            queryset = queryset.filter(Q(title__icontains=q) | Q(short_description__icontains=q) | Q(description__icontains=q))

        if date_str:
            date_value = parse_date(date_str)
            if date_value:
                queryset = queryset.filter(class_date=date_value)
        else:
            date_from = parse_date(from_str) if from_str else None
            date_to = parse_date(to_str) if to_str else None
            if date_from:
                queryset = queryset.filter(class_date__gte=date_from)
            if date_to:
                queryset = queryset.filter(class_date__lte=date_to)

        role = getattr(user, "role", None)
        if role == getattr(User, "ROLE_STUDENT", "STUDENT"):
            student = getattr(user, "student_profile", None)
            if student and student.school_class_id:
                return queryset.filter(
                    class_name_id=student.school_class_id,
                    section=(student.section or "").strip().upper(),
                    status=Homework.STATUS_PUBLISHED,
                )
            return queryset.none()

        if role == getattr(User, "ROLE_TEACHER", "TEACHER"):
            assignments = list(ClassTeacher.objects.filter(teacher__user_id=user.id).values_list("school_class_id", "section"))
            if not assignments:
                return queryset.none()
            clause = Q()
            for class_value, section_value in assignments:
                clause |= Q(class_name_id=class_value, section=(section_value or "").strip().upper())
            return queryset.filter(clause)

        return queryset

    def perform_create(self, serializer):
        user = self.request.user
        if getattr(user, "role", None) == getattr(User, "ROLE_TEACHER", "TEACHER"):
            class_name = serializer.validated_data["class_name"]
            section = (serializer.validated_data.get("section") or "").strip().upper()
            assigned = ClassTeacher.objects.filter(school_class=class_name, section=section, teacher__user_id=user.id).exists()
            if not assigned:
                raise PermissionDenied("Not your assigned class.")
        serializer.save(created_by=user)

    @action(detail=True, methods=["post"], url_path="publish")
    def publish(self, request, pk=None):
        homework = self.get_object()
        if homework.status == Homework.STATUS_PUBLISHED:
            return Response({"published": True})
        homework.status = Homework.STATUS_PUBLISHED
        homework.save(update_fields=["status", "updated_at"])
        return Response({"published": True})


class SubmissionViewSet(StandardModelViewSet):
    queryset = HomeworkSubmission.objects.select_related(
        "homework",
        "student",
        "student__user",
        "student__parent",
        "homework__class_name",
    ).prefetch_related("images", "images__annotations", "images__annotations__created_by", "grade_logs", "grade_logs__graded_by").all()
    serializer_class = HomeworkSubmissionSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        homework_id = self.request.query_params.get("homework")
        homework_type = (self.request.query_params.get("type") or "").strip().upper()
        if homework_id:
            queryset = queryset.filter(homework_id=homework_id)
        if homework_type in {Homework.TYPE_HOMEWORK, Homework.TYPE_ASSIGNMENT}:
            queryset = queryset.filter(homework__homework_type=homework_type)

        if homework_id:
            queryset = queryset.order_by(F("student__roll_no").asc(nulls_last=True), "student__first_name", "student__last_name", "id")
        elif homework_type == Homework.TYPE_ASSIGNMENT:
            queryset = queryset.order_by("homework_id", F("student__roll_no").asc(nulls_last=True), "student__first_name", "student__last_name", "id")

        role = getattr(user, "role", None)
        if role == getattr(User, "ROLE_STUDENT", "STUDENT"):
            return queryset.filter(student__user_id=user.id)
        if role == getattr(User, "ROLE_ADMIN", "ADMIN") or user.is_superuser:
            return queryset
        if role == getattr(User, "ROLE_TEACHER", "TEACHER"):
            assignments = list(ClassTeacher.objects.filter(teacher__user_id=user.id).values_list("school_class_id", "section"))
            if not assignments:
                return queryset.none()
            clause = Q()
            for class_value, section_value in assignments:
                clause |= Q(homework__class_name_id=class_value, homework__section=(section_value or "").strip().upper())
            return queryset.filter(clause)
        return queryset

    def _student_can_modify_submission(self, submission, user):
        if getattr(user, "role", None) != getattr(User, "ROLE_STUDENT", "STUDENT"):
            return True
        if getattr(submission.student, "user_id", None) != user.id:
            raise PermissionDenied("Not allowed.")
        if submission.status == HomeworkSubmission.STATUS_GRADED:
            raise ValidationError({"submission": "Submission is locked after grading."})
        return True

    def perform_create(self, serializer):
        user = self.request.user
        role = getattr(user, "role", None)
        if role != getattr(User, "ROLE_STUDENT", "STUDENT"):
            raise PermissionDenied("Only students can create submissions.")
        student = getattr(user, "student_profile", None)
        if not student:
            raise PermissionDenied("Student profile not found.")
        homework = serializer.validated_data["homework"]
        if homework.status != Homework.STATUS_PUBLISHED:
            raise ValidationError({"homework": "Homework is not published."})
        serializer.save(student=student)

    def perform_update(self, serializer):
        submission = self.get_object()
        self._student_can_modify_submission(submission, self.request.user)
        serializer.save()

    def perform_destroy(self, instance):
        self._student_can_modify_submission(instance, self.request.user)
        instance.delete()

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        submission = self.get_object()
        user = request.user
        if getattr(user, "role", None) == getattr(User, "ROLE_STUDENT", "STUDENT") and getattr(submission.student, "user_id", None) != user.id:
            raise PermissionDenied("Not allowed.")
        if submission.homework.status != Homework.STATUS_PUBLISHED:
            raise ValidationError({"homework": "Homework is not published."})
        submission.status = HomeworkSubmission.STATUS_SUBMITTED
        submission.submitted_at = timezone.now()
        submission.save(update_fields=["status", "submitted_at", "is_late_submission", "updated_at"])
        return Response({"submitted": True, "is_late_submission": submission.is_late_submission})

    @action(detail=True, methods=["post"], url_path="grade")
    def grade(self, request, pk=None):
        submission = self.get_object()
        user = request.user
        if getattr(user, "role", None) == getattr(User, "ROLE_TEACHER", "TEACHER"):
            assigned = ClassTeacher.objects.filter(
                teacher__user_id=user.id,
                school_class_id=submission.homework.class_name_id,
                section=(submission.homework.section or "").strip().upper(),
            ).exists()
            if not assigned:
                raise PermissionDenied("Not allowed.")

        marks = request.data.get("marks", None)
        feedback = (request.data.get("feedback") or "").strip()
        if marks is None:
            raise ValidationError({"marks": "marks is required."})
        marks_raw = str(marks).strip()
        try:
            if "/" in marks_raw:
                left, right = [part.strip() for part in marks_raw.split("/", 1)]
                marks_value = Decimal(left)
                total_marks_value = Decimal(right)
            else:
                marks_value = Decimal(marks_raw)
                total_marks_value = None
        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError({"marks": "marks must be a number or in obtained/total format like 80/100."})

        if marks_value < 0:
            raise ValidationError({"marks": "Obtained marks cannot be negative."})
        if total_marks_value is not None:
            if total_marks_value <= 0:
                raise ValidationError({"marks": "Total marks must be greater than zero."})
            if marks_value > total_marks_value:
                raise ValidationError({"marks": "Obtained marks cannot exceed total marks."})

        submission.teacher_marks = marks_value
        submission.teacher_total_marks = total_marks_value
        submission.teacher_feedback = feedback
        submission.status = HomeworkSubmission.STATUS_GRADED
        submission.save(update_fields=["teacher_marks", "teacher_total_marks", "teacher_feedback", "status", "updated_at"])
        HomeworkGradeLog.objects.create(
            submission=submission,
            marks=marks_value,
            total_marks=total_marks_value,
            graded_by=user,
        )
        return Response({"graded": True})

    @action(detail=True, methods=["get"], url_path="export-pdf")
    def export_pdf(self, request, pk=None):
        submission = self.get_object()
        user = request.user
        role = getattr(user, "role", None)

        if role == getattr(User, "ROLE_STUDENT", "STUDENT") and getattr(submission.student, "user_id", None) != user.id:
            raise PermissionDenied("Not allowed.")
        if role == getattr(User, "ROLE_TEACHER", "TEACHER"):
            assigned = ClassTeacher.objects.filter(
                teacher__user_id=user.id,
                school_class_id=submission.homework.class_name_id,
                section=(submission.homework.section or "").strip().upper(),
            ).exists()
            if not assigned:
                raise PermissionDenied("Not allowed.")

        try:
            content, filename = export_submission_images_pdf(submission=submission)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)})

        return FileResponse(BytesIO(content), as_attachment=True, filename=filename, content_type="application/pdf")


class SubmissionImageViewSet(StandardModelViewSet):
    queryset = SubmissionImage.objects.select_related("submission").all()
    serializer_class = SubmissionImageSerializer

    def _resequence_submission_images(self, submission, ordered_ids):
        images = list(SubmissionImage.objects.filter(submission=submission, id__in=ordered_ids))
        id_to_obj = {img.id: img for img in images}
        if len(id_to_obj) != len(set(ordered_ids)):
            raise ValidationError({"ordered_image_ids": "Some images were not found for this submission."})

        with transaction.atomic():
            current_max_page = (
                SubmissionImage.objects.filter(submission=submission)
                .order_by("-page_number")
                .values_list("page_number", flat=True)
                .first()
            ) or 0
            temp_start = int(current_max_page) + len(ordered_ids) + 10

            # Two-step assignment avoids UNIQUE(submission_id, page_number) collisions.
            for idx, img_id in enumerate(ordered_ids, start=1):
                obj = id_to_obj[img_id]
                temp_page = temp_start + idx
                if obj.page_number != temp_page:
                    obj.page_number = temp_page
                    obj.save(update_fields=["page_number", "updated_at"])

            for idx, img_id in enumerate(ordered_ids, start=1):
                obj = id_to_obj[img_id]
                if obj.page_number != idx:
                    obj.page_number = idx
                    obj.save(update_fields=["page_number", "updated_at"])

    def perform_create(self, serializer):
        submission = serializer.validated_data["submission"]

        # Keep page order unique per submission under concurrent uploads.
        for _ in range(3):
            try:
                with transaction.atomic():
                    max_page = (
                        SubmissionImage.objects.filter(submission_id=submission.id)
                        .order_by("-page_number")
                        .values_list("page_number", flat=True)
                        .first()
                    )
                    serializer.validated_data["page_number"] = int(max_page or 0) + 1
                    serializer.save()
                    return
            except IntegrityError:
                continue

        raise ValidationError({"detail": "Could not assign page number. Please retry."})

    def perform_update(self, serializer):
        instance = self.get_object()
        requested_page = serializer.validated_data.get("page_number")

        if requested_page is None:
            try:
                serializer.save()
            except IntegrityError:
                raise ValidationError({"detail": "Could not update page right now. Please retry."})
            return

        try:
            requested_page = int(requested_page)
        except (TypeError, ValueError):
            raise ValidationError({"page_number": "page_number must be an integer."})
        if requested_page < 1:
            raise ValidationError({"page_number": "page_number must be >= 1."})

        other_ids = list(
            SubmissionImage.objects.filter(submission=instance.submission)
            .exclude(id=instance.id)
            .order_by("page_number", "id")
            .values_list("id", flat=True)
        )
        insert_at = max(0, min(requested_page - 1, len(other_ids)))
        ordered_ids = other_ids[:insert_at] + [instance.id] + other_ids[insert_at:]

        try:
            with transaction.atomic():
                # Persist non-order fields first, keep page number unchanged here.
                serializer.save(page_number=instance.page_number)
                self._resequence_submission_images(instance.submission, ordered_ids)
        except IntegrityError:
            raise ValidationError({"detail": "Could not reorder pages right now. Please retry."})

    @action(detail=False, methods=["post"], url_path="reorder")
    def reorder(self, request):
        submission_id = request.data.get("submission")
        ordered_ids = request.data.get("ordered_image_ids") or []

        if not submission_id:
            raise ValidationError({"submission": "submission is required."})
        if not isinstance(ordered_ids, list) or not ordered_ids:
            raise ValidationError({"ordered_image_ids": "ordered_image_ids must be a non-empty list."})

        try:
            submission = HomeworkSubmission.objects.select_related("student", "homework").get(id=submission_id)
        except HomeworkSubmission.DoesNotExist:
            raise ValidationError({"submission": "Submission not found."})

        user = request.user
        role = getattr(user, "role", None)
        if role == getattr(User, "ROLE_STUDENT", "STUDENT") and getattr(submission.student, "user_id", None) != user.id:
            raise PermissionDenied("Not allowed.")
        if role == getattr(User, "ROLE_TEACHER", "TEACHER"):
            assigned = ClassTeacher.objects.filter(
                teacher__user_id=user.id,
                school_class_id=submission.homework.class_name_id,
                section=(submission.homework.section or "").strip().upper(),
            ).exists()
            if not assigned:
                raise PermissionDenied("Not allowed.")

        try:
            self._resequence_submission_images(submission, ordered_ids)
        except IntegrityError:
            raise ValidationError({"detail": "Could not reorder pages right now. Please retry."})
        return Response({"reordered": True})


class AnnotationViewSet(StandardModelViewSet):
    queryset = SubmissionAnnotation.objects.select_related("submission_image", "created_by").all()
    serializer_class = SubmissionAnnotationSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        request = self.request
        user = request.user

        submission_image_id = (request.query_params.get("submission_image") or "").strip()
        if submission_image_id:
            queryset = queryset.filter(submission_image_id=submission_image_id)

        submission_id = (request.query_params.get("submission") or "").strip()
        if submission_id:
            queryset = queryset.filter(submission_image__submission_id=submission_id)

        role = getattr(user, "role", None)
        if role == getattr(User, "ROLE_ADMIN", "ADMIN") or user.is_superuser:
            return queryset
        if role == getattr(User, "ROLE_STUDENT", "STUDENT"):
            return queryset.filter(submission_image__submission__student__user_id=user.id)
        if role == getattr(User, "ROLE_TEACHER", "TEACHER"):
            assignments = list(ClassTeacher.objects.filter(teacher__user_id=user.id).values_list("school_class_id", "section"))
            if not assignments:
                return queryset.none()
            clause = Q()
            for class_value, section_value in assignments:
                clause |= Q(
                    submission_image__submission__homework__class_name_id=class_value,
                    submission_image__submission__homework__section=(section_value or "").strip().upper(),
                )
            return queryset.filter(clause)
        return queryset.filter(created_by=user)

    def perform_create(self, serializer):
        user = self.request.user
        submission_image = serializer.validated_data["submission_image"]
        data = serializer.validated_data.get("annotation_data") or {}

        existing = SubmissionAnnotation.objects.filter(submission_image=submission_image, created_by=user).first()
        if existing:
            existing.annotation_data = data
            existing.save(update_fields=["annotation_data", "updated_at"])
            serializer.instance = existing
            return

        serializer.save(created_by=user)


class GradeLogViewSet(StandardModelViewSet):
    queryset = HomeworkGradeLog.objects.select_related("submission", "graded_by").all()
    serializer_class = HomeworkGradeLogSerializer


class AnnouncementViewSet(StandardModelViewSet):
    queryset = Announcement.objects.select_related("classroom", "created_by").all()
    serializer_class = AnnouncementSerializer


class NoticeViewSet(StandardModelViewSet):
    queryset = Notice.objects.prefetch_related("school_classes").select_related("created_by").all()
    serializer_class = NoticeSerializer


class NotificationInboxViewSet(StandardModelViewSet):
    serializer_class = NotificationRecipientSerializer

    def get_queryset(self):
        queryset = NotificationRecipient.objects.select_related("notification", "user").all()
        if self.request.user.is_superuser or getattr(self.request.user, "role", "") == getattr(User, "ROLE_ADMIN", "ADMIN"):
            return queryset
        return queryset.filter(user=self.request.user)

    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        qs = self.get_queryset()
        unread = qs.filter(is_read=False).count()
        total = qs.count()
        return Response({"unread": unread, "total": total})

    @action(detail=True, methods=["post"])
    def mark_read(self, request, pk=None):
        recipient = self.get_object()
        recipient.mark_read()
        return Response(self.get_serializer(recipient).data)

    @action(detail=True, methods=["post"])
    def mark_unread(self, request, pk=None):
        recipient = self.get_object()
        recipient.mark_unread()
        return Response(self.get_serializer(recipient).data)


class DailyReportViewSet(StandardModelViewSet):
    queryset = DailyActivityReport.objects.select_related("classroom", "student", "created_by").all()
    serializer_class = DailyActivityReportSerializer


class ProgressNoteViewSet(StandardModelViewSet):
    queryset = ProgressNote.objects.select_related("student", "classroom", "created_by").all()
    serializer_class = ProgressNoteSerializer


class ClassRoutineViewSet(StandardModelViewSet):
    queryset = ClassRoutine.objects.select_related("classroom", "teacher").all()
    serializer_class = ClassRoutineSerializer


class AcademicClassRoutineViewSet(StandardModelViewSet):
    queryset = AcademicClassRoutine.objects.select_related("school_class", "subject", "subject_teacher").all()
    serializer_class = AcademicClassRoutineSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        user = getattr(self.request, "user", None)

        if getattr(user, "role", "") == getattr(User, "ROLE_STUDENT", "STUDENT"):
            student = Student.objects.filter(user=user).only("school_class_id", "section").first()
            if not student or not student.school_class_id:
                return queryset.none()
            student_section = (student.section or "").strip().upper()
            return queryset.filter(school_class_id=student.school_class_id, section=student_section)

        school_class_id = self.request.query_params.get("school_class") or self.request.query_params.get("class")
        if school_class_id:
            queryset = queryset.filter(school_class_id=school_class_id)
        section = (self.request.query_params.get("section") or "").strip().upper()
        if section:
            queryset = queryset.filter(section=section)
        return queryset

    @action(detail=False, methods=["post"], url_path="copy-day")
    def copy_day(self, request):
        _ensure_teacher_write_allowed(request, resource_label="class routines")

        school_class_id = request.data.get("school_class")
        section = request.data.get("section")
        from_day = request.data.get("from_day")
        to_days = request.data.get("to_days")

        if school_class_id is None or isinstance(school_class_id, (dict, list, bool)):
            raise ValidationError({"school_class": "A valid school class is required."})
        try:
            school_class = SchoolClass.objects.get(pk=school_class_id)
        except (SchoolClass.DoesNotExist, TypeError, ValueError, DjangoValidationError):
            raise ValidationError({"school_class": "A valid school class is required."})
        if not isinstance(section, str):
            raise ValidationError({"section": "Section must be a string."})
        section = section.strip().upper()

        def is_valid_day(value):
            return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 6

        if not is_valid_day(from_day):
            raise ValidationError({"from_day": "Day must be an integer from 0 to 6."})
        if not isinstance(to_days, list) or any(not is_valid_day(day) for day in to_days):
            raise ValidationError({"to_days": "Target days must be a list of integers from 0 to 6."})

        created = 0
        skipped = 0
        conflict_messages = {
            "Time overlaps with another routine in this class/section.",
            "This teacher already has another class at this time.",
        }
        with transaction.atomic():
            source_routines = AcademicClassRoutine.objects.filter(
                school_class=school_class,
                section=section,
                day_of_week=from_day,
            )
            for source in source_routines:
                for target_day in to_days:
                    copied_fields = {
                        "school_class": school_class,
                        "section": source.section,
                        "routine_type": source.routine_type,
                        "title": source.title,
                        "subject": source.subject,
                        "subject_teacher": source.subject_teacher,
                        "live_enabled": source.live_enabled,
                        "meet_link": source.meet_link,
                        "meet_event_id": source.meet_event_id,
                        "day_of_week": target_day,
                        "start_time": source.start_time,
                        "end_time": source.end_time,
                        "room": source.room,
                    }
                    if AcademicClassRoutine.objects.filter(**copied_fields).exists():
                        skipped += 1
                        continue
                    copied_routine = AcademicClassRoutine(**copied_fields)
                    try:
                        copied_routine.save()
                    except DjangoValidationError as exc:
                        if conflict_messages.intersection(exc.messages):
                            skipped += 1
                            continue
                        raise ValidationError(getattr(exc, "message_dict", exc.messages)) from exc
                    created += 1

        return Response({"created": created, "skipped": skipped})

    def perform_create(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="class routines")
        serializer.save()

    def perform_update(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="class routines")
        serializer.save()

    def perform_destroy(self, instance):
        _ensure_teacher_write_allowed(self.request, resource_label="class routines")
        instance.delete()

    @action(detail=True, methods=["post"], url_path="generate-meet")
    def generate_meet(self, request, pk=None):
        routine = self.get_object()
        if routine.routine_type == AcademicClassRoutine.TYPE_BREAK:
            return Response({"detail": "Cannot generate Meet link for break routine."}, status=status.HTTP_400_BAD_REQUEST)
        if not routine.subject_id:
            return Response({"detail": "Subject is required to generate Meet link."}, status=status.HTTP_400_BAD_REQUEST)

        tz = timezone.get_current_timezone()
        today = timezone.localdate()
        now = timezone.localtime()

        routine_to_py_weekday = (routine.day_of_week - 2) % 7
        today_py = today.weekday()
        delta = (routine_to_py_weekday - today_py) % 7
        start_date = today + datetime.timedelta(days=delta)
        if delta == 0 and routine.start_time and now.time() >= routine.start_time:
            start_date = start_date + datetime.timedelta(days=7)

        start_dt = timezone.make_aware(datetime.datetime.combine(start_date, routine.start_time), tz)
        end_dt = timezone.make_aware(datetime.datetime.combine(start_date, routine.end_time), tz)
        byday_map = {0: "SA", 1: "SU", 2: "MO", 3: "TU", 4: "WE", 5: "TH", 6: "FR"}
        payload = {
            "summary": routine.subject_label or "Class",
            "description": f"Class: {routine.school_class_label}",
            "start": {"dateTime": start_dt.isoformat(), "timeZone": settings.TIME_ZONE},
            "end": {"dateTime": end_dt.isoformat(), "timeZone": settings.TIME_ZONE},
            "recurrence": [f"RRULE:FREQ=WEEKLY;BYDAY={byday_map.get(routine.day_of_week, 'MO')}"],
            "conferenceData": {
                "createRequest": {
                    "requestId": uuid.uuid4().hex,
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
        }
        try:
            created = create_calendar_event_with_meet(payload)
        except Exception as exc:
            return Response({"detail": str(exc) or "Failed to generate Meet link."}, status=status.HTTP_400_BAD_REQUEST)

        routine.meet_event_id = created.event_id or routine.meet_event_id
        routine.meet_link = created.meet_link or routine.meet_link
        routine.live_enabled = True
        routine.save(update_fields=["meet_event_id", "meet_link", "live_enabled"])

        return Response(
            {
                "id": routine.id,
                "meet_link": routine.meet_link,
                "meet_event_id": routine.meet_event_id,
                "live_enabled": routine.live_enabled,
            }
        )

    @action(detail=True, methods=["post"], url_path="regenerate-meet")
    def regenerate_meet(self, request, pk=None):
        routine = self.get_object()
        if routine.meet_event_id:
            try:
                delete_calendar_event(routine.meet_event_id)
            except Exception:
                pass
            routine.meet_event_id = ""
            routine.meet_link = ""
            routine.save(update_fields=["meet_event_id", "meet_link"])
        return self.generate_meet(request, pk=pk)

    @action(detail=True, methods=["post"], url_path="update-meet")
    def update_meet(self, request, pk=None):
        routine = self.get_object()
        if routine.routine_type == AcademicClassRoutine.TYPE_BREAK:
            return Response({"detail": "Break routine cannot be a live class."}, status=status.HTTP_400_BAD_REQUEST)
        if routine.subject_id and getattr(routine.subject, "subject_type", "") == "PRACTICAL":
            return Response({"detail": "Practical subject cannot be a live class."}, status=status.HTTP_400_BAD_REQUEST)

        day_of_week = request.data.get("day_of_week", routine.day_of_week)
        start_time_raw = request.data.get("start_time", routine.start_time)
        end_time_raw = request.data.get("end_time", routine.end_time)
        try:
            day_of_week = int(day_of_week)
        except Exception:
            return Response({"detail": "Invalid day_of_week."}, status=status.HTTP_400_BAD_REQUEST)

        start_time = parse_time(start_time_raw) if isinstance(start_time_raw, str) else start_time_raw
        end_time = parse_time(end_time_raw) if isinstance(end_time_raw, str) else end_time_raw
        if not start_time or not end_time:
            return Response({"detail": "Invalid start_time/end_time."}, status=status.HTTP_400_BAD_REQUEST)

        routine.day_of_week = day_of_week
        routine.start_time = start_time
        routine.end_time = end_time
        try:
            routine.full_clean()
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        routine.save(update_fields=["day_of_week", "start_time", "end_time"])

        if routine.meet_event_id:
            tz = timezone.get_current_timezone()
            today = timezone.localdate()
            now = timezone.localtime()
            routine_to_py_weekday = (routine.day_of_week - 2) % 7
            today_py = today.weekday()
            delta = (routine_to_py_weekday - today_py) % 7
            start_date = today + datetime.timedelta(days=delta)
            if delta == 0 and routine.start_time and now.time() >= routine.start_time:
                start_date = start_date + datetime.timedelta(days=7)
            start_dt = timezone.make_aware(datetime.datetime.combine(start_date, routine.start_time), tz)
            end_dt = timezone.make_aware(datetime.datetime.combine(start_date, routine.end_time), tz)
            byday_map = {0: "SA", 1: "SU", 2: "MO", 3: "TU", 4: "WE", 5: "TH", 6: "FR"}
            patch_payload = {
                "start": {"dateTime": start_dt.isoformat(), "timeZone": settings.TIME_ZONE},
                "end": {"dateTime": end_dt.isoformat(), "timeZone": settings.TIME_ZONE},
                "recurrence": [f"RRULE:FREQ=WEEKLY;BYDAY={byday_map.get(routine.day_of_week, 'MO')}"],
            }
            try:
                patch_calendar_event(routine.meet_event_id, patch_payload)
            except Exception as exc:
                return Response({"detail": str(exc) or "Failed to update calendar event."}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {
                "id": routine.id,
                "day_of_week": routine.day_of_week,
                "start_time": routine.start_time,
                "end_time": routine.end_time,
                "meet_link": routine.meet_link,
                "meet_event_id": routine.meet_event_id,
            }
        )

    @action(detail=True, methods=["post"], url_path="override")
    def upsert_override(self, request, pk=None):
        routine = self.get_object()
        date_raw = request.data.get("date")
        start_time_raw = request.data.get("start_time")
        end_time_raw = request.data.get("end_time")

        date = parse_date(date_raw) if isinstance(date_raw, str) else date_raw
        start_time = parse_time(start_time_raw) if isinstance(start_time_raw, str) else start_time_raw
        end_time = parse_time(end_time_raw) if isinstance(end_time_raw, str) else end_time_raw
        if not date:
            return Response({"detail": "date is required."}, status=status.HTTP_400_BAD_REQUEST)
        if not start_time or not end_time:
            return Response({"detail": "start_time and end_time are required."}, status=status.HTTP_400_BAD_REQUEST)

        obj, _ = AcademicClassRoutineOverride.objects.get_or_create(
            routine=routine,
            date=date,
            defaults={"start_time": start_time, "end_time": end_time},
        )
        obj.start_time = start_time
        obj.end_time = end_time
        try:
            obj.full_clean()
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        obj.save()
        return Response(AcademicClassRoutineOverrideSerializer(obj).data)

    @action(detail=True, methods=["post"], url_path="override-generate-meet")
    def override_generate_meet(self, request, pk=None):
        routine = self.get_object()
        date_raw = request.data.get("date")
        date = parse_date(date_raw) if isinstance(date_raw, str) else date_raw
        if not date:
            return Response({"detail": "date is required."}, status=status.HTTP_400_BAD_REQUEST)

        override = AcademicClassRoutineOverride.objects.filter(routine=routine, date=date).first()
        if not override:
            return Response({"detail": "Override not found. Save override time first."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            return self._generate_override_meet_for_date(routine, override, date)
        except Exception as exc:
            return Response({"detail": str(exc) or "Failed to generate Meet link."}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="override-reset-regenerate")
    def override_reset_regenerate(self, request, pk=None):
        routine = self.get_object()
        date_raw = request.data.get("date")
        date = parse_date(date_raw) if isinstance(date_raw, str) else date_raw
        if not date:
            return Response({"detail": "date is required."}, status=status.HTTP_400_BAD_REQUEST)

        override, _ = AcademicClassRoutineOverride.objects.get_or_create(
            routine=routine,
            date=date,
            defaults={"start_time": routine.start_time, "end_time": routine.end_time},
        )
        override.start_time = routine.start_time
        override.end_time = routine.end_time
        if override.meet_event_id:
            try:
                delete_calendar_event(override.meet_event_id)
            except Exception:
                pass
            override.meet_event_id = ""
            override.meet_link = ""
        override.save()
        return self._generate_override_meet_for_date(routine, override, date)

    def _generate_override_meet_for_date(self, routine, override, date):
        tz = timezone.get_current_timezone()
        start_dt = timezone.make_aware(datetime.datetime.combine(date, override.start_time), tz)
        end_dt = timezone.make_aware(datetime.datetime.combine(date, override.end_time), tz)
        payload = {
            "summary": routine.subject_label or "Class",
            "description": f"Class: {routine.school_class_label} (One-off)",
            "start": {"dateTime": start_dt.isoformat(), "timeZone": settings.TIME_ZONE},
            "end": {"dateTime": end_dt.isoformat(), "timeZone": settings.TIME_ZONE},
            "conferenceData": {
                "createRequest": {
                    "requestId": uuid.uuid4().hex,
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
        }

        if override.meet_event_id:
            try:
                delete_calendar_event(override.meet_event_id)
            except Exception:
                pass
            override.meet_event_id = ""
            override.meet_link = ""

        created = create_calendar_event_with_meet(payload)
        override.meet_event_id = created.event_id or override.meet_event_id
        override.meet_link = created.meet_link or override.meet_link
        override.save(update_fields=["meet_event_id", "meet_link", "updated_at"])
        return Response(AcademicClassRoutineOverrideSerializer(override).data)


class HolidayViewSet(StandardModelViewSet):
    queryset = Holiday.objects.all()
    serializer_class = HolidaySerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if _is_admin_user(getattr(self.request, "user", None)):
            filtered = queryset
        else:
            filtered = queryset.filter(is_active=True)

        q = (self.request.query_params.get("q") or "").strip()
        if q:
            dt = parse_date(q) if isinstance(q, str) else None
            query = Q(title__icontains=q) | Q(description__icontains=q)
            if dt:
                query |= Q(date=dt)
            filtered = filtered.filter(query)

        return filtered

    def perform_create(self, serializer):
        _ensure_holiday_write_allowed(self.request)
        serializer.save()

    def perform_update(self, serializer):
        _ensure_holiday_write_allowed(self.request)
        serializer.save()

    def perform_destroy(self, instance):
        _ensure_holiday_write_allowed(self.request)
        instance.delete()


class WeeklyHolidayViewSet(StandardModelViewSet):
    queryset = WeeklyHoliday.objects.all()
    serializer_class = WeeklyHolidaySerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if _is_admin_user(getattr(self.request, "user", None)):
            return queryset
        return queryset.filter(is_active=True)

    @action(detail=False, methods=["get", "post"], url_path="current")
    def current(self, request):
        if request.method == "POST":
            _ensure_holiday_write_allowed(request)

        current_obj, _ = WeeklyHoliday.objects.get_or_create(singleton_key=1, defaults={"days": [], "is_active": True})

        if request.method == "GET":
            if not _is_admin_user(getattr(request, "user", None)) and not bool(getattr(current_obj, "is_active", False)):
                return Response({"detail": "No active weekly holiday found.", "days": [], "is_active": False})
            return Response(self.get_serializer(current_obj).data)

        serializer = self.get_serializer(current_obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(singleton_key=1)
        return Response(serializer.data)


class RoutineOverrideViewSet(StandardModelViewSet):
    queryset = AcademicClassRoutineOverride.objects.select_related("routine").all()
    serializer_class = AcademicClassRoutineOverrideSerializer


class SyllabusViewSet(StandardModelViewSet):
    queryset = Syllabus.objects.select_related("school_class", "subject", "created_by").all()
    serializer_class = SyllabusSerializer
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    def get_queryset(self):
        queryset = super().get_queryset()
        q = (self.request.query_params.get("q") or "").strip()
        subject_id = self.request.query_params.get("subject")
        class_id = self.request.query_params.get("class") or self.request.query_params.get("school_class")
        section = (self.request.query_params.get("section") or "").strip().upper()

        if q:
            queryset = queryset.filter(Q(title__icontains=q) | Q(description__icontains=q))
        if subject_id:
            queryset = queryset.filter(subject_id=subject_id)
        if class_id:
            queryset = queryset.filter(school_class_id=class_id)
        if section:
            queryset = queryset.filter(section=section)

        role = getattr(self.request.user, "role", "")
        if role in {getattr(User, "ROLE_TEACHER", "TEACHER"), getattr(User, "ROLE_PARENT", "PARENT"), getattr(User, "ROLE_STUDENT", "STUDENT")}:
            queryset = queryset.filter(is_active=True)
        return queryset

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class EmployeeViewSet(StandardModelViewSet):
    queryset = Employee.objects.select_related("department", "designation").all()
    serializer_class = EmployeeSerializer


class StaffAttendanceViewSet(StandardModelViewSet):
    queryset = StaffAttendanceRecord.objects.select_related("employee").all()
    serializer_class = StaffAttendanceRecordSerializer


class LeaveRequestViewSet(StandardModelViewSet):
    queryset = LeaveRequest.objects.select_related("employee").all()
    serializer_class = LeaveRequestSerializer


class PayrollSalaryViewSet(StandardModelViewSet):
    queryset = PayrollSalary.objects.select_related("employee").all()
    serializer_class = PayrollSalarySerializer


class PayslipViewSet(StandardModelViewSet):
    queryset = Payslip.objects.select_related("employee").all()
    serializer_class = PayslipSerializer


class FeeHeadViewSet(StandardModelViewSet):
    queryset = FeeHead.objects.select_related("classroom").all()
    serializer_class = FeeHeadSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        frequency = (self.request.query_params.get("frequency") or "").strip()
        if frequency:
            queryset = queryset.filter(frequency=frequency)

        classroom_id = (self.request.query_params.get("classroom") or "").strip()
        if classroom_id.lower() in {"null", "none"}:
            queryset = queryset.filter(classroom__isnull=True)
        elif classroom_id.isdigit():
            queryset = queryset.filter(classroom_id=int(classroom_id))
        return queryset

    def perform_create(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="fee heads")
        serializer.save()

    def perform_update(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="fee heads")
        serializer.save()

    def perform_destroy(self, instance):
        _ensure_teacher_write_allowed(self.request, resource_label="fee heads")
        instance.delete()


class FeeInvoiceViewSet(StandardModelViewSet):
    queryset = FeeInvoice.objects.select_related(
        "student",
        "student__school_class",
        "fee_head",
    )
    serializer_class = FeeInvoiceSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        student_id = (self.request.query_params.get("student") or "").strip()
        if student_id.isdigit():
            queryset = queryset.filter(student_id=int(student_id))

        invoice_status = (self.request.query_params.get("status") or "").strip()
        if invoice_status:
            queryset = queryset.filter(status=invoice_status)

        classroom_id = (self.request.query_params.get("classroom") or "").strip()
        if classroom_id.isdigit():
            queryset = queryset.filter(student__school_class_id=int(classroom_id))

        search = (self.request.query_params.get("q") or "").strip()
        if search:
            search_filter = (
                Q(invoice_no__icontains=search)
                | Q(title__icontains=search)
                | Q(student__first_name__icontains=search)
                | Q(student__last_name__icontains=search)
                | Q(fee_head__name__icontains=search)
            )
            if search.isdigit():
                search_filter |= Q(student__roll_no=int(search))
            queryset = queryset.filter(search_filter)
        return queryset

    @action(detail=False, methods=["post"], url_path="bulk-generate")
    def bulk_generate(self, request):
        _ensure_teacher_write_allowed(request, resource_label="fee invoices")
        input_serializer = FeeInvoiceBulkGenerateSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        data = input_serializer.validated_data

        is_legacy_payload = "fee_head" in data
        fee_heads = [data["fee_head"]] if is_legacy_payload else data["fee_heads"]
        title_prefix = data.get("title", "").strip()
        invoice_details = []
        for fee_head in fee_heads:
            title = data["title"] if is_legacy_payload else (
                f"{title_prefix} - {fee_head.name}" if title_prefix else fee_head.name
            )
            if len(title) > 200:
                raise ValidationError({"title": "Generated invoice titles cannot exceed 200 characters."})
            amount = data["amount"] if is_legacy_payload else data.get("amount", fee_head.default_amount)
            invoice_details.append((fee_head, title, amount))

        created = 0
        skipped = 0
        with transaction.atomic():
            for fee_head, title, amount in invoice_details:
                students = Student.objects.filter(
                    Q(user__isnull=True) | Q(user__is_active=True)
                )
                if data.get("classroom") is not None:
                    students = students.filter(school_class=data["classroom"])
                else:
                    students = students.filter(school_class__isnull=False)
                    if fee_head.classroom_id:
                        students = students.filter(school_class_id=fee_head.classroom_id)

                students = students.order_by("pk")
                for student in students:
                    _, was_created = FeeInvoice.objects.get_or_create(
                        student=student,
                        fee_head=fee_head,
                        title=title,
                        defaults={
                            "due_date": data["due_date"],
                            "amount": amount,
                            "academic_session": data.get("academic_session", ""),
                        },
                    )
                    if was_created:
                        created += 1
                    else:
                        skipped += 1
        return Response({"created": created, "skipped": skipped})

    @action(detail=True, methods=["post"], url_path="apply-discount")
    def apply_discount(self, request, *args, **kwargs):
        _ensure_teacher_write_allowed(request, resource_label="fee invoices")
        with transaction.atomic():
            invoice = self.get_object()
            invoice = FeeInvoice.objects.select_for_update().get(pk=invoice.pk)
            input_serializer = FeeInvoiceDiscountSerializer(
                data=request.data,
                context={"invoice": invoice},
            )
            input_serializer.is_valid(raise_exception=True)
            invoice.discount = input_serializer.validated_data["discount"]
            invoice.discount_reason = input_serializer.validated_data["discount_reason"]
            invoice.discount_approved_by = input_serializer.validated_data["discount_approved_by"]
            invoice.save(
                update_fields=["discount", "discount_reason", "discount_approved_by"]
            )
            response_serializer = self.get_serializer(invoice)
        return Response(response_serializer.data)

    def perform_create(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="fee invoices")
        serializer.save()

    def perform_update(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="fee invoices")
        serializer.save()

    def perform_destroy(self, instance):
        _ensure_teacher_write_allowed(self.request, resource_label="fee invoices")
        instance.delete()


class FeePaymentViewSet(StandardModelViewSet):
    queryset = FeePayment.objects.select_related("invoice", "invoice__student", "received_by").all()
    serializer_class = FeePaymentSerializer

    @action(detail=False, methods=["post"], url_path="bulk-collect")
    def bulk_collect(self, request):
        _ensure_teacher_write_allowed(request, resource_label="fee payments")
        with transaction.atomic():
            input_serializer = FeePaymentBulkCollectSerializer(data=request.data)
            input_serializer.is_valid(raise_exception=True)
            data = input_serializer.validated_data
            student = data["student"]
            items = data["items"]
            invoice_ids = [item["invoice_id"].id for item in items]
            locked_invoices = {
                invoice.id: invoice
                for invoice in FeeInvoice.objects.select_for_update()
                .filter(id__in=invoice_ids)
                .order_by("id")
            }
            receipt_no = data["reference_no"].strip() or (
                f"RCP-{data['payment_date']:%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
            )
            total_discount = Decimal("0.00")
            total_paid = Decimal("0.00")
            payment_rows = []

            for index, item in enumerate(items, start=1):
                invoice_id = item["invoice_id"].id
                invoice = locked_invoices.get(invoice_id)
                if invoice is None:
                    raise ValidationError({"items": f"Invoice {invoice_id} does not exist."})
                if invoice.student_id != student.id:
                    raise ValidationError(
                        {"items": f"Invoice {invoice_id} does not belong to the selected student."}
                    )
                if invoice.status == FeeInvoice.STATUS_CANCELLED:
                    raise ValidationError({"items": f"Invoice {invoice_id} is cancelled."})

                discount = item.get("discount", invoice.discount)
                discount_reason = item.get("discount_reason", invoice.discount_reason).strip()
                discount_approved_by = item.get(
                    "discount_approved_by",
                    invoice.discount_approved_by,
                ).strip()
                if discount > invoice.amount:
                    raise ValidationError(
                        {"items": f"Item {index}: discount cannot exceed the invoice amount."}
                    )
                if discount > 0 and not discount_reason:
                    raise ValidationError(
                        {"items": f"Item {index}: a discount reason is required."}
                    )

                pay_amount = item["pay_amount"]
                remaining_due = invoice.amount - discount - invoice.paid_amount
                if pay_amount > remaining_due:
                    raise ValidationError(
                        {"items": f"Item {index}: payment exceeds the remaining due amount."}
                    )

                invoice.discount = discount
                invoice.discount_reason = discount_reason
                invoice.discount_approved_by = discount_approved_by
                invoice.paid_amount += pay_amount
                invoice.save(
                    update_fields=[
                        "discount",
                        "discount_reason",
                        "discount_approved_by",
                        "paid_amount",
                    ]
                )
                payment = FeePayment.objects.create(
                    invoice=invoice,
                    amount=pay_amount,
                    payment_method=data["payment_method"],
                    payment_date=data["payment_date"],
                    reference_no=receipt_no,
                    note=data["note"],
                    received_by=request.user,
                )
                total_discount += discount
                total_paid += pay_amount
                payment_rows.append(
                    {
                        "payment_id": payment.id,
                        "invoice_id": invoice.id,
                        "invoice_no": invoice.invoice_no,
                        "title": invoice.title,
                        "pay_amount": str(pay_amount),
                        "discount": str(discount),
                        "discount_reason": discount_reason,
                        "discount_approved_by": discount_approved_by,
                        "remaining_due": str(max(Decimal("0.00"), invoice.amount - discount - invoice.paid_amount)),
                    }
                )

        return Response(
            {
                "receipt_no": receipt_no,
                "student_name": f"{student.first_name} {student.last_name}".strip(),
                "payment_date": data["payment_date"],
                "payment_method": data["payment_method"],
                "total_discount": str(total_discount),
                "total_paid": str(total_paid),
                "payments": payment_rows,
            }
        )

    def perform_create(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="fee payments")
        invoice_id = serializer.validated_data["invoice"].id
        with transaction.atomic():
            invoice = FeeInvoice.objects.select_for_update().get(pk=invoice_id)
            if invoice.status == FeeInvoice.STATUS_CANCELLED:
                raise ValidationError({"invoice": "Cannot record a payment against a cancelled invoice."})
            payment = serializer.save(invoice=invoice, received_by=self.request.user)
            invoice.paid_amount += payment.amount
            invoice.save(update_fields=["paid_amount"])

    def perform_update(self, serializer):
        _ensure_teacher_write_allowed(self.request, resource_label="fee payments")
        payment_id = serializer.instance.pk
        with transaction.atomic():
            current_payment = FeePayment.objects.select_for_update().get(pk=payment_id)
            old_invoice_id = current_payment.invoice_id
            old_amount = current_payment.amount
            next_invoice = serializer.validated_data.get("invoice", current_payment.invoice)
            invoice_ids = sorted({old_invoice_id, next_invoice.id})
            locked_invoices = {
                invoice.id: invoice
                for invoice in FeeInvoice.objects.select_for_update().filter(id__in=invoice_ids).order_by("id")
            }
            old_invoice = locked_invoices[old_invoice_id]
            new_invoice = locked_invoices[next_invoice.id]
            if new_invoice.status == FeeInvoice.STATUS_CANCELLED:
                raise ValidationError({"invoice": "Cannot record a payment against a cancelled invoice."})

            serializer.instance = current_payment
            payment = serializer.save(invoice=new_invoice)
            if old_invoice.id == new_invoice.id:
                old_invoice.paid_amount += payment.amount - old_amount
                old_invoice.save(update_fields=["paid_amount"])
            else:
                old_invoice.paid_amount -= old_amount
                new_invoice.paid_amount += payment.amount
                old_invoice.save(update_fields=["paid_amount"])
                new_invoice.save(update_fields=["paid_amount"])

    def perform_destroy(self, instance):
        _ensure_teacher_write_allowed(self.request, resource_label="fee payments")
        with transaction.atomic():
            payment = FeePayment.objects.select_for_update().get(pk=instance.pk)
            invoice = FeeInvoice.objects.select_for_update().get(pk=payment.invoice_id)
            invoice.paid_amount -= payment.amount
            payment.delete()
            invoice.save(update_fields=["paid_amount"])


class FinanceTransactionViewSet(StandardModelViewSet):
    queryset = FinanceTransaction.objects.all()
    serializer_class = FinanceTransactionSerializer


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def finance_reports_summary(request):
    today = timezone.localdate()
    month_start = today.replace(day=1)
    raw_start = (request.query_params.get("start_date") or "").strip()
    raw_end = (request.query_params.get("end_date") or "").strip()
    start_date = parse_date(raw_start) if raw_start else month_start
    end_date = parse_date(raw_end) if raw_end else today

    if (raw_start and (start_date is None or start_date.isoformat() != raw_start)) or (
        raw_end and (end_date is None or end_date.isoformat() != raw_end)
    ):
        return Response(
            {"detail": "Dates must use YYYY-MM-DD format."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if start_date > end_date:
        return Response(
            {"detail": "start_date cannot be later than end_date."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    fee_payments = FeePayment.objects.filter(payment_date__range=(start_date, end_date))
    finance_transactions = FinanceTransaction.objects.filter(tx_date__range=(start_date, end_date))
    totals_by_method = {
        row["payment_method"]: row["total"]
        for row in fee_payments.values("payment_method").annotate(total=Sum("amount"))
    }
    payment_methods = (
        FeePayment.METHOD_CASH,
        FeePayment.METHOD_BKASH,
        FeePayment.METHOD_NAGAD,
        FeePayment.METHOD_BANK,
        FeePayment.METHOD_OTHER,
    )
    by_payment_method = {
        method: totals_by_method.get(method, Decimal("0.00"))
        for method in payment_methods
    }

    total_fee_income = fee_payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    total_other_income = finance_transactions.filter(
        tx_type=FinanceTransaction.TYPE_PAYMENT
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    total_expenses = finance_transactions.filter(
        tx_type=FinanceTransaction.TYPE_EXPENSE
    ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    total_income = total_fee_income + total_other_income

    cashbook = []
    for payment in fee_payments.select_related(
        "invoice",
        "invoice__student",
        "invoice__fee_head",
    ):
        invoice = payment.invoice
        student_name = f"{invoice.student.first_name} {invoice.student.last_name}".strip()
        description = f"{invoice.invoice_no} — {student_name}"
        if payment.reference_no:
            description = f"{description} · Ref: {payment.reference_no}"
        if payment.note:
            description = f"{description} · {payment.note}"
        cashbook.append({
            "_sort": (payment.payment_date, payment.created_at, 0, payment.id),
            "date": payment.payment_date.isoformat(),
            "type": "FEE_PAYMENT",
            "category": invoice.fee_head.name if invoice.fee_head_id else "Student Fees",
            "description": description,
            "amount": payment.amount,
            "direction": "IN",
        })

    for transaction_item in finance_transactions.filter(
        tx_type__in=(FinanceTransaction.TYPE_PAYMENT, FinanceTransaction.TYPE_EXPENSE)
    ):
        is_expense = transaction_item.tx_type == FinanceTransaction.TYPE_EXPENSE
        description = " · ".join(
            value
            for value in (
                transaction_item.code,
                transaction_item.party_name,
                transaction_item.tx_by,
                transaction_item.note,
            )
            if value
        )
        cashbook.append({
            "_sort": (transaction_item.tx_date, transaction_item.created_at, 1, transaction_item.id),
            "date": transaction_item.tx_date.isoformat(),
            "type": transaction_item.tx_type,
            "category": "Expense" if is_expense else "Other Income",
            "description": description,
            "amount": transaction_item.amount,
            "direction": "OUT" if is_expense else "IN",
        })

    cashbook.sort(key=lambda row: row["_sort"])
    for row in cashbook:
        row.pop("_sort")

    return Response({
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "total_fee_income": total_fee_income,
        "total_other_income": total_other_income,
        "total_expenses": total_expenses,
        "total_income": total_income,
        "net_balance": total_income - total_expenses,
        "by_payment_method": by_payment_method,
        "cashbook": cashbook,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    serializer = MeSerializer(request.user, context={"request": request})
    return Response(serializer.data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def change_password(request):
    password = request.data.get("new_password") or request.data.get("password") or ""
    if not password:
        return Response({"detail": "New password is required."}, status=status.HTTP_400_BAD_REQUEST)
    validate_password(password, request.user)
    request.user.set_password(password)
    request.user.must_change_password = False
    request.user.save(update_fields=["password", "must_change_password"])
    send_password_changed_email(user=request.user)
    return Response({"detail": "Password changed successfully."})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def profile_picture(request):
    picture = request.FILES.get("profile_picture") or request.FILES.get("file")
    if not picture:
        return Response({"detail": "Profile picture file is required."}, status=status.HTTP_400_BAD_REQUEST)
    request.user.profile_picture = picture
    request.user.save(update_fields=["profile_picture"])
    return Response(MeSerializer(request.user, context={"request": request}).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def teachers(request):
    queryset = User.objects.filter(role=getattr(User, "ROLE_TEACHER", "TEACHER")).order_by("first_name", "username")
    return Response(UserAdminSerializer(queryset, many=True).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard(request):
    user = getattr(request, "user", None)
    role = getattr(user, "role", "") or ""

    if role == getattr(User, "ROLE_STUDENT", "STUDENT"):
        payload = _build_student_dashboard_payload(user)
    elif role == getattr(User, "ROLE_PARENT", "PARENT"):
        payload = _build_parent_dashboard_payload(user)
    elif role == getattr(User, "ROLE_TEACHER", "TEACHER"):
        payload = _build_teacher_dashboard_payload(user)
    else:
        payload = _build_admin_dashboard_payload(user)

    payload["server_date"] = timezone.localdate()
    return Response(payload)


@api_view(["GET"])
@permission_classes([AllowAny])
def server_time(request):
    return Response({"server_time": timezone.now(), "timezone": str(timezone.get_current_timezone())})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def live_calendar(request):
    user = getattr(request, "user", None)
    school_class_id = request.query_params.get("class") or request.query_params.get("school_class")
    section = (request.query_params.get("section") or "").strip().upper()
    start_raw = request.query_params.get("start")
    end_raw = request.query_params.get("end")
    start = parse_date(start_raw) if isinstance(start_raw, str) else None
    end = parse_date(end_raw) if isinstance(end_raw, str) else None

    if getattr(user, "role", "") == getattr(User, "ROLE_STUDENT", "STUDENT"):
        student = Student.objects.filter(user=user).only("school_class_id", "section").first()
        if not student or not student.school_class_id:
            return Response({"detail": "Student profile not found."}, status=status.HTTP_403_FORBIDDEN)
        school_class_id = student.school_class_id
        section = (student.section or "").strip().upper()

    if not school_class_id or not start or not end:
        return Response({"detail": "class, start, end are required."}, status=status.HTTP_400_BAD_REQUEST)

    routines = AcademicClassRoutine.objects.select_related(
        "school_class",
        "subject",
        "subject_teacher",
        "subject__subject_teacher",
    ).filter(school_class_id=school_class_id)
    if section:
        routines = routines.filter(section=section)

    overrides = AcademicClassRoutineOverride.objects.select_related(
        "routine",
        "routine__subject",
        "routine__subject_teacher",
    ).filter(routine__in=routines, date__gte=start, date__lte=end)
    override_map = {(row.routine_id, row.date): row for row in overrides}

    out = []
    cur = start
    one_day = datetime.timedelta(days=1)
    while cur <= end:
        holiday = _get_holiday_for_date(cur)
        if holiday:
            out.append(
                {
                    "date": str(cur),
                    "routine_id": f"holiday-{holiday.get('kind', 'DATE')}",
                    "override_id": None,
                    "is_override": False,
                    "day_of_week": None,
                    "start_time": None,
                    "end_time": None,
                    "school_class_id": int(school_class_id) if str(school_class_id).isdigit() else None,
                    "section": section or "",
                    "subject_id": None,
                    "subject_label": holiday.get("title") or "Holiday",
                    "subject_teacher_label": "",
                    "routine_type": "HOLIDAY",
                    "subject_type": "",
                    "live_enabled": False,
                    "meet_link": "",
                    "is_holiday": True,
                    "holiday": holiday,
                }
            )
            cur += one_day
            continue

        for routine in routines:
            routine_py_weekday = (routine.day_of_week - 2) % 7
            if cur.weekday() != routine_py_weekday:
                continue
            override = override_map.get((routine.id, cur))
            start_time = override.start_time if override else routine.start_time
            end_time = override.end_time if override else routine.end_time
            meet_link = override.meet_link if override and override.meet_link else routine.meet_link
            out.append(
                {
                    "date": str(cur),
                    "routine_id": routine.id,
                    "override_id": override.id if override else None,
                    "is_override": bool(override),
                    "day_of_week": routine.day_of_week,
                    "start_time": start_time,
                    "end_time": end_time,
                    "school_class_id": routine.school_class_id,
                    "section": routine.section or "",
                    "subject_id": routine.subject_id,
                    "subject_label": routine.subject_label,
                    "subject_teacher_label": routine.subject_teacher_label,
                    "routine_type": routine.routine_type,
                    "subject_type": getattr(routine.subject, "subject_type", "") if routine.subject_id else "",
                    "live_enabled": routine.live_enabled,
                    "meet_link": meet_link or "",
                    "is_holiday": False,
                    "holiday": None,
                }
            )
        cur += one_day

    return Response(out)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def holiday_calendar(request):
    start_raw = request.query_params.get("start")
    end_raw = request.query_params.get("end")
    start = parse_date(start_raw) if isinstance(start_raw, str) else None
    end = parse_date(end_raw) if isinstance(end_raw, str) else None
    if not start or not end:
        return Response({"detail": "start and end are required."}, status=status.HTTP_400_BAD_REQUEST)

    out = []
    cur = start
    one_day = datetime.timedelta(days=1)
    while cur <= end:
        holiday = _get_holiday_for_date(cur)
        if holiday:
            out.append({"date": str(cur), "is_holiday": True, "holiday": holiday})
        cur += one_day

    return Response(out)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def google_oauth_status(request):
    credential = GoogleOAuthCredential.get_active()
    return Response(
        {
            "connected": credential.is_connected() if credential else False,
            "access_token_valid": credential.is_access_token_valid() if credential else False,
            "calendar_id": credential.calendar_id if credential else "",
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def google_oauth_start(request):
    if not _is_admin_user(request.user):
        return Response({"detail": "Only admin can connect Google OAuth."}, status=status.HTTP_403_FORBIDDEN)

    client_id, client_secret, redirect_uri, scopes = get_oauth_config()
    if not client_id or not client_secret:
        return Response(
            {"detail": "Google OAuth client is not configured. Set GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    state = secrets.token_urlsafe(24)
    GoogleOAuthState.objects.create(state=state)
    return Response(
        {
            "auth_url": build_auth_url(state),
            "redirect_uri": redirect_uri,
            "scopes": scopes,
        }
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def google_oauth_callback(request):
    state = (request.query_params.get("state") or "").strip()
    code = (request.query_params.get("code") or "").strip()
    error = (request.query_params.get("error") or "").strip()

    if error:
        return HttpResponse(f"Google OAuth failed: {escape(error)}", status=400)
    if not state or not code:
        return HttpResponse("Missing state or code.", status=400)

    oauth_state = GoogleOAuthState.objects.filter(state=state, used_at__isnull=True).first()
    if not oauth_state:
        return HttpResponse("Invalid/expired state.", status=400)

    try:
        exchange_code_for_tokens(code)
        oauth_state.mark_used()
    except Exception as exc:
        return HttpResponse(f"Token exchange failed: {escape(str(exc))}", status=400)

    frontend_url = os.environ.get("GOOGLE_OAUTH_SUCCESS_REDIRECT") or getattr(settings, "GOOGLE_OAUTH_SUCCESS_REDIRECT", "") or ""
    if frontend_url:
        safe_url = escape(frontend_url)
        return HttpResponse(f"<script>window.location='{safe_url}';</script>Connected. Redirecting...", content_type="text/html")
    return HttpResponse("Google Calendar connected successfully. You can close this tab.")
