"""REST API URL routing for Fast Rep."""
from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health_view, name="api-health"),
    # Auth
    path("auth/register/", views.auth_register_view, name="api-register"),
    path("auth/login/", views.auth_login_view, name="api-login"),
    path("auth/logout/", views.auth_logout_view, name="api-logout"),
    path("auth/me/", views.auth_me_view, name="api-me"),
    # Reference data
    path("categories/", views.categories_list_view, name="api-categories"),
    path("facilities/", views.facilities_view, name="api-facilities"),
    # Dashboard & Reports
    path("dashboard/stats/", views.dashboard_stats_view, name="api-dashboard-stats"),
    path("reports/", views.reports_list_create_view, name="api-reports"),
    path("reports/<int:report_id>/", views.report_detail_view, name="api-report-detail"),
    path("reports/<int:report_id>/status/", views.report_status_update_view, name="api-report-status"),
]
