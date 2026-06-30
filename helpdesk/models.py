from django.db import models
class HelpdeskMessage(models.Model):
    user_message = models.TextField()
    assistant_reply = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    source = models.CharField(max_length=40, default='fallback')
    class Meta:
        ordering = ['-created_at']
    def __str__(self): return self.user_message[:80]

