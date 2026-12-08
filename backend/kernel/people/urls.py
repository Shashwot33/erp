from django.urls import path

from kernel.people import views

urlpatterns = [
    path("people/", views.PersonList.as_view(), name="people"),
    path("people/duplicates/", views.PersonDuplicates.as_view(), name="person-duplicates"),
    path("people/<uuid:person_id>/", views.PersonDetail.as_view(), name="person-detail"),
    path(
        "people/<uuid:person_id>/contacts/", views.PersonContacts.as_view(), name="person-contacts"
    ),
    path("people/districts/", views.DistrictList.as_view(), name="districts"),
]
