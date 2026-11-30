import hashlib
import io
import json
import re
import textwrap
import zipfile
from datetime import datetime
from html import escape as html_escape
from urllib.parse import urlencode

from docx import Document as WordDocument
from docx.shared import Inches
from openpyxl import Workbook
from openpyxl.chart import BarChart, PieChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw, ImageFont
from reportlab.graphics.charts.barcharts import HorizontalBarChart
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from django.db import IntegrityError
from django.utils import timezone

from .models import AIAssistantFeedback, AIKnowledgeSource, AITrainingBatch, AnalyticsReportVersion, CensusRecord, Profile, Ward


AGE_BUCKETS = [
    ('under_15', 'Under 15'),
    ('15_24', '15-24'),
    ('25_34', '25-34'),
    ('35_44', '35-44'),
    ('45_59', '45-59'),
    ('60_plus', '60+'),
    ('unknown', 'Unknown age'),
]

IN_MIGRATION_DIRECTIONS = {CensusRecord.MigrationDirection.INTO_TEBI}
OUT_MIGRATION_DIRECTIONS = {
    CensusRecord.MigrationDirection.OUT_OF_TEBI,
    CensusRecord.MigrationDirection.AWAY_IN_PNG,
    CensusRecord.MigrationDirection.OVERSEAS,
}

ANALYTICS_REPORT_ENGINE_VERSION = '2026-07-19-ai-report-v1'
AI_LEARNING_ENGINE_VERSION = '2026-07-19-ai-learning-v1'


def calculate_age(date_of_birth, today=None):
    if not date_of_birth:
        return None
    today = today or timezone.localdate()
    return today.year - date_of_birth.year - ((today.month, today.day) < (date_of_birth.month, date_of_birth.day))


def age_bucket_for(date_of_birth, today=None):
    age = calculate_age(date_of_birth, today)
    if age is None:
        return 'unknown'
    if age < 15:
        return 'under_15'
    if age <= 24:
        return '15_24'
    if age <= 34:
        return '25_34'
    if age <= 44:
        return '35_44'
    if age <= 59:
        return '45_59'
    return '60_plus'


def parse_filters(params):
    return {
        'ward': params.get('ward', '').strip(),
        'age_bucket': params.get('age_bucket', '').strip(),
        'gender': params.get('gender', '').strip(),
        'migration_direction': params.get('migration_direction', '').strip(),
        'collection_source': params.get('collection_source', '').strip(),
        'origin_province': params.get('origin_province', '').strip(),
        'current_province': params.get('current_province', '').strip(),
        'origin_country': params.get('origin_country', '').strip(),
        'current_country': params.get('current_country', '').strip(),
    }


def filter_records(filters):
    records = CensusRecord.objects.select_related('ward_ref').order_by('ward_ref__code', 'last_name', 'first_name')
    if filters.get('ward'):
        records = records.filter(ward_ref_id=filters['ward'])
    if filters.get('gender'):
        records = records.filter(gender=filters['gender'])
    if filters.get('migration_direction'):
        records = records.filter(migration_direction=filters['migration_direction'])
    if filters.get('collection_source'):
        records = records.filter(collection_source=filters['collection_source'])
    if filters.get('origin_province'):
        records = records.filter(origin_province=filters['origin_province'])
    if filters.get('current_province'):
        records = records.filter(current_province=filters['current_province'])
    if filters.get('origin_country'):
        records = records.filter(origin_country=filters['origin_country'])
    if filters.get('current_country'):
        records = records.filter(current_country=filters['current_country'])
    return records


def filter_records_with_age(records, age_bucket):
    if not age_bucket:
        return list(records)
    today = timezone.localdate()
    return [record for record in records if age_bucket_for(record.date_of_birth, today) == age_bucket]


def add_bar_metrics(rows, total_key='total'):
    max_total = max([row[total_key] for row in rows] or [0])
    grand_total = sum(row[total_key] for row in rows)
    for row in rows:
        row['bar_percent'] = round((row[total_key] / max_total) * 100, 1) if max_total else 0
        row['share_percent'] = round((row[total_key] / grand_total) * 100, 1) if grand_total else 0
    return rows


def place_summary(*parts):
    return ', '.join(part for part in parts if part) or 'Unspecified'


def count_rows(items, key_func, labels=None):
    labels = labels or {}
    counts = {}
    for item in items:
        key = key_func(item) or ''
        counts[key] = counts.get(key, 0) + 1
    rows = [
        {'key': key, 'label': labels.get(key, key or 'Unspecified'), 'total': total}
        for key, total in counts.items()
    ]
    rows.sort(key=lambda row: (-row['total'], row['label']))
    return add_bar_metrics(rows)


def tokenize_text(value):
    return {token for token in re.findall(r'[a-z0-9]{3,}', (value or '').lower())}


def excerpt_text(value, limit=280):
    text = re.sub(r'\s+', ' ', (value or '').strip())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(' ', 1)[0] + '...'


def ai_learning_summary():
    positive_ratings = [AIAssistantFeedback.Rating.CORRECT, AIAssistantFeedback.Rating.CORRECTED]
    rated_total = AIAssistantFeedback.objects.count()
    positive_total = AIAssistantFeedback.objects.filter(rating__in=positive_ratings).count()
    negative_total = AIAssistantFeedback.objects.filter(
        rating__in=[AIAssistantFeedback.Rating.WRONG, AIAssistantFeedback.Rating.NEEDS_IMPROVEMENT],
    ).count()
    approved_statuses = [
        AIAssistantFeedback.LearningStatus.APPROVED,
        AIAssistantFeedback.LearningStatus.BATCHED,
        AIAssistantFeedback.LearningStatus.TRAINED,
    ]
    latest_batch = AITrainingBatch.objects.order_by('-prepared_at').first()
    return {
        'knowledge_total': AIKnowledgeSource.objects.filter(is_active=True).count(),
        'approved_knowledge_total': AIKnowledgeSource.objects.filter(is_active=True, status=AIKnowledgeSource.Status.APPROVED).count(),
        'feedback_total': rated_total,
        'positive_feedback_total': positive_total,
        'negative_feedback_total': negative_total,
        'pending_feedback_total': AIAssistantFeedback.objects.filter(learning_status=AIAssistantFeedback.LearningStatus.PENDING_REVIEW).count(),
        'approved_learning_total': AIAssistantFeedback.objects.filter(learning_status__in=approved_statuses).count(),
        'training_batch_total': AITrainingBatch.objects.count(),
        'ready_training_batch_total': AITrainingBatch.objects.filter(status=AITrainingBatch.Status.READY).count(),
        'accuracy_score': round((positive_total / rated_total) * 100, 1) if rated_total else None,
        'latest_training_batch': latest_batch,
    }


def retrieve_ai_knowledge(question, limit=4):
    tokens = tokenize_text(question)
    sources = AIKnowledgeSource.objects.filter(
        is_active=True,
        status=AIKnowledgeSource.Status.APPROVED,
    ).order_by('priority', '-updated_at', 'title')
    matches = []
    for source in sources:
        corpus = f'{source.title} {source.category} {source.tags} {source.content}'.lower()
        score = sum(3 if token in source.title.lower() else 1 for token in tokens if token in corpus)
        if score or not tokens:
            matches.append({
                'id': source.id,
                'title': source.title,
                'category': source.get_category_display(),
                'score': score,
                'excerpt': excerpt_text(source.content),
                'updated_at': source.updated_at.isoformat() if source.updated_at else '',
                'content_hash': source.content_hash,
            })
    matches.sort(key=lambda item: (-item['score'], item['title']))
    return matches[:limit]


def retrieve_ai_feedback_examples(question, limit=3):
    tokens = tokenize_text(question)
    approved_statuses = [
        AIAssistantFeedback.LearningStatus.APPROVED,
        AIAssistantFeedback.LearningStatus.BATCHED,
        AIAssistantFeedback.LearningStatus.TRAINED,
    ]
    rows = AIAssistantFeedback.objects.filter(learning_status__in=approved_statuses).order_by('-updated_at')
    examples = []
    for row in rows:
        corpus = f'{row.question} {row.assistant_answer} {row.corrected_answer}'.lower()
        score = sum(1 for token in tokens if token in corpus)
        if score or not tokens:
            examples.append({
                'id': row.id,
                'rating': row.get_rating_display(),
                'question': excerpt_text(row.question, 140),
                'answer': excerpt_text(row.training_answer, 220),
                'score': score,
            })
    examples.sort(key=lambda item: (-item['score'], item['id']))
    return examples[:limit]


