
import secrets
import re

from datetime import timedelta, date, time
from math import ceil
from decimal import Decimal, InvalidOperation

from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.core.exceptions import ValidationError
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Avg
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.http import HttpResponse
from django.contrib.staticfiles import finders

from .models import (
    StudentProfile,
    Subject,
    AttendanceRecord,
    ClassAttendance,
    InternalMark,
    StudyResource,
    TimetableUpload,
    TimetableEntry,
    Semester,
    ClassSwap,
    ExtraClass,
    AcadlyUploadToken,
    Notification,
)

from .forms import (
    RegistrationForm,
    SubjectForm,
    AttendanceForm,
    InternalMarkForm,
    ResourceForm,
    TimetableForm,
    TimetableEntryForm,
    SemesterForm,
    ClassSwapForm,
)

from .ocr import extract_timetable_text


# ==================================================
# SUBJECT DETAILS
# ==================================================

RIT_SUBJECTS = {
    "SEPM": "Software Engineering & Project Management",
    "CN": "Computer Networks",
    "CN LAB": "Computer Networks Laboratory",
    "TOC": "Theory of Computation",
    "DV LAB": "Data Visualization Laboratory",
    "DSS": "Distributed Systems",
    "MP": "Mini Project",
    "RM": "Research Methodology and IPR",
    "EWS": "Environmental Studies and E-Waste Management",
    "PE": "Physical Education",
}


# ==================================================
# SUBJECT CREDITS
# ==================================================

SUBJECT_CREDITS = {
    "SEPM": 4,
    "CN": 4,
    "CN LAB": 0,
    "TOC": 4,
    "DV LAB": 1,
    "DSS": 3,
    "MP": 1,
    "RM": 3,
    "EWS": 1,
    "PE": 0,
}


# ==================================================
# BATCH NORMALIZATION
# ==================================================

def normalize_batch(value):

    value = str(value).strip().upper().replace(" ", "")

    if value in ["B1", "BATCH1", "1"]:
        return "Batch 1"

    if value in ["B2", "BATCH2", "2"]:
        return "Batch 2"

    return ""


# ==================================================
# SAFE SUBJECT CREATION AND LOOKUP
# ==================================================

def get_or_create_student_subject(user, code):

    if code not in RIT_SUBJECTS:
        raise ValueError(f"Unknown subject code: {code}")

    subject_name = RIT_SUBJECTS[code]
    credits = SUBJECT_CREDITS.get(code, 0)

    subject = Subject.objects.filter(
        student=user,
        name__iexact=subject_name,
    ).order_by("id").first()

    if subject is None:

        subject = Subject.objects.filter(
            student=user,
            code__iexact=code,
        ).order_by("id").first()

    if subject is None:

        return Subject.objects.create(
            student=user,
            name=subject_name,
            code=code,
            credits=credits,
        )

    updated = False

    if subject.name != subject_name:
        subject.name = subject_name
        updated = True

    if subject.code != code:
        subject.code = code
        updated = True

    if subject.credits != credits:
        subject.credits = credits
        updated = True

    if updated:
        subject.save()

    return subject


# ==================================================
# SUBJECT RECOGNITION
# ==================================================

def save_recognised_subjects(user, extracted_text):

    text = extracted_text.upper()

    for code in RIT_SUBJECTS:

        if code == "CN":
            pattern = r"\bCN\b(?![\s-]*LAB\b)"

        elif code == "CN LAB":
            pattern = r"\bCN[\s-]*LAB\b"

        elif code == "DV LAB":
            pattern = r"\bDV[\s-]*LAB\b"

        else:
            pattern = rf"\b{re.escape(code)}\b"

        if re.search(pattern, text):

            get_or_create_student_subject(
                user,
                code,
            )


# ==================================================
# SUBJECT TYPE HELPERS
# ==================================================

def is_mini_project(subject):

    code = (subject.code or "").upper().replace(" ", "")
    name = (subject.name or "").upper()

    return code == "MP" or "MINI PROJECT" in name


def get_lab_maximum(subject):

    code = (subject.code or "").upper().replace(" ", "")
    name = (subject.name or "").upper()

    if (
        code == "DVLAB"
        or "DATA VISUALIZATION LABORATORY" in name
    ):
        return 50

    if (
        code == "CNLAB"
        or "COMPUTER NETWORKS LABORATORY" in name
    ):
        return 25

    return None


# ==================================================
# ATTENDANCE CALCULATION
# ==================================================

def calculate_attendance(records):

    total = len(records)

    attended = sum(
        1 for record in records
        if record.status == "P"
    )

    percentage = (
        round((attended / total) * 100, 2)
        if total else 0
    )

    if percentage >= 85:
        classes_needed = 0
    else:
        required = (0.85 * total - attended) / 0.15
        classes_needed = max(0, ceil(required))

    return {
        "attended": attended,
        "total": total,
        "percentage": percentage,
        "safe": percentage >= 85,
        "classes_needed": classes_needed,
        "alert": percentage < 75,
    }


# ==================================================
# DASHBOARD
# ==================================================

@login_required
def dashboard(request):

    subjects = Subject.objects.filter(
        student=request.user
    )

    attendance = []

    for subject in subjects:

        records = list(
            ClassAttendance.objects.filter(
                student=request.user,
                subject=subject,
            )
        )

        attendance.append({
            "subject": subject,
            **calculate_attendance(records),
        })

    marks_avg = InternalMark.objects.filter(
        student=request.user
    ).aggregate(
        v=Avg("marks_obtained")
    )["v"]

    profile = getattr(
        request.user,
        "studentprofile",
        None,
    )

    semester = Semester.objects.filter(
        student=request.user
    ).order_by("-id").first()

    return render(
        request,
        "academics/dashboard.html",
        {
            "subjects": subjects,
            "attendance": attendance,
            "marks_avg": (
                round(marks_avg, 1)
                if marks_avg is not None else None
            ),
            "profile": profile,
            "semester": semester,
        },
    )


# ==================================================
# REGISTRATION
# ==================================================

def register(request):

    if request.method == "POST":

        form = RegistrationForm(request.POST)

        if form.is_valid():

            user = form.save()

            StudentProfile.objects.create(
                user=user,
                usn=form.cleaned_data["usn"],
                phone=form.cleaned_data["phone"],
                batch=form.cleaned_data["batch"],
            )

            login(request, user)

            messages.success(
                request,
                "Your Acadly account has been created successfully!"
            )

            return redirect("dashboard")

    else:
        form = RegistrationForm()

    return render(
        request,
        "registration/register.html",
        {"form": form},
    )


# ==================================================
# ATTENDANCE
# ==================================================

@login_required
def attendance_page(request):

    today = timezone.localdate()

    selected_date_text = (
        request.POST.get("date")
        if request.method == "POST"
        else request.GET.get("date")
    )

    try:

        selected_date = (
            date.fromisoformat(selected_date_text)
            if selected_date_text
            else today
        )

    except (TypeError, ValueError):

        messages.error(request, "Please select a valid date.")

        return redirect("attendance")

    selected_day = selected_date.strftime("%A")

    profile = getattr(
        request.user,
        "studentprofile",
        None,
    )

    batch = normalize_batch(
        profile.batch if profile else ""
    )

    semester = Semester.objects.filter(
        student=request.user
    ).order_by("-id").first()

    semester_active = (
        semester is None
        or semester.start_date <= selected_date <= semester.end_date
    )

    if request.method == "POST":

        if not semester_active:

            messages.error(
                request,
                "The selected date is outside your configured semester dates.",
            )

            return redirect(
                f"/attendance/?date={selected_date.isoformat()}"
            )

        entry_id = request.POST.get("entry_id")
        status = request.POST.get("status")

        if status not in ["P", "A"]:

            messages.error(request, "Invalid attendance status.")

            return redirect(
                f"/attendance/?date={selected_date.isoformat()}"
            )

        entry = get_object_or_404(
            TimetableEntry,
            id=entry_id,
            student=request.user,
            batch=batch,
            day=selected_day,
            is_active=True,
        )

        swap = ClassSwap.objects.filter(
            student=request.user,
            timetable_entry=entry,
            date=selected_date,
        ).select_related(
            "replacement_subject"
        ).first()

        actual_subject = (
            swap.replacement_subject
            if swap else entry.subject
        )

        ClassAttendance.objects.update_or_create(
            student=request.user,
            timetable_entry=entry,
            date=selected_date,
            defaults={
                "subject": actual_subject,
                "status": status,
            },
        )

        # Create attendance notification
        Notification.objects.create(
            student=request.user,
            category="attendance",
            title="Attendance Updated",
            message=(
                f"Your attendance for {actual_subject.name} "
                f"on {selected_date.strftime('%d %B %Y')} "
                f"was marked as "
                f"{'Present' if status == 'P' else 'Absent'}."
            ),
        )

        messages.success(
            request,
            "Attendance saved successfully!"
        )

        return redirect(
            f"/attendance/?date={selected_date.isoformat()}"
        )

    today_classes = []

    if batch and semester_active:

        today_classes = list(
            TimetableEntry.objects.filter(
                student=request.user,
                batch=batch,
                day=selected_day,
                is_active=True,
            ).select_related(
                "subject"
            ).order_by("period")
        )

    for entry in today_classes:

        entry.swap = ClassSwap.objects.filter(
            student=request.user,
            timetable_entry=entry,
            date=selected_date,
        ).select_related(
            "replacement_subject"
        ).first()

        entry.actual_subject = (
            entry.swap.replacement_subject
            if entry.swap else entry.subject
        )

        entry.attendance_record = ClassAttendance.objects.filter(
            student=request.user,
            timetable_entry=entry,
            date=selected_date,
        ).first()

    rows = []

    for subject in Subject.objects.filter(
        student=request.user
    ):

        records = list(
            ClassAttendance.objects.filter(
                student=request.user,
                subject=subject,
            )
        )

        if records:

            rows.append({
                "subject": subject,
                **calculate_attendance(records),
            })

    return render(
        request,
        "academics/attendance.html",
        {
            "today": selected_date,
            "today_name": selected_day,
            "selected_date": selected_date,
            "today_classes": today_classes,
            "batch": batch,
            "rows": rows,
            "semester_active": semester_active,
        },
    )


