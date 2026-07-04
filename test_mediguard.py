import os
import sys
import unittest
from pathlib import Path

# Add project root to python path to ensure imports work
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mediguard.security import encrypt_data, decrypt_data, scrub_pii, get_or_create_key
from mediguard.config import KEY_PATH, DB_PATH
from mediguard import database
from mediguard.mcp_server import resolve_rxcui, check_drug_interactions

class TestMediGuardSecurity(unittest.TestCase):
    
    def test_encryption_decryption(self):
        """Verify AES-256 local encryption roundtrip."""
        secret_message = "This is highly private health info: Heart rate is 72bpm."
        encrypted = encrypt_data(secret_message)
        self.assertNotEqual(secret_message.encode('utf-8'), encrypted)
        
        decrypted = decrypt_data(encrypted)
        self.assertEqual(secret_message, decrypted)
        
    def test_pii_scrubbing(self):
        """Verify sensitive user demographics are scrubbed before API requests."""
        raw_text = "Patient John Doe (DOB 12/04/1990) can be reached at john.doe@email.com or 555-019-2834, SSN 000-12-3456."
        scrubbed = scrub_pii(raw_text)
        
        self.assertNotIn("john.doe@email.com", scrubbed)
        self.assertNotIn("555-019-2834", scrubbed)
        self.assertNotIn("000-12-3456", scrubbed)
        self.assertNotIn("12/04/1990", scrubbed)
        
        self.assertIn("[REDACTED_EMAIL]", scrubbed)
        self.assertIn("[REDACTED_PHONE]", scrubbed)
        self.assertIn("[REDACTED_SSN]", scrubbed)
        self.assertIn("[REDACTED_DATE]", scrubbed)

class TestMediGuardDatabase(unittest.TestCase):
    
    def setUp(self):
        # We backup db if it exists, use a temp setup
        self.db_backup = None
        if DB_PATH.exists():
            self.db_backup = DB_PATH.read_bytes()
            DB_PATH.unlink()
            
    def tearDown(self):
        # Restore backup
        if DB_PATH.exists():
            DB_PATH.unlink()
        if self.db_backup:
            DB_PATH.write_bytes(self.db_backup)
            
    def test_medication_crud(self):
        """Verify adding and retrieving encrypted medication records."""
        med = database.add_medication("Aspirin", "100mg", "Once daily", "Heart health")
        self.assertEqual(med["name"], "Aspirin")
        
        meds = database.get_medications()
        self.assertEqual(len(meds), 1)
        self.assertEqual(meds[0]["name"], "Aspirin")
        
        # Test file is actually encrypted on disk (should not contain plaintext 'Aspirin')
        raw_content = DB_PATH.read_bytes()
        self.assertNotIn(b"Aspirin", raw_content)
        
    def test_journal_crud(self):
        """Verify adding and retrieving encrypted journal logs."""
        entry = database.add_journal_entry("Felt a bit dizzy in the evening.", "neutral", ["dizziness"], "mild")
        self.assertEqual(entry["severity"], "mild")
        
        journals = database.get_journals()
        self.assertEqual(len(journals), 1)
        self.assertEqual(journals[0]["entry"], "Felt a bit dizzy in the evening.")
        
        raw_content = DB_PATH.read_bytes()
        self.assertNotIn(b"dizzy", raw_content)

class TestMediGuardExternalIntegrations(unittest.TestCase):
    
    def test_rxnav_resolver(self):
        """Verify connection to public NIH RxNav API for drug name resolution."""
        # Lisinopril is a standard drug, its RxCUI should be resolvable
        rxcui = resolve_rxcui("Lisinopril")
        self.assertIsNotNone(rxcui)
        self.assertTrue(rxcui.isdigit())
        
    def test_drug_interaction_check(self):
        """Verify interaction checker returns warnings for known clashing drugs."""
        # Aspirin and Warfarin have a well-known major interaction (bleeding risk)
        report = check_drug_interactions(["Aspirin", "Warfarin"])
        self.assertIn("Interaction", report)
        self.assertIn("severity", report.lower() or "description" in report.lower())

if __name__ == '__main__':
    print("Running MediGuard Automated Verification Suite...")
    # Ensure key exists for testing
    get_or_create_key()
    unittest.main()
