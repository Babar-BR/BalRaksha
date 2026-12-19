from django.urls import path

from . import views

urlpatterns = [path("", views.index, name="index"),
			   path("Login.html", views.Login, name="Login"),
			   path("OfficialLogin", views.Login, name="OfficialLogin"),
			   path("Logout", views.Logout, name="Logout"),
			   path("Upload.html", views.Upload, name="Upload"),
			   path("UploadAction", views.UploadAction, name="UploadAction"),
			   path("official/", views.OfficialScreen, name="OfficialScreen"),
			   path("reports/", views.ViewUpload, name="ViewUpload"),
			   path("missing-children/", views.MissingChildList, name="MissingChildList"),
			   path("missing-children/register/", views.MissingChildRegister, name="MissingChildRegister"),
			   path("missing-children/<int:pk>/", views.MissingChildDetail, name="MissingChildDetail"),
			   path("missing-children/<int:pk>/edit/", views.MissingChildEdit, name="MissingChildEdit"),
			   path("missing-children/<int:pk>/status/", views.MissingChildStatus, name="MissingChildStatus"),
			   path("official/police-stations/", views.PoliceStationList, name="PoliceStationList"),
			   path("official/police-stations/add/", views.PoliceStationCreate, name="PoliceStationCreate"),
			   path("official/police-stations/<int:pk>/edit/", views.PoliceStationEdit, name="PoliceStationEdit"),
			   path("reports/<int:pk>/review/", views.PossibleMatchReview, name="PossibleMatchReview"),
			   path("reports/<int:pk>/verification/", views.PossibleMatchVerification, name="PossibleMatchVerification"),
			   path("reports/<int:pk>/assign-station/", views.PossibleMatchAssignStation, name="PossibleMatchAssignStation"),
			   path("reports/<int:pk>/notifications/<int:notification_pk>/retry/", views.NotificationRetry, name="NotificationRetry"),
			   path("reports/<int:pk>/notify-guardian/", views.GuardianNotification, name="GuardianNotification"),
			   path("private-photo/<str:record_type>/<int:pk>/", views.PrivatePhoto, name="PrivatePhoto"),
]