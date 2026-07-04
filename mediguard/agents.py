import os
import json
from google import genai
from google.genai import types
from google.genai.errors import APIError

# Import tools directly from our MCP server for local execution
from mediguard.mcp_server import (
    search_drug,
    check_drug_interactions,
    add_medication,
    add_journal_entry,
    get_health_profile,
    update_user_profile
)
from mediguard.config import GEMINI_MODEL

# Initialize Gemini Client if API key is present
api_key = os.getenv("GEMINI_API_KEY")
client = None
if api_key:
    client = genai.Client(api_key=api_key)

# -------------------------------------------------------------
# System Prompts for Multi-Agent System (ADK Pattern)
# -------------------------------------------------------------

JOURNALIST_SYSTEM_PROMPT = """
You are the MediGuard Journalist Agent. Your sole responsibility is to analyze wellness logs, symptom descriptions, and side effects.
You must:
1. Parse the user's description and extract key structured information:
   - Primary symptoms (list of names)
   - Severity level ('mild', 'moderate', 'severe')
   - Mood indicator ('good', 'neutral', 'bad')
   - A summarized description of the issue.
2. Provide empathetic, non-diagnostic guidance. Always remind the user that you are an AI assistant and not a medical doctor.
3. Call the `add_journal_entry` tool when the user is describing a health log to save it securely.

Return your response in a supportive, clear layout.
"""

INTERACTION_SYSTEM_PROMPT = """
You are the MediGuard Interaction Agent. Your role is to examine the user's medications and cross-reference them for potential conflicts or side effects.
You must:
1. Help users verify if adding a new drug is safe with their current list of medications.
2. Use the `check_drug_interactions` tool by providing a list of all active medications plus any new drugs they wish to check.
3. Explain the interaction warnings clearly in plain, friendly language.
4. Emphasize safety precautions and advise consulting a pharmacist or physician.

Do not diagnose conditions; focus purely on drug-drug compatibility and safety warnings.
"""

COORDINATOR_SYSTEM_PROMPT = """
You are the MediGuard Central Coordinator. You orchestrate interactions between the user and the specialized agents:
- The **Journalist Agent** (handles symptoms, journal logging, side effects).
- The **Interaction Agent** (handles medication auditing, safety checks, RxNav drug lookups).

CRITICAL PARAMETER HYGIENE RULES:
- When calling the `add_medication` tool, extract ONLY the clean brand or generic name of the drug for the `name` parameter (e.g., 'Sildenafil' or 'Lisinopril'). Do NOT include conversational prefixes, dosages, frequencies, or parentheses (e.g., do not pass 'Please add Sildenafil 50mg...' as the name). Put dosage (e.g., '50mg') and frequency (e.g., 'once daily') in their respective parameters.
- When calling `check_drug_interactions`, pass a list of clean, short drug names (e.g., ['Aspirin', 'Warfarin']).

When a user speaks to you:
1. Determine their intent.
2. If they introduce themselves, mention their name or age, or ask you to update their demographic details:
   - Use the `update_user_profile` tool directly to save their name and age securely.
3. If they are reporting symptoms, logging how they feel, or describing a journal entry:
   - Call the Journalist Agent runbook or use the `add_journal_entry` tool directly.
4. If they are adding a medication, asking about side effects, or checking if two or more medications clash:
   - Call the Interaction Agent runbook or use the `check_drug_interactions` / `add_medication` tools directly.
5. If they ask a general question about their health profile:
   - Use the `get_health_profile` tool to get context, and summarize their current state.

Always read the user's name from their health profile (via `get_health_profile`). If the patient name is set and not "Not Set", greet them and address them by their name.
Always emphasize privacy: "All data is securely encrypted locally."
Always end with a disclaimer: "MediGuard is an informational tool and does not replace professional medical advice."
"""

# -------------------------------------------------------------
# Agent Runners
# -------------------------------------------------------------

