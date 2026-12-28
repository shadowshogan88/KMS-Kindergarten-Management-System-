import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger(__name__)


def send_teacher_credentials_email(*, teacher, username: str, password: str) -> None:
    to_email = (getattr(teacher, "email", "") or "").strip()
    if not to_email:
        raise ValueError("Teacher has no email address.")

    teacher_name = (getattr(teacher, "name", "") or "").strip() or "Teacher"
    school_name = getattr(settings, "SCHOOL_NAME", "KMS")
    portal_login_url = f"{settings.FRONTEND_URL}{settings.FRONTEND_PORTAL_LOGIN_PATH}"

    subject = f"{school_name}: Teacher Portal Login Details"
    text_body = (
        f"Hello {teacher_name},\n\n"
        f"Your teacher portal login is ready.\n\n"
        f"Portal login: {portal_login_url}\n"
        f"Username: {username}\n"
        f"Password: {password}\n\n"
        "For security, please sign in and change your password immediately.\n"
    )
    html_body = (
        f"<p>Hello {teacher_name},</p>"
        "<p>Your teacher portal login is ready.</p>"
        f"<p><strong>Portal login:</strong> <a href=\"{portal_login_url}\">{portal_login_url}</a><br>"
        f"<strong>Username:</strong> {username}<br>"
        f"<strong>Password:</strong> {password}</p>"
        "<p>For security, please sign in and change your password immediately.</p>"
    )

    msg = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
        to=[to_email],
    )
    msg.attach_alternative(html_body, "text/html")
    msg.send(fail_silently=getattr(settings, "EMAIL_FAIL_SILENTLY", False))
    logger.info("Sent teacher credentials email to %s (teacher_id=%s)", to_email, getattr(teacher, "id", None))
