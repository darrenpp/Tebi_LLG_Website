from django.conf import settings
from django.contrib import messages
from django.core.mail import send_mail
from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from content.models import ApprovalStatus, Document, DonationAccount, Event, FAQ, GalleryItem, HeroSlide, NewsPost, Program, Video
from core.ratelimit import rate_limit
from forum.models import Topic

DEFAULT_SLIDES = [
    {'title': 'Harmonious Society in Tebi', 'subtitle': '19 council wards, one people, one future. From conflict to cooperation, together we build peace.', 'image_url': 'core/img/tebi-harmonious-society.jpeg', 'cta_label': 'Explore our programs', 'cta_url': '/programs/'},
    {'title': 'Youths of Tebi, the Future of PNG', 'subtitle': 'Empower youth, build community, inspire future through peace, leadership, and service.', 'image_url': 'core/img/tebi-youth-future.jpeg', 'cta_label': 'Youth development', 'cta_url': '/youth-development/'},
    {'title': 'Tebi Community Youth Development Foundation Inc', 'subtitle': 'Partnering with Tebi LLG to strengthen unity, opportunity, heritage, and responsible leadership.', 'image_url': 'core/img/tebi-foundation-flag.jpeg', 'cta_label': 'About Tebi LLG', 'cta_url': '/about/'},
]
DEFAULT_PROGRAMS = [
    {'title': 'Peace and Unity', 'summary': 'Building trust, reconciliation, and cooperation across all wards.', 'icon': 'Dove'},
    {'title': 'Law and Order', 'summary': 'Promoting justice, respect, and safe communities.', 'icon': 'Handshake'},
    {'title': 'Development and Opportunity', 'summary': 'Empowering youth and creating brighter futures.', 'icon': 'People'},
    {'title': 'Tourism and Heritage', 'summary': 'Protecting rivers, mountains, culture, and heritage for future generations.', 'icon': 'Leaf'},
]
CONSTITUTION_FACTS = [
    ('Legal name', 'Tebi Community Youth Development Foundation Inc.'),
    ('Association type', 'Community-Based Public Benefit Association serving the youth of Tebi LLG.'),
    ('Governing document', 'The Constitution, adopted under the Associations Incorporation Act (Chapter 142) of Papua New Guinea.'),
    ('Date of adoption', '5 May 2026.'),
    ('Place of adoption', 'Tebi LLG, Tari-Pori District, Hela Province.'),
    ('Registered office', 'Hagapo Council Ward, Tebi LLG Headquarters, Tari-Pori District, Hela Province, Papua New Guinea.'),
    ('Correspondence', 'Public Officer, P.O. Box 7280, Boroko, Tari, Hela Province.'),
    ('Document control', 'Version 1.0 Final, adopted at the Founding Meeting and authorized by the Founding Management Committee.'),
]
CONSTITUTION_DEFINITIONS = [
    ('Act', 'The Associations Incorporation Act (Chapter 142) and amendments.'),
    ('IPA', 'Investment Promotion Authority of Papua New Guinea.'),
    ('LLG', 'Tebi Local Level Government area.'),
    ('Committee', 'The Management Committee of the Association.'),
    ('Member', 'A financial ordinary member of the Association.'),
    ('Financial Member', 'A member who has paid all membership fees due and is not in arrears.'),
    ('Arrears', 'Fees unpaid for more than 3 months after the due date.'),
    ('Special Resolution', 'A resolution passed by not less than three-fourths of members present at a general meeting.'),
    ('Ordinary Resolution', 'A resolution passed by a simple majority, meaning more than half of members present.'),
    ('NGO', 'A non-governmental organization.'),
]
CONSTITUTION_OBJECTS = [
    ('Agriculture and Economic Empowerment', 'The primary object is to unite youths in commercial agriculture, livestock, and fisheries to achieve food security and income generation.'),
    ('Peace and Reconciliation', 'To act as a primary community instrument for fostering peace, mediating tribal disputes, and preventing violence across all 19 council wards.'),
    ('Sports and Development', 'To use rugby league, volleyball, soccer, athletics, and other sports to engage youth, discover talent, and reduce anti-social behaviors.'),
    ('SME and Enterprise Development', 'To support youth-led small to medium enterprises through start-up kits, financial literacy, and micro-finance linkages.'),
    ('Advocacy and Voice', 'To represent Tebi youth, male and female, to provincial government, national government, NGOs, and national agencies on youth policies.'),
    ('Education and Personal Growth', 'To engage youth in transformative education, training, and personal growth, including school fee assistance, literacy, numeracy, catch-up classes, vocational training in areas such as welding, carpentry, sewing, IT, financial literacy, small business management, leadership, mentoring, mental health, substance abuse prevention, family education, and civic responsibility.'),
    ('Networking and Linkages', 'To establish strategic partnerships with Tari-Pori DDA, Hela Provincial Administration, NYDA, government agencies, NGOs, faith-based organizations, the private sector, and global youth networks for information sharing, technical assistance, funding, youth exchange, advocacy, and representation in decision-making forums.'),
    ('Tourism and Environmental Sustainability', 'To develop community-based tourism enterprises such as cultural heritage tours, eco-lodges, birdwatching, trekking, and village stays, and to lead tree planting, waste management, water source protection, climate resilience awareness, and advocacy against environmental degradation.'),
]
CONSTITUTION_POWERS = [
    'Acquire, hold, lease, or dispose of land and property for youth benefit.',
    'Enter agreements with Tari-Pori DDA, Hela Provincial Government, NYDA, NGOs, and donors.',
    'Receive grants, donations, and contributions from local and international sources.',
    'Invest funds not immediately required for its purposes.',
    'Employ staff and engage volunteers.',
    'Obtain and maintain liability and other insurance to protect the Association, Committee members, and volunteers from risks arising from activities including tourism, sports, and community events.',
    'Borrow money only under the borrowing rules in Part 5A.',
]
CONSTITUTION_COMMITTEE = [
    ('President', 'Chairs meetings, provides leadership, holds the peace portfolio, and exercises veto powers under Clause 20.'),
    ('Vice President', 'Assists the President and leads sports and youth mobilization.'),
    ('Secretary', 'Responsible for recording, official correspondence, and registers.'),
    ('Treasurer', 'Responsible for finances and reporting to government and donors.'),
    ('Public Officer', 'Legal contact with IPA and Registrar.'),
    ('Female Youth Representative', 'Ensures gender equity and safeguarding.'),
    ('2 Executive Members', 'Responsible for agriculture and SME portfolios.'),
]
CONSTITUTION_GOVERNANCE = [
    ('Non-discrimination and child protection', [
        'The Association must not discriminate on grounds of sex, religion, political affiliation, or disability.',
        'The Association must adopt a Child Protection Policy and ensure no funds or activities harm children.',
    ]),
    ('Membership', [
        'Eligible members are residents of Tebi LLG in any of the 19 wards, or people who substantially and continuously contribute to Tebi youth development and are accepted by the Committee.',
        'Absence for education or employment for up to 2 years does not terminate residency for membership purposes.',
        'Ordinary members are generally aged 18 to 40 years; honorary members may be over 40.',
        'Members must accept the Constitution and pay any prescribed fee.',
        'The Association encourages at least 30% female representation in membership.',
        'Ordinary members are youth living in or substantially contributing to Tebi LLG.',
        'Honorary members are elders or development partners and have no voting rights.',
        'Membership ceases by written resignation, expulsion by Committee for misconduct such as inciting violence or misusing funds, or death.',
    ]),
    ('Election and term', [
        'The Management Committee is elected at the AGM for a five-year term.',
        'No person may serve more than two consecutive terms in the same position.',
        'The President may be removed before term end only by Special Resolution of 75% of members present at a general meeting, and only for gross misconduct, fraud, criminal conviction, or permanent incapacity.',
        'No ordinary motion or vote can remove the President.',
        'Committee members are elected by secret ballot at the AGM, and retiring members may be re-elected subject to the term limit.',
        'Mid-term vacancies other than President may be filled by the Committee until the next AGM; a President vacancy requires a special general meeting.',
    ]),
    ('Public officer', [
        'The Public Officer must notify IPA of any change in constitution, management, or registered address within 28 days.',
    ]),
    ('Finance and accounting', [
        'The financial year ends on 31 December each year.',
        'Income and property must be applied solely toward the Association objects, including agriculture, peace, SME, sport, and related purposes.',
        'No dividends may be paid to members.',
        'Expense reimbursement for Association business may be approved by the Committee on production of receipts.',
        'Honorarium for services beyond expenses requires an Ordinary Resolution at a general meeting.',
        'Cheques and withdrawals must be signed by any two of the President, Treasurer, Secretary, and one nominated Executive Member; no two signatories from the same immediate family may sign the same transaction.',
        'Public liability insurance must be obtained and maintained if activities such as sports, tourism, or community events pose material risk to members or the public.',
    ]),
    ('Bank accounts', [
        'Accounts must be maintained with a reputable financial institution in PNG.',
        'On incorporation, the Committee may authorize two signatories by resolution to open the first account.',
        'No single signatory may operate alone.',
        'Bank mandate changes require a Committee resolution passed at a physical meeting, with original minutes signed by the chairperson and witnessed by a Justice of the Peace or lawyer.',
        'The Treasurer must ensure bank statements are reviewed by the Committee every three months.',
    ]),
    ('Conflict of interest, audit, and donor compliance', [
        'A Committee member with an interest in a proposed contract must disclose the interest, not vote, and leave during discussion unless invited to provide information.',
        'Interests must be recorded in the minutes.',
        'In the first year, no auditor is required unless a donor or funding agreement requires one.',
        'Once annual turnover exceeds K50,000, accounts must be audited annually by a registered auditor.',
        'If a donor, government agency including DDA, or funding agreement requires an audit regardless of turnover, the Association must comply.',
        'All fundraising from DDA, NGOs, or Government must be receipted and reported in annual financial statements.',
        'Separate records must be maintained for each donor-funded project, with timely narrative and financial reports as required by funding agreements.',
    ]),
    ('Borrowing powers', [
        'The Association may borrow money for its objects.',
        'Borrowing up to K20,000 may be approved by an Ordinary Resolution of the Committee.',
        'Borrowing exceeding K20,000 requires an Ordinary Resolution at a general meeting.',
        'No borrowing may be secured against the personal property of any Committee member or member.',
        'All loans and borrowings must be recorded in minutes, including interest rate, repayment terms, and purpose.',
    ]),
    ('Meetings and voting', [
        'The AGM must be held within 90 days after financial year end to receive the President annual report, receive the Treasurer financial statement, elect the Management Committee, and present audited accounts if applicable.',
        'At least 21 days written notice must be given for meetings, including by hand-delivered letter, email, or SMS where practicable.',
        'General meeting quorum is the lesser of 20 financial members present in person or 25% of financial members present in person, but never less than 10 members.',
        'Committee meeting quorum is 4 Committee members present in person.',
        'Each financial member, or Committee member in Committee meetings, has one vote.',
        'The President has a casting vote only in case of a tie on matters not subject to presidential veto.',
        'The President may veto an Ordinary Resolution of the Committee or a General Meeting in writing within 14 days, stating reasons.',
        'A vetoed resolution has no effect unless later passed as a Special Resolution at a general meeting, which overrides the veto.',
        'The veto does not extend to Special Resolutions, elections, or disciplinary proceedings against the President.',
        'Proxy voting is not permitted unless the Committee resolves otherwise for a specific meeting where distance or conflict prevents attendance; any proxy must be written and specific to that meeting.',
    ]),
    ('Common seal, winding up, records, amendments, and indemnity', [
        'The Common Seal is kept by the Secretary and used only on Committee resolution.',
        'Winding up requires Special Resolution at a general meeting.',
        'After debts are paid, remaining assets must transfer to another youth organization or charity in Hela Province with similar objects, or to Hela Provincial Administration Community Development Division youth programs subject to IPA approval. No assets go to members.',
        'The Secretary maintains a Register of Members, retained for 7 years after a person ceases membership, and a Register of Committee Members.',
        'Minutes of all general and committee meetings must be kept and signed by the chairperson.',
        'Minutes and financial records must be retained permanently, or for at least 20 years and then as directed by IPA.',
        'Registers are available for member inspection on 7 days written notice.',
        'The Association must keep a Register of Conflicts of Interest and a Register of Assets.',
        'Amendments require Special Resolution at a general meeting, at least 21 days written notice with exact wording, and IPA registration before taking effect.',
        'Committee members are not personally liable for good-faith acts in executing the Association objects, except for fraud, gross negligence, or breach of criminal law.',
        'The Association indemnifies Committee members for liabilities, costs, and expenses incurred defending proceedings, provided the member is not found guilty of misconduct.',
        'Nothing removes or reduces any duty of care owed to members or the public under PNG law.',
    ]),
]
CONSTITUTION_SIGNATORIES = [
    ('Mr. Hipson Homai Aiyopa', 'President'),
    ('Mr. Sabastine Lema', 'Secretary'),
    ('Mr. Kemsy Matiabe', 'Public Officer'),
    ('Mrs. Caroline Anselem', 'Matron / Female Youth Representative'),
    ('Mr. Erick Tom', 'SME development, financial literacy'),
]
CONSTITUTION_WITNESS = ('Mr. Oleander Waitea (Lawyer)', '5 May 2026')
HOME_CONTACTS = [
    {'name': 'Hipson Homai Aiyopa', 'role': 'Foundation President', 'phone': '+675 7257 9632'},
    {'name': 'Sebastian Lema', 'role': 'Foundation Secretary', 'phone': '+675 7068 5927'},
    {'name': 'Kemsy Matiabe', 'role': 'Public Officer', 'phone': ''},
]
FUNDRAISING_PRIORITIES = [
    {
        'title': 'Education and personal growth',
        'summary': 'Support school fee assistance, literacy, mentoring, vocational training, IT skills, and youth leadership activities.',
    },
    {
        'title': 'Sport and youth mobilization',
        'summary': 'Equip ward youth groups for rugby league, volleyball, soccer, athletics, safe gatherings, and positive community participation.',
    },
    {
        'title': 'Agriculture and SME pathways',
        'summary': 'Back youth-led agriculture, livestock, fisheries, start-up kits, financial literacy, and small enterprise training.',
    },
    {
        'title': 'Peace and community service',
        'summary': 'Help fund reconciliation, cleanup action, awareness, environmental care, and ward-level service projects.',
    },
]
FUNDRAISING_ACCOUNTABILITY = [
    'Donations and grants are applied only to Foundation objects and youth benefit.',
    'Project spending is recorded with receipts and committee oversight.',
    'Donor-funded activities can be reported through updates, documents, photos, videos, and annual financial records.',
]

