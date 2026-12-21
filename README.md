# SkillSphere

SkillSphere is a Django-based training management application with student accounts, trainer accounts, course management, and course enrollment.

## Included features

- Custom user model with Student and Trainer roles.
- Student registration with a linked Student profile.
- Trainer registration with a linked Trainer profile.
- Email-based login, signed email verification links (48-hour expiry), and POST-only logout.
- Role-aware Student, Trainer, and staff Admin dashboards.
- Student self-service profile editing.
- Trainer course creation/editing and assigned-student progress updates.
- Course listing and student enrollment.
- Duplicate enrollment prevention and cancelled-enrollment reactivation.
- Django admin management for users, students, trainers, courses, and enrollments.
- Password reset via Django’s secure token-based workflow.
- JWT access/refresh token endpoints and authenticated Course REST APIs.
- Sample data command for 6 trainers, 15 students, and 10 courses.
- Automated test suite covering signup, verification, password reset, profile editing, course enrollment, Trainer workflows, JWT APIs, and permissions (138 tests).

## Setup (Windows PowerShell)

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
# Set DJANGO_SECRET_KEY / DJANGO_DEBUG / DJANGO_ALLOWED_HOSTS
# in your PowerShell session (or configure them in your IDE).
# For real email delivery, set DJANGO_EMAIL_BACKEND to Django SMTP backend
# and configure DJANGO_EMAIL_HOST, DJANGO_EMAIL_PORT, DJANGO_EMAIL_HOST_USER,
# DJANGO_EMAIL_HOST_PASSWORD, DJANGO_EMAIL_USE_TLS, DJANGO_DEFAULT_FROM_EMAIL.
python manage.py migrate
python manage.py seed_data
python manage.py createsuperuser
python manage.py runserver
```

The project reads environment variables directly from the process environment; `.env.example` documents the variable names but is not auto-loaded. For local development the settings have development defaults. Before deployment, set a unique `DJANGO_SECRET_KEY`, set `DJANGO_DEBUG=False`, and set `DJANGO_ALLOWED_HOSTS` to the actual hostnames.

## Main URLs

- `/signup/` — Student or Trainer registration
- `/login/` — Login
- `/dashboard/` — Role-aware dashboard redirect
- `/courses/available/` — Student course catalogue
- `/trainers/dashboard/` — Trainer dashboard
- `/management/dashboard/` — staff-only management dashboard
- `/admin/` — Django administration
- `/api/token/` and `/api/token/refresh/` — JWT token endpoints
- `/api/courses/` — authenticated Course API
- `/password-reset/` — password reset

## Tests and checks

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The active `db.sqlite3` has the applied migrations and database integrity constraints. The project directory also preserves `db_restore_test.sqlite3` (the verified restore copy), `db_before_completion.sqlite3` (the pre-migration snapshot), `db_backup.sqlite3` (the original supplied backup), and `db_empty_before_restore.sqlite3` (the original empty database file). Keep backups safe and back up your local database before replacing an existing project.

## Account verification and security
New Student and Trainer accounts are inactive until the signed email-verification link is opened. The link expires after 48 hours. With the default console email backend, open the development server terminal and copy the verification URL from the printed email. Password reset emails use the same configured email backend.

## Trainer workflow
Trainers can create courses, edit only courses assigned to their profile, and update progress only for students enrolled in their assigned courses. A progress value of 100% marks the enrollment completed.

## API quick reference
- Obtain JWT: `POST /api/token/` with `username` and `password`.
- Refresh JWT: `POST /api/token/refresh/` with `refresh`.
- List/create courses: `/api/courses/` (authenticated; create is Trainer/Admin only).
- Retrieve/update/delete course: `/api/courses/<id>/` (students can read active courses; trainers can manage their own; only admins can delete).
- Send the access token as `Authorization: Bearer <access>`.


---
## ERP extension and API

The project includes the `core` and `erp` Django apps and a versioned REST API.

Main API routes:
- `/api/v1/auth/` : authentication and account operations.
- `/api/v1/students/` and `/api/v1/trainers/` : student and trainer management.
- `/api/v1/batches/` and `/api/v1/attendance/` : batch and attendance management.
- `/api/v1/payments/` : payment management.
- `/api/v1/assignments/`, `/api/v1/submissions/`, `/api/v1/exams/` and `/api/v1/exam-results/` : academic operations.
- `/api/v1/enquiries/`, `/api/v1/companies/`, `/api/v1/jobs/`, `/api/v1/applications/` and `/api/v1/placements/` : CRM and placement operations.
- `/api/v1/resumes/`, `/api/v1/projects/` and `/api/v1/certificates/` : career and project management.
- `/api/v1/notifications/` and `/api/v1/audit-logs/` : notifications and audit records.
- `/api/v1/reports/` : dashboard and revenue reports.
- `/api/v1/reports/enrollments.xlsx` : Excel enrollment export.

OpenAPI schema: `/api/schema/`
Interactive API documentation: `/api/docs/`

The project also includes Celery task integration.
