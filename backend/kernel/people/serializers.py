from rest_framework import serializers

from kernel.accounts.serializers import InputSerializer
from kernel.people.models import District, Person, PersonContact


class PersonOutput(serializers.ModelSerializer[Person]):
    class Meta:
        model = Person
        fields = (
            "id",
            "code",
            "first_name",
            "middle_name",
            "last_name",
            "first_name_ne",
            "middle_name_ne",
            "last_name_ne",
            "dob",
            "gender",
            "photo_id",
            "national_id",
            "blood_group",
            "version",
        )


class PersonInput(InputSerializer):
    first_name = serializers.CharField(max_length=100)
    middle_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=100)
    first_name_ne = serializers.CharField(max_length=100, required=False, allow_blank=True)
    middle_name_ne = serializers.CharField(max_length=100, required=False, allow_blank=True)
    last_name_ne = serializers.CharField(max_length=100, required=False, allow_blank=True)
    dob = serializers.DateField(required=False, allow_null=True)
    gender = serializers.ChoiceField(choices=Person.Gender.choices, required=False)
    photo_id = serializers.UUIDField(required=False, allow_null=True)
    national_id = serializers.CharField(max_length=70, required=False, allow_blank=True)
    blood_group = serializers.ChoiceField(
        choices=["", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"], required=False
    )


class DuplicateInput(InputSerializer):
    first_name = serializers.CharField(max_length=100)
    last_name = serializers.CharField(max_length=100)
    dob = serializers.DateField()
    phone = serializers.CharField(max_length=20)
    exclude = serializers.UUIDField(required=False)


class ContactInput(InputSerializer):
    phone = serializers.CharField(max_length=20, default="", allow_blank=True)
    email = serializers.EmailField(default="", allow_blank=True)
    whatsapp = serializers.BooleanField(default=False)


class ContactOutput(serializers.ModelSerializer[PersonContact]):
    class Meta:
        model = PersonContact
        fields = ("id", "phone", "email", "whatsapp")


class DistrictOutput(serializers.ModelSerializer[District]):
    province = serializers.CharField(source="province.name", read_only=True)

    class Meta:
        model = District
        fields = ("id", "name", "province_id", "province")
