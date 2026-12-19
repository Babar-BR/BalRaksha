from datetime import date
from io import BytesIO
import os
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.conf import settings
from django.core import mail
from django.contrib.staticfiles import finders
from django.contrib.staticfiles.finders import get_finders
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .face_matching import (
	DETECTOR_MODEL,
	RECOGNIZER_MODEL,
	choose_candidate,
	find_possible_match,
)
from .models import Missing, MissingChild, Notification, PoliceStation
from .notifications import create_possible_match_notifications, station_for_location


def image_upload(name="child.png", color=(20, 100, 180)):
	image_bytes = BytesIO()
	Image.new("RGB", (64, 64), color).save(image_bytes, format="PNG")
	return SimpleUploadedFile(name, image_bytes.getvalue(), content_type="image/png")


class MissingChildWorkflowTests(TestCase):
	def setUp(self):
		self.media_directory = tempfile.TemporaryDirectory()
		self.media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
		self.media_settings.enable()
		self.addCleanup(self.media_settings.disable)
		self.addCleanup(self.media_directory.cleanup)
		self.official = get_user_model().objects.create_user(
			username="official", password="a-long-test-password", is_staff=True
		)
		self.registration_data = {
			"child_name": "Asha Example",
			"age": "9",
			"gender": "female",
			"last_seen_location": "Central bus station",
			"missing_since": date.today().isoformat(),
			"guardian_name": "Ravi Example",
			"guardian_contact": "+91 98765 43210",
			"identifying_details": "Blue backpack",
		}

	def test_official_can_register_child_and_duplicate_is_rejected(self):
		self.client.force_login(self.official)
		response = self.client.post(
			reverse("MissingChildRegister"),
			{**self.registration_data, "photo": image_upload()},
		)
		self.assertEqual(response.status_code, 302)
		child = MissingChild.objects.get(child_name="Asha Example")
		self.assertEqual(child.registered_by, self.official)
		self.assertTrue(child.photo.storage.exists(child.photo.name))

		response = self.client.post(
			reverse("MissingChildRegister"),
			{**self.registration_data, "photo": image_upload("duplicate.png")},
		)
		self.assertEqual(response.status_code, 400)
		self.assertEqual(MissingChild.objects.count(), 1)

	def test_registration_requires_staff_login(self):
		response = self.client.get(reverse("MissingChildRegister"))
		self.assertRedirects(
			response,
			f"{reverse('Login')}?next={reverse('MissingChildRegister')}",
			fetch_redirect_response=False,
		)

	def test_invalid_image_is_rejected(self):
		self.client.force_login(self.official)
		bad_image = SimpleUploadedFile("not-image.png", b"not an image", content_type="image/png")
		response = self.client.post(
			reverse("MissingChildRegister"),
			{**self.registration_data, "photo": bad_image},
		)
		self.assertEqual(response.status_code, 400)
		self.assertEqual(MissingChild.objects.count(), 0)

	def test_registration_rejects_future_date_and_invalid_age(self):
		self.client.force_login(self.official)
		response = self.client.post(
			reverse("MissingChildRegister"),
			{
				**self.registration_data,
				"age": "18",
				"missing_since": "2999-01-01",
				"photo": image_upload(),
			},
		)
		self.assertEqual(response.status_code, 400)
		self.assertEqual(MissingChild.objects.count(), 0)

	def test_official_can_edit_record_and_update_status(self):
		self.client.force_login(self.official)
		child = MissingChild.objects.create(
			**self.registration_data,
			photo=image_upload(),
			registered_by=self.official,
		)
		response = self.client.post(
			reverse("MissingChildEdit", args=[child.pk]),
			{**self.registration_data, "child_name": "Asha Updated"},
		)
		self.assertEqual(response.status_code, 302)
		child.refresh_from_db()
		self.assertEqual(child.child_name, "Asha Updated")

		response = self.client.post(
			reverse("MissingChildStatus", args=[child.pk]), {"status": MissingChild.STATUS_FOUND}
		)
		self.assertEqual(response.status_code, 302)
		child.refresh_from_db()
		self.assertEqual(child.status, MissingChild.STATUS_FOUND)

	@patch("MissingChildApp.views.find_possible_match")
	def test_public_report_is_saved_separately_with_no_match_result(self, matching):
		from MissingChildApp.face_matching import FaceMatchDecision

		matching.return_value = FaceMatchDecision(Missing.MATCH_NONE)
		response = self.client.post(
			reverse("UploadAction"),
			{
				"person_name": "Public Reporter",
				"reporter_email": "reporter@example.com",
				"child_name": "Child Seen",
				"contact_no": "+1 555 123 4567",
				"location": "Market street",
				"image": image_upload("report.png", (180, 40, 60)),
			},
		)
		self.assertEqual(response.status_code, 302)
		report = Missing.objects.get(child_name="Child Seen")
		self.assertEqual(report.match_result, Missing.MATCH_NONE)
		self.assertIsNone(report.possible_match)
		self.assertEqual(MissingChild.objects.count(), 0)
		self.assertTrue(report.image.storage.exists(report.image.name))

	def test_private_photo_is_not_public(self):
		child = MissingChild.objects.create(
			**self.registration_data,
			photo=image_upload(),
			registered_by=self.official,
		)
		response = self.client.get(reverse("PrivatePhoto", args=["child", child.pk]))
		self.assertEqual(response.status_code, 302)
		self.assertIn(reverse("Login"), response["Location"])

	def test_official_reports_page_reads_matching_score(self):
		self.client.force_login(self.official)
		Missing.objects.create(
			person_name="Reporter",
			child_name="Reported child",
			contact_no="+1 555 123 4567",
			location="Central station",
			image=image_upload("report-page.png"),
			upload_date="2026-10-20 10:00:00",
			status="Possible match found. An official will review the report.",
			match_result=Missing.MATCH_POSSIBLE,
			match_score=0.81,
		)

		response = self.client.get(reverse("ViewUpload"))

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, "Possible match found")

	@patch("MissingChildApp.views.find_possible_match")
	def test_possible_match_links_report_to_official_record(self, matching):
		from MissingChildApp.face_matching import FaceMatchDecision

		child = MissingChild.objects.create(
			**self.registration_data,
			photo=image_upload(),
			registered_by=self.official,
		)
		matching.return_value = FaceMatchDecision(
			Missing.MATCH_POSSIBLE, child=child, similarity=0.81
		)
		response = self.client.post(
			reverse("UploadAction"),
			{
				"person_name": "Public Reporter",
				"reporter_email": "reporter@example.com",
				"child_name": "Child Seen",
				"contact_no": "+1 555 123 4567",
				"location": "Market street",
				"image": image_upload("possible-report.png", (180, 40, 60)),
			},
		)
		self.assertEqual(response.status_code, 302)
		report = Missing.objects.get(child_name="Child Seen")
		self.assertEqual(report.match_result, Missing.MATCH_POSSIBLE)
		self.assertEqual(report.possible_match, child)
		self.assertEqual(report.match_score, 0.81)

		self.client.force_login(self.official)
		detail = self.client.get(reverse("MissingChildDetail", args=[child.pk]))
		self.assertEqual(detail.status_code, 200)
		self.assertContains(detail, "Child Seen")

	@patch("MissingChildApp.views.find_possible_match")
	def test_unavailable_matcher_does_not_discard_report(self, matching):
		from MissingChildApp.face_matching import FaceMatchingUnavailable

		matching.side_effect = FaceMatchingUnavailable
		response = self.client.post(
			reverse("UploadAction"),
			{
				"person_name": "Public Reporter",
				"reporter_email": "reporter@example.com",
				"child_name": "Child Seen",
				"contact_no": "+1 555 123 4567",
				"location": "Market street",
				"image": image_upload("unavailable-report.png", (180, 40, 60)),
			},
		)
		self.assertEqual(response.status_code, 302)
		report = Missing.objects.get(child_name="Child Seen")
		self.assertEqual(report.match_result, Missing.MATCH_UNAVAILABLE)
		self.assertIsNone(report.possible_match)