# ==================================================
# SUBJECTS
# ==================================================

@login_required
def subjects(request):

    form = SubjectForm(request.POST or None)

    if request.method == "POST" and form.is_valid():

        obj = form.save(commit=False)
        obj.student = request.user
        obj.save()

        messages.success(
            request,
            "Subject saved successfully!"
        )

        return redirect("dashboard")

    return render(
        request,
        "academics/subjects.html",
        {
            "form": form,
            "subjects": Subject.objects.filter(
                student=request.user
            ),
        },
    )


# ==================================================
# DELETE SUBJECT
# ==================================================

@login_required
@require_POST
def delete_subject(request, subject_id):

    subject = get_object_or_404(
        Subject,
        id=subject_id,
        student=request.user,
    )

    subject_name = subject.name

    with transaction.atomic():
        subject.delete()

    messages.success(
        request,
        f"{subject_name} and its linked records have been deleted successfully!"
    )

    return redirect("subjects")


# ==================================================
# INTERNAL MARKS
# ==================================================

@login_required
def marks(request):

    if request.method == "POST":

        subject = get_object_or_404(
            Subject,
            id=request.POST.get("subject_id"),
            student=request.user,
        )

        is_project = is_mini_project(subject)
        lab_maximum = get_lab_maximum(subject)

        assessment = request.POST.get(
            "assessment", ""
        ).strip()

        assessment_aliases = {
            "I1": "Internal 1",
            "I2": "Internal 2",
            "Internal 1": "Internal 1",
            "Internal 2": "Internal 2",
            "Lab": "Lab",
            "Mini Project": "Mini Project",
        }

        assessment = assessment_aliases.get(assessment)

        if is_project:

            maximum = 100

            if assessment != "Mini Project":

                messages.error(
                    request,
                    "Invalid Mini Project assessment."
                )

                return redirect("marks")

        elif lab_maximum is not None:

            maximum = lab_maximum

            if assessment != "Lab":

                messages.error(
                    request,
                    "Invalid laboratory assessment."
                )

                return redirect("marks")

        else:

            maximum = 25

            if assessment not in ["Internal 1", "Internal 2"]:

                messages.error(
                    request,
                    "Invalid internal assessment."
                )

                return redirect("marks")

        try:

            marks_text = request.POST.get(
                "marks_obtained", ""
            ).strip()

            if not marks_text:
                raise ValueError("Please enter the marks.")

            marks_obtained = Decimal(marks_text)

            if not marks_obtained.is_finite():
                raise InvalidOperation

            if marks_obtained < 0 or marks_obtained > maximum:

                raise ValueError(
                    f"Marks must be between 0 and {maximum}."
                )

            mark_id = request.POST.get("mark_id")

            if mark_id:

                mark = get_object_or_404(
                    InternalMark,
                    id=mark_id,
                    student=request.user,
                    subject=subject,
                    assessment=assessment,
                )

            else:

                mark, created = InternalMark.objects.get_or_create(
                    student=request.user,
                    subject=subject,
                    assessment=assessment,
                    defaults={
                        "marks_obtained": marks_obtained,
                        "maximum_marks": maximum,
                    },
                )

            mark.marks_obtained = marks_obtained
            mark.maximum_marks = maximum

            mark.full_clean()
            mark.save()

            # Create test marks notification
            Notification.objects.create(
                student=request.user,
                category="test_marks",
                title="Test Marks Updated",
                message=(
                    f"{assessment} marks for {subject.name} "
                    f"have been saved: "
                    f"{marks_obtained}/{maximum}."
                ),
            )

            messages.success(
                request,
                f"{assessment} marks saved successfully for {subject.name}!",
            )

        except (
            InvalidOperation,
            ValueError,
            TypeError,
            ValidationError,
        ) as exc:

            messages.error(
                request,
                str(exc) or "Please enter valid marks."
            )

        return redirect("marks")

    subject_rows = []

    subjects_list = Subject.objects.filter(
        student=request.user
    ).order_by("name")

    for subject in subjects_list:

        if is_mini_project(subject):

            project_mark = InternalMark.objects.filter(
                student=request.user,
                subject=subject,
                assessment="Mini Project",
            ).first()

            subject_rows.append({
                "subject": subject,
                "is_mini_project": True,
                "is_lab": False,
                "maximum": 100,
                "project_mark": project_mark,
            })

        elif get_lab_maximum(subject) is not None:

            maximum = get_lab_maximum(subject)

            lab_mark = InternalMark.objects.filter(
                student=request.user,
                subject=subject,
                assessment="Lab",
            ).first()

            subject_rows.append({
                "subject": subject,
                "is_mini_project": False,
                "is_lab": True,
                "maximum": maximum,
                "lab_mark": lab_mark,
            })

        else:

            internal1 = InternalMark.objects.filter(
                student=request.user,
                subject=subject,
                assessment="Internal 1",
            ).first()

            internal2 = InternalMark.objects.filter(
                student=request.user,
                subject=subject,
                assessment="Internal 2",
            ).first()

            total = None
            average = None
            low_average = False

            if internal1 and internal2:

                total = (
                    internal1.marks_obtained
                    + internal2.marks_obtained
                )

                average = total / 2
                low_average = average <= 10

            subject_rows.append({
                "subject": subject,
                "is_mini_project": False,
                "is_lab": False,
                "internal1": internal1,
                "internal2": internal2,
                "total": total,
                "average": average,
                "low_average": low_average,
            })

    return render(
        request,
        "academics/marks.html",
        {"subject_rows": subject_rows},
    )


# ==================================================
# TIMETABLE CONFIGURATIONdef get_or_create_student_subject
# ==================================================

TIMETABLE_SCHEDULE = {

    "Monday": [
        ("DSS", 1, time(9, 0), time(10, 0), "ALL"),
        ("RM", 2, time(10, 0), time(11, 0), "ALL"),
        ("SEPM", 3, time(11, 15), time(12, 15), "ALL"),
        ("EWS", 4, time(12, 15), time(13, 15), "ALL"),
        ("CN LAB", 5, time(14, 5), time(16, 5), "ALL"),
    ],

    "Tuesday": [
        ("CN", 1, time(9, 0), time(10, 0), "ALL"),
        ("SEPM", 2, time(10, 0), time(11, 0), "ALL"),
        ("TOC", 3, time(11, 15), time(12, 15), "ALL"),
        ("EWS", 4, time(12, 15), time(13, 15), "ALL"),
        ("MP", 5, time(14, 5), time(16, 5), "Batch 2"),
        ("DV LAB", 5, time(14, 5), time(16, 5), "Batch 1"),
    ],

    "Wednesday": [
        ("TOC", 1, time(9, 0), time(10, 0), "ALL"),
        ("RM", 2, time(10, 0), time(11, 0), "ALL"),
        ("CN", 3, time(11, 15), time(12, 15), "ALL"),
        ("DSS", 4, time(12, 15), time(13, 15), "ALL"),
    ],

    "Thursday": [
        ("SEPM", 1, time(9, 0), time(10, 0), "ALL"),
        ("DSS", 2, time(10, 0), time(11, 0), "ALL"),
        ("RM", 3, time(11, 15), time(12, 15), "ALL"),
        ("TOC", 4, time(12, 15), time(13, 15), "ALL"),
        ("MP", 5, time(14, 5), time(16, 5), "ALL"),
    ],

    "Friday": [
        ("RM", 1, time(9, 0), time(10, 0), "ALL"),
        ("TOC", 2, time(10, 0), time(11, 0), "ALL"),
        ("CN", 3, time(11, 15), time(12, 15), "ALL"),
        ("DV LAB", 5, time(14, 5), time(16, 5), "Batch 2"),
        ("MP", 5, time(14, 5), time(16, 5), "Batch 1"),
    ],

    "Saturday": [
        ("RM", 1, time(9, 0), time(10, 0), "ALL"),
        ("TOC", 2, time(10, 0), time(11, 0), "ALL"),
        ("SEPM", 3, time(11, 15), time(12, 15), "ALL"),
        ("CN", 4, time(12, 15), time(13, 15), "ALL"),
        ("PE", 5, time(14, 5), time(16, 5), "ALL"),
    ],
}


# ==================================================
# BUILD TIMETABLE PREVIEW
# ==================================================

def build_timetable_preview(user):

    profile = get_object_or_404(
        StudentProfile,
        user=user,
    )

    batch = normalize_batch(profile.batch)

    if not batch:

        raise ValueError(
            "Your registered batch is invalid. Please update your profile."
        )

    preview = []

    for day, classes in TIMETABLE_SCHEDULE.items():

        for code, period, start, end, assigned_batch in classes:

            if assigned_batch not in ["ALL", batch]:
                continue

            subject_name = RIT_SUBJECTS[code]

            preview.append({
                "code": code,
                "day": day,
                "period": period,
                "start_time": start.strftime("%I:%M %p"),
                "end_time": end.strftime("%I:%M %p"),
                "subject": subject_name,
                "batch": batch,
                "start_time_value": start,
                "end_time_value": end,
            })

    return preview


# ==================================================
# SAVE CONFIRMED TIMETABLE
# ==================================================


