from django.urls import path

from kernel.files.views import DownloadLink, Upload

urlpatterns = [
    path("files/", Upload.as_view(), name="file-upload"),
    path("files/<uuid:file_id>/download/", DownloadLink.as_view(), name="file-download"),
]
