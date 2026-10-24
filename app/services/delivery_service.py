import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.delivery import Delivery
from app.models.wish import Wish
from app.repositories.delivery_repository import DeliveryRepository
from app.services.notification_service import NotificationService
from app.services.whatsapp_sender import WhatsAppPermanentError, WhatsAppSender, WhatsAppTransientError

logger = logging.getLogger(__name__)


class DeliveryService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.delivery_repo = DeliveryRepository(db)
        self.notification_service = NotificationService()
        self.whatsapp_sender = WhatsAppSender()

    async def create_delivery(self, wish: Wish) -> Delivery:
        if wish.status != Wish.Status.READY:
            raise ValueError("Only READY wishes can have a delivery prepared.")
        if wish.content_type != Wish.ContentType.TEXT:
            raise ValueError("V4.2 supports text-only delivery; media delivery is deferred.")

        if not wish.content_text:
            raise ValueError("Wish text is required for delivery.")

        if not wish.recipient_name:
            raise ValueError("Recipient name is required for delivery.")

        if wish.channel == Wish.Channel.EMAIL:
            if not wish.recipient_email:
                raise ValueError("EMAIL delivery requires recipient_email.")
            channel = Delivery.Channel.EMAIL

        elif wish.channel == Wish.Channel.WHATSAPP:
            if not wish.recipient_phone:
                raise ValueError("WHATSAPP delivery requires recipient_phone.")
            channel = Delivery.Channel.WHATSAPP

        else:
            raise ValueError("Unsupported delivery channel.")

        return await self.delivery_repo.create(
            Delivery(wish_id=wish.id, channel=channel, status=Delivery.Status.PENDING))

    async def process_due_deliveries(self, batch_size: int = 20) -> int:
        await self.delivery_repo.reset_stale_sending()
        processed = 0
        for _ in range(batch_size):
            delivery = await self.delivery_repo.claim_next_due()
            if delivery is None:
                break
            wish = delivery.wish
            try:
                validation_error = self._get_eligibility_error(
                    delivery,
                    wish,
                )

                if validation_error:
                    await self.delivery_repo.mark_failed_permanently(
                        delivery.id,
                        validation_error,
                    )
                    processed += 1
                    continue

                sender_name = wish.user.full_name or wish.user.email
                recipient_name = wish.recipient_name or ""

                if delivery.channel == Delivery.Channel.EMAIL:
                    await asyncio.to_thread(
                        self.notification_service.send_wish_email,
                        recipient_email=wish.recipient_email,
                        recipient_name=recipient_name,
                        sender_name=sender_name,
                        wish_title=wish.title or "A message for you",
                        wish_text=wish.content_text,
                    )

                elif delivery.channel == Delivery.Channel.WHATSAPP:
                    await self.whatsapp_sender.send_wish_template(
                        recipient_phone=wish.recipient_phone,
                        recipient_name=recipient_name,
                        sender_name=sender_name,
                        wish_title=wish.title or "A message for you",
                        wish_text=wish.content_text,
                    )

                else:
                    await self.delivery_repo.mark_failed_permanently(
                        delivery.id,
                        f"Unsupported delivery channel: {delivery.channel}",
                    )
                    processed += 1
                    continue

                await self.delivery_repo.mark_sent(delivery.id)

                logger.info(
                    "Delivery accepted by sender: delivery_id=%s channel=%s",
                    delivery.id,
                    delivery.channel.value,
                )

            except WhatsAppPermanentError as exc:
                logger.error(
                    "Permanent WhatsApp failure: delivery_id=%s error=%s",
                    delivery.id,
                    str(exc),
                )
                await self._persist_permanent_failure(
                    delivery.id,
                    str(exc),
                )

            except WhatsAppTransientError as exc:
                logger.warning(
                    "Transient WhatsApp failure: delivery_id=%s error=%s",
                    delivery.id,
                    str(exc),
                )
                await self._persist_retryable_failure(
                    delivery.id,
                    exc,
                )

            except Exception as exc:
                logger.exception(
                    "Delivery attempt failed: delivery_id=%s channel=%s",
                    delivery.id,
                    delivery.channel.value,
                )
                await self._persist_retryable_failure(
                    delivery.id,
                    exc,
                )

            processed += 1

        return processed

    @staticmethod
    def _get_eligibility_error(
        delivery: Delivery,
        wish: Wish,
    ) -> str | None:
        if wish.status != Wish.Status.READY:
            return "Wish is not READY for delivery."

        if wish.content_type != Wish.ContentType.TEXT:
            return "Only text wishes are supported by the current delivery worker."

        if not wish.content_text:
            return "Wish text is empty."

        if not wish.recipient_name:
            return "Wish recipient name is missing."

        if delivery.channel == Delivery.Channel.EMAIL:
            if wish.channel != Wish.Channel.EMAIL:
                return "Delivery channel does not match the Wish channel."
            if not wish.recipient_email:
                return "EMAIL delivery requires recipient_email."

        elif delivery.channel == Delivery.Channel.WHATSAPP:
            if wish.channel != Wish.Channel.WHATSAPP:
                return "Delivery channel does not match the Wish channel."
            if not wish.recipient_phone:
                return "WHATSAPP delivery requires recipient_phone."

        else:
            return f"Unsupported delivery channel: {delivery.channel}"

        return None

    async def _persist_permanent_failure(
        self,
        delivery_id: str,
        error_message: str,
    ) -> None:
        try:
            await self.delivery_repo.mark_failed_permanently(
                delivery_id,
                error_message,
            )
        except Exception:
            await self.db.rollback()
            logger.exception(
                "Could not persist permanent delivery failure: delivery_id=%s",
                delivery_id,
            )

    async def _persist_retryable_failure(
        self,
        delivery_id: str,
        exc: Exception,
    ) -> None:
        try:
            await self.delivery_repo.mark_failed_attempt(
                delivery_id,
                f"{type(exc).__name__}: {exc}",
            )
        except Exception:
            await self.db.rollback()
            logger.exception(
                "Could not persist delivery retry: delivery_id=%s",
                delivery_id,
            )