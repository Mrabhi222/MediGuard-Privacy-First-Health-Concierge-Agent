import re
from cryptography.fernet import Fernet
from mediguard.config import KEY_PATH

def get_or_create_key() -> bytes:
    """Retrieve or generate the local symmetric encryption key."""
    if not KEY_PATH.exists():
        key = Fernet.generate_key()
        KEY_PATH.write_bytes(key)
        # Try to restrict file permission on Windows
        try:
            import os
            os.chmod(str(KEY_PATH), 0o600)
        except Exception:
            pass
        return key
    return KEY_PATH.read_bytes()

def encrypt_data(data: str) -> bytes:
    """Encrypt plain text data using AES-128/256 via Fernet."""
    key = get_or_create_key()
    f = Fernet(key)
    return f.encrypt(data.encode('utf-8'))

def decrypt_data(token: bytes) -> str:
    """Decrypt tokenized data back to plain text."""
    key = get_or_create_key()
    f = Fernet(key)
    return f.decrypt(token).decode('utf-8')

def scrub_pii(text: str) -> str:
    """
    Sanitize text to scrub common Personally Identifiable Information (PII)
    such as emails, phone numbers, SSNs, and birth dates.
    This prevents leaking sensitive user details to external APIs.
    """
    # Email addresses
    email_pattern = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
    # Phone numbers
    phone_pattern = r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'
    # Social Security Numbers (SSN)
    ssn_pattern = r'\b\d{3}-\d{2}-\d{4}\b'
    # Standard Date of Birth formats
    date_pattern = r'\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b'

    scrubbed = re.sub(email_pattern, "[REDACTED_EMAIL]", text)
    scrubbed = re.sub(phone_pattern, "[REDACTED_PHONE]", scrubbed)
    scrubbed = re.sub(ssn_pattern, "[REDACTED_SSN]", scrubbed)
    scrubbed = re.sub(date_pattern, "[REDACTED_DATE]", scrubbed)
    
    return scrubbed
