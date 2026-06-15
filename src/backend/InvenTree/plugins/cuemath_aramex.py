"""Cuemath Aramex connector (SCAFFOLD).

Goal (spec R5): the deduction trigger. A daily T-1 job reads yesterday's Aramex
pickup manifest and writes one SALE_WEBSITE_OUT movement per tracking number,
deducting from IN-WH. Idempotency is keyed on ``tracking_no`` so re-running the
job never double-deducts (kills the double-deduction trap).

STATUS: scaffold. Settings + daily schedule are wired; the ingestion body is a
TODO that activates once Aramex portal/API access is provided.
"""

from django.utils.translation import gettext_lazy as _

import structlog

from plugin import InvenTreePlugin
from plugin.mixins import ScheduleMixin, SettingsMixin

logger = structlog.get_logger('inventree')


class CuemathAramexPlugin(ScheduleMixin, SettingsMixin, InvenTreePlugin):
    """Ingest the daily Aramex T-1 manifest as the website-sale deduction trigger."""

    NAME = 'CuemathAramex'
    SLUG = 'cuemath-aramex'
    TITLE = _('Cuemath Aramex Connector')
    AUTHOR = 'Cuemath'
    DESCRIPTION = _('Daily T-1 manifest ingestion; deducts website sales from IN-WH.')
    VERSION = '0.1.0'

    SETTINGS = {
        'ARAMEX_ACCOUNT': {
            'name': _('Aramex account number'),
            'description': _('Account/entity used for the pickup manifest'),
        },
        'ARAMEX_API_KEY': {
            'name': _('Aramex API key / portal token'),
            'description': _('Credentials to fetch the daily manifest'),
            'protected': True,
        },
    }

    SCHEDULED_TASKS = {
        # 09:00 IST daily job ingests yesterday's (T-1) manifest
        'ingest_manifest': {
            'func': 'ingest_manifest',
            'schedule': 'D',
        },
    }

    def ingest_manifest(self, *args, **kwargs):
        """Ingest yesterday's Aramex manifest.

        TODO (needs credentials):
          1. Fetch yesterday's manifest (tracking_no, order ref, pieces, date).
          2. For each tracking_no: skip if a movement already references it
             (idempotency key = tracking_no).
          3. Match to the SalesOrder; append SALE_WEBSITE_OUT (-qty) from IN-WH.
          4. Flag manifest lines with no matching order (reconciliation alert).
        """
        logger.info('Cuemath Aramex manifest ingestion (scaffold — not yet processing)')
        return None
