from django.urls import path

from packs.school.pilot.views import ImportTemplate, Onboard, PilotImport

urlpatterns = [
    path("onboard/", Onboard.as_view(), name="pilot-onboard"),
    path("imports/", PilotImport.as_view(), name="pilot-import"),
    path("imports/<slug:kind>/template/", ImportTemplate.as_view(), name="pilot-import-template"),
]
