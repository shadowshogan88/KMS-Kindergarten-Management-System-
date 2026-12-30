from __future__ import annotations

import datetime
import os
import uuid
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Max, Q
from django.utils import timezone
from django.utils.crypto import get_random_string


def user_profile_picture_upload_to(instance, filename: str) -> str:
    ext = os.path.splitext(filename or "")[1].lower() or ".jpg"
    return f"users/profile_pictures/{instance.pk or 'new'}/{uuid.uuid4().hex}{ext}"


def homework_pdf_upload_to(instance: "Homework", filename: str) -> str:
    base, ext = os.path.splitext(filename or "")
    ext = (ext or ".pdf").lower()
    return f"homework/{instance.class_name_id}/{timezone.now().strftime('%Y/%m')}/{base[:80]}{ext}"


def submission_image_upload_to(instance: "SubmissionImage", filename: str) -> str:
    base, ext = os.path.splitext(filename or "")
    ext = (ext or ".jpg").lower()
    return (
        f"homework_submissions/{instance.submission.homework_id}/{instance.submission.student_id}/"
        f"{timezone.now().strftime('%Y/%m')}/{base[:80]}{ext}"
    )


def submission_pdf_upload_to(instance: "HomeworkSubmission", filename: str) -> str:
    base, ext = os.path.splitext(filename or "")
    ext = (ext or ".pdf").lower()
    return (
        f"homework_submissions/{instance.homework_id}/{instance.student_id}/"
        f"{timezone.now().strftime('%Y/%m')}/{base[:80]}{ext}"
    )


def syllabus_pdf_upload_to(instance: "Syllabus", filename: str) -> str:
    return f"syllabus/{instance.school_class_id}/{instance.subject_id}/{filename}"


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class User(AbstractUser):
    ROLE_ADMIN = "ADMIN"
    ROLE_USER = "USER"
    ROLE_TEACHER = "TEACHER"
    ROLE_STUDENT = "STUDENT"
    ROLE_PARENT = "PARENT"

    ROLE_CHOICES = [
        (ROLE_ADMIN, "Admin"),
        (ROLE_USER, "User"),
        (ROLE_TEACHER, "Teacher"),
        (ROLE_STUDENT, "Student"),
        (ROLE_PARENT, "Parent"),
    ]

    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_PARENT)
    phone = models.CharField(max_length=30, blank=True, default="")
    profile_picture = models.ImageField(upload_to=user_profile_picture_upload_to, blank=True, null=True)
    must_change_password = models.BooleanField(default=False)
    portal_role = models.ForeignKey(
        "PortalRole",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="users",
    )

    def __str__(self) -> str:
        return f"{self.username} ({self.role})"


class PortalRole(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class PortalRolePermission(TimeStampedModel):
    role = models.ForeignKey(PortalRole, on_delete=models.CASCADE, related_name="permissions")
    path = models.CharField(max_length=200)
    can_view = models.BooleanField(default=False)
    can_create = models.BooleanField(default=False)
    can_edit = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)

    class Meta:
        ordering = ["path"]
        constraints = [
            models.UniqueConstraint(fields=["role", "path"], name="uniq_portal_role_path"),
        ]

    def __str__(self) -> str:
        return f"{self.role}: {self.path}"


class Department(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    head = models.CharField(max_length=120, blank=True, default="")
    phone = models.CharField(max_length=50, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    employees = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class SchoolClass(TimeStampedModel):
    SECTION_CHOICES = ("A", "B", "C", "D", "E")

    name = models.CharField(max_length=120, unique=True)
    sections = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Classes"

    def clean(self):
        super().clean()
        if self.sections is None:
            self.sections = []
        if not isinstance(self.sections, list):
            raise ValidationError({"sections": "Sections must be a list."})
        normalized = []
        for section in self.sections:
            if not isinstance(section, str):
                continue
            section = section.strip().upper()
            if section in self.SECTION_CHOICES and section not in normalized:
                normalized.append(section)
        self.sections = normalized

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Section(TimeStampedModel):
    name = models.CharField(max_length=50, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class SubjectTeacher(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="subject_teacher_profile",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(max_length=30, blank=True, default="")
    teacher_code = models.CharField(max_length=4, unique=True, blank=True, default="")

    class Meta:
        ordering = ["teacher_code", "name"]

    def clean(self):
        super().clean()
        if self.user_id and getattr(self.user, "role", None) != User.ROLE_TEACHER:
            raise ValidationError({"user": "Selected user must have role TEACHER."})
        self.teacher_code = (self.teacher_code or "").strip().upper()
        if self.teacher_code and len(self.teacher_code) != 4:
            raise ValidationError({"teacher_code": "Teacher code must be exactly 4 characters."})

    def _generate_unique_code(self) -> str:
        for _ in range(50):
            code = get_random_string(4, allowed_chars="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
            if not SubjectTeacher.objects.filter(teacher_code=code).exists():
                return code
        raise ValidationError({"teacher_code": "Unable to generate a unique teacher code. Try again."})

    def save(self, *args, **kwargs):
        self.clean()
        if self.user_id:
            full_name = (self.user.get_full_name() or "").strip()
            self.name = full_name or self.user.username or self.name
            self.phone = self.user.phone or self.phone
            self.email = (self.user.email or self.email).strip()
        if not self.teacher_code:
            self.teacher_code = self._generate_unique_code()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.teacher_code} - {self.name}"


class Subject(TimeStampedModel):
    TYPE_THEORY = "THEORY"
    TYPE_PRACTICAL = "PRACTICAL"
    TYPE_CHOICES = [
        (TYPE_THEORY, "Theory"),
        (TYPE_PRACTICAL, "Practical"),
    ]

    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30, unique=True)
    subject_teacher = models.ForeignKey(
        SubjectTeacher,
        on_delete=models.PROTECT,
        related_name="subjects",
        null=True,
        blank=True,
    )
    school_class = models.ForeignKey(
        SchoolClass,
        on_delete=models.PROTECT,
        related_name="subjects",
        null=True,
        blank=True,
    )
    section = models.CharField(max_length=1, blank=True, default="")
    full_marks = models.PositiveIntegerField(default=100)
    pass_marks = models.PositiveIntegerField(default=40)
    subject_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default=TYPE_THEORY)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["school_class", "section", "name"],
                name="uniq_subject_name_per_class_section",
            )
        ]

    def clean(self):
        super().clean()
        if self.pass_marks > self.full_marks:
            raise ValidationError({"pass_marks": "Pass marks cannot exceed full marks."})
        if not self.school_class_id:
            self.section = (self.section or "").strip().upper()
            return

        section = (self.section or "").strip().upper()
        class_sections = self.school_class.sections or []
        if class_sections:
            if not section:
                raise ValidationError({"section": "Section is required for this class."})
            if section not in class_sections:
                raise ValidationError({"section": f"Section must be one of: {', '.join(class_sections)}."})
        elif section:
            raise ValidationError({"section": "This class has no sections; leave section empty."})
        self.section = section

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    @property
    def classroom_key(self) -> str:
        if not self.school_class_id:
            return ""
        return f"{self.school_class_id}:{self.section or ''}"

    @property
    def classroom_label(self) -> str:
        if not self.school_class_id:
            return ""
        return f"{self.school_class.name} ({self.section})" if self.section else self.school_class.name

    @property
    def subject_teacher_label(self) -> str:
        if not self.subject_teacher_id:
            return ""
        return f"{self.subject_teacher.teacher_code} - {self.subject_teacher.name}"

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Room(TimeStampedModel):
    room_no = models.CharField(max_length=30, unique=True)
    capacity = models.PositiveIntegerField()

    class Meta:
        ordering = ["room_no"]

    def __str__(self) -> str:
        return f"Room {self.room_no} ({self.capacity})"


