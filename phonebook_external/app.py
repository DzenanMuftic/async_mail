"""
External Phonebook Flask Application
"""

import os
import sys
from pathlib import Path
from datetime import datetime
import uuid
from werkzeug.utils import secure_filename
import threading
import time

# Add parent directory to path for shared modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from flask import Flask, render_template, request, jsonify, send_from_directory
from dotenv import load_dotenv
from database import init_database, get_db_connection, close_db_connection
from sync_manager import SyncManager
from shared.email_utils import get_sync_emails, extract_attachments_from_email
from shared.xml_utils import parse_sync_xml

# Load environment variables
dotenv_path = Path(__file__).parent.parent / '.env'
load_dotenv(dotenv_path=dotenv_path)

# Initialize Flask app
app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50 MB max upload
app.config['JSON_SORT_KEYS'] = False

# Configuration
EXTERNAL_PORT = int(os.getenv('EXTERNAL_FLASK_PORT', 8021))
DB_PATH = os.getenv('EXTERNAL_DB_PATH', './phonebook_external/phonebook_external.db')
UPLOAD_DIR = os.getenv('EXTERNAL_UPLOAD_DIR', './phonebook_external/uploads')
EXTERNAL_EMAIL = os.getenv('EXTERNAL_EMAIL', 'external_phonebook@ziraatbank.ba')
INTERNAL_EMAIL = os.getenv('INTERNAL_EMAIL', 'internal_phonebook@ziraatbank.ba')
SYNC_EMAIL = os.getenv('SYNC_SOURCE_EMAIL', 'dmuftic@ziraatbank.ba')

# Initialize database
init_database(DB_PATH)

# Initialize sync manager
sync_manager = SyncManager(DB_PATH, 'external', UPLOAD_DIR, SYNC_EMAIL)

ALLOWED_EXTENSIONS = {'pdf'}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route('/')
def index():
    """Display phonebook with contacts."""
    try:
        db = get_db_connection(DB_PATH)
        cursor = db.cursor()

        cursor.execute('''
            SELECT c.id, c.name, c.phone, c.email, c.company, c.modified_at,
                   COUNT(p.id) as pdf_count
            FROM contacts c
            LEFT JOIN pdfs p ON c.id = p.contact_id
            GROUP BY c.id
            ORDER BY c.name
        ''')

        contacts = []
        for row in cursor.fetchall():
            contact = dict(row)
            # Get PDFs for this contact
            cursor.execute('SELECT id, filename, access_url FROM pdfs WHERE contact_id=?', (row['id'],))
            contact['pdfs'] = [dict(p) for p in cursor.fetchall()]
            contacts.append(contact)

        close_db_connection(db)
        return render_template('index.html', contacts=contacts, instance='external')

    except Exception as e:
        return f"Error: {str(e)}", 500


