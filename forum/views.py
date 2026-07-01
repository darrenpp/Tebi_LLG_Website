from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from core.ratelimit import rate_limit
from .forms import ReplyForm, TopicForm
from .models import Category, Reply, Topic

def can_moderate(user):
    if not user.is_authenticated: return False
    profile = getattr(user, 'profile', None)
    return user.is_staff or bool(profile and profile.can_moderate)

def visible_topics_for(user):
    if can_moderate(user): return Topic.objects.all()
    if user.is_authenticated: return Topic.objects.filter(Q(status=Topic.Status.APPROVED) | Q(author=user))
    return Topic.objects.filter(status=Topic.Status.APPROVED)

def topic_list(request):
    topics = visible_topics_for(request.user).select_related('author', 'category').annotate(reply_count=Count('replies')).order_by('-updated_at')
    return render(request, 'forum/topic_list.html', {'topics': topics, 'categories': Category.objects.filter(is_active=True)})

def topic_detail(request, pk, slug):
    topic = get_object_or_404(visible_topics_for(request.user).select_related('author', 'category'), pk=pk, slug=slug)
    replies = topic.replies.all().select_related('author') if can_moderate(request.user) else topic.replies.filter(status=Reply.Status.APPROVED).select_related('author')
    return render(request, 'forum/topic_detail.html', {'topic': topic, 'replies': replies, 'form': ReplyForm()})

@login_required
def create_topic(request):
    if request.method == 'POST':
        allowed, _ = rate_limit(request, 'forum_topic', limit=5, window=900)
        if not allowed:
            messages.error(request, 'Too many new topics. Please wait a few minutes and try again.')
            return render(request, 'forum/topic_form.html', {'form': TopicForm()})
        form = TopicForm(request.POST)
        if form.is_valid():
            topic = form.save(commit=False); topic.author = request.user
            if can_moderate(request.user): topic.status = Topic.Status.APPROVED
            topic.save(); messages.success(request, 'Your forum topic has been submitted. It will appear publicly after approval.'); return redirect(topic.get_absolute_url())
    else: form = TopicForm()
    return render(request, 'forum/topic_form.html', {'form': form})

@login_required
def add_reply(request, pk, slug):
    topic = get_object_or_404(visible_topics_for(request.user), pk=pk, slug=slug)
    if topic.status == Topic.Status.CLOSED:
        messages.error(request, 'This topic is closed.'); return redirect(topic.get_absolute_url())
    allowed, _ = rate_limit(request, 'forum_reply', limit=10, window=900)
    if not allowed:
        messages.error(request, 'Too many replies. Please wait a few minutes and try again.')
        return redirect(topic.get_absolute_url())
    form = ReplyForm(request.POST)
    if form.is_valid():
        reply = form.save(commit=False); reply.topic = topic; reply.author = request.user
        if can_moderate(request.user): reply.status = Reply.Status.APPROVED
        reply.save(); messages.success(request, 'Your reply has been submitted for moderation.' if reply.status == Reply.Status.PENDING else 'Your reply has been published.')
    return redirect(topic.get_absolute_url())
