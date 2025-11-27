from rest_framework import viewsets, generics, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView
from .models import User, Capsule, Recipient, Delivery, MemoryBook
from .serializer import (
    UserSerializer, CapsuleSerializer, RecipientSerializer, 
    DeliverySerializer, MemoryBookSerializer
)
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.shortcuts import render
import threading

# Import the new AI processor
from .processing import process_capsule

# Imports for PDF Generation
import os 
from .models import Capsule, MemoryBook
from django.conf import settings
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet
from django.core.files.base import ContentFile
import io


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
        # --- START: New Recipient Logic ---
        
        # 1. Get name and email from the form data
        recipient_name = self.request.data.get("recipient_name")
        recipient_email = self.request.data.get("recipient_email")

        if not recipient_email:
            # This is a validation error, we can't proceed
            raise serializers.ValidationError({"email": "Recipient email is required."})

        # 2. Find or Create the Recipient
        # This one line handles both cases:
        # - If a recipient with this email exists, it gets them.
        # - If not, it creates a new one using the email and name.
        if recipient_email:
            recipient, created = Recipient.objects.get_or_create(
                email=recipient_email,
                # Use a default name if name is blank but email isn't
                defaults={'name': recipient_name or "Recipient"} 
            )
            # 3. Save the instance with the recipient object
            capsule_instance = serializer.save(
                owner=self.request.user,
                recipient=recipient  # Pass the full object, not an ID
            )
            # --- END: New Recipient Logic ---
            
            # --- START AI PROCESSING IN BACKGROUND ---
            thread = threading.Thread(
                target=process_capsule, 
                args=(capsule_instance,)
            )
            thread.start()
            # --- END AI PROCESSING ---

    def get_queryset(self):
        return Capsule.objects.filter(owner=self.request.user)


class DeliveryViewSet(viewsets.ModelViewSet):
    """
    API endpoint for scheduling, viewing, and managing deliveries.
    """
    queryset = Delivery.objects.all()
    serializer_class = DeliverySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        # Users can only see deliveries for capsules they own
        return Delivery.objects.filter(capsule__owner=self.request.user)

    def perform_create(self, serializer):
        # Ensure the user owns the capsule they are scheduling
        capsule = serializer.validated_data.get('capsule')
        if capsule.owner != self.request.user:
            raise permissions.PermissionDenied("You do not own this capsule.")
        serializer.save()


class MemoryBookGenerateView(APIView):
    """
    API endpoint to generate and retrieve a user's Memory Book PDF.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, *args, **kwargs):
        user = request.user
        capsules = Capsule.objects.filter(owner=user).order_by('created_at')
        
        if not capsules.exists():
            return Response(
                {"message": "No memories found to generate a book."}, 
                status=status.HTTP_404_NOT_FOUND
            )

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []

        story.append(Paragraph(f"LifeCache Memory Book for {user.username}", styles['h1']))
        story.append(Spacer(1, 24))

        for capsule in capsules:
            story.append(Paragraph(f"Memory from {capsule.created_at.strftime('%Y-%m-%d')}", styles['h3']))
            story.append(Paragraph(f"Recipient: {capsule.recipient.name}", styles['Normal']))
            story.append(Paragraph(f"Emotion: {capsule.emotion or 'N/A'}", styles['Normal']))
            story.append(Paragraph(f"Theme: {capsule.theme or 'N/A'}", styles['Normal']))
            
            # --- START: New Image/Text Logic ---
            
            # 1. Add Image if it's an image
            file_path = os.path.join(settings.MEDIA_ROOT, capsule.file.name)
            file_ext = os.path.splitext(capsule.file.name)[1].lower()

            if file_ext in ['.jpg', '.jpeg', '.png', '.gif']:
                try:
                    if os.path.exists(file_path):
                        img = Image(file_path, width=4*inch, height=4*inch, kind='proportional')
                        story.append(img)
                        story.append(Spacer(1, 12))
                    else:
                        story.append(Paragraph(f"[Image not found at {file_path}]", styles['BodyText']))
                except Exception as e:
                    story.append(Paragraph(f"[Error loading image: {e}]", styles['BodyText']))

            # 2. Add Summary or Text Content
            if capsule.summary:
                story.append(Paragraph("Summary:", styles['h4']))
                story.append(Paragraph(capsule.summary, styles['BodyText']))
            elif capsule.text_content:
                story.append(Paragraph("Full Text:", styles['h4']))
                story.append(Paragraph(capsule.text_content, styles['BodyText']))
            
            # --- END: New Image/Text Logic ---

            story.append(Spacer(1, 24)) # More space between entries

        doc.build(story)
        
        buffer.seek(0)
        pdf_file = ContentFile(buffer.read())
        pdf_name = f"MemoryBook_{user.username}_{user.id}.pdf"
        
        memory_book, created = MemoryBook.objects.update_or_create(
            owner=user,
            defaults={'pdf_file': ContentFile(pdf_file.read(), name=pdf_name)}
        )
        memory_book.pdf_file.save(pdf_name, pdf_file, save=True)

        serializer = MemoryBookSerializer(memory_book, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

# --- HTML Page Views (no change needed) ---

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

def memory_book_page(request):
    return render(request, "memory_book.html")

def view_capsules_page(request):
    return render(request, "view_capsules.html")