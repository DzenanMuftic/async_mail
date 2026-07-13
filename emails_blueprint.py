"""
Emails Blueprint
Independent module for handling email-related functionality
Refactored to use same logic as provjeri_email.py
"""

import json
import os
import re
import psycopg2
import pytz
from datetime import datetime, timedelta
from pathlib import Path
from flask import Blueprint, request, render_template, redirect, url_for, current_app
from flask_login import login_required
from exchangelib import Credentials, Account, DELEGATE, Configuration, NTLM
from exchangelib.protocol import BaseProtocol, NoVerifyHTTPAdapter
from dotenv import load_dotenv
import warnings
import urllib3

# Suppress SSL verification warnings (from provjeri_email.py)
warnings.filterwarnings('ignore', category=urllib3.exceptions.InsecureRequestWarning)
BaseProtocol.HTTP_ADAPTER_CLS = NoVerifyHTTPAdapter

# Load environment variables from .env file (provjeri_email.py pattern)
dotenv_path = Path(__file__).parent.parent / '.env'
load_dotenv(dotenv_path=dotenv_path)

# Create the blueprint
emails_bp = Blueprint('emails', __name__)

def clean_email_content(content):
    """Remove CID references and image attachments from email content (from provjeri_email.py)"""
    if not content:
        return content
    
    # Remove CID references like "cid:image002.png@01DBE5BA.69A0DF70"
    content = re.sub(r'cid:[^@\s]+@[A-F0-9]{8}\.[A-F0-9]{8}', '', content)
    
    # Remove CID references without the @ part like "cid:image001.png"
    content = re.sub(r'cid:[^\s<>"\']+', '', content)
    
    # Remove standalone image file references like "image002.png"
    content = re.sub(r'\b\w+\.(png|jpg|jpeg|gif|bmp|tiff|svg)\b', '', content, flags=re.IGNORECASE)
    
    # Remove HTML img tags with cid sources
    content = re.sub(r'<img[^>]+src=["\']cid:[^"\']*["\'][^>]*>', '', content, flags=re.IGNORECASE)
    
    # Remove empty HTML tags left behind
    content = re.sub(r'<(\w+)[^>]*>\s*</\1>', '', content)
    
    # Clean up multiple whitespaces and newlines left by removals
    content = re.sub(r'\s+', ' ', content)
    content = re.sub(r'\n\s*\n', '\n', content)
    
    # Remove any remaining isolated cid: references
    content = re.sub(r'\bcid:\S*', '', content, flags=re.IGNORECASE)
    
    return content.strip()

def get_db_connection():
    """Get database connection using environment variables (enhanced from provjeri_email.py logic)"""
    try:
        # Try using environment variables first
        conn = psycopg2.connect(
            host=os.getenv('DB_HOST'),
            port=int(os.getenv('DB_PORT', '5432')),
            database=os.getenv('DB_NAME'),
            user=os.getenv('DB_USER'),
            password=os.getenv('DB_PASSWORD')
        )
        return conn
    except Exception as e:
        print(f"Error connecting to database with env vars: {e}")
        # Fallback to alternative env variable names if needed
        try:
            conn = psycopg2.connect(
                host=os.getenv('PG_HOST', 'localhost'),
                port=int(os.getenv('PG_PORT', '5432')),
                database=os.getenv('PG_DB_NAME'),
                user=os.getenv('PG_USER'),
                password=os.getenv('PG_PASSWORD')
            )
            return conn
        except Exception as e2:
            print(f"Error with fallback connection: {e2}")
            raise e2

def sanitize_filename(filename):
    """Sanitize filename for filesystem compatibility"""
    name, ext = os.path.splitext(filename)
    name = re.sub(r'[^a-zA-Z0-9\._-]', '', name)
    name = re.sub(r'\s+', '_', name)
    name = name.replace('.', '_')
    sanitized = name + ext
    sanitized = re.sub(r'_+', '_', sanitized)
    return sanitized.strip('._')

