import logging
from django.core.management.base import BaseCommand
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
from django.utils import timezone
from lifecache_app.models import Delivery

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Checks for scheduled deliveries and sends them.'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS("--- Starting delivery check... ---"))
        
        now = timezone.now()
        
        deliveries_to_send = Delivery.objects.filter(
            scheduled_date__lte=now,
            delivered=False
        )
        
        if not deliveries_to_send.exists():
            self.stdout.write("No deliveries are due at this time.")
            self.stdout.write(self.style.SUCCESS("--- Delivery check complete. ---"))
            return

        self.stdout.write(f"Found {deliveries_to_send.count()} deliveries to send.")

        for delivery in deliveries_to_send:
            capsule = delivery.capsule
            recipient = capsule.recipient
            owner = capsule.owner
            
           
            if not recipient:
                self.stdout.write(self.style.WARNING(f"  > Skipping delivery {delivery.id}: Capsule has no recipient."))
                continue
                
            self.stdout.write(f"Processing delivery {delivery.id} for: {recipient.name}...")
            
            if delivery.delivery_mode == 'email':
                try:
                    if settings.DEBUG:
                        base_url = "http://127.0.0.1:8000"
                    else:
                        base_url = "https://your-production-domain.com" # Change this
                        
                    file_url = base_url + capsule.file.url
                    
                    context = {
                        'recipient_name': recipient.name,
                        'owner_username': owner.username,
                        'capsule': capsule,
                        'file_url': file_url,
                        'delivery': delivery,  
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
                    self.stdout.write(self.style.SUCCESS(f"  > Successfully sent email to {recipient.email}."))
                    
                except Exception as e:
                    logger.error(f"Failed to send email for Delivery {delivery.id}: {e}")
                    self.stdout.write(self.style.ERROR(f"  > FAILED to send email: {e}"))
            
            elif delivery.delivery_mode == 'dashboard':
                delivery.delivered = True
                delivery.save()
                self.stdout.write(self.style.SUCCESS(f"  > Marked dashboard delivery for {recipient.name} as complete."))

        self.stdout.write(self.style.SUCCESS("--- Delivery check finished. ---"))