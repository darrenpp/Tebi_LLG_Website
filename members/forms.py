from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Profile, Ward

class MemberSignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)
    ward_ref = forms.ModelChoiceField(queryset=Ward.objects.filter(is_active=True).order_by('code'), required=True, label='Your Tebi LLG ward', empty_label='Select your ward')
    phone = forms.CharField(required=False, max_length=60)
    website = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = User
        fields = ('username', 'email', 'ward_ref', 'phone', 'password1', 'password2', 'website')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        widget_attrs = {
            'username': {'autocomplete': 'username'},
            'email': {'autocomplete': 'email'},
            'phone': {'autocomplete': 'tel'},
            'password1': {'autocomplete': 'new-password'},
            'password2': {'autocomplete': 'new-password'},
        }
        for name, attrs in widget_attrs.items():
            self.fields[name].widget.attrs.update(attrs)

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account already exists for this email address.')
        return email

    def clean_website(self):
        if self.cleaned_data.get('website'):
            raise forms.ValidationError('Invalid signup submission.')
        return ''

    def save(self, commit=True):
        user = super().save(commit=False); user.email = self.cleaned_data['email']
        if commit:
            user.save()
            ward = self.cleaned_data.get('ward_ref')
            Profile.objects.update_or_create(user=user, defaults={'ward_ref': ward, 'ward': ward.name if ward else '', 'phone': self.cleaned_data.get('phone', '')})
        return user
