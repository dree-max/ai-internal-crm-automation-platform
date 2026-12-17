"""Admin-only integration diagnostics.

Lets admins see how outbound email is currently delivered (SMTP, webhook or
simulated) without exposing secrets, and send a test email to verify
credentials that were added to ``backend/.env``.
"""

from fastapi import APIRouter, Depends

from app.schemas import EmailDeliveryStatusOut, EmailTestRequest, EmailTestResult
from app.security import require_admin
from app.services.integrations import email_delivery_status, send_email_notification

router = APIRouter(
    prefix="/api/integrations",
    tags=["integrations"],
    dependencies=[Depends(require_admin)],
)


@router.get("/email", response_model=EmailDeliveryStatusOut)
def get_email_status() -> EmailDeliveryStatusOut:
    return EmailDeliveryStatusOut(**email_delivery_status())


@router.post("/email/test", response_model=EmailTestResult)
def send_test_email(payload: EmailTestRequest) -> EmailTestResult:
    """Send a test message using the currently configured delivery mode."""
    recipient = str(payload.to)
    result = send_email_notification(
        recipient,
        "AI CRM email delivery test",
        "This is a test message from your AI Internal CRM workspace. "
        "If you received it, outbound email is configured correctly.",
    )
    return EmailTestResult(
        to=recipient,
        delivered=bool(result.get("delivered")),
        mode=str(result.get("mode", "simulated")),
        error=str(result.get("error", "") or ""),
    )
