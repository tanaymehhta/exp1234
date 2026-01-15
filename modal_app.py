"""
Modal deployment for Gmail Summary Agent
Runs daily at 8 AM UTC to send email summaries.
"""

import modal

# Create Modal app
app = modal.App("gmail-summary-agent")

# Define the image with all dependencies and local code
image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "google-auth-oauthlib",
        "google-api-python-client",
        "claude-agent-sdk",
    )
    .add_local_file("gmail_agent.py", "/app/gmail_agent.py")
)


@app.function(
    image=image,
    secrets=[
        modal.Secret.from_name("anthropic-api-key"),
        modal.Secret.from_name("gmail-credentials"),
    ],
    schedule=modal.Cron("0 8 * * *"),  # Daily at 8 AM UTC
    timeout=300,
)
async def daily_email_summary():
    """Scheduled function - runs daily at 8 AM UTC."""
    import sys
    sys.path.insert(0, "/app")

    from gmail_agent import run_email_summary_agent

    print("Starting daily email summary...")
    result = await run_email_summary_agent()
    print(f"Completed: {result[:500] if result else 'No response'}...")
    return result


@app.function(
    image=image,
    secrets=[
        modal.Secret.from_name("anthropic-api-key"),
        modal.Secret.from_name("gmail-credentials"),
    ],
    timeout=300,
)
async def run_now():
    """Manual trigger - run with: modal run modal_app.py"""
    import sys
    sys.path.insert(0, "/app")

    from gmail_agent import run_email_summary_agent

    print("Running email summary agent manually...")
    result = await run_email_summary_agent()
    print(f"Completed: {result[:500] if result else 'No response'}...")
    return result


@app.local_entrypoint()
def main():
    """Local entrypoint for manual trigger."""
    print("Triggering email summary agent...")
    result = run_now.remote()
    print(f"Result: {result}")
