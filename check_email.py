#!/usr/bin/env python3
"""
Script to check for sync emails via IMAP (configured in .env)
"""
import imaplib
import email
from email.header import decode_header
from pathlib import Path
from dotenv import load_dotenv
import os
import warnings

# Load environment variables
dotenv_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=dotenv_path)

# Suppress SSL warnings
warnings.filterwarnings('ignore')

# Email credentials from .env
EMAIL_ACCOUNT = os.getenv('EMAIL_ACCOUNT', 'zbmail@bih.net.ba')
EMAIL_USERNAME = os.getenv('EMAIL_USERNAME', 'zbmail')
EMAIL_PASSWORD = os.getenv('EMAIL_PASSWORD', '')
IMAP_SERVER = os.getenv('SMTP_SERVER', 'smtp.bih.net.ba')  # Use same server, port 993 for IMAP
IMAP_PORT = 993  # IMAP SSL port

def check_emails():
    if not EMAIL_PASSWORD or EMAIL_PASSWORD == 'your_bih_password_here':
        print("❌ ERROR: EMAIL_PASSWORD not set in .env")
        return
    
    print(f"🔌 Connecting to IMAP server: {IMAP_SERVER}:{IMAP_PORT}")
    print(f"📧 Account: {EMAIL_ACCOUNT}")
    
    try:
        # Connect to IMAP server
        mail = imaplib.IMAP4_SSL(IMAP_SERVER, IMAP_PORT)
        print("✓ Connected successfully!")
        
        # Login
        print(f"🔐 Logging in as {EMAIL_USERNAME}...")
        mail.login(EMAIL_USERNAME, EMAIL_PASSWORD)
        print("✓ Logged in successfully!")
        
        # Select inbox
        print(f"\n📁 Checking INBOX...")
        status, messages = mail.select('INBOX')
        total_count = int(messages[0]) if messages and messages[0] else 0
        print(f"   Total emails: {total_count}")
        
        # Search for "Sync" in subject
        print(f"\n🔍 Searching for 'Sync' emails...")
        status, email_ids = mail.search(None, 'SUBJECT', 'Sync')
        
        if email_ids and email_ids[0]:
            email_list = email_ids[0].split()[:20]  # Last 20
            print(f"   Found {len(email_list)} sync emails")
            
            found_target = False
            for email_id in reversed(email_list):
                status, msg_data = mail.fetch(email_id, '(RFC822)')
                
                if msg_data:
                    msg = email.message_from_bytes(msg_data[0][1])
                    subject = msg.get('Subject', '')
                    from_addr = msg.get('From', '')
                    date = msg.get('Date', '')
                    
                    print(f"\n📨 Subject: {subject}")
                    print(f"   From: {from_addr}")
                    print(f"   Date: {date}")
                    
                    # Check for attachments
                    if msg.is_multipart():
                        for part in msg.walk():
                            if part.get_content_disposition() == 'attachment':
                                filename = part.get_filename()
                                print(f"   📎 Attachment: {filename}")
                                
                                # Save attachment
                                if filename:
                                    content = part.get_payload(decode=True)
                                    save_path = f"downloaded_{filename}"
                                    with open(save_path, 'wb') as f:
                                        f.write(content)
                                    print(f"      ✓ Saved: {save_path}")
                                    found_target = True
            
            if found_target:
                print("\n✓ Sync emails found and downloaded!")
        else:
            print("   No sync emails found")
        
        mail.close()
        mail.logout()
        print("\n✓ Disconnected from IMAP server")
    
    except imaplib.IMAP4.error as e:
        print(f"❌ IMAP Error: {e}")
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    print("=" * 60)
    print("Email Sync Checker (IMAP)")
    print("=" * 60)
    check_emails()
    print("=" * 60)
            
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    check_emails()
