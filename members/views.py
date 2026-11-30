import json
import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.contrib.auth.views import LoginView
from django.core.mail import send_mail
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django import forms
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.ratelimit import rate_limit

from .analytics import (
    assistant_answer,
    ai_learning_summary,
    build_docx_report,
    build_ipynb_report,
    build_pdf_report,
    build_xlsx_report,
    ensure_generated_analytics_report,
    generated_report_versions,
    prepare_ai_training_batch,
    record_ai_assistant_feedback,
    retrieve_ai_knowledge,
    summarize_analytics,
)
from .forms import MemberSignUpForm
from .models import AIAssistantFeedback, AIKnowledgeSource, CensusRecord, Ward


class SystemAdminLoginForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        'not_superuser': 'This sign in is only for system administrators.',
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser:
            raise forms.ValidationError(
                self.error_messages['not_superuser'],
                code='not_superuser',
            )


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
            user = form.save()
            login(request, user)
            ward = getattr(user.profile, 'ward_ref', None)
            if user.email:
                send_mail(
                    'Welcome to Tebi LLG',
                    f'Thank you for joining the Tebi LLG community forum. Your account has been grouped under {ward}.',
                    settings.DEFAULT_FROM_EMAIL,
                    [user.email],
                    fail_silently=True,
                )
            return redirect('forum:topic_list')
    else:
        form = MemberSignUpForm()
    return render(request, 'members/signup.html', {'form': form})


@login_required
def ward_directory(request):
    wards = Ward.objects.filter(is_active=True).prefetch_related('members__user').order_by('code')
    return render(request, 'members/ward_directory.html', {'wards': wards})


def _mobile_api_authorized(request):
    configured_token = getattr(settings, 'ANDROID_SYNC_TOKEN', '')
    auth_header = request.headers.get('Authorization', '')
    if configured_token and auth_header.startswith('Bearer '):
        supplied_token = auth_header.removeprefix('Bearer ').strip()
        if secrets.compare_digest(configured_token, supplied_token):
            return True
    return bool(request.user.is_authenticated and request.user.is_staff)


def _mobile_api_forbidden():
    return JsonResponse({'detail': 'Android sync is not authorized.'}, status=403)


def _choice_list(choices):
    return [{'value': value, 'label': label} for value, label in choices]


def _json_payload(request):
    try:
        return json.loads(request.body.decode('utf-8') or '{}')
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def _string_value(data, *keys, default=''):
    for key in keys:
        value = data.get(key)
        if value is not None:
            return str(value).strip()
    return default


def _date_value(data, *keys):
    value = _string_value(data, *keys)
    return parse_date(value) if value else None


def _datetime_value(data, *keys):
    value = _string_value(data, *keys)
    parsed = parse_datetime(value) if value else None
    if parsed and timezone.is_naive(parsed):
        return timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def _valid_choice(value, choices, default):
    valid_values = {choice_value for choice_value, _ in choices}
    return value if value in valid_values else default


def _find_ward(data):
    ward_code = _string_value(data, 'home_ward_code', 'ward_code')
    if ward_code.isdigit():
        ward = Ward.objects.filter(code=int(ward_code)).first()
        if ward:
            return ward

    ward_id = _string_value(data, 'ward_id', 'ward_ref')
    if ward_id.isdigit():
        ward = Ward.objects.filter(id=int(ward_id)).first()
        if ward:
            return ward

    ward_slug = _string_value(data, 'ward_slug')
    if ward_slug:
        ward = Ward.objects.filter(slug=ward_slug).first()
        if ward:
            return ward

    ward_name = _string_value(data, 'home_ward_name', 'ward_name', 'home_ward_text')
    if ward_name:
        return Ward.objects.filter(name__iexact=ward_name).first()
    return None


def _linked_user(data):
    user_id = _string_value(data, 'user_id', 'linked_user_id')
    if user_id.isdigit():
        user = User.objects.filter(id=int(user_id)).first()
        if user:
            return user

    username = _string_value(data, 'username')
    if username:
        user = User.objects.filter(username__iexact=username).first()
        if user:
            return user

    email = _string_value(data, 'email')
    if email:
        return User.objects.filter(email__iexact=email).first()
    return None