@transaction.atomic
def save_confirmed_timetable(user, preview):

    subject_objects = {}
    new_entries = []

    for item in preview:

        code = item.get("code")
        activity_name = item.get("activity_name", "").strip()

        subject = None

        if code:
            if code not in subject_objects:
                subject_objects[code] = get_or_create_student_subject(
                    user,
                    code,
                )

            subject = subject_objects[code]

        elif not activity_name:
            continue

        new_entries.append(
            TimetableEntry(
                student=user,
                subject=subject,
                activity_name=activity_name,
                batch=item["batch"],
                day=item["day"],
                period=item["period"],
                start_time=item["start_time_value"],
                end_time=item["end_time_value"],
                is_active=True,
            )
        )

    TimetableEntry.objects.filter(
        student=user,
        is_active=True,
    ).update(is_active=False)

    TimetableEntry.objects.bulk_create(new_entries)

    return len(new_entries)


# ==================================================
# TIMETABLE UPLOAD, PREVIEW AND CONFIRMATION
# ==================================================


@login_required
def timetable(request):

    # Get the student's existing semester settings
    semester = Semester.objects.filter(
        student=request.user
    ).order_by("-id").first()

    semester_form = SemesterForm(instance=semester)

    upload_form = TimetableForm()

    extracted = ""
    preview_entries = []
    preview_upload_id = None
    preview_error = None

    uploads = TimetableUpload.objects.filter(
        student=request.user
    ).order_by("-uploaded_at")

    entries = TimetableEntry.objects.filter(
        student=request.user,
        is_active=True,
    ).select_related(
        "subject"
    ).order_by(
        "day",
        "period",
    )

    # ==========================================
    # SAVE SEMESTER SETTINGS
    # ==========================================

    if request.method == "POST" and "save_semester_settings" in request.POST:

        semester_form = SemesterForm(
            request.POST,
            instance=semester,
        )

        if semester_form.is_valid():

            obj = semester_form.save(commit=False)
            obj.student = request.user
            obj.save()

            messages.success(
                request,
                "Semester settings saved successfully!"
            )

            return redirect("timetable")

        else:

            messages.error(
                request,
                "Please correct the semester settings errors."
            )

    # ==========================================
    # UPLOAD TIMETABLE
    # ==========================================

    elif request.method == "POST" and "upload_timetable" in request.POST:

        upload_form = TimetableForm(
            request.POST,
            request.FILES,
        )

        if upload_form.is_valid():

            upload = upload_form.save(commit=False)
            upload.student = request.user
            upload.save()

            try:

                extracted = extract_timetable_text(upload.file)

                upload.extracted_text = extracted
                upload.save(update_fields=["extracted_text"])

                save_recognised_subjects(
                    request.user,
                    extracted,
                )

                preview_entries = build_timetable_preview(
                    request.user
                )

                preview_upload_id = upload.id

                messages.success(
                    request,
                    "Timetable uploaded. Please verify the preview."
                )

            except Exception as exc:

                preview_error = str(exc)

                messages.error(
                    request,
                    f"Could not process timetable: {exc}"
                )

            uploads = TimetableUpload.objects.filter(
                student=request.user
            ).order_by("-uploaded_at")

    # ==========================================
    # CONFIRM TIMETABLE
    # ==========================================

    elif request.method == "POST" and "confirm_timetable" in request.POST:

        upload_id = request.POST.get("upload_id")

        upload = get_object_or_404(
            TimetableUpload,
            id=upload_id,
            student=request.user,
        )

        try:

            if not upload.extracted_text.strip():

                raise ValueError(
                    "No extracted timetable text is available."
                )

            preview_entries = build_timetable_preview(
                request.user
            )

            saved_count = save_confirmed_timetable(
                request.user,
                preview_entries,
            )

            messages.success(
                request,
                f"Successfully saved {saved_count} timetable classes!"
            )

            return redirect("timetable")

        except Exception as exc:

            preview_error = str(exc)
            preview_upload_id = upload.id
            extracted = upload.extracted_text

            messages.error(
                request,
                f"Timetable could not be saved: {exc}"
            )

    saved_attendance = ClassAttendance.objects.filter(
        student=request.user
    ).select_related(
        "subject",
        "timetable_entry",
        "extra_class",
    ).order_by(
        "-date",
        "timetable_entry__period",
    )

    return render(
        request,
        "academics/timetable.html",
        {
            "semester": semester,
            "semester_form": semester_form,
            "form": upload_form,
            "uploads": uploads,
            "entries": entries,
            "extracted": extracted,
            "preview_entries": preview_entries,
            "preview_upload_id": preview_upload_id,
            "preview_error": preview_error,
            "saved_attendance": saved_attendance,
        },
    )


# ==================================================
# STUDY RESOURCES
# ==================================================

@login_required
def resources(request):

    form = ResourceForm(
        request.POST or None,
        request.FILES or None,
        user=request.user,
    )

    if request.method == "POST" and form.is_valid():

        obj = form.save(commit=False)
        obj.student = request.user

        if obj.subject.student_id == request.user.id:

            obj.save()

            messages.success(
                request,
                "Resource uploaded successfully!"
            )

            return redirect("resources")

    items = StudyResource.objects.filter(
        student=request.user
    ).select_related("subject")

    return render(
        request,
        "academics/resources.html",
        {
            "form": form,
            "items": items,
        },
    )


# ==================================================
# SEMESTER SETTINGS
# ==================================================

@login_required
def semester_settings(request):

    semester = Semester.objects.filter(
        student=request.user
    ).order_by("-id").first()

    form = SemesterForm(
        request.POST or None,
        instance=semester,
    )

    if request.method == "POST" and form.is_valid():

        obj = form.save(commit=False)
        obj.student = request.user
        obj.save()

        messages.success(
            request,
            "Semester dates saved successfully!"
        )

        return redirect("semester_settings")

    return render(
        request,
        "academics/semester_settings.html",
        {
            "form": form,
            "semester": semester,
        },
    )


# ==================================================
# SWAP CLASS AND ADD EXTRA CLASS
# ==================================================

@login_required
def swap_class(request):

    action = (
        request.POST.get("action", "swap_class")
        if request.method == "POST"
        else ""
    )

    entry_id = (
        request.POST.get("entry_id")
        if request.method == "POST"
        else request.GET.get("entry_id")
    )

    selected_date_text = (
        request.POST.get("date")
        if request.method == "POST"
        else request.GET.get("date")
    )

    if not selected_date_text:

        messages.error(request, "Please select a date.")

        return redirect("attendance")

    try:
        selected_date = date.fromisoformat(selected_date_text)

    except (TypeError, ValueError):

        messages.error(request, "Please select a valid date.")

        return redirect("attendance")

    semester = Semester.objects.filter(
        student=request.user
    ).order_by("-id").first()

    if semester and not (
        semester.start_date <= selected_date <= semester.end_date
    ):

        messages.error(
            request,
            "The selected date is outside your semester dates."
        )

        return redirect("attendance")

    get_or_create_student_subject(
        request.user,
        "CN LAB",
    )

    subjects = Subject.objects.filter(
        student=request.user
    ).order_by("name")

    entry = None

    if entry_id:

        entry = get_object_or_404(
            TimetableEntry.objects.select_related("subject"),
            id=entry_id,
            student=request.user,
            is_active=True,
        )

        if entry.day != selected_date.strftime("%A"):

            messages.error(
                request,
                f"This class is scheduled on {entry.day}. "
                "Please select the correct date."
            )

            return redirect("attendance")

    # ADD EXTRA CLASS

    if request.method == "POST" and action == "add_extra_class":

        try:

            subject = get_object_or_404(
                Subject,
                id=request.POST.get("extra_subject"),
                student=request.user,
            )

            period = int(request.POST.get("extra_period"))

            start_time = time.fromisoformat(
                request.POST.get("extra_start_time")
            )

            end_time = time.fromisoformat(
                request.POST.get("extra_end_time")
            )

            if period < 1:
                raise ValueError("Period must be at least 1.")

            if end_time <= start_time:

                raise ValueError(
                    "End time must be later than start time."
                )

            extra_class = ExtraClass(
                student=request.user,
                subject=subject,
                date=selected_date,
                period=period,
                start_time=start_time,
                end_time=end_time,
            )

            extra_class.full_clean()
            extra_class.save()

            messages.success(
                request,
                f"Extra class for {subject.name} added successfully!"
            )

            return redirect(
                f"/swap-class/?date={selected_date.isoformat()}"
            )

        except (ValueError, TypeError, ValidationError) as exc:

            messages.error(request, str(exc))

    # MARK EXTRA CLASS ATTENDANCE

    if request.method == "POST" and action == "mark_extra_attendance":

        extra_class = get_object_or_404(
            ExtraClass,
            id=request.POST.get("extra_class_id"),
            student=request.user,
            date=selected_date,
        )

        status = request.POST.get("status")

        if status not in ["P", "A"]:

            messages.error(request, "Invalid attendance status.")

        else:

            ClassAttendance.objects.update_or_create(
                student=request.user,
                extra_class=extra_class,
                date=selected_date,
                defaults={
                    "timetable_entry": None,
                    "subject": extra_class.subject,
                    "status": status,
                }
            )

            # Create extra-class attendance notification
            Notification.objects.create(
                student=request.user,
                category="attendance",
                title="Attendance Updated",
                message=(
                    f"Your attendance for the extra class "
                    f"{extra_class.subject.name} on "
                    f"{selected_date.strftime('%d %B %Y')} "
                    f"was marked as "
                    f"{'Present' if status == 'P' else 'Absent'}."
                ),
            )

            messages.success(
                request,
                f"Attendance saved for {extra_class.subject.name}!"
            )

        return redirect(
            f"/swap-class/?date={selected_date.isoformat()}"
        )

    # SWAP EXISTING CLASS

    if request.method == "POST" and action == "swap_class":

        if not entry:

            messages.error(
                request,
                "Please select an existing class to swap."
            )

            return redirect("attendance")

        replacement_subject = get_object_or_404(
            Subject,
            id=request.POST.get("replacement_subject"),
            student=request.user,
        )

        if replacement_subject.id == entry.subject_id:

            messages.error(
                request,
                "Please choose a different subject."
            )

        else:

            ClassSwap.objects.update_or_create(
                student=request.user,
                timetable_entry=entry,
                date=selected_date,
                defaults={
                    "replacement_subject": replacement_subject
                },
            )

            ClassAttendance.objects.filter(
                student=request.user,
                timetable_entry=entry,
                date=selected_date,
            ).update(
                subject=replacement_subject
            )

            messages.success(
                request,
                f"{entry.subject.name} swapped with "
                f"{replacement_subject.name} successfully!"
            )

            return redirect(
                f"/swap-class/?entry_id={entry.id}"
                f"&date={selected_date.isoformat()}"
            )

    # EXISTING SWAP

    existing_swap = None

    if entry:

        existing_swap = ClassSwap.objects.filter(
            student=request.user,
            timetable_entry=entry,
            date=selected_date,
        ).select_related(
            "replacement_subject"
        ).first()

    # EXTRA CLASSES AND SAVED ATTENDANCE

    extra_classes = ExtraClass.objects.filter(
        student=request.user,
        date=selected_date,
    ).select_related(
        "subject"
    ).order_by("start_time")

    for extra in extra_classes:

        extra.attendance_record = ClassAttendance.objects.filter(
            student=request.user,
            extra_class=extra,
            date=selected_date,
        ).first()

    return render(
        request,
        "academics/swap_class.html",
        {
            "entry": entry,
            "selected_date": selected_date,
            "subjects": subjects,
            "existing_swap": existing_swap,
            "extra_classes": extra_classes,
        },
    )