@app.route('/api/contacts', methods=['GET', 'POST'])
def contacts_api():
    """API for contacts."""
    db = get_db_connection(DB_PATH)

    if request.method == 'GET':
        try:
            cursor = db.cursor()
            cursor.execute('SELECT id, name, phone, email, company, modified_at FROM contacts ORDER BY name')
            contacts = [dict(row) for row in cursor.fetchall()]
            close_db_connection(db)
            return jsonify(contacts)
        except Exception as e:
            close_db_connection(db)
            return jsonify({'error': str(e)}), 500

    elif request.method == 'POST':
        try:
            data = request.get_json()
            name = data.get('name', '').strip()
            phone = data.get('phone', '').strip()
            email = data.get('email', '').strip()
            company = data.get('company', '').strip()

            if not name:
                return jsonify({'error': 'Name is required'}), 400

            sync_id = str(uuid.uuid4())
            now = datetime.utcnow().isoformat() + 'Z'

            cursor = db.cursor()
            cursor.execute('''
                INSERT INTO contacts (name, phone, email, company, sync_id, modified_at)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (name, phone, email, company, sync_id, now))
            db.commit()

            contact_id = cursor.lastrowid
            close_db_connection(db)

            return jsonify({
                'id': contact_id,
                'name': name,
                'phone': phone,
                'email': email,
                'company': company,
                'sync_id': sync_id
            }), 201

        except Exception as e:
            close_db_connection(db)
            return jsonify({'error': str(e)}), 500


@app.route('/api/contacts/<int:contact_id>', methods=['PUT', 'DELETE'])
def contact_detail(contact_id):
    """API for individual contact."""
    db = get_db_connection(DB_PATH)

    if request.method == 'PUT':
        try:
            data = request.get_json()
            name = data.get('name', '').strip()
            phone = data.get('phone', '').strip()
            email = data.get('email', '').strip()
            company = data.get('company', '').strip()

            if not name:
                return jsonify({'error': 'Name is required'}), 400

            now = datetime.utcnow().isoformat() + 'Z'

            cursor = db.cursor()
            cursor.execute('''
                UPDATE contacts
                SET name=?, phone=?, email=?, company=?, modified_at=?
                WHERE id=?
            ''', (name, phone, email, company, now, contact_id))
            db.commit()

            close_db_connection(db)
            return jsonify({'success': True}), 200

        except Exception as e:
            close_db_connection(db)
            return jsonify({'error': str(e)}), 500

    elif request.method == 'DELETE':
        try:
            cursor = db.cursor()
            # Delete associated PDFs first
            cursor.execute('DELETE FROM pdfs WHERE contact_id=?', (contact_id,))
            # Delete contact
            cursor.execute('DELETE FROM contacts WHERE id=?', (contact_id,))
            db.commit()

            close_db_connection(db)
            return jsonify({'success': True}), 200

        except Exception as e:
            close_db_connection(db)
            return jsonify({'error': str(e)}), 500


@app.route('/api/upload', methods=['POST'])
def upload_file():
    """Upload PDF file."""
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400

        file = request.files['file']
        contact_id = request.form.get('contact_id')

        if not file or not allowed_file(file.filename):
            return jsonify({'error': 'Invalid file type. Only PDF files allowed.'}), 400

        # Create unique directory for contact's files
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        file_id = str(uuid.uuid4())
        contact_upload_dir = os.path.join(UPLOAD_DIR, file_id)
        os.makedirs(contact_upload_dir, exist_ok=True)

        filename = secure_filename(file.filename)
        filepath = os.path.join(contact_upload_dir, filename)
        file.save(filepath)

        # Get file size
        file_size = os.path.getsize(filepath)
        
        # Check file size (50 MB max)
        if file_size > 50 * 1024 * 1024:
            os.remove(filepath)  # Delete the file
            return jsonify({'error': 'File too large. Max 50 MB.'}), 400

        # Store in database
        db = get_db_connection(DB_PATH)
        cursor = db.cursor()

        cursor.execute('''
            INSERT INTO pdfs (contact_id, filename, file_path, file_size, access_url, sync_id)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (contact_id, filename, filepath, file_size, f'/uploads/{file_id}/{filename}', str(uuid.uuid4())))
        db.commit()
        close_db_connection(db)

        return jsonify({
            'success': True,
            'filename': filename,
            'file_id': file_id,
            'url': f'/uploads/{file_id}/{filename}'
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/uploads/<path:filepath>')
def download_file(filepath):
    """Download uploaded PDF."""
    try:
        # Security: prevent directory traversal
        full_path = os.path.join(UPLOAD_DIR, filepath)
        if not os.path.abspath(full_path).startswith(os.path.abspath(UPLOAD_DIR)):
            return "Access denied", 403

        if not os.path.exists(full_path):
            return "File not found", 404

        directory = os.path.dirname(full_path)
        filename = os.path.basename(full_path)
        return send_from_directory(directory, filename)

    except Exception as e:
        return f"Error: {str(e)}", 500


@app.route('/api/sync/send', methods=['POST'])
def sync_send():
    """Send sync email to Internal instance via SMTP."""
    try:
        print("\n" + "="*60)
        print("SYNC SEND REQUEST")
        print("="*60)
        
        db = get_db_connection(DB_PATH)
        
        print(f"📧 Sync Details:")
        print(f"   From: {EXTERNAL_EMAIL} (zbmail@bih.net.ba)")
        print(f"   To: {INTERNAL_EMAIL} (dmuftic@ziraatbank.ba)")
        print(f"   Server: {os.getenv('SMTP_SERVER')}:{os.getenv('SMTP_PORT')}")
        
        result = sync_manager.send_sync(
            db,
            to_email=INTERNAL_EMAIL,  # Send to Internal instance
            from_email=EXTERNAL_EMAIL,  # zbmail@bih.net.ba
            username=os.getenv('EMAIL_USERNAME'),
            password=os.getenv('EMAIL_PASSWORD'),
            server=os.getenv('SMTP_SERVER')
        )

        close_db_connection(db)
        
        status_code = 200 if result['success'] else 500
        print(f"\n{'✅' if result['success'] else '❌'} Response: {status_code}")
        print("="*60 + "\n")
        
        return jsonify(result), status_code

    except Exception as e:
        print(f"\n❌ Exception in sync_send: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500
        return jsonify({'error': str(e)}), 500


@app.route('/api/sync/status', methods=['GET'])
def sync_status():
    """Get sync status and log."""
    try:
        db = get_db_connection(DB_PATH)
        cursor = db.cursor()

        cursor.execute('''
            SELECT id, sync_direction, status, created_at, error_message
            FROM sync_log
            ORDER BY created_at DESC
            LIMIT 20
        ''')

        logs = [dict(row) for row in cursor.fetchall()]
        close_db_connection(db)

        return jsonify(logs), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


def check_for_sync_emails():
    """Check for sync emails and process them."""
    try:
        print("[DEBUG] Connecting to Exchange to fetch emails...")
        
        # Get Exchange account directly to check multiple folders
        from shared.email_utils import get_exchange_account
        
        account = get_exchange_account(
            email_account=SYNC_EMAIL,
            username=os.getenv('EMAIL_USERNAME'),
            password=os.getenv('EMAIL_PASSWORD'),
            server=os.getenv('EXCHANGE_SERVER')
        )
        
        if not account:
            print("[DEBUG] Failed to connect to Exchange")
            return 0
        
        print(f"[DEBUG] Connected! Checking Inbox ({account.inbox.total_count}) and Sent ({account.sent.total_count})")
        
        # Check both Inbox and Sent Items (sent-to-self emails go to Sent)
        all_emails = []
        
        # Check Sent Items first (this is where self-sent emails go)
        print("[DEBUG] Fetching from Sent Items...")
        sent_emails = list(account.sent.filter(subject__contains='Phonebook Sync').order_by('-datetime_received')[:20])
        all_emails.extend(sent_emails)
        print(f"[DEBUG] Found {len(sent_emails)} Phonebook Sync emails in Sent Items")
        
        # Also check Inbox
        print("[DEBUG] Fetching from Inbox...")
        inbox_emails = list(account.inbox.filter(subject__contains='Phonebook Sync').order_by('-datetime_received')[:20])
        all_emails.extend(inbox_emails)
        print(f"[DEBUG] Found {len(inbox_emails)} Phonebook Sync emails in Inbox")

        print(f"[DEBUG] Total: {len(all_emails)} sync emails to process")
        
        if not all_emails:
            print("[DEBUG] No sync emails found")
            return 0

        processed_count = 0
        for idx, email in enumerate(all_emails):
            email_subject = str(email.subject)
            print(f"[DEBUG] Checking email {idx+1}: {email_subject}")
            
            # Check if it's FROM internal instance (look for "internal" in subject)
            if 'internal' not in email_subject.lower():
                print(f"[DEBUG]   -> Skipped: not from internal instance")
                continue

            # EARLY DUPLICATE CHECK: Check if this email subject was already processed
            db = get_db_connection(DB_PATH)
            cursor = db.cursor()
            cursor.execute('SELECT id FROM processed_emails WHERE email_subject = ?', (email_subject,))
            if cursor.fetchone():
                close_db_connection(db)
                print(f"[DEBUG]   -> Skipped: email already processed (subject match)")
                continue
            close_db_connection(db)

            print(f"[DEBUG]   -> This is a valid sync email from internal instance!")
            # Extract attachments
            temp_dir = os.path.join(UPLOAD_DIR, 'temp_sync')
            attachments = extract_attachments_from_email(email, temp_dir)

            if attachments:
                # Find XML file
                xml_file = None
                for filename, filepath in attachments:
                    if filename == 'phonebook_sync.xml':
                        xml_file = filepath
                        break

                if xml_file:
                    print(f"[DEBUG]   -> Found XML file, processing sync...")
                    # Process the sync
                    db = get_db_connection(DB_PATH)
                    result = sync_manager.process_sync_email(db, email, attachments)
                    
                    if result.get('success'):
                        processed_count += 1
                        # Mark this email as processed to prevent future reprocessing
                        cursor = db.cursor()
                        try:
                            cursor.execute('INSERT INTO processed_emails (email_subject, sync_id) VALUES (?, ?)',
                                           (email_subject, result.get('sync_id', '')))
                            db.commit()
                        except Exception:
                            pass  # Ignore if already exists (UNIQUE constraint)
                        
                        msg = f"new={result.get('new_contacts', 0)}, updated={result.get('updated_contacts', 0)}, files={result.get('files_processed', 0)}"
                        print(f"✓ Processed sync email from {email.sender.email_address}: {msg}")
                    elif 'already processed' in str(result.get('error', '')):
                        print(f"⊘ Skipped: {result.get('error')}")
                    else:
                        print(f"✗ Error processing sync: {result.get('error')}")
                    
                    close_db_connection(db)

                # Clean up temp files
                import shutil
                if os.path.exists(temp_dir):
                    shutil.rmtree(temp_dir)

        print(f"[DEBUG] Email check complete - processed {processed_count} emails")
        return processed_count

    except Exception as e:
        print(f"Error checking for sync emails: {e}")
        import traceback
        traceback.print_exc()
        return 0


@app.route('/api/sync/receive', methods=['POST'])
def sync_receive():
    """Manually trigger sync email checking."""
    import io
    import sys
    
    # Capture print statements
    log_capture = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = log_capture
    
    print("🔔 [EXTERNAL] /api/sync/receive called - starting email check...")
    try:
        processed = check_for_sync_emails()
        print(f"✓ [EXTERNAL] Email check completed - {processed} emails processed")
        
        # Restore stdout
        sys.stdout = old_stdout
        logs = log_capture.getvalue().split('\n')
        
        return jsonify({
            'success': True,
            'processed': processed,
            'message': f'Checked for sync emails - {processed} processed',
            'logs': logs
        }), 200
    except Exception as e:
        sys.stdout = old_stdout
        logs = log_capture.getvalue().split('\n')
        print(f"✗ [EXTERNAL] Error in sync_receive: {e}")
        
        return jsonify({
            'success': False,
            'error': str(e),
            'logs': logs
        }), 500


@app.template_filter('datetimeformat')
def datetimeformat(value):
    """Format datetime for display."""
    if not value:
        return ''
    try:
        if isinstance(value, str):
            dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        else:
            dt = value
        return dt.strftime('%Y-%m-%d %H:%M:%S')
    except:
        return str(value)


if __name__ == '__main__':
    print(f"Starting External Phonebook on port {EXTERNAL_PORT}")
    print(f"Database: {DB_PATH}")
    print(f"Upload directory: {UPLOAD_DIR}")
    app.run(host='0.0.0.0', port=int(EXTERNAL_PORT))
