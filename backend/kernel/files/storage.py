from typing import Protocol

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile

from kernel.files.models import FileAsset


class VirusScanner(Protocol):
    def scan(self, file: UploadedFile) -> FileAsset.ScanStatus: ...


class PendingScanner:
    def scan(self, file: UploadedFile) -> FileAsset.ScanStatus:
        return FileAsset.ScanStatus.PENDING


class FakeScanner:
    def scan(self, file: UploadedFile) -> FileAsset.ScanStatus:
        return FileAsset.ScanStatus.CLEAN


def scanner() -> VirusScanner:
    return FakeScanner() if settings.FILE_FAKE_SCANNER_ENABLED else PendingScanner()
