import requests
from fastmcp import FastMCP
from mediguard import database
from mediguard.security import scrub_pii

# Initialize FastMCP Server
mcp = FastMCP("MediGuard Private Health Server")

def resolve_rxcui(drug_name: str) -> str | None:
    """Helper to query RxNav API and resolve a drug name to its RxNorm ID (RxCUI)."""
    clean_name = scrub_pii(drug_name).strip()
    url = f"https://rxnav.nlm.nih.gov/REST/rxcui.json?name={clean_name}"
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        data = r.json()
        rxnorm_ids = data.get("idGroup", {}).get("rxnormId", [])
        if rxnorm_ids:
            return rxnorm_ids[0]
    except Exception:
        pass
    return None

@mcp.tool()
def search_drug(name: str) -> str:
    """
    Search for a drug name using the public NIH RxNav database to verify it exists and find standard variations.
    """
    clean_name = scrub_pii(name)
    url = f"https://rxnav.nlm.nih.gov/REST/drugs.json?name={clean_name}"
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        data = r.json()
        concept_groups = data.get("drugGroup", {}).get("conceptGroup", [])
        if not concept_groups:
            return f"No concepts found for drug: {clean_name}"
        
        results = []
        for cg in concept_groups:
            concepts = cg.get("conceptProperties", [])
            for c in concepts:
                results.append(f"- {c.get('name')} (RxCUI: {c.get('rxcui')})")
        
        if not results:
            return f"No matching drug names found for '{clean_name}'"
        return "\n".join(results[:10])  # Return top 10 results
    except Exception as e:
        return f"Error searching drug: {e}"

# Local Drug-Drug Interaction Database (Offline-resilient & Privacy-first)
# Maps pairs of RxCUIs (as frozensets) or lowercase drug name pairs to clinical interaction reports.
LOCAL_INTERACTIONS = {
    # RxCUI-based lookups (robust, handles brand names resolving to standard ingredients)
    frozenset(["1191", "11289"]): {  # Aspirin + Warfarin
        "names": ("Aspirin", "Warfarin"),
        "severity": "High",
        "description": "Concomitant use may significantly increase the risk of bleeding. Close clinical monitoring is recommended."
    },
    frozenset(["5640", "1191"]): {  # Ibuprofen + Aspirin
        "names": ("Ibuprofen", "Aspirin"),
        "severity": "Moderate",
        "description": "Ibuprofen may decrease the cardioprotective effect of low-dose aspirin. Take ibuprofen at least 8 hours after or 30 minutes before aspirin."
    },
    frozenset(["29046", "9997"]): {  # Lisinopril + Spironolactone
        "names": ("Lisinopril", "Spironolactone"),
        "severity": "High",
        "description": "Coadministration can lead to significant hyperkalemia (high potassium levels). Regular monitoring of serum potassium is advised."
    },
    frozenset(["152923", "7454"]): {  # Sildenafil + Nitroglycerin
        "names": ("Sildenafil", "Nitroglycerin"),
        "severity": "Critical",
        "description": "Co-administration can cause life-threatening hypotension (severe blood pressure drop). Do not use these medications together."
    },
    frozenset(["6922", "12586"]): {  # Metronidazole + Alcohol
        "names": ("Metronidazole", "Alcohol"),
        "severity": "High",
        "description": "Can cause a disulfiram-like reaction (nausea, vomiting, flushing, rapid heart rate). Avoid alcohol during and for 3 days after metronidazole therapy."
    },
    frozenset(["29046", "5640"]): {  # Lisinopril + Ibuprofen
        "names": ("Lisinopril", "Ibuprofen"),
        "severity": "Moderate",
        "description": "NSAIDs like ibuprofen may decrease the antihypertensive effect of Lisinopril. Coadministration can also increase the risk of renal function impairment."
    },
    frozenset(["11289", "5640"]): {  # Warfarin + Ibuprofen
        "names": ("Warfarin", "Ibuprofen"),
        "severity": "High",
        "description": "NSAIDs can increase bleeding risk in patients receiving anticoagulants like warfarin. Monitor closely for signs of bleeding."
    }
}

# String name fallback mapping (for offline environments where RxCUI API resolution is unavailable)
LOCAL_NAME_INTERACTIONS = {
    frozenset(["aspirin", "warfarin"]): LOCAL_INTERACTIONS[frozenset(["1191", "11289"])],
    frozenset(["ibuprofen", "aspirin"]): LOCAL_INTERACTIONS[frozenset(["5640", "1191"])],
    frozenset(["lisinopril", "spironolactone"]): LOCAL_INTERACTIONS[frozenset(["29046", "9997"])],
    frozenset(["sildenafil", "nitroglycerin"]): LOCAL_INTERACTIONS[frozenset(["152923", "7454"])],
    frozenset(["metronidazole", "alcohol"]): LOCAL_INTERACTIONS[frozenset(["6922", "12586"])],
    frozenset(["lisinopril", "ibuprofen"]): LOCAL_INTERACTIONS[frozenset(["29046", "5640"])],
    frozenset(["warfarin", "ibuprofen"]): LOCAL_INTERACTIONS[frozenset(["11289", "5640"])],
}