def home(request):
    today = timezone.localdate()
    homepage_video = Video.objects.filter(is_active=True, approval_status=ApprovalStatus.PUBLISHED, is_homepage_featured=True).order_by('sort_order', '-published_at').first()
    donation_account = DonationAccount.objects.filter(is_active=True, show_on_homepage=True).order_by('sort_order', 'title').first()
    return render(request, 'core/home.html', {
        'slides': list(HeroSlide.objects.filter(is_active=True).order_by('sort_order')[:6]),
        'default_slides': DEFAULT_SLIDES,
        'programs': list(Program.objects.filter(is_active=True, featured=True).order_by('sort_order')[:4]),
        'default_programs': DEFAULT_PROGRAMS,
        'news_posts': NewsPost.objects.filter(is_published=True, approval_status=ApprovalStatus.PUBLISHED).order_by('-published_at')[:3],
        'videos': Video.objects.filter(is_active=True, approval_status=ApprovalStatus.PUBLISHED).order_by('-published_at')[:3],
        'documents': Document.objects.filter(is_public=True).order_by('sort_order')[:4],
        'gallery_items': GalleryItem.objects.filter(is_active=True).order_by('sort_order')[:4],
        'gallery_videos': Video.objects.filter(is_active=True, approval_status=ApprovalStatus.PUBLISHED, category=Video.Category.YOUTH).order_by('sort_order', '-published_at')[:2],
        'upcoming_events': Event.objects.filter(is_public=True, start_date__gte=today).order_by('start_date', 'title')[:3],
        'topics': Topic.objects.filter(status=Topic.Status.APPROVED).select_related('author', 'category').order_by('-updated_at')[:4],
        'homepage_video': homepage_video,
        'home_contacts': HOME_CONTACTS,
        'donation_account': donation_account,
    })

