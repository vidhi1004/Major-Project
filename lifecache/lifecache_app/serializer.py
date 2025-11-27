from rest_framework import serializers
from .models import User, Recipient, Capsule, Delivery, MemoryBook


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
    recipient = RecipientSerializer(read_only=True) # <-- This is correct

    class Meta:
        model = Capsule
        fields = [
            "id", "owner", "recipient", "file",
            "text_content", "tags", "emotion", "theme", 
            "summary",  
            "created_at"
        ]
        read_only_fields = [
            "id", "owner", "recipient", # <-- 'recipient' is read-only
            "emotion", "theme", "created_at", 
            "summary", "text_content" 
        ]

class DeliverySerializer(serializers.ModelSerializer):
    capsule = serializers.PrimaryKeyRelatedField(queryset=Capsule.objects.all())

    class Meta:
        model = Delivery
        fields = ["id", "capsule", "scheduled_date", "delivery_mode", "delivered", "personal_message"]
        read_only_fields = ["delivered"]

class MemoryBookSerializer(serializers.ModelSerializer):
    owner = serializers.ReadOnlyField(source="owner.username") # <-- ADD THIS for clarity

    class Meta:
        model = MemoryBook
        fields = ["id", "owner", "pdf_file", "generated_at"]
        read_only_fields = ["generated_at", "owner", "pdf_file"] # <-- UPDATE THIS