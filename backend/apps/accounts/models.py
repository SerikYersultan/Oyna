from uuid import uuid4

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower
from django.utils.crypto import salted_hmac


class Role(models.TextChoices):
    PLAYER = "PLAYER", "Player"
    OWNER = "OWNER", "Owner"
    ADMIN = "ADMIN", "Admin"


class OwnerStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class UserManager(BaseUserManager):
    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        return super().normalize_email(email).strip().lower()

    def create_user(self, email, password=None, **fields):
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=self.normalize_email(email), **fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **fields):
        fields.setdefault("role", Role.ADMIN)
        fields.setdefault("is_staff", True)
        fields.setdefault("is_superuser", True)
        if fields["role"] != Role.ADMIN or not fields["is_staff"] or not fields["is_superuser"]:
            raise ValueError("A superuser must be an admin with staff and superuser permissions.")
        return self.create_user(email, password, **fields)


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    username = None
    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=80)
    city = models.ForeignKey("facilities.City", null=True, blank=True, on_delete=models.SET_NULL)
    role = models.CharField(max_length=6, choices=Role, default=Role.PLAYER)
    owner_status = models.CharField(max_length=8, choices=OwnerStatus, null=True, blank=True)

    auth_epoch = models.PositiveIntegerField(default=0)
    owner_review_reason = models.CharField(max_length=500, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["display_name"]
    objects = UserManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="unique_case_insensitive_email"),
            models.CheckConstraint(
                condition=(
                    models.Q(role=Role.OWNER, owner_status__in=OwnerStatus.values, owner_status__isnull=False)
                    | models.Q(role__in=[Role.PLAYER, Role.ADMIN], owner_status__isnull=True)
                ),
                name="valid_account_role_and_owner_status",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(role=Role.ADMIN, is_staff=True)
                    | models.Q(role__in=[Role.PLAYER, Role.OWNER], is_staff=False, is_superuser=False)
                ),
                name="staff_and_superuser_require_admin_role",
            ),
        ]

    def _get_session_auth_hash(self, secret=None):
        original = super()._get_session_auth_hash(secret=secret)
        if not self.auth_epoch:
            return original
        return salted_hmac(
            "oyna.account.epoch", f"{original}:{self.auth_epoch}", secret=secret, algorithm="sha256"
        ).hexdigest()

    def clean(self):
        super().clean()
        self.email = User.objects.normalize_email(self.email)


class AuthAttempt(models.Model):
    key = models.CharField(primary_key=True, max_length=64)
    expires_at = models.DateTimeField(db_index=True)
    count = models.PositiveSmallIntegerField()