def recent_ai_knowledge_sources(limit=6):
    return AIKnowledgeSource.objects.filter(is_active=True).order_by('-updated_at')[:limit]


def recent_ai_feedback(limit=6):
    return AIAssistantFeedback.objects.order_by('-created_at')[:limit]


def recent_training_batches(limit=5):
    return AITrainingBatch.objects.order_by('-prepared_at')[:limit]


def summarize_analytics(params=None):
    params = params or {}
    filters = parse_filters(params)
    base_records = filter_records(filters)
    records = filter_records_with_age(base_records, filters.get('age_bucket'))
    total_records = len(records)
    migration_labels = dict(CensusRecord.MigrationDirection.choices)
    gender_labels = dict(CensusRecord.Gender.choices)
    source_labels = dict(CensusRecord.CollectionSource.choices)

    census_by_ward = {}
    account_by_ward = {ward.id: ward.members.count() for ward in Ward.objects.filter(is_active=True)}
    for record in records:
        if record.ward_ref_id:
            census_by_ward[record.ward_ref_id] = census_by_ward.get(record.ward_ref_id, 0) + 1
    ward_rows = [
        {
            'id': ward.id,
            'label': f'{ward.code:02d}. {ward.name}',
            'code': ward.code,
            'name': ward.name,
            'census_total': census_by_ward.get(ward.id, 0),
            'account_total': account_by_ward.get(ward.id, 0),
        }
        for ward in Ward.objects.filter(is_active=True).order_by('code')
    ]
    ward_census_chart_rows = add_bar_metrics([row.copy() for row in ward_rows], 'census_total')
    ward_account_chart_rows = add_bar_metrics([row.copy() for row in ward_rows], 'account_total')

    age_rows = []
    for key, label in AGE_BUCKETS:
        total = sum(1 for record in records if age_bucket_for(record.date_of_birth) == key)
        age_rows.append({'key': key, 'label': label, 'total': total})
    age_rows = add_bar_metrics(age_rows)

    migration_rows = count_rows(records, lambda record: record.migration_direction, migration_labels)
    gender_rows = count_rows(records, lambda record: record.gender, gender_labels)
    source_rows = count_rows(records, lambda record: record.collection_source, source_labels)
    current_location_rows = count_rows(
        records,
        lambda record: place_summary(record.current_llg, record.current_district, record.current_province, record.current_country),
    )[:25]
    origin_location_rows = count_rows(
        records,
        lambda record: place_summary(record.origin_llg, record.origin_district, record.origin_province, record.origin_country),
    )[:25]

    migration_in_total = sum(1 for record in records if record.migration_direction in IN_MIGRATION_DIRECTIONS)
    migration_out_total = sum(1 for record in records if record.migration_direction in OUT_MIGRATION_DIRECTIONS)
    resident_total = sum(1 for record in records if record.migration_direction == CensusRecord.MigrationDirection.RESIDENT_TEBI)
    within_total = sum(1 for record in records if record.migration_direction == CensusRecord.MigrationDirection.WITHIN_TEBI)
    unknown_migration_total = sum(1 for record in records if record.migration_direction == CensusRecord.MigrationDirection.UNKNOWN)
    migration_in_out_rows = add_bar_metrics([
        {'key': 'in', 'label': 'Moved into Tebi LLG', 'total': migration_in_total},
        {'key': 'out', 'label': 'Moved out / living away', 'total': migration_out_total},
        {'key': 'resident', 'label': 'Resident in Tebi LLG', 'total': resident_total},
        {'key': 'within', 'label': 'Moved within Tebi LLG', 'total': within_total},
        {'key': 'unknown', 'label': 'Unknown movement', 'total': unknown_migration_total},
    ])

    missing_age_total = sum(1 for record in records if not record.date_of_birth)
    missing_ward_total = sum(1 for record in records if not record.ward_ref_id)
    latest_sync_record = next((record for record in sorted(records, key=lambda item: item.synced_at or datetime.min.replace(tzinfo=timezone.get_current_timezone()), reverse=True) if record.synced_at), None)
    top_ward = max(ward_rows, key=lambda row: row['census_total'], default=None)
    top_age = max(age_rows, key=lambda row: row['total'], default=None)
    top_current = max(current_location_rows, key=lambda row: row['total'], default=None)
    top_origin = max(origin_location_rows, key=lambda row: row['total'], default=None)

    record_rows = [
        {
            'name': record.full_name,
            'ward': record.ward_name,
            'age': calculate_age(record.date_of_birth),
            'gender': gender_labels.get(record.gender, record.gender),
            'migration': migration_labels.get(record.migration_direction, record.migration_direction),
            'origin': place_summary(record.origin_ward_or_place, record.origin_llg, record.origin_district, record.origin_province, record.origin_country),
            'current': place_summary(record.current_ward_or_place, record.current_llg, record.current_district, record.current_province, record.current_country),
            'source': source_labels.get(record.collection_source, record.collection_source),
            'synced_at': record.synced_at,
        }
        for record in records[:250]
    ]

    summary = {
        'total_records': total_records,
        'mobile_records': sum(1 for record in records if record.collection_source == CensusRecord.CollectionSource.ANDROID),
        'member_accounts': Profile.objects.count(),
        'migration_in_total': migration_in_total,
        'migration_out_total': migration_out_total,
        'missing_age_total': missing_age_total,
        'missing_ward_total': missing_ward_total,
        'latest_sync': latest_sync_record.synced_at if latest_sync_record else None,
        'top_ward': top_ward,
        'top_age': top_age,
        'top_current': top_current,
        'top_origin': top_origin,
    }
    analysis_points = build_analysis_points(summary, total_records)
    querystring = urlencode({key: value for key, value in filters.items() if value})

    return {
        'filters': filters,
        'filter_querystring': querystring,
        'summary': summary,
        'analysis_points': analysis_points,
        'learning_summary': ai_learning_summary(),
        'knowledge_sources': recent_ai_knowledge_sources(),
        'recent_ai_feedback': recent_ai_feedback(),
        'training_batches': recent_training_batches(),
        'knowledge_categories': AIKnowledgeSource.Category.choices,
        'ward_rows': ward_rows,
        'ward_census_chart_rows': ward_census_chart_rows,
        'ward_account_chart_rows': ward_account_chart_rows,
        'age_rows': age_rows,
        'migration_rows': migration_rows,
        'migration_in_out_rows': migration_in_out_rows,
        'gender_rows': gender_rows,
        'source_rows': source_rows,
        'current_location_rows': current_location_rows,
        'origin_location_rows': origin_location_rows,
        'record_rows': record_rows,
        'choices': build_filter_choices(),
        'chart_payload': {
            'ward': [{'label': row['label'], 'value': row['census_total']} for row in ward_census_chart_rows],
            'age': [{'label': row['label'], 'value': row['total']} for row in age_rows],
            'migration': [{'label': row['label'], 'value': row['total']} for row in migration_in_out_rows],
            'current': [{'label': row['label'], 'value': row['total']} for row in current_location_rows[:8]],
        },
    }


def build_filter_choices():
    return {
        'wards': Ward.objects.filter(is_active=True).order_by('code'),
        'age_buckets': AGE_BUCKETS,
        'genders': CensusRecord.Gender.choices,
        'migration_directions': CensusRecord.MigrationDirection.choices,
        'collection_sources': CensusRecord.CollectionSource.choices,
        'origin_provinces': list(CensusRecord.objects.exclude(origin_province='').order_by('origin_province').values_list('origin_province', flat=True).distinct()),
        'current_provinces': list(CensusRecord.objects.exclude(current_province='').order_by('current_province').values_list('current_province', flat=True).distinct()),
        'origin_countries': list(CensusRecord.objects.exclude(origin_country='').order_by('origin_country').values_list('origin_country', flat=True).distinct()),
        'current_countries': list(CensusRecord.objects.exclude(current_country='').order_by('current_country').values_list('current_country', flat=True).distinct()),
    }


