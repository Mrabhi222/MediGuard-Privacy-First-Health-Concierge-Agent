# MediGuard: Privacy-First Health Concierge

MediGuard is an intelligent, local, and privacy-first personal health and medication concierge agent system designed to run on a user's machine. It assists users in securely logging wellness journals, keeping track of active medications, auditing drug-drug interactions via public medical APIs, and generating clean reports to share with their doctors.

All health data and journal logs are stored on disk using **AES-256 local symmetric encryption**, ensuring that sensitive health records (Protected Health Information) remain strictly private and accessible only to the owner.

---

## Architecture Diagram

Below is the design architecture showing how the user, the Multi-Agent system (ADK), the custom MCP Server, and the encrypted storage interact:

```mermaid
graph TD
    User([User CLI / Dashboard]) <--> Coordinator[Coordinator Agent]
    
    subgraph Multi-Agent System (ADK)
        Coordinator <--> Journalist[Journalist Agent: Analyze Symptoms]
        Coordinator <--> Interaction[Interaction Agent: Check Safety]
    end
    
    subgraph Local MCP Tools (Model Context Protocol)
        MCPServer[MCP Server: MediGuard Tools]
        MCPServer --> search_drug[search_drug]
        MCPServer --> check_drug_interactions[check_drug_interactions]
        MCPServer --> add_medication[add_medication]
        MCPServer --> add_journal_entry[add_journal_entry]
        MCPServer --> get_health_profile[get_health_profile]
    end
    
    Coordinator --> MCPServer
    
    subgraph Secure Vault
        add_medication --> DB[(Encrypted JSON DB)]
        add_journal_entry --> DB
        get_health_profile --> DB
        DB <--> Crypto[AES-256 Encryption / Decryption]
        Crypto <--> KeyFile[Local .mediguard.key]
    end
    
    subgraph External APIs (PII-Scrubbed)
        search_drug <--> RxNav[NIH RxNav API]
        check_drug_interactions <--> RxNav
    end
```

---

## Core Concept Integrations (Course Alignment)

MediGuard explicitly implements three core concepts of the AI Agents course:

### 1. Multi-Agent System (ADK Concept)
MediGuard structures the LLM capabilities using a cooperative multi-agent configuration:
*   **Central Coordinator Agent**: Parses user intent, decides which agent runbook is appropriate, reads the current health profile, and aggregates responses.
*   **Journalist Agent**: A specialist trained to handle wellness journals and symptoms. It acts as an empathetic assistant that parses free-form descriptions of pain, side effects, or wellness, categories them by severity/mood, and stores logs via the database tools.
*   **Interaction Agent**: A safety auditor specialized in medication safety. It cross-references current medications and new candidate prescriptions using interaction lookup tools.

### 2. Custom MCP Server
MediGuard includes a fully functional Model Context Protocol (MCP) server built with `fastmcp`. This server exposes local health tools:
*   `search_drug`: Validates names and standardizes drug descriptions using NIH RxNav database.
*   `check_drug_interactions`: Queries NIH RxNav REST endpoints with a list of drug concepts to identify clinical interaction warnings.
*   `add_medication` & `add_journal_entry`: Write directly to local database.
*   `get_health_profile`: Fetches and formats active medications and logs.

### 3. Security Features
As a privacy-focused concierge agent, security is woven directly into the codebase:
*   **AES-256 File Encryption**: The database file `mediguard_data.enc` is fully encrypted at rest using symmetric key encryption via the `cryptography` package. If the file is opened by a third party, it shows only binary ciphertext.
*   **PII (Personally Identifiable Information) Scrubber**: Before any prompt is sent to external API endpoints (such as NIH RxNav), input text is sanitized using regex patterns to strip out phone numbers, email addresses, dates of birth, and Social Security Numbers, replacing them with generic tokens like `[REDACTED_DATE]`.
*   **Human-In-The-Loop (HITL) for Safety**: The dashboard auto-runs interaction checks when adding a new medication. If potential clinical interactions are detected, a warning is raised and the application blocks addition until the user explicitly reviews and overrides the alarm.

---

## Setup & Running Guide

### Prerequisites
*   Python 3.10+ (Tested on Python 3.14)
*   Gemini API Key (For full agent brain capabilities)

### Installation
1. Install dependencies from the terminal:
   ```bash
   pip install google-genai fastmcp cryptography rich requests
   ```

2. Export your Gemini API Key:
   *   **Command Prompt (Windows)**:
       ```cmd
       set GEMINI_API_KEY=your_gemini_api_key_here
       ```
   *   **PowerShell (Windows)**:
       ```powershell
       $env:GEMINI_API_KEY="your_gemini_api_key_here"
       ```
   *   **Linux / macOS**:
       ```bash
       export GEMINI_API_KEY="your_gemini_api_key_here"
       ```

---

## How to Run

### 1. Interactive CLI Dashboard
To start the MediGuard dashboard console:
```bash
python -m mediguard.main
```
This launches the command-line dashboard where you can chat with the agents, add medications, view logs, and generate doctor summaries.

### 2. Standalone MCP Server
To launch the code as a standard MCP server running over stdio:
```bash
python -m mediguard.main --mcp
```
This allows external MCP host clients (such as Claude Desktop, Cursor, or Antigravity workspaces) to call the MediGuard tools directly.

### 3. Verification Test Suite
To run the automated security, encryption, and API verification tests:
```bash
python test_mediguard.py
```
