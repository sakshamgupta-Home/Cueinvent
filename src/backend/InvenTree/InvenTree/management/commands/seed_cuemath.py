"""Seed Cuemath D2C configuration into an InvenTree instance.

This is the "configure, don't strip" entrypoint for the Cueinvent fork. It is
idempotent: run it as many times as you like. It does NOT delete any core code or
data -- it only tailors the running instance to the Cuemath D2C use case described
in the project spec:

  * toggle system settings (hide modules we don't use, enable the ones we do)
  * create ``Operator`` and ``Admin`` permission groups (the warehouse operator gets
    a stock-only view -- the <=3-tap screen)
  * seed the three stock locations (India warehouse / in-transit / Amazon FBA mirror)
  * seed one sample SKU + opening stock so the dashboard shows real numbers

Usage:
    python manage.py seed_cuemath            # apply everything
    python manage.py seed_cuemath --no-sample  # skip the demo SKU/stock
"""

from decimal import Decimal

from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction

import structlog

logger = structlog.get_logger('inventree')


# --- System settings: what the UI shows ------------------------------------
# Build orders / BOM have NO global toggle -- they are hidden via the permission
# groups below (we simply never grant the 'build'/'bom' ruleset).
SETTINGS = {
    # Off: modules outside the Cuemath D2C v1 scope
    'STOCKTAKE_ENABLE': False,
    'PROJECT_CODES_ENABLED': False,
    # On: modules we rely on
    'RETURNORDER_ENABLED': True,   # RTO flow
    'TRANSFERORDER_ENABLED': True,  # bulk -> Amazon (paired +/-)
    'BARCODE_ENABLE': True,
    'LABEL_ENABLE': True,
    'REPORT_ENABLE': True,
    'ENABLE_PLUGINS_SCHEDULE': True,  # required for the daily DRR Slack job
}

# --- Permission groups: who sees what --------------------------------------
# Each entry: ruleset name -> (can_view, can_add, can_change, can_delete)
ADMIN_RULES = 'ALL'  # full access to every ruleset
OPERATOR_RULES = {
    'stock': (True, True, True, False),       # operator records movements
    'stock_location': (True, False, False, False),
    'part': (True, False, False, False),
    'sales_order': (True, True, True, False),  # pack/dispatch orders
    'purchase_order': (True, False, False, False),
    'return_order': (True, True, True, False),  # receive RTOs
    'transfer_order': (True, False, False, False),
}

# --- Stock locations (the three buckets) -----------------------------------
LOCATIONS = [
    ('IN-WH', 'India warehouse (production lands here)'),
    ('TRANSIT-AMZ', 'In-transit: bulk freight en route to Amazon US'),
    ('AMZ-US', 'Amazon US FBA (mirror of Amazon stock)'),
]


class Command(BaseCommand):
    """Apply the Cuemath D2C configuration to this InvenTree instance."""

    help = 'Seed Cuemath D2C configuration (settings, roles, locations, sample SKU).'

    def add_arguments(self, parser):
        """Command arguments."""
        parser.add_argument(
            '--no-sample',
            action='store_true',
            help='Do not create the demo SKU and opening stock.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        """Run the seed steps. Idempotent."""
        self.stdout.write(self.style.MIGRATE_HEADING('Seeding Cuemath D2C configuration'))
        self._apply_settings()
        self._create_groups()
        self._create_locations()
        if not options['no_sample']:
            self._create_sample_sku()
        self.stdout.write(self.style.SUCCESS('Cuemath seed complete.'))

    # ------------------------------------------------------------------ #
    def _apply_settings(self):
        from common.models import InvenTreeSetting

        for key, value in SETTINGS.items():
            try:
                InvenTreeSetting.set_setting(key, value, change_user=None)
                self.stdout.write(f'  setting {key} = {value}')
            except Exception as exc:  # pragma: no cover - setting may not exist on all versions
                logger.warning('Could not set %s: %s', key, exc)
                self.stdout.write(self.style.WARNING(f'  skipped {key} ({exc})'))

    # ------------------------------------------------------------------ #
    def _create_groups(self):
        from users.models import RuleSet
        from users.ruleset import RULESET_NAMES

        # Admin: full access to every ruleset
        admin, _ = Group.objects.get_or_create(name='Admin')
        for name in RULESET_NAMES:
            rs, _ = RuleSet.objects.get_or_create(group=admin, name=name)
            rs.can_view = rs.can_add = rs.can_change = rs.can_delete = True
            rs.save()
        self.stdout.write(f'  group "Admin" -> {len(RULESET_NAMES)} rulesets (full)')

        # Operator: stock-focused, view-only elsewhere; Build/BOM intentionally omitted
        operator, _ = Group.objects.get_or_create(name='Operator')
        for name, (v, a, c, d) in OPERATOR_RULES.items():
            rs, _ = RuleSet.objects.get_or_create(group=operator, name=name)
            rs.can_view, rs.can_add, rs.can_change, rs.can_delete = v, a, c, d
            rs.save()
        self.stdout.write(
            f'  group "Operator" -> {len(OPERATOR_RULES)} rulesets (Build/BOM hidden)'
        )

    # ------------------------------------------------------------------ #
    def _create_locations(self):
        from stock.models import StockLocation

        for name, desc in LOCATIONS:
            loc, created = StockLocation.objects.get_or_create(
                name=name, defaults={'description': desc}
            )
            verb = 'created' if created else 'exists'
            self.stdout.write(f'  location {name} ({verb})')

    # ------------------------------------------------------------------ #
    def _create_sample_sku(self):
        from decimal import Decimal as D

        from part.models import Part, PartCategory
        from stock.models import StockItem, StockLocation

        category, _ = PartCategory.objects.get_or_create(
            name='Products', defaults={'description': 'Sellable D2C products'}
        )
        part, created = Part.objects.get_or_create(
            IPN='NECK-PRO-STD-V6',
            defaults={
                'name': 'Neck Pro (Standard, v6)',
                'description': 'Sample D2C product SKU',
                'category': category,
                'units': 'each',
                'salable': True,
                'purchaseable': True,
                'component': False,
                'assembly': False,
                'active': True,
                'minimum_stock': D('370'),  # reorder point from the spec's worked example
            },
        )
        self.stdout.write(
            f'  SKU {part.IPN} ({"created" if created else "exists"})'
        )

        # Load opening stock into IN-WH if none exists yet
        in_wh = StockLocation.objects.filter(name='IN-WH').first()
        if in_wh and not StockItem.objects.filter(part=part, location=in_wh).exists():
            StockItem.objects.create(part=part, location=in_wh, quantity=Decimal('400'))
            self.stdout.write('  opening stock: 400 units into IN-WH')
        else:
            self.stdout.write('  opening stock: already present (skipped)')
