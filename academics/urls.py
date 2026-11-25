
from django.urls import path
from django.contrib.auth import views as auth_views
from . import views


urlpatterns = [

    # ==========================================
    # DASHBOARD
    # ==========================================
    path("", views.dashboard, name="dashboard"),
    path(
    "service-worker.js",
    views.service_worker,
    name="service_worker"
),

    # ==========================================
    # REGISTRATION
    # ==========================================
    path("register/", views.register, name="register"),

    # ==========================================
    # ATTENDANCE
    # ==========================================
    path("attendance/", views.attendance_page, name="attendance"),

    # ==========================================
    # SUBJECTS
    # ==========================================
    path("subjects/", views.subjects, name="subjects"),

    path(
        "subjects/delete/<int:subject_id>/",
        views.delete_subject,
        name="delete_subject",
    ),

    # ==========================================
    # INTERNAL MARKS
    # ==========================================
    path("marks/", views.marks, name="marks"),

    path(
        "marks/edit/<int:mark_id>/",
        views.edit_mark,
        name="edit_mark",
    ),

    path(
        "marks/delete/<int:mark_id>/",
        views.delete_mark,
        name="delete_mark",
    ),

    # ==========================================
    # STUDY RESOURCES
    # ==========================================
    path("resources/", views.resources, name="resources"),

    # ==========================================
    # TIMETABLE
    # ==========================================
    path("timetable/", views.timetable, name="timetable"),

    path(
        "timetable/delete/<int:upload_id>/",
        views.delete_timetable_upload,
        name="delete_timetable_upload",
    ),

    path(
        "timetable/clear/",
        views.clear_active_timetable,
        name="clear_active_timetable",
    ),

    # ==========================================
    # SEMESTER SETTINGS
    # ==========================================
    path(
        "semester/",
        views.semester_settings,
        name="semester_settings",
    ),

    # ==========================================
    # CLASS SWAP
    # ==========================================
    path(
        "swap-class/",
        views.swap_class,
        name="swap_class",
    ),

    # ==========================================
    # SGPA / CGPA CALCULATOR
    # ==========================================
    path(
        "calculator/",
        views.calculator,
        name="calculator",
    ),

    # ==========================================
    # WINDOWS HELPER
    # ==========================================
    path(
        "helper/generate-token/",
        views.generate_upload_token,
        name="generate_upload_token",
    ),

    path(
        "helper/upload/",
        views.helper_upload_resource,
        name="helper_upload_resource",
    ),

    # ==========================================
    # LOGIN
    # ==========================================
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="registration/login.html"
        ),
        name="login",
    ),

    # ==========================================
    # LOGOUT
    # ==========================================
    path(
        "logout/",
        auth_views.LogoutView.as_view(
            next_page="login"
        ),
        name="logout",
    ),

    
# ==========================================
# FORGOT PASSWORD
# ==========================================

path(
    "password-reset/",
    auth_views.PasswordResetView.as_view(
        template_name="registration/password_reset_form.html",
        email_template_name="registration/password_reset_email.html",
        subject_template_name="registration/password_reset_subject.txt",
    ),
    name="password_reset",
),

path(
    "password-reset/done/",
    auth_views.PasswordResetDoneView.as_view(
        template_name="registration/password_reset_done.html"
    ),
    name="password_reset_done",
),

path(
    "password-reset/confirm/<uidb64>/<token>/",
    auth_views.PasswordResetConfirmView.as_view(
        template_name="registration/password_reset_confirm.html",
        success_url="/password-reset/complete/"
    ),
    name="password_reset_confirm",
),

path(
    "password-reset/complete/",
    auth_views.PasswordResetCompleteView.as_view(
        template_name="registration/password_reset_complete.html"
    ),
    name="password_reset_complete",
),

   

    # ==========================================
    # ACADLY NOTIFICATIONS
    # ==========================================
    path(
        "notifications/",
        views.notification_list,
        name="notification_list",
    ),

    path(
        "notifications/read/<int:notification_id>/",
        views.mark_notification_read,
        name="mark_notification_read",
    ),

    path(
        "notifications/read-all/",
        views.mark_all_notifications_read,
        name="mark_all_notifications_read",
    ),

]