class Designation(TimeStampedModel):
    title = models.CharField(max_length=120, unique=True)

    class Meta:
        ordering = ["title"]

    def __str__(self) -> str:
        return self.title


class ClassTeacher(TimeStampedModel):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="class_teachers")
    section = models.CharField(max_length=1, blank=True, default="")
    teacher = models.ForeignKey(SubjectTeacher, on_delete=models.PROTECT, related_name="class_assignments")

    class Meta:
        ordering = ["school_class_id", "section", "id"]
        constraints = [
            models.UniqueConstraint(fields=["school_class", "section"], name="uniq_class_teacher_class_section"),
        ]

    def clean(self):
        super().clean()
        section = (self.section or "").strip().upper()
        class_sections = list(self.school_class.sections or []) if self.school_class_id else []
        if class_sections:
            if not section:
                raise ValidationError({"section": "Section is required for this class."})
            if section not in class_sections:
                raise ValidationError({"section": f"Section must be one of: {', '.join(class_sections)}."})
        elif section:
            raise ValidationError({"section": "This class has no sections; leave section empty."})
        self.section = section

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    @property
    def classroom_key(self) -> str:
        if not self.school_class_id:
            return ""
        return f"{self.school_class_id}:{self.section or ''}"

    @property
    def classroom_label(self) -> str:
        if not self.school_class_id:
            return ""
        return f"{self.school_class.name} ({self.section})" if self.section else self.school_class.name

    @property
    def teacher_label(self) -> str:
        if not self.teacher_id:
            return ""
        return f"{self.teacher.teacher_code} - {self.teacher.name}"

    def __str__(self) -> str:
        return f"{self.classroom_label} -> {self.teacher_label}"


class ParentProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="parent_profile")
    address = models.TextField(blank=True, default="")
    emergency_contact_name = models.CharField(max_length=120, blank=True, default="")
    emergency_contact_phone = models.CharField(max_length=30, blank=True, default="")

    def __str__(self) -> str:
        return f"ParentProfile({self.user_id})"


class Student(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="student_profile",
        null=True,
        blank=True,
    )
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(max_length=30, blank=True, default="")
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="students", null=True, blank=True)
    section = models.CharField(max_length=1, blank=True, default="")
    roll_no = models.PositiveIntegerField(null=True, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    photo = models.ImageField(upload_to="students/photos/", blank=True, null=True)
    parent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="children",
        null=True,
        blank=True,
    )
    medical_info = models.TextField(blank=True, default="")
    pickup_authorized_people = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["first_name", "last_name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["school_class", "section", "roll_no"],
                condition=Q(roll_no__isnull=False),
                name="uniq_student_roll_per_class_section",
            ),
            models.CheckConstraint(
                condition=Q(roll_no__isnull=True) | Q(roll_no__gte=1),
                name="student_roll_positive_or_null",
            ),
        ]

    @classmethod
    def get_next_roll_no(cls, school_class_id, section):
        if not school_class_id:
            return None
        with transaction.atomic():
            max_roll = (
                cls.objects.select_for_update()
                .filter(school_class_id=school_class_id, section=(section or "").strip().upper(), roll_no__isnull=False)
                .aggregate(max_roll=Max("roll_no"))
                .get("max_roll")
            ) or 0
            return int(max_roll) + 1

    def clean(self):
        super().clean()
        section = (self.section or "").strip().upper()
        if self.school_class_id:
            class_sections = self.school_class.sections or []
            if class_sections:
                if not section:
                    raise ValidationError({"section": "Section is required for this class."})
                if section not in class_sections:
                    raise ValidationError({"section": f"Section must be one of: {', '.join(class_sections)}."})
            elif section:
                raise ValidationError({"section": "This class has no sections; leave section empty."})
        self.section = section
        if self.roll_no is not None and not self.school_class_id:
            raise ValidationError({"roll_no": "Roll number requires a class."})
        if self.roll_no is not None and self.roll_no < 1:
            raise ValidationError({"roll_no": "Roll number must be 1 or greater."})
        if self.school_class_id and self.roll_no is not None:
            duplicate = (
                Student.objects.filter(
                    school_class_id=self.school_class_id,
                    section=self.section or "",
                    roll_no=self.roll_no,
                )
                .exclude(pk=self.pk)
                .exists()
            )
            if duplicate:
                raise ValidationError({"roll_no": "This roll number is already used in the selected class/section."})
        if self.user_id:
            if getattr(self.user, "role", None) != User.ROLE_STUDENT:
                raise ValidationError({"user": "Selected user must have role STUDENT."})
            self.email = (self.user.email or self.email).strip()
            self.phone = self.user.phone or self.phone

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if (
            self.pk
            and self.school_class_id
            and update_fields
            and ("school_class" in update_fields or "section" in update_fields)
            and "roll_no" not in update_fields
        ):
            self.roll_no = None
            kwargs["update_fields"] = set(update_fields) | {"roll_no"}
        if self.school_class_id and self.roll_no is None:
            self.roll_no = self.get_next_roll_no(self.school_class_id, self.section)
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = set(kwargs["update_fields"]) | {"roll_no"}
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        full = f"{self.first_name} {self.last_name}".strip()
        return full or f"Student({self.id})"


class Classroom(models.Model):
    name = models.CharField(max_length=120)
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="classrooms")
    year = models.IntegerField(default=datetime.date.today().year)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.name} ({self.year})"


class Enrollment(models.Model):
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name="enrollments")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="enrollments")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["classroom", "student"], name="uniq_classroom_student")]


class LiveClass(models.Model):
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name="live_classes")
    title = models.CharField(max_length=200)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    meet_link = models.URLField(blank=True, default="")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_live_classes")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.classroom_id}: {self.title}"


class SpecialLiveClass(TimeStampedModel):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="special_live_classes")
    section = models.CharField(max_length=1, blank=True, default="")
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    meet_link = models.URLField(blank=True, default="")
    meet_event_id = models.CharField(max_length=200, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_special_live_classes",
    )

    class Meta:
        ordering = ["-date", "start_time", "-created_at"]

    def clean(self):
        super().clean()
        self.section = (self.section or "").strip().upper()
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError({"end_time": "End time must be after start time."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.school_class_id} {self.section} {self.date}: {self.title}".strip()


class AttendanceRecord(models.Model):
    STATUS_PRESENT = "PRESENT"
    STATUS_ABSENT = "ABSENT"
    STATUS_LATE = "LATE"
    STATUS_CHOICES = [
        (STATUS_PRESENT, "Present"),
        (STATUS_ABSENT, "Absent"),
        (STATUS_LATE, "Late"),
    ]

    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name="attendance_records")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendance_records")
    date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PRESENT)
    note = models.CharField(max_length=300, blank=True, default="")
    marked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["classroom", "student", "date"], name="uniq_attendance_per_day")]
        ordering = ["-date", "student_id"]

    def __str__(self) -> str:
        return f"{self.date} {self.student_id} {self.status}"


