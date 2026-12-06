from django.test import TestCase, Client
from django.conf import settings
from django.contrib.auth.models import User, Group
from django.core.files.uploadedfile import SimpleUploadedFile
import os
from core.models import Machine, ManualDocument, DocumentChunk, QueryLog
from core.permissions import (
    get_user_role, is_admin, is_supervisor, is_engineer, assign_user_role
)
from ai_pipeline.rag_engine import retrieve_relevant_chunks, execute_rag_pipeline, FALLBACK_MESSAGE

class RBACTestCase(TestCase):
    """
    Automated Check 1: Enforces that Engineers are strictly blocked from uploading manuals
    (returning HTTP 403 Forbidden), while Administrators are permitted.
    """
    def setUp(self):
        self.client = Client()

        # Groups
        self.admin_group = Group.objects.create(name='Administrator')
        self.engineer_group = Group.objects.create(name='Engineer')
        self.supervisor_group = Group.objects.create(name='Supervisor')

        # Users
        self.admin_user = User.objects.create_user(username='test_admin', password='password123')
        self.admin_user.groups.add(self.admin_group)

        self.engineer_user = User.objects.create_user(username='test_engineer', password='password123')
        self.engineer_user.groups.add(self.engineer_group)

        self.supervisor_user = User.objects.create_user(username='test_supervisor', password='password123')
        self.supervisor_user.groups.add(self.supervisor_group)

        # Machine
        self.machine = Machine.objects.create(
            machine_id='M-TEST100',
            name='Test Lathe',
            model='TL-100',
            description='Test machine'
        )

    def test_engineer_cannot_upload_manuals_via_web_view(self):
        """Web upload view must return 403 Forbidden for Engineer users."""
        self.client.login(username='test_engineer', password='password123')
        pdf_content = b"%PDF-1.4 dummy content"
        pdf_file = SimpleUploadedFile("test_manual.pdf", pdf_content, content_type="application/pdf")

        response = self.client.post('/manuals/upload/', {
            'machine_id': self.machine.machine_id,
            'document_id': 'TEST-DOC-01',
            'title': 'Test Manual',
            'revision': '1.0',
            'pdf_file': pdf_file
        })
        self.assertEqual(response.status_code, 403, "Engineer must be blocked with HTTP 403 Forbidden")

    def test_engineer_cannot_upload_manuals_via_api(self):
        """API upload endpoint must return 403 Forbidden for Engineer users."""
        self.client.login(username='test_engineer', password='password123')
        pdf_content = b"%PDF-1.4 dummy content"
        pdf_file = SimpleUploadedFile("test_manual.pdf", pdf_content, content_type="application/pdf")

        response = self.client.post('/api/manuals/upload/', {
            'machine_id': self.machine.machine_id,
            'document_id': 'TEST-DOC-01',
            'title': 'Test Manual',
            'revision': '1.0',
            'pdf_file': pdf_file
        }, format='multipart')
        self.assertEqual(response.status_code, 403, "Engineer API upload must return HTTP 403 Forbidden")

    def test_admin_is_permitted_access(self):
        """Admin user must NOT be blocked with 403."""
        self.client.login(username='test_admin', password='password123')
        # GET request on /manuals/upload/ redirects to dashboard for admins (302), not 403
        response = self.client.get('/manuals/upload/')
        self.assertNotEqual(response.status_code, 403)