@mcp.tool()
def check_drug_interactions(drugs: list[str]) -> str:
    """
    Check for drug-drug interactions between a list of drug names.
    Uses a secure, local, offline-resilient database mapping clinical warnings by RxCUI and generic names.
    """
    rxcui_map = {}
    normalized_names = []
    
    # Clean and normalize input list
    for drug in drugs:
        clean_drug = scrub_pii(drug).strip().lower()
        if not clean_drug:
            continue
        normalized_names.append(clean_drug)
        
        # Resolve RxCUI if connected to internet (as a robust identifier)
        rxcui = resolve_rxcui(clean_drug)
        if rxcui:
            rxcui_map[clean_drug] = rxcui

    if len(normalized_names) < 2:
        return f"Need at least 2 drugs to check interactions. Received: {normalized_names}"
        
    found_interactions = []
    checked_pairs = set()
    
    # Check all permutations of pairs
    for i in range(len(normalized_names)):
        for j in range(i + 1, len(normalized_names)):
            drug_a = normalized_names[i]
            drug_b = normalized_names[j]
            pair_key = frozenset([drug_a, drug_b])
            
            if pair_key in checked_pairs:
                continue
            checked_pairs.add(pair_key)
            
            interaction_detail = None
            
            # 1. Try matching by resolved RxCUI
            rxcui_a = rxcui_map.get(drug_a)
            rxcui_b = rxcui_map.get(drug_b)
            if rxcui_a and rxcui_b:
                rxcui_pair = frozenset([rxcui_a, rxcui_b])
                interaction_detail = LOCAL_INTERACTIONS.get(rxcui_pair)
                
            # 2. Fallback to matching by string name
            if not interaction_detail:
                interaction_detail = LOCAL_NAME_INTERACTIONS.get(pair_key)
                
            if interaction_detail:
                found_interactions.append(
                    f"### Interaction: {interaction_detail['names'][0]} & {interaction_detail['names'][1]}\n"
                    f"- **Severity**: {interaction_detail['severity']}\n"
                    f"- **Description**: {interaction_detail['description']}\n"
                )

    if not found_interactions:
        display_names = [d.capitalize() for d in normalized_names]
        return f"No severe drug-drug interactions found locally for: {', '.join(display_names)}."
        
    return "\n".join(found_interactions)

@mcp.tool()
def add_medication(name: str, dosage: str, frequency: str, purpose: str = "") -> str:
    """
    Add a medication to the user's secure profile.
    Example: name='Lisinopril', dosage='10mg', frequency='once daily', purpose='blood pressure'
    """
    clean_name = scrub_pii(name)
    clean_purpose = scrub_pii(purpose)
    med = database.add_medication(clean_name, dosage, frequency, clean_purpose)
    return f"Successfully added medication: {med['name']} ({med['dosage']}, {med['frequency']})"

@mcp.tool()
def add_journal_entry(entry_text: str, mood: str, symptoms: list[str], severity: str = "mild") -> str:
    """
    Add a daily wellness journal log to track symptoms and side effects.
    Example: entry_text='Felt slightly dizzy after taking medication', mood='neutral', symptoms=['dizziness'], severity='mild'
    """
    clean_entry = scrub_pii(entry_text)
    entry = database.add_journal_entry(clean_entry, mood, symptoms, severity)
    return f"Successfully saved journal entry for {entry['timestamp'][:16]} (Mood: {entry['mood']}, Severity: {entry['severity']})"

@mcp.tool()
def update_user_profile(name: str, age: str) -> str:
    """
    Update the user's demographic profile (name and age) in the secure database.
    Example: name='Abhis', age='34'
    """
    clean_name = scrub_pii(name)
    clean_age = scrub_pii(age)
    profile = database.update_user_profile(clean_name, clean_age)
    return f"Successfully updated profile: Name={profile['name']}, Age={profile['age']}"

@mcp.tool()
def get_health_profile() -> str:
    """
    Retrieve the current health profile including user demographics, medications, and recent journal logs in Markdown.
    """
    profile_data = database.get_user_profile()
    meds = database.get_medications()
    journals = database.get_journals()
    
    profile = ["# Secure Health Profile\n"]
    
    name = profile_data.get("name", "Not Set")
    age = profile_data.get("age", "Not Set")
    profile.append(f"**Patient Name**: {name} | **Age**: {age}\n")
    
    profile.append("## Active Medications")
    if not meds:
        profile.append("- No active medications recorded.")
    for med in meds:
        profile.append(f"- **{med['name']}**: {med['dosage']}, {med['frequency']} (Purpose: {med.get('purpose', 'N/A')})")
        
    profile.append("\n## Recent Journal Entries (Last 5)")
    if not journals:
        profile.append("- No journal logs recorded.")
    for j in sorted(journals, key=lambda x: x['timestamp'], reverse=True)[:5]:
        profile.append(
            f"### Date: {j['timestamp'][:16]}\n"
            f"- **Mood**: {j['mood']} | **Severity**: {j.get('severity', 'N/A')}\n"
            f"- **Symptoms**: {', '.join(j['symptoms'])}\n"
            f"- **Notes**: {j['entry']}\n"
        )
        
    return "\n".join(profile)
