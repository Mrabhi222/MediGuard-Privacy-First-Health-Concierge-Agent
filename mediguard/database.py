import json
from datetime import datetime
from mediguard.config import DB_PATH
from mediguard.security import encrypt_data, decrypt_data

def get_default_db() -> dict:
    """Return default empty database structure."""
    return {
        "user_profile": {"name": "", "age": ""},
        "medications": [],
        "journals": []
    }

def load_db() -> dict:
    """Load and decrypt the local health database."""
    if not DB_PATH.exists():
        return get_default_db()
    
    try:
        encrypted_content = DB_PATH.read_bytes()
        decrypted_str = decrypt_data(encrypted_content)
        db = json.loads(decrypted_str)
        
        # Format migration for existing databases
        if "user_profile" not in db:
            db["user_profile"] = {"name": "", "age": ""}
            
        return db
    except Exception as e:
        # If decryption fails or file is corrupted, print warning and return empty DB structure
        print(f"Error loading database: {e}. Starting with a fresh database.")
        return get_default_db()

def get_user_profile() -> dict:
    """Retrieve the user profile (name, age)."""
    db = load_db()
    return db.get("user_profile", {"name": "", "age": ""})

def update_user_profile(name: str, age: str) -> dict:
    """Save user profile details securely."""
    db = load_db()
    db["user_profile"] = {"name": name, "age": age}
    save_db(db)
    return db["user_profile"]

def save_db(data: dict) -> None:
    """Encrypt and save the database to disk."""
    try:
        json_str = json.dumps(data, indent=2)
        encrypted_content = encrypt_data(json_str)
        DB_PATH.write_bytes(encrypted_content)
    except Exception as e:
        print(f"Error saving database: {e}")
        raise

def add_medication(name: str, dosage: str, frequency: str, purpose: str = "") -> dict:
    """Add a new medication to the database."""
    db = load_db()
    
    # Check if medication already exists (normalize name to lowercase for checking)
    name_lower = name.lower()
    for med in db["medications"]:
        if med["name"].lower() == name_lower:
            # Update existing
            med["dosage"] = dosage
            med["frequency"] = frequency
            med["purpose"] = purpose or med.get("purpose", "")
            med["updated_at"] = datetime.now().isoformat()
            save_db(db)
            return med
            
    new_med = {
        "name": name,
        "dosage": dosage,
        "frequency": frequency,
        "purpose": purpose,
        "added_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat()
    }
    db["medications"].append(new_med)
    save_db(db)
    return new_med

def add_journal_entry(entry_text: str, mood: str, symptoms: list[str], severity: str = "mild") -> dict:
    """Add a new wellness journal entry to the database."""
    db = load_db()
    new_entry = {
        "timestamp": datetime.now().isoformat(),
        "entry": entry_text,
        "mood": mood,
        "symptoms": symptoms,
        "severity": severity
    }
    db["journals"].append(new_entry)
    save_db(db)
    return new_entry

def get_medications() -> list[dict]:
    """Retrieve all current medications."""
    return load_db().get("medications", [])

def get_journals() -> list[dict]:
    """Retrieve all historical journal logs."""
    return load_db().get("journals", [])
