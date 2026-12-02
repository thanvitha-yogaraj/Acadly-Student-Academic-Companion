
from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm

from .models import (
    StudentProfile,
    Subject,
    AttendanceRecord,
    InternalMark,
    StudyResource,
    TimetableUpload,
    TimetableEntry,
    Semester,
    ClassSwap,
)



class RegistrationForm(UserCreationForm):

    username = forms.CharField(
        max_length=150,
        label="Username / Student ID",
        help_text="Choose any unique username or ID."
    )

    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField()
    usn = forms.CharField(max_length=30)
    phone = forms.CharField(max_length=20)

    batch = forms.ChoiceField(
        choices=[
            ("Batch 1", "Batch 1"),
            ("Batch 2", "Batch 2"),
        ]
    )

    class Meta:
        model = User
        fields = (
            "username",
            "first_name",
            "last_name",
            "email",
            "usn",
            "phone",
            "batch",
            "password1",
            "password2",
        )

    def clean_username(self):
        username = self.cleaned_data["username"].strip()

        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(
                "This username is already taken. Choose another."
            )

        return username

    def clean_email(self):
        email = self.cleaned_data["email"]

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "This email is already registered."
            )

        return email

    def clean_usn(self):
        usn = self.cleaned_data["usn"].strip().upper()

        if StudentProfile.objects.filter(usn__iexact=usn).exists():
            raise forms.ValidationError(
                "This USN is already registered."
            )

        return usn



class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ["name", "code", "credits"]


class AttendanceForm(forms.ModelForm):
    class Meta:
        model = AttendanceRecord
        fields = ["subject", "date", "status"]

        widgets = {
            "date": forms.DateInput(attrs={"type": "date"})
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields["subject"].queryset = Subject.objects.filter(
                student=self.user
            )


class TimetableEntryForm(forms.ModelForm):
    class Meta:
        model = TimetableEntry
        fields = [
            "subject",
            "batch",
            "day",
            "period",
            "start_time",
            "end_time",
        ]

        widgets = {
            "start_time": forms.TimeInput(attrs={"type": "time"}),
            "end_time": forms.TimeInput(attrs={"type": "time"}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields["subject"].queryset = Subject.objects.filter(
                student=self.user
            )


class InternalMarkForm(forms.ModelForm):

    class Meta:
        model = InternalMark
        fields = [
            "subject",
            "assessment",
            "marks_obtained",
        ]

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields["subject"].queryset = Subject.objects.filter(
                student=self.user
            )

        self.fields["marks_obtained"].widget.attrs.update({
            "min": "0",
            "step": "0.5",
        })

        subject = self.instance.subject if self.instance.pk else None

        if subject:
            self.fields["marks_obtained"].widget.attrs["max"] = str(
                self.get_maximum(subject)
            )

    @staticmethod
    def get_maximum(subject):
        code = (subject.code or "").upper()
        name = subject.name.upper()

        if (
            code == "DV LAB"
            or "DATA VISUALIZATION LABORATORY" in name
        ):
            return 50

        return 25

    def clean(self):
        cleaned_data = super().clean()

        subject = cleaned_data.get("subject")
        marks = cleaned_data.get("marks_obtained")

        if subject:
            maximum = self.get_maximum(subject)

            if marks is not None and (
                marks < 0 or marks > maximum
            ):
                self.add_error(
                    "marks_obtained",
                    f"Marks must be between 0 and {maximum}.",
                )

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)

        instance.maximum_marks = self.get_maximum(
            instance.subject
        )

        if commit:
            instance.full_clean()
            instance.save()

        return instance



class SemesterForm(forms.ModelForm):

    semester_name = forms.ChoiceField(
        choices=[
            ("1st Semester", "1st Semester"),
            ("2nd Semester", "2nd Semester"),
            ("3rd Semester", "3rd Semester"),
            ("4th Semester", "4th Semester"),
            ("5th Semester", "5th Semester"),
            ("6th Semester", "6th Semester"),
            ("7th Semester", "7th Semester"),
            ("8th Semester", "8th Semester"),
        ],
        widget=forms.Select(),
    )

    class Meta:
        model = Semester
        fields = [
            "semester_name",
            "start_date",
            "end_date",
        ]

        widgets = {
            "start_date": forms.DateInput(
                attrs={"type": "date"}
            ),
            "end_date": forms.DateInput(
                attrs={"type": "date"}
            ),
        }

    def clean(self):
        cleaned_data = super().clean()

        start = cleaned_data.get("start_date")
        end = cleaned_data.get("end_date")

        if start and end and end < start:
            raise forms.ValidationError(
                "Ending date must be after starting date."
            )

        return cleaned_data



class ClassSwapForm(forms.ModelForm):
    class Meta:
        model = ClassSwap
        fields = [
            "timetable_entry",
            "replacement_subject",
            "date",
        ]

        widgets = {
            "date": forms.DateInput(
                attrs={"type": "date"}
            ),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields["timetable_entry"].queryset = (
                TimetableEntry.objects.filter(
                    student=self.user
                ).select_related("subject")
            )

            self.fields["replacement_subject"].queryset = (
                Subject.objects.filter(student=self.user)
            )


class ResourceForm(forms.ModelForm):
    class Meta:
        model = StudyResource
        fields = ["subject", "category", "file"]

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields["subject"].queryset = Subject.objects.filter(
                student=self.user
            )


class TimetableForm(forms.ModelForm):
    class Meta:
        model = TimetableUpload
        fields = ["file"]
