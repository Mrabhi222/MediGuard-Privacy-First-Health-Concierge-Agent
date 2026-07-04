import os
import sys
from datetime import datetime
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.prompt import Prompt, Confirm

# Project imports
from mediguard import database, agents
from mediguard.config import KEY_PATH, BASE_DIR
from mediguard.security import scrub_pii, get_or_create_key
from mediguard.mcp_server import check_drug_interactions

console = Console()

def print_banner():
    """Prints a beautiful premium ASCII banner and system status."""
    profile = database.get_user_profile()
    name = profile.get("name") or "User"
    
    banner_text = """
 ██████╗██████╗  ██████╗  ██████╗ ███████╗███████╗
██╔════╝██╔══██╗██╔═══██╗██╔════╝ ██╔════╝██╔════╝
██║     ██████╔╝██║   ██║██║  ███╗█████╗  ███████╗
██║     ██╔═══╝ ██║   ██║██║   ██║██╔══╝  ╚════██║
╚██████╗██║     ╚██████╔╝╚██████╔╝███████╗███████║
 ╚═════╝╚═╝      ╚═════╝  ╚═════╝ ╚══════╝╚══════╝
                                  Concierge Agent
"""
    console.print(Panel(Text(banner_text, style="bold cyan"), title=f"MediGuard Health Concierge - Welcome, {name}", subtitle="v1.0.0", border_style="cyan"))

    # System Status Details
    key_exists = KEY_PATH.exists()
    api_key_set = bool(os.getenv("GEMINI_API_KEY"))
    med_count = len(database.get_medications())
    journal_count = len(database.get_journals())

    status_table = Table(show_header=False, expand=True, border_style="dim")
    status_table.add_column("Property", style="bold white", width=25)
    status_table.add_column("Value", style="bold")

    status_table.add_row("Local Encryption Status", "[green]SECURE (AES-256 Active)[/green]" if key_exists else "[yellow]INITIALIZING KEY[/yellow]")
    status_table.add_row("Agent Brain Connection", "[green]ONLINE (Gemini API Loaded)[/green]" if api_key_set else "[yellow]OFFLINE (Local Fallback Mode)[/yellow]")
    status_table.add_row("Registered Medications", f"{med_count} active meds")
    status_table.add_row("Symptom Logs Recorded", f"{journal_count} entries")

    console.print(Panel(status_table, title="Security & System Dashboard", border_style="blue"))

def ask_coordinator():
    """Starts a chat session with the Central Coordinator Agent (stateful)."""
    console.print("\n[bold cyan]=== Chat with your Health Concierge ===[/bold cyan]")
    console.print("[dim]Ask general questions, ask to log symptoms, or check medication profiles. Type 'back' to return to menu.[/dim]\n")
    
    # Initialize a stateful chat session
    chat_session = agents.create_coordinator_chat()
    
    while True:
        try:
            query = Prompt.ask("[bold green]You[/bold green]")
            if query.strip().lower() == 'back':
                break
            if not query.strip():
                continue

            with console.status("[cyan]MediGuard is thinking...[/cyan]"):
                # Scrub input before processing
                sanitized_query = scrub_pii(query)
                
                try:
                    if chat_session:
                        # Send message within the active chat session (retains history)
                        response = chat_session.send_message(sanitized_query).text
                    else:
                        # Fallback if offline
                        response = agents.handle_offline_fallback(sanitized_query)
                except Exception as e:
                    # Check for rate limit or quota errors (429)
                    if "429" in str(e) or "quota" in str(e).lower() or "limit" in str(e).lower():
                        response = (
                            "[bold red]Gemini API Rate Limit / Quota Exceeded (429)[/bold red]\n\n"
                            "You have exceeded your Gemini API request quota (typically 15-20 requests/day on the free tier).\n\n"
                            "Please wait a moment or try again later. Your locally encrypted data remains completely secure and unaffected.\n"
                            "You can still use options 2-6 on the dashboard to access all database features offline!"
                        )
                    else:
                        response = f"[bold red]API Error:[/bold red] Failed to communicate with Gemini. Detail: {e}"
            
            console.print(Panel(response, title="[bold blue]MediGuard Concierge[/bold blue]", border_style="blue"))
            console.print()
        except KeyboardInterrupt:
            break