# ==================================================
# SGPA CALCULATOR
# ==================================================

@login_required
def calculator(request):

    subjects = Subject.objects.filter(
        student=request.user,
        credits__gt=0,
    ).order_by("name")

    result = None

    if request.method == "POST":

        subject_ids = request.POST.getlist("subject_ids")
        points = request.POST.getlist("points")

        if len(subject_ids) != len(points) or not subject_ids:

            messages.error(
                request,
                "Please enter grade points for all subjects."
            )

        else:

            try:

                selected_subjects = list(
                    subjects.filter(id__in=subject_ids)
                )

                if len(selected_subjects) != len(subject_ids):
                    raise ValueError("Invalid subject selection.")

                if len(set(subject_ids)) != len(subject_ids):
                    raise ValueError("Duplicate subjects are not allowed.")

                if len(selected_subjects) != len(points):
                    raise ValueError("Please enter all grade points.")

                total_weighted_points = Decimal("0")
                total_credits = Decimal("0")

                for subject, point_text in zip(
                    selected_subjects,
                    points,
                ):

                    grade_point = Decimal(point_text)

                    if (
                        not grade_point.is_finite()
                        or grade_point < 0
                        or grade_point > 10
                    ):

                        raise ValueError(
                            "Grade points must be between 0 and 10."
                        )

                    credit = Decimal(str(subject.credits))

                    total_weighted_points += credit * grade_point
                    total_credits += credit

                if total_credits <= 0:

                    raise ValueError(
                        "Total credits must be greater than zero."
                    )

                result = round(
                    total_weighted_points / total_credits,
                    2,
                )

            except (
                ValueError,
                InvalidOperation,
                TypeError,
            ) as exc:

                messages.error(request, str(exc))

    return render(
        request,
        "academics/calculator.html",
        {
            "subjects": subjects,
            "result": result,
        },
    )


# ==================================================
# EDIT INTERNAL MARKS
# ==================================================

@login_required
def edit_mark(request, mark_id):

    mark = get_object_or_404(
        InternalMark,
        id=mark_id,
        student=request.user,
    )

    if request.method == "POST":

        form = InternalMarkForm(
            request.POST,
            user=request.user,
            instance=mark,
        )

        if form.is_valid():

            updated_mark = form.save()

            # Create notification when marks are edited
            Notification.objects.create(
                student=request.user,
                category="test_marks",
                title="Test Marks Updated",
                message=(
                    f"{updated_mark.assessment} marks for "
                    f"{updated_mark.subject.name} "
                    f"have been updated to "
                    f"{updated_mark.marks_obtained}/"
                    f"{updated_mark.maximum_marks}."
                ),
            )

            messages.success(
                request,
                "Internal marks updated successfully!"
            )

            return redirect("marks")

    else:

        form = InternalMarkForm(
            user=request.user,
            instance=mark,
        )

    return render(
        request,
        "academics/edit_mark.html",
        {
            "form": form,
            "mark": mark,
        },
    )


# ==================================================
# DELETE INTERNAL MARK
# ==================================================

@login_required
@require_POST
def delete_mark(request, mark_id):

    mark = get_object_or_404(
        InternalMark,
        id=mark_id,
        student=request.user,
    )

    subject_name = mark.subject.name
    assessment = mark.assessment

    mark.delete()

    messages.success(
        request,
        f"{assessment} marks for {subject_name} deleted successfully!"
    )

    return redirect("marks")


# ==================================================
# GENERATE WINDOWS HELPER UPLOAD TOKEN
# ==================================================

@login_required
def generate_upload_token(request):

    token = secrets.token_urlsafe(32)

    AcadlyUploadToken.objects.create(
        student=request.user,
        token=token,
        expires_at=timezone.now() + timedelta(minutes=10),
    )

    return JsonResponse({
        "token": token,
        "expires_in": 600,
    })


# ==================================================
# WINDOWS HELPER - UPLOAD STUDY RESOURCE
# ==================================================

@csrf_exempt
@require_POST
def helper_upload_resource(request):

    token_value = request.POST.get("token")

    token_obj = AcadlyUploadToken.objects.filter(
        token=token_value,
        used=False,
        expires_at__gt=timezone.now(),
    ).select_related("student").first()

    if not token_obj:

        return JsonResponse(
            {"error": "Invalid or expired upload token."},
            status=401,
        )

    subject_name = request.POST.get("subject_name")
    category = request.POST.get("category")
    uploaded_file = request.FILES.get("file")

    if not subject_name or not category or not uploaded_file:

        return JsonResponse(
            {"error": "Subject, category and file are required."},
            status=400,
        )

    subject = Subject.objects.filter(
        name__iexact=subject_name.strip(),
        student=token_obj.student,
    ).order_by("id").first()

    if not subject:

        return JsonResponse(
            {"error": "Invalid subject."},
            status=400,
        )

    valid_categories = dict(StudyResource.CATEGORIES)

    if category not in valid_categories:

        return JsonResponse(
            {"error": "Invalid resource category."},
            status=400,
        )

    resource = StudyResource.objects.create(
        student=token_obj.student,
        subject=subject,
        category=category,
        file=uploaded_file,
    )

    token_obj.used = True
    token_obj.save(update_fields=["used"])

    return JsonResponse({
        "message": "Resource uploaded successfully!",
        "resource_id": resource.id,
        "filename": uploaded_file.name,
    })



import secrets
import re

from datetime import timedelta, date, time
from math import ceil
from decimal import Decimal, InvalidOperation

from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.core.exceptions import ValidationError
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Avg
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.http import HttpResponse
from django.contrib.staticfiles import finders

from .models import (
    StudentProfile,
    Subject,
    AttendanceRecord,
    ClassAttendance,
    InternalMark,
    StudyResource,
    TimetableUpload,
    TimetableEntry,
    Semester,
    ClassSwap,
    ExtraClass,
    AcadlyUploadToken,
    Notification,
)

from .forms import (
    RegistrationForm,
    SubjectForm,
    AttendanceForm,
    InternalMarkForm,
    ResourceForm,
    TimetableForm,
    TimetableEntryForm,
    SemesterForm,
    ClassSwapForm,
)

from .ocr import extract_timetable_text


# ==================================================
# SUBJECT DETAILS
# ==================================================

RIT_SUBJECTS = {
    "SEPM": "Software Engineering & Project Management",
    "CN": "Computer Networks",
    "CN LAB": "Computer Networks Laboratory",
    "TOC": "Theory of Computation",
    "DV LAB": "Data Visualization Laboratory",
    "DSS": "Distributed Systems",
    "MP": "Mini Project",
    "RM": "Research Methodology and IPR",
    "EWS": "Environmental Studies and E-Waste Management",
    "PE": "Physical Education",
}
# ==================================================
# SUBJECT CREDITS
# ==================================================

SUBJECT_CREDITS = {
    "SEPM": 4,
    "CN": 4,
    "CN LAB": 0,
    "TOC": 4,
    "DV LAB": 1,
    "DSS": 3,
    "MP": 1,
    "RM": 3,
    "EWS": 1,
    "PE": 0,
}


# ==================================================
# BATCH NORMALIZATION
# ==================================================

def normalize_batch(value):

    value = str(value).strip().upper().replace(" ", "")

    if value in ["B1", "BATCH1", "1"]:
        return "Batch 1"

    if value in ["B2", "BATCH2", "2"]:
        return "Batch 2"

    return ""


# ==================================================
# SAFE SUBJECT CREATION AND LOOKUP
# ==================================================

def get_or_create_student_subject(user, code):

    if code not in RIT_SUBJECTS:
        raise ValueError(f"Unknown subject code: {code}")

    subject_name = RIT_SUBJECTS[code]
    credits = SUBJECT_CREDITS.get(code, 0)

    subject = Subject.objects.filter(
        student=user,
        name__iexact=subject_name,
    ).order_by("id").first()

    if subject is None:

        subject = Subject.objects.filter(
            student=user,
            code__iexact=code,
        ).order_by("id").first()

    if subject is None:

        return Subject.objects.create(
            student=user,
            name=subject_name,
            code=code,
            credits=credits,
        )

    updated = False

    if subject.name != subject_name:
        subject.name = subject_name
        updated = True

    if subject.code != code:
        subject.code = code
        updated = True

    if subject.credits != credits:
        subject.credits = credits
        updated = True

    if updated:
        subject.save()

    return subject


