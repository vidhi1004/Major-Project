import os
import whisper
import text2emotion as te
from nrclex import NRCLex
from sklearn.feature_extraction.text import TfidfVectorizer
from transformers import pipeline
from django.core.files.base import ContentFile
import logging

# Set up logging
logger = logging.getLogger(__name__)

# Load models once
try:
    whisper_model = whisper.load_model("tiny")  # Use "tiny" for speed, "base" for better accuracy
    summarizer = pipeline("summarization", model="facebook/bart-large-cnn")
except Exception as e:
    logger.error(f"Error loading AI models: {e}")
    whisper_model = None
    summarizer = None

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
        # 1. Get primary emotion from text2emotion
        t_emotion = te.get_emotion(text)
        primary_emotion = max(t_emotion, key=t_emotion.get)
        
        # 2. Get top emotions from NRCLex
        n_emotion = NRCLex(text)
        top_emotions = n_emotion.top_emotions
        
        # Combine results (simple way)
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
        # Summarizer works best on 50-1000 words
        if len(text.split()) < 50:
            return text  # Not long enough to summarize
            
        summary = summarizer(text, max_length=150, min_length=30, do_sample=False)
        return summary[0]['summary_text']
    except Exception as e:
        logger.error(f"Error summarizing text: {e}")
        return text # Return original text on failure

def process_capsule(capsule_instance):
    """
    Main function to run the AI pipeline on a new capsule.
    This is designed to be run in a separate thread.
    """
    try:
        file_path = capsule_instance.file.path
        file_name, file_ext = os.path.splitext(file_path)
        
        text_content = None
        
        # 1. Transcribe if audio
        if file_ext in ['.mp3', '.wav', '.m4a', '.ogg']:
            logger.info(f"Transcribing audio for Capsule {capsule_instance.id}...")
            text_content = transcribe_audio(file_path)
            if text_content:
                capsule_instance.text_content = text_content
        
        # 2. Use existing text if text file
        elif file_ext in ['.txt']:
            with open(file_path, 'r') as f:
                text_content = f.read()
            capsule_instance.text_content = text_content
        
        # 3. Use tags for images (as per synopsis)
        elif file_ext in ['.jpg', '.jpeg', '.png']:
            capsule_instance.emotion = "Visual"
            capsule_instance.theme = capsule_instance.tags
            capsule_instance.save()
            logger.info(f"Processed image for Capsule {capsule_instance.id}.")
            return

        # 4. Analyze Text (from audio or text file)
        if text_content:
            logger.info(f"Analyzing text for Capsule {capsule_instance.id}...")
            capsule_instance.emotion = analyze_emotion(text_content)
            capsule_instance.theme = extract_theme(text_content)
            capsule_instance.summary = summarize_text(text_content)
            
        # 5. Save results to the model
        capsule_instance.save()
        logger.info(f"Successfully processed and saved Capsule {capsule_instance.id}.")

    except Exception as e:
        logger.error(f"Failed to process capsule {capsule_instance.id}: {e}")