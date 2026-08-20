"""Thin orchestration over WhatsAppProvider for the /whatsapp dashboard's
connect/disconnect/status actions. Unlike Gmail (which stores encrypted
OAuth tokens in MySQL), WhatsApp's session/auth state lives entirely in
the local whatsapp-service process's own session directory (Baileys'
multi-file auth state) - see the Phase 6E spec's "do NOT store WhatsApp
authentication state in MySQL unless genuinely required" - so this class
holds no database dependency at all, just the DISABLED-when-not-configured
guard and safe error translation.
"""
from app.core.config import Settings
from app.whatsapp.exceptions import WhatsAppUnavailableError
from app.whatsapp.provider import WhatsAppConnectionStatus, WhatsAppProvider, WhatsAppStatusInfo


class WhatsAppConnectionService:
    def __init__(self, provider: WhatsAppProvider, settings: Settings):
        self._provider = provider
        self._settings = settings

    def _disabled_status(self) -> WhatsAppStatusInfo:
        return WhatsAppStatusInfo(
            status=WhatsAppConnectionStatus.DISABLED,
            qr=None,
            account=None,
            error_message=None,
            last_connected_at=None,
        )

    async def status(self) -> WhatsAppStatusInfo:
        if not self._settings.whatsapp_enabled:
            return self._disabled_status()
        try:
            return await self._provider.status()
        except WhatsAppUnavailableError as exc:
            return WhatsAppStatusInfo(
                status=WhatsAppConnectionStatus.ERROR,
                qr=None,
                account=None,
                error_message=str(exc),
                last_connected_at=None,
            )

    async def connect(self) -> WhatsAppStatusInfo:
        if not self._settings.whatsapp_enabled:
            return self._disabled_status()
        try:
            return await self._provider.connect()
        except WhatsAppUnavailableError as exc:
            return WhatsAppStatusInfo(
                status=WhatsAppConnectionStatus.ERROR,
                qr=None,
                account=None,
                error_message=str(exc),
                last_connected_at=None,
            )

    async def disconnect(self) -> WhatsAppStatusInfo:
        if not self._settings.whatsapp_enabled:
            return self._disabled_status()
        try:
            return await self._provider.disconnect()
        except WhatsAppUnavailableError as exc:
            return WhatsAppStatusInfo(
                status=WhatsAppConnectionStatus.ERROR,
                qr=None,
                account=None,
                error_message=str(exc),
                last_connected_at=None,
            )
