"""
Sync manager for phonebook - handles email-based synchronization
"""

import os
import hashlib
from datetime import datetime
from pathlib import Path
import json
import uuid

from shared.xml_utils import create_sync_xml, parse_sync_xml
from shared.email_utils import send_email_with_attachments
from shared.constants import (
    SYNC_EMAIL_SUBJECT_TEMPLATE,
    SYNC_EMAIL_BODY_TEMPLATE,
    SYNC_DIRECTION_SENT,
    SYNC_DIRECTION_RECEIVED,
    SYNC_STATUS_SUCCESS,
    SYNC_STATUS_FAILED,
    CONFLICT_AUTO_MERGED,
    CONFLICT_MANUAL_REVIEW,
    CONFLICT_THRESHOLD_SECONDS
)


class SyncManager:
    def __init__(self, db_path, instance_name, upload_dir, sync_email):
        self.db_path = db_path
        self.instance_name = instance_name  # "internal" or "external"
        self.upload_dir = upload_dir
        self.sync_email = sync_email
        os.makedirs(upload_dir, exist_ok=True)

    def calculate_file_hash(self, file_path):
        """Calculate SHA256 hash of file."""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    def prepare_sync_email(self, db, to_email, max_email_size=10485760):
        """
        Prepare sync email with contacts and PDFs.

        Args:
            db: Database connection
            to_email: Recipient email
            max_email_size: Max size per email (10 MB default)

        Returns:
            List of email dictionaries to send
        """
        cursor = db.cursor()

        # Get all contacts
        cursor.execute('''
            SELECT id, sync_id, name, phone, email, company, modified_at
            FROM contacts
            ORDER BY modified_at DESC
        ''')
        contacts = [dict(row) for row in cursor.fetchall()]

        # Get all PDFs
        cursor.execute('''
            SELECT id, contact_id, sync_id, filename, file_path, file_size
            FROM pdfs
            WHERE file_path IS NOT NULL
        ''')
        pdfs = [dict(row) for row in cursor.fetchall()]

        # Create contact list for XML
        xml_contacts = []
        for contact in contacts:
            xml_contacts.append({
                'sync_id': contact['sync_id'] or str(uuid.uuid4()),
                'name': contact['name'],
                'phone': contact['phone'] or '',
                'email': contact['email'] or '',
                'company': contact['company'] or '',
                'modified_at': contact['modified_at']
            })

        # Split PDFs into multiple emails if needed
        emails_to_send = []
        current_email_files = []
        current_email_size = 0

        for pdf in pdfs:
            file_size = pdf['file_size'] or 0

            # If adding this file exceeds max size, start new email
            if current_email_size + file_size > max_email_size and current_email_files:
                # Create email for current batch
                emails_to_send.append({
                    'files': current_email_files,
                    'size': current_email_size
                })
                current_email_files = []
                current_email_size = 0

            # Add file to current email
            file_hash = ''
            if os.path.exists(pdf['file_path']):
                file_hash = self.calculate_file_hash(pdf['file_path'])

            current_email_files.append({
                'sync_id': pdf['sync_id'] or str(uuid.uuid4()),
                'contact_sync_id': '',  # Link to contact if needed
                'filename': pdf['filename'],
                'file_size': file_size,
                'file_path': pdf['file_path'],
                'checksum': file_hash
            })
            current_email_size += file_size

        # Add final batch
        if current_email_files:
            emails_to_send.append({
                'files': current_email_files,
                'size': current_email_size
            })

        # If no files, create one email with just contacts
        if not emails_to_send:
            emails_to_send.append({
                'files': [],
                'size': 0
            })

        # Prepare email details
        sync_id = str(uuid.uuid4())
        timestamp = datetime.utcnow().isoformat() + 'Z'

        emails = []
        for idx, email_data in enumerate(emails_to_send, 1):
            xml_files = email_data['files']
            xml_str = create_sync_xml(self.instance_name, xml_contacts, xml_files)

            subject = SYNC_EMAIL_SUBJECT_TEMPLATE.format(
                source=self.instance_name,
                timestamp=timestamp
            )

            # Build file list for body
            file_list_lines = []
            for pdf in email_data['files']:
                size_mb = pdf['file_size'] / 1024 / 1024
                file_list_lines.append(f"  - {pdf['filename']} ({size_mb:.1f} MB)")

            file_list = '\n'.join(file_list_lines) if file_list_lines else "  (no files in this part)"

            body = SYNC_EMAIL_BODY_TEMPLATE.format(
                source=self.instance_name,
                timestamp=timestamp,
                sync_id=sync_id,
                contact_count=len(xml_contacts),
                file_count=email_data['size'] // (1024 * 1024) + 1 if email_data['files'] else 0,
                total_size_mb=email_data['size'] / (1024 * 1024),
                current_part=idx,
                total_parts=len(emails_to_send),
                file_list=file_list
            )

            # Prepare attachments
            attachments = [('phonebook_sync.xml', xml_str.encode())]
            for file_data in email_data['files']:
                attachments.append((file_data['filename'], file_data['file_path']))

            emails.append({
                'to_email': to_email,
                'subject': subject,
                'body': body,
                'attachments': attachments,
                'sync_id': sync_id
            })

        return emails

    def send_sync(self, db, to_email, from_email=None, username=None, password=None, server=None):
        """
        Send sync email to other instance.

        Args:
            db: Database connection
            to_email: Recipient email address
            from_email: Sender email
            username: SMTP username
            password: SMTP password
            server: SMTP server

        Returns:
            Dict with success status and details
        """
        try:
            print(f"\n📧 Preparing sync email to: {to_email}")
            emails = self.prepare_sync_email(db, to_email)
            print(f"   Prepared {len(emails)} email(s)")

            results = []
            for email_data in emails:
                print(f"\n   Sending email...")
                print(f"   - To: {email_data['to_email']}")
                print(f"   - Subject: {email_data['subject']}")
                print(f"   - Attachments: {len(email_data['attachments'])}")
                
                result = send_email_with_attachments(
                    to_email=email_data['to_email'],
                    subject=email_data['subject'],
                    body=email_data['body'],
                    attachments=email_data['attachments'],
                    from_email=from_email,
                    username=username,
                    password=password,
                    server=server
                )

                print(f"   Result: {result}")

                if result['success']:
                    # Log to database
                    cursor = db.cursor()
                    cursor.execute('''
                        INSERT INTO sync_log (sync_direction, email_id, xml_data, status, created_at, error_message)
                        VALUES (?, ?, ?, ?, ?, ?)
                    ''', (SYNC_DIRECTION_SENT, email_data['sync_id'], '', SYNC_STATUS_SUCCESS, datetime.utcnow(), None))
                    db.commit()
                    print(f"   ✅ Logged to sync_log (SENT)")
                else:
                    # Log error
                    cursor = db.cursor()
                    error_msg = result.get('error', 'Unknown error')
                    cursor.execute('''
                        INSERT INTO sync_log (sync_direction, email_id, xml_data, status, created_at, error_message)
                        VALUES (?, ?, ?, ?, ?, ?)
                    ''', (SYNC_DIRECTION_SENT, email_data['sync_id'], '', SYNC_STATUS_FAILED, datetime.utcnow(), error_msg))
                    db.commit()
                    print(f"   ❌ Logged to sync_log (FAILED): {error_msg}")

                results.append(result)

            print(f"\n✅ Sync process complete: {len(results)} email(s) sent")
            return {
                'success': all(r['success'] for r in results),
                'emails_sent': len([r for r in results if r['success']]),
                'results': results
            }

        except Exception as e:
            print(f"\n❌ Sync error: {str(e)}")
            import traceback
            traceback.print_exc()
            return {
                'success': False,
                'error': str(e)
            }

    def process_sync_email(self, db, email_content, xml_attachments):
        """
        Process received sync email and update database.

        Args:
            db: Database connection
            email_content: Email message object
            xml_attachments: List of (filename, file_path) for XML files

        Returns:
            Dict with success status and details
        """
        try:
            cursor = db.cursor()
            conflicts = []
            new_contacts = 0
            updated_contacts = 0

            # Find and parse XML attachments
            xml_data = None
            for filename, filepath in xml_attachments:
                if filename == 'phonebook_sync.xml':
                    with open(filepath, 'r') as f:
                        xml_data = parse_sync_xml(f.read())
                    break

            if not xml_data:
                return {
                    'success': False,
                    'error': 'No phonebook_sync.xml found'
                }

            # Check if this sync was already processed (prevent duplicates)
            sync_id = xml_data.get('sync_id', '')
            if sync_id:
                cursor.execute('SELECT id FROM sync_log WHERE email_id = ? AND status = ?', 
                               (sync_id, SYNC_STATUS_SUCCESS))
                if cursor.fetchone():
                    return {
                        'success': False,
                        'error': f'Sync {sync_id} already processed - skipping duplicate'
                    }

            # Process contacts
            for contact in xml_data.get('contacts', []):
                contact_sync_id = contact['sync_id']
                name = contact['name']
                phone = contact['phone']
                email = contact['email']
                company = contact['company']
                modified_at = contact['modified_at']

                # Check if contact exists
                cursor.execute('''
                    SELECT id, modified_at FROM contacts WHERE sync_id = ?
                ''', (contact_sync_id,))

                existing = cursor.fetchone()

                if existing:
                    # Contact exists - check for conflicts
                    existing_modified = existing['modified_at']
                    time_diff = abs(
                        (datetime.fromisoformat(modified_at.replace('Z', '+00:00')) -
                         datetime.fromisoformat(existing_modified.replace('Z', '+00:00'))).total_seconds()
                    )

                    if time_diff > CONFLICT_THRESHOLD_SECONDS:
                        # Auto-merge: use newer version
                        if modified_at > existing_modified:
                            cursor.execute('''
                                UPDATE contacts
                                SET name=?, phone=?, email=?, company=?, modified_at=?, last_synced_at=?, last_synced_from=?
                                WHERE sync_id=?
                            ''', (name, phone, email, company, modified_at, datetime.utcnow(), self.instance_name, contact_sync_id))
                            updated_contacts += 1
                        conflicts.append({
                            'sync_id': contact_sync_id,
                            'type': CONFLICT_AUTO_MERGED
                        })
                    else:
                        # Manual review needed
                        conflicts.append({
                            'sync_id': contact_sync_id,
                            'type': CONFLICT_MANUAL_REVIEW,
                            'message': f'Concurrent edit detected at {name}'
                        })
                else:
                    # New contact - insert it
                    cursor.execute('''
                        INSERT INTO contacts (name, phone, email, company, sync_id, modified_at, last_synced_at, last_synced_from)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (name, phone, email, company, contact_sync_id, modified_at, datetime.utcnow(), self.instance_name))
                    new_contacts += 1

            db.commit()

            # Process files (extract from XML and store)
            files_processed = 0
            for file_data in xml_data.get('files', []):
                files_processed += 1
                # Files are already in upload directory, links will be created in UI

            # Log sync
            cursor.execute('''
                INSERT INTO sync_log (sync_direction, email_id, xml_data, status, created_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (SYNC_DIRECTION_RECEIVED, xml_data['sync_id'], '', SYNC_STATUS_SUCCESS, datetime.utcnow()))
            db.commit()

            return {
                'success': True,
                'sync_id': xml_data.get('sync_id', ''),
                'new_contacts': new_contacts,
                'updated_contacts': updated_contacts,
                'files_processed': files_processed,
                'conflicts': conflicts
            }

        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
