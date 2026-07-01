from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.mail import send_mail
from django.shortcuts import redirect, render
from core.ratelimit import rate_limit
from .forms import MemberSignUpForm
from .models import Ward

class RateLimitedLoginView(LoginView):
    template_name = 'registration/login.html'
    def dispatch(self, request, *args, **kwargs):
        if request.method == 'POST':
            allowed, _ = rate_limit(request, 'login', limit=8, window=300)
            if not allowed:
                messages.error(request, 'Too many login attempts. Please wait a few minutes and try again.')
                return render(request, self.template_name, {'form': self.get_form()})
        return super().dispatch(request, *args, **kwargs)

def signup(request):
    if request.method == 'POST':
        allowed, _ = rate_limit(request, 'signup', limit=5, window=900)
        if not allowed:
            messages.error(request, 'Too many signup attempts. Please wait a few minutes and try again.')
            return render(request, 'members/signup.html', {'form': MemberSignUpForm()})
        form = MemberSignUpForm(request.POST)
        if form.is_valid():
            user = form.save(); login(request, user)
            ward = getattr(user.profile, 'ward_ref', None)
            if user.email:
                send_mail('Welcome to Tebi LLG', f'Thank you for joining the Tebi LLG community forum. Your account has been grouped under {ward}.', settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
            return redirect('forum:topic_list')
    else:
        form = MemberSignUpForm()
    return render(request, 'members/signup.html', {'form': form})

@login_required
def ward_directory(request):
    wards = Ward.objects.filter(is_active=True).prefetch_related('members__user').order_by('code')
    return render(request, 'members/ward_directory.html', {'wards': wards})
