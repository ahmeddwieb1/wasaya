import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class WhatsAppSenderError(Exception):
    """Base class for WhatsApp sender errors."""


class WhatsAppPermanentError(WhatsAppSenderError):
    """Retrying without changing the request/configuration will not help."""


class WhatsAppTransientError(WhatsAppSenderError):
    """A temporary failure that may succeed on retry."""


class WhatsAppSender:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _validate_configuration(self) -> None:
        required = {
            "WHATSAPP_PHONE_NUMBER_ID":
                self.settings.whatsapp_phone_number_id,
            "WHATSAPP_ACCESS_TOKEN":
                self.settings.whatsapp_access_token,
            "WHATSAPP_WISH_TEMPLATE_NAME":
                self.settings.whatsapp_wish_template_name,
        }

        missing = [
            name
            for name, value in required.items()
            if not value.strip()
        ]

        if missing:
            raise WhatsAppPermanentError(
                "Missing WhatsApp configuration: " + ", ".join(missing)
            )

    async def send_wish_template(self, *, recipient_phone: str,
        recipient_name: str, sender_name: str, wish_title: str, wish_text: str,) -> None:
        self._validate_configuration()

        if len(wish_text) > self.settings.whatsapp_max_wish_chars:
            raise WhatsAppPermanentError(
                "Wish exceeds the configured WhatsApp character limit."
            )

        url = (
            "https://graph.facebook.com/v26.0/"
            f"{self.settings.whatsapp_phone_number_id}/messages"
        )

        # The phone number is stored in E.164 format in Wasaya.
        # The Cloud API recipient field uses the international number.
        recipient = recipient_phone.strip().lstrip("+")

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient,
            "type": "template",
            "template": {
                "name": self.settings.whatsapp_wish_template_name,
                "language": {
                    "code": self.settings.whatsapp_wish_template_language,
                },
                "components": [
                    {
                        "type": "body",
                        "parameters": [
                            {"type": "text", "text": recipient_name},
                            {"type": "text", "text": sender_name},
                            {"type": "text", "text": wish_title},
                            {"type": "text", "text": wish_text},
                        ],
                    },
                ],
            },
        }

        headers = {
            "Authorization": f"Bearer {self.settings.whatsapp_access_token}",
            "Content-Type": "application/json",
        }

        timeout = httpx.Timeout(15.0, connect=5.0)

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(
                    url,
                    headers=headers,
                    json=payload,
                )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise WhatsAppTransientError(
                f"WhatsApp network error: {type(exc).__name__}"
            ) from exc

        if response.is_success:
            logger.info("WhatsApp API accepted the message request.")
            return

        try:
            body = response.json()
            error = body.get("error", {})
            error_code = error.get("code")
            error_message = error.get(
                "message",
                "Unknown WhatsApp API error",
            )
        except (ValueError, AttributeError):
            error_code = None
            error_message = "Invalid error response from WhatsApp API"

        diagnostic = (
            f"WhatsApp API error: HTTP {response.status_code}; "
            f"code={error_code}; message={error_message}"
        )

        if response.status_code == 429 or response.status_code >= 500:
            raise WhatsAppTransientError(diagnostic)

        # Authentication, template, permission, and payload errors require
        # correction instead of automatic retries.
        raise WhatsAppPermanentError(diagnostic)