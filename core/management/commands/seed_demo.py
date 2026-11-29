import os
import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import Location, OccupancySnapshot, Pallet, Shuttle, User

# (env prefix, default username, role)
DEMO_USERS = [
    ('ADMIN', 'demo_admin', User.Role.ADMIN),
    ('AUDITOR', 'demo_auditor', User.Role.AUDITOR),
    ('TECHNICIAN', 'demo_technician', User.Role.TECHNICIAN),
]

SAMPLE_PALLETS = [
    ('PAL-1001', '8901000000011', 'Steel Bolts M8', 500, 'B2'),
    ('PAL-1002', '8901000000028', 'Copper Wire 2mm', 120, 'C3'),
    ('PAL-1003', '8901000000035', 'LED Panels', 80, 'D4'),
    ('PAL-1004', '8901000000042', 'Cable Ties', 1000, 'E1'),
]


class Command(BaseCommand):
    help = 'Create demo users, locations, shuttle, sample pallets and 7-day history. Safe to re-run.'

    @transaction.atomic
    def handle(self, *args, **options):
        self.seed_locations()
        self.seed_users()
        self.seed_shuttle()
        self.seed_pallets()
        self.seed_history()
        self.stdout.write(self.style.SUCCESS('Demo data ready.'))

    def seed_locations(self):
        for col in 'ABCDE':
            for row in range(1, 6):
                code = f'{col}{row}'
                Location.objects.get_or_create(
                    code=code, defaults={'is_transfer': code == 'A1'}
                )

    def seed_users(self):
        for prefix, default_username, role in DEMO_USERS:
            username = os.environ.get(f'EVAL_{prefix}_USERNAME', default_username)
            password = os.environ.get(f'EVAL_{prefix}_PASSWORD')
            if not password:
                self.stdout.write(self.style.WARNING(
                    f'EVAL_{prefix}_PASSWORD not set - skipping {username}'))
                continue
            user, _ = User.objects.update_or_create(
                username=username,
                defaults={'role': role, 'is_active': True, 'is_staff': role == User.Role.ADMIN},
            )
            user.set_password(password)
            user.save()

    def seed_shuttle(self):
        Shuttle.objects.get_or_create(
            identifier='SHUTTLE-01',
            defaults={'status': 'idle', 'battery_percent': 87},
        )

    def seed_pallets(self):
        for number, barcode, item, qty, code in SAMPLE_PALLETS:
            location = Location.objects.get(code=code)
            if Pallet.objects.filter(location=location).exists():
                continue
            if Pallet.objects.filter(pallet_number=number, is_active=True).exists():
                continue
            Pallet.objects.create(
                pallet_number=number, barcode=barcode, item_name=item,
                quantity=qty, location=location,
            )

    def seed_history(self):
        # Fixed seed -> same sample values on every run.
        rng = random.Random(42)
        today = timezone.localdate()
        for days_ago in range(6, 0, -1):
            occupied = rng.randint(3, 14)
            OccupancySnapshot.objects.update_or_create(
                date=today - timedelta(days=days_ago),
                defaults={'occupied': occupied, 'free': 24 - occupied},
            )