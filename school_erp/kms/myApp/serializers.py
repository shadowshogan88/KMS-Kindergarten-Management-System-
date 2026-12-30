from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.crypto import get_random_string
from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator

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
    MediaItem,
    Notice,
    Notification,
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
from .emails import send_student_credentials_email, send_teacher_credentials_email

User = get_user_model()


def make_model_serializer(model, *, fields="__all__", read_only_fields=(), validators=None):
    meta_attrs = {"model": model, "fields": fields, "read_only_fields": read_only_fields}
    if validators is not None:
        meta_attrs["validators"] = validators
    meta = type("Meta", (), meta_attrs)
    return type(f"{model.__name__}Serializer", (serializers.ModelSerializer,), {"Meta": meta})


class MeSerializer(serializers.ModelSerializer):
    portal_role_id = serializers.IntegerField(source="portal_role.id", read_only=True)
    portal_role_name = serializers.CharField(source="portal_role.name", read_only=True)
    portal_permissions = serializers.SerializerMethodField()
    student_id = serializers.SerializerMethodField()
    student_school_class_id = serializers.SerializerMethodField()
    student_school_class_label = serializers.SerializerMethodField()
    student_section = serializers.SerializerMethodField()
    is_class_teacher = serializers.SerializerMethodField()
    class_teacher_assignments = serializers.SerializerMethodField()
    profile_picture_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_superuser",
            "phone",
            "profile_picture_url",
            "must_change_password",
            "portal_role_id",
            "portal_role_name",
            "portal_permissions",
            "student_id",
            "student_school_class_id",
            "student_school_class_label",
            "student_section",
            "is_class_teacher",
            "class_teacher_assignments",
        )

    def get_profile_picture_url(self, obj):
        picture = getattr(obj, "profile_picture", None)
        if not picture:
            return ""
        try:
            url = picture.url
        except Exception:
            return ""
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url

    def get_portal_permissions(self, obj):
        permissions = {}
        role = getattr(obj, "portal_role", None)
        if not role:
            return permissions
        for permission in role.permissions.all():
            permissions[permission.path] = {
                "can_view": permission.can_view,
                "can_create": permission.can_create,
                "can_edit": permission.can_edit,
                "can_delete": permission.can_delete,
            }
        return permissions

    def _student(self, obj):
        if getattr(obj, "role", None) != getattr(User, "ROLE_STUDENT", "STUDENT"):
            return None
        return Student.objects.filter(user=obj).select_related("school_class").first()

    def get_student_id(self, obj):
        student = self._student(obj)
        return getattr(student, "id", None) if student else None

    def get_student_school_class_id(self, obj):
        student = self._student(obj)
        return getattr(student, "school_class_id", None) if student else None

    def get_student_school_class_label(self, obj):
        student = self._student(obj)
        school_class = getattr(student, "school_class", None) if student else None
        return getattr(school_class, "name", "") if school_class else ""

    def get_student_section(self, obj):
        student = self._student(obj)
        return getattr(student, "section", "") if student else ""

    def _subject_teacher_ids(self, obj):
        user_id = getattr(obj, "id", None)
        user_email = str(getattr(obj, "email", "") or "").strip().lower()
        user_phone = str(getattr(obj, "phone", "") or "").strip()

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

    def get_is_class_teacher(self, obj):
        teacher_ids = self._subject_teacher_ids(obj)
        if not teacher_ids:
            return False
        return ClassTeacher.objects.filter(teacher_id__in=teacher_ids).exists()

    def get_class_teacher_assignments(self, obj):
        teacher_ids = self._subject_teacher_ids(obj)
        if not teacher_ids:
            return []
        rows = (
            ClassTeacher.objects.select_related("school_class")
            .filter(teacher_id__in=teacher_ids)
            .order_by("school_class_id", "section", "id")
        )
        out = []
        for row in rows:
            school_class = getattr(row, "school_class", None)
            out.append(
                {
                    "id": row.id,
                    "school_class_id": row.school_class_id,
                    "school_class_label": getattr(school_class, "name", "") if school_class else "",
                    "section": row.section or "",
                    "classroom_label": row.classroom_label,
                }
            )
        return out


class PortalRoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = PortalRole
        fields = "__all__"


