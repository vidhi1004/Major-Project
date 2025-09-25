from rest_framework import viewsets, generics, permissions
from rest_framework_simplejwt.views import TokenObtainPairView
from .models import User, Capsule, Recipient
from .serializer import UserSerializer, CapsuleSerializer, RecipientSerializer
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.shortcuts import render

class RegisterUserView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [permissions.AllowAny]


class UserProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user

class CustomLoginSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['username'] = user.username
        return token


class LoginView(TokenObtainPairView):
    serializer_class = CustomLoginSerializer


class CapsuleViewSet(viewsets.ModelViewSet):
    queryset = Capsule.objects.all()
    serializer_class = CapsuleSerializer
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self, serializer):
        recipient_id = self.request.data.get("recipient")
        serializer.save(
            owner=self.request.user,
            recipient_id=recipient_id
        )

    def get_queryset(self):
        return Capsule.objects.filter(owner=self.request.user)
    

def register_page(request):
    return render(request, "register.html")

def login_page(request):
    return render(request, "login.html")

def upload_capsule_page(request):
    return render(request, "upload_capsule.html")

def profile_page(request):
    return render(request, "profile.html")

def dashboard_page(request):
    return render(request, "dashboard.html")
