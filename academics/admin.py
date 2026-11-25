
from django.contrib import admin
from .models import (
    StudentProfile,
    Subject,
    AttendanceRecord,
    InternalMark,
    StudyResource,
    TimetableUpload,
    TimetableEntry,
)

admin.site.register([
    StudentProfile,
    Subject,
    AttendanceRecord,
    InternalMark,
    StudyResource,
    TimetableUpload,
    TimetableEntry,
])