# ==================================================
# SUBJECT RECOGNITION
# ==================================================

def save_recognised_subjects(user, extracted_text):

    text = extracted_text.upper()

    for code in RIT_SUBJECTS:

        if code == "CN":
            pattern = r"\bCN\b(?![\s-]*LAB\b)"

        elif code == "CN LAB":
            pattern = r"\bCN[\s-]*LAB\b"

        elif code == "DV LAB":
            pattern = r"\bDV[\s-]*LAB\b"

        else:
            pattern = rf"\b{re.escape(code)}\b"

        if re.search(pattern, text):

            get_or_create_student_subject(
                user,
                code,
            )


# ==================================================
# SUBJECT TYPE HELPERS
# ==================================================

def is_mini_project(subject):

    code = (subject.code or "").upper().replace(" ", "")
    name = (subject.name or "").upper()

    return code == "MP" or "MINI PROJECT" in name


def get_lab_maximum(subject):

    code = (subject.code or "").upper().replace(" ", "")
    name = (subject.name or "").upper()

    if (
        code == "DVLAB"
        or "DATA VISUALIZATION LABORATORY" in name
    ):
        return 50

    if (
        code == "CNLAB"
        or "COMPUTER NETWORKS LABORATORY" in name
    ):
        return 25

    return None


# ==================================================
# ATTENDANCE CALCULATION
# ==================================================

def calculate_attendance(records):

    total = len(records)

    attended = sum(
        1 for record in records
        if record.status == "P"
    )

    percentage = (
        round((attended / total) * 100, 2)
        if total else 0
    )

    if percentage >= 85:
        classes_needed = 0
    else:
        required = (0.85 * total - attended) / 0.15
        classes_needed = max(0, ceil(required))

    return {
        "attended": attended,
        "total": total,
        "percentage": percentage,
        "safe": percentage >= 85,
        "classes_needed": classes_needed,
        "alert": percentage < 75,
    }


# ==================================================
# DASHBOARD
# ==================================================

@login_required
def dashboard(request):

    subjects = Subject.objects.filter(
        student=request.user
    )

    attendance = []

    for subject in subjects:

        records = list(
            ClassAttendance.objects.filter(
                student=request.user,
                subject=subject,
            )
        )

        attendance.append({
            "subject": subject,
            **calculate_attendance(records),
        })

    marks_avg = InternalMark.objects.filter(
        student=request.user
    ).aggregate(
        v=Avg("marks_obtained")
    )["v"]

    profile = getattr(
        request.user,
        "studentprofile",
        None,
    )

    semester = Semester.objects.filter(
        student=request.user
    ).order_by("-id").first()

    return render(
        request,
        "academics/dashboard.html",
        {
            "subjects": subjects,
            "attendance": attendance,
            "marks_avg": (
                round(marks_avg, 1)
                if marks_avg is not None else None
            ),
            "profile": profile,
            "semester": semester,
        },
    )


# ==================================================
# REGISTRATION
# ==================================================

def register(request):

    if request.method == "POST":

        form = RegistrationForm(request.POST)

        if form.is_valid():

            user = form.save()

            StudentProfile.objects.create(
                user=user,
                usn=form.cleaned_data["usn"],
                phone=form.cleaned_data["phone"],
                batch=form.cleaned_data["batch"],
            )

            login(request, user)

            messages.success(
                request,
                "Your Acadly account has been created successfully!"
            )

            return redirect("dashboard")

    else:
        form = RegistrationForm()

    return render(
        request,
        "registration/register.html",
        {"form": form},
    )


# ==================================================
# ATTENDANCE
# ==================================================

@login_required
def attendance_page(request):

    today = timezone.localdate()

    selected_date_text = (
        request.POST.get("date")
        if request.method == "POST"
        else request.GET.get("date")
    )

    try:

        selected_date = (
            date.fromisoformat(selected_date_text)
            if selected_date_text
            else today
        )

    except (TypeError, ValueError):

        messages.error(request, "Please select a valid date.")

        return redirect("attendance")

    selected_day = selected_date.strftime("%A")

    profile = getattr(
        request.user,
        "studentprofile",
        None,
    )

    batch = normalize_batch(
        profile.batch if profile else ""
    )

    semester = Semester.objects.filter(
        student=request.user
    ).order_by("-id").first()

    semester_active = (
        semester is None
        or semester.start_date <= selected_date <= semester.end_date
    )

    if request.method == "POST":

        if not semester_active:

            messages.error(
                request,
                "The selected date is outside your configured semester dates.",
            )

            return redirect(
                f"/attendance/?date={selected_date.isoformat()}"
            )

        entry_id = request.POST.get("entry_id")
        status = request.POST.get("status")

        if status not in ["P", "A"]:

            messages.error(request, "Invalid attendance status.")

            return redirect(
                f"/attendance/?date={selected_date.isoformat()}"
            )

        entry = get_object_or_404(
            TimetableEntry,
            id=entry_id,
            student=request.user,
            batch=batch,
            day=selected_day,
            is_active=True,
        )

        swap = ClassSwap.objects.filter(
            student=request.user,
            timetable_entry=entry,
            date=selected_date,
        ).select_related(
            "replacement_subject"
        ).first()

        actual_subject = (
            swap.replacement_subject
            if swap else entry.subject
        )

        ClassAttendance.objects.update_or_create(
            student=request.user,
            timetable_entry=entry,
            date=selected_date,
            defaults={
                "subject": actual_subject,
                "status": status,
            },
        )

        # Create attendance notification
        Notification.objects.create(
            student=request.user,
            category="attendance",
            title="Attendance Updated",
            message=(
                f"Your attendance for {actual_subject.name} "
                f"on {selected_date.strftime('%d %B %Y')} "
                f"was marked as "
                f"{'Present' if status == 'P' else 'Absent'}."
            ),
        )

        messages.success(
            request,
            "Attendance saved successfully!"
        )

        return redirect(
            f"/attendance/?date={selected_date.isoformat()}"
        )

    today_classes = []

    if batch and semester_active:

        today_classes = list(
            TimetableEntry.objects.filter(
                student=request.user,
                batch=batch,
                day=selected_day,
                is_active=True,
            ).select_related(
                "subject"
            ).order_by("period")
        )

    for entry in today_classes:

        entry.swap = ClassSwap.objects.filter(
            student=request.user,
            timetable_entry=entry,
            date=selected_date,
        ).select_related(
            "replacement_subject"
        ).first()

        entry.actual_subject = (
            entry.swap.replacement_subject
            if entry.swap else entry.subject
        )

        entry.attendance_record = ClassAttendance.objects.filter(
            student=request.user,
            timetable_entry=entry,
            date=selected_date,
        ).first()

    rows = []

    for subject in Subject.objects.filter(
        student=request.user
    ):

        records = list(
            ClassAttendance.objects.filter(
                student=request.user,
                subject=subject,
            )
        )

        if records:

            rows.append({
                "subject": subject,
                **calculate_attendance(records),
            })

    return render(
        request,
        "academics/attendance.html",
        {
            "today": selected_date,
            "today_name": selected_day,
            "selected_date": selected_date,
            "today_classes": today_classes,
            "batch": batch,
            "rows": rows,
            "semester_active": semester_active,
        },
    )


# ==================================================
# SUBJECTS
# ==================================================

@login_required
def subjects(request):

    form = SubjectForm(request.POST or None)

    if request.method == "POST" and form.is_valid():

        obj = form.save(commit=False)
        obj.student = request.user
        obj.save()

        messages.success(
            request,
            "Subject saved successfully!"
        )

        return redirect("dashboard")

    return render(
        request,
        "academics/subjects.html",
        {
            "form": form,
            "subjects": Subject.objects.filter(
                student=request.user
            ),
        },
    )


# ==================================================
# DELETE SUBJECT
# ==================================================

@login_required
@require_POST
def delete_subject(request, subject_id):

    subject = get_object_or_404(
        Subject,
        id=subject_id,
        student=request.user,
    )

    subject_name = subject.name

    with transaction.atomic():
        subject.delete()

    messages.success(
        request,
        f"{subject_name} and its linked records have been deleted successfully!"
    )

    return redirect("subjects")


# ==================================================
# INTERNAL MARKS
# ==================================================

