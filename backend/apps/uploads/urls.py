from django.urls import path, re_path

from .views import UploadRulesView, UploadView

urlpatterns = [
    path("", UploadView.as_view(), name="uploads-create"),
    re_path(r"^rules/?$", UploadRulesView.as_view(), name="uploads-rules"),
]
