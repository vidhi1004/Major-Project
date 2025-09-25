from django.contrib import admin
from .models import *
# Register your models here.

admin.site.register(User)
admin.site.register(Recipient)
admin.site.register(Capsule)
admin.site.register(Delivery)
admin.site.register(MemoryBook)