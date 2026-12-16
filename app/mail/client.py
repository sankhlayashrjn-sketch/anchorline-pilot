"""SMTP send and IMAP read. Credentials only from env (G2); never written to logs or emails (G26)."""
from __future__ import annotations

import imaplib
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid

from ..config import settings


class MailUnavailable(RuntimeError):
    pass


class SendingBlocked(MailUnavailable):
    """Outgoing mail is off, or the recipient is not on the owner's approved list."""


SECRET_MARKERS = ("APCA-", "AIza", "AQ.", "ALPACA_API", "GEMINI_API_KEY", "MAIL_APP_PASSWORD")


def scrub(text: str) -> str:
    """G26: last-line defence, never send a configured secret value."""
    s = settings()
    for v in (s.alpaca_key, s.alpaca_secret, s.gemini_key, s.mail_password, s.tick_token):
        if v and len(v) >= 6:
            text = text.replace(v, "[redacted]")
    return text


def send(to: str, subject: str, text: str, html: str | None = None, in_reply_to: str | None = None) -> str:
    s = settings()
    # Hard gate: nothing leaves this mailbox unless the owner switched sending on AND approved the recipient.
    from . import prefs
    ok, why = prefs.can_send_to(to)
    if not ok:
        raise SendingBlocked(why)
    if not (s.mail_user and s.mail_password):
        raise MailUnavailable("mail credentials not configured")
    msg = EmailMessage()
    msg["From"] = f"Anchorline Pilot <{s.mail_user}>"
    msg["To"] = to
    msg["Subject"] = " ".join(scrub(subject).split())   # no line breaks: a folded subject must not break the header
    msg["Message-ID"] = make_msgid(domain=s.mail_user.split("@")[-1])
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to
    msg.set_content(scrub(text))
    if html:
        msg.add_alternative(scrub(html), subtype="html")
    ctx = ssl.create_default_context()
    if s.smtp_port == 465:
        with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=ctx, timeout=30) as smtp:
            smtp.login(s.mail_user, s.mail_password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30) as smtp:
            smtp.starttls(context=ctx)
            smtp.login(s.mail_user, s.mail_password)
            smtp.send_message(msg)
    return msg["Message-ID"]


def fetch_unseen(limit: int = 30) -> list[bytes]:
    """Raw RFC822 bytes of unseen messages FROM THE ASSESSOR ADDRESS only, marked seen.
    The mailbox may be a personal inbox: no other message is opened, stored or marked read.
    Sender authentication (SPF/DKIM/DMARC) is still checked on every message fetched (G23)."""
    s = settings()
    if not (s.mail_user and s.mail_password):
        raise MailUnavailable("mail credentials not configured")
    out = []
    with imaplib.IMAP4_SSL(s.imap_host, 993, timeout=30) as im:
        im.login(s.mail_user, s.mail_password)
        im.select("INBOX")
        from .prefs import instruction_senders
        # Only mail from approved instruction senders is ever opened; everything else stays untouched.
        found: list[bytes] = []
        for sender in instruction_senders():
            typ, data = im.search(None, "UNSEEN", "FROM", f'"{sender}"')
            found += [x for x in (data[0].split() if data and data[0] else []) if x not in found]
        ids = sorted(found, key=int)[-limit:]
        for i in ids:
            typ, msgdata = im.fetch(i, "(RFC822)")
            for part in msgdata:
                if isinstance(part, tuple):
                    out.append(part[1])
            im.store(i, "+FLAGS", "\\Seen")
    return out
