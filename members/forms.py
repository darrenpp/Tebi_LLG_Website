from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Profile, Ward

class MemberSignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)
    ward_ref = forms.ModelChoiceField(queryset=Ward.objects.filter(is_active=True).order_by('code'), required=True, label='Your Tebi LLG ward', empty_label='Select your ward')
    phone = forms.CharField(required=False, max_length=60)

    class Meta:
        model = User
        fields = ('username', 'email', 'ward_ref', 'phone', 'password1', 'password2')

    def save(self, commit=True):
        user = super().save(commit=False); user.email = self.cleaned_data['email']
        if commit:
            user.save()
            ward = self.cleaned_data.get('ward_ref')
            Profile.objects.update_or_create(user=user, defaults={'ward_ref': ward, 'ward': ward.name if ward else '', 'phone': self.cleaned_data.get('phone', '')})
        return user