class NotificationWorkflowTests(TestCase):
	def setUp(self):
		self.media_directory = tempfile.TemporaryDirectory()
		self.media_settings = override_settings(MEDIA_ROOT=self.media_directory.name)
		self.media_settings.enable()
		self.addCleanup(self.media_settings.disable)
		self.addCleanup(self.media_directory.cleanup)
		self.email_settings = override_settings(
			EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
			DEFAULT_FROM_EMAIL="noreply@example.com",
			BALRAKSHA_SITE_URL="http://testserver",
			BALRAKSHA_ADMIN_NOTIFICATION_EMAIL="",
		)
		self.email_settings.enable()
		self.addCleanup(self.email_settings.disable)
		mail.outbox = []
		self.official = get_user_model().objects.create_user(
			username="notifier", password="a-long-test-password", is_staff=True
		)
		self.child = MissingChild.objects.create(
			child_name="Asha Example",
			age=9,
			gender="female",
			last_seen_location="Central station",
			missing_since=date.today(),
			guardian_name="Parent Confidential",
			guardian_contact="+91 99999 12345",
			guardian_email="guardian-private@example.com",
			photo=image_upload("notification-child.png"),
			registered_by=self.official,
		)
		self.station = PoliceStation.objects.create(
			name="Central Police Station",
			district="Central District",
			city="Example City",
			state="Example State",
			address="1 Example Road",
			official_email="central-police@example.com",
			official_contact_number="+91 11111 22222",
			coverage_areas="Market Street, Market",
		)

	def submit_report(self, result, location="Market Street"):
		from .face_matching import FaceMatchDecision

		decision = FaceMatchDecision(
			result,
			child=self.child if result == Missing.MATCH_POSSIBLE else None,
			similarity=0.82 if result == Missing.MATCH_POSSIBLE else None,
		)
		with patch("MissingChildApp.views.find_possible_match", return_value=decision):
			with self.captureOnCommitCallbacks(execute=True):
				response = self.client.post(
					reverse("UploadAction"),
					{
						"person_name": "Public Reporter",
						"reporter_email": "reporter@example.com",
						"child_name": "Child Seen",
						"contact_no": "+1 555 123 4567",
						"location": location,
						"image": image_upload("notification-report.png", (180, 40, 60)),
					},
				)
		return response, Missing.objects.latest("id")

	def test_possible_match_sends_police_and_reporter_emails(self):
		response, report = self.submit_report(Missing.MATCH_POSSIBLE)

		self.assertEqual(response.status_code, 302)
		self.assertEqual(report.police_station, self.station)
		self.assertEqual(
			set(mail.outbox[index].to[0] for index in range(len(mail.outbox))),
			{"central-police@example.com", "reporter@example.com"},
		)
		self.assertEqual(
			Notification.objects.filter(report=report, status=Notification.STATUS_SENT).count(),
			2,
		)
		self.assertIn("Identity has not been confirmed", mail.outbox[0].body)
		self.assertIn("Similarity score: 0.82", mail.outbox[0].body)

	def test_no_email_for_no_reliable_match(self):
		self.submit_report(Missing.MATCH_NONE)

		self.assertEqual(mail.outbox, [])
		self.assertEqual(Notification.objects.count(), 0)

	def test_no_email_for_no_face(self):
		self.submit_report(Missing.MATCH_NO_FACE)

		self.assertEqual(mail.outbox, [])
		self.assertEqual(Notification.objects.count(), 0)

	def test_no_email_when_matching_is_unavailable(self):
		self.submit_report(Missing.MATCH_UNAVAILABLE)

		self.assertEqual(mail.outbox, [])
		self.assertEqual(Notification.objects.count(), 0)

	def test_location_maps_using_most_specific_configured_coverage(self):
		more_specific = PoliceStation.objects.create(
			name="Market Street Police Station",
			district="Central District",
			city="Example City",
			state="Example State",
			address="2 Example Road",
			official_email="market-police@example.com",
			official_contact_number="+91 33333 44444",
			coverage_areas="Near Market Street",
		)

		self.assertEqual(station_for_location("Near Market Street"), more_specific)

	def test_no_station_match_creates_manual_assignment_alert(self):
		response, report = self.submit_report(
			Missing.MATCH_POSSIBLE, location="Unmapped village"
		)

		self.assertEqual(response.status_code, 302)
		self.assertIsNone(report.police_station)
		alert = Notification.objects.get(
			report=report, recipient_type=Notification.TYPE_ADMIN
		)
		self.assertEqual(alert.status, Notification.STATUS_PENDING_ASSIGNMENT)
		self.assertEqual(mail.outbox[0].to, ["reporter@example.com"])
		self.assertIn("has not yet been mapped", mail.outbox[0].body)
		self.client.force_login(self.official)
		self.client.post(
			reverse("PossibleMatchAssignStation", args=[report.pk]),
			{"police_station": self.station.pk},
		)
		alert.refresh_from_db()
		self.assertEqual(alert.status, Notification.STATUS_RESOLVED)
		self.assertIn("central-police@example.com", mail.outbox[-1].to)

	def test_equal_coverage_matches_are_left_unassigned(self):
		PoliceStation.objects.create(
			name="Another Market Station",
			district="Other District",
			city="Example City",
			state="Example State",
			address="3 Example Road",
			official_email="other-police@example.com",
			official_contact_number="+91 55555 66666",
			coverage_areas="Market Street",
		)

		self.assertIsNone(station_for_location("Market Street"))

	def test_repeated_notification_dispatch_does_not_duplicate_email(self):
		_response, report = self.submit_report(Missing.MATCH_POSSIBLE)
		create_possible_match_notifications(report.pk, "http://testserver")

		self.assertEqual(len(mail.outbox), 2)
		self.assertEqual(report.notifications.count(), 2)

	def test_smtp_failure_does_not_lose_report_and_marks_delivery_failed(self):
		from smtplib import SMTPException

		with patch(
			"MissingChildApp.notifications.send_mail",
			side_effect=SMTPException("mail server refused connection"),
		):
			_response, report = self.submit_report(Missing.MATCH_POSSIBLE)

		report.refresh_from_db()
		self.assertEqual(report.match_result, Missing.MATCH_POSSIBLE)
		self.assertEqual(
			report.notifications.filter(status=Notification.STATUS_FAILED).count(),
			2,
		)

	def test_reporter_acknowledgement_has_station_contact_not_guardian_details(self):
		self.submit_report(Missing.MATCH_POSSIBLE)
		reporter_email = next(
			message for message in mail.outbox if message.to == ["reporter@example.com"]
		)

		self.assertIn("Central Police Station", reporter_email.body)
		self.assertIn("+91 11111 22222", reporter_email.body)
		self.assertNotIn("Parent Confidential", reporter_email.body)
		self.assertNotIn("+91 99999 12345", reporter_email.body)
		self.assertNotIn("guardian-private@example.com", reporter_email.body)

	def test_guardian_email_requires_staff_verification_and_does_not_mark_found(self):
		_response, report = self.submit_report(Missing.MATCH_POSSIBLE)
		self.client.force_login(self.official)
		self.client.post(reverse("GuardianNotification", args=[report.pk]))
		self.assertEqual(len(mail.outbox), 2)

		self.client.post(
			reverse("PossibleMatchVerification", args=[report.pk]),
			{"verification_status": Missing.VERIFICATION_VERIFIED, "verification_notes": "Verified by officer"},
		)
		self.client.post(reverse("GuardianNotification", args=[report.pk]))

		report.refresh_from_db()
		self.child.refresh_from_db()
		self.assertEqual(self.child.status, MissingChild.STATUS_MISSING)
		self.assertEqual(report.verification_status, Missing.VERIFICATION_VERIFIED)
		self.assertEqual(len(mail.outbox), 3)
		self.assertEqual(
			report.notifications.filter(
				recipient_type=Notification.TYPE_GUARDIAN,
				status=Notification.STATUS_SENT,
			).count(),
			1,
		)
		guardian_notice = report.notifications.get(
			recipient_type=Notification.TYPE_GUARDIAN
		)
		self.assertIsNotNone(guardian_notice.sent_at)

	def test_unauthorized_user_cannot_manage_stations_or_possible_matches(self):
		_response, report = self.submit_report(Missing.MATCH_POSSIBLE)

		station_page = self.client.get(reverse("PoliceStationList"))
		review_page = self.client.get(
			reverse("PossibleMatchReview", args=[report.pk])
		)

		self.assertEqual(station_page.status_code, 302)
		self.assertEqual(review_page.status_code, 302)
		self.assertIn(reverse("Login"), station_page["Location"])
		self.assertIn(reverse("Login"), review_page["Location"])

	def test_staff_can_open_notification_review_and_station_management(self):
		_response, report = self.submit_report(Missing.MATCH_POSSIBLE)
		self.client.force_login(self.official)

		review_page = self.client.get(
			reverse("PossibleMatchReview", args=[report.pk])
		)
		station_page = self.client.get(reverse("PoliceStationList"))

		self.assertEqual(review_page.status_code, 200)
		self.assertContains(review_page, "Pending Verification")
		self.assertContains(review_page, "Assign police station")
		self.assertEqual(station_page.status_code, 200)
		self.assertContains(station_page, "Central Police Station")

	def test_failed_notification_can_be_retried_by_official(self):
		from smtplib import SMTPException

		with patch(
			"MissingChildApp.notifications.send_mail",
			side_effect=SMTPException("temporary failure"),
		):
			_response, report = self.submit_report(Missing.MATCH_POSSIBLE)
		notification = report.notifications.get(recipient_type=Notification.TYPE_REPORTER)
		self.client.force_login(self.official)

		response = self.client.post(
			reverse(
				"NotificationRetry",
				args=[report.pk, notification.pk],
			)
		)

		notification.refresh_from_db()
		self.assertEqual(response.status_code, 302)
		self.assertEqual(notification.status, Notification.STATUS_SENT)


