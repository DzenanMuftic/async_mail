"""
Shared email utilities for phonebook sync
"""

import os
import psycopg2
from exchangelib import Credentials, Account, DELEGATE, Configuration, NTLM
from exchangelib.protocol import BaseProtocol, NoVerifyHTTPAdapter
import warnings
import urllib3
from pathlib import Path
from dotenv import load_dotenv

# Suppress SSL verification warnings
warnings.filterwarnings('ignore', category=urllib3.exceptions.InsecureRequestWarning)
BaseProtocol.HTTP_ADAPTER_CLS = NoVerifyHTTPAdapter

# Load environment variables
dotenv_path = Path(__file__).parent.parent / '.env'
load_dotenv(dotenv_path=dotenv_path)


def get_exchange_account(email_account, username, password, server):
    """
    Get Exchange account connection.

    Returns:
        Account object or None if connection fails
    """
    try:
        credentials = Credentials(username=username, password=password)
        config = Configuration(server=server, credentials=credentials, auth_type=NTLM)
        account = Account(
            primary_smtp_address=email_account,
            config=config,
            autodiscover=False,
            access_type=DELEGATE
        )
        # Test connection
        _ = account.inbox.total_count
        return account
    except Exception as e:
        print(f"Error connecting to Exchange: {e}")
        return None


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
    Send email via Exchange with attachments.

    Args:
        to_email: Recipient email address
        subject: Email subject
        body: Email body text
        attachments: List of tuples (filename, file_path) or (filename, file_content)
        from_email: Sender email (uses env EMAIL_ACCOUNT if not provided)
        username: Exchange username (uses env EMAIL_USERNAME if not provided)
        password: Exchange password (uses env EMAIL_PASSWORD if not provided)
        server: Exchange server (uses env EXCHANGE_SERVER if not provided)

    Returns:
        Dict with success status and message
    """
    try:
        from_email = from_email or os.getenv('EMAIL_ACCOUNT')
        username = username or os.getenv('EMAIL_USERNAME')
        password = password or os.getenv('EMAIL_PASSWORD')
        server = server or os.getenv('EXCHANGE_SERVER')

        if not all([from_email, username, password, server]):
            return {
                'success': False,
                'error': 'Missing Exchange credentials'
            }

        account = get_exchange_account(from_email, username, password, server)
        if not account:
            return {
                'success': False,
                'error': 'Failed to connect to Exchange server'
            }

        # Create email message
        from exchangelib import Message, FileAttachment, ItemAttachment

        m = Message(
            account=account,
            subject=subject,
            body=body,
            to_recipients=[to_email]
        )

        # Add attachments
        if attachments:
            for filename, file_source in attachments:
                if isinstance(file_source, str) and os.path.exists(file_source):
                    # File path
                    with open(file_source, 'rb') as f:
                        file_content = f.read()
                    m.attach(FileAttachment(name=filename, content=file_content))
                elif isinstance(file_source, bytes):
                    # File content
                    m.attach(FileAttachment(name=filename, content=file_source))
                else:
                    # Try to read as file path
                    try:
                        with open(file_source, 'rb') as f:
                            file_content = f.read()
                        m.attach(FileAttachment(name=filename, content=file_content))
                    except Exception as e:
                        print(f"Warning: Could not attach {filename}: {e}")

        m.send()
        return {
            'success': True,
            'message': f'Email sent to {to_email}'
        }

    except Exception as e:
        return {
            'success': False,
            'error': str(e)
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
