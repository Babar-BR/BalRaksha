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
			   path("private-photo/<str:record_type>/<int:pk>/", views.PrivatePhoto, name="PrivatePhoto"),
]