def _serialize_census_record(record):
    ward_code = record.ward_ref.code if record.ward_ref else None
    ward_text = record.ward_ref.name if record.ward_ref else record.home_ward_text
    raw_payload = record.raw_payload if isinstance(record.raw_payload, dict) else {}
    collector_username = record.collected_by.username if record.collected_by_id else _string_value(
        raw_payload, 'collector_username'
    )
    return {
        'id': record.id,
        'collector_username': collector_username,
        'external_id': record.external_id,
        'first_name': record.first_name,
        'last_name': record.last_name,
        'gender': record.gender,
        'date_of_birth': record.date_of_birth.isoformat() if record.date_of_birth else None,
        'phone': record.phone,
        'household_name': record.household_name,
        # Canonical Android names, with the earlier aliases retained for deployed clients.
        'home_ward_code': ward_code,
        'home_ward_text': ward_text,
        'ward_code': ward_code,
        'ward_name': ward_text,
        'migration_direction': record.migration_direction,
        'origin_country': record.origin_country,
        'origin_province': record.origin_province,
        'origin_district': record.origin_district,
        'origin_llg': record.origin_llg,
        'origin_ward_or_place': record.origin_ward_or_place,
        'current_country': record.current_country,
        'current_province': record.current_province,
        'current_district': record.current_district,
        'current_llg': record.current_llg,
        'current_ward_or_place': record.current_ward_or_place,
        'collection_source': record.collection_source,
        'device_id': record.device_id,
        'mobile_app_version': record.mobile_app_version,
        'collected_at': record.collected_at.isoformat() if record.collected_at else None,
        'synced_at': record.synced_at.isoformat() if record.synced_at else None,
        'updated_at': record.updated_at.isoformat() if record.updated_at else None,
        'notes': record.notes,
    }


def _upsert_census_record(data, request):
    external_id = _string_value(data, 'external_id', 'mobile_record_id', 'uuid')
    if not external_id:
        return None, False, 'external_id is required for mobile synchronization.', False

    first_name = _string_value(data, 'first_name', 'given_name')
    if not first_name:
        return None, False, 'first_name is required.', False

    ward = _find_ward(data)
    collector = request.user if request.user.is_authenticated else None
    now = timezone.now()
    gender = _valid_choice(
        _string_value(data, 'gender', default=CensusRecord.Gender.NOT_STATED),
        CensusRecord.Gender.choices,
        CensusRecord.Gender.NOT_STATED,
    )
    migration_direction = _valid_choice(
        _string_value(data, 'migration_direction', 'movement', default=CensusRecord.MigrationDirection.RESIDENT_TEBI),
        CensusRecord.MigrationDirection.choices,
        CensusRecord.MigrationDirection.RESIDENT_TEBI,
    )

    defaults = {
        'linked_user': _linked_user(data),
        'collected_by': collector,
        'ward_ref': ward,
        'home_ward_text': _string_value(data, 'home_ward_text', 'home_ward_name', default=ward.name if ward else ''),
        'first_name': first_name,
        'last_name': _string_value(data, 'last_name', 'surname'),
        'gender': gender,
        'date_of_birth': _date_value(data, 'date_of_birth', 'dob'),
        'phone': _string_value(data, 'phone', 'phone_number', 'mobile'),
        'household_name': _string_value(data, 'household_name', 'household'),
        'migration_direction': migration_direction,
        'origin_country': _string_value(data, 'origin_country', default='Papua New Guinea'),
        'origin_province': _string_value(data, 'origin_province', default='Hela Province'),
        'origin_district': _string_value(data, 'origin_district', default='Tari Pori District'),
        'origin_llg': _string_value(data, 'origin_llg', default='Tebi LLG'),
        'origin_ward_or_place': _string_value(data, 'origin_ward_or_place', 'origin_place'),
        'current_country': _string_value(data, 'current_country', default='Papua New Guinea'),
        'current_province': _string_value(data, 'current_province', default='Hela Province'),
        'current_district': _string_value(data, 'current_district', default='Tari Pori District'),
        'current_llg': _string_value(data, 'current_llg', default='Tebi LLG'),
        'current_ward_or_place': _string_value(data, 'current_ward_or_place', 'current_place'),
        'collection_source': CensusRecord.CollectionSource.ANDROID,
        'device_id': _string_value(data, 'device_id'),
        'mobile_app_version': _string_value(data, 'mobile_app_version', 'app_version'),
        'collected_at': _datetime_value(data, 'collected_at') or now,
        'synced_at': now,
        'notes': _string_value(data, 'notes'),
        'raw_payload': data,
    }
    base_updated_at = _datetime_value(data, 'base_updated_at')
    with transaction.atomic():
        existing = CensusRecord.objects.select_for_update(of=('self',)).filter(external_id=external_id).first()
        if existing and base_updated_at and existing.updated_at > base_updated_at:
            return (
                existing,
                False,
                'This record was updated on another device. Local changes were kept and need review before retrying.',
                True,
            )
        record, created = CensusRecord.objects.update_or_create(external_id=external_id, defaults=defaults)
    return record, created, '', False