@emails_bp.route('/emails')
@login_required
def emails():
    """Display emails with pagination (enhanced with provjeri_email.py logic)"""
    try:
        # Get pagination parameters
        page = request.args.get('page', 1, type=int)
        per_page = 25  # Show 25 emails per page
        
        conn = get_db_connection()
        cur = conn.cursor()
        
        # First, get the total count of emails (with error handling)
        cur.execute('SELECT COUNT(*) FROM emails')
        result = cur.fetchone()
        total_emails = result[0] if result and result[0] is not None else 0
        
        # Calculate pagination values (improved from provjeri_email.py)
        total_pages = max(1, (total_emails + per_page - 1) // per_page) if total_emails > 0 else 1
        offset = (page - 1) * per_page
        
        # Get emails with pagination
        cur.execute('''
            SELECT e.*, COALESCE(string_agg(a.filename, ','), '') as attachment_names,
                   COALESCE(string_agg(a.local_path, ','), '') as attachment_paths
            FROM emails e
            LEFT JOIN attachments a ON e.id = a.email_id
            GROUP BY e.id, e.sender, e.subject, e.body, e.received_date
            ORDER BY e.received_date DESC
            LIMIT %s OFFSET %s
        ''', (per_page, offset))
        emails = cur.fetchall()
        
        # Store column names for later use
        column_names = [desc[0] for desc in cur.description]
        
        cur.close()
        conn.close()
        
        email_list = []
        for email in emails:
            email_dict = dict(zip(column_names, email))
            
            # Clean email content (from provjeri_email.py)
            if email_dict.get('body'):
                email_dict['body'] = clean_email_content(email_dict['body'])
            
            # Process attachments
            if email_dict['attachment_names']:
                email_dict['attachments'] = []
                names = email_dict['attachment_names'].split(',')
                paths = email_dict['attachment_paths'].split(',')
                for name, path in zip(names, paths):
                    saved_name = Path(path).name
                    email_dict['attachments'].append({
                        'filename': name,
                        'safe_name': saved_name
                    })
            else:
                email_dict['attachments'] = []
            email_list.append(email_dict)
        
        return render_template('email_view.html', 
                             emails=email_list,
                             page=page,
                             per_page=per_page,
                             total_emails=total_emails,
                             total_pages=total_pages,
                             email_account=os.getenv('EMAIL_ACCOUNT', 'Not configured'),
                             email_username=os.getenv('EMAIL_USERNAME', 'Not configured'))
        
    except Exception as e:
        print(f"Error in emails route: {str(e)}")
        # Return safe default view (provjeri_email.py error handling pattern)
        return render_template('email_view.html', 
                             emails=[],
                             page=1,
                             per_page=25,
                             total_emails=0,
                             total_pages=1,
                             error_message=f"Error loading emails: {str(e)}",
                             email_account=os.getenv('EMAIL_ACCOUNT', 'Not configured'),
                             email_username=os.getenv('EMAIL_USERNAME', 'Not configured'))
    finally:
        # Clean up database connection (provjeri_email.py pattern)
        if 'cur' in locals():
            cur.close()
        if 'conn' in locals():
            conn.close()

@emails_bp.route('/check_emails')
@login_required
def check_emails_route():
    """Route to trigger email checking (enhanced with provjeri_email.py logic)"""
    try:
        from flask import flash, jsonify
        print("Starting email check from blueprint...")
        result = check_emails()
        
        # Check if this is an AJAX request (provjeri_email.py pattern)
        is_ajax = request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        
        if result and result.get('success'):
            message = ""
            if result.get('emails_added', 0) > 0:
                message = f"Successfully refreshed emails! Added {result['emails_added']} new emails and {result['attachments_added']} attachments. Processed {result['emails_processed']} total emails."
                if not is_ajax:
                    flash(message, "success")
            else:
                message = f"Email refresh completed. No new emails found. Processed {result.get('emails_processed', 0)} emails."
                if not is_ajax:
                    flash(message, "info")
            
            if is_ajax:
                return jsonify({
                    'success': True,
                    'message': message,
                    'emails_added': result.get('emails_added', 0),
                    'attachments_added': result.get('attachments_added', 0),
                    'emails_processed': result.get('emails_processed', 0)
                })
        else:
            error_msg = result.get('error', 'Unknown error') if result else 'Unknown error'
            message = f"Error refreshing emails: {error_msg}"
            if not is_ajax:
                flash(message, "error")
            
            if is_ajax:
                return jsonify({
                    'success': False,
                    'message': message,
                    'error': error_msg
                }), 500
            
    except Exception as e:
        from flask import flash, jsonify
        error_msg = f"Error refreshing emails: {str(e)}"
        print(error_msg)
        
        # Check if this is an AJAX request
        is_ajax = request.headers.get('Content-Type') == 'application/json' or request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        
        if not is_ajax:
            flash(error_msg, "error")
        
        if is_ajax:
            return jsonify({
                'success': False,
                'message': error_msg,
                'error': str(e)
            }), 500
    
    # For non-AJAX requests, redirect back to emails page
    return redirect(url_for('emails.emails'))

def check_emails():
    """Check for new emails from Exchange server (enhanced with provjeri_email.py logic)"""
    print(f"\n=== Email Check Started at {datetime.now()} ===")
    try:
        # Get Exchange credentials from environment (provjeri_email.py pattern)
        USERNAME = os.getenv('EMAIL_USERNAME')
        PASSWORD = os.getenv('EMAIL_PASSWORD')
        EMAIL_ACCOUNT = os.getenv('EMAIL_ACCOUNT')
        EXCHANGE_SERVER = os.getenv('EXCHANGE_SERVER')
        ATTACHMENT_DIR = os.getenv('ATTACHMENT_DIR', './attachments')
        
        # Validate credentials (provjeri_email.py validation)
        if not all([EXCHANGE_SERVER, USERNAME, PASSWORD, EMAIL_ACCOUNT]):
            print("❌ Error: Email credentials not found in .env file")
            print("Required variables: EXCHANGE_SERVER, EMAIL_USERNAME, EMAIL_PASSWORD, EMAIL_ACCOUNT")
            return {
                'success': False,
                'error': 'Missing email credentials in .env file'
            }
        
        print(f"🔗 Connecting to Exchange server: {EXCHANGE_SERVER}")
        print(f"📧 Email account: {EMAIL_ACCOUNT}")
        print(f"👤 Username: {USERNAME}")
        
        # Create credentials and account (provjeri_email.py simplified approach)
        credentials = Credentials(username=USERNAME, password=PASSWORD)
        config = Configuration(server=EXCHANGE_SERVER, credentials=credentials, auth_type=NTLM)
        account = Account(
            primary_smtp_address=EMAIL_ACCOUNT,
            config=config,
            autodiscover=False,
            access_type=DELEGATE
        )
        
        # Test connection (provjeri_email.py pattern)
        try:
            _ = account.inbox.total_count
            print(f"✅ Successfully connected to Exchange server")
        except Exception as e:
            print(f"❌ Connection test failed: {str(e)}")
            return {
                'success': False,
                'error': f'Exchange connection failed: {str(e)}'
            }
        
        # Get database connection
        conn = get_db_connection()
        cur = conn.cursor()
        
        # Define timezones (from provjeri_email.py)
        sarajevo_tz = pytz.timezone('Europe/Sarajevo')  # Central European Time (CET/CEST) - for display
        istanbul_tz = pytz.timezone('Europe/Istanbul')  # Turkey Time (TRT) - for checking
        utc_tz = pytz.utc
        
        # Get current time in Istanbul timezone for checking (provjeri_email.py pattern)
        now_istanbul = datetime.now(istanbul_tz)  # Primary time for checking
        now_sarajevo = now_istanbul.astimezone(sarajevo_tz)  # Convert for display
        now_utc = now_istanbul.astimezone(utc_tz)
        
        print(f"🕐 Check time (Istanbul): {now_istanbul.strftime('%Y-%m-%d %H:%M:%S %Z')} (primary)")
        print(f"🕐 Display time (Sarajevo): {now_sarajevo.strftime('%Y-%m-%d %H:%M:%S %Z')} (for presentation)")
        print(f"🕐 UTC time: {now_utc.strftime('%Y-%m-%d %H:%M:%S %Z')} (for Exchange)")
        
        # Get the latest email's received_date from the emails table
        cur.execute('SELECT MAX(received_date) FROM emails')
        result = cur.fetchone()
        
        # Use Istanbul time as the current time reference for checking (as requested)
        now = now_utc  # Use UTC for Exchange queries
        
        print(f"🎯 Strategy: Check by Istanbul time, Present as Sarajevo time")
        print(f"🕐 Using Istanbul time as check reference: {now_istanbul.strftime('%Y-%m-%d %H:%M:%S %Z')}")
        print(f"🕐 Will present results in Sarajevo time: {now_sarajevo.strftime('%Y-%m-%d %H:%M:%S %Z')}")
        
        if result and result[0]:
            # Use the latest email's received_date as the starting point
            last_fetch_time = result[0]
            # Convert string to datetime if needed
            if isinstance(last_fetch_time, str):
                last_fetch_time = datetime.strptime(last_fetch_time, '%Y-%m-%d %H:%M:%S')
                last_fetch_time = last_fetch_time.replace(tzinfo=utc_tz)
            elif last_fetch_time.tzinfo is None:
                last_fetch_time = last_fetch_time.replace(tzinfo=utc_tz)
            else:
                last_fetch_time = last_fetch_time.astimezone(utc_tz)
            
            # Show times in Istanbul (check) and Sarajevo (display) timezone for user readability
            last_fetch_istanbul = last_fetch_time.astimezone(istanbul_tz)
            last_fetch_sarajevo = last_fetch_time.astimezone(sarajevo_tz)
            
            print(f"📅 Last email in database was at:")
            print(f"   Display (Sarajevo): {last_fetch_sarajevo.strftime('%Y-%m-%d %H:%M:%S %Z')}")
            print(f"   Check (Istanbul): {last_fetch_istanbul.strftime('%Y-%m-%d %H:%M:%S %Z')}")
            print(f"   UTC: {last_fetch_time.strftime('%Y-%m-%d %H:%M:%S %Z')}")
            print(f"🔍 Fetching emails from {last_fetch_istanbul.strftime('%H:%M:%S')} to {now_istanbul.strftime('%H:%M:%S')} (Istanbul check time)")
            print(f"📋 Will present as: {last_fetch_sarajevo.strftime('%H:%M:%S')} to {now_sarajevo.strftime('%H:%M:%S')} (Sarajevo display time)")
            
            # Calculate duration
            duration = now_utc - last_fetch_time
            duration_hours = duration.total_seconds() / 3600
            print(f"📊 Time range duration: {duration_hours:.1f} hours")
        else:
            # If no emails exist, start from 7 days ago
            last_fetch_time = now_utc - timedelta(days=7)
            last_fetch_istanbul = last_fetch_time.astimezone(istanbul_tz)
            last_fetch_sarajevo = last_fetch_time.astimezone(sarajevo_tz)
            print(f"🆕 No emails in database, fetching from 7 days ago:")
            print(f"   From (Istanbul check): {last_fetch_istanbul.strftime('%Y-%m-%d %H:%M:%S %Z')}")
            print(f"   To (Istanbul check): {now_istanbul.strftime('%Y-%m-%d %H:%M:%S %Z')}")
            print(f"   Display (Sarajevo): {last_fetch_sarajevo.strftime('%Y-%m-%d %H:%M:%S %Z')} to {now_sarajevo.strftime('%Y-%m-%d %H:%M:%S %Z')}")
            print(f"   Duration: 7 days")
        
        # Search only DIREKTNO folder (provjeri_email.py pattern)
        folders_to_search = []        
        print("📂 Searching only DIREKTNO folder...")
        
        # Search only DIREKTNO folder
        try:
            direktno_folder = None
            for folder in account.root.walk():
                if folder.name == "DIREKTNO":
                    direktno_folder = folder
                    break
            
            if direktno_folder:
                folders_to_search.append(("DIREKTNO", direktno_folder))
                print(f"✅ Found DIREKTNO folder - will search only this folder")
            else:
                print(f"❌ DIREKTNO folder not found - falling back to Inbox")
                folders_to_search.append(("Inbox", account.inbox))
        except Exception as e:
            print(f"❌ Error accessing DIREKTNO folder: {e} - falling back to Inbox")
            folders_to_search.append(("Inbox", account.inbox))
        
        print(f"📂 Will search {len(folders_to_search)} folder(s)")
        print()
        
        # Collect all emails from all folders
        all_emails = []
        total_found = 0
        
        for folder_name, folder in folders_to_search:
            try:
                print(f"🔍 Searching {folder_name}...")
                folder_emails = folder.filter(
                    datetime_received__gte=last_fetch_time,
                    datetime_received__lte=now
                ).order_by('-datetime_received')
                
                folder_count = 0
                for email in folder_emails:
                    all_emails.append((folder_name, email))
                    folder_count += 1
                    total_found += 1
                
                print(f"   📧 Found {folder_count} emails in {folder_name}")
                
            except Exception as e:
                print(f"   ❌ Error searching {folder_name}: {e}")
        
        # Sort all emails by received date (newest first)
        all_emails.sort(key=lambda x: x[1].datetime_received, reverse=True)
        
        print(f"📧 Total emails found across all folders: {total_found}")
        print()
        
        email_count = 0
        attachment_count = 0
        processed_count = 0
        skipped_count = 0
        dmuftic_emails = 0
        
        for folder_name, item in all_emails:
            processed_count += 1
            sender_email = str(item.sender.email_address).lower()
            
            # Skip emails from hd@ziraatbank.ba ONLY (keep emails from dmuftic@ziraatbank.ba)
            if sender_email == 'hd@ziraatbank.ba':
                print(f"⏭️  Skipping email from {sender_email} (filtered out - hd account)")
                skipped_count += 1
                continue
            
            # Special note for emails from dmuftic to dmuftic (sent to self)
            if sender_email == 'dmuftic@ziraatbank.ba':
                print(f"📧 Processing email from dmuftic@ziraatbank.ba (sent to self)")
                dmuftic_emails += 1
            
            # Convert email received time to Sarajevo timezone for display (as requested)
            email_received_utc = item.datetime_received
            if email_received_utc.tzinfo is None:
                email_received_utc = email_received_utc.replace(tzinfo=utc_tz)
            
            # Convert to both Istanbul and Sarajevo for processing and display
            email_received_istanbul = email_received_utc.astimezone(istanbul_tz)
            email_received_sarajevo = email_received_utc.astimezone(sarajevo_tz)
            
            received_date_str = email_received_utc.strftime('%Y-%m-%d %H:%M:%S')
            print(f"\n🔍 Checking email from {sender_email} (found in {folder_name})")
            print(f"   📅 Received (Sarajevo): {email_received_sarajevo.strftime('%Y-%m-%d %H:%M:%S %Z')} (display time)")
            print(f"   📅 Received (Istanbul): {email_received_istanbul.strftime('%Y-%m-%d %H:%M:%S %Z')} (check time)")
            print(f"   📅 UTC time: {received_date_str}")
            
            # Handle null/empty subjects
            email_subject = item.subject if item.subject is not None else "(No Subject)"
            print(f"   📋 Subject: {email_subject}")
            
            # Check if email already exists in database (enhanced check with message_id from provjeri_email.py)
            message_id = getattr(item, 'message_id', '') or f"{sender_email}_{email_subject}_{received_date_str}"
            cur.execute('SELECT id FROM emails WHERE subject=%s AND sender=%s AND received_date=%s',
                        (email_subject, sender_email, received_date_str))
            if cur.fetchone() is None:
                print(f"✅ Processing new email:")
                print(f"   From: {sender_email}")
                print(f"   Subject: {email_subject}")
                print(f"   Received: {received_date_str}")
                
                # Handle null/empty body content (clean with provjeri_email.py function)
                email_body = item.body if item.body is not None else ""
                if email_body:
                    email_body = clean_email_content(email_body)
                
                cur.execute('''
                INSERT INTO emails (sender, subject, body, received_date)
                VALUES (%s, %s, %s, %s) RETURNING id
                ''', (sender_email, email_subject, email_body, received_date_str))
                email_id = cur.fetchone()[0]
                email_count += 1
                conn.commit()
                
                # Process attachments (enhanced with provjeri_email.py pattern)
                for attachment in item.attachments:
                    if hasattr(attachment, 'content'):
                        sender_prefix = sender_email.split('@')[0]
                        safe_name = f"{sender_prefix}_{sanitize_filename(attachment.name)}"
                        filepath = os.path.join(ATTACHMENT_DIR, safe_name)
                        
                        # Create attachments directory if it doesn't exist (provjeri_email.py pattern)
                        os.makedirs(ATTACHMENT_DIR, exist_ok=True)
                        
                        with open(filepath, 'wb') as f:
                            f.write(attachment.content)
                        cur.execute('''
                        INSERT INTO attachments (email_id, filename, local_path)
                        VALUES (%s, %s, %s)
                        ''', (email_id, attachment.name, filepath))
                        attachment_count += 1
                conn.commit()
            else:
                print(f"⏭️  Email already exists in database")
        
        print(f"\n📊 === FETCH SUMMARY ===")
        print(f"   📧 Total emails processed: {processed_count}")
        print(f"   ✅ New emails added: {email_count}")
        print(f"   📎 New attachments added: {attachment_count}")
        print(f"   👤 Emails from dmuftic@ziraatbank.ba (sent to self): {dmuftic_emails}")
        print(f"   ⏭️  Emails skipped (hd@ziraatbank.ba): {skipped_count}")
        print(f"   🕐 Fetch completed at:")
        print(f"      Sarajevo time: {datetime.now(sarajevo_tz).strftime('%Y-%m-%d %H:%M:%S %Z')} (display time)")
        print(f"      Istanbul time: {datetime.now(istanbul_tz).strftime('%Y-%m-%d %H:%M:%S %Z')} (check time)")
        print(f"   🎯 Time zones: Check by Istanbul, Display by Sarajevo")
        cur.close()
        conn.close()
        print("\n=== Email Check Complete ===")
        
        # Return summary information (provjeri_email.py pattern)
        return {
            'success': True,
            'emails_processed': processed_count,
            'emails_added': email_count,
            'attachments_added': attachment_count,
            'dmuftic_emails': dmuftic_emails,
            'skipped_emails': skipped_count
        }
        
    except Exception as e:
        print(f"\nError checking emails: {str(e)}")
        if 'cur' in locals():
            cur.close()
        if 'conn' in locals():
            conn.close()
        
        # Return error information (provjeri_email.py pattern)
        return {
            'success': False,
            'error': str(e)
        }