def build_analysis_points(summary, total_records):
    if not total_records:
        return [
            'No census records match the current filters.',
            'Start by syncing Android census records or clearing restrictive filters.',
        ]
    points = []
    top_ward = summary.get('top_ward')
    if top_ward and top_ward['census_total']:
        points.append(f"Highest ward count: {top_ward['label']} with {top_ward['census_total']} census records.")
    top_age = summary.get('top_age')
    if top_age and top_age['total']:
        points.append(f"Largest age group: {top_age['label']} with {top_age['total']} people.")
    points.append(f"Migration movement: {summary['migration_in_total']} moved into Tebi LLG and {summary['migration_out_total']} are recorded as moved out or living away.")
    top_current = summary.get('top_current')
    if top_current and top_current['total']:
        points.append(f"Most common current location: {top_current['label']} with {top_current['total']} records.")
    if summary['missing_age_total']:
        points.append(f"Data quality warning: {summary['missing_age_total']} records do not have a date of birth, so age analysis is incomplete.")
    if summary['missing_ward_total']:
        points.append(f"Data quality warning: {summary['missing_ward_total']} records are not linked to a Tebi LLG ward.")
    if not points:
        points.append('The filtered data is balanced across available categories.')
    return points


def assistant_answer(question, context):
    question_text = (question or '').strip()
    lower = question_text.lower()
    summary = context['summary']
    knowledge_matches = retrieve_ai_knowledge(question_text)
    feedback_examples = retrieve_ai_feedback_examples(question_text)
    lines = []
    if not summary['total_records']:
        lines.append('No census records match the current filters. Clear filters or sync Android records before analysis.')
    elif any(word in lower for word in ['age', 'young', 'youth', 'old']):
        rows = [row for row in context['age_rows'] if row['total']]
        lines.append('Age distribution for the current filter:')
        lines.extend(f"- {row['label']}: {row['total']} ({row['share_percent']}%)" for row in rows)
    elif any(word in lower for word in ['ward', 'village']):
        rows = [row for row in context['ward_census_chart_rows'] if row['census_total']]
        lines.append('Ward distribution for the current filter:')
        lines.extend(f"- {row['label']}: {row['census_total']} census records" for row in rows[:8])
    elif any(word in lower for word in ['migration', 'migrate', 'moved', 'move', 'in', 'out']):
        lines.append('Migration movement for the current filter:')
        lines.extend(f"- {row['label']}: {row['total']} ({row['share_percent']}%)" for row in context['migration_in_out_rows'])
    elif any(word in lower for word in ['where', 'location', 'province', 'current']):
        rows = [row for row in context['current_location_rows'] if row['total']]
        lines.append('Current location concentration:')
        lines.extend(f"- {row['label']}: {row['total']} ({row['share_percent']}%)" for row in rows[:8])
    elif any(word in lower for word in ['export', 'excel', 'pdf', 'word', 'report']):
        lines.append('Use the export buttons at the top of the dashboard to download the currently filtered report as Excel, PDF, or MS Word.')
    else:
        lines.append('Filtered data analysis:')
        lines.extend(f"- {point}" for point in context['analysis_points'])
    if knowledge_matches:
        lines.append('')
        lines.append('Trusted knowledge used:')
        lines.extend(f"- {item['title']} ({item['category']}): {item['excerpt']}" for item in knowledge_matches)
    if feedback_examples:
        lines.append('')
        lines.append('Approved learning examples considered:')
        lines.extend(f"- {item['rating']}: {item['answer']}" for item in feedback_examples)
    return '\n'.join(lines)


def _json_default(value):
    if hasattr(value, 'isoformat'):
        return value.isoformat()
    return str(value)


def cleaned_report_filters(params=None):
    return {key: value for key, value in parse_filters(params or {}).items() if value}