@require_GET
def mobile_census_bootstrap(request):
    if not _mobile_api_authorized(request):
        return _mobile_api_forbidden()

    wards = Ward.objects.filter(is_active=True).order_by('code')
    return JsonResponse({
        'llg': 'Tebi LLG',
        'district': 'Tari Pori District',
        'province': 'Hela Province',
        'country': 'Papua New Guinea',
        'wards': [{'id': ward.id, 'code': ward.code, 'name': ward.name, 'slug': ward.slug} for ward in wards],
        'choices': {
            'gender': _choice_list(CensusRecord.Gender.choices),
            'migration_direction': _choice_list(CensusRecord.MigrationDirection.choices),
        },
    })


@csrf_exempt
@require_http_methods(['GET', 'POST'])
def mobile_census_records(request):
    if not _mobile_api_authorized(request):
        return _mobile_api_forbidden()

    if request.method == 'GET':
        updated_since = _datetime_value(request.GET, 'updated_since')
        updated_before = _datetime_value(request.GET, 'updated_before') or timezone.now()
        default_limit = getattr(settings, 'ANDROID_SYNC_PAGE_SIZE', 500)
        try:
            requested_limit = int(request.GET.get('limit', default_limit))
        except (TypeError, ValueError):
            requested_limit = default_limit
        limit = min(max(requested_limit, 1), 1000)
        try:
            page = max(int(request.GET.get('page', 1)), 1)
        except (TypeError, ValueError):
            page = 1
        records = CensusRecord.objects.select_related('ward_ref').order_by('updated_at', 'id')
        if updated_since:
            records = records.filter(updated_at__gt=updated_since)
        records = records.filter(updated_at__lte=updated_before)
        count = records.count()
        offset = (page - 1) * limit
        page_records = list(records[offset:offset + limit])
        next_page = page + 1 if offset + len(page_records) < count else None
        return JsonResponse({
            'count': count,
            'page': page,
            'page_size': limit,
            'next_page': next_page,
            'sync_cursor': updated_before.isoformat(),
            'records': [_serialize_census_record(record) for record in page_records],
        })

    payload = _json_payload(request)
    if payload is None:
        return JsonResponse({'detail': 'Invalid JSON payload.'}, status=400)

    incoming_records = payload.get('records') if isinstance(payload, dict) and 'records' in payload else payload
    if isinstance(incoming_records, dict):
        incoming_records = [incoming_records]
    if not isinstance(incoming_records, list):
        return JsonResponse({'detail': 'Payload must be a record object or a records list.'}, status=400)

    results = []
    created_count = 0
    updated_count = 0
    error_count = 0
    conflict_count = 0
    for index, record_data in enumerate(incoming_records):
        if not isinstance(record_data, dict):
            error_count += 1
            results.append({'index': index, 'status': 'error', 'error': 'Record must be an object.'})
            continue

        record, created, error, is_conflict = _upsert_census_record(record_data, request)
        if error:
            error_count += 1
            if is_conflict:
                conflict_count += 1
            results.append({
                'index': index,
                'status': 'conflict' if is_conflict else 'error',
                'id': record.id if record else None,
                'external_id': record.external_id if record else None,
                'updated_at': record.updated_at.isoformat() if record else None,
                'error': error,
            })
            continue

        if created:
            created_count += 1
        else:
            updated_count += 1
        results.append({
            'index': index,
            'status': 'created' if created else 'updated',
            'id': record.id,
            'external_id': record.external_id,
            'updated_at': record.updated_at.isoformat(),
        })

    status_code = 400 if error_count and not (created_count or updated_count or conflict_count) else 200
    return JsonResponse({
        'created': created_count,
        'updated': updated_count,
        'errors': error_count,
        'results': results,
    }, status=status_code)


