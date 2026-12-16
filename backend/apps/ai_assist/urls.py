from django.urls import re_path

from . import views

# Avec ou sans « / » final, comme le reste de l'API.
urlpatterns = [
    re_path(r"^account/?$", views.AccountView.as_view(), name="ai-account"),
    re_path(r"^plans/?$", views.PlansView.as_view(), name="ai-plans"),
    re_path(r"^usage/?$", views.UsageView.as_view(), name="ai-usage"),
    re_path(r"^generate/?$", views.GenerateView.as_view(), name="ai-generate"),
    re_path(r"^photos/search/?$", views.PhotoSearchView.as_view(), name="ai-photo-search"),
    re_path(r"^photos/import/?$", views.PhotoImportView.as_view(), name="ai-photo-import"),
    re_path(r"^admin/plans/?$", views.AdminPlansView.as_view(), name="ai-admin-plans"),
    re_path(r"^admin/plans/(?P<plan_id>\d+)/?$", views.AdminPlanDetailView.as_view(), name="ai-admin-plan"),
    re_path(r"^admin/costs/?$", views.AdminCostsView.as_view(), name="ai-admin-costs"),
    re_path(r"^admin/stats/?$", views.AdminStatsView.as_view(), name="ai-admin-stats"),
]