def about(request):
    return render(request, 'core/about.html', {
        'documents': Document.objects.filter(is_public=True).order_by('sort_order'),
        'constitution_facts': CONSTITUTION_FACTS,
        'constitution_definitions': CONSTITUTION_DEFINITIONS,
        'constitution_objects': CONSTITUTION_OBJECTS,
        'constitution_powers': CONSTITUTION_POWERS,
        'constitution_committee': CONSTITUTION_COMMITTEE,
        'constitution_governance': CONSTITUTION_GOVERNANCE,
        'constitution_signatories': CONSTITUTION_SIGNATORIES,
        'constitution_witness': CONSTITUTION_WITNESS,
    })

def fundraising(request):
    return render(request, 'core/fundraising.html', {
        'gofundme_url': getattr(settings, 'GOFUNDME_URL', '').strip(),
        'fundraising_priorities': FUNDRAISING_PRIORITIES,
        'fundraising_accountability': FUNDRAISING_ACCOUNTABILITY,
        'home_contacts': HOME_CONTACTS,
    })

def contact(request):
    faqs = FAQ.objects.filter(is_active=True).order_by('sort_order')[:8]
    if request.method == 'POST':
        allowed, _ = rate_limit(request, 'contact', limit=5, window=900)
        if not allowed:
            messages.error(request, 'Too many contact messages. Please wait a few minutes and try again.')
            return redirect('core:contact')
        if request.POST.get('website', '').strip():
            messages.success(request, 'Thank you. Your message has been received by the Tebi LLG website team.')
            return redirect('core:contact')
        name = request.POST.get('name', '').strip(); email = request.POST.get('email', '').strip(); message = request.POST.get('message', '').strip()
        if name and email and message:
            send_mail(f'Tebi LLG website message from {name}', f'From: {name} <{email}>\n\n{message}', settings.DEFAULT_FROM_EMAIL, [settings.CONTACT_EMAIL], fail_silently=True)
            send_mail('Tebi LLG received your message', 'Thank you for contacting Tebi LLG. Your message has been received by the website team.', settings.DEFAULT_FROM_EMAIL, [email], fail_silently=True)
            messages.success(request, 'Thank you. Your message has been received by the Tebi LLG website team.')
            return redirect('core:contact')
        messages.error(request, 'Please complete your name, email, and message.')
    return render(request, 'core/contact.html', {'faqs': faqs})

