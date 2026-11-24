"""
E-mailový Notifier pro okamžitá upozornění do mobilu
Odešle bleskovou zprávu na hlavní e-mail (např. info@wattino.eu),
který má uživatel v mobilu, s velkým tlačítkem pro okamžité vytočení telefonního čísla.
"""
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate
from typing import Dict, Any
from config import Config


def notify_client_replied_email(lead: Dict[str, Any], reply_text: str, target_email: str) -> bool:
    """Odešle okamžitou notifikaci do mobilní pošty."""
    if not target_email or not Config.EMAIL_PASSWORD:
        return False

    name = lead.get("client_name") or "Zájemce o FVE"
    phone = lead.get("client_phone") or "Neuveden"
    email = lead.get("client_email") or "Neuveden"
    location = lead.get("location") or "Neuvedena"
    portal = "ePoptávka" if lead.get("portal") == "epoptavka" else "AAA Poptávka"

    clean_phone = "".join(c for c in phone if c.isdigit() or c == "+")

    subject = f"🚨 ZAVOLAT: {name} ({phone}) odpověděl na poptávku FVE!"

    html_content = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f1f5f9; padding: 20px; margin: 0;">
    <div style="max-width: 580px; margin: 0 auto; background: #ffffff; border-radius: 12px; border: 2px solid #ef4444; overflow: hidden; box-shadow: 0 4px 12px rgba(0,0,0,0.08);">
        <div style="background: #dc2626; color: white; padding: 20px 24px;">
            <h1 style="margin: 0; font-size: 20px; font-weight: 800;">🚨 ZÁKAZNÍK PRÁVĚ ODPOVĚDĚL!</h1>
            <p style="margin: 4px 0 0 0; font-size: 14px; opacity: 0.9;">Reakce na odeslanou nabídku ({portal})</p>
        </div>

        <div style="padding: 24px;">
            <div style="text-align: center; margin-bottom: 24px;">
                <a href="tel:{clean_phone}" style="display: inline-block; background: #16a34a; color: #ffffff; font-size: 20px; font-weight: 800; text-decoration: none; padding: 16px 32px; border-radius: 10px; box-shadow: 0 4px 10px rgba(22, 163, 74, 0.3);">
                    📞 ZAVOLAT: {phone}
                </a>
                <p style="color: #64748b; font-size: 12px; margin-top: 6px;">Ťuknutím v mobilu rovnou vytáčíte</p>
            </div>

            <table style="width: 100%; border-collapse: collapse; font-size: 14px; margin-bottom: 20px;">
                <tr>
                    <td style="padding: 8px 0; color: #64748b; width: 110px;"><strong>Zájemce:</strong></td>
                    <td style="padding: 8px 0; color: #0f172a; font-weight: 600;">{name}</td>
                </tr>
                <tr>
                    <td style="padding: 8px 0; color: #64748b;"><strong>Lokalita:</strong></td>
                    <td style="padding: 8px 0; color: #0f172a;">{location}</td>
                </tr>
                <tr>
                    <td style="padding: 8px 0; color: #64748b;"><strong>E-mail klienta:</strong></td>
                    <td style="padding: 8px 0; color: #0f172a;"><a href="mailto:{email}" style="color: #0284c7;">{email}</a></td>
                </tr>
            </table>

            <div style="background: #fef2f2; border-left: 4px solid #ef4444; border-radius: 4px; padding: 14px 16px; margin-top: 12px;">
                <strong style="color: #991b1b; font-size: 13px; text-transform: uppercase;">Co klient napsal:</strong>
                <p style="margin: 8px 0 0 0; color: #7f1d1d; font-size: 15px; font-style: italic; line-height: 1.5;">
                    "{reply_text.strip()}"
                </p>
            </div>
        </div>

        <div style="background: #f8fafc; padding: 14px 24px; border-top: 1px solid #e2e8f0; font-size: 12px; color: #64748b; text-align: center;">
            Wattino Lead Bot • Automat na poptávky
        </div>
    </div>
</body>
</html>
"""

    msg = MIMEMultipart("alternative")
    msg["From"] = formataddr(("Wattino Lead Alarm", Config.EMAIL_USER))
    msg["To"] = target_email
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["X-Priority"] = "1"  # High priority

    plain_text = f"ZÁKAZNÍK ODPOVĚDĚL: {name} ({phone}, {location})\nCo napsal: {reply_text}\nZavolejte mu na: {phone}"
    msg.attach(MIMEText(plain_text, "plain", "utf-8"))
    msg.attach(MIMEText(html_content, "html", "utf-8"))

    try:
        s = smtplib.SMTP_SSL(Config.SMTP_SERVER, Config.SMTP_PORT, timeout=10)
        s.login(Config.EMAIL_USER, Config.EMAIL_PASSWORD)
        s.sendmail(Config.EMAIL_USER, [target_email], msg.as_string())
        s.quit()
        print(f"[NOTIFIER] Okamžitá notifikace odeslána na e-mail: {target_email}")
        return True
    except Exception as e:
        print(f"[NOTIFIER] Chyba při odesílání e-mail notifikace: {e}")
        return False