class PortalRolePermissionSerializer(serializers.ModelSerializer):
    role_name = serializers.CharField(source="role.name", read_only=True)

    class Meta:
        model = PortalRolePermission
        fields = "__all__"
        validators = [
            UniqueTogetherValidator(
                queryset=PortalRolePermission.objects.all(),
                fields=["role", "path"],
                message="The fields role, path must make a unique set.",
            )
        ]

    def validate_path(self, value):
        value = (value or "").strip()
        if value and not value.startswith("/"):
            value = f"/{value}"
        return value.rstrip("/") if len(value) > 1 else value


class UserAdminSerializer(serializers.ModelSerializer):
    portal_role_id = serializers.IntegerField(source="portal_role.id", read_only=True)
    portal_role_name = serializers.CharField(source="portal_role.name", read_only=True)
    profile_picture_url = serializers.SerializerMethodField(read_only=True)
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "phone",
            "profile_picture_url",
            "portal_role",
            "portal_role_id",
            "portal_role_name",
            "is_active",
            "must_change_password",
            "password",
        )

    def get_profile_picture_url(self, obj):
        picture = getattr(obj, "profile_picture", None)
        if not picture:
            return ""
        try:
            url = picture.url
        except Exception:
            return ""
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if not self.instance:
            return attrs
        next_username = attrs.get("username")
        if (
            next_username is not None
            and next_username != self.instance.username
            and self.instance.role in {getattr(User, "ROLE_STUDENT", "STUDENT"), getattr(User, "ROLE_TEACHER", "TEACHER")}
        ):
            raise serializers.ValidationError({"username": "Username cannot be changed for student/teacher accounts."})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password", "")
        user = super().create(validated_data)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", "")
        user = super().update(instance, validated_data)
        if password:
            user.set_password(password)
            user.save(update_fields=["password"])
        return user


class SubjectSerializer(serializers.ModelSerializer):
    classroom = serializers.CharField(write_only=True, required=False, allow_blank=True)
    classroom_key = serializers.CharField(read_only=True)
    classroom_label = serializers.CharField(read_only=True)
    subject_teacher_label = serializers.CharField(read_only=True)

    class Meta:
        model = Subject
        fields = "__all__"

    def validate(self, attrs):
        attrs = super().validate(attrs)
        classroom = (attrs.pop("classroom", "") or "").strip()
        if classroom:
            class_id, section = classroom.split(":", 1) if ":" in classroom else (classroom, "")
            try:
                school_class = SchoolClass.objects.get(id=int(class_id))
            except (ValueError, SchoolClass.DoesNotExist):
                raise serializers.ValidationError({"classroom": "Invalid class selection."})
            attrs["school_class"] = school_class
            attrs["section"] = section.strip().upper()
        return attrs


class SubjectTeacherSerializer(serializers.ModelSerializer):
    user_label = serializers.SerializerMethodField(read_only=True)
    user_username = serializers.SerializerMethodField(read_only=True)
    create_user = serializers.BooleanField(write_only=True, required=False, default=True)
    username = serializers.CharField(write_only=True, required=False, allow_blank=True, default="")
    password = serializers.CharField(write_only=True, required=False, allow_blank=True, default="")
    generated_username = serializers.CharField(read_only=True, default="")
    generated_password = serializers.CharField(read_only=True, default="")

    class Meta:
        model = SubjectTeacher
        fields = "__all__"

    def get_user_label(self, obj):
        user = getattr(obj, "user", None)
        if not user:
            return ""
        return (user.get_full_name() or "").strip() or user.username

    def get_user_username(self, obj):
        user = getattr(obj, "user", None)
        return getattr(user, "username", "") if user else ""

    def _generate_auto_username(self):
        year = timezone.now().strftime("%y")
        for _ in range(50):
            candidate = f"tid{year}{get_random_string(5, allowed_chars='0123456789')}"
            if not User.objects.filter(username=candidate).exists():
                return candidate
        raise serializers.ValidationError({"username": "Unable to generate a unique username. Try again."})

    def _assign_teacher_portal_role(self, user):
        if not user or getattr(user, "portal_role_id", None):
            return
        role = (
            PortalRole.objects.filter(is_active=True, name__iexact="Teachers").first()
            or PortalRole.objects.filter(is_active=True, name__iexact="Teacher").first()
            or PortalRole.objects.filter(is_active=True, name__iexact="TEACHER").first()
        )
        if not role:
            return
        user.portal_role = role
        user.save(update_fields=["portal_role"])

    def create(self, validated_data):
        create_user = bool(validated_data.pop("create_user", True))
        desired_username = (validated_data.pop("username", "") or "").strip()
        desired_password = (validated_data.pop("password", "") or "").strip()
        with transaction.atomic():
            teacher = super().create(validated_data)
            if not create_user:
                return teacher
            if not teacher.email:
                raise serializers.ValidationError({"email": "Email is required for teacher login account."})
            username = desired_username or self._generate_auto_username()
            if User.objects.filter(username=username).exists():
                raise serializers.ValidationError({"username": "This username is already taken."})
            password = desired_password or f"Tea{get_random_string(6, allowed_chars='0123456789')}"
            user = User.objects.create_user(
                username=username,
                password=password,
                email=teacher.email,
                first_name=teacher.name,
                role=getattr(User, "ROLE_TEACHER", "TEACHER"),
                phone=teacher.phone,
            )
            self._assign_teacher_portal_role(user)
            user.must_change_password = True
            user.save(update_fields=["must_change_password"])
            teacher.user = user
            teacher.save(update_fields=["user", "name", "phone", "email", "updated_at"])
            send_teacher_credentials_email(teacher=teacher, username=username, password=password)
        self._generated_username = username
        self._generated_password = password
        return teacher

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["generated_username"] = getattr(self, "_generated_username", "") or ""
        data["generated_password"] = getattr(self, "_generated_password", "") or ""
        return data


