import smtplib
import re

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .models import Missing, Notification, PoliceStation


def station_for_location(location):
    normalized_location = " ".join(location.casefold().split())
    matches = []
    for station in PoliceStation.objects.filter(is_active=True):
        terms = [
            " ".join(term.strip().casefold().split())
            for term in station.coverage_areas.replace("\n", ",").split(",")
            if term.strip()
        ]
        matched_terms = [
            term
            for term in terms
            if re.search(
                r"(?<!\w){}(?!\w)".format(re.escape(term)),
                normalized_location,
            )
        ]
        if matched_terms:
            matches.append((max(map(len, matched_terms)), station))

    if not matches:
        return None

    longest_match = max(length for length, _station in matches)
    best_stations = [
        station for length, station in matches if length == longest_match
    ]
    return best_stations[0] if len(best_stations) == 1 else None


def _review_link(report_id, base_url):
    path = reverse("PossibleMatchReview", args=[report_id])
    return "{}{}".format((base_url or settings.BALRAKSHA_SITE_URL).rstrip("/"), path)


def _get_or_create_notification(report, recipient_type, recipient_email, **defaults):
    return Notification.objects.get_or_create(
        report=report,
        recipient_type=recipient_type,
        recipient_email=recipient_email or "",
        defaults={
            "child": report.possible_match,
            **defaults,
        },
    )


def create_possible_match_notifications(report_id, base_url=""):
    with transaction.atomic():
        report = Missing.objects.select_related(
            "possible_match", "police_station"
        ).get(pk=report_id)
        if report.match_result != Missing.MATCH_POSSIBLE or not report.possible_match_id:
            return

        station = report.police_station or station_for_location(report.location)
        if report.police_station_id != getattr(station, "pk", None):
            report.police_station = station
            report.save(update_fields=["police_station"])

        created_notifications = []
        if station:
            notification, created = _get_or_create_notification(
                report,
                Notification.TYPE_POLICE,
                station.official_email,
                police_station=station,
            )
            if created:
                created_notifications.append(notification.pk)
        else:
            admin_email = getattr(
                settings, "BALRAKSHA_ADMIN_NOTIFICATION_EMAIL", ""
            )
            status = (
                Notification.STATUS_PENDING
                if admin_email
                else Notification.STATUS_PENDING_ASSIGNMENT
            )
            admin_notification, created = _get_or_create_notification(
                report,
                Notification.TYPE_ADMIN,
                admin_email,
                status=status,
            )
            if created and admin_email:
                created_notifications.append(admin_notification.pk)

        reporter_notification, created = _get_or_create_notification(
            report,
            Notification.TYPE_REPORTER,
            report.reporter_email,
            status=(
                Notification.STATUS_PENDING
                if report.reporter_email
                else Notification.STATUS_FAILED
            ),
            error_message=(
                "" if report.reporter_email else "No reporter email was provided."
            ),
        )
        if created and report.reporter_email:
            created_notifications.append(reporter_notification.pk)

    for notification_id in created_notifications:
        deliver_notification(notification_id, base_url)


