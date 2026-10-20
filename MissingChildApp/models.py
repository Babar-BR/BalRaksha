from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class MissingChild(models.Model):
    STATUS_MISSING = "missing"
    STATUS_FOUND = "found"
    STATUS_CLOSED = "closed"
    STATUS_CHOICES = [
        (STATUS_MISSING, "Missing"),
        (STATUS_FOUND, "Found"),
        (STATUS_CLOSED, "Closed"),
    ]

    GENDER_CHOICES = [
        ("female", "Female"),
        ("male", "Male"),
        ("other", "Another identity"),
        ("unspecified", "Not specified"),
    ]

    child_name = models.CharField(max_length=100)
    age = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(17)]
    )
    gender = models.CharField(max_length=12, choices=GENDER_CHOICES, default="unspecified")
    last_seen_location = models.CharField(max_length=240)
    missing_since = models.DateField()
    guardian_name = models.CharField(max_length=100)
    guardian_contact = models.CharField(max_length=30)
    photo = models.ImageField(upload_to="missing_children/%Y/%m/")
    identifying_details = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_MISSING)
    registered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="registered_missing_children",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.child_name} ({self.get_status_display()})"

class Missing(models.Model):
    MATCH_POSSIBLE = "possible_match"
    MATCH_NONE = "no_reliable_match"
    MATCH_NO_FACE = "no_face"
    MATCH_UNAVAILABLE = "unavailable"
    MATCH_RESULT_CHOICES = [
        (MATCH_POSSIBLE, "Possible match found"),
        (MATCH_NONE, "No reliable match found"),
        (MATCH_NO_FACE, "No face detected"),
        (MATCH_UNAVAILABLE, "Matching unavailable"),
    ]

    person_name = models.CharField(max_length=60)
    child_name = models.CharField(max_length=60)
    contact_no = models.CharField(max_length=20)
    location = models.CharField(max_length=120)
    image = models.ImageField(upload_to='images/')  # Save uploaded images to media/images/
    upload_date = models.CharField(max_length=30)   # Consider using models.DateField() for date handling
    status = models.CharField(max_length=100)
    match_result = models.CharField(
        max_length=24,
        choices=MATCH_RESULT_CHOICES,
        default=MATCH_UNAVAILABLE,
    )
    possible_match = models.ForeignKey(
        MissingChild,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="public_reports",
    )
    match_score = models.FloatField(
        null=True,
        blank=True,
        validators=[MinValueValidator(-1), MaxValueValidator(1)],
    )

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.child_name} reported by {self.person_name}"