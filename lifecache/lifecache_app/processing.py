import os
import whisper
import text2emotion as te
from nrclex import NRCLex
from sklearn.feature_extraction.text import TfidfVectorizer
from transformers import pipeline
from django.core.files.base import ContentFile
from django.utils import timezone
from datetime import timedelta
from celery import shared_task 
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
import logging

logger = logging.getLogger(__name__)

try:
    whisper_model = whisper.load_model("tiny") 
    summarizer = pipeline("summarization", model="facebook/bart-large-cnn")
except Exception as e:
    logger.error(f"Error loading AI models: {e}")
    whisper_model = None
    summarizer = None
    

def generate_prompts():
    """Generates a set of hardcoded prompts for the user."""
    return [
        "What is the best life advice you ever received?",
        "Describe your happiest childhood memory.",
        "A message for your future self ten years from now.",
        "If you could write a letter to your parents, what would you say?"
    ]


def analyze_voice_emotion(file_path):
    """Placeholder for future voice emotion analysis using external model."""
    return "Calm" 


def transcribe_audio(file_path):
    """Transcribes audio file to text using Whisper."""
    if not whisper_model:
        logger.error("Whisper model not loaded.")
        return None
    try:
        result = whisper_model.transcribe(file_path)
        return result['text']
    except Exception as e:
        logger.error(f"Error during transcription: {e}")
        return None

def analyze_emotion(text):
    """Analyzes emotion using text2emotion and NRCLex."""
    try:
        t_emotion = te.get_emotion(text)
        primary_emotion = max(t_emotion, key=t_emotion.get)
        
        n_emotion = NRCLex(text)
        top_emotions = n_emotion.top_emotions
        
        if top_emotions and top_emotions[0][1] > 0:
            primary_emotion = top_emotions[0][0]
            
        return primary_emotion.capitalize()
    except Exception as e:
        logger.error(f"Error analyzing emotion: {e}")
        return "Unknown"

def extract_theme(text):
    """Extracts main theme using TF-IDF."""
    try:
        vectorizer = TfidfVectorizer(stop_words='english', max_features=5)
        vectorizer.fit_transform([text])
        theme_words = vectorizer.get_feature_names_out()
        return ", ".join(theme_words)
    except Exception as e:
        logger.error(f"Error extracting theme: {e}")
        return "General"

def summarize_text(text):
    """Summarizes text using Hugging Face Transformers."""
    if not summarizer:
        logger.error("Summarizer model not loaded.")
        return None
    try:
        if len(text.split()) < 50:
            return text 
        summary = summarizer(text, max_length=150, min_length=30, do_sample=False)
        return summary[0]['summary_text']
    except Exception as e:
        logger.error(f"Error summarizing text: {e}")
        return text 
@shared_task
def process_capsule_task(capsule_id):
    """
    Celery task to run the AI pipeline on a new capsule.
    """
    from lifecache_app.models import Capsule 
    try:
        capsule_instance = Capsule.objects.get(id=capsule_id)
        
        file_path = capsule_instance.file.path
        file_name, file_ext = os.path.splitext(file_path)
        
        text_content = capsule_instance.text_content
        
       
        if file_ext in ['.mp3', '.wav', '.m4a', '.ogg']:
            logger.info(f"Transcribing audio for Capsule {capsule_instance.id}...")
            text_content = transcribe_audio(file_path)
            capsule_instance.text_content = text_content
            
            capsule_instance.voice_emotion = analyze_voice_emotion(file_path)
        
        elif file_ext in ['.txt']:
            
            if not text_content:
                with open(file_path, 'r') as f:
                    text_content = f.read()
                capsule_instance.text_content = text_content
        
       
        elif file_ext in ['.jpg', '.jpeg', '.png']:
            capsule_instance.emotion = "Visual"
            capsule_instance.theme = capsule_instance.tags
            capsule_instance.save()
            logger.info(f"Processed image for Capsule {capsule_instance.id}.")
            return

        
        if text_content:
            logger.info(f"Analyzing text for Capsule {capsule_instance.id}...")
            capsule_instance.emotion = analyze_emotion(text_content)
            capsule_instance.theme = extract_theme(text_content)
            capsule_instance.summary = summarize_text(text_content)
            
        capsule_instance.save()
        logger.info(f"Successfully processed and saved Capsule {capsule_instance.id}.")

    except Capsule.DoesNotExist:
        logger.error(f"Capsule with id {capsule_id} not found.")
    except Exception as e:
        logger.error(f"Failed to process capsule {capsule_id}: {e}")


@shared_task
def send_scheduled_deliveries_task():
    """
    Celery beat task that runs periodically to check for scheduled deliveries.
    Replaces lifecache_app/management/commands/send_deliveries.py
    """
    from lifecache_app.models import Delivery # Local import
    
    logger.info("--- Starting scheduled delivery check (Celery Beat) ---")
    now = timezone.now()
    
    deliveries_to_send = Delivery.objects.filter(
        scheduled_date__lte=now,
        delivered=False
    )
    
    if not deliveries_to_send.exists():
        logger.info("No deliveries are due at this time.")
        return

    logger.info(f"Found {deliveries_to_send.count()} deliveries to send.")

    for delivery in deliveries_to_send:
        capsule = delivery.capsule
        recipient = capsule.recipient
        owner = capsule.owner
        
        if not recipient:
            logger.warning(f"Skipping delivery {delivery.id}: Capsule has no recipient.")
            continue
            
        logger.info(f"Processing delivery {delivery.id} for: {recipient.email}...")
        
        
        if delivery.delete_after_delivery and not delivery.available_until:
             delivery.available_until = now + timedelta(days=7) 

        if delivery.delivery_mode == 'email':
            try:
                if settings.DEBUG:
                    base_url = "http://127.0.0.1:8000"
                else:
                    base_url = "https://your-production-domain.com"
                    
               
                file_url = base_url + capsule.file.url 
                
                context = {
                    'recipient_name': recipient.name,
                    'owner_username': owner.username,
                    'capsule': capsule,
                    'file_url': file_url,
                    'delivery': delivery,  
                    'available_until': delivery.available_until,
                    'personal_message': delivery.personal_message,
                }
                
                html_content = render_to_string('delivery_email.html', context)
                text_content = strip_tags(html_content) 
                subject = f"A LifeCache Memory from {owner.username}"
                
                msg = EmailMultiAlternatives(
                    subject,
                    text_content, 
                    settings.DEFAULT_FROM_EMAIL,
                    [recipient.email]
                )
                
                msg.attach_alternative(html_content, "text/html")
                msg.send()
                
                delivery.delivered = True
                delivery.save()
                logger.info(f"Successfully sent email for Delivery {delivery.id} to {recipient.email}.")
                
            except Exception as e:
                logger.error(f"Failed to send email for Delivery {delivery.id}: {e}")
        
        elif delivery.delivery_mode == 'dashboard':
            delivery.delivered = True
            delivery.save()
            logger.info(f"Marked dashboard delivery for {recipient.name} as complete.")

    expired_deliveries = Delivery.objects.filter(
        delete_after_delivery=True,
        available_until__lte=now
    )
    
    if expired_deliveries.exists():
        for delivery in expired_deliveries:
            capsule = delivery.capsule
            capsule_id = capsule.id
            capsule.file.delete()
            capsule.delete()
            logger.warning(f"Capsule {capsule_id} (Delivery {delivery.id}) and file deleted due to expiration.")

    logger.info("--- Scheduled delivery check finished (Celery Beat) ---")