def _require_superuser(request):
    if not request.user.is_authenticated:
        return redirect(f'/system-admin/login/?next={request.get_full_path()}')
    if not request.user.is_active or not request.user.is_superuser:
        raise PermissionDenied('Only superusers can access the system admin analytics portal.')
    return None


def system_admin_login(request):
    next_url = request.GET.get('next') or request.POST.get('next') or '/system-admin/'
    if request.user.is_authenticated and request.user.is_superuser:
        return redirect(next_url)
    if request.method == 'POST':
        form = SystemAdminLoginForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            messages.success(request, 'System administrator signed in.')
            return redirect(next_url)
    else:
        form = SystemAdminLoginForm(request)
    return render(request, 'members/system_admin_login.html', {'form': form, 'next': next_url})


@require_POST
def system_admin_logout(request):
    logout(request)
    messages.success(request, 'System administrator signed out.')
    return redirect('system_admin_login')


def system_admin_dashboard(request):
    denied_response = _require_superuser(request)
    if denied_response:
        return denied_response
    context = summarize_analytics(request.GET)
    ai_report, ai_report_created = ensure_generated_analytics_report(request.GET, request.user, context)
    context.update({
        'title': 'System admin analytics',
        'ai_report': ai_report,
        'ai_report_created': ai_report_created,
        'ai_report_versions': generated_report_versions(context['filters']),
    })
    return render(request, 'members/system_admin_dashboard.html', context)


@require_POST
def system_admin_generate_report(request):
    denied_response = _require_superuser(request)
    if denied_response:
        return denied_response
    context = summarize_analytics(request.GET)
    ai_report, ai_report_created = ensure_generated_analytics_report(request.GET, request.user, context)
    if 'application/json' in request.headers.get('Accept', '') or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'created': ai_report_created,
            'version_number': ai_report.version_number,
            'data_signature': ai_report.data_signature,
            'generated_at': ai_report.generated_at.isoformat(),
            'summary': ai_report.ai_summary,
            'recommendations': ai_report.ai_recommendations,
        })
    if ai_report_created:
        messages.success(request, f'AI analytics report v{ai_report.version_number} generated from the latest data.')
    else:
        messages.info(request, f'AI analytics report v{ai_report.version_number} is already current for the latest data.')
    redirect_url = reverse('system_admin_dashboard')
    if context['filter_querystring']:
        redirect_url = f'{redirect_url}?{context["filter_querystring"]}'
    return redirect(redirect_url)


@require_POST
def system_admin_add_knowledge(request):
    denied_response = _require_superuser(request)
    if denied_response:
        return denied_response
    title = _string_value(request.POST, 'title')
    content = _string_value(request.POST, 'content')
    category = _valid_choice(
        _string_value(request.POST, 'category', default=AIKnowledgeSource.Category.ADMIN_INSTRUCTION),
        AIKnowledgeSource.Category.choices,
        AIKnowledgeSource.Category.ADMIN_INSTRUCTION,
    )
    if not title or not content:
        messages.error(request, 'Knowledge title and content are required.')
    else:
        AIKnowledgeSource.objects.create(
            title=title,
            category=category,
            content=content,
            tags=_string_value(request.POST, 'tags'),
            status=AIKnowledgeSource.Status.APPROVED,
            is_active=True,
            priority=50,
            created_by=request.user,
            approved_by=request.user,
            approved_at=timezone.now(),
        )
        messages.success(request, 'Approved AI knowledge record added. The next AI report will use the updated learning data.')
    redirect_url = reverse('system_admin_dashboard')
    querystring = request.GET.urlencode()
    if querystring:
        redirect_url = f'{redirect_url}?{querystring}'
    return redirect(redirect_url)


@require_POST
def system_admin_prepare_training_batch(request):
    denied_response = _require_superuser(request)
    if denied_response:
        return denied_response
    batch, created = prepare_ai_training_batch(
        user=request.user,
        notes=_string_value(request.POST, 'notes'),
    )
    if not batch:
        messages.info(request, 'No approved knowledge or feedback records are ready for a training batch yet.')
    elif created:
        messages.success(request, f'AI training batch prepared with {batch.source_feedback_count} feedback records and {batch.source_knowledge_count} knowledge sources.')
    else:
        messages.info(request, 'The current approved learning data already has a prepared training batch.')
    redirect_url = reverse('system_admin_dashboard')
    querystring = request.GET.urlencode()
    if querystring:
        redirect_url = f'{redirect_url}?{querystring}'
    return redirect(redirect_url)


