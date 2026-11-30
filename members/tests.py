import io
import json
import zipfile
from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import AIAssistantFeedback, AIKnowledgeSource, AITrainingBatch, AnalyticsReportVersion, CensusRecord, Profile, Ward


TEST_STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}


@override_settings(STORAGES=TEST_STORAGES, ANDROID_SYNC_TOKEN='test-sync-token')
class MemberCensusReportingTests(TestCase):
    def setUp(self):
        self.ward = Ward.objects.get(code=1)
        self.auth_header = {'HTTP_AUTHORIZATION': 'Bearer test-sync-token'}

    def test_signup_records_account_creation_location(self):
        response = self.client.post(reverse('members:signup'), {
            'username': 'tebi-member',
            'email': 'member@example.com',
            'ward_ref': self.ward.id,
            'account_created_scope': Profile.AccountLocationScope.PNG_OTHER,
            'account_created_country': 'Papua New Guinea',
            'account_created_province': 'National Capital District',
            'account_created_district': 'Port Moresby District',
            'account_created_llg': 'Moresby North East',
            'account_created_place': 'Waigani',
            'phone': '70000001',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })

        self.assertEqual(response.status_code, 302)
        profile = User.objects.get(username='tebi-member').profile
        self.assertEqual(profile.ward_ref, self.ward)
        self.assertEqual(profile.account_created_scope, Profile.AccountLocationScope.PNG_OTHER)
        self.assertEqual(profile.account_created_province, 'National Capital District')
        self.assertEqual(profile.account_created_place, 'Waigani')

    def test_mobile_bootstrap_requires_token_and_returns_wards(self):
        denied = self.client.get(reverse('members:mobile_census_bootstrap'))
        self.assertEqual(denied.status_code, 403)

        response = self.client.get(reverse('members:mobile_census_bootstrap'), **self.auth_header)

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['llg'], 'Tebi LLG')
        self.assertTrue(any(ward['code'] == self.ward.code for ward in payload['wards']))
        self.assertIn('migration_direction', payload['choices'])

    def test_mobile_census_records_are_idempotently_synced(self):
        url = reverse('members:mobile_census_records')
        payload = {
            'records': [{
                'external_id': 'android-record-001',
                'first_name': 'Maria',
                'last_name': 'Hape',
                'gender': CensusRecord.Gender.FEMALE,
                'home_ward_code': self.ward.code,
                'migration_direction': CensusRecord.MigrationDirection.AWAY_IN_PNG,
                'origin_ward_or_place': self.ward.name,
                'current_province': 'Morobe Province',
                'current_district': 'Lae District',
                'current_llg': 'Lae Urban LLG',
                'current_ward_or_place': 'Lae',
                'collector_username': 'test.collector',
                'device_id': 'collector-phone-1',
                'mobile_app_version': '1.0.0',
            }],
        }

        created = self.client.post(url, data=json.dumps(payload), content_type='application/json', **self.auth_header)
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()['created'], 1)
        record = CensusRecord.objects.get(external_id='android-record-001')
        self.assertEqual(record.ward_ref, self.ward)
        self.assertEqual(record.current_province, 'Morobe Province')
        self.assertEqual(record.collection_source, CensusRecord.CollectionSource.ANDROID)
        self.assertEqual(record.raw_payload['collector_username'], 'test.collector')

        payload['records'][0]['current_province'] = 'National Capital District'
        updated = self.client.post(url, data=json.dumps(payload), content_type='application/json', **self.auth_header)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()['updated'], 1)
        self.assertEqual(CensusRecord.objects.count(), 1)
        record.refresh_from_db()
        self.assertEqual(record.current_province, 'National Capital District')

        pulled = self.client.get(url, **self.auth_header)
        self.assertEqual(pulled.status_code, 200)
        self.assertEqual(pulled.json()['count'], 1)
        self.assertEqual(pulled.json()['records'][0]['external_id'], 'android-record-001')
        self.assertEqual(pulled.json()['records'][0]['home_ward_code'], self.ward.code)
        self.assertEqual(pulled.json()['records'][0]['home_ward_text'], self.ward.name)
        self.assertEqual(pulled.json()['records'][0]['notes'], '')
        self.assertEqual(pulled.json()['records'][0]['collector_username'], 'test.collector')

    def test_mobile_census_record_pull_is_paginated_with_a_stable_cursor(self):
        url = reverse('members:mobile_census_records')
        for number in range(3):
            CensusRecord.objects.create(
                external_id=f'page-record-{number}',
                first_name=f'Collector {number}',
                ward_ref=self.ward,
                notes=f'Note {number}',
                collection_source=CensusRecord.CollectionSource.ANDROID,
            )

        first_page = self.client.get(url, {'limit': 2}, **self.auth_header)
        self.assertEqual(first_page.status_code, 200)
        first_payload = first_page.json()
        self.assertEqual(first_payload['count'], 3)
        self.assertEqual(first_payload['page'], 1)
        self.assertEqual(first_payload['next_page'], 2)
        self.assertTrue(first_payload['sync_cursor'])
        self.assertEqual(len(first_payload['records']), 2)
        self.assertIn('notes', first_payload['records'][0])

        second_page = self.client.get(url, {
            'limit': 2,
            'page': first_payload['next_page'],
            'updated_before': first_payload['sync_cursor'],
        }, **self.auth_header)
        self.assertEqual(second_page.status_code, 200)
        second_payload = second_page.json()
        self.assertEqual(second_payload['count'], 3)
        self.assertIsNone(second_payload['next_page'])
        self.assertEqual(len(second_payload['records']), 1)

    def test_mobile_sync_rejects_a_stale_record_version_without_overwriting_server_data(self):
        url = reverse('members:mobile_census_records')
        record = CensusRecord.objects.create(
            external_id='conflict-record-001',
            first_name='Maria',
            phone='70000001',
            ward_ref=self.ward,
            collection_source=CensusRecord.CollectionSource.ANDROID,
        )
        original_version = record.updated_at.isoformat()
        record.phone = '70000002'
        record.save()

        response = self.client.post(url, data=json.dumps({'records': [{
            'external_id': record.external_id,
            'first_name': 'Maria',
            'phone': '79999999',
            'home_ward_code': self.ward.code,
            'base_updated_at': original_version,
        }]}), content_type='application/json', **self.auth_header)

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['errors'], 1)
        self.assertEqual(payload['results'][0]['status'], 'conflict')
        record.refresh_from_db()
        self.assertEqual(record.phone, '70000002')

    def test_admin_census_report_shows_ward_and_migration_data(self):
        User.objects.create_superuser(username='admin', email='admin@example.com', password='StrongPass123!')
        self.client.login(username='admin', password='StrongPass123!')
        CensusRecord.objects.create(
            external_id='admin-report-001',
            first_name='John',
            last_name='Pia',
            ward_ref=self.ward,
            migration_direction=CensusRecord.MigrationDirection.OUT_OF_TEBI,
            current_province='National Capital District',
            current_district='Port Moresby District',
            current_llg='Moresby North East',
            current_ward_or_place='Waigani',
            collection_source=CensusRecord.CollectionSource.ANDROID,
        )

        response = self.client.get(reverse('admin:members_censusrecord_reports'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Census migration analytics')
        self.assertContains(response, 'Analytics Graphs')
        self.assertContains(response, 'Ward census graph')
        self.assertContains(response, 'Migration movement graph')
        self.assertContains(response, 'Current location graph')
        self.assertContains(response, 'Account creation origin graph')
        self.assertContains(response, 'Analytics Tables')
        self.assertContains(response, 'Tebi LLG ward breakdown')
        self.assertContains(response, 'report-bar-fill')
        self.assertContains(response, self.ward.name)
        self.assertContains(response, 'Moved out from Tebi LLG')
        self.assertContains(response, 'National Capital District')

    def test_system_admin_dashboard_is_superuser_only(self):
        anonymous = self.client.get(reverse('system_admin_dashboard'))
        self.assertEqual(anonymous.status_code, 302)
        self.assertIn(reverse('system_admin_login'), anonymous['Location'])

        User.objects.create_user(username='ordinary', email='ordinary@example.com', password='StrongPass123!')
        self.client.login(username='ordinary', password='StrongPass123!')
        forbidden = self.client.get(reverse('system_admin_dashboard'))
        self.assertEqual(forbidden.status_code, 403)

    def test_system_admin_has_separate_sign_in_restricted_to_superusers(self):
        User.objects.create_user(username='ordinary2', email='ordinary2@example.com', password='StrongPass123!')
        User.objects.create_superuser(username='sysadmin', email='sysadmin@example.com', password='StrongPass123!')

        login_page = self.client.get(reverse('system_admin_login'))
        self.assertEqual(login_page.status_code, 200)
        self.assertContains(login_page, 'System Admin Sign In')
        self.assertContains(login_page, 'restricted to superusers only')
        self.assertNotContains(login_page, 'Sign up')

        rejected = self.client.post(reverse('system_admin_login'), {
            'username': 'ordinary2',
            'password': 'StrongPass123!',
            'next': reverse('system_admin_dashboard'),
        })
        self.assertEqual(rejected.status_code, 200)
        self.assertContains(rejected, 'only for system administrators')

        accepted = self.client.post(reverse('system_admin_login'), {
            'username': 'sysadmin',
            'password': 'StrongPass123!',
            'next': reverse('system_admin_dashboard'),
        })
        self.assertEqual(accepted.status_code, 302)
        self.assertEqual(accepted['Location'], reverse('system_admin_dashboard'))
        dashboard = self.client.get(reverse('system_admin_dashboard'))
        self.assertEqual(dashboard.status_code, 200)

    def test_system_admin_dashboard_shows_graphs_tables_and_analysis(self):
        User.objects.create_superuser(username='admin2', email='admin2@example.com', password='StrongPass123!')
        self.client.login(username='admin2', password='StrongPass123!')
        CensusRecord.objects.create(
            external_id='system-admin-001',
            first_name='Anna',
            last_name='Tari',
            ward_ref=self.ward,
            date_of_birth=date(2002, 5, 4),
            migration_direction=CensusRecord.MigrationDirection.INTO_TEBI,
            current_province='Hela Province',
            collection_source=CensusRecord.CollectionSource.ANDROID,
        )

        response = self.client.get(reverse('system_admin_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'site-header')
        self.assertContains(response, 'System Admin Analytics')
        self.assertContains(response, 'Ward distribution')
        self.assertContains(response, 'Age distribution')
        self.assertContains(response, 'Migrations in/out')
        self.assertContains(response, 'system-admin-chart-data')
        self.assertContains(response, 'wardDistributionChart')
        self.assertContains(response, 'migrationMovementChart')
        self.assertContains(response, 'ageDistributionChart')
        self.assertContains(response, 'currentLocationChart')
        self.assertContains(response, 'AI Generated Report')
        self.assertContains(response, 'New version generated')
        self.assertContains(response, 'Generate updated AI report')
        self.assertContains(response, 'Jupyter Data Analytics')
        self.assertContains(response, 'jupyterFocusChart')
        self.assertContains(response, 'data-lab-dataset')
        self.assertContains(response, 'Download .ipynb')
        self.assertContains(response, 'AI Learning Center')
        self.assertContains(response, 'Approved knowledge')
        self.assertContains(response, 'Add approved knowledge')
        self.assertContains(response, 'Prepare approved training batch')
        self.assertContains(response, 'Realtime Admin Assistant')
        self.assertContains(response, 'Excel dashboard')
        self.assertContains(response, 'PDF report')
        self.assertContains(response, 'MS Word document')
        self.assertContains(response, self.ward.name)
        self.assertContains(response, '15-24')
        self.assertEqual(AnalyticsReportVersion.objects.count(), 1)
        report = AnalyticsReportVersion.objects.get()
        self.assertEqual(report.version_number, 1)
        self.assertEqual(report.summary_snapshot['total_records'], 1)

    def test_system_admin_ai_report_versions_update_when_data_changes(self):
        User.objects.create_superuser(username='admin-ai', email='admin-ai@example.com', password='StrongPass123!')
        self.client.login(username='admin-ai', password='StrongPass123!')
        record = CensusRecord.objects.create(
            external_id='system-admin-ai-version-001',
            first_name='Moses',
            ward_ref=self.ward,
            migration_direction=CensusRecord.MigrationDirection.RESIDENT_TEBI,
            current_province='Hela Province',
        )

        first = self.client.get(reverse('system_admin_dashboard'))
        second = self.client.get(reverse('system_admin_dashboard'))

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(AnalyticsReportVersion.objects.count(), 1)
        first_report = AnalyticsReportVersion.objects.get()
        self.assertEqual(first_report.version_number, 1)

        record.current_province = 'National Capital District'
        record.save()
        updated = self.client.get(reverse('system_admin_dashboard'))

        self.assertEqual(updated.status_code, 200)
        self.assertEqual(AnalyticsReportVersion.objects.count(), 2)
        latest_report = AnalyticsReportVersion.objects.order_by('-version_number').first()
        self.assertEqual(latest_report.version_number, 2)
        self.assertNotEqual(latest_report.data_signature, first_report.data_signature)

    def test_system_admin_manual_generate_report_endpoint_reuses_current_version(self):
        User.objects.create_superuser(username='admin-generate', email='admin-generate@example.com', password='StrongPass123!')
        self.client.login(username='admin-generate', password='StrongPass123!')
        CensusRecord.objects.create(
            external_id='system-admin-generate-001',
            first_name='Ruth',
            ward_ref=self.ward,
            migration_direction=CensusRecord.MigrationDirection.INTO_TEBI,
            current_province='Hela Province',
        )

        generated = self.client.post(
            reverse('system_admin_generate_report'),
            HTTP_ACCEPT='application/json',
        )
        repeated = self.client.post(
            reverse('system_admin_generate_report'),
            HTTP_ACCEPT='application/json',
        )

        self.assertEqual(generated.status_code, 200)
        self.assertTrue(generated.json()['created'])
        self.assertEqual(repeated.status_code, 200)
        self.assertFalse(repeated.json()['created'])
        self.assertEqual(repeated.json()['version_number'], 1)
        self.assertEqual(AnalyticsReportVersion.objects.count(), 1)

    def test_system_admin_exports_filtered_reports(self):
        User.objects.create_superuser(username='admin3', email='admin3@example.com', password='StrongPass123!')
        self.client.login(username='admin3', password='StrongPass123!')
        CensusRecord.objects.create(
            external_id='system-admin-export-001',
            first_name='Peter',
            ward_ref=self.ward,
            date_of_birth=date(1988, 2, 1),
            migration_direction=CensusRecord.MigrationDirection.OUT_OF_TEBI,
            current_province='National Capital District',
        )

        xlsx = self.client.get(reverse('system_admin_export', args=['xlsx']), {'ward': self.ward.id})
        pdf = self.client.get(reverse('system_admin_export', args=['pdf']), {'ward': self.ward.id})
        docx = self.client.get(reverse('system_admin_export', args=['docx']), {'ward': self.ward.id})
        ipynb = self.client.get(reverse('system_admin_export', args=['ipynb']), {'ward': self.ward.id})

        self.assertEqual(xlsx.status_code, 200)
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(docx.status_code, 200)
        self.assertEqual(ipynb.status_code, 200)
        self.assertTrue(xlsx.content.startswith(b'PK'))
        self.assertTrue(pdf.content.startswith(b'%PDF'))
        self.assertTrue(docx.content.startswith(b'PK'))
        self.assertTrue(ipynb.content.startswith(b'{'))
        self.assertIn('spreadsheetml.sheet', xlsx['Content-Type'])
        self.assertIn('application/pdf', pdf['Content-Type'])
        self.assertIn('wordprocessingml.document', docx['Content-Type'])
        self.assertIn('application/x-ipynb+json', ipynb['Content-Type'])
        self.assertEqual(xlsx['X-Analytics-Report-Version'], '1')
        self.assertEqual(pdf['X-Analytics-Report-Version'], '1')
        self.assertEqual(docx['X-Analytics-Report-Version'], '1')
        self.assertEqual(ipynb['X-Analytics-Report-Version'], '1')
        self.assertGreater(len(pdf.content), 5000)
        with zipfile.ZipFile(io.BytesIO(xlsx.content)) as archive:
            xlsx_parts = archive.namelist()
            workbook_xml = archive.read('xl/workbook.xml').decode('utf-8')
        self.assertTrue(any(name.startswith('xl/charts/chart') for name in xlsx_parts))
        self.assertIn('AI Generated Report', workbook_xml)
        self.assertIn('AI Learning Center', workbook_xml)
        with zipfile.ZipFile(io.BytesIO(docx.content)) as archive:
            docx_parts = archive.namelist()
        self.assertTrue(any(name.startswith('word/media/') and name.endswith('.png') for name in docx_parts))
        notebook = json.loads(ipynb.content.decode('utf-8'))
        self.assertEqual(notebook['nbformat'], 4)
        notebook_source = ''.join(''.join(cell.get('source', [])) for cell in notebook['cells'])
        self.assertIn('import pandas as pd', notebook_source)
        self.assertIn('matplotlib.pyplot', notebook_source)
        self.assertIn('ward_distribution', notebook_source)

    def test_system_admin_assistant_analyzes_filtered_data(self):
        User.objects.create_superuser(username='admin4', email='admin4@example.com', password='StrongPass123!')
        self.client.login(username='admin4', password='StrongPass123!')
        CensusRecord.objects.create(
            external_id='system-admin-assistant-001',
            first_name='Lucy',
            ward_ref=self.ward,
            date_of_birth=date(2010, 1, 1),
            migration_direction=CensusRecord.MigrationDirection.AWAY_IN_PNG,
            current_province='Morobe Province',
        )

        response = self.client.post(
            reverse('system_admin_assistant'),
            data=json.dumps({'question': 'Summarize migration in and out', 'filters': {'ward': str(self.ward.id)}}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn('Migration movement', payload['answer'])
        self.assertEqual(payload['summary']['total_records'], 1)
        self.assertEqual(payload['summary']['migration_out_total'], 1)

    def test_ai_learning_center_adds_knowledge_retrieves_it_and_captures_feedback(self):
        User.objects.create_superuser(username='learning-admin', email='learning@example.com', password='StrongPass123!')
        self.client.login(username='learning-admin', password='StrongPass123!')

        created = self.client.post(reverse('system_admin_add_knowledge'), {
            'title': 'Donation trust account rules',
            'category': AIKnowledgeSource.Category.DONATION,
            'tags': 'donation, trust account',
            'content': 'Only approved trust account details should be used for public donation instructions.',
        })

        self.assertEqual(created.status_code, 302)
        source = AIKnowledgeSource.objects.get(title='Donation trust account rules')
        self.assertEqual(source.status, AIKnowledgeSource.Status.APPROVED)
        self.assertTrue(source.content_hash)

        assistant = self.client.post(
            reverse('system_admin_assistant'),
            data=json.dumps({'question': 'What should admins say about donation trust account rules?', 'filters': {}}),
            content_type='application/json',
        )

        self.assertEqual(assistant.status_code, 200)
        payload = assistant.json()
        self.assertIn('Donation trust account rules', payload['answer'])
        self.assertEqual(payload['knowledge_sources'][0]['title'], 'Donation trust account rules')

        feedback = self.client.post(
            reverse('system_admin_assistant_feedback'),
            data=json.dumps({
                'question': 'What should admins say about donation trust account rules?',
                'answer': payload['answer'],
                'rating': AIAssistantFeedback.Rating.CORRECTED,
                'corrected_answer': 'Use only the approved trust account details published by system administrators.',
                'filters': {},
                'knowledge_sources': payload['knowledge_sources'],
                'summary': payload['summary'],
            }),
            content_type='application/json',
        )

        self.assertEqual(feedback.status_code, 200)
        saved = AIAssistantFeedback.objects.get()
        self.assertEqual(saved.learning_status, AIAssistantFeedback.LearningStatus.APPROVED)
        self.assertEqual(feedback.json()['learning_summary']['accuracy_score'], 100.0)

    def test_ai_training_batch_uses_approved_learning_records(self):
        admin = User.objects.create_superuser(username='batch-admin', email='batch@example.com', password='StrongPass123!')
        self.client.login(username='batch-admin', password='StrongPass123!')
        source = AIKnowledgeSource.objects.create(
            title='Android sync procedure',
            category=AIKnowledgeSource.Category.ANDROID_SYNC,
            content='Collectors can save census data offline and sync when LAN or online service returns.',
            status=AIKnowledgeSource.Status.APPROVED,
            created_by=admin,
            approved_by=admin,
        )
        feedback = AIAssistantFeedback.objects.create(
            question='How does Android sync work?',
            assistant_answer='It syncs when connected.',
            rating=AIAssistantFeedback.Rating.CORRECT,
            learning_status=AIAssistantFeedback.LearningStatus.APPROVED,
            created_by=admin,
            reviewed_by=admin,
        )

        response = self.client.post(reverse('system_admin_prepare_training_batch'))

        self.assertEqual(response.status_code, 302)
        batch = AITrainingBatch.objects.get()
        self.assertEqual(batch.source_feedback_count, 1)
        self.assertEqual(batch.source_knowledge_count, 1)
        self.assertIn(source.title, json.dumps(batch.training_payload))
        feedback.refresh_from_db()
        self.assertEqual(feedback.learning_status, AIAssistantFeedback.LearningStatus.BATCHED)

    def test_ai_report_regenerates_when_learning_center_data_changes(self):
        admin = User.objects.create_superuser(username='report-learning-admin', email='report-learning@example.com', password='StrongPass123!')
        self.client.login(username='report-learning-admin', password='StrongPass123!')
        CensusRecord.objects.create(
            external_id='system-admin-learning-report-001',
            first_name='Sara',
            ward_ref=self.ward,
            migration_direction=CensusRecord.MigrationDirection.RESIDENT_TEBI,
            current_province='Hela Province',
        )

        first = self.client.get(reverse('system_admin_dashboard'))
        self.assertEqual(first.status_code, 200)
        self.assertEqual(AnalyticsReportVersion.objects.count(), 1)
        first_report = AnalyticsReportVersion.objects.get()

        self.client.post(reverse('system_admin_add_knowledge'), {
            'title': 'Ward validation policy',
            'category': AIKnowledgeSource.Category.WARD_DATA,
            'content': 'Ward validation must use approved Tebi LLG ward records before reporting.',
        })
        second = self.client.get(reverse('system_admin_dashboard'))

        self.assertEqual(second.status_code, 200)
        self.assertEqual(AnalyticsReportVersion.objects.count(), 2)
        latest_report = AnalyticsReportVersion.objects.order_by('-version_number').first()
        self.assertNotEqual(latest_report.data_signature, first_report.data_signature)
        self.assertIn('AI Learning Center has 1 approved knowledge sources', latest_report.ai_summary)
