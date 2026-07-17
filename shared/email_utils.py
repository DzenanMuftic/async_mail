"""
Shared email utilities for phonebook sync
"""

import os
import psycopg2
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email.mime.text import MIMEText
from email import encoders
import warnings
import urllib3
from pathlib import Path
from dotenv import load_dotenv

# Suppress SSL verification warnings
warnings.filterwarnings('ignore', category=urllib3.exceptions.InsecureRequestWarning)

# Load environment variables
dotenv_path = Path(__file__).parent.parent / '.env'
load_dotenv(dotenv_path=dotenv_path)




def send_email_with_attachments(
    to_email,
    subject,
    body,
    attachments=None,
    from_email=None,
    username=None,
    password=None,
    server=None
):
    """
    Send email via SMTP with attachments.

    Args:
        to_email: Recipient email address
        subject: Email subject
        body: Email body text
        attachments: List of tuples (filename, file_path) or (filename, file_content)
        from_email: Sender email (uses env EMAIL_ACCOUNT if not provided)
        username: SMTP username (uses env EMAIL_USERNAME if not provided)
        password: SMTP password (uses env EMAIL_PASSWORD if not provided)
        server: SMTP server (uses env SMTP_SERVER if not provided)

    Returns:
        Dict with success status and message
    """
    try:
        from_email = from_email or os.getenv('EMAIL_ACCOUNT')
        username = username or os.getenv('EMAIL_USERNAME')
        password = password or os.getenv('EMAIL_PASSWORD')
        server = server or os.getenv('SMTP_SERVER')
        smtp_port = int(os.getenv('SMTP_PORT', 587))

        print(f"\n🔐 SMTP Email Send:")
        print(f"   From: {from_email}")
        print(f"   To: {to_email}")
        print(f"   Server: {server}:{smtp_port}")
        print(f"   Subject: {subject[:60]}...")

        if not all([from_email, username, password, server]):
            error_msg = 'Missing SMTP credentials'
            print(f"   ❌ {error_msg}")
            return {
                'success': False,
                'error': error_msg
            }

        # Create email message
        msg = MIMEMultipart()
        msg['From'] = from_email
        msg['To'] = to_email
        msg['Subject'] = subject

        msg.attach(MIMEText(body, 'plain'))
        print(f"   📝 Body: {len(body)} chars")

        # Add attachments
        attachment_count = 0
        if attachments:
            print(f"   📎 Adding {len(attachments)} attachment(s):")
            for filename, file_source in attachments:
                try:
                    if isinstance(file_source, str) and os.path.exists(file_source):
                        # File path
                        file_size = os.path.getsize(file_source)
                        with open(file_source, 'rb') as attachment:
                            part = MIMEBase('application', 'octet-stream')
                            part.set_payload(attachment.read())
                            encoders.encode_base64(part)
                            part.add_header('Content-Disposition', f'attachment; filename= {filename}')
                            msg.attach(part)
                            attachment_count += 1
                        print(f"      • {filename} ({file_size} bytes)")
                    elif isinstance(file_source, bytes):
                        # File content
                        part = MIMEBase('application', 'octet-stream')
                        part.set_payload(file_source)
                        encoders.encode_base64(part)
                        part.add_header('Content-Disposition', f'attachment; filename= {filename}')
                        msg.attach(part)
                        attachment_count += 1
                        print(f"      • {filename} ({len(file_source)} bytes)")
                except Exception as e:
                    print(f"      ⚠️  Could not attach {filename}: {e}")

        # Send via SMTP
        print(f"\n🔌 Connecting to SMTP...")
        with smtplib.SMTP(server, smtp_port) as server_connection:
            print(f"   ✅ Connected")
            
            print(f"🔒 Starting TLS...")
            server_connection.starttls()
            print(f"   ✅ TLS enabled")
            
            print(f"🔑 Logging in...")
            server_connection.login(username, password)
            print(f"   ✅ Logged in as {username}")
            
            print(f"📤 Sending email...")
            server_connection.send_message(msg)
            print(f"   ✅ Email sent!")

        print(f"\n✅ SUCCESS: Email sent to {to_email}\n")
        return {
            'success': True,
            'message': f'Email sent to {to_email}'
        }

    except smtplib.SMTPException as e:
        error_msg = f'SMTP Error: {str(e)}'
        print(f"\n❌ {error_msg}\n")
        return {
            'success': False,
            'error': error_msg
        }
    except Exception as e:
        error_msg = str(e)
        print(f"\n❌ Error: {error_msg}\n")
        import traceback
        traceback.print_exc()
        return {
            'success': False,
            'error': error_msg
        }


def get_sync_emails(
    folder_name='DIREKTNO',
    from_email=None,
    username=None,
    password=None,
    server=None
):
    """
    Get sync emails from specified folder.

    Returns:
        List of email objects or empty list
    """
    try:
        from_email = from_email or os.getenv('EMAIL_ACCOUNT')
        username = username or os.getenv('EMAIL_USERNAME')
        password = password or os.getenv('EMAIL_PASSWORD')
        server = server or os.getenv('EXCHANGE_SERVER')

        if not all([from_email, username, password, server]):
            return []

        account = get_exchange_account(from_email, username, password, server)
        if not account:
            return []

        # Find folder
        try:
            target_folder = None
            for folder in account.root.walk():
                if folder.name == folder_name:
                    target_folder = folder
                    break

            if not target_folder:
                target_folder = account.inbox
        except Exception:
            target_folder = account.inbox

        # Get all emails from folder
        emails = list(target_folder.all().order_by('-datetime_received'))
        return emails

    except Exception as e:
        print(f"Error getting sync emails: {e}")
        return []


def extract_attachments_from_email(email_obj, output_dir):
    """
    Extract attachments from email object.

    Args:
        email_obj: exchangelib email object
        output_dir: Directory to save attachments

    Returns:
        List of tuples (filename, file_path)
    """
    attachments = []

    if not hasattr(email_obj, 'attachments'):
        return attachments

    os.makedirs(output_dir, exist_ok=True)

    for attachment in email_obj.attachments:
        if hasattr(attachment, 'content'):
            filename = attachment.name
            filepath = os.path.join(output_dir, filename)

            with open(filepath, 'wb') as f:
                f.write(attachment.content)

            attachments.append((filename, filepath))

    return attachments
