"""Email notification to admin when a client marks a payment done.

Configure SMTP via environment variables (e.g. Gmail app password):
  SMTP_HOST=smtp.gmail.com
  SMTP_PORT=587
  SMTP_USER=yourgmail@gmail.com
  SMTP_PASS=your-app-password
  ADMIN_EMAIL=admin@gmail.com

If SMTP is not configured, the message is printed to the server console
so the flow still works during development.
"""
import os
import smtplib
from email.mime.text import MIMEText

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "cosai.kishore@gmail.com")


def _send(to_addr: str, subject: str, body: str):
    if not (SMTP_HOST and SMTP_USER and SMTP_PASS):
        print("=" * 60)
        print("[EMAIL - SMTP not configured, printing instead]")
        print("To:", to_addr)
        print("Subject:", subject)
        print(body)
        print("=" * 60)
        return False
    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = SMTP_USER
        msg["To"] = to_addr
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as s:
            s.starttls()
            s.login(SMTP_USER, SMTP_PASS)
            s.sendmail(SMTP_USER, [to_addr], msg.as_string())
        return True
    except Exception as e:
        print(f"[EMAIL ERROR] {e}")
        return False


def notify_admin_payment(username: str, email: str, amount: float, service: str, payment_id: int):
    subject = f"Payment received: Rs.{amount:.2f} from {username}"
    body = (
        f"Payment notification - PAN e-Service Portal\n\n"
        f"User      : {username} ({email})\n"
        f"Service   : {service}\n"
        f"Amount    : Rs.{amount:.2f}\n"
        f"Payment ID: #{payment_id}\n\n"
        f"The user has marked this Google Pay payment as done and uploaded a screenshot.\n"
        f"Please log in to the admin dashboard to verify and approve it."
    )
    return _send(ADMIN_EMAIL, subject, body)


def notify_client_correction(email: str, name: str, service: str, app_id: int, message: str):
    subject = f"Action needed on your {service} application #{app_id}"
    body = (
        f"Dear {name},\n\n"
        f"Your application #{app_id} ({service}) needs a correction:\n\n"
        f"  \"{message}\"\n\n"
        f"Please log in to the PAN e-Service portal, open My Applications,\n"
        f"and re-upload the requested document(s).\n\n"
        f"- PAN e-Service Admin"
    )
    return _send(email, subject, body)


def notify_client_card_ready(email: str, name: str, service: str, app_id: int):
    subject = f"Your {service} is ready — application #{app_id}"
    body = (
        f"Dear {name},\n\n"
        f"Good news! Your application #{app_id} ({service}) is completed.\n"
        f"Log in to the PAN e-Service portal and download your card from My Applications.\n\n"
        f"- PAN e-Service Admin"
    )
    return _send(email, subject, body)