def system_admin_export(request, export_format):
    denied_response = _require_superuser(request)
    if denied_response:
        return denied_response
    context = summarize_analytics(request.GET)
    ai_report, _ = ensure_generated_analytics_report(request.GET, request.user, context)
    context['ai_report'] = ai_report
    export_format = export_format.lower()
    filename_base = timezone.now().strftime(f'tebi-system-admin-analytics-v{ai_report.version_number}-%Y%m%d-%H%M')
    if export_format == 'xlsx':
        content = build_xlsx_report(context)
        response = HttpResponse(content, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="{filename_base}.xlsx"'
        response['X-Analytics-Report-Version'] = str(ai_report.version_number)
        response['X-Analytics-Data-Signature'] = ai_report.data_signature
        return response
    if export_format == 'docx':
        content = build_docx_report(context)
        response = HttpResponse(content, content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
        response['Content-Disposition'] = f'attachment; filename="{filename_base}.docx"'
        response['X-Analytics-Report-Version'] = str(ai_report.version_number)
        response['X-Analytics-Data-Signature'] = ai_report.data_signature
        return response
    if export_format == 'pdf':
        content = build_pdf_report(context)
        response = HttpResponse(content, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{filename_base}.pdf"'
        response['X-Analytics-Report-Version'] = str(ai_report.version_number)
        response['X-Analytics-Data-Signature'] = ai_report.data_signature
        return response
    if export_format in {'ipynb', 'jupyter'}:
        content = build_ipynb_report(context)
        response = HttpResponse(content, content_type='application/x-ipynb+json')
        response['Content-Disposition'] = f'attachment; filename="{filename_base}.ipynb"'
        response['X-Analytics-Report-Version'] = str(ai_report.version_number)
        response['X-Analytics-Data-Signature'] = ai_report.data_signature
        return response
    return JsonResponse({'detail': 'Unsupported export format.'}, status=404)


@require_POST
def system_admin_assistant(request):
    denied_response = _require_superuser(request)
    if denied_response:
        return denied_response
    payload = _json_payload(request)
    if payload is None:
        return JsonResponse({'detail': 'Invalid JSON payload.'}, status=400)
    question = payload.get('question', '')
    filters = payload.get('filters') or {}
    context = summarize_analytics(filters)
    answer = assistant_answer(question, context)
    knowledge_sources = retrieve_ai_knowledge(question)
    return JsonResponse({
        'answer': answer,
        'knowledge_sources': knowledge_sources,
        'learning_summary': ai_learning_summary(),
        'summary': {
            'total_records': context['summary']['total_records'],
            'migration_in_total': context['summary']['migration_in_total'],
            'migration_out_total': context['summary']['migration_out_total'],
            'missing_age_total': context['summary']['missing_age_total'],
            'missing_ward_total': context['summary']['missing_ward_total'],
        },
    })


@require_POST
def system_admin_assistant_feedback(request):
    denied_response = _require_superuser(request)
    if denied_response:
        return denied_response
    payload = _json_payload(request)
    if payload is None:
        return JsonResponse({'detail': 'Invalid JSON payload.'}, status=400)
    rating = payload.get('rating', '')
    valid_ratings = {value for value, _ in AIAssistantFeedback.Rating.choices}
    if rating not in valid_ratings:
        return JsonResponse({'detail': 'Invalid feedback rating.'}, status=400)
    feedback = record_ai_assistant_feedback(
        question=payload.get('question', ''),
        answer=payload.get('answer', ''),
        rating=rating,
        corrected_answer=payload.get('corrected_answer', ''),
        filters=payload.get('filters') or {},
        retrieved_context=payload.get('knowledge_sources') or [],
        summary_snapshot=payload.get('summary') or {},
        user=request.user,
    )
    return JsonResponse({
        'feedback_id': feedback.id,
        'learning_status': feedback.get_learning_status_display(),
        'learning_summary': ai_learning_summary(),
    })
