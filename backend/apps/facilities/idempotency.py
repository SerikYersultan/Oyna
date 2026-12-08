from hashlib import sha256
from json import dumps
from re import fullmatch

from config.errors import DomainError

from .models import IdempotencyRecord


def fingerprint(payload):
    return sha256(dumps(payload, default=str, sort_keys=True).encode()).hexdigest()


def request_key(key):
    if not fullmatch(r"[a-zA-Z0-9._:-]{1,128}", key):
        code = "MISSING_IDEMPOTENCY_KEY" if not key else "VALIDATION_ERROR"
        raise DomainError(400, code, "Provide a valid Idempotency-Key header.")
    return key


def replay(lookup, digest):
    """Call while holding the actor row lock, including calls on different facilities."""
    record = IdempotencyRecord.objects.filter(**lookup).first()
    if record is None:
        return None
    if record.request_hash != digest:
        raise DomainError(409, "IDEMPOTENCY_CONFLICT", "This key was used for a different request.")
    return record.response_body, record.response_status


def remember(lookup, digest, body, status):
    IdempotencyRecord.objects.create(
        **lookup,
        request_hash=digest,
        response_status=status,
        response_body=body,
    )
    return body, status
