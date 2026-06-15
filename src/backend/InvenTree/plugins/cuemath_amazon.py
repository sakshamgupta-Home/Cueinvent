"""Cuemath Amazon FBA connector (SCAFFOLD).

Goal (spec R4/R10): mirror Amazon FBA stock and daily sales into the AMZ-US
location, so the single dashboard shows Amazon stock alongside India warehouse and
in-transit stock. Amazon remains authoritative for its own warehouse; we mirror.

STATUS: scaffold. Settings + daily schedule are wired; the SP-API body is a TODO.
NOTE: Amazon SP-API developer registration has approval lead time — start that
request early (per the spec).
"""

from django.utils.translation import gettext_lazy as _

import structlog

from plugin import InvenTreePlugin
from plugin.mixins import ScheduleMixin, SettingsMixin

logger = structlog.get_logger('inventree')


class CuemathAmazonPlugin(ScheduleMixin, SettingsMixin, InvenTreePlugin):
    """Mirror Amazon FBA inventory and sales into the AMZ-US location."""

    NAME = 'CuemathAmazon'
    SLUG = 'cuemath-amazon'
    TITLE = _('Cuemath Amazon FBA Connector')
    AUTHOR = 'Cuemath'
    DESCRIPTION = _('Daily mirror of Amazon FBA stock + sales into AMZ-US.')
    VERSION = '0.1.0'

    SETTINGS = {
        'SP_API_REFRESH_TOKEN': {
            'name': _('SP-API refresh token'),
            'description': _('Selling Partner API refresh token'),
            'protected': True,
        },
        'SP_API_CLIENT_ID': {
            'name': _('SP-API client id'),
            'description': _('LWA client id'),
            'protected': True,
        },
        'SP_API_CLIENT_SECRET': {
            'name': _('SP-API client secret'),
            'description': _('LWA client secret'),
            'protected': True,
        },
        'MARKETPLACE_ID': {
            'name': _('Marketplace id'),
            'description': _('e.g. ATVPDKIKX0DER for Amazon US'),
            'default': 'ATVPDKIKX0DER',
        },
    }

    SCHEDULED_TASKS = {
        'mirror_fba': {
            'func': 'mirror_fba',
            'schedule': 'D',
        },
    }

    def mirror_fba(self, *args, **kwargs):
        """Mirror Amazon FBA inventory + sales into AMZ-US.

        TODO (needs SP-API credentials):
          1. Pull FBA Inventory report -> set AMZ-US stock per SKU (reconcile delta).
          2. Pull daily Orders/sales -> append SALE_AMAZON_OUT per day from AMZ-US.
          3. Weekly: compare our AMZ-US mirror vs Amazon's report; alert on drift.
        """
        logger.info('Cuemath Amazon FBA mirror (scaffold — not yet processing)')
        return None
