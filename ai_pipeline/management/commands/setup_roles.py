from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group

class Command(BaseCommand):
    help = 'Sets up RBAC groups (Administrator, Engineer, Supervisor) and default test users'

    def handle(self, *args, **options):
        self.stdout.write("Setting up RBAC groups and users...")

        # 1. Create or get Groups
        admin_group, _ = Group.objects.get_or_create(name='Administrator')
        engineer_group, _ = Group.objects.get_or_create(name='Engineer')
        supervisor_group, _ = Group.objects.get_or_create(name='Supervisor')

        # 2. Create Administrator User
        admin_user, created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@layeredtech.internal',
                'first_name': 'Chief',
                'last_name': 'Administrator',
                'is_staff': True,
                'is_superuser': True,
            }
        )
        admin_user.set_password('admin123')
        admin_user.is_staff = True
        admin_user.is_superuser = True
        admin_user.save()
        admin_user.groups.add(admin_group)
        self.stdout.write(self.style.SUCCESS(f"Configured Administrator user: admin / admin123"))

        # 3. Create Engineer User
        engineer_user, created = User.objects.get_or_create(
            username='engineer',
            defaults={
                'email': 'engineer@layeredtech.internal',
                'first_name': 'Lead',
                'last_name': 'Engineer',
            }
        )
        engineer_user.set_password('engineer123')
        engineer_user.save()
        engineer_user.groups.clear()
        engineer_user.groups.add(engineer_group)
        self.stdout.write(self.style.SUCCESS(f"Configured Engineer user: engineer / engineer123"))

        # 4. Create Supervisor User
        supervisor_user, created = User.objects.get_or_create(
            username='supervisor',
            defaults={
                'email': 'supervisor@layeredtech.internal',
                'first_name': 'Operations',
                'last_name': 'Supervisor',
            }
        )
        supervisor_user.set_password('supervisor123')
        supervisor_user.save()
        supervisor_user.groups.clear()
        supervisor_user.groups.add(supervisor_group)
        self.stdout.write(self.style.SUCCESS(f"Configured Supervisor user: supervisor / supervisor123"))

        self.stdout.write(self.style.SUCCESS("All RBAC roles and users successfully configured!"))
