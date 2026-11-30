from django.test import TestCase, override_settings
from django.urls import reverse

from content.models import DonationAccount


@override_settings(STORAGES={
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class FundraisingPageTests(TestCase):
    @override_settings(GOFUNDME_URL='')
    def test_fundraising_page_renders_with_pending_link_fallback(self):
        response = self.client.get(reverse('core:fundraising'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Fund Tebi youth development')
        self.assertContains(response, 'GoFundMe link coming soon')
        self.assertContains(response, 'Contact the Foundation')
        self.assertNotContains(response, 'Donate on GoFundMe')

    @override_settings(GOFUNDME_URL='https://www.gofundme.com/f/tebi-youth-development')
    def test_fundraising_page_uses_configured_gofundme_url(self):
        response = self.client.get(reverse('core:fundraising'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Donate on GoFundMe')
        self.assertContains(response, 'href="https://www.gofundme.com/f/tebi-youth-development"')
        self.assertNotContains(response, 'GoFundMe link coming soon')

    def test_home_navigation_links_to_fundraising_page(self):
        response = self.client.get(reverse('core:home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('core:fundraising'))
        self.assertContains(response, 'GoFundMe')

    def test_home_shows_direct_donation_section_with_pending_trust_account(self):
        response = self.client.get(reverse('core:home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Donate directly into the Foundation trust account.')
        self.assertContains(response, 'Trust account details coming soon')
        self.assertContains(response, 'Contact the Foundation')

    def test_home_shows_published_trust_account_details(self):
        DonationAccount.objects.create(
            title='Tebi Youth Trust Account',
            account_name='Tebi Community Youth Development Foundation Inc',
            bank_name='Bank South Pacific',
            branch_name='Tari',
            account_number='123456789',
            branch_or_bsb_code='088-000',
            payment_reference_hint='Use your full name and ward.',
            show_on_homepage=True,
            is_active=True,
        )

        response = self.client.get(reverse('core:home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Tebi Youth Trust Account')
        self.assertContains(response, 'Bank South Pacific')
        self.assertContains(response, '123456789')
        self.assertContains(response, 'Use your full name and ward.')
        self.assertNotContains(response, 'Trust account details coming soon')

    def test_sitemap_includes_fundraising_page(self):
        response = self.client.get(reverse('core:sitemap_xml'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '/gofundme/')

    def test_platform_shell_includes_offline_mode_assets(self):
        response = self.client.get(reverse('core:home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'rel="manifest"')
        self.assertContains(response, 'data-connectivity-banner')
        self.assertContains(response, '/service-worker.js')

    def test_offline_fallback_page_renders(self):
        response = self.client.get(reverse('core:offline'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Offline mode')
        self.assertContains(response, 'Try the platform again')

    def test_healthz_reports_platform_availability(self):
        response = self.client.get(reverse('core:healthz'))

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['status'], 'ok')
        self.assertEqual(payload['service'], 'tebi-llg')
        self.assertEqual(payload['database'], 'available')

    def test_service_worker_is_root_scoped_and_queues_census_sync(self):
        response = self.client.get(reverse('core:service_worker'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Service-Worker-Allowed'], '/')
        self.assertIn('application/javascript', response['Content-Type'])
        self.assertContains(response, 'tebi-llg-offline-v20260719a')
        self.assertContains(response, '/members/api/mobile/census/records/')
        self.assertContains(response, 'FLUSH_SYNC_QUEUE')
