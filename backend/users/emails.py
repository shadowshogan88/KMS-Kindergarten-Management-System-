import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def send_password_changed_email(*, user) -> None:
    to_email = (getattr(user, "email", "") or "").strip()
    if not to_email:
        return

    display_name = (getattr(user, "get_full_name", lambda: "")() or "").strip() or getattr(user, "username", "User")
    school_name = getattr(settings, "SCHOOL_NAME", "KMS")
    subject = f"{school_name}: Password Changed"
    body = (
        f"Hello {display_name},\n\n"
        "Your portal password has been changed successfully.\n"
        "If you did not make this change, please contact the school administrator immediately.\n"
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
        recipient_list=[to_email],
        fail_silently=getattr(settings, "EMAIL_FAIL_SILENTLY", False),
    )
    logger.info("Sent password changed email to %s (user_id=%s)", to_email, getattr(user, "id", None))
