from django.conf import settings
from django.db import models

class Ward(models.Model):
    code = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['code']

    def __str__(self):
        return f'{self.code:02d}. {self.name}'

class Profile(models.Model):
    class Role(models.TextChoices):
        MEMBER = 'member', 'Member'
        WARD_REPRESENTATIVE = 'ward_representative', 'Ward representative'
        MODERATOR = 'moderator', 'Moderator'
        ADMIN = 'admin', 'Admin'
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=30, choices=Role.choices, default=Role.MEMBER)
    ward_ref = models.ForeignKey(Ward, null=True, blank=True, on_delete=models.SET_NULL, related_name='members')
    ward = models.CharField(max_length=120, blank=True, help_text='Legacy/free-text ward value retained for older records.')
    phone = models.CharField(max_length=60, blank=True)
    bio = models.TextField(blank=True)
    receives_updates = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self): return self.user.get_username()

    @property
    def ward_name(self):
        return str(self.ward_ref) if self.ward_ref else self.ward

    @property
    def can_moderate(self): return self.role in {self.Role.MODERATOR, self.Role.ADMIN} or self.user.is_staff
