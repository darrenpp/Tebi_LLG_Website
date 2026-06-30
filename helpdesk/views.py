import json
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST
from content.models import Document, FAQ, Program
from core.ratelimit import rate_limit
from .models import HelpdeskMessage

FOUNDATION_CONTACT = """Official contact information:
Foundation: Tebi Community Youth Development Foundation Inc
Location: Tari-Pori District, Hela Province, Papua New Guinea
Contact person: Hipson Homai Aiyopa, +675 7257 9632
Secretary: Sebastian Lema, +675 7068 5927
Email: tebiyouthfoundationinc@gmail.com
Slogan: Empower Youth, Build Community, inspire
""".strip()

SYSTEM_INSTRUCTIONS = """You are the Tebi Community Youth Development Foundation Inc AI Helpdesk. Answer warmly and concisely for community members, youth, partners, and visitors. Ground answers in the provided Foundation and Tebi LLG context. If you do not know something, say so and suggest contacting the Foundation team. Focus on youth empowerment, community development, peace awareness, cleanup projects, ward coordination, documents, media, and association information. Do not give legal, medical, or financial advice beyond general public information."""

def helpdesk_page(request): return render(request, 'helpdesk/helpdesk.html', {'faqs': FAQ.objects.filter(is_active=True).order_by('sort_order')[:8]})
def build_context():
    programs = Program.objects.filter(is_active=True).order_by('sort_order')[:8]; faqs = FAQ.objects.filter(is_active=True).order_by('sort_order')[:10]; docs = Document.objects.filter(is_public=True).order_by('sort_order')[:6]
    parts = ['Tebi Community Youth Development Foundation Inc website context:', FOUNDATION_CONTACT, 'Community area served: Tebi LLG, including 19 council wards.', 'Core message: Empower Youth, Build Community, inspire.']
    if programs: parts.append('Programs: ' + '; '.join(f'{p.title}: {p.summary}' for p in programs))
    if faqs: parts.append('FAQs: ' + '; '.join(f'{f.question} Answer: {f.answer}' for f in faqs))
    if docs: parts.append('Public documents: ' + '; '.join(d.title for d in docs))
    return '\n'.join(parts)
def fallback_reply(message):
    text = message.lower()
    if 'contact' in text or 'phone' in text or 'email' in text or 'location' in text: return 'Tebi Community Youth Development Foundation Inc is located in Tari-Pori District, Hela Province, Papua New Guinea. Contact Hipson Homai Aiyopa on +675 7257 9632, Secretary Sebastian Lema on +675 7068 5927, or email tebiyouthfoundationinc@gmail.com.'
    if 'forum' in text or 'post' in text: return 'The forum is open for approved public reading, while posting requires a registered member account. New topics and replies may be moderated before appearing publicly.'
    if 'document' in text or 'pdf' in text or 'association' in text: return 'Association notice documents are available on the Documents page. They include the public notices provided for incorporation of an association.'
    if 'youth' in text: return 'The Foundation supports youth leadership through peace ambassadors, education, community service, sports and culture, environment care, and opportunities for future development.'
    return 'I can help with Foundation programs, documents, videos, forum membership, youth development, ward information, and contact details. For official decisions or urgent matters, contact Hipson Homai Aiyopa on +675 7257 9632 or email tebiyouthfoundationinc@gmail.com.'
@require_POST
def chat_api(request):
    allowed, remaining = rate_limit(request, 'helpdesk', limit=20, window=3600)
    if not allowed: return JsonResponse({'error': 'Too many helpdesk questions. Please wait and try again later.'}, status=429)
    try: payload = json.loads(request.body.decode('utf-8'))
    except json.JSONDecodeError: return JsonResponse({'error': 'Invalid JSON.'}, status=400)
    message = (payload.get('message') or '').strip()
    if not message: return JsonResponse({'error': 'Please enter a message.'}, status=400)
    reply = ''; source = 'fallback'
    if settings.OPENAI_API_KEY:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=settings.OPENAI_API_KEY)
            response = client.responses.create(model=settings.OPENAI_MODEL, instructions=SYSTEM_INSTRUCTIONS, input=f'{build_context()}\n\nVisitor question: {message}', text={'verbosity': 'low'})
            reply = getattr(response, 'output_text', '') or fallback_reply(message); source = 'openai'
        except Exception:
            reply = fallback_reply(message); source = 'fallback'
    else:
        reply = fallback_reply(message)
    HelpdeskMessage.objects.create(user_message=message, assistant_reply=reply, source=source)
    return JsonResponse({'reply': reply, 'source': source, 'remaining': remaining})
