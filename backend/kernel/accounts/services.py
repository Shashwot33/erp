from __future__ import annotations

import base64
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict, cast
from uuid import UUID

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop
from rest_framework.exceptions import AuthenticationFailed, Throttled
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from kernel.accounts.demo import eligible
from kernel.accounts.models import Challenge, DeviceSession, Membership, RateLimit, User
from kernel.accounts.selectors import active_sessions, find_member, member_for_user
from kernel.accounts.sms import sms_adapter
from kernel.audit.services import record
from kernel.rbac.services import requires_totp
from kernel.tenancy.context import scope, tenant_id

AUTH_FAILURE = gettext_noop("Authentication credentials are invalid.")
CHALLENGE_MINUTES = 5
MAX_CHALLENGE_ATTEMPTS = 5


class TokenPair(TypedDict):
    access: str
    refresh: str


def normalize_identifier(identifier: str) -> str:
    return identifier.strip().lower()


def credential_stamp(user: User) -> str:
    return salted_hmac(
        "sansar.auth.credential", f"{user.password}:{user.totp_secret}", algorithm="sha256"
    ).hexdigest()


def set_actor(user: User) -> None:
    active = scope.get()
    if active is not None:
        active.actor_id = user.pk


def limit_attempt(action: str, identifier: str = "", *, limit: int = 8) -> None:
    active = scope.get()
    if active is None:
        raise AuthenticationFailed(_(AUTH_FAILURE))
    # Use independent network and account limits, with a stable lock order.
    subjects = [(f"ip:{active.ip}", limit * 5)]
    if identifier:
        subjects.append((f"identifier:{identifier}", limit))
    blocked = False
    now = timezone.now()
    start = now.replace(minute=(now.minute // 10) * 10, second=0, microsecond=0)
    with transaction.atomic():
        for subject, maximum in sorted(subjects):
            key = salted_hmac("sansar.auth.rate", f"{action}:{subject}").hexdigest()
            bucket, _created = RateLimit.objects.select_for_update().get_or_create(
                tenant_id=active.tenant_id,
                bucket=key,
                defaults={"window": start},
            )
            if bucket.window != start:
                bucket.count = 0
                bucket.window = start
            if bucket.count >= maximum:
                blocked = True
                continue
            bucket.count += 1
            bucket.save()
    if blocked:
        raise Throttled(wait=(start + timedelta(minutes=10) - now).total_seconds())


def make_challenge(
    user: User | None, purpose: str, code: str = "", *, metadata: dict[str, Any] | None = None
) -> Challenge:
    return Challenge.objects.create(
        user=user,
        purpose=purpose,
        digest=make_password(code) if code else "",
        expires_at=timezone.now() + timedelta(minutes=CHALLENGE_MINUTES),
        metadata=metadata or {},
    )


def fernet() -> Fernet:
    key = salted_hmac("sansar.auth.totp", "", algorithm="sha256").digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(secret: str) -> str:
    return fernet().encrypt(secret.encode()).decode()


def verify_totp(user: User, secret: str, code: str) -> bool:
    try:
        totp = pyotp.TOTP(fernet().decrypt(secret.encode()).decode())
        counter = int(timezone.now().timestamp()) // totp.interval
        for step in (counter, counter - 1, counter + 1):
            if step > user.totp_counter and constant_time_compare(totp.generate_otp(step), code):
                user.totp_counter = step
                return True
    except InvalidToken:
        return False
    return False


def token_pair(
    user: User, session: DeviceSession, *, totp_at: int = 0, demo: bool = False
) -> TokenPair:
    token = RefreshToken.for_user(user)
    token["tenant"] = str(session.tenant_id)
    token["sid"] = str(session.pk)
    token["credential"] = credential_stamp(user)
    token["totp_at"] = totp_at
    if demo:
        token["demo"] = True
    session.refresh_jti = cast(str, token["jti"])
    session.expires_at = datetime.fromtimestamp(cast(int, token["exp"]), UTC)
    session.save()
    return {"access": str(token.access_token), "refresh": str(token)}


@transaction.atomic
def new_session(
    user: User, label: str, *, verified_totp: bool = False, demo: bool = False
) -> TokenPair:
    active = scope.get()
    if active is None:
        raise AuthenticationFailed(_(AUTH_FAILURE))
    if demo and not eligible(user):
        raise AuthenticationFailed(_(AUTH_FAILURE))
    if not demo and requires_totp(user) and not verified_totp:
        raise AuthenticationFailed(
            _("Sign in with your password to set up two-factor authentication.")
        )
    set_actor(user)
    session = DeviceSession(
        user=user,
        expires_at=timezone.now(),
        label=label,
        user_agent=active.user_agent,
        ip=active.ip,
        tenant_id=active.tenant_id,
    )
    pair = token_pair(
        user,
        session,
        totp_at=int(timezone.now().timestamp()) if verified_totp and not demo else 0,
        demo=demo,
    )
    record("demo_sign_in" if demo else "sign_in", "accounts.devicesession", session.pk)
    return pair


def logged_in_or_factor(user: User, label: str) -> TokenPair | dict[str, str]:
    if user.totp_secret:
        challenge = make_challenge(user, "totp_login", metadata={"stamp": credential_stamp(user)})
        return {"challenge": str(challenge.pk), "factor": "totp"}
    return new_session(user, label)


def password_login(
    identifier: str, password: str, label: str, *, enroll_totp: bool = False
) -> TokenPair | dict[str, str]:
    identifier = normalize_identifier(identifier)
    limit_attempt("login", identifier)
    member = find_member(identifier)
    if member is None:
        make_password(password)
        raise AuthenticationFailed(_(AUTH_FAILURE))
    if not check_password(password, member.user.password):
        raise AuthenticationFailed(_(AUTH_FAILURE))
    if not member.user.totp_secret and (enroll_totp or requires_totp(member.user)):
        challenge, uri = prepare_totp(member.user, purpose="totp_enroll")
        return {"challenge": str(challenge), "factor": "totp_setup_required", "uri": uri}
    return logged_in_or_factor(member.user, label)


def deliver(challenge: Challenge, destination: str, code: str) -> None:
    if "@" in destination:
        send_mail(
            _("Sansar ERP password reset"),
            _("Your password reset code is %(code)s. Request: %(request)s")
            % {"code": code, "request": challenge.pk},
            settings.DEFAULT_FROM_EMAIL,
            [destination],
        )
    elif settings.AUTH_FAKE_SMS_ENABLED:
        # Production enables SMS only after configuring a delivery adapter.
        sms_adapter().send_code(destination, code)
        cache.set(f"dev:sms:{challenge.pk}", code, timeout=CHALLENGE_MINUTES * 60)


def request_code(identifier: str, purpose: str) -> UUID:
    identifier = normalize_identifier(identifier)
    limit_attempt("send_code", identifier, limit=4)
    member = find_member(identifier)
    user = member.user if member else None
    if purpose == "sms_login" and not settings.AUTH_FAKE_SMS_ENABLED:
        user = None
    if "@" not in identifier and not settings.AUTH_FAKE_SMS_ENABLED:
        user = None
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = make_challenge(
        user, purpose, code, metadata={"stamp": credential_stamp(user)} if user else None
    )
    if user:
        transaction.on_commit(lambda: deliver(challenge, identifier, code), robust=True)
    return challenge.pk


def challenge_user(challenge: Challenge) -> User | None:
    if challenge.user_id is None:
        return None
    user = User.objects.select_for_update().filter(pk=challenge.user_id, is_active=True).first()
    if (
        user is None
        or member_for_user(user) is None
        or challenge.metadata.get("stamp") != credential_stamp(user)
    ):
        return None
    return user


def attempt_challenge(challenge_id: UUID, purpose: str, code: str) -> User | None:
    challenge = (
        Challenge.objects.select_for_update()
        .filter(pk=challenge_id, purpose=purpose, is_void=False, expires_at__gt=timezone.now())
        .first()
    )
    if challenge is None:
        return None
    challenge.attempts += 1
    user = challenge_user(challenge)
    valid = False
    if purpose == "totp_login":
        if user and user.totp_secret and verify_totp(user, user.totp_secret, code):
            user.save(update_fields=["totp_counter"])
            valid = True
    elif purpose == "totp_enroll":
        secret = challenge.metadata.get("secret")
        if (
            user
            and not user.totp_secret
            and isinstance(secret, str)
            and verify_totp(user, secret, code)
        ):
            set_actor(user)
            user.totp_secret = secret
            user.save(update_fields=["totp_secret", "totp_counter"])
            record("totp_enabled", "accounts.user", user.pk)
            valid = True
    else:
        valid = check_password(code, challenge.digest) and user is not None
    challenge.is_void = valid or challenge.attempts >= MAX_CHALLENGE_ATTEMPTS
    challenge.save()
    return user if valid else None


def code_login(
    challenge_id: UUID, purpose: str, code: str, label: str
) -> TokenPair | dict[str, str]:
    limit_attempt("verify_code")
    with transaction.atomic():
        user = attempt_challenge(challenge_id, purpose, code)
        if user:
            if purpose in {"totp_login", "totp_enroll"}:
                return new_session(user, label, verified_totp=True)
            return logged_in_or_factor(user, label)
    raise AuthenticationFailed(_(AUTH_FAILURE))


def reset_password(challenge_id: UUID, code: str, password: str) -> None:
    limit_attempt("verify_code")
    validate_password(password)
    with transaction.atomic():
        user = attempt_challenge(challenge_id, "reset", code)
        if user:
            validate_password(password, user)
            user.set_password(password)
            user.save(update_fields=["password"])
            set_actor(user)
            record("password_reset", "accounts.user", user.pk)
    if user is None:
        raise AuthenticationFailed(_(AUTH_FAILURE))


def parse_uuid(value: object) -> UUID:
    if not isinstance(value, str):
        raise AuthenticationFailed(_(AUTH_FAILURE))
    try:
        return UUID(value)
    except ValueError as exc:
        raise AuthenticationFailed(_(AUTH_FAILURE)) from exc


@transaction.atomic
def rotate(refresh: str) -> TokenPair:
    try:
        token = RefreshToken(refresh)  # type: ignore[arg-type]
    except TokenError as exc:
        raise AuthenticationFailed(_(AUTH_FAILURE)) from exc
    key = tenant_id()
    user_id = parse_uuid(token.get("user_id"))
    session_id = parse_uuid(token.get("sid"))
    if key is None or token.get("tenant") != str(key):
        raise AuthenticationFailed(_(AUTH_FAILURE))
    session = active_sessions(user_id).select_for_update().filter(pk=session_id).first()
    if session is None or session.refresh_jti != token.get("jti"):
        raise AuthenticationFailed(_(AUTH_FAILURE))
    user = session.user
    totp_at = token.get("totp_at", 0)
    demo = token.get("demo") is True
    if (
        not user.is_active
        or member_for_user(user) is None
        or token.get("credential") != credential_stamp(user)
        or (demo and not eligible(user))
        or (
            not demo
            and requires_totp(user)
            and (not user.totp_secret or type(totp_at) is not int or totp_at <= 0)
        )
    ):
        raise AuthenticationFailed(_(AUTH_FAILURE))
    set_actor(user)
    return token_pair(user, session, totp_at=totp_at if type(totp_at) is int else 0, demo=demo)


@transaction.atomic
def revoke_session(user: User, session_id: UUID) -> None:
    session = active_sessions(user.pk).select_for_update().get(pk=session_id)
    session.is_void = True
    session.save()
    record("session_revoked", "accounts.devicesession", session.pk)


def begin_totp(user: User, password: str) -> tuple[UUID, str]:
    limit_attempt("totp_setup", str(user.pk))
    if user.totp_secret or not user.check_password(password):
        raise AuthenticationFailed(_(AUTH_FAILURE))
    return prepare_totp(user, purpose="totp_setup")


def prepare_totp(user: User, *, purpose: str) -> tuple[UUID, str]:
    secret = pyotp.random_base32()
    challenge = make_challenge(
        user, purpose, metadata={"secret": encrypt(secret), "stamp": credential_stamp(user)}
    )
    identifier = user.email or user.phone or str(user.pk)
    uri = pyotp.TOTP(secret).provisioning_uri(name=identifier, issuer_name="Sansar ERP")
    return challenge.pk, uri


def confirm_totp(user: User, challenge_id: UUID, code: str) -> None:
    limit_attempt("totp_setup", str(user.pk))
    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=user.pk)
        challenge = (
            Challenge.objects.select_for_update()
            .filter(
                pk=challenge_id,
                purpose="totp_setup",
                user=user,
                is_void=False,
                expires_at__gt=timezone.now(),
            )
            .first()
        )
        if (
            challenge is not None
            and not locked_user.totp_secret
            and challenge.metadata.get("stamp") == credential_stamp(locked_user)
        ):
            secret = challenge.metadata["secret"]
            if verify_totp(locked_user, secret, code):
                locked_user.totp_secret = secret
                locked_user.save(update_fields=["totp_secret", "totp_counter"])
                challenge.is_void = True
                challenge.save()
                record("totp_enabled", "accounts.user", user.pk)
                return
            challenge.attempts += 1
            challenge.is_void = challenge.attempts >= MAX_CHALLENGE_ATTEMPTS
            challenge.save()
    raise AuthenticationFailed(_(AUTH_FAILURE))


def disable_totp(user: User, password: str, code: str) -> None:
    if requires_totp(user):
        raise ValidationError(_("Your role requires two-factor authentication."))
    limit_attempt("totp_setup", str(user.pk))
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        if (
            locked.totp_secret
            and check_password(password, locked.password)
            and verify_totp(locked, locked.totp_secret, code)
        ):
            locked.totp_secret = ""
            locked.totp_counter = -1
            locked.save(update_fields=["totp_secret", "totp_counter"])
            record("totp_disabled", "accounts.user", user.pk)
            return
    raise AuthenticationFailed(_(AUTH_FAILURE))


@transaction.atomic
def create_member(
    *, email: str | None, phone: str | None, password: str, display_name: str
) -> Membership:
    candidate = User(email=email, phone=phone)
    validate_password(password, candidate)
    try:
        with transaction.atomic():
            user = User.objects.create_user(email=email, phone=phone, password=password)
            return Membership.objects.create(user=user, display_name=display_name)
    except IntegrityError as exc:
        raise ValidationError(_("That account identifier is unavailable.")) from exc


@transaction.atomic
def update_member(member_id: UUID, display_name: str) -> Membership:
    member = Membership.objects.select_for_update().get(pk=member_id, is_void=False)
    member.display_name = display_name
    member.save()
    return member


@transaction.atomic
def void_member(member_id: UUID) -> None:
    from kernel.rbac.models import UserRole

    member = Membership.objects.select_for_update().get(pk=member_id, is_void=False)
    if UserRole.objects.filter(
        membership=member, role__code="owner", is_void=False, role__is_void=False
    ).exists():
        raise ValidationError(_("Owner memberships require the tenant recovery procedure."))
    member.is_void = True
    member.save()
