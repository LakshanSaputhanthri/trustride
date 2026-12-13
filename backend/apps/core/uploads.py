"""Upload paths.

public/  — safe to serve directly (vehicle photos shown on company websites).
private/ — documents (insurance, licences, invoices, agreements). Never served by URL;
           only through permission-checked download endpoints. In production put
           private/ in a non-public bucket.
"""

import os
import uuid

from django.utils.deconstruct import deconstructible


@deconstructible
class UploadTo:
    def __init__(self, visibility: str, folder: str):
        assert visibility in ("public", "private")
        self.visibility = visibility
        self.folder = folder

    def __call__(self, instance, filename):
        ext = os.path.splitext(filename)[1].lower()[:10]
        return f"{self.visibility}/{instance.company_id}/{self.folder}/{uuid.uuid4().hex}{ext}"

    def __eq__(self, other):
        return isinstance(other, UploadTo) and (self.visibility, self.folder) == (
            other.visibility,
            other.folder,
        )


def private_upload(folder: str) -> UploadTo:
    return UploadTo("private", folder)


def public_upload(folder: str) -> UploadTo:
    return UploadTo("public", folder)