def audit_medications():
    """Manual audit of drug interactions in the database."""
    console.print("\n[bold yellow]=== Medication Interaction Audit ===[/bold yellow]")
    meds = database.get_medications()
    
    if not meds:
        console.print("[red]No medications registered. Please add medications first.[/red]")
        return
        
    med_names = [m["name"] for m in meds]
    console.print(f"Auditing registered drugs: [bold cyan]{', '.join(med_names)}[/bold cyan]...")

    with console.status("[yellow]Checking NIH RxNav Database...[/yellow]"):
        report = check_drug_interactions(med_names)
        
    console.print(Panel(report, title="[bold red]Clinical Interaction Report[/bold red]", border_style="red"))
    
    # Prompt to check an additional drug
    check_extra = Confirm.ask("Would you like to check if another medication conflicts with your current list?")
    if check_extra:
        extra_drug = Prompt.ask("Enter the name of the new medication")
        if extra_drug:
            search_list = med_names + [extra_drug]
            console.print(f"Auditing full list: [bold cyan]{', '.join(search_list)}[/bold cyan]...")
            with console.status("[yellow]Checking NIH RxNav Database...[/yellow]"):
                report = check_drug_interactions(search_list)
            console.print(Panel(report, title=f"[bold red]Interaction Report with {extra_drug}[/bold red]", border_style="red"))

def add_medication_manually():
    """Interactive CLI input to add medication."""
    console.print("\n[bold cyan]=== Add Medication ===[/bold cyan]")
    name = Prompt.ask("Medication Name (e.g. Lisinopril)")
    if not name:
        return
    dosage = Prompt.ask("Dosage (e.g. 10mg, 500mg)")
    frequency = Prompt.ask("Frequency (e.g. Once daily, twice daily)")
    purpose = Prompt.ask("Purpose (e.g. Blood pressure, Pain relief)", default="")
    
    # Auto check interaction with existing meds before finalizing
    existing_meds = [m["name"] for m in database.get_medications()]
    if existing_meds:
        console.print(f"[dim]Checking interactions for {name} with existing meds...[/dim]")
        with console.status("[yellow]Checking...[/yellow]"):
            report = check_drug_interactions(existing_meds + [name])
        
        # If interactions are found, print warnings
        if "No drug-drug interactions found" not in report and "Need at least 2 valid resolved drugs" not in report:
            console.print(Panel(report, title="[bold red]WARNING: Potential Interactions Detected[/bold red]", border_style="red"))
            confirm = Confirm.ask("[yellow]Do you still want to add this medication to your profile?[/yellow]")
            if not confirm:
                console.print("[red]Medication addition cancelled.[/red]")
                return

    med = database.add_medication(name, dosage, frequency, purpose)
    console.print(f"[green]Added {med['name']} successfully.[/green]")

def log_symptom_manually():
    """Interactive CLI to log wellness symptoms."""
    console.print("\n[bold cyan]=== Log Wellness Journal ===[/bold cyan]")
    entry = Prompt.ask("Describe how you are feeling (symptoms, side effects)")
    if not entry:
        return
    mood = Prompt.ask("Select mood", choices=["good", "neutral", "bad"], default="neutral")
    severity = Prompt.ask("Select symptom severity", choices=["mild", "moderate", "severe"], default="mild")
    symptoms_str = Prompt.ask("Enter symptoms separated by commas (e.g., headache, fatigue)", default="")
    
    symptoms = [s.strip() for s in symptoms_str.split(",") if s.strip()]
    
    database.add_journal_entry(entry, mood, symptoms, severity)
    console.print("[green]Journal entry logged and encrypted securely.[/green]")

def view_profile():
    """Displays decrypted profile details in rich tables."""
    console.print("\n[bold cyan]=== Decrypted Health Profile ===[/bold cyan]")
    
    meds = database.get_medications()
    journals = database.get_journals()

    # Meds Table
    med_table = Table(title="Active Medications", title_style="bold magenta", border_style="magenta")
    med_table.add_column("Name", style="bold cyan")
    med_table.add_column("Dosage", style="green")
    med_table.add_column("Frequency", style="yellow")
    med_table.add_column("Purpose", style="white")

    for med in meds:
        med_table.add_row(med["name"], med["dosage"], med["frequency"], med.get("purpose", "N/A"))
        
    console.print(med_table)
    console.print()

    # Journals Table
    journal_table = Table(title="Recent Journal Logs", title_style="bold magenta", border_style="magenta")
    journal_table.add_column("Timestamp", style="bold dim")
    journal_table.add_column("Mood", style="bold")
    journal_table.add_column("Severity", style="bold")
    journal_table.add_column("Symptoms", style="cyan")
    journal_table.add_column("Notes", style="white")

    for j in sorted(journals, key=lambda x: x['timestamp'], reverse=True)[:5]:
        mood_style = "green" if j["mood"] == "good" else "yellow" if j["mood"] == "neutral" else "red"
        sev_style = "green" if j["severity"] == "mild" else "yellow" if j["severity"] == "moderate" else "red"
        
        journal_table.add_row(
            j["timestamp"][:16],
            f"[{mood_style}]{j['mood']}[/{mood_style}]",
            f"[{sev_style}]{j['severity']}[/{sev_style}]",
            ", ".join(j["symptoms"]),
            j["entry"]
        )

    console.print(journal_table)