class AcademicAttendanceRecord(models.Model):
    STATUS_PRESENT = AttendanceRecord.STATUS_PRESENT
    STATUS_ABSENT = AttendanceRecord.STATUS_ABSENT
    STATUS_LATE = AttendanceRecord.STATUS_LATE
    STATUS_CHOICES = AttendanceRecord.STATUS_CHOICES

    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="academic_attendance_records")
    section = models.CharField(max_length=1, blank=True, default="")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="academic_attendance_records")
    date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PRESENT)
    note = models.CharField(max_length=300, blank=True, default="")
    marked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["school_class", "section", "student", "date"],
                name="uniq_academic_attendance_per_day",
            )
        ]
        ordering = ["-date", "student_id"]
        indexes = [
            models.Index(fields=["school_class", "section", "date"]),
            models.Index(fields=["student", "date"]),
        ]

    def clean(self):
        super().clean()
        section = (self.section or "").strip().upper()
        class_sections = self.school_class.sections or []
        if class_sections:
            if not section:
                raise ValidationError({"section": "Section is required for this class."})
            if section not in class_sections:
                raise ValidationError({"section": f"Section must be one of: {', '.join(class_sections)}."})
        elif section:
            raise ValidationError({"section": "This class has no sections; leave section empty."})
        self.section = section
        if getattr(self.student, "school_class_id", None) and self.student.school_class_id != self.school_class_id:
            raise ValidationError({"student": "Student is not in the selected class."})
        if (getattr(self.student, "section", "") or "").strip().upper() != (self.section or ""):
            if class_sections or (self.section or "").strip():
                raise ValidationError({"student": "Student is not in the selected section."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.date} {self.school_class_id}:{self.section} {self.student_id} {self.status}"


class ExamType(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=40, unique=True)
    is_active = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        self.code = (self.code or "").strip().upper().replace(" ", "_")

    def save(self, *args, **kwargs):
        original_code = self.code
        self.clean()
        if self.code != original_code and kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = set(kwargs["update_fields"]) | {"code"}
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class GradeScale(TimeStampedModel):
    exam = models.ForeignKey(
        "Exam",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="grade_scales",
    )
    exam_type = models.CharField(max_length=40, blank=True, default="")
    grade = models.CharField(max_length=5)
    min_percent = models.DecimalField(max_digits=5, decimal_places=2)
    max_percent = models.DecimalField(max_digits=5, decimal_places=2)
    gpa = models.DecimalField(max_digits=3, decimal_places=2)
    is_pass = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-min_percent", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["exam", "exam_type", "grade"],
                name="uniq_grade_scale_scope_grade",
            ),
            models.UniqueConstraint(
                fields=["exam_type", "grade"],
                condition=Q(exam__isnull=True),
                name="uniq_gscale_null_exam",
            ),
        ]


class Exam(TimeStampedModel):
    TYPE_CLASS_TEST = "CLASS_TEST"
    TYPE_MIDTERM = "MIDTERM"
    TYPE_FINAL = "FINAL"
    TYPE_MODEL_TEST = "MODEL_TEST"
    TYPE_CHOICES = [
        (TYPE_CLASS_TEST, "Class Test"),
        (TYPE_MIDTERM, "Midterm"),
        (TYPE_FINAL, "Final"),
        (TYPE_MODEL_TEST, "Model Test"),
    ]

    STATUS_DRAFT = "DRAFT"
    STATUS_OPEN = "OPEN"
    STATUS_FINALIZED = "FINALIZED"
    STATUS_PUBLISHED = "PUBLISHED"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_OPEN, "Open"),
        (STATUS_FINALIZED, "Finalized"),
        (STATUS_PUBLISHED, "Published"),
    ]

    exam_name = models.CharField(max_length=200)
    class_name = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="exams")
    section = models.CharField(max_length=1, blank=True, default="")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="exams", null=True, blank=True)
    exam_type = models.CharField(max_length=40, default=TYPE_FINAL)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)

    class Meta:
        ordering = ["-start_date", "-id"]
        indexes = [
            models.Index(fields=["class_name", "section", "start_date"]),
            models.Index(fields=["status", "start_date"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["exam_name", "class_name", "section", "subject"],
                name="uniq_exam_name_per_class_section_subject",
            ),
        ]

    def clean(self):
        super().clean()
        self.section = (self.section or "").strip().upper()
        class_sections = list(self.class_name.sections or []) if self.class_name_id else []
        if class_sections:
            if not self.section:
                raise ValidationError({"section": "Section is required for this class."})
            if self.section not in class_sections:
                raise ValidationError({"section": f"Section must be one of: {', '.join(class_sections)}."})
        elif self.section:
            raise ValidationError({"section": "This class has no sections; leave section empty."})
        if self.subject_id:
            if not self.class_name_id:
                raise ValidationError({"subject": "Select class before selecting subject."})
            if self.subject.school_class_id != self.class_name_id:
                raise ValidationError({"subject": "Selected subject is not in the selected class."})
            subject_section = (self.subject.section or "").strip().upper()
            if class_sections and subject_section != (self.section or ""):
                raise ValidationError({"subject": "Selected subject is not in the selected section."})
            if not class_sections and subject_section:
                raise ValidationError({"subject": "Selected subject section must be empty for this class."})
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "End date must be on/after start date."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    @property
    def classroom_label(self) -> str:
        if not self.class_name_id:
            return ""
        return f"{self.class_name.name} ({self.section})" if self.section else self.class_name.name

    def __str__(self) -> str:
        return f"{self.exam_name} - {self.classroom_label}".strip()


class StudentExamMark(TimeStampedModel):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="exam_marks")
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="marks")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="exam_marks")
    marks_obtained = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    grade = models.CharField(max_length=5, blank=True, default="")
    remarks = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["exam_id", "student_id", "subject_id"]
        constraints = [models.UniqueConstraint(fields=["student", "exam", "subject"], name="uniq_student_exam_subject")]
        indexes = [models.Index(fields=["exam", "student"]), models.Index(fields=["exam", "subject"])]

    def clean(self):
        super().clean()
        if self.exam_id and self.student_id:
            if getattr(self.student, "school_class_id", None) and self.student.school_class_id != self.exam.class_name_id:
                raise ValidationError({"student": "Student is not in the selected class."})
            if (self.student.section or "").strip().upper() != (self.exam.section or ""):
                if self.exam.class_name and (self.exam.class_name.sections or []):
                    raise ValidationError({"student": "Student is not in the selected section."})
        if self.subject_id and self.exam_id:
            if getattr(self.subject, "school_class_id", None) and self.subject.school_class_id != self.exam.class_name_id:
                raise ValidationError({"subject": "Subject is not for the selected class."})
            if (self.subject.section or "").strip().upper() != (self.exam.section or ""):
                if self.exam.class_name and (self.exam.class_name.sections or []):
                    raise ValidationError({"subject": "Subject is not for the selected section."})
        if self.marks_obtained is not None:
            if self.marks_obtained < 0:
                raise ValidationError({"marks_obtained": "Marks cannot be negative."})
            full_marks = getattr(self.subject, "full_marks", None)
            if full_marks is not None and self.marks_obtained > Decimal(str(full_marks)):
                raise ValidationError({"marks_obtained": "Marks cannot exceed full marks."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.exam_id} {self.student_id} {self.subject_id}: {self.marks_obtained}"


class Result(TimeStampedModel):
    STATUS_DRAFT = "DRAFT"
    STATUS_GENERATED = "GENERATED"
    STATUS_PUBLISHED = "PUBLISHED"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_GENERATED, "Generated"),
        (STATUS_PUBLISHED, "Published"),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="results")
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="results")
    total_marks = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    average_marks = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    gpa = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0.00"))
    final_grade = models.CharField(max_length=5, blank=True, default="")
    rank = models.PositiveIntegerField(null=True, blank=True)
    is_passed = models.BooleanField(default=False)
    published_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    details = models.JSONField(default=dict, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["exam_id", "rank", "-total_marks", "student_id"]
        constraints = [models.UniqueConstraint(fields=["student", "exam"], name="uniq_result_student_exam")]
        indexes = [models.Index(fields=["exam", "published_status"]), models.Index(fields=["exam", "rank"])]

    def __str__(self) -> str:
        return f"Result({self.exam_id}, {self.student_id})"


class Promotion(TimeStampedModel):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="promotions")
    from_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="promotions_from")
    to_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="promotions_to")
    from_section = models.CharField(max_length=1, blank=True, default="")
    to_section = models.CharField(max_length=1, blank=True, default="")
    promoted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="promotions_made")
    promoted_at = models.DateTimeField(auto_now_add=True)
    academic_year = models.CharField(max_length=20)
    exam = models.ForeignKey(Exam, on_delete=models.PROTECT, related_name="promotions", null=True, blank=True)

    class Meta:
        ordering = ["-promoted_at", "-id"]
        indexes = [
            models.Index(fields=["academic_year", "from_class", "to_class"]),
            models.Index(fields=["student", "academic_year"]),
        ]

    def clean(self):
        super().clean()
        self.from_section = (self.from_section or "").strip().upper()
        self.to_section = (self.to_section or "").strip().upper()
        if not (self.academic_year or "").strip():
            raise ValidationError({"academic_year": "Academic year is required."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.student_id}: {self.from_class_id}->{self.to_class_id} ({self.academic_year})"


class ResultPublishLog(models.Model):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="publish_logs")
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="result_publish_logs")
    published_at = models.DateTimeField(auto_now_add=True)
    note = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-published_at", "-id"]
        indexes = [models.Index(fields=["exam", "published_at"])]

    def __str__(self) -> str:
        return f"Publish({self.exam_id} @ {self.published_at})"


