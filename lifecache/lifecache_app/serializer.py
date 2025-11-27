from rest_framework import serializers
from .models import User, Recipient, Capsule, Delivery, MemoryBook, PromptSuggestion


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "phone_number", "gender", "password"]

    def create(self, validated_data):
        user = User(
            username=validated_data["username"],
            email=validated_data.get("email"),
            phone_number=validated_data.get("phone_number"),
            gender=validated_data.get("gender")
        )
        user.set_password(validated_data["password"])  # hash password
        user.save()
        return user


class RecipientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Recipient
        fields = ["id", "name", "email", "user"]


class CapsuleSerializer(serializers.ModelSerializer):
    owner = serializers.ReadOnlyField(source="owner.username")
    recipient = RecipientSerializer(read_only=True) 

    class Meta:
        model = Capsule
        fields = [
            "id", "owner", "recipient", "file",
            "text_content", "tags", "emotion", "theme", 
            "summary", "voice_emotion", "is_prompt_generated", # Added new fields
            "created_at"
        ]
        read_only_fields = [
            "id", "owner", "recipient", 
            "emotion", "theme", "created_at", 
            "summary", "text_content", "voice_emotion", "is_prompt_generated" # Added new fields
        ]

class DeliverySerializer(serializers.ModelSerializer):
    capsule = serializers.PrimaryKeyRelatedField(queryset=Capsule.objects.all())

    class Meta:
        model = Delivery
        fields = [
            "id", "capsule", "scheduled_date", "delivery_mode", "delivered", 
            "personal_message", "delete_after_delivery", "available_until" # Added new fields
        ]
        read_only_fields = ["delivered", "available_until"] # 'available_until' is system generated

class MemoryBookSerializer(serializers.ModelSerializer):
    owner = serializers.ReadOnlyField(source="owner.username") 

    class Meta:
        model = MemoryBook
        fields = ["id", "owner", "pdf_file", "generated_at"]
        read_only_fields = ["generated_at", "owner", "pdf_file"] 
        
class PromptSuggestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PromptSuggestion
        fields = ["id", "text"]