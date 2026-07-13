"""
Shared constants for phonebook sync system
"""

# Sync email configuration
SYNC_EMAIL_SUBJECT_TEMPLATE = "Phonebook Sync - {source} instance - {timestamp}"
SYNC_EMAIL_BODY_TEMPLATE = """Phonebook Sync Announcement
===========================
Source: {source}
Timestamp: {timestamp}
Sync ID: {sync_id}

Contents:
- {contact_count} contacts added/updated
- {file_count} PDFs attached ({total_size_mb:.1f} MB total)

Email Part {current_part} of {total_parts}:
{file_list}

Please process and notify upon completion.
"""

# Database field sizes
MAX_NAME_LENGTH = 255
MAX_PHONE_LENGTH = 20
MAX_EMAIL_LENGTH = 255
MAX_COMPANY_LENGTH = 255
MAX_FILENAME_LENGTH = 255

# Conflicts
CONFLICT_AUTO_MERGED = "Auto-merged (timestamp priority)"
CONFLICT_MANUAL_REVIEW = "Manual review needed"
CONFLICT_THRESHOLD_SECONDS = 60  # 1 minute

# Sync statuses
SYNC_STATUS_SUCCESS = "success"
SYNC_STATUS_PENDING = "pending"
SYNC_STATUS_FAILED = "failed"

# Sync directions
SYNC_DIRECTION_SENT = "sent"
SYNC_DIRECTION_RECEIVED = "received"

# Instance types
INSTANCE_INTERNAL = "internal"
INSTANCE_EXTERNAL = "external"
