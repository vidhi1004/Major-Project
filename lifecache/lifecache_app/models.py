from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone


class User(AbstractUser):
    phone_number = models.CharField(max_length=15, blank=True, null=True)
    gender = models.CharField(
        max_length=10,
        choices=[("Female", "Female"), ("Male", "Male")]
    )


class Recipient(models.Model):
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, null=True, blank=True
    )
    name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)

    def __str__(self):
        return self.name


class Capsule(models.Model):
    owner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="capsules"
    )
    recipient = models.ForeignKey(
        Recipient, on_delete=models.CASCADE, related_name="capsules",
        null=True, blank=True  
    )
    file = models.FileField(upload_to="capsules/")
    text_content = models.TextField(null=True, blank=True)
    tags = models.CharField(max_length=200, blank=True)
    emotion = models.CharField(max_length=100, blank=True)
    voice_emotion = models.CharField(max_length=100, blank=True, null=True) 
    summary = models.TextField(null=True, blank=True)
    is_prompt_generated = models.BooleanField(default=False) 
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Capsule for {self.recipient.name if self.recipient else 'Self'} by {self.owner.username}"


class MemoryBook(models.Model):
    owner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="memory_books"
    )
    pdf_file = models.FileField(upload_to="memory_books/")
    generated_at = models.DateTimeField(auto_now_add=True)


class Delivery(models.Model):
    capsule = models.ForeignKey(
        Capsule, on_delete=models.CASCADE, related_name="deliveries"
    )
    scheduled_date = models.DateTimeField()
    delivered = models.BooleanField(default=False)
    personal_message = models.TextField(blank=True, null=True)
    delivery_mode = models.CharField(
        max_length=20,
        choices=[("email", "email"), ("dashboard", "dashboard")],
        default="dashboard"
    )
    
    
    delete_after_delivery = models.BooleanField(default=False)
    available_until = models.DateTimeField(blank=True, null=True)
   

    def __str__(self):
        return f"Delivery for {self.capsule.recipient.name} on {self.scheduled_date}"


class PromptSuggestion(models.Model):
    text = models.TextField(unique=True)
    is_active = models.BooleanField(default=True)
    
    def __str__(self):
        return self.text