def _email_content(notification, base_url):
    report = notification.report
    child = report.possible_match
    review_link = _review_link(report.pk, base_url)
    sighting_time = report.sighting_datetime
    if sighting_time:
        sighting_time = timezone.localtime(sighting_time).strftime("%Y-%m-%d %H:%M %Z")
    else:
        sighting_time = report.upload_date

    if notification.recipient_type == Notification.TYPE_POLICE:
        subject = "Possible Missing Child Match Detected – BalRaksha"
        body = (
            "A public sighting report has a possible face match.\n\n"
            "Report reference: #{report_id}\n"
            "Registered child: {child_name}\n"
            "Age: {age}\n"
            "Sighting location: {location}\n"
            "Sighting date and time: {sighting_time}\n"
            "Reporter: {reporter_name}\n"
            "Reporter contact: {reporter_contact}\n"
            "Face matching result: {match_result}\n"
            "Similarity score: {score}\n"
            "Secure official review: {review_link}\n\n"
            "This is an AI-generated possible match. Identity has not been "
            "confirmed. Police verification is required."
        ).format(
            report_id=report.pk,
            child_name=child.child_name,
            age=child.age,
            location=report.location,
            sighting_time=sighting_time,
            reporter_name=report.person_name,
            reporter_contact=report.contact_no,
            match_result=report.get_match_result_display(),
            score=report.match_score if report.match_score is not None else "N/A",
            review_link=review_link,
        )
        return subject, body

    if notification.recipient_type == Notification.TYPE_REPORTER:
        station = report.police_station
        if station:
            station_information = (
                "The relevant police station is {name}; its official contact "
                "number is {contact}.".format(
                    name=station.name,
                    contact=station.official_contact_number,
                )
            )
        else:
            station_information = (
                "A station has not yet been mapped to this location. "
                "Authorized officials will assign the report for review."
            )
        return (
            "We received your BalRaksha report",
            (
                "Thank you for submitting your report.\n\n"
                "Report reference: #{report_id}\n"
                "A possible match has been detected and is awaiting official "
                "verification. {station_information}\n\n"
                "Please cooperate with authorized officials. Do not approach "
                "the child based on this automated suggestion and do not "
                "publicly disclose the child's identity or the report details."
            ).format(
                report_id=report.pk,
                station_information=station_information,
            ),
        )

    if notification.recipient_type == Notification.TYPE_GUARDIAN:
        return (
            "BalRaksha: an official is reviewing a possible sighting",
            (
                "An authorized official has reviewed a possible sighting "
                "associated with {child_name} and marked it verified for "
                "further follow-up. This notice does not by itself confirm "
                "recovery. Please coordinate with the assigned official.\n\n"
                "Report reference: #{report_id}\n"
                "Official review: {review_link}"
            ).format(
                child_name=child.child_name,
                report_id=report.pk,
                review_link=review_link,
            ),
        )

    return (
        "BalRaksha: possible match requires station assignment",
        (
            "A possible match report has no unambiguous station coverage.\n"
            "Report reference: #{report_id}\n"
            "Sighting location: {location}\n"
            "Assign a station and review the report: {review_link}"
        ).format(
            report_id=report.pk,
            location=report.location,
            review_link=review_link,
        ),
    )


def deliver_notification(notification_id, base_url=""):
    notification = Notification.objects.select_related(
        "report__possible_match", "report__police_station"
    ).get(pk=notification_id)
    if notification.status != Notification.STATUS_PENDING:
        return False
    if not notification.recipient_email:
        notification.status = Notification.STATUS_FAILED
        notification.error_message = "No recipient email address is configured."
        notification.save(update_fields=["status", "error_message", "updated_at"])
        return False

    subject, body = _email_content(notification, base_url)
    try:
        sent_count = send_mail(
            subject,
            body,
            settings.DEFAULT_FROM_EMAIL,
            [notification.recipient_email],
            fail_silently=False,
        )
    except (OSError, smtplib.SMTPException, TimeoutError) as exc:
        notification.status = Notification.STATUS_FAILED
        notification.error_message = "Email delivery failed ({0}).".format(
            type(exc).__name__
        )
        notification.save(update_fields=["status", "error_message", "updated_at"])
        return False

    if sent_count != 1:
        notification.status = Notification.STATUS_FAILED
        notification.error_message = "The email backend did not confirm delivery."
        notification.save(update_fields=["status", "error_message", "updated_at"])
        return False

    notification.status = Notification.STATUS_SENT
    notification.error_message = ""
    notification.sent_at = timezone.now()
    notification.save(
        update_fields=["status", "error_message", "sent_at", "updated_at"]
    )
    return True


def retry_failed_notification(notification):
    if notification.status != Notification.STATUS_FAILED:
        return False
    notification.status = Notification.STATUS_PENDING
    notification.error_message = ""
    notification.save(update_fields=["status", "error_message", "updated_at"])
    return deliver_notification(notification.pk)


def assign_police_station(report, station, base_url=""):
    report.police_station = station
    report.save(update_fields=["police_station"])
    Notification.objects.filter(
        report=report,
        recipient_type=Notification.TYPE_ADMIN,
        status=Notification.STATUS_PENDING_ASSIGNMENT,
    ).update(status=Notification.STATUS_RESOLVED, updated_at=timezone.now())
    notification, created = _get_or_create_notification(
        report,
        Notification.TYPE_POLICE,
        station.official_email,
        police_station=station,
    )
    if created:
        deliver_notification(notification.pk, base_url)
    return notification


def notify_guardian(report, base_url=""):
    if (
        report.match_result != Missing.MATCH_POSSIBLE
        or report.verification_status != Missing.VERIFICATION_VERIFIED
        or not report.possible_match
    ):
        raise ValueError("The report must be verified before notifying its guardian.")

    child = report.possible_match
    if not child.guardian_email:
        raise ValueError("No guardian email is recorded for this child.")

    notification, created = _get_or_create_notification(
        report,
        Notification.TYPE_GUARDIAN,
        child.guardian_email,
        child=child,
    )
    if created:
        deliver_notification(notification.pk, base_url)
    return notification, created