def generate_doctor_summary():
    """Generates a secure Markdown summary report for physician review."""
    console.print("\n[bold cyan]=== Generate Doctor Report ===[/bold cyan]")
    profile = database.get_user_profile()
    name = profile.get("name") or "Not Set"
    age = profile.get("age") or "Not Set"
    
    meds = database.get_medications()
    journals = database.get_journals()
    
    report_path = BASE_DIR / "mediguard_doctor_report.md"
    
    content = []
    content.append("# MediGuard Secure Patient Health Summary")
    content.append(f"**Patient Name**: {name} | **Age**: {age}")
    content.append(f"**Generated On**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    content.append("\n> [!IMPORTANT]\n> **Medical Disclaimer**: This document was generated by the MediGuard local health concierge application to compile patient logs. It is not an official medical record and should be reviewed by a licensed clinician.\n")
    
    content.append("## Active Medications")
    if not meds:
        content.append("No active medications recorded.")
    else:
        content.append("| Medication Name | Dosage | Frequency | Indication / Purpose |")
        content.append("| :--- | :--- | :--- | :--- |")
        for med in meds:
            content.append(f"| {med['name']} | {med['dosage']} | {med['frequency']} | {med.get('purpose', 'N/A')} |")
            
    content.append("\n## Wellness Journal Logs (Recent Entries)")
    if not journals:
        content.append("No symptom logs recorded.")
    else:
        for j in sorted(journals, key=lambda x: x['timestamp'], reverse=True):
            content.append(f"### Date: {j['timestamp'][:16]}")
            content.append(f"- **Patient Reported Mood**: {j['mood'].capitalize()} | **Symptom Severity**: {j['severity'].capitalize()}")
            content.append(f"- **Symptoms Flagged**: {', '.join(j['symptoms']) if j['symptoms'] else 'None'}")
            content.append(f"- **Details**: {j['entry']}")
            content.append("")
            
    try:
        report_path.write_text("\n".join(content), encoding="utf-8")
        console.print(f"[green]Secure report successfully exported to:[/green]\n[bold white]{report_path}[/bold white]")
    except Exception as e:
        console.print(f"[red]Error generating doctor report: {e}[/red]")

def run_onboarding():
    """Runs a friendly, secure setup wizard on first run."""
    console.print()
    console.print(Panel(
        Text("Welcome to MediGuard! Since this is your first time starting the app, let's set up your secure user profile.\n\nAll details will be stored in your locally encrypted database.", justify="center"),
        title="Secure Profile Initialization",
        border_style="cyan"
    ))
    
    name = Prompt.ask("Enter your name (or a nickname/identifier)")
    while not name.strip():
        name = Prompt.ask("Name cannot be empty. Please enter your name")
        
    age = Prompt.ask("Enter your age")
    while not age.strip() or not age.isdigit():
        age = Prompt.ask("Please enter a valid numeric age")
        
    database.update_user_profile(name.strip(), age.strip())
    
    console.print(f"\n[green]Profile initialized successfully![/green] Hello [bold cyan]{name}[/bold cyan]!")
    Prompt.ask("\nPress Enter to enter the dashboard menu")
    if sys.platform == "win32":
        os.system("cls")
    else:
        os.system("clear")

def main_loop():
    # Make sure we have or create a key first
    get_or_create_key()
    
    # Run user onboarding check
    profile = database.get_user_profile()
    if not profile.get("name") or not profile.get("age"):
        run_onboarding()
    
    while True:
        print_banner()
        console.print("\n[bold white]Menu Options:[/bold white]")
        console.print("1. [bold cyan]Ask the AI Coordinator[/bold cyan] (General health chat & queries)")
        console.print("2. [bold yellow]Audit Medication Safety[/bold yellow] (Run interaction audits)")
        console.print("3. [bold green]Log Wellness Journal[/bold green] (Log symptoms & daily logs)")
        console.print("4. Add Medication to Profile")
        console.print("5. View Decrypted Health Profile")
        console.print("6. Generate Doctor Summary Report")
        console.print("7. Exit")
        
        choice = Prompt.ask("\nSelect option", choices=["1", "2", "3", "4", "5", "6", "7"], default="1")
        
        if choice == "1":
            ask_coordinator()
        elif choice == "2":
            audit_medications()
        elif choice == "3":
            log_symptom_manually()
        elif choice == "4":
            add_medication_manually()
        elif choice == "5":
            view_profile()
        elif choice == "6":
            generate_doctor_summary()
        elif choice == "7":
            console.print("\n[bold cyan]Thank you for using MediGuard. Stay healthy![/bold cyan]")
            break
        
        # Pause before clearing screen/rendering menu
        if choice != "7":
            Prompt.ask("\nPress Enter to return to the menu")
            if sys.platform == "win32":
                os.system("cls")
            else:
                os.system("clear")
