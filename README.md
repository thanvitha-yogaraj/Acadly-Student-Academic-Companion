# Acadly – Student Academic Companion

A Django starter project for student registration, academic dashboard, attendance, marks, timetable uploads, resources and grade calculations.

## Requirements
- Python 3.10+
- MySQL Server (or use SQLite for a quick first run)
- VS Code

## Setup on Windows (PowerShell)
```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Create a MySQL database:
```sql
CREATE DATABASE acadly_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```
Edit `.env` with your MySQL username/password, then run:
```powershell
python manage.py makemigrations academics
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```
Open http://127.0.0.1:8000/

If `mysqlclient` is difficult to install on Windows, set `USE_SQLITE=True` in `acadly/settings.py` temporarily and run migrations with SQLite. Switch back to MySQL after setup.

## Included
- Student registration/login/logout
- Dashboard with student-specific academic summary
- Subject and attendance record models
- Attendance percentage and 85% status calculation
- Internal marks and subject-wise resources
- SGPA calculator
- Timetable image/PDF upload endpoint and OCR helper (requires Tesseract installed separately)
- Basic attendance prediction helper (requires sufficient historical data)

## Important
This is a runnable starter scaffold, not a finished university-grade product. OCR extraction needs review by the student before saving a timetable. ML predictions are estimates and are intentionally unavailable until enough attendance history exists. Configure your institution's official grade-point rules before relying on SGPA/CGPA results. Add production security settings, tests, backups and deployment configuration before real-world use.
