import mimetypes

from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import user_passes_test
from django.conf import settings
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from .face_matching import (
    FaceMatchDecision,
    FaceMatchingError,
    FaceMatchingUnavailable,
    find_possible_match,
)
from .forms import (
    MissingChildForm,
    MissingChildStatusForm,
    PoliceStationForm,
    PublicReportForm,
    ReportVerificationForm,
    StationAssignmentForm,
)
from .models import Missing, MissingChild, Notification, PoliceStation
from .notifications import (
    assign_police_station,
    create_possible_match_notifications,
    notify_guardian,
    retry_failed_notification,
)


def official_required(view):
    return user_passes_test(lambda user: user.is_staff)(view)


@require_GET
def index(request):
    return render(request, "index.html")


@require_http_methods(["GET", "POST"])
def Login(request):
    if request.method == "GET":
        return render(request, "Login.html", {"next": request.GET.get("next", "")})

    user = authenticate(
        request,
        username=request.POST.get("username", ""),
        password=request.POST.get("password", ""),
    )
    if user is None or not user.is_staff:
        messages.error(request, "The username or password was not accepted for an official account.")
        return render(request, "Login.html", status=401)

    auth_login(request, user)
    next_url = request.POST.get("next") or request.GET.get("next")
    if not next_url or not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = reverse("OfficialScreen")
    return redirect(next_url)


@require_POST
@official_required
def Logout(request):
    auth_logout(request)
    return redirect("index")


@require_GET
def Upload(request):
    return render(request, "Upload.html", {"form": PublicReportForm()})


@require_GET
@official_required
def OfficialScreen(request):
    return render(
        request,
        "OfficialScreen.html",
        {
            "missing_child_count": MissingChild.objects.filter(
                status=MissingChild.STATUS_MISSING
            ).count(),
            "report_count": Missing.objects.count(),
            "failed_notification_count": Notification.objects.filter(
                status=Notification.STATUS_FAILED
            ).count(),
            "pending_assignment_count": Notification.objects.filter(
                status=Notification.STATUS_PENDING_ASSIGNMENT
            ).count(),
        },
    )


@require_GET
@official_required
def ViewUpload(request):
    reports = Missing.objects.select_related(
        "possible_match", "police_station"
    ).prefetch_related("notifications").all()
    return render(request, "ViewUpload.html", {"reports": reports})


@require_POST
def UploadAction(request):
    form = PublicReportForm(request.POST, request.FILES)
    if not form.is_valid():
        return render(request, "Upload.html", {"form": form}, status=400)

    report = form.save(commit=False)
    candidates = MissingChild.objects.filter(status=MissingChild.STATUS_MISSING)
    try:
        decision = find_possible_match(report.image, candidates)
    except (FaceMatchingError, FaceMatchingUnavailable):
        decision = FaceMatchDecision(Missing.MATCH_UNAVAILABLE)

    result_messages = {
        Missing.MATCH_POSSIBLE: "Possible match found. An official will review the report.",
        Missing.MATCH_NO_FACE: "No face was detected. Your report was saved for official review.",
        Missing.MATCH_UNAVAILABLE: "Photo matching is unavailable. Your report was saved for official review.",
        Missing.MATCH_NONE: "No reliable match found. Your report was saved for official review.",
    }
    report.match_result = decision.result
    report.possible_match = decision.child
    report.match_score = decision.similarity
    report.status = result_messages.get(decision.result, result_messages[Missing.MATCH_NONE])
    report.sighting_datetime = (
        report.sighting_datetime or timezone.now()
    )
    report.upload_date = timezone.now().strftime("%Y-%m-%d %H:%M:%S")
    with transaction.atomic():
        report.save()
        if decision.result == Missing.MATCH_POSSIBLE:
            base_url = settings.BALRAKSHA_SITE_URL
            transaction.on_commit(
                lambda report_id=report.pk, site_url=base_url:
                    create_possible_match_notifications(report_id, site_url)
            )

    messages.success(request, "Thank you. " + report.status)
    return redirect("Upload")


@require_http_methods(["GET", "POST"])
@official_required
def MissingChildRegister(request):
    if request.method == "POST":
        form = MissingChildForm(request.POST, request.FILES)
        if form.is_valid():
            child = form.save(commit=False)
            child.registered_by = request.user
            child.save()
            messages.success(request, "Missing-child record registered.")
            return redirect("MissingChildDetail", pk=child.pk)
    else:
        form = MissingChildForm()
    return render(
        request,
        "MissingChildForm.html",
        {"form": form, "title": "Register a missing child"},
        status=400 if request.method == "POST" else 200,
    )


@require_GET
@official_required
def MissingChildList(request):
    children = MissingChild.objects.all()
    return render(request, "MissingChildList.html", {"children": children})


@require_GET
@official_required
def MissingChildDetail(request, pk):
    child = get_object_or_404(MissingChild, pk=pk)
    reports = child.public_reports.all()
    status_form = MissingChildStatusForm(instance=child)
    return render(
        request,
        "MissingChildDetail.html",
        {"child": child, "reports": reports, "status_form": status_form},
    )


@require_http_methods(["GET", "POST"])
@official_required
def MissingChildEdit(request, pk):
    child = get_object_or_404(MissingChild, pk=pk)
    form = MissingChildForm(request.POST or None, request.FILES or None, instance=child)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Missing-child record updated.")
        return redirect("MissingChildDetail", pk=child.pk)
    return render(
        request,
        "MissingChildForm.html",
        {"form": form, "title": "Edit missing-child record", "child": child},
        status=400 if request.method == "POST" else 200,
    )