class AuditLog(models.Model):
    ACTION_CREATE = "CREATE"
    ACTION_UPDATE = "UPDATE"
    ACTION_DELETE = "DELETE"
    ACTION_MARKS_BULK_UPLOAD = "MARKS_BULK_UPLOAD"
    ACTION_RESULT_GENERATE = "RESULT_GENERATE"
    ACTION_RESULT_PUBLISH = "RESULT_PUBLISH"
    ACTION_PROMOTION_BULK = "PROMOTION_BULK"
    ACTION_CHOICES = [
        (ACTION_CREATE, "Create"),
        (ACTION_UPDATE, "Update"),
        (ACTION_DELETE, "Delete"),
        (ACTION_MARKS_BULK_UPLOAD, "Marks Bulk Upload"),
        (ACTION_RESULT_GENERATE, "Result Generate"),
        (ACTION_RESULT_PUBLISH, "Result Publish"),
        (ACTION_PROMOTION_BULK, "Promotion Bulk"),
    ]

    action_type = models.CharField(max_length=40, choices=ACTION_CHOICES)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs")
    timestamp = models.DateTimeField(auto_now_add=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-timestamp", "-id"]
        indexes = [models.Index(fields=["action_type", "timestamp"])]

    def __str__(self) -> str:
        return f"{self.action_type} @ {self.timestamp}"


class Homework(TimeStampedModel):
    TYPE_HOMEWORK = "HOMEWORK"
    TYPE_ASSIGNMENT = "ASSIGNMENT"
    TYPE_CHOICES = [(TYPE_HOMEWORK, "Homework"), (TYPE_ASSIGNMENT, "Assignment")]

    STATUS_DRAFT = "DRAFT"
    STATUS_PUBLISHED = "PUBLISHED"
    STATUS_ARCHIVED = "ARCHIVED"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_PUBLISHED, "Published"),
        (STATUS_ARCHIVED, "Archived"),
    ]

    title = models.CharField(max_length=200)
    short_description = models.CharField(max_length=255, blank=True, default="")
    homework_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_HOMEWORK)
    class_name = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="homeworks")
    section = models.CharField(max_length=1, blank=True, default="")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="homeworks")
    special_live_class = models.ForeignKey(
        SpecialLiveClass,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="homeworks",
    )
    class_date = models.DateField(null=True, blank=True, db_index=True)
    description = models.TextField(blank=True, default="")
    pdf_file = models.FileField(upload_to=homework_pdf_upload_to, blank=True, null=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="homeworks_created")
    due_date = models.DateTimeField()
    allow_late_submission = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["class_name", "section", "due_date"]),
            models.Index(fields=["class_name", "section", "class_date"]),
            models.Index(fields=["homework_type", "status", "due_date"]),
        ]

    def clean(self):
        super().clean()
        self.section = (self.section or "").strip().upper()
        class_sections = list(self.class_name.sections or []) if self.class_name_id else []
        if class_sections:
            if not self.section:
                raise ValidationError({"section": "Section is required for this class."})
            if self.section not in class_sections:
                raise ValidationError({"section": f"Section must be one of: {', '.join(class_sections)}."})
        elif self.section:
            raise ValidationError({"section": "This class has no sections; leave section empty."})
        if self.subject_id and self.class_name_id:
            if self.subject.school_class_id != self.class_name_id:
                raise ValidationError({"subject": "Subject must belong to the selected class."})
            subject_section = (self.subject.section or "").strip().upper()
            if class_sections and subject_section != self.section:
                raise ValidationError({"subject": "Subject must match selected section."})
            if not class_sections and subject_section:
                raise ValidationError({"subject": "Subject section must be empty for a class without sections."})
        if self.due_date and timezone.is_naive(self.due_date):
            self.due_date = timezone.make_aware(self.due_date, timezone.get_current_timezone())
        if self.special_live_class_id:
            slc = self.special_live_class
            if slc and self.class_name_id and slc.school_class_id != self.class_name_id:
                raise ValidationError({"special_live_class": "Live class must match the selected class."})
            slc_section = (getattr(slc, "section", "") or "").strip().upper() if slc else ""
            if slc_section and self.section and slc_section != self.section:
                raise ValidationError({"special_live_class": "Live class must match the selected section."})
            if slc_section and not self.section:
                self.section = slc_section
            if slc:
                self.class_date = slc.date
        if not self.class_date and self.due_date:
            self.class_date = timezone.localtime(self.due_date, timezone.get_current_timezone()).date()

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    @property
    def classroom_label(self) -> str:
        if not self.class_name_id:
            return ""
        return f"{self.class_name.name} ({self.section})" if self.section else self.class_name.name

    def __str__(self) -> str:
        return f"{self.title} ({self.classroom_label})"


