from django import forms

from .models import Reply, Topic


class SpamTrapMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['website'] = forms.CharField(required=False, widget=forms.HiddenInput)

    def clean_website(self):
        if self.cleaned_data.get('website'):
            raise forms.ValidationError('Invalid forum submission.')
        return ''


class TopicForm(SpamTrapMixin, forms.ModelForm):
    class Meta:
        model = Topic
        fields = ('category', 'title', 'body')
        widgets = {
            'body': forms.Textarea(attrs={'rows': 8, 'placeholder': 'Explain the topic clearly and respectfully...'}),
        }


class ReplyForm(SpamTrapMixin, forms.ModelForm):
    class Meta:
        model = Reply
        fields = ('body',)
        widgets = {
            'body': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Share a respectful reply...'}),
        }