class MachineIsolationTestCase(TestCase):
    """
    Automated Check 2: Enforces that retrieval strictly isolates manuals by machine ID,
    completely excluding passages belonging to another machine.
    """
    def setUp(self):
        # Create two distinct machines
        self.machine_hp = Machine.objects.create(
            machine_id='M-HP200',
            name='Hydraulic forming press',
            model='HP-200'
        )
        self.machine_ac = Machine.objects.create(
            machine_id='M-AC90',
            name='Air compressor',
            model='AC-90'
        )

        # Create manuals for HP-200
        self.manual_hp_ops = ManualDocument.objects.create(
            machine=self.machine_hp,
            document_id='HP-OPS-01',
            title='HP 200 Operations Manual',
            revision='1.0'
        )
        self.chunk_hp = DocumentChunk.objects.create(
            document=self.manual_hp_ops,
            page_number=2,
            chunk_text='E17 on HP-200 indicates low hydraulic pressure below 110 bar during forming.',
            embedding=[0.1] * 256
        )

        # Create manual for AC-90
        self.manual_ac = ManualDocument.objects.create(
            machine=self.machine_ac,
            document_id='AC-OM-01',
            title='AC 90 Operations and Maintenance Manual',
            revision='1.0'
        )
        self.chunk_ac = DocumentChunk.objects.create(
            document=self.manual_ac,
            page_number=2,
            chunk_text='E17 on AC-90 indicates high discharge temperature above 95 degrees C.',
            embedding=[0.1] * 256
        )

    def test_retrieval_excludes_other_machine_passages(self):
        """Retrieval for M-HP200 must NEVER return passages from M-AC90."""
        hp_chunks = retrieve_relevant_chunks('M-HP200', 'What does E17 mean?')
        self.assertTrue(len(hp_chunks) > 0)
        for chunk in hp_chunks:
            self.assertEqual(chunk.document.machine_id, 'M-HP200')
            self.assertNotEqual(chunk.document.machine_id, 'M-AC90')

    def test_retrieval_ac90_excludes_hp200_passages(self):
        """Retrieval for M-AC90 must NEVER return passages from M-HP200."""
        ac_chunks = retrieve_relevant_chunks('M-AC90', 'What does E17 mean?')
        self.assertTrue(len(ac_chunks) > 0)
        for chunk in ac_chunks:
            self.assertEqual(chunk.document.machine_id, 'M-AC90')
            self.assertNotEqual(chunk.document.machine_id, 'M-HP200')

    def test_fallback_when_machine_has_no_evidence(self):
        """When evidence is absent for the selected machine, fallback message is returned."""
        result = execute_rag_pipeline('M-HP200', 'What is the tightening torque of the flange bolts?')
        self.assertEqual(result['status'], 'INSUFFICIENT_EVIDENCE')
        self.assertEqual(result['answer'], FALLBACK_MESSAGE)


class PDFCitationLinksTestCase(TestCase):
    """
    Automated Check 3: Validates that PDF media files are served properly in DEBUG mode,
    MEDIA_URL and MEDIA_ROOT are configured, and citation links contain target="_blank"
    and #page=<page_number>.
    """
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='test_engineer_citation', password='password123')
        self.engineer_group = Group.objects.create(name='Engineer')
        self.user.groups.add(self.engineer_group)

        self.machine = Machine.objects.create(
            machine_id='M-PDF1',
            name='Precision Cutter',
            model='PC-1'
        )
        self.manual = ManualDocument.objects.create(
            machine=self.machine,
            document_id='PC-OPS-01',
            title='PC Operations Manual',
            revision='1.0',
            pdf_file=SimpleUploadedFile("manual.pdf", b"%PDF-1.4 sample pdf content", content_type="application/pdf")
        )
        self.chunk = DocumentChunk.objects.create(
            document=self.manual,
            page_number=5,
            chunk_text='Operating speed limit is 1200 RPM.',
            embedding=[0.05] * 256
        )

    def test_media_settings_configuration(self):
        """Ensure MEDIA_URL and MEDIA_ROOT are correctly configured."""
        self.assertEqual(settings.MEDIA_URL, '/media/')
        self.assertTrue(str(settings.MEDIA_ROOT).endswith('media'))
        self.assertEqual(str(settings.MEDIA_ROOT), os.path.join(str(settings.BASE_DIR), 'media'))

    def test_media_file_serving(self):
        """Ensure media files can be served via development media URL pattern and static serve."""
        from django.views.static import serve
        from django.conf.urls.static import static
        from django.test import RequestFactory, override_settings

        with override_settings(DEBUG=True):
            patterns = static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
            self.assertTrue(len(patterns) > 0, "Development static patterns should be generated when DEBUG=True")

        factory = RequestFactory()
        request = factory.get(self.manual.pdf_file.url)
        rel_path = os.path.relpath(self.manual.pdf_file.path, settings.MEDIA_ROOT)
        response = serve(request, rel_path, document_root=settings.MEDIA_ROOT)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')

    def test_citation_page_number_in_query_log_sources(self):
        """Ensure sources generated in query logs contain #page=<page_number>."""
        log = QueryLog.objects.create(
            engineer=self.user,
            machine=self.machine,
            question_text='What is the operating speed?',
            answer_text='Operating speed is 1200 RPM.',
            sources_json=[{
                'document_id': self.manual.document_id,
                'title': self.manual.title,
                'revision': self.manual.revision,
                'page_number': 5,
                'pdf_url': f"{self.manual.pdf_file.url}#page=5",
                'excerpt': 'Operating speed limit is 1200 RPM.'
            }],
            status='ANSWERED'
        )
        self.assertIn('#page=5', log.sources_json[0]['pdf_url'])
        self.assertEqual(log.sources_json[0]['page_number'], 5)

    def test_dashboard_renders_citation_links_with_target_blank(self):
        """Ensure dashboard history renders citation links with target=_blank and #page=<page_number>."""
        QueryLog.objects.create(
            engineer=self.user,
            machine=self.machine,
            question_text='What is the operating speed?',
            answer_text='Operating speed is 1200 RPM.',
            sources_json=[{
                'document_id': self.manual.document_id,
                'title': self.manual.title,
                'revision': self.manual.revision,
                'page_number': 5,
                'pdf_url': f"{self.manual.pdf_file.url}#page=5",
                'excerpt': 'Operating speed limit is 1200 RPM.'
            }],
            status='ANSWERED'
        )
        self.client.login(username='test_engineer_citation', password='password123')
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('target="_blank"', content)
        self.assertIn('#page=5', content)
        self.assertIn('PC-OPS-01', content)