class HomeworkSubmission(TimeStampedModel):
    STATUS_DRAFT = "DRAFT"
    STATUS_SUBMITTED = "SUBMITTED"
    STATUS_GRADED = "GRADED"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_SUBMITTED, "Submitted"),
        (STATUS_GRADED, "Graded"),
    ]

    homework = models.ForeignKey(Homework, on_delete=models.CASCADE, related_name="submissions")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="homework_submissions")
    submitted_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    is_late_submission = models.BooleanField(default=False)
    content_html = models.TextField(blank=True, default="")
    submission_pdf = models.FileField(upload_to=submission_pdf_upload_to, blank=True, null=True)
    teacher_marks = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    teacher_total_marks = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    teacher_feedback = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["homework", "student"], name="uniq_homework_student_submission"),
        ]
        indexes = [models.Index(fields=["homework", "status"]), models.Index(fields=["student", "status"])]

    def clean(self):
        super().clean()
        if self.submitted_at and timezone.is_naive(self.submitted_at):
            self.submitted_at = timezone.make_aware(self.submitted_at, timezone.get_current_timezone())
        if self.homework_id and self.student_id:
            if getattr(self.student, "school_class_id", None) and self.student.school_class_id != self.homework.class_name_id:
                raise ValidationError({"student": "Student is not in the homework class."})
            if (self.student.section or "").strip().upper() != (self.homework.section or ""):
                if self.homework.class_name and (self.homework.class_name.sections or []):
                    raise ValidationError({"student": "Student is not in the homework section."})
        if self.status == self.STATUS_SUBMITTED:
            if not self.submitted_at:
                self.submitted_at = timezone.now()
            if self.homework and self.submitted_at and self.submitted_at > self.homework.due_date:
                self.is_late_submission = True
                if not self.homework.allow_late_submission:
                    raise ValidationError({"submitted_at": "Deadline passed. Late submission is not allowed."})
            else:
                self.is_late_submission = False
        if self.teacher_marks is not None and self.teacher_marks < Decimal("0"):
            raise ValidationError({"teacher_marks": "Marks cannot be negative."})
        if self.teacher_total_marks is not None and self.teacher_total_marks <= Decimal("0"):
            raise ValidationError({"teacher_total_marks": "Total marks must be greater than zero."})
        if (
            self.teacher_marks is not None
            and self.teacher_total_marks is not None
            and self.teacher_marks > self.teacher_total_marks
        ):
            raise ValidationError({"teacher_marks": "Obtained marks cannot exceed total marks."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Submission({self.homework_id}, {self.student_id})"


class SubmissionImage(TimeStampedModel):
    submission = models.ForeignKey(HomeworkSubmission, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to=submission_image_upload_to)
    page_number = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["page_number", "id"]
        indexes = [models.Index(fields=["submission", "page_number"])]
        constraints = [models.UniqueConstraint(fields=["submission", "page_number"], name="uniq_submission_page_number")]

    def clean(self):
        super().clean()
        if self.page_number < 1:
            raise ValidationError({"page_number": "Page number must be >= 1."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Page {self.page_number} (submission={self.submission_id})"


class SubmissionAnnotation(TimeStampedModel):
    submission_image = models.ForeignKey(SubmissionImage, on_delete=models.CASCADE, related_name="annotations")
    annotation_data = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="submission_annotations_created")

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["submission_image", "created_at"])]

    def __str__(self) -> str:
        return f"Annotation({self.submission_image_id})"


class HomeworkGradeLog(models.Model):
    submission = models.ForeignKey(HomeworkSubmission, on_delete=models.CASCADE, related_name="grade_logs")
    marks = models.DecimalField(max_digits=6, decimal_places=2)
    total_marks = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    graded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="homework_grade_logs")
    graded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-graded_at", "-id"]
        indexes = [models.Index(fields=["submission", "graded_at"])]

    def __str__(self) -> str:
        return f"GradeLog({self.submission_id}, {self.marks})"


class Announcement(models.Model):
    AUDIENCE_ALL = "ALL"
    AUDIENCE_TEACHERS = "TEACHERS"
    AUDIENCE_PARENTS = "PARENTS"
    AUDIENCE_CHOICES = [
        (AUDIENCE_ALL, "All"),
        (AUDIENCE_TEACHERS, "Teachers"),
        (AUDIENCE_PARENTS, "Parents"),
    ]

    title = models.CharField(max_length=200)
    message = models.TextField()
    audience = models.CharField(max_length=20, choices=AUDIENCE_CHOICES, default=AUDIENCE_ALL)
    classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True, related_name="announcements")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_announcements")
    publish_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class Notice(TimeStampedModel):
    AUDIENCE_ALL_SCHOOL = "ALL_SCHOOL"
    AUDIENCE_TEACHERS = "TEACHERS"
    AUDIENCE_PARENTS = "PARENTS"
    AUDIENCE_CHOICES = [
        (AUDIENCE_ALL_SCHOOL, "All School"),
        (AUDIENCE_TEACHERS, "All Teachers"),
        (AUDIENCE_PARENTS, "All Parents"),
    ]

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    content_html = models.TextField(blank=True, default="")
    audience = models.CharField(max_length=20, choices=AUDIENCE_CHOICES, default=AUDIENCE_ALL_SCHOOL)
    school_classes = models.ManyToManyField(SchoolClass, blank=True, related_name="notices")
    pdf_file = models.FileField(upload_to="notices/pdfs/", null=True, blank=True)
    is_pinned = models.BooleanField(default=False)
    pinned_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_notices")

    class Meta:
        ordering = ["-is_pinned", "-pinned_at", "-created_at"]

    def __str__(self) -> str:
        return self.title