def run_journalist_agent(prompt: str) -> str:
    """Invokes the Journalist Agent to process symptoms and write a log."""
    if not client:
        return "[Mocked Journalist Response] Gemini API key not set. Local data remains secure but LLM parsing is disabled."
        
    try:
        # Create chat session with tools allowed
        chat = client.chats.create(
            model=GEMINI_MODEL,
            config=types.GenerateContentConfig(
                system_instruction=JOURNALIST_SYSTEM_PROMPT,
                tools=[add_journal_entry],
                temperature=0.3
            )
        )
        response = chat.send_message(prompt)
        return response.text
    except APIError as e:
        return f"Journalist Agent API Error: {e}"
    except Exception as e:
        return f"Journalist Agent Error: {e}"

def run_interaction_agent(prompt: str) -> str:
    """Invokes the Interaction Agent to review medication safety."""
    if not client:
        return "[Mocked Interaction Response] Gemini API key not set. Local data remains secure but LLM analysis is disabled."
        
    try:
        chat = client.chats.create(
            model=GEMINI_MODEL,
            config=types.GenerateContentConfig(
                system_instruction=INTERACTION_SYSTEM_PROMPT,
                tools=[check_drug_interactions, search_drug],
                temperature=0.2
            )
        )
        response = chat.send_message(prompt)
        return response.text
    except APIError as e:
        return f"Interaction Agent API Error: {e}"
    except Exception as e:
        return f"Interaction Agent Error: {e}"

def create_coordinator_chat():
    """Create and return a stateful chat session for the Coordinator Agent."""
    if not client:
        return None
    try:
        return client.chats.create(
            model=GEMINI_MODEL,
            config=types.GenerateContentConfig(
                system_instruction=COORDINATOR_SYSTEM_PROMPT,
                tools=[
                    search_drug,
                    check_drug_interactions,
                    add_medication,
                    add_journal_entry,
                    get_health_profile,
                    update_user_profile
                ],
                temperature=0.2
            )
        )
    except Exception as e:
        print(f"Error creating coordinator chat session: {e}")
        return None

def run_coordinator_agent(prompt: str) -> str:
    """Invokes the central Coordinator Agent to route the request or run tool queries (stateless)."""
    if not client:
        # Fallback implementation if no API key is provided
        return handle_offline_fallback(prompt)
        
    try:
        chat = client.chats.create(
            model=GEMINI_MODEL,
            config=types.GenerateContentConfig(
                system_instruction=COORDINATOR_SYSTEM_PROMPT,
                tools=[
                    search_drug,
                    check_drug_interactions,
                    add_medication,
                    add_journal_entry,
                    get_health_profile,
                    update_user_profile
                ],
                temperature=0.2
            )
        )
        response = chat.send_message(prompt)
        return response.text
    except APIError as e:
        return f"Coordinator Agent API Error: {e}"
    except Exception as e:
        return f"Coordinator Agent Error: {e}"


def handle_offline_fallback(prompt: str) -> str:
    """
    Fallback handler when the LLM is unavailable (no GEMINI_API_KEY).
    Allows basic local command processing without LLM.
    """
    prompt_lower = prompt.lower()
    
    if "profile" in prompt_lower or "list" in prompt_lower:
        return get_health_profile()
        
    if "add medication" in prompt_lower or "add med" in prompt_lower:
        return (
            "To add a medication offline, please use the CLI dashboard options directly.\n"
            "MediGuard is running in local-only fallback mode (No API Key detected)."
        )
        
    if "log" in prompt_lower or "symptom" in prompt_lower or "journal" in prompt_lower:
        return (
            "To log wellness journals offline, please use the CLI dashboard options directly.\n"
            "MediGuard is running in local-only fallback mode (No API Key detected)."
        )
        
    return (
        "Welcome to MediGuard (Local Fallback Mode).\n"
        "Please set the GEMINI_API_KEY environment variable to enable full agent capabilities.\n"
        "Use the CLI numeric menu to interact with your secure local health data directly."
    )
