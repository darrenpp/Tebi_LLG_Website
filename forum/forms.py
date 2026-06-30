from django import forms
from .models import Reply, Topic
class TopicForm(forms.ModelForm):
    class Meta:
        model = Topic
        fields = ('category', 'title', 'body')
        widgets = {'body': forms.Textarea(attrs={'rows': 8})}
class ReplyForm(forms.ModelForm):
    class Meta:
        model = Reply
        fields = ('body',)
        widgets = {'body': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Share a respectful reply...'})}

