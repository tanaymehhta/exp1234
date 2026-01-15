"""
Gmail Summary Agent
Fetches emails from the last 24 hours and sends an AI-generated summary.
"""

import os
import asyncio
import base64
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from typing import Any
import json

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

from claude_agent_sdk import (
    tool,
    create_sdk_mcp_server,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    AssistantMessage,
    TextBlock,
)

# Gmail API scopes
SCOPES = [
    'https://www.googleapis.com/auth/gmail.readonly',
    'https://www.googleapis.com/auth/gmail.send'
]

# Paths
CREDENTIALS_PATH = os.environ.get('GMAIL_CREDENTIALS_PATH', 'credentials.json')
TOKEN_PATH = os.environ.get('GMAIL_TOKEN_PATH', 'token.json')
USER_EMAIL = os.environ.get('GMAIL_USER_EMAIL', '')


def get_gmail_service():
    """Authenticate and return Gmail API service."""
    creds = None

    # Check for token in environment variable (for Modal deployment)
    token_json = os.environ.get('GMAIL_TOKEN_JSON')
    if token_json:
        import json
        token_data = json.loads(token_json)
        creds = Credentials.from_authorized_user_info(token_data, SCOPES)
    # Load existing token from file
    elif os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)

    # Refresh or get new credentials
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            # For Modal deployment, we'll use stored token
            # For local dev, run OAuth flow
            if os.path.exists(CREDENTIALS_PATH):
                flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
                creds = flow.run_local_server(port=0)
            else:
                raise Exception("No credentials found. Run locally first to generate token.json")

        # Save token for future use
        with open(TOKEN_PATH, 'w') as token:
            token.write(creds.to_json())

    return build('gmail', 'v1', credentials=creds)


def fetch_recent_emails(hours: int = 24) -> list[dict]:
    """Fetch emails from the last N hours."""
    service = get_gmail_service()

    # Calculate timestamp for query
    after_time = datetime.now() - timedelta(hours=hours)
    query = f"after:{int(after_time.timestamp())}"

    # Get message list
    results = service.users().messages().list(
        userId='me',
        q=query,
        maxResults=50
    ).execute()

    messages = results.get('messages', [])
    emails = []

    for msg in messages:
        # Get full message
        full_msg = service.users().messages().get(
            userId='me',
            id=msg['id'],
            format='full'
        ).execute()

        # Extract headers
        headers = full_msg.get('payload', {}).get('headers', [])
        header_dict = {h['name']: h['value'] for h in headers}

        # Extract body
        body = ""
        payload = full_msg.get('payload', {})

        if 'body' in payload and payload['body'].get('data'):
            body = base64.urlsafe_b64decode(payload['body']['data']).decode('utf-8', errors='ignore')
        elif 'parts' in payload:
            for part in payload['parts']:
                if part.get('mimeType') == 'text/plain' and part.get('body', {}).get('data'):
                    body = base64.urlsafe_b64decode(part['body']['data']).decode('utf-8', errors='ignore')
                    break

        # Truncate body if too long
        if len(body) > 1000:
            body = body[:1000] + "..."

        emails.append({
            'id': msg['id'],
            'from': header_dict.get('From', 'Unknown'),
            'to': header_dict.get('To', 'Unknown'),
            'subject': header_dict.get('Subject', '(No Subject)'),
            'date': header_dict.get('Date', 'Unknown'),
            'snippet': full_msg.get('snippet', ''),
            'body': body
        })

    return emails


def send_email(to: str, subject: str, body: str) -> dict:
    """Send an email."""
    service = get_gmail_service()

    message = MIMEText(body)
    message['to'] = to
    message['subject'] = subject

    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()

    result = service.users().messages().send(
        userId='me',
        body={'raw': raw}
    ).execute()

    return result


# Define tools for the agent
@tool("fetch_emails", "Fetch emails from the last N hours", {"hours": int})
async def fetch_emails_tool(args: dict[str, Any]) -> dict[str, Any]:
    """Tool to fetch recent emails."""
    hours = args.get('hours', 24)

    try:
        emails = fetch_recent_emails(hours)

        if not emails:
            return {
                "content": [{"type": "text", "text": f"No emails found in the last {hours} hours."}]
            }

        # Format emails for the agent
        email_text = f"Found {len(emails)} emails from the last {hours} hours:\n\n"
        for i, email in enumerate(emails, 1):
            email_text += f"--- Email {i} ---\n"
            email_text += f"From: {email['from']}\n"
            email_text += f"Subject: {email['subject']}\n"
            email_text += f"Date: {email['date']}\n"
            email_text += f"Preview: {email['snippet']}\n"
            if email['body']:
                email_text += f"Body:\n{email['body']}\n"
            email_text += "\n"

        return {
            "content": [{"type": "text", "text": email_text}]
        }
    except Exception as e:
        return {
            "content": [{"type": "text", "text": f"Error fetching emails: {str(e)}"}],
            "is_error": True
        }


@tool("send_email", "Send an email", {"to": str, "subject": str, "body": str})
async def send_email_tool(args: dict[str, Any]) -> dict[str, Any]:
    """Tool to send an email."""
    try:
        result = send_email(args['to'], args['subject'], args['body'])
        return {
            "content": [{"type": "text", "text": f"Email sent successfully! Message ID: {result['id']}"}]
        }
    except Exception as e:
        return {
            "content": [{"type": "text", "text": f"Error sending email: {str(e)}"}],
            "is_error": True
        }


@tool("get_user_email", "Get the user's email address", {})
async def get_user_email_tool(args: dict[str, Any]) -> dict[str, Any]:
    """Tool to get the user's email address."""
    email = USER_EMAIL
    if not email:
        try:
            service = get_gmail_service()
            profile = service.users().getProfile(userId='me').execute()
            email = profile.get('emailAddress', 'Unknown')
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"Error getting email: {str(e)}"}],
                "is_error": True
            }

    return {
        "content": [{"type": "text", "text": f"User email: {email}"}]
    }


async def run_email_summary_agent():
    """Run the email summary agent."""
    # Create MCP server with our tools
    gmail_server = create_sdk_mcp_server(
        name="gmail",
        version="1.0.0",
        tools=[fetch_emails_tool, send_email_tool, get_user_email_tool]
    )

    # Configure agent options
    options = ClaudeAgentOptions(
        mcp_servers={"gmail": gmail_server},
        allowed_tools=[
            "mcp__gmail__fetch_emails",
            "mcp__gmail__send_email",
            "mcp__gmail__get_user_email"
        ]
    )

    # The prompt for the agent
    prompt = """You are an email summary assistant. Your task is to:

1. First, get the user's email address using the get_user_email tool
2. Fetch all emails from the last 24 hours using the fetch_emails tool
3. Analyze the emails and create a comprehensive summary that includes:
   - Total number of emails received
   - Key highlights and important emails (urgent matters, action items)
   - Categories of emails (work, personal, newsletters, promotions, etc.)
   - Any emails that might need immediate attention
4. Send the summary to the user's email address using the send_email tool
   - Use a clear subject line like "Your Daily Email Summary - [Today's Date]"
   - Format the body nicely with sections

Be concise but thorough. Focus on what's important and actionable."""

    print(f"[{datetime.now()}] Starting email summary agent...")

    async with ClaudeSDKClient(options=options) as client:
        await client.query(prompt)

        final_response = ""
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        print(f"Agent: {block.text}")
                        final_response += block.text + "\n"

    print(f"[{datetime.now()}] Agent completed.")
    return final_response


# For local testing
if __name__ == "__main__":
    asyncio.run(run_email_summary_agent())
