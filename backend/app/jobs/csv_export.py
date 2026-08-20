"""CSV export of the application history - an export, never the primary
store (JobApplication is - see its model docstring)."""
import csv
import io

from app.models.job_application import JobApplication

CSV_HEADERS = [
    "Company",
    "Role",
    "Job URL",
    "Application URL",
    "Resume",
    "Status",
    "Submission Confirmed",
    "Applied Date",
    "Error",
    "Confirmation",
]


def applications_to_csv(applications: list[JobApplication]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADERS)
    for application in applications:
        writer.writerow(
            [
                application.company_name or "",
                application.role_title or "",
                application.job_url or "",
                application.application_url or "",
                application.resume_name or "",
                application.status.value,
                "Yes" if application.submission_confirmed else "No",
                application.submitted_at.isoformat() if application.submitted_at else "",
                application.error_message or "",
                application.confirmation_text or "",
            ]
        )
    return buffer.getvalue()
