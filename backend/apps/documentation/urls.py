from django.urls import path

from .views import DocumentationAccessView, DocumentationCaptureView, DocumentationView

urlpatterns = [
    path("", DocumentationView.as_view(), name="documentation"),
    path("acces", DocumentationAccessView.as_view(), name="documentation-access"),
    path("captures/<str:name>", DocumentationCaptureView.as_view(), name="documentation-capture"),
]