class Notification(models.Model):
    TYPE_ADMIN_BROADCAST = "ADMIN_BROADCAST"
    TYPE_SCHOOL_ANNOUNCEMENT = "SCHOOL_ANNOUNCEMENT"
    TYPE_HOLIDAY_NOTICE = "HOLIDAY_NOTICE"
    TYPE_HOMEWORK_ASSIGNED = "HOMEWORK_ASSIGNED"
    TYPE_EXAM_SCHEDULE_PUBLISHED = "EXAM_SCHEDULE_PUBLISHED"
    TYPE_EXAM_REMINDER = "EXAM_REMINDER"
    TYPE_RESULT_PUBLISHED = "RESULT_PUBLISHED"
    TYPE_FEE_DUE_REMINDER = "FEE_DUE_REMINDER"
    TYPE_ATTENDANCE_ABSENT_ALERT = "ATTENDANCE_ABSENT_ALERT"
    TYPE_LIVE_CLASS_REMINDER = "LIVE_CLASS_REMINDER"
    TYPE_MESSAGE = "MESSAGE"
    TYPE_CUSTOM = "CUSTOM"
    TYPE_CHOICES = [
        (TYPE_ADMIN_BROADCAST, "Admin Broadcast"),
        (TYPE_SCHOOL_ANNOUNCEMENT, "School Announcement"),
        (TYPE_HOLIDAY_NOTICE, "Holiday Notice"),
        (TYPE_HOMEWORK_ASSIGNED, "Homework Assigned"),
        (TYPE_EXAM_SCHEDULE_PUBLISHED, "Exam Schedule Published"),
        (TYPE_EXAM_REMINDER, "Exam Reminder"),
        (TYPE_RESULT_PUBLISHED, "Result Published"),
        (TYPE_FEE_DUE_REMINDER, "Fee Due Reminder"),
        (TYPE_ATTENDANCE_ABSENT_ALERT, "Attendance Absent Alert"),
        (TYPE_LIVE_CLASS_REMINDER, "Live Class Reminder"),
        (TYPE_MESSAGE, "Message"),
        (TYPE_CUSTOM, "Custom"),
    ]
    PRIORITY_LOW = "LOW"
    PRIORITY_NORMAL = "NORMAL"
    PRIORITY_HIGH = "HIGH"
    PRIORITY_URGENT = "URGENT"
    PRIORITY_CHOICES = [
        (PRIORITY_LOW, "Low"),
        (PRIORITY_NORMAL, "Normal"),
        (PRIORITY_HIGH, "High"),
        (PRIORITY_URGENT, "Urgent"),
    ]

    type = models.CharField(max_length=40, choices=TYPE_CHOICES, default=TYPE_CUSTOM)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default=PRIORITY_NORMAL)
    title = models.CharField(max_length=200)
    message = models.TextField(blank=True, default="")
    action_url = models.CharField(max_length=500, blank=True, default="")
    data = models.JSONField(blank=True, default=dict)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_notifications",
    )
    publish_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["type", "created_at"]),
            models.Index(fields=["publish_at"]),
            models.Index(fields=["expires_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.type}: {self.title}".strip()

    def clean(self):
        super().clean()
        if self.publish_at and self.expires_at and self.expires_at <= self.publish_at:
            raise ValidationError({"expires_at": "Expiry time must be after publish time."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def is_published(self, at=None) -> bool:
        now = at or timezone.now()
        return self.publish_at is None or self.publish_at <= now

    def is_expired(self, at=None) -> bool:
        now = at or timezone.now()
        return self.expires_at is not None and self.expires_at < now

    def is_visible(self, at=None) -> bool:
        return self.is_published(at=at) and not self.is_expired(at=at)

    @classmethod
    def create_for_users(
        cls,
        *,
        user_ids,
        title,
        created_by=None,
        type=TYPE_CUSTOM,
        priority=PRIORITY_NORMAL,
        message="",
        action_url="",
        data=None,
        publish_at=None,
        expires_at=None,
    ):
        notification = cls.objects.create(
            type=type,
            priority=priority,
            title=title,
            message=message or "",
            action_url=action_url or "",
            data=data or {},
            created_by=created_by,
            publish_at=publish_at,
            expires_at=expires_at,
        )
        recipient_ids = sorted({int(uid) for uid in (user_ids or []) if uid})
        NotificationRecipient.objects.bulk_create(
            [NotificationRecipient(notification=notification, user_id=uid) for uid in recipient_ids],
            ignore_conflicts=True,
        )
        return notification, len(recipient_ids)


class NotificationRecipient(models.Model):
    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="recipient_rows")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_inbox")
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["notification", "user"], name="uniq_notification_user")]
        indexes = [
            models.Index(fields=["user", "is_read", "created_at"]),
            models.Index(fields=["user", "created_at"]),
        ]
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"NotificationRecipient({self.notification_id}, {self.user_id})"

    def mark_read(self, when=None, save=True):
        self.is_read = True
        self.read_at = when or timezone.now()
        if save:
            self.save(update_fields=["is_read", "read_at"])
        return self

    def mark_unread(self, save=True):
        self.is_read = False
        self.read_at = None
        if save:
            self.save(update_fields=["is_read", "read_at"])
        return self


class DailyActivityReport(models.Model):
    MOOD_HAPPY = "HAPPY"
    MOOD_OKAY = "OKAY"
    MOOD_SAD = "SAD"
    MOOD_SICK = "SICK"
    MOOD_CHOICES = [
        (MOOD_HAPPY, "Happy"),
        (MOOD_OKAY, "Okay"),
        (MOOD_SAD, "Sad"),
        (MOOD_SICK, "Sick"),
    ]

    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name="daily_reports")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="daily_reports")
    date = models.DateField()
    food = models.TextField(blank=True, default="")
    sleep = models.TextField(blank=True, default="")
    mood = models.CharField(max_length=20, choices=MOOD_CHOICES, default=MOOD_OKAY)
    learning = models.TextField(blank=True, default="")
    teacher_notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_daily_reports")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["classroom", "student", "date"], name="uniq_daily_report_per_day")]
        ordering = ["-date", "student_id"]

    def __str__(self) -> str:
        return f"{self.date} {self.student_id}"


class MediaItem(models.Model):
    TYPE_PHOTO = "PHOTO"
    TYPE_VIDEO = "VIDEO"
    TYPE_CHOICES = [(TYPE_PHOTO, "Photo"), (TYPE_VIDEO, "Video")]

    report = models.ForeignKey(DailyActivityReport, on_delete=models.CASCADE, related_name="media")
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_PHOTO)
    file = models.FileField(upload_to="reports/media/")
    caption = models.CharField(max_length=200, blank=True, default="")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.type} {self.report_id}"