def _hash_payload(payload):
    encoded = json.dumps(payload, sort_keys=True, default=_json_default, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def report_filter_signature(filters):
    return _hash_payload(filters or {})


def analytics_data_signature(filters):
    record_versions = [
        [
            record.id,
            _json_default(record.updated_at),
            _json_default(record.synced_at) if record.synced_at else '',
            record.ward_ref_id,
            record.migration_direction,
            record.collection_source,
            record.origin_country,
            record.origin_province,
            record.origin_district,
            record.origin_llg,
            record.origin_ward_or_place,
            record.current_country,
            record.current_province,
            record.current_district,
            record.current_llg,
            record.current_ward_or_place,
        ]
        for record in CensusRecord.objects.order_by('id')
    ]
    profile_versions = [
        [
            profile.id,
            profile.user_id,
            profile.ward_ref_id,
            profile.role,
            profile.account_created_scope,
            profile.account_created_country,
            profile.account_created_province,
            profile.account_created_district,
            profile.account_created_llg,
            profile.account_created_place,
            profile.account_created_source,
            _json_default(profile.created_at),
            _json_default(profile.user.date_joined),
            profile.user.is_active,
            profile.user.is_staff,
            profile.user.is_superuser,
        ]
        for profile in Profile.objects.select_related('user').order_by('id')
    ]
    ward_versions = [
        [ward.id, ward.code, ward.name, ward.slug, ward.is_active]
        for ward in Ward.objects.order_by('id')
    ]
    knowledge_versions = [
        [
            source.id,
            source.category,
            source.status,
            source.is_active,
            source.priority,
            source.content_hash,
            _json_default(source.updated_at),
        ]
        for source in AIKnowledgeSource.objects.order_by('id')
    ]
    feedback_versions = [
        [
            feedback.id,
            feedback.rating,
            feedback.learning_status,
            _json_default(feedback.updated_at),
        ]
        for feedback in AIAssistantFeedback.objects.order_by('id')
    ]
    training_versions = [
        [
            batch.id,
            batch.status,
            batch.data_signature,
            batch.source_feedback_count,
            batch.source_knowledge_count,
            _json_default(batch.prepared_at),
            _json_default(batch.trained_at) if batch.trained_at else '',
        ]
        for batch in AITrainingBatch.objects.order_by('id')
    ]
    return _hash_payload({
        'engine': ANALYTICS_REPORT_ENGINE_VERSION,
        'learning_engine': AI_LEARNING_ENGINE_VERSION,
        'filters': filters or {},
        'report_date': timezone.localdate().isoformat(),
        'records': record_versions,
        'profiles': profile_versions,
        'wards': ward_versions,
        'ai_knowledge': knowledge_versions,
        'ai_feedback': feedback_versions,
        'ai_training_batches': training_versions,
    })


def build_ai_generated_report(context):
    summary = context['summary']
    learning = context.get('learning_summary') or ai_learning_summary()
    filters = cleaned_report_filters(context['filters'])
    filter_label = ', '.join(f'{key.replace("_", " ")}: {value}' for key, value in filters.items()) or 'all records'
    accuracy_label = f"{learning['accuracy_score']}%" if learning['accuracy_score'] is not None else 'not yet scored'
    overview = [
        f"AI generated report for {filter_label}.",
        f"Current snapshot has {summary['total_records']} census records, {summary['mobile_records']} Android synced records, and {summary['member_accounts']} member accounts.",
        f"Migration balance records {summary['migration_in_total']} people moved into Tebi LLG and {summary['migration_out_total']} people moved out or living away.",
        f"AI Learning Center has {learning['approved_knowledge_total']} approved knowledge sources, {learning['approved_learning_total']} approved learning records, and an accuracy score of {accuracy_label}.",
    ]
    if summary['latest_sync']:
        overview.append(f"Latest Android mobile sync was {summary['latest_sync'].strftime('%Y-%m-%d %H:%M')}.")
    else:
        overview.append('No Android mobile sync timestamp is available yet.')

    recommendations = []
    if not summary['total_records']:
        recommendations.append('Sync Android census records before using this dashboard for ward or migration decisions.')
    if summary['missing_age_total']:
        recommendations.append(f"Collect date of birth for {summary['missing_age_total']} records so age distribution is complete.")
    if summary['missing_ward_total']:
        recommendations.append(f"Link {summary['missing_ward_total']} records to a Tebi LLG ward to improve ward distribution reporting.")
    if summary['migration_out_total'] > summary['migration_in_total']:
        recommendations.append('Review migration-out locations and prioritize follow-up with Tebi people living elsewhere in PNG or overseas.')
    if summary.get('top_ward') and summary['top_ward']['census_total']:
        recommendations.append(f"Use {summary['top_ward']['label']} as the first ward validation checkpoint because it currently has the highest census count.")
    if not learning['approved_knowledge_total']:
        recommendations.append('Add approved AI knowledge records for ward policies, migration rules, donation instructions, and Android sync procedures.')
    if learning['pending_feedback_total']:
        recommendations.append(f"Review {learning['pending_feedback_total']} pending AI feedback records so corrected answers can improve future assistant responses.")
    if not recommendations:
        recommendations.append('No immediate data-quality issue was detected in the current filter. Continue routine Android sync and ward validation.')

    narrative = '\n'.join(overview + [''] + context['analysis_points'])
    return {
        'summary': narrative,
        'recommendations': recommendations,
    }


def report_summary_snapshot(context):
    summary = context['summary']
    return {
        'total_records': summary['total_records'],
        'mobile_records': summary['mobile_records'],
        'member_accounts': summary['member_accounts'],
        'migration_in_total': summary['migration_in_total'],
        'migration_out_total': summary['migration_out_total'],
        'missing_age_total': summary['missing_age_total'],
        'missing_ward_total': summary['missing_ward_total'],
        'latest_sync': summary['latest_sync'].isoformat() if summary['latest_sync'] else None,
        'top_ward': summary['top_ward']['label'] if summary.get('top_ward') else '',
        'top_age': summary['top_age']['label'] if summary.get('top_age') else '',
        'top_current': summary['top_current']['label'] if summary.get('top_current') else '',
        'analysis_points': context['analysis_points'],
    }


def ensure_generated_analytics_report(params=None, user=None, context=None):
    context = context or summarize_analytics(params)
    filters = cleaned_report_filters(context['filters'])
    filter_signature = report_filter_signature(filters)
    data_signature = analytics_data_signature(filters)
    existing = AnalyticsReportVersion.objects.filter(
        filter_signature=filter_signature,
        data_signature=data_signature,
    ).first()
    if existing:
        return existing, False

    latest = AnalyticsReportVersion.objects.filter(filter_signature=filter_signature).order_by('-version_number').first()
    ai_report = build_ai_generated_report(context)
    created_by = user if getattr(user, 'is_authenticated', False) else None
    try:
        report = AnalyticsReportVersion.objects.create(
            filter_signature=filter_signature,
            data_signature=data_signature,
            filter_querystring=context['filter_querystring'],
            filters=filters,
            version_number=(latest.version_number if latest else 0) + 1,
            ai_summary=ai_report['summary'],
            ai_recommendations=ai_report['recommendations'],
            summary_snapshot=report_summary_snapshot(context),
            generated_by=created_by,
        )
    except IntegrityError:
        report = AnalyticsReportVersion.objects.get(
            filter_signature=filter_signature,
            data_signature=data_signature,
        )
        return report, False
    return report, True


def feedback_learning_status_for(rating, corrected_answer='', auto_approve=True):
    if not auto_approve:
        return AIAssistantFeedback.LearningStatus.PENDING_REVIEW
    if rating in {AIAssistantFeedback.Rating.CORRECT, AIAssistantFeedback.Rating.CORRECTED}:
        return AIAssistantFeedback.LearningStatus.APPROVED
    if corrected_answer.strip():
        return AIAssistantFeedback.LearningStatus.APPROVED
    return AIAssistantFeedback.LearningStatus.PENDING_REVIEW


def record_ai_assistant_feedback(question, answer, rating, corrected_answer='', filters=None, retrieved_context=None, summary_snapshot=None, user=None):
    learning_status = feedback_learning_status_for(rating, corrected_answer, auto_approve=getattr(user, 'is_superuser', False))
    reviewer = user if learning_status == AIAssistantFeedback.LearningStatus.APPROVED else None
    feedback = AIAssistantFeedback.objects.create(
        question=(question or '').strip(),
        assistant_answer=(answer or '').strip(),
        rating=rating,
        corrected_answer=(corrected_answer or '').strip(),
        filters=filters or {},
        retrieved_context=retrieved_context or [],
        summary_snapshot=summary_snapshot or {},
        learning_status=learning_status,
        created_by=user if getattr(user, 'is_authenticated', False) else None,
        reviewed_by=reviewer,
        reviewed_at=timezone.now() if reviewer else None,
    )
    return feedback


def build_training_payload(feedback_rows, knowledge_rows):
    return {
        'engine': AI_LEARNING_ENGINE_VERSION,
        'purpose': 'Controlled Tebi LLG AI improvement batch. Review externally before any fine-tuning or model update.',
        'knowledge_sources': [
            {
                'id': source.id,
                'title': source.title,
                'category': source.get_category_display(),
                'content': source.content,
                'tags': source.tags,
                'content_hash': source.content_hash,
            }
            for source in knowledge_rows
        ],
        'feedback_examples': [
            {
                'id': feedback.id,
                'question': feedback.question,
                'assistant_answer': feedback.assistant_answer,
                'approved_answer': feedback.training_answer,
                'rating': feedback.get_rating_display(),
                'filters': feedback.filters,
                'summary_snapshot': feedback.summary_snapshot,
            }
            for feedback in feedback_rows
        ],
    }


def prepare_ai_training_batch(user=None, notes=''):
    feedback_rows = list(AIAssistantFeedback.objects.filter(
        learning_status=AIAssistantFeedback.LearningStatus.APPROVED,
    ).order_by('created_at'))
    knowledge_rows = list(AIKnowledgeSource.objects.filter(
        is_active=True,
        status=AIKnowledgeSource.Status.APPROVED,
    ).order_by('priority', 'title'))
    if not feedback_rows and not knowledge_rows:
        return None, False
    payload = build_training_payload(feedback_rows, knowledge_rows)
    data_signature = _hash_payload(payload)
    existing = AITrainingBatch.objects.filter(data_signature=data_signature).first()
    if existing:
        return existing, False
    batch = AITrainingBatch.objects.create(
        data_signature=data_signature,
        source_feedback_count=len(feedback_rows),
        source_knowledge_count=len(knowledge_rows),
        training_payload=payload,
        notes=notes,
        prepared_by=user if getattr(user, 'is_authenticated', False) else None,
        approved_by=user if getattr(user, 'is_superuser', False) else None,
        approved_at=timezone.now() if getattr(user, 'is_superuser', False) else None,
    )
    if feedback_rows:
        batch.feedback_records.set(feedback_rows)
        AIAssistantFeedback.objects.filter(id__in=[row.id for row in feedback_rows]).update(
            learning_status=AIAssistantFeedback.LearningStatus.BATCHED,
            reviewed_by_id=user.id if getattr(user, 'is_authenticated', False) else None,
            reviewed_at=timezone.now(),
        )
    if knowledge_rows:
        batch.knowledge_sources.set(knowledge_rows)
    return batch, True


def generated_report_versions(params=None, limit=6):
    filters = cleaned_report_filters(params or {})
    filter_signature = report_filter_signature(filters)
    return AnalyticsReportVersion.objects.filter(filter_signature=filter_signature).order_by('-version_number')[:limit]


def export_tables(context):
    summary = context['summary']
    tables = {
        'Summary': [
            ['Metric', 'Value'],
            ['Total census records', summary['total_records']],
            ['Synced from Android', summary['mobile_records']],
            ['Member accounts', summary['member_accounts']],
            ['Moved into Tebi LLG', summary['migration_in_total']],
            ['Moved out / living away', summary['migration_out_total']],
            ['Missing age records', summary['missing_age_total']],
            ['Missing ward records', summary['missing_ward_total']],
            ['Latest mobile sync', summary['latest_sync'].isoformat() if summary['latest_sync'] else 'None'],
        ],
        'Ward Distribution': [['Ward', 'Census records', 'Member accounts']] + [
            [row['label'], row['census_total'], row['account_total']] for row in context['ward_rows']
        ],
        'Age Distribution': [['Age group', 'Total', 'Share %']] + [
            [row['label'], row['total'], row['share_percent']] for row in context['age_rows']
        ],
        'Migration In Out': [['Movement', 'Total', 'Share %']] + [
            [row['label'], row['total'], row['share_percent']] for row in context['migration_in_out_rows']
        ],
        'Migration Direction': [['Migration direction', 'Total', 'Share %']] + [
            [row['label'], row['total'], row['share_percent']] for row in context['migration_rows']
        ],
        'Current Locations': [['Current location', 'Total', 'Share %']] + [
            [row['label'], row['total'], row['share_percent']] for row in context['current_location_rows']
        ],
        'Origin Locations': [['Origin location', 'Total', 'Share %']] + [
            [row['label'], row['total'], row['share_percent']] for row in context['origin_location_rows']
        ],
        'Records': [['Name', 'Ward', 'Age', 'Gender', 'Migration', 'Origin', 'Current', 'Source', 'Synced at']] + [
            [
                row['name'],
                row['ward'],
                row['age'] if row['age'] is not None else '',
                row['gender'],
                row['migration'],
                row['origin'],
                row['current'],
                row['source'],
                row['synced_at'].isoformat() if row['synced_at'] else '',
            ]
            for row in context['record_rows']
        ],
    }
    learning = context.get('learning_summary') or ai_learning_summary()
    tables['AI Learning Center'] = [
        ['Metric', 'Value'],
        ['Approved knowledge sources', learning['approved_knowledge_total']],
        ['Total knowledge sources', learning['knowledge_total']],
        ['Feedback records', learning['feedback_total']],
        ['Positive feedback', learning['positive_feedback_total']],
        ['Negative feedback', learning['negative_feedback_total']],
        ['Pending review', learning['pending_feedback_total']],
        ['Approved learning records', learning['approved_learning_total']],
        ['Training batches', learning['training_batch_total']],
        ['Accuracy score', f"{learning['accuracy_score']}%" if learning['accuracy_score'] is not None else 'Not yet scored'],
    ]
    tables['AI Knowledge Base'] = [['Title', 'Category', 'Status', 'Tags', 'Updated']] + [
        [
            source.title,
            source.get_category_display(),
            source.get_status_display(),
            source.tags,
            source.updated_at.isoformat() if source.updated_at else '',
        ]
        for source in AIKnowledgeSource.objects.order_by('priority', 'title')[:100]
    ]
    tables['AI Feedback'] = [['Question', 'Rating', 'Learning status', 'Corrected answer', 'Created']] + [
        [
            feedback.question,
            feedback.get_rating_display(),
            feedback.get_learning_status_display(),
            feedback.corrected_answer,
            feedback.created_at.isoformat() if feedback.created_at else '',
        ]
        for feedback in AIAssistantFeedback.objects.order_by('-created_at')[:100]
    ]
    tables['AI Training Batches'] = [['Title', 'Status', 'Feedback records', 'Knowledge sources', 'Prepared']] + [
        [
            batch.title,
            batch.get_status_display(),
            batch.source_feedback_count,
            batch.source_knowledge_count,
            batch.prepared_at.isoformat() if batch.prepared_at else '',
        ]
        for batch in AITrainingBatch.objects.order_by('-prepared_at')[:50]
    ]
    ai_report = context.get('ai_report')
    if ai_report:
        tables = {
            'AI Generated Report': [
                ['Metric', 'Value'],
                ['Version', f'v{ai_report.version_number}'],
                ['Generated at', ai_report.generated_at.isoformat()],
                ['Data fingerprint', ai_report.data_signature],
                ['Filters', ai_report.filter_querystring or 'All records'],
                ['AI summary', ai_report.ai_summary],
                ['Recommendations', '\n'.join(ai_report.ai_recommendations)],
            ],
            **tables,
        }
    return tables


def build_xlsx_report(context):
    sheets = export_tables(context)
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', _xlsx_content_types(len(sheets)))
        archive.writestr('_rels/.rels', _xlsx_root_rels())
        archive.writestr('xl/workbook.xml', _xlsx_workbook_xml(sheets.keys()))
        archive.writestr('xl/_rels/workbook.xml.rels', _xlsx_workbook_rels(len(sheets)))
        archive.writestr('xl/styles.xml', _xlsx_styles())
        for index, rows in enumerate(sheets.values(), start=1):
            archive.writestr(f'xl/worksheets/sheet{index}.xml', _xlsx_sheet_xml(rows))
    return output.getvalue()


def _xlsx_content_types(sheet_count):
    sheet_overrides = ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, sheet_count + 1))
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
{sheet_overrides}
</Types>'''


def _xlsx_root_rels():
    return '''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>'''


def _xlsx_workbook_xml(sheet_names):
    sheets = ''.join(f'<sheet name="{html_escape(_sheet_name(name))}" sheetId="{index}" r:id="rId{index}"/>' for index, name in enumerate(sheet_names, start=1))
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets>{sheets}</sheets>
</workbook>'''