@login_required
def marks(request):

    if request.method == "POST":

        subject = get_object_or_404(
            Subject,
            id=request.POST.get("subject_id"),
            student=request.user,
        )

        is_project = is_mini_project(subject)
        lab_maximum = get_lab_maximum(subject)

        assessment = request.POST.get(
            "assessment", ""
        ).strip()

        assessment_aliases = {
            "I1": "Internal 1",
            "I2": "Internal 2",
            "Internal 1": "Internal 1",
            "Internal 2": "Internal 2",
            "Lab": "Lab",
            "Mini Project": "Mini Project",
        }

        assessment = assessment_aliases.get(assessment)

        if is_project:

            maximum = 100

            if assessment != "Mini Project":

                messages.error(
                    request,
                    "Invalid Mini Project assessment."
                )

                return redirect("marks")

        elif lab_maximum is not None:

            maximum = lab_maximum

            if assessment != "Lab":

                messages.error(
                    request,
                    "Invalid laboratory assessment."
                )

                return redirect("marks")

        else:

            maximum = 25

            if assessment not in ["Internal 1", "Internal 2"]:

                messages.error(
                    request,
                    "Invalid internal assessment."
                )

                return redirect("marks")

        try:

            marks_text = request.POST.get(
                "marks_obtained", ""
            ).strip()

            if not marks_text:
                raise ValueError("Please enter the marks.")

            marks_obtained = Decimal(marks_text)

            if not marks_obtained.is_finite():
                raise InvalidOperation

            if marks_obtained < 0 or marks_obtained > maximum:

                raise ValueError(
                    f"Marks must be between 0 and {maximum}."
                )

            mark_id = request.POST.get("mark_id")

            if mark_id:

                mark = get_object_or_404(
                    InternalMark,
                    id=mark_id,
                    student=request.user,
                    subject=subject,
                    assessment=assessment,
                )

            else:

                mark, created = InternalMark.objects.get_or_create(
                    student=request.user,
                    subject=subject,
                    assessment=assessment,
                    defaults={
                        "marks_obtained": marks_obtained,
                        "maximum_marks": maximum,
                    },
                )

            mark.marks_obtained = marks_obtained
            mark.maximum_marks = maximum

            mark.full_clean()
            mark.save()

            # Create test marks notification
            Notification.objects.create(
                student=request.user,
                category="test_marks",
                title="Test Marks Updated",
                message=(
                    f"{assessment} marks for {subject.name} "
                    f"have been saved: "
                    f"{marks_obtained}/{maximum}."
                ),
            )

            messages.success(
                request,
                f"{assessment} marks saved successfully for {subject.name}!",
            )

        except (
            InvalidOperation,
            ValueError,
            TypeError,
            ValidationError,
        ) as exc:

            messages.error(
                request,
                str(exc) or "Please enter valid marks."
            )

        return redirect("marks")

    subject_rows = []

    subjects_list = Subject.objects.filter(
        student=request.user
    ).order_by("name")

    for subject in subjects_list:

        if is_mini_project(subject):

            project_mark = InternalMark.objects.filter(
                student=request.user,
                subject=subject,
                assessment="Mini Project",
            ).first()

            subject_rows.append({
                "subject": subject,
                "is_mini_project": True,
                "is_lab": False,
                "maximum": 100,
                "project_mark": project_mark,
            })

        elif get_lab_maximum(subject) is not None:

            maximum = get_lab_maximum(subject)

            lab_mark = InternalMark.objects.filter(
                student=request.user,
                subject=subject,
                assessment="Lab",
            ).first()

            subject_rows.append({
                "subject": subject,
                "is_mini_project": False,
                "is_lab": True,
                "maximum": maximum,
                "lab_mark": lab_mark,
            })

        else:

            internal1 = InternalMark.objects.filter(
                student=request.user,
                subject=subject,
                assessment="Internal 1",
            ).first()

            internal2 = InternalMark.objects.filter(
                student=request.user,
                subject=subject,
                assessment="Internal 2",
            ).first()

            total = None
            average = None
            low_average = False

            if internal1 and internal2:

                total = (
                    internal1.marks_obtained
                    + internal2.marks_obtained
                )

                average = total / 2
                low_average = average <= 10

            subject_rows.append({
                "subject": subject,
                "is_mini_project": False,
                "is_lab": False,
                "internal1": internal1,
                "internal2": internal2,
                "total": total,
                "average": average,
                "low_average": low_average,
            })

    return render(
        request,
        "academics/marks.html",
        {"subject_rows": subject_rows},
    )


# ==================================================
# TIMETABLE CONFIGURATION
# ==================================================

TIMETABLE_SCHEDULE = {

    "Monday": [
        ("DSS", 1, time(9, 0), time(10, 0), "ALL"),
        ("RM", 2, time(10, 0), time(11, 0), "ALL"),
        ("SEPM", 3, time(11, 15), time(12, 15), "ALL"),
        ("EWS", 4, time(12, 15), time(13, 15), "ALL"),
        ("CN LAB", 5, time(14, 5), time(16, 5), "ALL"),
    ],

    "Tuesday": [
        ("CN", 1, time(9, 0), time(10, 0), "ALL"),
        ("SEPM", 2, time(10, 0), time(11, 0), "ALL"),
        ("TOC", 3, time(11, 15), time(12, 15), "ALL"),
        ("EWS", 4, time(12, 15), time(13, 15), "ALL"),
        ("MP", 5, time(14, 5), time(16, 5), "Batch 2"),
        ("DV LAB", 5, time(14, 5), time(16, 5), "Batch 1"),
    ],

    "Wednesday": [
        ("TOC", 1, time(9, 0), time(10, 0), "ALL"),
        ("RM", 2, time(10, 0), time(11, 0), "ALL"),
        ("CN", 3, time(11, 15), time(12, 15), "ALL"),
        ("DSS", 4, time(12, 15), time(13, 15), "ALL"),
    ],

    "Thursday": [
        ("SEPM", 1, time(9, 0), time(10, 0), "ALL"),
        ("DSS", 2, time(10, 0), time(11, 0), "ALL"),
        ("RM", 3, time(11, 15), time(12, 15), "ALL"),
        ("TOC", 4, time(12, 15), time(13, 15), "ALL"),
        ("MP", 5, time(14, 5), time(16, 5), "ALL"),
    ],

    "Friday": [
        ("RM", 1, time(9, 0), time(10, 0), "ALL"),
        ("TOC", 2, time(10, 0), time(11, 0), "ALL"),
        ("CN", 3, time(11, 15), time(12, 15), "ALL"),
        ("DV LAB", 5, time(14, 5), time(16, 5), "Batch 2"),
        ("MP", 5, time(14, 5), time(16, 5), "Batch 1"),
    ],

    "Saturday": [
        ("RM", 1, time(9, 0), time(10, 0), "ALL"),
        ("TOC", 2, time(10, 0), time(11, 0), "ALL"),
        ("SEPM", 3, time(11, 15), time(12, 15), "ALL"),
        ("CN", 4, time(12, 15), time(13, 15), "ALL"),
        ("PE", 5, time(14, 5), time(16, 5), "ALL"),
    ],
}


# ==================================================
# BUILD TIMETABLE PREVIEW
# ==================================================

def build_timetable_preview(user):

    profile = get_object_or_404(
        StudentProfile,
        user=user,
    )

    batch = normalize_batch(profile.batch)

    if not batch:

        raise ValueError(
            "Your registered batch is invalid. Please update your profile."
        )

    preview = []

    for day, classes in TIMETABLE_SCHEDULE.items():

        for code, period, start, end, assigned_batch in classes:

            if assigned_batch not in ["ALL", batch]:
                continue

            subject_name = RIT_SUBJECTS[code]

            preview.append({
                "code": code,
                "day": day,
                "period": period,
                "start_time": start.strftime("%I:%M %p"),
                "end_time": end.strftime("%I:%M %p"),
                "subject": subject_name,
                "batch": batch,
                "start_time_value": start,
                "end_time_value": end,
            })

    return preview


# ==================================================
# SAVE CONFIRMED TIMETABLE
# ==================================================

@transaction.atomic
def save_confirmed_timetable(user, preview):

    subject_objects = {}

    for code in RIT_SUBJECTS:

        subject_objects[code] = get_or_create_student_subject(
            user,
            code,
        )

    TimetableEntry.objects.filter(
        student=user,
        is_active=True,
    ).update(is_active=False)

    new_entries = []

    for item in preview:

        new_entries.append(
            TimetableEntry(
                student=user,
                subject=subject_objects[item["code"]],
                batch=item["batch"],
                day=item["day"],
                period=item["period"],
                start_time=item["start_time_value"],
                end_time=item["end_time_value"],
                is_active=True,
            )
        )

    TimetableEntry.objects.bulk_create(new_entries)

    return len(new_entries)


# ==================================================
# TIMETABLE UPLOAD, PREVIEW AND CONFIRMATION
# ==================================================