class ProgressNote(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="progress_notes")
    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name="progress_notes")
    title = models.CharField(max_length=200)
    note = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_progress_notes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class ClassRoutine(models.Model):
    DAY_SAT = 0
    DAY_SUN = 1
    DAY_MON = 2
    DAY_TUE = 3
    DAY_WED = 4
    DAY_THU = 5
    DAY_FRI = 6
    DAY_CHOICES = [
        (DAY_SAT, "Saturday"),
        (DAY_SUN, "Sunday"),
        (DAY_MON, "Monday"),
        (DAY_TUE, "Tuesday"),
        (DAY_WED, "Wednesday"),
        (DAY_THU, "Thursday"),
        (DAY_FRI, "Friday"),
    ]

    classroom = models.ForeignKey(Classroom, on_delete=models.CASCADE, related_name="routines")
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="routines")
    day_of_week = models.PositiveSmallIntegerField(choices=DAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()
    title = models.CharField(max_length=200, blank=True, default="")
    room = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["day_of_week", "start_time"]
        indexes = [models.Index(fields=["classroom", "day_of_week", "start_time"])]

    def __str__(self) -> str:
        return f"{self.classroom_id} {self.get_day_of_week_display()} {self.start_time}-{self.end_time}"


class AcademicClassRoutine(models.Model):
    DAY_CHOICES = ClassRoutine.DAY_CHOICES
    TYPE_PERIOD = "PERIOD"
    TYPE_BREAK = "BREAK"
    TYPE_CHOICES = [(TYPE_PERIOD, "Period"), (TYPE_BREAK, "Break")]

    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="routines")
    section = models.CharField(max_length=1, blank=True, default="")
    routine_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default=TYPE_PERIOD)
    title = models.CharField(max_length=200, blank=True, default="")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="academic_routines", null=True, blank=True)
    subject_teacher = models.ForeignKey(
        SubjectTeacher,
        on_delete=models.PROTECT,
        related_name="academic_routines",
        null=True,
        blank=True,
    )
    live_enabled = models.BooleanField(default=False)
    meet_link = models.URLField(blank=True, default="")
    meet_event_id = models.CharField(max_length=200, blank=True, default="")
    day_of_week = models.PositiveSmallIntegerField(choices=DAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()
    room = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["day_of_week", "start_time"]
        indexes = [models.Index(fields=["school_class", "section", "day_of_week", "start_time"])]

    def clean(self):
        super().clean()
        section = (self.section or "").strip().upper()
        class_sections = self.school_class.sections or []
        if class_sections:
            if not section:
                raise ValidationError({"section": "Section is required for this class."})
            if section not in class_sections:
                raise ValidationError({"section": f"Section must be one of: {', '.join(class_sections)}."})
        elif section:
            raise ValidationError({"section": "This class has no sections; leave section empty."})
        self.section = section
        routine_type = (self.routine_type or self.TYPE_PERIOD).strip().upper()
        if routine_type not in {self.TYPE_PERIOD, self.TYPE_BREAK}:
            raise ValidationError({"routine_type": "Invalid routine type."})
        self.routine_type = routine_type
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError({"end_time": "End time must be later than start time."})
        if self.routine_type == self.TYPE_BREAK:
            if self.subject_id:
                raise ValidationError({"subject": "Break routine cannot have a subject."})
            if self.subject_teacher_id:
                raise ValidationError({"subject_teacher": "Break routine cannot have a subject teacher."})
            if self.live_enabled:
                raise ValidationError({"live_enabled": "Break routine cannot be a live class."})
            if self.meet_link:
                raise ValidationError({"meet_link": "Break routine cannot have a meet link."})
            if not (self.title or "").strip():
                raise ValidationError({"title": "Title is required for break routine (e.g. Tiffin)."})
        else:
            if not self.subject_id:
                raise ValidationError({"subject": "Subject is required for period routine."})
            if not self.subject_teacher_id and self.subject and self.subject.subject_teacher_id:
                self.subject_teacher = self.subject.subject_teacher
        if self.start_time and self.end_time:
            overlapping_routines = AcademicClassRoutine.objects.filter(
                school_class_id=self.school_class_id,
                section=section,
                day_of_week=self.day_of_week,
                start_time__lt=self.end_time,
                end_time__gt=self.start_time,
            ).exclude(pk=self.pk)
            if overlapping_routines.exists():
                raise ValidationError({"start_time": "Time overlaps with another routine in this class/section."})
            if self.routine_type == self.TYPE_PERIOD and self.subject_teacher_id:
                teacher_routines = AcademicClassRoutine.objects.filter(
                    subject_teacher_id=self.subject_teacher_id,
                    day_of_week=self.day_of_week,
                    start_time__lt=self.end_time,
                    end_time__gt=self.start_time,
                ).exclude(pk=self.pk)
                if teacher_routines.exists():
                    raise ValidationError({"subject_teacher": "This teacher already has another class at this time."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    @property
    def school_class_label(self) -> str:
        return f"{self.school_class.name} ({self.section})" if self.section else self.school_class.name

    @property
    def subject_label(self) -> str:
        if self.routine_type == self.TYPE_BREAK:
            return (self.title or "").strip()
        if not self.subject_id:
            return ""
        return f"{self.subject.code} - {self.subject.name}" if self.subject.code else self.subject.name

    @property
    def subject_teacher_label(self) -> str:
        if self.subject_teacher_id:
            return f"{self.subject_teacher.teacher_code} - {self.subject_teacher.name}"
        if self.subject_id and self.subject and self.subject.subject_teacher_id:
            return self.subject.subject_teacher_label
        return ""

    def __str__(self) -> str:
        return f"{self.school_class_id}:{self.section} {self.get_day_of_week_display()} {self.start_time}-{self.end_time}"


class AcademicClassRoutineOverride(TimeStampedModel):
    routine = models.ForeignKey(AcademicClassRoutine, on_delete=models.CASCADE, related_name="overrides")
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    meet_link = models.URLField(blank=True, default="")
    meet_event_id = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        ordering = ["-date", "start_time"]
        constraints = [models.UniqueConstraint(fields=["routine", "date"], name="uniq_routine_override_per_date")]

    def clean(self):
        super().clean()
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValidationError({"end_time": "end_time must be after start_time."})
        if self.routine_id:
            if self.routine.routine_type == AcademicClassRoutine.TYPE_BREAK:
                raise ValidationError({"routine": "Break routine cannot have overrides."})
            if self.routine.subject_id and getattr(self.routine.subject, "subject_type", "") == Subject.TYPE_PRACTICAL:
                raise ValidationError({"routine": "Practical subject routine cannot have overrides."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)


class Holiday(TimeStampedModel):
    date = models.DateField(unique=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-date"]

    def clean(self):
        super().clean()
        self.title = (self.title or "").strip()
        if not self.title:
            raise ValidationError({"title": "Title is required."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.date} - {self.title}"


class WeeklyHoliday(TimeStampedModel):
    singleton_key = models.PositiveSmallIntegerField(default=1, unique=True, editable=False)
    days = models.JSONField(default=list, blank=True)
    title = models.CharField(max_length=200, blank=True, default="Weekly Holiday")
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]

    def clean(self):
        super().clean()
        normalized = []
        for day in self.days or []:
            try:
                day = int(day)
            except Exception:
                continue
            if 0 <= day <= 6 and day not in normalized:
                normalized.append(day)
        self.days = normalized
        self.title = (self.title or "").strip() or "Weekly Holiday"

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Weekly Holiday ({', '.join(str(d) for d in (self.days or []))})"


class Syllabus(TimeStampedModel):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="syllabi")
    section = models.CharField(max_length=20, blank=True, default="")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="syllabi", null=True, blank=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    pdf_file = models.FileField(
        upload_to=syllabus_pdf_upload_to,
        validators=[FileExtensionValidator(["pdf"])],
    )
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_syllabi")

    class Meta:
        ordering = ["-created_at"]

    def clean(self):
        super().clean()
        self.section = (self.section or "").strip().upper()
        self.title = (self.title or "").strip()
        if not self.title:
            raise ValidationError({"title": "Title is required."})
        if self.subject_id and self.school_class_id and self.subject.school_class_id != self.school_class_id:
            raise ValidationError({"subject": "Subject must belong to the selected class."})
        f = getattr(self, "pdf_file", None)
        if f and hasattr(f, "file"):
            try:
                pos = f.file.tell()
                f.file.seek(0)
                sig = f.file.read(4)
                f.file.seek(pos)
                if sig != b"%PDF":
                    raise ValidationError({"pdf_file": "Invalid PDF file."})
            except ValidationError:
                raise
            except Exception:
                pass

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        subject_name = self.subject.name if self.subject_id else "General"
        return f"{self.school_class.name} {self.section or ''} - {subject_name}: {self.title}"


class GoogleOAuthCredential(TimeStampedModel):
    access_token = models.TextField(blank=True, default="")
    refresh_token = models.TextField(blank=True, default="")
    scope = models.TextField(blank=True, default="")
    token_type = models.CharField(max_length=40, blank=True, default="Bearer")
    expires_at = models.DateTimeField(null=True, blank=True)
    calendar_id = models.CharField(max_length=200, blank=True, default="primary")

    class Meta:
        ordering = ["-updated_at"]

    def is_connected(self) -> bool:
        return bool(self.refresh_token)

    def is_access_token_valid(self) -> bool:
        if not self.access_token or not self.expires_at:
            return False
        return self.expires_at > timezone.now() + timezone.timedelta(seconds=60)

    @classmethod
    def get_active(cls):
        return cls.objects.order_by("-updated_at").first()


class GoogleOAuthState(models.Model):
    state = models.CharField(max_length=120, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    def mark_used(self):
        if not self.used_at:
            self.used_at = timezone.now()
            self.save(update_fields=["used_at"])


class Employee(TimeStampedModel):
    code = models.CharField(max_length=32, unique=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    phone = models.CharField(max_length=40, blank=True, default="")
    address = models.TextField(blank=True, default="")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True)
    designation = models.ForeignKey(Designation, on_delete=models.SET_NULL, null=True, blank=True)
    join_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["first_name", "last_name", "code"]

    def __str__(self) -> str:
        return f"{self.code} - {self.first_name} {self.last_name}".strip()


class StaffAttendanceRecord(TimeStampedModel):
    STATUS_PRESENT = "PRESENT"
    STATUS_ABSENT = "ABSENT"
    STATUS_LEAVE = "LEAVE"
    STATUS_CHOICES = [
        (STATUS_PRESENT, "Present"),
        (STATUS_ABSENT, "Absent"),
        (STATUS_LEAVE, "Leave"),
    ]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="attendance_records")
    date = models.DateField()
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_PRESENT)
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    meal_break_minutes = models.PositiveIntegerField(default=0)
    overtime_minutes = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-date", "employee__code"]
        constraints = [models.UniqueConstraint(fields=["employee", "date"], name="uniq_staff_attendance_per_day")]

    def __str__(self) -> str:
        return f"{self.employee.code} {self.date} {self.status}"


class LeaveRequest(TimeStampedModel):
    STATUS_NEW = "NEW"
    STATUS_PENDING = "PENDING"
    STATUS_APPROVED = "APPROVED"
    STATUS_DECLINED = "DECLINED"
    STATUS_CHOICES = [
        (STATUS_NEW, "New"),
        (STATUS_PENDING, "Pending"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_DECLINED, "Declined"),
    ]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="leave_requests")
    leave_type = models.CharField(max_length=80)
    reason = models.TextField(blank=True, default="")
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_PENDING)

    class Meta:
        ordering = ["-start_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.employee.code} {self.leave_type} {self.start_date} - {self.end_date}"


class PayrollSalary(TimeStampedModel):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="salary_records")
    effective_from = models.DateField()
    base_salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    bonus = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        ordering = ["-effective_from", "employee__code"]
        constraints = [models.UniqueConstraint(fields=["employee", "effective_from"], name="uniq_salary_effective_from")]

    def __str__(self) -> str:
        return f"{self.employee.code} salary from {self.effective_from}"


class Payslip(TimeStampedModel):
    STATUS_DRAFT = "DRAFT"
    STATUS_PAID = "PAID"
    STATUS_CHOICES = [(STATUS_DRAFT, "Draft"), (STATUS_PAID, "Paid")]

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="payslips")
    month = models.DateField(help_text="First day of the month")
    salary_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    deductions = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    provident_fund = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    net_payable = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_DRAFT)

    class Meta:
        ordering = ["-month", "employee__code"]
        constraints = [models.UniqueConstraint(fields=["employee", "month"], name="uniq_payslip_per_month")]

    def __str__(self) -> str:
        return f"{self.employee.code} payslip {self.month}"


