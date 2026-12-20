"""Fail-closed consent recording before personal-data scanner egress."""
import logging
from typing import Callable, Optional

from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


def record_scanner_consent(
    client_id: str, subject: str, channel: str,
    get_room: Callable, get_principal: Callable, new_task_id: Callable,
) -> Optional[JSONResponse]:
    """Record the declared consent before invoking a scanner."""
    try:
        from agent_core.services.consent_ledger import record_consent_entry

        room = get_room(client_id)
        record_consent_entry(
            task_id=new_task_id(), subject=subject, client_id=client_id,
            operator_id=str(room.get("_owner") or get_principal() or "anonymous"),
            consent_declared=True, purpose="personal_data_scanner",
            retention_days=room.get("vault", {}).get("retention_days"),
            channel=channel,
        )
    except Exception:
        logger.warning("Tarama rıza defterine yazılamadı", exc_info=True)
        return JSONResponse(
            {"error": {"code": "CONSENT_LEDGER_UNAVAILABLE", "message": "Rıza kaydı yazılamadı; tarama başlatılmadı."}},
            status_code=503,
        )
    return None