class AcademicClassRoutineSerializer(serializers.ModelSerializer):
    school_class_label = serializers.CharField(read_only=True)
    subject_label = serializers.CharField(read_only=True)
    subject_teacher_label = serializers.CharField(read_only=True)

    class Meta:
        model = AcademicClassRoutine
        fields = "__all__"


class SpecialLiveClassSerializer(serializers.ModelSerializer):
    school_class_name = serializers.CharField(source="school_class.name", read_only=True)
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = SpecialLiveClass
        fields = (
            "id",
            "school_class",
            "school_class_name",
            "section",
            "date",
            "start_time",
            "end_time",
            "title",
            "description",
            "meet_link",
            "meet_event_id",
            "is_active",
            "created_by",
            "created_by_username",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_by", "created_at", "updated_at")


class SyllabusSerializer(serializers.ModelSerializer):
    school_class_name = serializers.CharField(source="school_class.name", read_only=True)
    subject_name = serializers.SerializerMethodField()
    subject_code = serializers.SerializerMethodField()
    created_by_username = serializers.CharField(source="created_by.username", read_only=True)
    pdf_url = serializers.SerializerMethodField()

    class Meta:
        model = Syllabus
        fields = "__all__"
        read_only_fields = ("created_by", "created_at", "updated_at")
        extra_kwargs = {
            "subject": {"required": False, "allow_null": True},
        }

    def get_pdf_url(self, obj):
        pdf = getattr(obj, "pdf_file", None)
        if not pdf:
            return ""
        try:
            url = pdf.url
        except Exception:
            return ""
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url

    def get_subject_name(self, obj):
        subject = getattr(obj, "subject", None)
        return getattr(subject, "name", "") if subject else ""

    def get_subject_code(self, obj):
        subject = getattr(obj, "subject", None)
        return getattr(subject, "code", "") if subject else ""


class ClassTeacherSerializer(serializers.ModelSerializer):
    classroom = serializers.CharField(write_only=True, required=False, allow_blank=True)
    classroom_key = serializers.CharField(read_only=True)
    classroom_label = serializers.CharField(read_only=True)
    teacher_label = serializers.CharField(read_only=True)
    teacher_email = serializers.SerializerMethodField(read_only=True)
    teacher_phone = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = ClassTeacher
        fields = "__all__"
        validators = []
        extra_kwargs = {
            "school_class": {"required": False},
            "section": {"required": False, "allow_blank": True},
        }

    def validate(self, attrs):
        attrs = super().validate(attrs)
        classroom = (attrs.pop("classroom", "") or "").strip()
        if classroom:
            class_id, section = classroom.split(":", 1) if ":" in classroom else (classroom, "")
            try:
                school_class = SchoolClass.objects.get(id=int(class_id))
            except (ValueError, SchoolClass.DoesNotExist):
                raise serializers.ValidationError({"classroom": "Invalid class selection."})
            attrs["school_class"] = school_class
            attrs["section"] = section.strip().upper()
        return attrs

    def get_teacher_email(self, obj):
        teacher = getattr(obj, "teacher", None)
        return getattr(teacher, "email", "") if teacher else ""

    def get_teacher_phone(self, obj):
        teacher = getattr(obj, "teacher", None)
        return getattr(teacher, "phone", "") if teacher else ""


class NotificationRecipientSerializer(serializers.ModelSerializer):
    notification_title = serializers.CharField(source="notification.title", read_only=True)
    notification_message = serializers.CharField(source="notification.message", read_only=True)
    action_url = serializers.CharField(source="notification.action_url", read_only=True)

    class Meta:
        model = NotificationRecipient
        fields = (
            "id",
            "notification",
            "notification_title",
            "notification_message",
            "action_url",
            "is_read",
            "read_at",
            "created_at",
        )


class StudentSerializer(serializers.ModelSerializer):
    user_label = serializers.SerializerMethodField(read_only=True)
    user_email = serializers.SerializerMethodField(read_only=True)
    user_username = serializers.SerializerMethodField(read_only=True)
    school_class_label = serializers.CharField(source="school_class.name", read_only=True)
    create_user = serializers.BooleanField(write_only=True, required=False, default=True)
    username = serializers.CharField(write_only=True, required=False, allow_blank=True, default="")
    password = serializers.CharField(write_only=True, required=False, allow_blank=True, default="")
    generated_username = serializers.CharField(read_only=True, default="")
    generated_password = serializers.CharField(read_only=True, default="")

    class Meta:
        model = Student
        fields = "__all__"

    def get_user_label(self, obj):
        user = getattr(obj, "user", None)
        if not user:
            return ""
        return (user.get_full_name() or "").strip() or user.username

    def get_user_email(self, obj):
        user = getattr(obj, "user", None)
        return getattr(user, "email", "") if user else ""

    def get_user_username(self, obj):
        user = getattr(obj, "user", None)
        return getattr(user, "username", "") if user else ""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        create_user = bool(attrs.get("create_user", True))
        if create_user and attrs.get("user"):
            raise serializers.ValidationError({"user": "Do not pass user when create_user=true."})
        if create_user:
            email = (attrs.get("email", "") or "").strip()
            if not email:
                raise serializers.ValidationError({"email": "Email is required when creating a student login."})
        return attrs

    def _generate_auto_username(self):
        year = timezone.now().strftime("%y")
        for _ in range(50):
            candidate = f"sid{year}{get_random_string(5, allowed_chars='0123456789')}"
            if not User.objects.filter(username=candidate).exists():
                return candidate
        raise serializers.ValidationError({"username": "Unable to generate a unique username. Try again."})

    def _assign_student_portal_role(self, user):
        if not user or getattr(user, "portal_role_id", None):
            return
        role = (
            PortalRole.objects.filter(is_active=True, name__iexact="Students").first()
            or PortalRole.objects.filter(is_active=True, name__iexact="Student").first()
            or PortalRole.objects.filter(is_active=True, name__iexact="STUDENT").first()
        )
        if not role:
            return
        user.portal_role = role
        user.save(update_fields=["portal_role"])

    def create(self, validated_data):
        create_user = bool(validated_data.pop("create_user", True))
        desired_username = (validated_data.pop("username", "") or "").strip()
        desired_password = (validated_data.pop("password", "") or "").strip()
        with transaction.atomic():
            student = super().create(validated_data)
            if not create_user:
                return student
            email = (student.email or "").strip()
            if not email:
                raise serializers.ValidationError({"email": "Email is required when creating a student login."})
            if User.objects.filter(email__iexact=email).exists():
                raise serializers.ValidationError({"email": "A user with this email already exists."})
            username = desired_username or self._generate_auto_username()
            if User.objects.filter(username=username).exists():
                raise serializers.ValidationError({"username": "This username is already taken."})
            password = desired_password or f"Stu{get_random_string(6, allowed_chars='0123456789')}"
            user = User.objects.create_user(
                username=username,
                password=password,
                email=email,
                first_name=student.first_name,
                last_name=student.last_name,
                role=getattr(User, "ROLE_STUDENT", "STUDENT"),
                phone=student.phone,
            )
            self._assign_student_portal_role(user)
            user.must_change_password = True
            user.save(update_fields=["must_change_password"])
            student.user = user
            student.save(update_fields=["user", "email", "phone"])
            send_student_credentials_email(student=student, username=username, password=password)
        self._generated_username = username
        self._generated_password = password
        return student

    def update(self, instance, validated_data):
        school_class_changed = "school_class" in validated_data and validated_data.get("school_class") != instance.school_class
        section_changed = "section" in validated_data and (validated_data.get("section") or "").strip().upper() != (instance.section or "")
        if school_class_changed or section_changed:
            validated_data["roll_no"] = None
        return super().update(instance, validated_data)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["generated_username"] = getattr(self, "_generated_username", "") or ""
        data["generated_password"] = getattr(self, "_generated_password", "") or ""
        return data


DepartmentSerializer = make_model_serializer(Department)
SchoolClassSerializer = make_model_serializer(SchoolClass)
SectionSerializer = make_model_serializer(Section)
RoomSerializer = make_model_serializer(Room)
DesignationSerializer = make_model_serializer(Designation)
ParentProfileSerializer = make_model_serializer(ParentProfile)
ClassroomSerializer = make_model_serializer(Classroom)
EnrollmentSerializer = make_model_serializer(Enrollment)
LiveClassSerializer = make_model_serializer(LiveClass)
AttendanceRecordSerializer = make_model_serializer(AttendanceRecord)
AcademicAttendanceRecordSerializer = make_model_serializer(AcademicAttendanceRecord, validators=[])


class ExamSerializer(serializers.ModelSerializer):
    classroom_label = serializers.CharField(read_only=True)

    class Meta:
        model = Exam
        fields = "__all__"


class ExamTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExamType
        fields = "__all__"

    def to_internal_value(self, data):
        data = data.copy()
        code = data.get("code")
        if isinstance(code, str):
            data["code"] = code.strip().upper().replace(" ", "_")
        return super().to_internal_value(data)


StudentExamMarkSerializer = make_model_serializer(StudentExamMark)
GradeScaleSerializer = make_model_serializer(GradeScale)


class ResultSerializer(serializers.ModelSerializer):
    student_name = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Result
        fields = "__all__"

    def get_student_name(self, obj):
        return f"{obj.student.first_name} {obj.student.last_name}".strip()


PromotionSerializer = make_model_serializer(Promotion)
AuditLogSerializer = make_model_serializer(AuditLog)
ResultPublishLogSerializer = make_model_serializer(ResultPublishLog)

class HomeworkSerializer(serializers.ModelSerializer):
    class_label = serializers.CharField(source="class_name.name", read_only=True)
    classroom_label = serializers.CharField(read_only=True)
    subject_label = serializers.CharField(source="subject.name", read_only=True)
    created_by_label = serializers.SerializerMethodField(read_only=True)
    special_live_class_title = serializers.CharField(source="special_live_class.title", read_only=True)

    class Meta:
        model = Homework
        fields = (
            "id",
            "title",
            "short_description",
            "homework_type",
            "class_name",
            "class_label",
            "section",
            "classroom_label",
            "subject",
            "subject_label",
            "special_live_class",
            "special_live_class_title",
            "class_date",
            "description",
            "pdf_file",
            "created_by",
            "created_by_label",
            "due_date",
            "allow_late_submission",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_by",)

    def get_created_by_label(self, obj):
        user = getattr(obj, "created_by", None)
        if not user:
            return ""
        return (user.get_full_name() or "").strip() or user.username

    def validate_due_date(self, value):
        if value and timezone.is_naive(value):
            return timezone.make_aware(value, timezone.get_current_timezone())
        return value


class SubmissionImageSerializer(serializers.ModelSerializer):
    annotation_overlay = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = SubmissionImage
        fields = "__all__"
        validators = []
        extra_kwargs = {"page_number": {"required": False}}

    def get_annotation_overlay(self, obj):
        merged_strokes = []
        notes = []
        annotations = getattr(obj, "annotations", None)
        rows = annotations.all() if annotations is not None else []

        for ann in rows:
            data = ann.annotation_data if isinstance(ann.annotation_data, dict) else {}
            for stroke in data.get("strokes") or []:
                if not isinstance(stroke, dict):
                    continue
                points = []
                for point in stroke.get("points") or []:
                    if not isinstance(point, (list, tuple)) or len(point) < 2:
                        continue
                    try:
                        x = float(point[0])
                        y = float(point[1])
                    except (TypeError, ValueError):
                        continue
                    x = max(0.0, min(1.0, x))
                    y = max(0.0, min(1.0, y))
                    points.append([x, y])
                if points:
                    try:
                        width_value = float(stroke.get("width") or 2)
                    except (TypeError, ValueError):
                        width_value = 2.0
                    merged_strokes.append(
                        {
                            "color": str(stroke.get("color") or "#ef4444"),
                            "width": max(1.0, min(14.0, width_value)),
                            "points": points,
                        }
                    )

            text = str(data.get("text") or "").strip()
            if text:
                notes.append(
                    {
                        "text": text,
                        "created_by": getattr(ann, "created_by_id", None),
                        "created_by_label": (getattr(getattr(ann, "created_by", None), "get_full_name", lambda: "")() or "").strip()
                        or getattr(getattr(ann, "created_by", None), "username", ""),
                    }
                )

        return {"strokes": merged_strokes, "notes": notes}


class SubmissionAnnotationSerializer(serializers.ModelSerializer):
    created_by_label = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = SubmissionAnnotation
        fields = "__all__"
        read_only_fields = ("created_by",)

    def get_created_by_label(self, obj):
        user = getattr(obj, "created_by", None)
        if not user:
            return ""
        return (user.get_full_name() or "").strip() or user.username


class HomeworkSubmissionSerializer(serializers.ModelSerializer):
    student_name = serializers.SerializerMethodField(read_only=True)
    student_roll_no = serializers.IntegerField(source="student.roll_no", read_only=True)
    student_username = serializers.CharField(source="student.user.username", read_only=True)
    student_email = serializers.SerializerMethodField(read_only=True)
    student_phone = serializers.SerializerMethodField(read_only=True)
    parent_name = serializers.SerializerMethodField(read_only=True)
    parent_email = serializers.CharField(source="student.parent.email", read_only=True)
    parent_phone = serializers.CharField(source="student.parent.phone", read_only=True)
    homework_title = serializers.CharField(source="homework.title", read_only=True)
    homework_subject_label = serializers.CharField(source="homework.subject.name", read_only=True)
    homework_class_date = serializers.DateField(source="homework.class_date", read_only=True)
    homework_due_date = serializers.DateTimeField(source="homework.due_date", read_only=True)
    latest_graded_by = serializers.SerializerMethodField(read_only=True)
    latest_graded_at = serializers.SerializerMethodField(read_only=True)
    marks_display = serializers.SerializerMethodField(read_only=True)
    images = SubmissionImageSerializer(many=True, read_only=True)

    class Meta:
        model = HomeworkSubmission
        fields = (
            "id",
            "homework",
            "homework_title",
            "homework_subject_label",
            "homework_class_date",
            "homework_due_date",
            "student",
            "student_name",
            "student_roll_no",
            "student_username",
            "student_email",
            "student_phone",
            "parent_name",
            "parent_email",
            "parent_phone",
            "content_html",
            "submission_pdf",
            "submitted_at",
            "status",
            "is_late_submission",
            "teacher_marks",
            "teacher_total_marks",
            "marks_display",
            "teacher_feedback",
            "latest_graded_by",
            "latest_graded_at",
            "images",
            "created_at",
            "updated_at",
        )
        validators = []
        extra_kwargs = {
            "student": {"required": False},
            "submitted_at": {"required": False, "allow_null": True},
        }

    def get_student_name(self, obj):
        student = getattr(obj, "student", None)
        if not student:
            return ""
        return f"{student.first_name} {student.last_name}".strip()

    def get_student_email(self, obj):
        student = getattr(obj, "student", None)
        if not student:
            return ""
        return (getattr(student, "email", "") or getattr(getattr(student, "user", None), "email", "") or "").strip()

    def get_student_phone(self, obj):
        student = getattr(obj, "student", None)
        if not student:
            return ""
        return (getattr(student, "phone", "") or getattr(getattr(student, "user", None), "phone", "") or "").strip()

    def get_parent_name(self, obj):
        parent = getattr(getattr(obj, "student", None), "parent", None)
        if not parent:
            return ""
        return (parent.get_full_name() or "").strip() or parent.username

    def get_latest_graded_by(self, obj):
        latest = obj.grade_logs.order_by("-graded_at", "-id").first()
        if not latest or not latest.graded_by:
            return ""
        user = latest.graded_by
        return (user.get_full_name() or "").strip() or user.username

    def get_latest_graded_at(self, obj):
        latest = obj.grade_logs.order_by("-graded_at", "-id").first()
        return latest.graded_at if latest else None

    def get_marks_display(self, obj):
        if obj.teacher_marks is None:
            return ""
        if obj.teacher_total_marks is None:
            return f"{obj.teacher_marks}"
        return f"{obj.teacher_marks}/{obj.teacher_total_marks}"


class HomeworkGradeLogSerializer(serializers.ModelSerializer):
    graded_by_label = serializers.SerializerMethodField(read_only=True)
    marks_display = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = HomeworkGradeLog
        fields = "__all__"
        read_only_fields = ("graded_by", "graded_at")

    def get_graded_by_label(self, obj):
        user = getattr(obj, "graded_by", None)
        if not user:
            return ""
        return (user.get_full_name() or "").strip() or user.username

    def get_marks_display(self, obj):
        if obj.total_marks is None:
            return f"{obj.marks}"
        return f"{obj.marks}/{obj.total_marks}"

AnnouncementSerializer = make_model_serializer(Announcement)
NoticeSerializer = make_model_serializer(Notice)
NotificationSerializer = make_model_serializer(Notification)


class DailyActivityReportSerializer(serializers.ModelSerializer):
    student_name = serializers.SerializerMethodField(read_only=True)
    classroom_name = serializers.CharField(source="classroom.name", read_only=True)

    class Meta:
        model = DailyActivityReport
        fields = "__all__"

    def get_student_name(self, obj):
        return f"{obj.student.first_name} {obj.student.last_name}".strip()


MediaItemSerializer = make_model_serializer(MediaItem)
ProgressNoteSerializer = make_model_serializer(ProgressNote)
ClassRoutineSerializer = make_model_serializer(ClassRoutine)
AcademicClassRoutineOverrideSerializer = make_model_serializer(AcademicClassRoutineOverride)
HolidaySerializer = make_model_serializer(Holiday)
WeeklyHolidaySerializer = make_model_serializer(WeeklyHoliday)
GoogleOAuthCredentialSerializer = make_model_serializer(GoogleOAuthCredential)
GoogleOAuthStateSerializer = make_model_serializer(GoogleOAuthState)
EmployeeSerializer = make_model_serializer(Employee)
StaffAttendanceRecordSerializer = make_model_serializer(StaffAttendanceRecord)
LeaveRequestSerializer = make_model_serializer(LeaveRequest)
PayrollSalarySerializer = make_model_serializer(PayrollSalary)
PayslipSerializer = make_model_serializer(Payslip)
FinanceTransactionSerializer = make_model_serializer(FinanceTransaction)


class FeeHeadSerializer(serializers.ModelSerializer):
    classroom_name = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = FeeHead
        fields = "__all__"

    def get_classroom_name(self, obj):
        return obj.classroom.name if obj.classroom_id else "All Classes"


class FeeInvoiceSerializer(serializers.ModelSerializer):
    student_name = serializers.SerializerMethodField(read_only=True)
    classroom_name = serializers.SerializerMethodField(read_only=True)
    fee_head_name = serializers.CharField(source="fee_head.name", read_only=True, allow_null=True)
    due_amount = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = FeeInvoice
        fields = "__all__"
        read_only_fields = ("id", "paid_amount", "created_at")

    def get_student_name(self, obj):
        return f"{obj.student.first_name} {obj.student.last_name}".strip()

    def get_classroom_name(self, obj):
        if obj.student.school_class_id:
            return obj.student.school_class.name
        return ""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        amount = attrs.get("amount", getattr(self.instance, "amount", None))
        discount = attrs.get("discount", getattr(self.instance, "discount", 0))
        if amount is not None and discount > amount:
            raise serializers.ValidationError({"discount": "Discount cannot exceed the invoice amount."})
        discount_reason = attrs.get("discount_reason", getattr(self.instance, "discount_reason", ""))
        if discount > 0 and not (discount_reason or "").strip():
            raise serializers.ValidationError(
                {"discount_reason": "A reason is required when applying a discount."}
            )
        return attrs


class FeeInvoiceDiscountSerializer(serializers.Serializer):
    discount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0)
    discount_reason = serializers.CharField(required=False, allow_blank=True, default="")
    discount_approved_by = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs):
        invoice = self.context["invoice"]
        if attrs["discount"] > invoice.amount:
            raise serializers.ValidationError({"discount": "Discount cannot exceed the invoice amount."})
        attrs["discount_reason"] = attrs["discount_reason"].strip()
        if attrs["discount"] > 0 and not attrs["discount_reason"]:
            raise serializers.ValidationError(
                {"discount_reason": "A reason is required when applying a discount."}
            )
        attrs["discount_approved_by"] = attrs["discount_approved_by"].strip()
        return attrs


class FeePaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeePayment
        fields = "__all__"
        read_only_fields = ("id", "received_by", "created_at")

    def validate_invoice(self, invoice):
        if invoice.status == FeeInvoice.STATUS_CANCELLED:
            raise serializers.ValidationError("Cannot record a payment against a cancelled invoice.")
        return invoice


class FeePaymentBulkCollectItemSerializer(serializers.Serializer):
    invoice_id = serializers.PrimaryKeyRelatedField(queryset=FeeInvoice.objects.all())
    pay_amount = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0.01)
    discount = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        required=False,
    )
    discount_reason = serializers.CharField(max_length=255, required=False, allow_blank=True)
    discount_approved_by = serializers.CharField(max_length=150, required=False, allow_blank=True)


class FeePaymentBulkCollectSerializer(serializers.Serializer):
    student = serializers.PrimaryKeyRelatedField(queryset=Student.objects.all())
    payment_method = serializers.ChoiceField(choices=FeePayment.PAYMENT_METHOD_CHOICES)
    payment_date = serializers.DateField()
    reference_no = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    note = serializers.CharField(required=False, allow_blank=True, default="")
    items = serializers.ListField(
        child=FeePaymentBulkCollectItemSerializer(),
        allow_empty=False,
    )

    def validate_items(self, items):
        invoice_ids = [item["invoice_id"].id for item in items]
        if len(invoice_ids) != len(set(invoice_ids)):
            raise serializers.ValidationError("An invoice may only appear once in a collection.")
        return items


