from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import OwnerStatus, User
from config.errors import DomainError

from .idempotency import fingerprint, remember, replay, request_key
from .models import ClaimKind, Facility, Slot, SlotClaim, VerificationStatus
from .schedule import active_claims, block_data, overlaps, slot_data, validate_interval


def slot_conflict(message="The interval overlaps an existing slot or active claim."):
    return DomainError(409, "SLOT_CONFLICT", message)


def approved_owner(owner):
    if not owner.is_active or owner.owner_status != OwnerStatus.APPROVED:
        raise DomainError(403, "OWNER_NOT_APPROVED", "Owner approval is required to manage scheduling.")


def owner_and_venue_approved(owner, facility):
    approved_owner(owner)
    if not facility.is_active or facility.verification_status != VerificationStatus.APPROVED:
        raise DomainError(
            403, "FACILITY_NOT_APPROVED", "An active, approved venue is required to manage scheduling."
        )


def owner_lock(owner_id):
    return User.objects.select_for_update().get(pk=owner_id)


def facility_lock(owner_id, pk):
    return get_object_or_404(Facility.objects.select_for_update(), pk=pk, owner_id=owner_id)


def save_interval(record):
    try:
        with transaction.atomic():
            record.save()
    except IntegrityError as exc:
        code = getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None)
        if code in {"exclusive_facility_slots", "exclusive_active_claims", "unique_active_claim_per_slot"}:
            raise slot_conflict() from exc
        raise


def validate_slot_change(slot):
    validate_interval(slot.facility, slot.starts_at, slot.ends_at)
    siblings = Slot.objects.filter(facility_id=slot.facility_id).exclude(pk=slot.pk)
    if overlaps(siblings, slot.starts_at, slot.ends_at).exists():
        raise slot_conflict()
    if overlaps(active_claims(slot.facility_id), slot.starts_at, slot.ends_at).exists():
        raise slot_conflict()


@transaction.atomic
def publish_slot(owner_id, facility_id, data):
    owner = owner_lock(owner_id)
    venue = facility_lock(owner_id, facility_id)
    owner_and_venue_approved(owner, venue)
    if data.get("is_published", True) is False:
        raise ValidationError(
            {"is_published": ["New slots are published. Use the slot edit route to withdraw one."]}
        )
    slot = Slot(facility=venue, **data)
    validate_slot_change(slot)
    save_interval(slot)
    return slot_details(slot, [])


@transaction.atomic
def change_slot(owner_id, slot_id, data):
    ref = get_object_or_404(Slot, pk=slot_id, facility__owner_id=owner_id)
    owner = owner_lock(owner_id)
    venue = facility_lock(owner_id, ref.facility_id)
    owner_and_venue_approved(owner, venue)
    slot = get_object_or_404(Slot, pk=slot_id, facility=venue)
    claims = active_claims(venue.pk)
    if any(getattr(slot, key) != value for key, value in data.items()):
        if claims.filter(slot=slot).exists() or overlaps(claims, slot.starts_at, slot.ends_at).exists():
            raise slot_conflict("This slot is protected by an active claim.")
        for field, value in data.items():
            setattr(slot, field, value)
        validate_slot_change(slot)
        save_interval(slot)
    return slot_details(slot, list(overlaps(claims, slot.starts_at, slot.ends_at)))


def slot_details(slot, claims):
    return dict(
        slot_data(slot, claims, timezone.now()),
        is_published=slot.is_published,
        price_override_kzt=slot.price_override_kzt,
    )


@transaction.atomic
def create_block(owner_id, facility_id, data, key):
    owner = owner_lock(owner_id)
    venue = facility_lock(owner_id, facility_id)
    owner_and_venue_approved(owner, venue)
    lookup = {"actor_id": owner_id, "operation": "create_owner_block", "key": request_key(key)}
    digest = fingerprint({"facility": str(facility_id), **data})
    if cached := replay(lookup, digest):
        return cached
    starts_at, ends_at = data["starts_at"], data["ends_at"]
    validate_interval(venue, starts_at, ends_at)
    if slot_id := data.get("slot_id"):
        slot = get_object_or_404(Slot, pk=slot_id, facility=venue)
        if (starts_at, ends_at) != (slot.starts_at, slot.ends_at):
            raise ValidationError({"slot_id": ["The block must match the selected slot’s interval."]})
    if overlaps(active_claims(venue.pk), starts_at, ends_at).exists():
        raise slot_conflict()
    claim = SlotClaim(facility=venue, kind=ClaimKind.OWNER_BLOCK, **data)
    save_interval(claim)
    return remember(lookup, digest, block_data(claim), 201)


@transaction.atomic
def release_block(owner_id, block_id):
    ref = get_object_or_404(SlotClaim, pk=block_id, kind=ClaimKind.OWNER_BLOCK, facility__owner_id=owner_id)
    owner = owner_lock(owner_id)
    facility_lock(owner_id, ref.facility_id)
    approved_owner(owner)
    claim = get_object_or_404(SlotClaim, pk=block_id, kind=ClaimKind.OWNER_BLOCK)
    if claim.released_at is None:
        claim.released_at = timezone.now()
        claim.save(update_fields=["released_at"])
