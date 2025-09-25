from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from .views import *

router = DefaultRouter()
router.register(r'capsules', CapsuleViewSet, basename="capsules")

urlpatterns = [
    
    path("register/", RegisterUserView.as_view(), name="register"),
    path("login/", TokenObtainPairView.as_view(), name="login"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("profile/", UserProfileView.as_view(), name="profile"),
    path("register-page/", register_page, name="register_page"),
    path("login_page/", login_page, name="login_page"),
    path("profile_page/", profile_page, name="profile_page"),
    path("upload_capsule_page/", upload_capsule_page, name="upload_capsule_page"),
    path("dashboard_page/", dashboard_page, name="dashboard_page"),
    path("", include(router.urls)),
]