class FaceCandidateSelectionTests(TestCase):
	def test_only_clear_candidate_within_threshold_is_selected(self):
		first, second = object(), object()
		self.assertIs(choose_candidate([(0.81, first), (0.60, second)]), first)
		self.assertIsNone(choose_candidate([(0.81, first), (0.77, second)]))
		self.assertIsNone(choose_candidate([(0.31, first)]))


MODEL_DIRECTORY = os.path.join(settings.BASE_DIR, "model")
PHOTO_DIRECTORY = os.path.join(settings.BASE_DIR, "MissingChildApp", "static", "photo")
FACE_FIXTURES_AVAILABLE = all(
	os.path.isfile(path)
	for path in (
		os.path.join(MODEL_DIRECTORY, DETECTOR_MODEL),
		os.path.join(MODEL_DIRECTORY, RECOGNIZER_MODEL),
		os.path.join(PHOTO_DIRECTORY, "fredde.png"),
		os.path.join(PHOTO_DIRECTORY, "raja.png"),
		os.path.join(settings.BASE_DIR, "testImages", "1.jpg"),
	)
)


@unittest.skipUnless(FACE_FIXTURES_AVAILABLE, "OpenCV models or sample photos are missing")
class OpenCVFaceMatchingIntegrationTests(TestCase):
	class StoredPhoto:
		def __init__(self, path):
			self.path = path

		def open(self, mode):
			return open(self.path, mode)

	def test_real_model_suggests_the_same_registered_photo(self):
		child = SimpleNamespace(
			pk=101,
			photo=self.StoredPhoto(os.path.join(PHOTO_DIRECTORY, "fredde.png")),
		)
		with open(child.photo.path, "rb") as uploaded_photo:
			decision = find_possible_match(uploaded_photo, [child])

		self.assertEqual(decision.result, Missing.MATCH_POSSIBLE)
		self.assertEqual(decision.child.pk, child.pk)
		self.assertGreater(decision.similarity, 0.99)

	def test_real_model_reports_no_face_for_flower_image(self):
		child = SimpleNamespace(
			pk=101,
			photo=self.StoredPhoto(os.path.join(PHOTO_DIRECTORY, "fredde.png")),
		)
		flower_path = os.path.join(settings.BASE_DIR, "testImages", "1.jpg")
		with open(flower_path, "rb") as uploaded_photo:
			decision = find_possible_match(uploaded_photo, [child])

		self.assertEqual(decision.result, Missing.MATCH_NO_FACE)
		self.assertIsNone(decision.child)

	def test_real_model_rejects_a_below_threshold_sample_pair(self):
		child = SimpleNamespace(
			pk=102,
			photo=self.StoredPhoto(os.path.join(PHOTO_DIRECTORY, "raja.png")),
		)
		query_path = os.path.join(PHOTO_DIRECTORY, "fredde.png")
		with open(query_path, "rb") as uploaded_photo:
			decision = find_possible_match(uploaded_photo, [child])

		self.assertEqual(decision.result, Missing.MATCH_NONE)
		self.assertIsNone(decision.child)
		self.assertLess(decision.similarity, 0.363)


class PrivateStaticFilesTests(TestCase):
	def test_legacy_photo_and_test_image_folders_are_not_static_assets(self):
		self.assertEqual(finders.find("photo/fredde.png", all=True), [])
		self.assertEqual(finders.find("testImages/1.jpg", all=True), [])
		collected_paths = {
			path
			for finder in get_finders()
			for path, _storage in finder.list(ignore_patterns=[])
		}
		self.assertFalse(any(path.startswith("photo/") for path in collected_paths))
		self.assertFalse(any(path.startswith("testImages/") for path in collected_paths))