class FeeInvoiceBulkGenerateSerializer(serializers.Serializer):
    classroom = serializers.PrimaryKeyRelatedField(
        queryset=SchoolClass.objects.all(),
        required=False,
        allow_null=True,
    )
    fee_head = serializers.PrimaryKeyRelatedField(queryset=FeeHead.objects.all(), required=False)
    fee_heads = serializers.ListField(
        child=serializers.PrimaryKeyRelatedField(queryset=FeeHead.objects.all()),
        required=False,
        allow_empty=False,
    )
    title = serializers.CharField(max_length=200, required=False, allow_blank=True)
    due_date = serializers.DateField()
    amount = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        required=False,
    )
    academic_session = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        fee_head = attrs.get("fee_head")
        fee_heads = attrs.get("fee_heads")
        if (fee_head is None) == (fee_heads is None):
            raise serializers.ValidationError(
                {"fee_heads": "Provide either fee_head or fee_heads, but not both."}
            )

        classroom = attrs.get("classroom")
        if fee_head is not None:
            if classroom is None:
                raise serializers.ValidationError({"classroom": "This field is required for a single fee head."})
            if not attrs.get("title", "").strip():
                raise serializers.ValidationError({"title": "This field is required for a single fee head."})
            if "amount" not in attrs:
                raise serializers.ValidationError({"amount": "This field is required for a single fee head."})
            if fee_head.classroom_id and fee_head.classroom_id != classroom.id:
                raise serializers.ValidationError(
                    {"fee_head": "This fee head is assigned to a different classroom."}
                )
        else:
            head_ids = [head.id for head in fee_heads]
            if len(head_ids) != len(set(head_ids)):
                raise serializers.ValidationError({"fee_heads": "Fee heads must not contain duplicates."})
            if classroom is not None:
                mismatched_heads = [
                    head.name
                    for head in fee_heads
                    if head.classroom_id and head.classroom_id != classroom.id
                ]
                if mismatched_heads:
                    raise serializers.ValidationError(
                        {"fee_heads": "A selected fee head is assigned to a different classroom."}
                    )
        return attrs
