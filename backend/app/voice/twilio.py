"""Twilio plumbing: answering a call, checking it's really Twilio, transferring.

How a call starts:
    1. Someone calls the Twilio number. Twilio POSTs to /voice/incoming.
    2. We check the X-Twilio-Signature header (HMAC of the URL + form fields
       with our Auth Token), so nobody else can start (and pay for) calls.
    3. We answer with TwiML: <Connect><Stream url="wss://.../voice/stream">,
       which makes Twilio open a WebSocket to us carrying the call audio.
       A short-lived signed token rides along as a <Parameter>, so the
       WebSocket only accepts streams for calls that passed step 2.
    4. When our WebSocket closes, Twilio continues with the next TwiML verb:
       a goodbye message, then the call ends.
"""

import hashlib
import hmac
import time
from xml.sax.saxutils import escape, quoteattr

from twilio.request_validator import RequestValidator

TOKEN_TTL_SECONDS = 120  # the stream must start within 2 minutes of the webhook


def is_valid_twilio_request(
    auth_token: str, url: str, params: dict[str, str], signature: str | None
) -> bool:
    """True if Twilio signed this exact URL + form fields with our Auth Token."""
    if not signature:
        return False
    return bool(RequestValidator(auth_token).validate(url, params, signature))


def explain_bad_signature(
    auth_token: str,
    expected_url: str,
    actual_url: str,
    params: dict[str, str],
    signature: str | None,
) -> str:
    """Why a signature failed, for the server log. Never includes the token itself.

    Twilio signs the URL it called. If the signature is valid for the URL the
    request really arrived on, PUBLIC_BASE_URL is wrong; otherwise the token is.
    """
    if not signature:
        return "no X-Twilio-Signature header (not a request from Twilio)"
    if expected_url != actual_url and is_valid_twilio_request(
        auth_token, actual_url, params, signature
    ):
        return f"PUBLIC_BASE_URL is wrong: Twilio called {actual_url}, expected {expected_url}"
    token = auth_token.strip()
    shape = (
        "looks like an Auth Token (32 hex characters)"
        if len(token) == 32 and all(c in "0123456789abcdef" for c in token)
        else f"does NOT look like an Auth Token ({len(auth_token)} characters)"
    )
    if token != auth_token:
        shape += ", has spaces around it"
    return f"TWILIO_AUTH_TOKEN doesn't match this Twilio account; the configured value {shape}"


def sign_stream_token(secret: str, call_sid: str, now: float | None = None) -> str:
    """A token "<expiry>.<hmac>" that is only valid for this CallSid."""
    expires = int((now if now is not None else time.time()) + TOKEN_TTL_SECONDS)
    mac = hmac.new(secret.encode(), f"{call_sid}.{expires}".encode(), hashlib.sha256)
    return f"{expires}.{mac.hexdigest()}"


def verify_stream_token(secret: str, call_sid: str, token: str, now: float | None = None) -> bool:
    try:
        expires_text, mac = token.split(".", 1)
        expires = int(expires_text)
    except (ValueError, AttributeError):
        return False
    if (now if now is not None else time.time()) > expires:
        return False
    expected = hmac.new(secret.encode(), f"{call_sid}.{expires}".encode(), hashlib.sha256)
    return hmac.compare_digest(expected.hexdigest(), mac)


GOODBYE = "Thank you for calling ClaimPilot. Goodbye. Merci, au revoir."
UNAVAILABLE = "Sorry, our automated claims line is not available right now. Please call back later."


def stream_twiml(stream_url: str, token: str) -> str:
    """Connect the call audio to our WebSocket; say goodbye when it closes."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?><Response><Connect>'
        f"<Stream url={quoteattr(stream_url)}>"
        f'<Parameter name="token" value={quoteattr(token)}/>'
        "</Stream></Connect>"
        f"<Say>{escape(GOODBYE)}</Say></Response>"
    )


def say_twiml(text: str) -> str:
    return f'<?xml version="1.0" encoding="UTF-8"?><Response><Say>{escape(text)}</Say></Response>'


def transfer_twiml(number: str, message: str) -> str:
    """Tell the caller, then ring the human. Replaces the call's TwiML (ends the stream)."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?><Response>'
        f"<Say>{escape(message)}</Say><Dial>{escape(number)}</Dial></Response>"
    )