@require_POST
@official_required
def MissingChildStatus(request, pk):
    child = get_object_or_404(MissingChild, pk=pk)
    form = MissingChildStatusForm(request.POST, instance=child)
    if form.is_valid():
        form.save()
        messages.success(request, "Record status updated.")
    else:
        messages.error(request, "Choose a valid record status.")
    return redirect("MissingChildDetail", pk=child.pk)


@require_GET
@official_required
def PoliceStationList(request):
    stations = PoliceStation.objects.all()
    return render(request, "PoliceStationList.html", {"stations": stations})


@require_http_methods(["GET", "POST"])
@official_required
def PoliceStationCreate(request):
    form = PoliceStationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        station = form.save()
        messages.success(request, "Police station saved.")
        return redirect("PoliceStationList")
    return render(
        request,
        "PoliceStationForm.html",
        {"form": form, "title": "Add a police station"},
        status=400 if request.method == "POST" else 200,
    )


@require_http_methods(["GET", "POST"])
@official_required
def PoliceStationEdit(request, pk):
    station = get_object_or_404(PoliceStation, pk=pk)
    form = PoliceStationForm(request.POST or None, instance=station)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Police station updated.")
        return redirect("PoliceStationList")
    return render(
        request,
        "PoliceStationForm.html",
        {"form": form, "title": "Edit police station"},
        status=400 if request.method == "POST" else 200,
    )


@require_GET
@official_required
def PossibleMatchReview(request, pk):
    report = get_object_or_404(
        Missing.objects.select_related(
            "possible_match", "police_station", "verified_by"
        ).prefetch_related("notifications"),
        pk=pk,
        match_result=Missing.MATCH_POSSIBLE,
    )
    notifications = list(report.notifications.all())
    guardian_notification = next(
        (
            notification
            for notification in notifications
            if notification.recipient_type == Notification.TYPE_GUARDIAN
        ),
        None,
    )
    return render(
        request,
        "PossibleMatchReview.html",
        {
            "report": report,
            "verification_form": ReportVerificationForm(instance=report),
            "station_form": StationAssignmentForm(
                initial={"police_station": report.police_station_id}
            ),
            "notifications": notifications,
            "guardian_notification": guardian_notification,
        },
    )


@require_POST
@official_required
def PossibleMatchVerification(request, pk):
    report = get_object_or_404(
        Missing, pk=pk, match_result=Missing.MATCH_POSSIBLE
    )
    form = ReportVerificationForm(request.POST, instance=report)
    if form.is_valid():
        report = form.save(commit=False)
        if report.verification_status == Missing.VERIFICATION_PENDING:
            report.verified_by = None
            report.verified_at = None
        else:
            report.verified_by = request.user
            report.verified_at = timezone.now()
        report.save()
        messages.success(request, "Report verification status updated.")
    else:
        messages.error(request, "Choose a valid verification status.")
    return redirect("PossibleMatchReview", pk=report.pk)


@require_POST
@official_required
def PossibleMatchAssignStation(request, pk):
    report = get_object_or_404(
        Missing, pk=pk, match_result=Missing.MATCH_POSSIBLE
    )
    form = StationAssignmentForm(request.POST)
    if form.is_valid():
        notification = assign_police_station(
            report,
            form.cleaned_data["police_station"],
            settings.BALRAKSHA_SITE_URL,
        )
        if notification.status == Notification.STATUS_FAILED:
            messages.error(
                request,
                "Station assigned, but its email failed. Retry it from this report.",
            )
        else:
            messages.success(request, "Police station assigned for review.")
    else:
        messages.error(request, "Choose an active police station.")
    return redirect("PossibleMatchReview", pk=report.pk)


@require_POST
@official_required
def NotificationRetry(request, pk, notification_pk):
    notification = get_object_or_404(
        Notification.objects.select_related("report"),
        pk=notification_pk,
        report_id=pk,
    )
    if (
        notification.recipient_type == Notification.TYPE_GUARDIAN
        and notification.report.verification_status != Missing.VERIFICATION_VERIFIED
    ):
        messages.error(
            request, "Guardian notification requires a currently verified report."
        )
    elif notification.status != Notification.STATUS_FAILED:
        messages.error(request, "Only failed notifications can be retried.")
    elif retry_failed_notification(notification):
        messages.success(request, "Notification sent.")
    else:
        messages.error(request, "Notification retry failed.")
    return redirect("PossibleMatchReview", pk=pk)


@require_POST
@official_required
def GuardianNotification(request, pk):
    report = get_object_or_404(
        Missing.objects.select_related("possible_match", "police_station"),
        pk=pk,
        match_result=Missing.MATCH_POSSIBLE,
    )
    try:
        notification, created = notify_guardian(
            report, settings.BALRAKSHA_SITE_URL
        )
    except ValueError as exc:
        messages.error(request, str(exc))
    else:
        if not created:
            messages.info(request, "A guardian notification already exists for this recipient.")
        elif notification.status == Notification.STATUS_SENT:
            messages.success(request, "Guardian notification sent.")
        else:
            messages.error(request, "Guardian notification failed; retry it below.")
    return redirect("PossibleMatchReview", pk=report.pk)


@require_GET
@official_required
def PrivatePhoto(request, record_type, pk):
    if record_type == "child":
        record = get_object_or_404(MissingChild, pk=pk)
        image = record.photo
    elif record_type == "report":
        record = get_object_or_404(Missing, pk=pk)
        image = record.image
    else:
        raise Http404

    try:
        image_file = image.open("rb")
    except (FileNotFoundError, OSError, ValueError):
        raise Http404("Photo not found")

    content_type = mimetypes.guess_type(image.name)[0] or "application/octet-stream"
    response = FileResponse(image_file, content_type=content_type)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