class FinanceTransaction(TimeStampedModel):
    TYPE_ESTIMATE = "ESTIMATE"
    TYPE_PAYMENT = "PAYMENT"
    TYPE_EXPENSE = "EXPENSE"
    TYPE_CHOICES = [
        (TYPE_ESTIMATE, "Estimate"),
        (TYPE_PAYMENT, "Payment"),
        (TYPE_EXPENSE, "Expense"),
    ]

    code = models.CharField(max_length=32, unique=True)
    tx_type = models.CharField(max_length=12, choices=TYPE_CHOICES)
    party_name = models.CharField(max_length=160, blank=True, default="")
    tx_by = models.CharField(max_length=80, blank=True, default="")
    tx_date = models.DateField()
    expiry_date = models.DateField(null=True, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(max_length=40, blank=True, default="")
    note = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-tx_date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.code} {self.tx_type} {self.amount}"


class FeeHead(models.Model):
    FREQUENCY_YEARLY = "YEARLY"
    FREQUENCY_MONTHLY = "MONTHLY"
    FREQUENCY_ONE_TIME = "ONE_TIME"
    FREQUENCY_CHOICES = [
        (FREQUENCY_YEARLY, "Yearly / Session"),
        (FREQUENCY_MONTHLY, "Monthly"),
        (FREQUENCY_ONE_TIME, "One-time / Event"),
    ]

    name = models.CharField(max_length=160)
    default_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    classroom = models.ForeignKey(
        SchoolClass,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fee_heads",
    )
    frequency = models.CharField(max_length=20, choices=FREQUENCY_CHOICES, default=FREQUENCY_MONTHLY)
    is_recurring = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self) -> str:
        return self.name


class FeeInvoice(models.Model):
    STATUS_UNPAID = "UNPAID"
    STATUS_PARTIAL = "PARTIAL"
    STATUS_PAID = "PAID"
    STATUS_CANCELLED = "CANCELLED"
    STATUS_CHOICES = [
        (STATUS_UNPAID, "Unpaid"),
        (STATUS_PARTIAL, "Partial"),
        (STATUS_PAID, "Paid"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    invoice_no = models.CharField(max_length=32, unique=True, blank=True)
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="fee_invoices")
    fee_head = models.ForeignKey(
        FeeHead,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoices",
    )
    title = models.CharField(max_length=200)
    due_date = models.DateField()
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    discount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    discount_reason = models.CharField(max_length=255, blank=True, default="")
    discount_approved_by = models.CharField(max_length=150, blank=True, default="")
    academic_session = models.CharField(max_length=50, blank=True, default="")
    paid_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_UNPAID)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "fee_head", "title"],
                condition=Q(fee_head__isnull=False),
                name="uniq_fee_invoice_student_head_title",
            ),
            models.UniqueConstraint(
                fields=["student", "title"],
                condition=Q(fee_head__isnull=True),
                name="uniq_fee_invoice_student_title_no_head",
            ),
        ]

    @property
    def due_amount(self):
        return Decimal(str(self.amount)) - Decimal(str(self.discount))

    def clean(self):
        super().clean()
        if Decimal(str(self.discount)) > Decimal(str(self.amount)):
            raise ValidationError({"discount": "Discount cannot exceed the invoice amount."})
        if Decimal(str(self.discount)) > 0 and not (self.discount_reason or "").strip():
            raise ValidationError({"discount_reason": "A reason is required when applying a discount."})

    def save(self, *args, **kwargs):
        paid_amount = Decimal(str(self.paid_amount))
        if self.status != self.STATUS_CANCELLED:
            if paid_amount >= self.due_amount:
                self.status = self.STATUS_PAID
            elif paid_amount > 0:
                self.status = self.STATUS_PARTIAL
            else:
                self.status = self.STATUS_UNPAID

        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = set(update_fields) | {"status"}

        if self.invoice_no:
            return super().save(*args, **kwargs)

        if self.pk:
            self.invoice_no = f"INV-{timezone.localdate().year}-{self.pk:04d}"
            if update_fields is not None:
                kwargs["update_fields"] = set(kwargs["update_fields"]) | {"invoice_no"}
            return super().save(*args, **kwargs)

        with transaction.atomic():
            self.invoice_no = f"TEMP-{uuid.uuid4().hex}"
            super().save(*args, **kwargs)
            year = timezone.localdate().year
            sequence = self.pk
            candidate = f"INV-{year}-{sequence:04d}"
            while type(self).objects.exclude(pk=self.pk).filter(invoice_no=candidate).exists():
                sequence += 1
                candidate = f"INV-{year}-{sequence:04d}"
            self.invoice_no = candidate
            type(self).objects.filter(pk=self.pk).update(invoice_no=self.invoice_no)

    def __str__(self) -> str:
        return f"{self.invoice_no} - {self.student}"


class FeePayment(models.Model):
    METHOD_CASH = "CASH"
    METHOD_BKASH = "BKASH"
    METHOD_NAGAD = "NAGAD"
    METHOD_BANK = "BANK"
    METHOD_OTHER = "OTHER"
    PAYMENT_METHOD_CHOICES = [
        (METHOD_CASH, "Cash"),
        (METHOD_BKASH, "bKash"),
        (METHOD_NAGAD, "Nagad"),
        (METHOD_BANK, "Bank"),
        (METHOD_OTHER, "Other"),
    ]

    invoice = models.ForeignKey(FeeInvoice, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    payment_method = models.CharField(max_length=10, choices=PAYMENT_METHOD_CHOICES)
    payment_date = models.DateField()
    reference_no = models.CharField(max_length=120, blank=True, default="")
    note = models.TextField(blank=True, default="")
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="received_fee_payments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-payment_date", "-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.invoice.invoice_no} payment {self.amount}"
