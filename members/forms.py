from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Profile, Ward

class MemberSignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)
    ward_ref = forms.ModelChoiceField(queryset=Ward.objects.filter(is_active=True).order_by('code'), required=True, label='Your Tebi LLG ward', empty_label='Select your ward')
    account_created_scope = forms.ChoiceField(choices=Profile.AccountLocationScope.choices, initial=Profile.AccountLocationScope.TEBI_LLG, label='Where are you creating this account from?')
    account_created_country = forms.CharField(required=True, max_length=100, initial='Papua New Guinea', label='Current country')
    account_created_province = forms.CharField(required=False, max_length=120, initial='Hela Province', label='Current province')
    account_created_district = forms.CharField(required=False, max_length=120, initial='Tari Pori District', label='Current district')
    account_created_llg = forms.CharField(required=False, max_length=120, initial='Tebi LLG', label='Current LLG')
    account_created_place = forms.CharField(required=False, max_length=160, label='Current village, town, or suburb')
    phone = forms.CharField(required=False, max_length=60)
    website = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = User
        fields = ('username', 'email', 'ward_ref', 'account_created_scope', 'account_created_country', 'account_created_province', 'account_created_district', 'account_created_llg', 'account_created_place', 'phone', 'password1', 'password2', 'website')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        widget_attrs = {
            'username': {'autocomplete': 'username'},
            'email': {'autocomplete': 'email'},
            'account_created_country': {'autocomplete': 'country-name'},
            'account_created_province': {'autocomplete': 'address-level1'},
            'account_created_district': {'autocomplete': 'address-level2'},
            'account_created_place': {'autocomplete': 'address-line2'},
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
            Profile.objects.update_or_create(user=user, defaults={
                'ward_ref': ward,
                'ward': ward.name if ward else '',
                'phone': self.cleaned_data.get('phone', ''),
                'account_created_scope': self.cleaned_data.get('account_created_scope', Profile.AccountLocationScope.TEBI_LLG),
                'account_created_country': self.cleaned_data.get('account_created_country', '').strip(),
                'account_created_province': self.cleaned_data.get('account_created_province', '').strip(),
                'account_created_district': self.cleaned_data.get('account_created_district', '').strip(),
                'account_created_llg': self.cleaned_data.get('account_created_llg', '').strip(),
                'account_created_place': self.cleaned_data.get('account_created_place', '').strip(),
                'account_created_source': Profile.AccountCreationSource.WEB,
            })
        return user
