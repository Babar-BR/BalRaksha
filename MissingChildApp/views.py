import mimetypes

from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import user_passes_test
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
from .forms import MissingChildForm, MissingChildStatusForm, PublicReportForm
from .models import Missing, MissingChild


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
        },
    )


@require_GET
@official_required
def ViewUpload(request):
    reports = Missing.objects.select_related("possible_match").all()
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
    report.upload_date = timezone.now().strftime("%Y-%m-%d %H:%M:%S")
    report.save()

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
