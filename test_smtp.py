#!/usr/bin/env python3
"""
Test script to send emails via SMTP server smtp.bih.net.ba
"""

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime


def send_test_email(to_email, subject, body):
    """
    Send test email via SMTP
    
    Args:
        to_email: Recipient email address
        subject: Email subject
        body: Email body
    
    Returns:
        Dict with success status and message
    """
    # SMTP Configuration
    SMTP_SERVER = "smtp.bih.net.ba"
    SMTP_PORT = 587
    SENDER_EMAIL = "zbmail@bih.net.ba"
    SENDER_PASSWORD = "Staples14"
    
    try:
        print(f"\n📧 Sending email to: {to_email}")
        print(f"   Subject: {subject}")
        print(f"   From: {SENDER_EMAIL}")
        print(f"   Server: {SMTP_SERVER}:{SMTP_PORT}")
        
        # Create message
        msg = MIMEMultipart()
        msg['From'] = SENDER_EMAIL
        msg['To'] = to_email
        msg['Subject'] = subject
        
        msg.attach(MIMEText(body, 'plain'))
        
        # Connect and send
        print("\n🔌 Connecting to SMTP server...")
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            print("✅ Connected. Starting TLS encryption...")
            server.starttls()
            
            print("🔐 Logging in...")
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            
            print("📤 Sending email...")
            server.send_message(msg)
        
        print(f"✅ Email sent successfully to {to_email}!\n")
        return {
            'success': True,
            'message': f'Email sent to {to_email}'
        }
    
    except Exception as e:
        print(f"❌ Error: {str(e)}\n")
        return {
            'success': False,
            'error': str(e)
        }


if __name__ == '__main__':
    print("=" * 60)
    print("SMTP Test Email Sender")
    print("=" * 60)
    
    # Test email body
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    body = f"""Hello,

This is a test email from the phonebook_external application.

Test Details:
- Sent from: zbmail@bih.net.ba
- Server: smtp.bih.net.ba:587
- Time: {timestamp}
- Purpose: SMTP connection test

If you receive this email, the SMTP configuration is working correctly.

Best regards,
Phonebook External System
"""
    
    # Recipients
    recipients = [
        "dmuftic@ziraatbank.ba",
        "dzenan.muftic@gmail.com"
    ]
    
    # Send test emails
    results = []
    for recipient in recipients:
        result = send_test_email(
            to_email=recipient,
            subject="[Test] Phonebook External - SMTP Configuration Test",
            body=body
        )
        results.append({
            'recipient': recipient,
            'result': result
        })
    
    # Summary
    print("=" * 60)
    print("Summary")
    print("=" * 60)
    for item in results:
        status = "✅ SUCCESS" if item['result']['success'] else "❌ FAILED"
        print(f"{status}: {item['recipient']}")
        if not item['result']['success']:
            print(f"   Error: {item['result']['error']}")
    
    print("=" * 60)
