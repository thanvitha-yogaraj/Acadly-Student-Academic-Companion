
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator
from django.core.exceptions import ValidationError


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    usn = models.CharField(max_length=30, unique=True)
    phone = models.CharField(max_length=20)
    batch = models.CharField(max_length=30)

    def __str__(self):
        return f"{self.user.get_full_name()} ({self.usn})"


class Subject(models.Model):
    student = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="subjects"
    )
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=30, blank=True)
    credits = models.PositiveSmallIntegerField(default=3)

    def __str__(self):
        return self.name


class Semester(models.Model):
    student = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="semesters"
    )
    semester_name = models.CharField(
        max_length=50, default="5th Semester"
    )
    start_date = models.DateField()
    end_date = models.DateField()

    def clean(self):
        if self.start_date and self.end_date:
            if self.end_date < self.start_date:
                raise ValidationError(
                    "Semester ending date must be after starting date."
                )

    def __str__(self):
        return self.semester_name


class AttendanceRecord(models.Model):
    PRESENT = "P"
    ABSENT = "A"

    STATUS_CHOICES = [
        (PRESENT, "Present"),
        (ABSENT, "Absent"),
    ]

    student = models.ForeignKey(User, on_delete=models.CASCADE)
    subject = models.ForeignKey(
        Subject, on_delete=models.CASCADE, related_name="attendance"
    )
    date = models.DateField()
    status = models.CharField(
        max_length=1, choices=STATUS_CHOICES
    )

    class Meta:
        ordering = ["-date"]
        unique_together = ("student", "subject", "date")


class InternalMark(models.Model):

    INTERNAL_CHOICES = [
        ("Internal 1", "Internal 1"),
        ("Internal 2", "Internal 2"),
        ("Lab", "Lab"),
        ("Mini Project", "Mini Project"),
        ("Internal", "Internal (Legacy)"),
    ]

    student = models.ForeignKey(User, on_delete=models.CASCADE)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)

    assessment = models.CharField(
        max_length=80,
        choices=INTERNAL_CHOICES,
        default="Internal 1",
    )

    marks_obtained = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(100),
        ],
    )

    maximum_marks = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=25,
        validators=[
            MinValueValidator(1),
            MaxValueValidator(100),
        ],
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()

        if self.subject_id:
            code = (self.subject.code or "").upper().replace(" ", "")
            name = (self.subject.name or "").upper()

            if code == "MP" or "MINI PROJECT" in name:
                self.maximum_marks = 100

            elif (
                code == "DVLAB"
                or "DATA VISUALIZATION LABORATORY" in name
            ):
                self.maximum_marks = 50

            else:
                self.maximum_marks = 25

        if (
            self.marks_obtained is not None
            and self.maximum_marks is not None
            and self.marks_obtained > self.maximum_marks
        ):
            raise ValidationError(
                f"Obtained marks cannot exceed {self.maximum_marks}."
            )

    def __str__(self):
        return f"{self.subject.name} - {self.assessment}"


class StudyResource(models.Model):
    CATEGORIES = [
        (x, x) for x in [
            "Textbook",
            "Notes",
            "Question Paper",
            "Assignment",
            "Study Material",
        ]
    ]

    student = models.ForeignKey(User, on_delete=models.CASCADE)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    category = models.CharField(max_length=30, choices=CATEGORIES)
    file = models.FileField(upload_to="resources/")
    uploaded_at = models.DateTimeField(auto_now_add=True)


class TimetableUpload(models.Model):
    student = models.ForeignKey(User, on_delete=models.CASCADE)
    file = models.FileField(upload_to="timetables/")
    extracted_text = models.TextField(blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)


class TimetableEntry(models.Model):
    BATCH_CHOICES = [
        ("Batch 1", "Batch 1"),
        ("Batch 2", "Batch 2"),
    ]

    DAY_CHOICES = [
        ("Monday", "Monday"),
        ("Tuesday", "Tuesday"),
        ("Wednesday", "Wednesday"),
        ("Thursday", "Thursday"),
        ("Friday", "Friday"),
        ("Saturday", "Saturday"),
    ]

    student = models.ForeignKey(User, on_delete=models.CASCADE)

    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )

    activity_name = models.CharField(
        max_length=150,
        blank=True,
        default="",
    )

    batch = models.CharField(max_length=20, choices=BATCH_CHOICES)
    day = models.CharField(max_length=15, choices=DAY_CHOICES)
    period = models.PositiveSmallIntegerField()

    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)

    is_active = models.BooleanField(default=True)

    def __str__(self):
        name = self.subject.name if self.subject else self.activity_name
        return f"{self.batch} - {self.day} - {name}"


class ClassAttendance(models.Model):
    PRESENT = "P"
    ABSENT = "A"

    STATUS_CHOICES = [
        (PRESENT, "Present"),
        (ABSENT, "Absent"),
    ]

    student = models.ForeignKey(User, on_delete=models.CASCADE)

    timetable_entry = models.ForeignKey(
        TimetableEntry,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    extra_class = models.ForeignKey(
        "ExtraClass",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="attendance_records",
    )

    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
    )

    date = models.DateField()

    status = models.CharField(
        max_length=1,
        choices=STATUS_CHOICES,
    )

    class Meta:
        unique_together = (
            ("student", "timetable_entry", "date"),
            ("student", "extra_class", "date"),
        )

    def __str__(self):
        return f"{self.subject.name} - {self.date} - {self.status}"






class ClassSwap(models.Model):
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="class_swaps",
    )

    timetable_entry = models.ForeignKey(
        TimetableEntry,
        on_delete=models.CASCADE,
        related_name="swaps",
    )

    replacement_subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name="replacement_swaps",
    )

    date = models.DateField()

    class Meta:
        unique_together = (
            "student",
            "timetable_entry",
            "date",
        )

    def clean(self):
        if self.timetable_entry_id and self.student_id:
            if self.timetable_entry.student_id != self.student_id:
                raise ValidationError(
                    "This timetable entry does not belong to this student."
                )

        if self.replacement_subject_id and self.student_id:
            if self.replacement_subject.student_id != self.student_id:
                raise ValidationError(
                    "Select one of your own subjects."
                )

    def __str__(self):
        return (
            f"{self.date}: {self.timetable_entry.subject.name} "
            f"changed to {self.replacement_subject.name}"
        )


class ExtraClass(models.Model):
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="extra_classes",
    )

    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name="extra_classes",
    )

    date = models.DateField()
    period = models.PositiveSmallIntegerField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "start_time"]

    def clean(self):
        if self.student_id and self.subject_id:
            if self.subject.student_id != self.student_id:
                raise ValidationError(
                    "Select one of your own subjects."
                )

        if self.start_time and self.end_time:
            if self.end_time <= self.start_time:
                raise ValidationError(
                    "End time must be later than start time."
                )

    def __str__(self):
        return (
            f"{self.subject.name} - {self.date} "
            f"(Period {self.period})"
        )


class AcadlyUploadToken(models.Model):
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="acadly_upload_tokens",
    )
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used = models.BooleanField(default=False)

    def __str__(self):
        return f"Upload token for {self.student.username}"


# ==================================================
# ACADLY NOTIFICATIONS
# ==================================================

class Notification(models.Model):

    CATEGORY_CHOICES = [
        ("attendance", "Attendance"),
        ("test_marks", "Test Marks"),
    ]

    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="acadly_notifications",
    )

    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES,
    )

    title = models.CharField(max_length=150)

    message = models.TextField()

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} - {self.student.username}"