@login_required
def timetable(request):

    # ---------------------------------
    # SEMESTER SETTINGS
    # ---------------------------------

    semester = Semester.objects.filter(
        student=request.user
    ).order_by("-id").first()

    semester_form = SemesterForm(instance=semester)

    # ---------------------------------
    # TIMETABLE UPLOAD FORM
    # ---------------------------------

    upload_form = TimetableForm()

    extracted = ""
    preview_entries = []
    preview_upload_id = None
    preview_error = None

    uploads = TimetableUpload.objects.filter(
        student=request.user
    ).order_by("-uploaded_at")

    entries = TimetableEntry.objects.filter(
        student=request.user,
        is_active=True,
    ).select_related(
        "subject"
    ).order_by(
        "day",
        "period",
    )

    # ---------------------------------
    # SAVE SEMESTER SETTINGS
    # ---------------------------------

    if request.method == "POST" and "save_semester_settings" in request.POST:

        semester_form = SemesterForm(
            request.POST,
            instance=semester,
        )

        if semester_form.is_valid():

            semester_obj = semester_form.save(commit=False)
            semester_obj.student = request.user
            semester_obj.save()

            messages.success(
                request,
                "Semester settings saved successfully!"
            )

            return redirect("timetable")

    # ---------------------------------
    # UPLOAD TIMETABLE
    # ---------------------------------

    elif request.method == "POST" and "upload_timetable" in request.POST:

        upload_form = TimetableForm(
            request.POST,
            request.FILES,
        )

        if upload_form.is_valid():

            upload = upload_form.save(commit=False)
            upload.student = request.user
            upload.save()

            try:

                extracted = extract_timetable_text(upload.file)

                upload.extracted_text = extracted
                upload.save(update_fields=["extracted_text"])

                save_recognised_subjects(
                    request.user,
                    extracted,
                )

                preview_entries = build_timetable_preview(
                    request.user
                )

                preview_upload_id = upload.id

                messages.success(
                    request,
                    "Timetable uploaded. Please verify the preview.",
                )

            except Exception as exc:

                preview_error = str(exc)

                messages.error(
                    request,
                    f"Could not process timetable: {exc}",
                )

            uploads = TimetableUpload.objects.filter(
                student=request.user
            ).order_by("-uploaded_at")

            entries = TimetableEntry.objects.filter(
                student=request.user,
                is_active=True,
            ).select_related(
                "subject"
            ).order_by(
                "day",
                "period",
            )

    # ---------------------------------
    # CONFIRM TIMETABLE
    # ---------------------------------

    elif request.method == "POST" and "confirm_timetable" in request.POST:

        upload_id = request.POST.get("upload_id")

        upload = get_object_or_404(
            TimetableUpload,
            id=upload_id,
            student=request.user,
        )

        try:

            if not upload.extracted_text.strip():

                raise ValueError(
                    "No extracted timetable text is available."
                )

            preview_entries = build_timetable_preview(
                request.user
            )

            saved_count = save_confirmed_timetable(
                request.user,
                preview_entries,
            )

            messages.success(
                request,
                f"Successfully saved {saved_count} timetable classes!",
            )

            return redirect("timetable")

        except Exception as exc:

            preview_error = str(exc)

            messages.error(
                request,
                f"Timetable could not be saved: {exc}",
            )

            preview_upload_id = upload.id
            extracted = upload.extracted_text

    # ---------------------------------
    # ATTENDANCE HISTORY
    # ---------------------------------

    saved_attendance = ClassAttendance.objects.filter(
        student=request.user
    ).select_related(
        "subject",
        "timetable_entry",
        "extra_class",
    ).order_by(
        "-date",
        "timetable_entry__period",
    )

    # ---------------------------------
    # RENDER PAGE
    # ---------------------------------

    return render(
        request,
        "academics/timetable.html",
        {
            "form": upload_form,
            "semester_form": semester_form,
            "semester": semester,
            "uploads": uploads,
            "entries": entries,
            "extracted": extracted,
            "preview_entries": preview_entries,
            "preview_upload_id": preview_upload_id,
            "preview_error": preview_error,
            "saved_attendance": saved_attendance,
        },
    )

# ==================================================
# STUDY RESOURCES
# ==================================================

@login_required
def resources(request):

    form = ResourceForm(
        request.POST or None,
        request.FILES or None,
        user=request.user,
    )

    if request.method == "POST" and form.is_valid():

        obj = form.save(commit=False)
        obj.student = request.user

        if obj.subject.student_id == request.user.id:

            obj.save()

            messages.success(
                request,
                "Resource uploaded successfully!"
            )

            return redirect("resources")

    items = StudyResource.objects.filter(
        student=request.user
    ).select_related("subject")

    return render(
        request,
        "academics/resources.html",
        {
            "form": form,
            "items": items,
        },
    )


# ==================================================
# SEMESTER SETTINGS
# ==================================================

@login_required
def semester_settings(request):

    semester = Semester.objects.filter(
        student=request.user
    ).order_by("-id").first()

    form = SemesterForm(
        request.POST or None,
        instance=semester,
    )

    if request.method == "POST" and form.is_valid():

        obj = form.save(commit=False)
        obj.student = request.user
        obj.save()

        messages.success(
            request,
            "Semester dates saved successfully!"
        )

        return redirect("semester_settings")

    return render(
        request,
        "academics/semester_settings.html",
        {
            "form": form,
            "semester": semester,
        },
    )


# ==================================================
# SWAP CLASS AND ADD EXTRA CLASS
# ==================================================

@login_required
def swap_class(request):

    action = (
        request.POST.get("action", "swap_class")
        if request.method == "POST"
        else ""
    )

    entry_id = (
        request.POST.get("entry_id")
        if request.method == "POST"
        else request.GET.get("entry_id")
    )

    selected_date_text = (
        request.POST.get("date")
        if request.method == "POST"
        else request.GET.get("date")
    )

    if not selected_date_text:

        messages.error(request, "Please select a date.")

        return redirect("attendance")

    try:
        selected_date = date.fromisoformat(selected_date_text)

    except (TypeError, ValueError):

        messages.error(request, "Please select a valid date.")

        return redirect("attendance")

    semester = Semester.objects.filter(
        student=request.user
    ).order_by("-id").first()

    if semester and not (
        semester.start_date <= selected_date <= semester.end_date
    ):

        messages.error(
            request,
            "The selected date is outside your semester dates."
        )

        return redirect("attendance")

    get_or_create_student_subject(
        request.user,
        "CN LAB",
    )

    subjects = Subject.objects.filter(
        student=request.user
    ).order_by("name")

    entry = None

    if entry_id:

        entry = get_object_or_404(
            TimetableEntry.objects.select_related("subject"),
            id=entry_id,
            student=request.user,
            is_active=True,
        )

        if entry.day != selected_date.strftime("%A"):

            messages.error(
                request,
                f"This class is scheduled on {entry.day}. "
                "Please select the correct date."
            )

            return redirect("attendance")

    # ADD EXTRA CLASS

    if request.method == "POST" and action == "add_extra_class":

        try:

            subject = get_object_or_404(
                Subject,
                id=request.POST.get("extra_subject"),
                student=request.user,
            )

            period = int(request.POST.get("extra_period"))

            start_time = time.fromisoformat(
                request.POST.get("extra_start_time")
            )

            end_time = time.fromisoformat(
                request.POST.get("extra_end_time")
            )

            if period < 1:
                raise ValueError("Period must be at least 1.")

            if end_time <= start_time:

                raise ValueError(
                    "End time must be later than start time."
                )

            extra_class = ExtraClass(
                student=request.user,
                subject=subject,
                date=selected_date,
                period=period,
                start_time=start_time,
                end_time=end_time,
            )

            extra_class.full_clean()
            extra_class.save()

            messages.success(
                request,
                f"Extra class for {subject.name} added successfully!"
            )

            return redirect(
                f"/swap-class/?date={selected_date.isoformat()}"
            )

        except (ValueError, TypeError, ValidationError) as exc:

            messages.error(request, str(exc))

    # MARK EXTRA CLASS ATTENDANCE

    if request.method == "POST" and action == "mark_extra_attendance":

        extra_class = get_object_or_404(
            ExtraClass,
            id=request.POST.get("extra_class_id"),
            student=request.user,
            date=selected_date,
        )

        status = request.POST.get("status")

        if status not in ["P", "A"]:

            messages.error(request, "Invalid attendance status.")

        else:

            ClassAttendance.objects.update_or_create(
                student=request.user,
                extra_class=extra_class,
                date=selected_date,
                defaults={
                    "timetable_entry": None,
                    "subject": extra_class.subject,
                    "status": status,
                }
            )

            # Create extra-class attendance notification
            Notification.objects.create(
                student=request.user,
                category="attendance",
                title="Attendance Updated",
                message=(
                    f"Your attendance for the extra class "
                    f"{extra_class.subject.name} on "
                    f"{selected_date.strftime('%d %B %Y')} "
                    f"was marked as "
                    f"{'Present' if status == 'P' else 'Absent'}."
                ),
            )

            messages.success(
                request,
                f"Attendance saved for {extra_class.subject.name}!"
            )

        return redirect(
            f"/swap-class/?date={selected_date.isoformat()}"
        )

    # SWAP EXISTING CLASS

    if request.method == "POST" and action == "swap_class":

        if not entry:

            messages.error(
                request,
                "Please select an existing class to swap."
            )

            return redirect("attendance")

        replacement_subject = get_object_or_404(
            Subject,
            id=request.POST.get("replacement_subject"),
            student=request.user,
        )

        if replacement_subject.id == entry.subject_id:

            messages.error(
                request,
                "Please choose a different subject."
            )

        else:

            ClassSwap.objects.update_or_create(
                student=request.user,
                timetable_entry=entry,
                date=selected_date,
                defaults={
                    "replacement_subject": replacement_subject
                },
            )

            ClassAttendance.objects.filter(
                student=request.user,
                timetable_entry=entry,
                date=selected_date,
            ).update(
                subject=replacement_subject
            )

            messages.success(
                request,
                f"{entry.subject.name} swapped with "
                f"{replacement_subject.name} successfully!"
            )

            return redirect(
                f"/swap-class/?entry_id={entry.id}"
                f"&date={selected_date.isoformat()}"
            )

    # EXISTING SWAP

    existing_swap = None

    if entry:

        existing_swap = ClassSwap.objects.filter(
            student=request.user,
            timetable_entry=entry,
            date=selected_date,
        ).select_related(
            "replacement_subject"
        ).first()

    # EXTRA CLASSES AND SAVED ATTENDANCE

    extra_classes = ExtraClass.objects.filter(
        student=request.user,
        date=selected_date,
    ).select_related(
        "subject"
    ).order_by("start_time")

    for extra in extra_classes:

        extra.attendance_record = ClassAttendance.objects.filter(
            student=request.user,
            extra_class=extra,
            date=selected_date,
        ).first()

    return render(
        request,
        "academics/swap_class.html",
        {
            "entry": entry,
            "selected_date": selected_date,
            "subjects": subjects,
            "existing_swap": existing_swap,
            "extra_classes": extra_classes,
        },
    )


# ==================================================
# SGPA CALCULATOR
# ==================================================