def privacy(request): return render(request, 'core/privacy.html')
def terms(request): return render(request, 'core/terms.html')

def offline(request): return render(request, 'core/offline.html')

def healthz(request):
    payload = {
        'status': 'ok',
        'service': 'tebi-llg',
        'mode': 'lan_or_online',
        'database': 'available',
        'time': timezone.now().isoformat(),
    }
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except Exception:
        payload['status'] = 'degraded'
        payload['database'] = 'unavailable'
        return JsonResponse(payload, status=503)
    return JsonResponse(payload)

@never_cache
def service_worker(request):
    response = render(request, 'core/service-worker.js', content_type='application/javascript')
    response['Service-Worker-Allowed'] = '/'
    return response

def robots_txt(request): return HttpResponse("User-agent: *\nAllow: /\nSitemap: {scheme}://{host}/sitemap.xml\n".format(scheme=request.scheme, host=request.get_host()), content_type='text/plain')
def sitemap_xml(request):
    urls = [reverse('core:home'), reverse('core:about'), reverse('core:fundraising'), reverse('content:program_list'), reverse('content:youth_development'), reverse('content:gallery'), reverse('content:news_list'), reverse('content:video_list'), reverse('forum:topic_list'), reverse('content:document_list'), reverse('core:contact'), reverse('helpdesk:helpdesk'), reverse('core:privacy'), reverse('core:terms')]
    base = f'{request.scheme}://{request.get_host()}'
    items = ''.join(f'<url><loc>{base}{url}</loc><changefreq>weekly</changefreq><priority>0.8</priority></url>' for url in urls)
    return HttpResponse(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>', content_type='application/xml')
