from django.contrib import admin
from django.urls import path,include
from rest_framework.routers import DefaultRouter
from drf_spectacular.views import SpectacularAPIView,SpectacularSwaggerView
from tracker import views
router=DefaultRouter()
for name,cls in [("transactions",views.TransactionViewSet),("categories",views.CategoryViewSet),("accounts",views.AccountViewSet),("budgets",views.BudgetViewSet),("notifications",views.AlertViewSet)]:
    router.register(name,cls)
urlpatterns=[
    path("admin/",admin.site.urls),
    path("api/auth/register/",views.RegisterView.as_view()),
    path("api/auth/login/",views.LoginView.as_view()),
    path("api/auth/refresh/",views.RefreshView.as_view()),
    path("api/auth/logout/",views.LogoutView.as_view()),
    path("api/auth/password-reset/",views.PasswordResetView.as_view()),
    path("api/auth/password-reset/confirm/",views.PasswordResetConfirmView.as_view()),
    path("api/profile/",views.ProfileView.as_view()),
    path("api/profile/change-password/",views.PasswordChangeView.as_view()),
    path("api/analytics/",views.AnalyticsView.as_view()),
    path("api/import/",views.ImportView.as_view()),
    path("api/reports/",views.ReportView.as_view()),
    path("api/schema/",SpectacularAPIView.as_view(),name="schema"),
    path("api/docs/",SpectacularSwaggerView.as_view(url_name="schema"),name="docs"),
    path("api/",include(router.urls)),
]
