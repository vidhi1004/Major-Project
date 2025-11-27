from rest_framework import viewsets, generics, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView
from .models import User, Capsule, Recipient, Delivery, MemoryBook, PromptSuggestion # Added PromptSuggestion
from .serializer import (
    UserSerializer, CapsuleSerializer, RecipientSerializer, 
    DeliverySerializer, MemoryBookSerializer, PromptSuggestionSerializer # Added PromptSuggestionSerializer
)
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.shortcuts import render
import threading # Kept for reference but replaced with Celery in perform_create

# Import Celery tasks and functions
from .processing import process_capsule_task, generate_prompts
from django.http import FileResponse # New Import for ZIP Export
import zipfile
import io
import os 
from django.conf import settings

# Imports for PDF Generation
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet
from django.core.files.base import ContentFile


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
        
        recipient_name = self.request.data.get("recipient_name")
        recipient_email = self.request.data.get("recipient_email")
        
        # Check if text content originated from an AI prompt (for Prompt Suggestion feature)
        is_prompt_generated = self.request.data.get("is_prompt_generated", False) == 'true'

        if not recipient_email:
            # The upload form is structured to allow saving for "Memory Book only" 
            # I will allow null recipient if a file is provided, making the email check advisory on the frontend
            recipient = None
        
        else:
            # Find or Create the Recipient
            recipient, created = Recipient.objects.get_or_create(
                email=recipient_email,
                defaults={'name': recipient_name or "Recipient"} 
            )
        
        # Save the instance with the recipient object
        capsule_instance = serializer.save(
            owner=self.request.user,
            recipient=recipient,  # Pass the full object
            is_prompt_generated=is_prompt_generated
        )
            
        # --- START AI PROCESSING IN BACKGROUND (NOW USING CELERY) ---
        # The .delay() method runs the task asynchronously.
        process_capsule_task.delay(capsule_instance.id)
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
            
        # Handle privacy setting
        delete_after_delivery = serializer.validated_data.get('delete_after_delivery', False)
        if delete_after_delivery:
             # The available_until field is calculated when the delivery is sent (in the Celery task),
             # but we save the flag here.
             pass
        
        serializer.save()


class MemoryBookGenerateView(APIView):
    # ... (Unchanged PDF Generation Logic) ...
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
            story.append(Paragraph(f"Recipient: {capsule.recipient.name if capsule.recipient else 'Self'}", styles['Normal'])) # Adjusted for nullable recipient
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


# --- NEW API VIEW for Offline Export (ZIP) ---
class CapsuleZipExportView(APIView):
    """
    API endpoint to generate and download a ZIP file of all user's capsule files.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, *args, **kwargs):
        user = request.user
        capsules = Capsule.objects.filter(owner=user)

        if not capsules.exists():
            return Response(
                {"message": "No capsules found to export."},
                status=status.HTTP_404_NOT_FOUND
            )

        # Create an in-memory ZIP file
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
            for capsule in capsules:
                file_path = os.path.join(settings.MEDIA_ROOT, capsule.file.name)
                # Ensure the file exists before trying to add it
                if os.path.exists(file_path):
                    # The archive name will be just the file name to avoid deep media path structure
                    archive_name = os.path.basename(capsule.file.name)
                    zf.write(file_path, archive_name)

        zip_buffer.seek(0)
        
        filename = f"{user.username}_LifeCache_Export.zip"
        
        return FileResponse(
            zip_buffer, 
            as_attachment=True, 
            filename=filename,
            content_type='application/zip'
        )

# --- NEW API VIEW for Prompt Suggestions ---
class PromptSuggestionView(APIView):
    """
    API endpoint to generate/fetch AI memory prompts.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, *args, **kwargs):
        # Load pre-defined prompts or generate new ones
        prompts = PromptSuggestion.objects.filter(is_active=True).values('id', 'text')
        
        # If no DB prompts, use the hardcoded/AI generated list
        if not prompts.exists():
            # In a real app, 'generate_prompts' would be an AI model call.
            default_prompts = generate_prompts() 
            prompts = [{"id": i+1, "text": p} for i, p in enumerate(default_prompts)]
            
        serializer = PromptSuggestionSerializer(prompts, many=True)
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