import re
import warnings
from datetime import date
from django import forms
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

from .models import Missing, MissingChild, PoliceStation


MAX_IMAGE_SIZE = 5 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
CONTACT_PATTERN = re.compile(r"^[0-9+().\-\s]{7,30}$")


def validate_uploaded_image(uploaded_file):
    if uploaded_file.size > MAX_IMAGE_SIZE:
        raise ValidationError("Choose an image smaller than 5 MB.")

    try:
        uploaded_file.seek(0)
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(uploaded_file) as image:
                if image.format not in ALLOWED_IMAGE_FORMATS:
                    raise ValidationError("Use a JPEG, PNG, or WebP image.")
                if image.width * image.height > 20_000_000:
                    raise ValidationError("The image dimensions are too large.")
                image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValidationError("The uploaded file is not a valid image.")
    finally:
        uploaded_file.seek(0)


def validate_contact(value):
    if not CONTACT_PATTERN.fullmatch(value):
        raise ValidationError("Enter a valid contact number.")


class MissingChildForm(forms.ModelForm):
    photo = forms.ImageField(validators=[validate_uploaded_image], required=False)

    class Meta:
        model = MissingChild
        fields = [
            "child_name",
            "age",
            "gender",
            "last_seen_location",
            "missing_since",
            "guardian_name",
            "guardian_contact",
            "guardian_email",
            "photo",
            "identifying_details",
        ]
        widgets = {
            "missing_since": forms.DateInput(attrs={"type": "date"}),
            "identifying_details": forms.Textarea(attrs={"rows": 4}),
        }

    def clean_guardian_contact(self):
        contact = self.cleaned_data["guardian_contact"].strip()
        validate_contact(contact)
        return contact

    def clean_missing_since(self):
        missing_since = self.cleaned_data["missing_since"]
        if missing_since > date.today():
            raise ValidationError("The missing date cannot be in the future.")
        return missing_since

    def clean(self):
        cleaned_data = super().clean()
        if not self.instance.pk and not cleaned_data.get("photo"):
            self.add_error("photo", "A child photograph is required.")
        name = cleaned_data.get("child_name")
        contact = cleaned_data.get("guardian_contact")
        missing_since = cleaned_data.get("missing_since")
        age = cleaned_data.get("age")
        if name and contact and missing_since and age is not None:
            duplicates = MissingChild.objects.filter(
                child_name__iexact=name.strip(),
                guardian_contact=contact,
                missing_since=missing_since,
                age=age,
            )
            if self.instance.pk:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise ValidationError(
                    "A record with these child, guardian, age, and date details already exists."
                )
        return cleaned_data


class MissingChildStatusForm(forms.ModelForm):
    class Meta:
        model = MissingChild
        fields = ["status"]


class PublicReportForm(forms.ModelForm):
    reporter_email = forms.EmailField(required=True)
    image = forms.ImageField(validators=[validate_uploaded_image])

    class Meta:
        model = Missing
        fields = [
            "person_name",
            "child_name",
            "contact_no",
            "reporter_email",
            "location",
            "sighting_datetime",
            "image",
        ]
        widgets = {
            "sighting_datetime": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }

    def clean_contact_no(self):
        contact = self.cleaned_data["contact_no"].strip()
        validate_contact(contact)
        return contact


class PoliceStationForm(forms.ModelForm):
    class Meta:
        model = PoliceStation
        fields = [
            "name",
            "district",
            "city",
            "state",
            "address",
            "official_email",
            "official_contact_number",
            "coverage_areas",
            "is_active",
        ]
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
            "coverage_areas": forms.Textarea(attrs={"rows": 4}),
        }


class ReportVerificationForm(forms.ModelForm):
    class Meta:
        model = Missing
        fields = ["verification_status", "verification_notes"]
        widgets = {
            "verification_notes": forms.Textarea(attrs={"rows": 3}),
        }


class StationAssignmentForm(forms.Form):
    police_station = forms.ModelChoiceField(
        queryset=PoliceStation.objects.none(), required=True
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["police_station"].queryset = PoliceStation.objects.filter(
            is_active=True
        )