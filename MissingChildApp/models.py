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
    guardian_email = models.EmailField(blank=True)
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


class PoliceStation(models.Model):
    name = models.CharField(max_length=150)
    district = models.CharField(max_length=100)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    address = models.TextField()
    official_email = models.EmailField()
    official_contact_number = models.CharField(max_length=30)
    coverage_areas = models.TextField(
        help_text="Comma- or newline-separated location terms used for report routing."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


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
    VERIFICATION_PENDING = "pending"
    VERIFICATION_VERIFIED = "verified"
    VERIFICATION_REJECTED = "rejected"
    VERIFICATION_CHOICES = [
        (VERIFICATION_PENDING, "Pending Verification"),
        (VERIFICATION_VERIFIED, "Verified"),
        (VERIFICATION_REJECTED, "Rejected"),
    ]

    person_name = models.CharField(max_length=60)
    child_name = models.CharField(max_length=60)
    contact_no = models.CharField(max_length=20)
    reporter_email = models.EmailField(blank=True)
    location = models.CharField(max_length=120)
    image = models.ImageField(upload_to='images/')  # Save uploaded images to media/images/
    upload_date = models.CharField(max_length=30)   # Consider using models.DateField() for date handling
    sighting_datetime = models.DateTimeField(null=True, blank=True)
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
    police_station = models.ForeignKey(
        PoliceStation,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sighting_reports",
    )
    verification_status = models.CharField(
        max_length=12,
        choices=VERIFICATION_CHOICES,
        default=VERIFICATION_PENDING,
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verified_sighting_reports",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.child_name} reported by {self.person_name}"


class Notification(models.Model):
    TYPE_POLICE = "police_station"
    TYPE_REPORTER = "reporter"
    TYPE_GUARDIAN = "guardian"
    TYPE_ADMIN = "admin"
    RECIPIENT_TYPE_CHOICES = [
        (TYPE_POLICE, "Police station"),
        (TYPE_REPORTER, "Reporting person"),
        (TYPE_GUARDIAN, "Parent or guardian"),
        (TYPE_ADMIN, "Administrator"),
    ]

    STATUS_PENDING = "pending"
    STATUS_SENT = "sent"
    STATUS_FAILED = "failed"
    STATUS_PENDING_ASSIGNMENT = "pending_assignment"
    STATUS_RESOLVED = "resolved"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_SENT, "Notification Sent"),
        (STATUS_FAILED, "Notification Failed"),
        (STATUS_PENDING_ASSIGNMENT, "Pending Station Assignment"),
        (STATUS_RESOLVED, "Resolved"),
    ]

    report = models.ForeignKey(
        Missing, on_delete=models.CASCADE, related_name="notifications"
    )
    child = models.ForeignKey(
        MissingChild,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="notifications",
    )
    police_station = models.ForeignKey(
        PoliceStation,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="notifications",
    )
    recipient_type = models.CharField(max_length=20, choices=RECIPIENT_TYPE_CHOICES)
    recipient_email = models.EmailField(blank=True)
    status = models.CharField(
        max_length=24, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    error_message = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["report", "recipient_type", "recipient_email"],
                name="unique_report_notification_recipient",
            )
        ]

    def __str__(self):
        return f"{self.get_recipient_type_display()} notification for report {self.report_id}"