def _xlsx_workbook_rels(sheet_count):
    rels = ''.join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, sheet_count + 1))
    rels += f'<Relationship Id="rId{sheet_count + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>'''


def _xlsx_styles():
    return '''<?xml version="1.0" encoding="UTF-8"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="1"><fill><patternFill patternType="none"/></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>
</styleSheet>'''


def _xlsx_sheet_xml(rows):
    row_xml = []
    for row_index, row in enumerate(rows, start=1):
        cells = []
        for col_index, value in enumerate(row, start=1):
            ref = f'{_excel_col(col_index)}{row_index}'
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{html_escape(str(value or ""))}</t></is></c>')
        row_xml.append(f'<row r="{row_index}">{"".join(cells)}</row>')
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<sheetData>{"".join(row_xml)}</sheetData>
</worksheet>'''


def _excel_col(index):
    letters = ''
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _sheet_name(name):
    cleaned = ''.join(char for char in name if char not in r'[]:*?/\\')
    return cleaned[:31] or 'Sheet'


def build_docx_report(context):
    tables = export_tables(context)
    paragraphs = ['Tebi LLG System Admin Analytics Report', f'Generated: {timezone.now().strftime("%Y-%m-%d %H:%M")}']
    paragraphs.extend(context['analysis_points'])
    document_body = ''.join(_docx_paragraph(text) for text in paragraphs)
    for title, rows in tables.items():
        document_body += _docx_paragraph(title)
        document_body += _docx_table(rows[:40])
    document_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body>{document_body}<w:sectPr/></w:body>
</w:document>'''
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', '''<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>''')
        archive.writestr('_rels/.rels', '''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>''')
        archive.writestr('word/document.xml', document_xml)
    return output.getvalue()


def _docx_paragraph(text):
    return f'<w:p><w:r><w:t>{html_escape(str(text))}</w:t></w:r></w:p>'


def _docx_table(rows):
    table_rows = []
    for row in rows:
        cells = ''.join(f'<w:tc><w:p><w:r><w:t>{html_escape(str(value if value is not None else ""))}</w:t></w:r></w:p></w:tc>' for value in row)
        table_rows.append(f'<w:tr>{cells}</w:tr>')
    return f'<w:tbl>{"".join(table_rows)}</w:tbl>'


def build_pdf_report(context):
    lines = ['Tebi LLG System Admin Analytics Report', f'Generated: {timezone.now().strftime("%Y-%m-%d %H:%M")}', '']
    lines.extend(context['analysis_points'])
    lines.append('')
    for title, rows in export_tables(context).items():
        lines.append(title)
        for row in rows[:18]:
            lines.append(' | '.join(str(value or '') for value in row))
        lines.append('')
    wrapped_lines = []
    for line in lines:
        wrapped_lines.extend(textwrap.wrap(line, width=96) or [''])
    pages = [wrapped_lines[index:index + 46] for index in range(0, len(wrapped_lines), 46)] or [[]]
    objects = {
        1: '<< /Type /Catalog /Pages 2 0 R >>',
        3: '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    }
    page_ids = []
    for index, page_lines in enumerate(pages):
        content_id = 4 + (index * 2)
        page_id = content_id + 1
        page_ids.append(page_id)
        stream = _pdf_stream(page_lines)
        objects[content_id] = f'<< /Length {len(stream.encode("latin-1", "replace"))} >>\nstream\n{stream}\nendstream'
        objects[page_id] = f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>'
    objects[2] = f'<< /Type /Pages /Kids [{" ".join(f"{page_id} 0 R" for page_id in page_ids)}] /Count {len(page_ids)} >>'
    return _pdf_document(objects)


def _pdf_stream(lines):
    text_lines = ['BT', '/F1 10 Tf', '50 760 Td', '13 TL']
    for line in lines:
        text_lines.append(f'({_pdf_escape(line)}) Tj')
        text_lines.append('T*')
    text_lines.append('ET')
    return '\n'.join(text_lines)


def _pdf_escape(text):
    return str(text).replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def _pdf_document(objects):
    output = io.BytesIO()
    output.write(b'%PDF-1.4\n')
    offsets = {}
    for obj_id in sorted(objects):
        offsets[obj_id] = output.tell()
        output.write(f'{obj_id} 0 obj\n'.encode('latin-1'))
        output.write(objects[obj_id].encode('latin-1', 'replace'))
        output.write(b'\nendobj\n')
    xref_at = output.tell()
    max_id = max(objects)
    output.write(f'xref\n0 {max_id + 1}\n'.encode('latin-1'))
    output.write(b'0000000000 65535 f \n')
    for obj_id in range(1, max_id + 1):
        output.write(f'{offsets.get(obj_id, 0):010d} 00000 n \n'.encode('latin-1'))
    output.write(f'trailer\n<< /Size {max_id + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF'.encode('latin-1'))
    return output.getvalue()


# Modern report builders. These definitions intentionally override the minimal
# OOXML/PDF helpers above so exports contain real styled charts and dashboards.
REPORT_GREEN = '0F7A4B'
REPORT_FOREST = '063F2D'
REPORT_GOLD = 'F6B82F'
REPORT_SKY = 'DFF7F0'
REPORT_LINE = 'D8E2DA'


def _chart_rows(rows, total_key='total', limit=10):
    selected = list(rows[:limit])
    if not selected:
        return [{'label': 'No records', total_key: 0, 'total': 0}]
    return selected


def _xlsx_style_sheet(sheet):
    sheet.freeze_panes = 'A2'
    header_fill = PatternFill('solid', fgColor=REPORT_FOREST)
    header_font = Font(color='FFFFFF', bold=True)
    border = Border(bottom=Side(style='thin', color=REPORT_LINE))
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical='center')
    for row in sheet.iter_rows():
        for cell in row:
            cell.border = border
            cell.alignment = Alignment(vertical='top', wrap_text=True)
    for column in sheet.columns:
        max_len = max(len(str(cell.value or '')) for cell in column)
        sheet.column_dimensions[get_column_letter(column[0].column)].width = min(max(max_len + 3, 12), 42)


def _xlsx_write_table(sheet, rows):
    for row in rows:
        sheet.append(row)
    _xlsx_style_sheet(sheet)


def _xlsx_write_chart_source(sheet, start_row, start_col, headers, rows):
    for offset, header in enumerate(headers):
        cell = sheet.cell(start_row, start_col + offset, header)
        cell.fill = PatternFill('solid', fgColor=REPORT_FOREST)
        cell.font = Font(color='FFFFFF', bold=True)
    for row_index, row in enumerate(rows, start=start_row + 1):
        for offset, value in enumerate(row):
            sheet.cell(row_index, start_col + offset, value)
    return start_row, start_row + len(rows)


def build_xlsx_report(context):
    workbook = Workbook()
    dashboard = workbook.active
    dashboard.title = 'Dashboard'
    dashboard.sheet_view.showGridLines = False
    dashboard.merge_cells('A1:H1')
    dashboard['A1'] = 'Tebi LLG System Admin Analytics Dashboard'
    dashboard['A1'].font = Font(size=18, bold=True, color=REPORT_FOREST)
    dashboard['A2'] = f'Generated: {timezone.now().strftime("%Y-%m-%d %H:%M")}'
    dashboard['A2'].font = Font(color='666666')

    summary = context['summary']
    kpis = [
        ('Census records', summary['total_records']),
        ('Android synced', summary['mobile_records']),
        ('Member accounts', summary['member_accounts']),
        ('Migration in', summary['migration_in_total']),
        ('Migration out', summary['migration_out_total']),
        ('Missing age', summary['missing_age_total']),
    ]
    for index, (label, value) in enumerate(kpis):
        col = 1 + (index * 2)
        dashboard.cell(4, col, label)
        dashboard.cell(5, col, value)
        dashboard.cell(4, col).fill = PatternFill('solid', fgColor=REPORT_SKY)
        dashboard.cell(4, col).font = Font(bold=True, color=REPORT_FOREST)
        dashboard.cell(5, col).font = Font(size=16, bold=True, color=REPORT_FOREST)
        dashboard.cell(5, col).alignment = Alignment(horizontal='center')

    ward_source = [
        [row['label'], row['census_total'], row['account_total']]
        for row in _chart_rows(context['ward_rows'], 'census_total', 19)
    ]
    start, end = _xlsx_write_chart_source(dashboard, 8, 1, ['Ward', 'Census records', 'Member accounts'], ward_source)
    ward_chart = BarChart()
    ward_chart.type = 'bar'
    ward_chart.style = 10
    ward_chart.title = 'Ward Distribution'
    ward_chart.y_axis.title = 'Ward'
    ward_chart.x_axis.title = 'Records'
    ward_chart.height = 11
    ward_chart.width = 18
    ward_chart.add_data(Reference(dashboard, min_col=2, max_col=3, min_row=start, max_row=end), titles_from_data=True)
    ward_chart.set_categories(Reference(dashboard, min_col=1, min_row=start + 1, max_row=end))
    dashboard.add_chart(ward_chart, 'J3')

    age_source = [[row['label'], row['total']] for row in _chart_rows(context['age_rows'], 'total')]
    start, end = _xlsx_write_chart_source(dashboard, 31, 1, ['Age group', 'Total'], age_source)
    age_chart = BarChart()
    age_chart.type = 'col'
    age_chart.style = 12
    age_chart.title = 'Age Distribution'
    age_chart.y_axis.title = 'People'
    age_chart.height = 8
    age_chart.width = 13
    age_chart.add_data(Reference(dashboard, min_col=2, min_row=start, max_row=end), titles_from_data=True)
    age_chart.set_categories(Reference(dashboard, min_col=1, min_row=start + 1, max_row=end))
    dashboard.add_chart(age_chart, 'J25')

    migration_source = [[row['label'], row['total']] for row in _chart_rows(context['migration_in_out_rows'], 'total')]
    start, end = _xlsx_write_chart_source(dashboard, 31, 5, ['Movement', 'Total'], migration_source)
    migration_chart = PieChart()
    migration_chart.title = 'Migration In / Out'
    migration_chart.height = 8
    migration_chart.width = 11
    migration_chart.add_data(Reference(dashboard, min_col=6, min_row=start, max_row=end), titles_from_data=True)
    migration_chart.set_categories(Reference(dashboard, min_col=5, min_row=start + 1, max_row=end))
    dashboard.add_chart(migration_chart, 'W25')

    for column in range(1, 9):
        dashboard.column_dimensions[get_column_letter(column)].width = 18

    for title, rows in export_tables(context).items():
        sheet = workbook.create_sheet(_sheet_name(title))
        _xlsx_write_table(sheet, rows)

    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def _pdf_kpi_table(summary):
    data = [
        ['Census records', 'Android synced', 'Member accounts', 'Migration in', 'Migration out'],
        [summary['total_records'], summary['mobile_records'], summary['member_accounts'], summary['migration_in_total'], summary['migration_out_total']],
    ]
    table = Table(data, colWidths=[4.6 * cm] * 5)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#dff7f0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#063f2d')),
        ('TEXTCOLOR', (0, 1), (-1, 1), colors.HexColor('#063f2d')),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 1), (-1, 1), 18),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#d8e2da')),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#d8e2da')),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    return table


def _pdf_bar_drawing(title, rows, total_key='total', width=24 * cm, height=8 * cm):
    rows = _chart_rows(rows, total_key, 10)
    values = [row.get(total_key, row.get('total', 0)) for row in rows]
    labels = [str(row['label'])[:34] for row in rows]
    label_width = min(7.2 * cm, max(4.8 * cm, width * 0.38))
    drawing = Drawing(width, height + 28)
    drawing.add(String(0, height + 10, title, fontName='Helvetica-Bold', fontSize=12, fillColor=colors.HexColor('#063f2d')))
    chart = HorizontalBarChart()
    chart.x = label_width
    chart.y = 0.5 * cm
    chart.width = max(4.2 * cm, width - label_width - 0.6 * cm)
    chart.height = height - 1 * cm
    chart.data = [values]
    chart.categoryAxis.categoryNames = labels
    chart.categoryAxis.labels.fontSize = 6.5 if len(labels) > 8 else 7
    chart.categoryAxis.labels.dx = -2
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueMax = max(values or [0]) or 1
    chart.valueAxis.valueStep = max(1, round((chart.valueAxis.valueMax or 1) / 4))
    chart.bars[0].fillColor = colors.HexColor('#0f7a4b')
    drawing.add(chart)
    return drawing


def _pdf_pie_drawing(title, rows, width=11 * cm, height=8 * cm):
    rows = _chart_rows(rows, 'total', 7)
    values = [row['total'] for row in rows]
    labels = [str(row['label'])[:22] for row in rows]
    if not any(values):
        values = [1]
        labels = ['No records']
    drawing = Drawing(width, height + 28)
    drawing.add(String(0, height + 10, title, fontName='Helvetica-Bold', fontSize=12, fillColor=colors.HexColor('#063f2d')))
    pie = Pie()
    pie.x = 0.7 * cm
    pie.y = 0.4 * cm
    pie.width = 6.2 * cm
    pie.height = 6.2 * cm
    pie.data = values
    pie.labels = labels
    palette = ['#0f7a4b', '#f6b82f', '#d9471f', '#2f80ed', '#7b61ff', '#00a884', '#9b9b9b']
    for index, color in enumerate(palette[:len(values)]):
        pie.slices[index].fillColor = colors.HexColor(color)
    drawing.add(pie)
    return drawing


def _pdf_table(rows, repeat_header=True):
    column_count = max((len(row) for row in rows), default=1)
    available_width = landscape(A4)[0] - (2.2 * cm)
    cell_style = ParagraphStyle('PdfTableCell', fontName='Helvetica', fontSize=7, leading=8)
    header_style = ParagraphStyle('PdfTableHeader', parent=cell_style, fontName='Helvetica-Bold', textColor=colors.white)
    prepared_rows = []
    for row_index, row in enumerate(rows):
        padded_row = list(row) + [''] * (column_count - len(row))
        style = header_style if row_index == 0 else cell_style
        prepared_rows.append([Paragraph(html_escape(str(value if value is not None else '')), style) for value in padded_row])
    table = Table(
        prepared_rows,
        colWidths=[available_width / column_count] * column_count,
        repeatRows=1 if repeat_header else 0,
    )
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#063f2d')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#d8e2da')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f7fbf8')]),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    return table


def build_pdf_report(context):
    output = io.BytesIO()
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('DashboardTitle', parent=styles['Title'], textColor=colors.HexColor('#063f2d'), alignment=TA_CENTER)
    heading = ParagraphStyle('ReportHeading', parent=styles['Heading2'], textColor=colors.HexColor('#063f2d'))
    body = styles['BodyText']
    ai_report = context.get('ai_report')
    doc = SimpleDocTemplate(output, pagesize=landscape(A4), rightMargin=1.1 * cm, leftMargin=1.1 * cm, topMargin=1.1 * cm, bottomMargin=1.1 * cm)
    story = [
        Paragraph('Tebi LLG System Admin Analytics Dashboard', title_style),
        Paragraph(f'Generated: {timezone.now().strftime("%Y-%m-%d %H:%M")}', body),
        Spacer(1, 0.25 * cm),
        _pdf_kpi_table(context['summary']),
        Spacer(1, 0.35 * cm),
    ]
    if ai_report:
        story.extend([
            Paragraph(f'AI Generated Report v{ai_report.version_number}', heading),
            Paragraph(html_escape(ai_report.ai_summary).replace('\n', '<br/>'), body),
            Spacer(1, 0.15 * cm),
            Paragraph('Recommended Admin Actions', heading),
        ])
        story.extend(Paragraph(f'- {html_escape(point)}', body) for point in ai_report.ai_recommendations)
        story.append(Spacer(1, 0.35 * cm))
    story.extend([
        Paragraph('Analytical Findings', heading),
    ])
    story.extend(Paragraph(f'- {point}', body) for point in context['analysis_points'])
    story.extend([
        Spacer(1, 0.35 * cm),
        Table([
            [
                _pdf_bar_drawing('Ward Distribution', context['ward_census_chart_rows'], 'census_total', width=16.2 * cm, height=8 * cm),
                _pdf_pie_drawing('Migration In / Out', context['migration_in_out_rows'], width=10.4 * cm, height=8 * cm),
            ],
        ], colWidths=[16.6 * cm, 10.6 * cm], style=[('VALIGN', (0, 0), (-1, -1), 'TOP')]),
        Spacer(1, 0.25 * cm),
        Table([
            [
                _pdf_bar_drawing('Age Distribution', context['age_rows'], width=13.1 * cm, height=7 * cm),
                _pdf_bar_drawing('Current Locations', context['current_location_rows'], 'total', width=13.1 * cm, height=7 * cm),
            ],
        ], colWidths=[13.4 * cm, 13.4 * cm], style=[('VALIGN', (0, 0), (-1, -1), 'TOP')]),
        PageBreak(),
    ])
    for title, rows in export_tables(context).items():
        story.append(Paragraph(title, heading))
        story.append(_pdf_table(rows[:30]))
        story.append(Spacer(1, 0.35 * cm))
    doc.build(story)
    return output.getvalue()


def _chart_image(rows, title, total_key='total', mode='bar'):
    width, height = 1100, 520
    image = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    title_font = ImageFont.load_default()
    draw.rectangle((0, 0, width, 70), fill='#063f2d')
    draw.text((28, 24), title, fill='white', font=title_font)
    rows = _chart_rows(rows, total_key, 10)
    if mode == 'pie':
        values = [row['total'] for row in rows]
        if not any(values):
            values = [1]
            rows = [{'label': 'No records', 'total': 1}]
        total = sum(values)
        start = -90
        colors_hex = ['#0f7a4b', '#f6b82f', '#d9471f', '#2f80ed', '#7b61ff', '#00a884', '#9b9b9b']
        box = (80, 110, 420, 450)
        for index, row in enumerate(rows):
            value = row['total']
            extent = (value / total) * 360 if total else 0
            draw.pieslice(box, start, start + extent, fill=colors_hex[index % len(colors_hex)], outline='white')
            draw.rectangle((500, 120 + (index * 34), 522, 142 + (index * 34)), fill=colors_hex[index % len(colors_hex)])
            draw.text((535, 118 + (index * 34)), f"{row['label']} - {value}", fill='#10231c', font=font)
            start += extent
    else:
        max_value = max([row.get(total_key, row.get('total', 0)) for row in rows] or [0]) or 1
        top = 105
        left = 280
        bar_width = 720
        row_height = 36
        for index, row in enumerate(rows):
            value = row.get(total_key, row.get('total', 0))
            y = top + (index * row_height)
            draw.text((26, y), str(row['label'])[:34], fill='#10231c', font=font)
            draw.rectangle((left, y + 4, left + bar_width, y + 22), fill='#e8f0eb')
            draw.rectangle((left, y + 4, left + int((value / max_value) * bar_width), y + 22), fill='#0f7a4b')
            draw.text((left + bar_width + 18, y), str(value), fill='#10231c', font=font)
    output = io.BytesIO()
    image.save(output, format='PNG')
    output.seek(0)
    return output


def _word_table(document, rows):
    table = document.add_table(rows=1, cols=len(rows[0]))
    table.style = 'Table Grid'
    for index, value in enumerate(rows[0]):
        table.rows[0].cells[index].text = str(value)
    for row in rows[1:]:
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = str(value if value is not None else '')
    return table


def build_docx_report(context):
    document = WordDocument()
    document.add_heading('Tebi LLG System Admin Analytics Dashboard', 0)
    document.add_paragraph(f'Generated: {timezone.now().strftime("%Y-%m-%d %H:%M")}')
    document.add_heading('Key Indicators', level=1)
    summary = context['summary']
    _word_table(document, [
        ['Metric', 'Value'],
        ['Census records', summary['total_records']],
        ['Android synced', summary['mobile_records']],
        ['Member accounts', summary['member_accounts']],
        ['Migration in', summary['migration_in_total']],
        ['Migration out', summary['migration_out_total']],
    ])
    ai_report = context.get('ai_report')
    if ai_report:
        document.add_heading(f'AI Generated Report v{ai_report.version_number}', level=1)
        for line in ai_report.ai_summary.splitlines():
            document.add_paragraph(line)
        document.add_heading('Recommended Admin Actions', level=2)
        for recommendation in ai_report.ai_recommendations:
            document.add_paragraph(recommendation, style='List Bullet')
    document.add_heading('Analytical Findings', level=1)
    for point in context['analysis_points']:
        document.add_paragraph(point, style='List Bullet')
    document.add_heading('Graphical Analysis', level=1)
    for title, rows, key, mode in [
        ('Ward Distribution', context['ward_census_chart_rows'], 'census_total', 'bar'),
        ('Age Distribution', context['age_rows'], 'total', 'bar'),
        ('Migration In / Out', context['migration_in_out_rows'], 'total', 'pie'),
        ('Current Locations', context['current_location_rows'], 'total', 'bar'),
    ]:
        document.add_heading(title, level=2)
        document.add_picture(_chart_image(rows, title, key, mode), width=Inches(6.8))
    for title, rows in export_tables(context).items():
        document.add_heading(title, level=1)
        _word_table(document, rows[:30])
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def build_ipynb_report(context):
    ai_report = context.get('ai_report')
    notebook_title = 'Tebi LLG System Admin Jupyter Analytics Notebook'
    generated_at = timezone.now().strftime('%Y-%m-%d %H:%M')
    notebook_payload = {
        'summary': report_summary_snapshot(context),
        'ai_report': {
            'version': ai_report.version_number if ai_report else None,
            'generated_at': ai_report.generated_at.isoformat() if ai_report else '',
            'summary': ai_report.ai_summary if ai_report else '',
            'recommendations': ai_report.ai_recommendations if ai_report else [],
        },
        'ward_distribution': [
            {'ward': row['label'], 'census_records': row['census_total'], 'member_accounts': row['account_total']}
            for row in context['ward_rows']
        ],
        'age_distribution': [
            {'age_group': row['label'], 'total': row['total'], 'share_percent': row['share_percent']}
            for row in context['age_rows']
        ],
        'migration_in_out': [
            {'movement': row['label'], 'total': row['total'], 'share_percent': row['share_percent']}
            for row in context['migration_in_out_rows']
        ],
        'current_locations': [
            {'current_location': row['label'], 'total': row['total'], 'share_percent': row['share_percent']}
            for row in context['current_location_rows']
        ],
        'ai_learning': context.get('learning_summary') or ai_learning_summary(),
        'ai_knowledge_sources': [
            {
                'title': source.title,
                'category': source.get_category_display(),
                'status': source.get_status_display(),
                'tags': source.tags,
                'updated_at': source.updated_at.isoformat() if source.updated_at else '',
            }
            for source in AIKnowledgeSource.objects.order_by('priority', 'title')[:100]
        ],
        'ai_feedback': [
            {
                'question': feedback.question,
                'rating': feedback.get_rating_display(),
                'learning_status': feedback.get_learning_status_display(),
                'corrected_answer': feedback.corrected_answer,
                'created_at': feedback.created_at.isoformat() if feedback.created_at else '',
            }
            for feedback in AIAssistantFeedback.objects.order_by('-created_at')[:100]
        ],
        'records': context['record_rows'],
    }
    data_json = json.dumps(notebook_payload, ensure_ascii=False, default=_json_default, indent=2)
    cells = [
        {
            'cell_type': 'markdown',
            'metadata': {},
            'source': [
                f'# {notebook_title}\n',
                f'Generated: {generated_at}\n\n',
                'This notebook is generated from the current System Admin Analytics filters.\n',
            ],
        },
        {
            'cell_type': 'markdown',
            'metadata': {},
            'source': [
                '## AI Generated Report\n',
                (ai_report.ai_summary if ai_report else 'No AI report version is attached.') + '\n',
            ],
        },
        {
            'cell_type': 'code',
            'execution_count': None,
            'metadata': {},
            'outputs': [],
            'source': [
                'import pandas as pd\n',
                'import matplotlib.pyplot as plt\n',
                f'data = {data_json}\n',
                "ward_df = pd.DataFrame(data['ward_distribution'])\n",
                "age_df = pd.DataFrame(data['age_distribution'])\n",
                "migration_df = pd.DataFrame(data['migration_in_out'])\n",
                "location_df = pd.DataFrame(data['current_locations'])\n",
                "learning_df = pd.DataFrame([data['ai_learning']])\n",
                "knowledge_df = pd.DataFrame(data['ai_knowledge_sources'])\n",
                "feedback_df = pd.DataFrame(data['ai_feedback'])\n",
                "records_df = pd.DataFrame(data['records'])\n",
                "data['summary']\n",
            ],
        },
        {
            'cell_type': 'code',
            'execution_count': None,
            'metadata': {},
            'outputs': [],
            'source': [
                "display(ward_df.head(20))\n",
                "display(age_df)\n",
                "display(migration_df)\n",
                "display(location_df.head(20))\n",
                "display(learning_df)\n",
            ],
        },
        {
            'cell_type': 'code',
            'execution_count': None,
            'metadata': {},
            'outputs': [],
            'source': [
                'fig, axes = plt.subplots(2, 2, figsize=(16, 10))\n',
                "ward_plot = ward_df.sort_values('census_records', ascending=True).tail(12)\n",
                "ward_plot.plot.barh(x='ward', y='census_records', ax=axes[0, 0], color='#0f7a4b', legend=False, title='Ward distribution')\n",
                "age_df.plot.bar(x='age_group', y='total', ax=axes[0, 1], color='#2f80ed', legend=False, title='Age distribution')\n",
                "migration_df.plot.pie(y='total', labels=migration_df['movement'], ax=axes[1, 0], autopct='%1.0f%%', legend=False, title='Migration in/out')\n",
                "location_plot = location_df.sort_values('total', ascending=True).tail(12)\n",
                "location_plot.plot.barh(x='current_location', y='total', ax=axes[1, 1], color='#f6b82f', legend=False, title='Current locations')\n",
                'plt.tight_layout()\n',
            ],
        },
        {
            'cell_type': 'code',
            'execution_count': None,
            'metadata': {},
            'outputs': [],
            'source': [
                "recommendations = data['ai_report'].get('recommendations', [])\n",
                "for index, item in enumerate(recommendations, start=1):\n",
                "    print(f'{index}. {item}')\n",
            ],
        },
    ]
    notebook = {
        'cells': cells,
        'metadata': {
            'kernelspec': {
                'display_name': 'Python 3',
                'language': 'python',
                'name': 'python3',
            },
            'language_info': {
                'name': 'python',
                'pygments_lexer': 'ipython3',
            },
        },
        'nbformat': 4,
        'nbformat_minor': 5,
    }
    return json.dumps(notebook, ensure_ascii=False, indent=2).encode('utf-8')