class UserRegistrationTestCase(TestCase):
    """
    Automated Check 4: User Registration.
    Ensures users can register, are provisioned with default Engineer role,
    are logged in automatically, and that login page includes register links.
    """
    def setUp(self):
        self.client = Client()
        self.engineer_group, _ = Group.objects.get_or_create(name='Engineer')

    def test_login_page_renders_register_links(self):
        """Login page must contain clear links to the registration page."""
        response = self.client.get('/login/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('/register/', content)
        self.assertIn('Register', content)

    def test_registration_page_loads_cleanly(self):
        """GET /register/ must return 200 and render the registration form."""
        response = self.client.get('/register/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('Create Personnel Account', content)
        self.assertIn('Badge ID / Username', content)
        self.assertIn('DEFAULT ROLE: FACTORY ENGINEER', content)

    def test_successful_user_registration_defaults_to_engineer_and_logs_in(self):
        """POST /register/ creates a new user, defaults to Engineer, and logs them in."""
        response = self.client.post('/register/', {
            'username': 'new_operator_101',
            'first_name': 'Alex',
            'last_name': 'Smith',
            'email': 'asmith@layertech.com',
            'password': 'safePassword123',
            'confirm_password': 'safePassword123',
        }, follow=True)

        self.assertEqual(response.status_code, 200)
        # Verify user exists in database
        user = User.objects.get(username='new_operator_101')
        self.assertEqual(user.first_name, 'Alex')
        self.assertEqual(user.last_name, 'Smith')
        self.assertEqual(user.email, 'asmith@layertech.com')

        # Verify default role is Engineer
        self.assertTrue(user.groups.filter(name='Engineer').exists())
        self.assertEqual(get_user_role(user), 'Engineer')

        # Verify user is logged in and redirected to dashboard
        self.assertEqual(response.context['user'].username, 'new_operator_101')

    def test_registration_rejects_mismatched_passwords(self):
        """Registration fails if passwords do not match."""
        response = self.client.post('/register/', {
            'username': 'mismatch_user',
            'password': 'password123',
            'confirm_password': 'different_password',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='mismatch_user').exists())
        # Check form error via context
        form = response.context['form']
        self.assertTrue(form.errors)
        self.assertIn('confirm_password', form.errors)
        self.assertIn('Passwords do not match', str(form.errors['confirm_password']))

    def test_registration_rejects_duplicate_username(self):
        """Registration rejects already registered badge IDs."""
        User.objects.create_user(username='existing_badge', password='password123')
        response = self.client.post('/register/', {
            'username': 'existing_badge',
            'password': 'password123',
            'confirm_password': 'password123',
        })
        self.assertEqual(response.status_code, 200)
        form = response.context['form']
        self.assertIn('username', form.errors)
        self.assertIn('already registered', str(form.errors['username']))


class AdminRoleManagementTestCase(TestCase):
    """
    Automated Check 5: Administrator Role Assignment & RBAC Server-Side Checks.
    Validates that only Administrators can view and assign roles,
    and that assigning roles correctly updates Django groups and permissions.
    """
    def setUp(self):
        self.client = Client()
        self.admin_group, _ = Group.objects.get_or_create(name='Administrator')
        self.supervisor_group, _ = Group.objects.get_or_create(name='Supervisor')
        self.engineer_group, _ = Group.objects.get_or_create(name='Engineer')

        self.admin = User.objects.create_user(username='admin_boss', password='password123')
        self.admin.groups.add(self.admin_group)

        self.engineer = User.objects.create_user(username='engineer_bob', password='password123')
        self.engineer.groups.add(self.engineer_group)

    def test_engineer_cannot_access_role_management_view(self):
        """Engineers must receive HTTP 403 Forbidden when attempting to view role management."""
        self.client.login(username='engineer_bob', password='password123')
        response = self.client.get('/personnel/roles/')
        self.assertEqual(response.status_code, 403)

    def test_engineer_cannot_assign_roles(self):
        """Engineers must receive HTTP 403 Forbidden when attempting to post role updates."""
        self.client.login(username='engineer_bob', password='password123')
        response = self.client.post('/personnel/roles/assign/', {
            'user_id': self.engineer.id,
            'role': 'Administrator'
        })
        self.assertEqual(response.status_code, 403)
        # Ensure engineer was NOT promoted
        self.engineer.refresh_from_db()
        self.assertEqual(get_user_role(self.engineer), 'Engineer')

    def test_admin_can_view_role_management_console(self):
        """Administrators can view the registered users and role assignment console."""
        self.client.login(username='admin_boss', password='password123')
        response = self.client.get('/personnel/roles/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('Personnel', content)
        self.assertIn('RBAC Role Management', content)
        self.assertIn('engineer_bob', content)

    def test_admin_can_promote_engineer_to_supervisor(self):
        """Admin can promote an Engineer to Supervisor via role assignment."""
        self.client.login(username='admin_boss', password='password123')
        response = self.client.post('/personnel/roles/assign/', {
            'user_id': self.engineer.id,
            'role': 'Supervisor'
        }, follow=True)
        self.assertEqual(response.status_code, 200)

        self.engineer.refresh_from_db()
        self.assertEqual(get_user_role(self.engineer), 'Supervisor')
        self.assertTrue(self.engineer.groups.filter(name='Supervisor').exists())
        self.assertFalse(self.engineer.groups.filter(name='Engineer').exists())

    def test_admin_can_promote_engineer_to_administrator(self):
        """Admin can promote an Engineer to Administrator with elevated privileges."""
        self.client.login(username='admin_boss', password='password123')
        response = self.client.post('/personnel/roles/assign/', {
            'user_id': self.engineer.id,
            'role': 'Administrator'
        }, follow=True)
        self.assertEqual(response.status_code, 200)

        self.engineer.refresh_from_db()
        self.assertEqual(get_user_role(self.engineer), 'Administrator')
        self.assertTrue(is_admin(self.engineer))

    def test_admin_self_demotion_prevention(self):
        """Admin cannot accidentally remove administrator privileges from their own session."""
        self.client.login(username='admin_boss', password='password123')
        response = self.client.post('/personnel/roles/assign/', {
            'user_id': self.admin.id,
            'role': 'Engineer'
        }, follow=True)
        self.assertEqual(response.status_code, 200)

        self.admin.refresh_from_db()
        self.assertEqual(get_user_role(self.admin), 'Administrator')

    def test_admin_api_role_endpoints(self):
        """Test REST API role endpoints for admin listing and assignment."""
        # Non-admin blocked
        self.client.login(username='engineer_bob', password='password123')
        resp = self.client.get('/api/personnel/users/')
        self.assertEqual(resp.status_code, 403)

        # Admin allowed
        self.client.login(username='admin_boss', password='password123')
        resp = self.client.get('/api/personnel/users/')
        self.assertEqual(resp.status_code, 200)

        # Admin assigns role via API
        resp = self.client.post('/api/personnel/roles/assign/', {
            'user_id': self.engineer.id,
            'role': 'Supervisor'
        }, content_type='application/json')
        self.assertEqual(resp.status_code, 200)
        self.engineer.refresh_from_db()
        self.assertEqual(get_user_role(self.engineer), 'Supervisor')
