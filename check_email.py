#!/usr/bin/env python3
"""
Script to connect to Exchange server and check for sync emails.
"""
from exchangelib import Credentials, Account, Configuration, DELEGATE
from exchangelib.protocol import BaseProtocol, NoVerifyHTTPAdapter
import warnings

# Suppress SSL warnings
warnings.filterwarnings('ignore')

# Disable SSL verification (for self-signed certs)
BaseProtocol.HTTP_ADAPTER_CLS = NoVerifyHTTPAdapter

# Email credentials
EMAIL_SERVER = "mail.ziraatbank.ba"
EMAIL_ACCOUNT = "dmuftic@ziraatbank.ba"
EMAIL_PASSWORD = "4Radodkuce$"

def check_emails():
    print(f"🔌 Connecting to Exchange server: {EMAIL_SERVER}")
    print(f"📧 Account: {EMAIL_ACCOUNT}")
    
    try:
        credentials = Credentials(EMAIL_ACCOUNT, EMAIL_PASSWORD)
        config = Configuration(
            server=EMAIL_SERVER,
            credentials=credentials
        )
        account = Account(
            primary_smtp_address=EMAIL_ACCOUNT,
            config=config,
            autodiscover=False,
            access_type=DELEGATE
        )
        
        print("✓ Connected to Exchange successfully!")
        
        # Target: "Phonebook Sync - internal instance - 2026-02-05T10:53:23.545542Z"
        # Search for emails from today with "Sync" in subject
        
        print(f"\n📁 Checking Inbox ({account.inbox.total_count} items)")
        print(f"📁 Checking Sent ({account.sent.total_count} items)")
        
        # Search Sent Items first (since email was sent from this account TO itself)
        print(f"\n{'='*60}")
        print("🔍 Searching Sent Items for 'Sync' emails from today...")
        
        found = False
        for item in account.sent.filter(subject__contains='Sync').order_by('-datetime_received')[:20]:
            print(f"\n📨 Found: {item.subject}")
            print(f"   Date: {item.datetime_received}")
            print(f"   To: {[r.email_address for r in item.to_recipients] if item.to_recipients else 'N/A'}")
            
            if 'internal instance' in item.subject and '2026-02-05' in item.subject:
                found = True
                print(f"\n   ✓ THIS IS THE TARGET EMAIL!")
                
                if item.attachments:
                    print(f"   📎 Attachments: {len(item.attachments)}")
                    for att in item.attachments:
                        print(f"      - {att.name}")
                        if hasattr(att, 'content') and att.content:
                            filename = f"downloaded_{att.name}"
                            with open(filename, 'wb') as f:
                                f.write(att.content)
                            print(f"      ✓ Saved: {filename}")
        
        if not found:
            print("\n🔍 Searching Inbox...")
            for item in account.inbox.filter(subject__contains='Sync').order_by('-datetime_received')[:20]:
                print(f"\n📨 Found: {item.subject}")
                print(f"   Date: {item.datetime_received}")
                
                if 'internal instance' in item.subject:
                    found = True
                    print(f"   ✓ TARGET EMAIL FOUND!")
                    
                    if item.attachments:
                        for att in item.attachments:
                            if hasattr(att, 'content') and att.content:
                                filename = f"downloaded_{att.name}"
                                with open(filename, 'wb') as f:
                                    f.write(att.content)
                                print(f"   ✓ Downloaded: {filename}")
        
        if not found:
            # Try all folders
            print("\n🔍 Searching ALL folders...")
            for folder in account.root.walk():
                try:
                    if folder.total_count and folder.total_count > 0:
                        for item in folder.filter(subject__contains='internal instance')[:5]:
                            print(f"\n📁 {folder.name}: {item.subject}")
                            found = True
                except:
                    pass
        
        if not found:
            print("\n✗ Email not found in any folder")
            
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    check_emails()