@login_required
def calculator(request):

    subjects = Subject.objects.filter(
        student=request.user,
        credits__gt=0,
    ).order_by("name")

    result = None

    if request.method == "POST":

        subject_ids = request.POST.getlist("subject_ids")
        points = request.POST.getlist("points")

        if len(subject_ids) != len(points) or not subject_ids:

            messages.error(
                request,
                "Please enter grade points for all subjects."
            )

        else:

            try:

                selected_subjects = list(
                    subjects.filter(id__in=subject_ids)
                )

                if len(selected_subjects) != len(subject_ids):
                    raise ValueError("Invalid subject selection.")

                if len(set(subject_ids)) != len(subject_ids):
                    raise ValueError("Duplicate subjects are not allowed.")

                if len(selected_subjects) != len(points):
                    raise ValueError("Please enter all grade points.")

                total_weighted_points = Decimal("0")
                total_credits = Decimal("0")

                for subject, point_text in zip(
                    selected_subjects,
                    points,
                ):

                    grade_point = Decimal(point_text)

                    if (
                        not grade_point.is_finite()
                        or grade_point < 0
                        or grade_point > 10
                    ):

                        raise ValueError(
                            "Grade points must be between 0 and 10."
                        )

                    credit = Decimal(str(subject.credits))

                    total_weighted_points += credit * grade_point
                    total_credits += credit

                if total_credits <= 0:

                    raise ValueError(
                        "Total credits must be greater than zero."
                    )

                result = round(
                    total_weighted_points / total_credits,
                    2,
                )

            except (
                ValueError,
                InvalidOperation,
                TypeError,
            ) as exc:

                messages.error(request, str(exc))

    return render(
        request,
        "academics/calculator.html",
        {
            "subjects": subjects,
            "result": result,
        },
    )


# ==================================================
# EDIT INTERNAL MARKS
# ==================================================

@login_required
def edit_mark(request, mark_id):

    mark = get_object_or_404(
        InternalMark,
        id=mark_id,
        student=request.user,
    )

    if request.method == "POST":

        form = InternalMarkForm(
            request.POST,
            user=request.user,
            instance=mark,
        )

        if form.is_valid():

            updated_mark = form.save()

            # Create notification when marks are edited
            Notification.objects.create(
                student=request.user,
                category="test_marks",
                title="Test Marks Updated",
                message=(
                    f"{updated_mark.assessment} marks for "
                    f"{updated_mark.subject.name} "
                    f"have been updated to "
                    f"{updated_mark.marks_obtained}/"
                    f"{updated_mark.maximum_marks}."
                ),
            )

            messages.success(
                request,
                "Internal marks updated successfully!"
            )

            return redirect("marks")

    else:

        form = InternalMarkForm(
            user=request.user,
            instance=mark,
        )

    return render(
        request,
        "academics/edit_mark.html",
        {
            "form": form,
            "mark": mark,
        },
    )


# ==================================================
# DELETE INTERNAL MARK
# ==================================================

@login_required
@require_POST
def delete_mark(request, mark_id):

    mark = get_object_or_404(
        InternalMark,
        id=mark_id,
        student=request.user,
    )

    subject_name = mark.subject.name
    assessment = mark.assessment

    mark.delete()

    messages.success(
        request,
        f"{assessment} marks for {subject_name} deleted successfully!"
    )

    return redirect("marks")


# ==================================================
# GENERATE WINDOWS HELPER UPLOAD TOKEN
# ==================================================

@login_required
def generate_upload_token(request):

    token = secrets.token_urlsafe(32)

    AcadlyUploadToken.objects.create(
        student=request.user,
        token=token,
        expires_at=timezone.now() + timedelta(minutes=10),
    )

    return JsonResponse({
        "token": token,
        "expires_in": 600,
    })


# ==================================================
# WINDOWS HELPER - UPLOAD STUDY RESOURCE
# ==================================================

@csrf_exempt
@require_POST
def helper_upload_resource(request):

    token_value = request.POST.get("token")

    token_obj = AcadlyUploadToken.objects.filter(
        token=token_value,
        used=False,
        expires_at__gt=timezone.now(),
    ).select_related("student").first()

    if not token_obj:

        return JsonResponse(
            {"error": "Invalid or expired upload token."},
            status=401,
        )

    subject_name = request.POST.get("subject_name")
    category = request.POST.get("category")
    uploaded_file = request.FILES.get("file")

    if not subject_name or not category or not uploaded_file:

        return JsonResponse(
            {"error": "Subject, category and file are required."},
            status=400,
        )

    subject = Subject.objects.filter(
        name__iexact=subject_name.strip(),
        student=token_obj.student,
    ).order_by("id").first()

    if not subject:

        return JsonResponse(
            {"error": "Invalid subject."},
            status=400,
        )

    valid_categories = dict(StudyResource.CATEGORIES)

    if category not in valid_categories:

        return JsonResponse(
            {"error": "Invalid resource category."},
            status=400,
        )

    resource = StudyResource.objects.create(
        student=token_obj.student,
        subject=subject,
        category=category,
        file=uploaded_file,
    )

    token_obj.used = True
    token_obj.save(update_fields=["used"])

    return JsonResponse({
        "message": "Resource uploaded successfully!",
        "resource_id": resource.id,
        "filename": uploaded_file.name,
    })



# ==================================================
# DELETE TIMETABLE UPLOAD AND CLEAR ALL TIMETABLE DATA
# ==================================================

@login_required
@require_POST
def delete_timetable_upload(request, upload_id):

    get_object_or_404(
        TimetableUpload,
        id=upload_id,
        student=request.user,
    )

    with transaction.atomic():

        # Preserve attendance history
        ClassAttendance.objects.filter(
            student=request.user,
            timetable_entry__student=request.user,
        ).update(timetable_entry=None)

        # Remove swaps linked to timetable entries
        ClassSwap.objects.filter(
            student=request.user,
            timetable_entry__student=request.user,
        ).delete()

        # Delete all timetable entries
        TimetableEntry.objects.filter(
            student=request.user,
        ).delete()

        # Delete all uploaded timetable files
        uploads = TimetableUpload.objects.filter(
            student=request.user,
        )

        for item in uploads:
            if item.file:
                item.file.delete(save=False)

        uploads.delete()

    messages.success(
        request,
        "Timetable deleted successfully. Previous attendance records have been preserved."
    )

    return redirect("timetable")


# ==================================================
# CLEAR ALL TIMETABLE DATA
# ==================================================

@login_required
@require_POST
def clear_active_timetable(request):

    with transaction.atomic():

        ClassAttendance.objects.filter(
            student=request.user,
            timetable_entry__student=request.user,
        ).update(timetable_entry=None)

        ClassSwap.objects.filter(
            student=request.user,
            timetable_entry__student=request.user,
        ).delete()

        TimetableEntry.objects.filter(
            student=request.user,
        ).delete()

        uploads = TimetableUpload.objects.filter(
            student=request.user,
        )

        for item in uploads:
            if item.file:
                item.file.delete(save=False)

        uploads.delete()

    messages.success(
        request,
        "All timetable data cleared. Previous attendance records have been preserved."
    )

    return redirect("timetable")


# ==================================================
# ACADLY NOTIFICATION CENTRE
# ==================================================

@login_required
def notification_list(request):

    notifications = Notification.objects.filter(
        student=request.user
    )[:50]

    unread_count = Notification.objects.filter(
        student=request.user,
        is_read=False,
    ).count()

    data = [
        {
            "id": item.id,
            "category": item.category,
            "title": item.title,
            "message": item.message,
            "is_read": item.is_read,
            "created_at": timezone.localtime(
                item.created_at
            ).strftime("%d %b %Y, %I:%M %p"),
        }
        for item in notifications
    ]

    return JsonResponse({
        "notifications": data,
        "unread_count": unread_count,
    })


@login_required
@require_POST
def mark_notification_read(request, notification_id):

    notification = get_object_or_404(
        Notification,
        id=notification_id,
        student=request.user,
    )

    notification.is_read = True
    notification.save(update_fields=["is_read"])

    return JsonResponse({
        "success": True,
    })


@login_required
@require_POST
def mark_all_notifications_read(request):

    Notification.objects.filter(
        student=request.user,
        is_read=False,
    ).update(is_read=True)

    return JsonResponse({
        "success": True,
    })
def service_worker(request):
    worker_file = finders.find("service-worker.js")

    if not worker_file:
        return HttpResponse(
            "Service worker file not found",
            status=404
        )

    with open(worker_file, "r", encoding="utf-8") as file:
        script = file.read()

    response = HttpResponse(
        script,
        content_type="application/javascript"
    )

    response["Service-Worker-Allowed"] = "/"

    return response


# ==================================================
# ACADLY NOTIFICATION CENTRE
# ==================================================

@login_required
def notification_list(request):

    notifications = Notification.objects.filter(
        student=request.user
    )[:50]

    unread_count = Notification.objects.filter(
        student=request.user,
        is_read=False,
    ).count()

    data = [
        {
            "id": item.id,
            "category": item.category,
            "title": item.title,
            "message": item.message,
            "is_read": item.is_read,
            "created_at": timezone.localtime(
                item.created_at
            ).strftime("%d %b %Y, %I:%M %p"),
        }
        for item in notifications
    ]

    return JsonResponse({
        "notifications": data,
        "unread_count": unread_count,
    })


@login_required
@require_POST
def mark_notification_read(request, notification_id):

    notification = get_object_or_404(
        Notification,
        id=notification_id,
        student=request.user,
    )

    notification.is_read = True
    notification.save(update_fields=["is_read"])

    return JsonResponse({
        "success": True,
    })


@login_required
@require_POST
def mark_all_notifications_read(request):

    Notification.objects.filter(
        student=request.user,
        is_read=False,
    ).update(is_read=True)

    return JsonResponse({
        "success": True,
    })
def service_worker(request):
    worker_file = finders.find("service-worker.js")

    if not worker_file:
        return HttpResponse(
            "Service worker file not found",
            status=404
        )

    with open(worker_file, "r", encoding="utf-8") as file:
        script = file.read()

    response = HttpResponse(
        script,
        content_type="application/javascript"
    )

    response["Service-Worker-Allowed"] = "/"

    return response