"""One-time codes by text message, via Twilio Verify (docs checked 2026-11-29).

Twilio Verify creates the code, texts it, expires it after 10 minutes and checks
it, so this app never sees or stores the code it sent. We only ask:
    send(phone)          → True if Twilio accepted the request
    check(phone, code)   → True only if Twilio says the code is approved

Blocking calls (Twilio's Python library is sync); app/voice/routes.py runs them
in a thread. Tests use a fake with the same two methods.
"""

import logging
import re

from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

logger = logging.getLogger(__name__)


class TwilioVerify:
    def __init__(self, account_sid: str, auth_token: str, service_sid: str) -> None:
        self._service = Client(account_sid, auth_token).verify.v2.services(service_sid)

    def send(self, phone: str) -> bool:
        try:
            verification = self._service.verifications.create(to=phone, channel="sms")
        except TwilioRestException as exc:
            # The message can contain the phone number: log only Twilio's error code.
            logger.warning("Verify send failed: Twilio error %s (HTTP %s)", exc.code, exc.status)
            return False
        return verification.status == "pending"

    def check(self, phone: str, code: str) -> bool:
        digits = re.sub(r"\D", "", code)
        if not 4 <= len(digits) <= 10:
            return False
        try:
            result = self._service.verification_checks.create(to=phone, code=digits)
        except TwilioRestException as exc:
            # 404 = no pending code (expired, already used, or too many attempts)
            logger.warning("Verify check failed: Twilio error %s (HTTP %s)", exc.code, exc.status)
            return False
        return result.status == "approved"  # 'valid' is a legacy field; use status
