from typing import Protocol

from django.conf import settings
from django.contrib.auth.hashers import make_password

from packs.school.identity.models import FakeMailbox, Mailbox


class ProviderUnavailable(Exception):
    """Provider configuration or availability error."""


class MailboxProvisioner(Protocol):
    def provision(self, mailbox: Mailbox, password: str) -> None: ...
    def suspend(self, mailbox: Mailbox) -> None: ...


class FakeProvisioner:
    def provision(self, mailbox: Mailbox, password: str) -> None:
        FakeMailbox.objects.get_or_create(
            mailbox=mailbox, defaults={"initial_password_hash": make_password(password)}
        )

    def suspend(self, mailbox: Mailbox) -> None:
        account = FakeMailbox.objects.select_for_update().filter(mailbox=mailbox).first()
        if account and not account.suspended:
            account.suspended = True
            account.initial_password_hash = make_password(None)
            account.save()


class GoogleWorkspaceProvisioner:
    def provision(self, mailbox: Mailbox, password: str) -> None:
        # TODO: Verified Workspace domain, delegated service account and authorized admin.
        raise ProviderUnavailable("google_workspace_unconfigured")

    def suspend(self, mailbox: Mailbox) -> None:
        raise ProviderUnavailable("google_workspace_unconfigured")


def provisioner() -> MailboxProvisioner:
    if settings.DEBUG and settings.SCHOOL_MAILBOX_FAKE_ENABLED:
        return FakeProvisioner()
    return GoogleWorkspaceProvisioner()
