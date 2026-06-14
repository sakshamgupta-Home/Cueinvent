"""Cuemath DRR daily report plugin (FULLY FUNCTIONAL).

Computes, per salable SKU, the figures from the project spec and pushes a daily
heartbeat to Slack:

  * DRR (Daily Run Rate)  = units sold per day, over a rolling window
  * Days of cover         = current sellable stock / DRR
  * Reorder check         = stock <= reorder point (Part.minimum_stock)

"Units sold" is read from the append-only ledger: ``StockItemTracking`` entries
whose ``tracking_type`` is SHIPPED_AGAINST_SALES_ORDER (60) or SENT_TO_CUSTOMER
(100), summing the ``deltas['removed']`` quantity. Nothing is hand-typed.

Slack delivery uses an Incoming Webhook URL (configured in the plugin settings),
modelled on InvenTree's built-in ``InvenTreeSlackNotifications`` plugin.
"""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

import requests
import structlog

from plugin import InvenTreePlugin
from plugin.mixins import ScheduleMixin, SettingsMixin

logger = structlog.get_logger('inventree')

# Ledger codes that represent an outbound sale (see stock/status_codes.py)
SALE_CODES = [60, 100]  # SHIPPED_AGAINST_SALES_ORDER, SENT_TO_CUSTOMER


def _units_sold(part, days):
    """Sum units sold for a Part over the last ``days`` days, read from the ledger."""
    from stock.models import StockItemTracking

    since = timezone.now() - timedelta(days=days)
    entries = StockItemTracking.objects.filter(
        part=part, tracking_type__in=SALE_CODES, date__gte=since
    )
    total = Decimal(0)
    for entry in entries:
        removed = (entry.deltas or {}).get('removed')
        if removed:
            try:
                total += Decimal(str(removed))
            except (TypeError, ValueError):
                continue
    return total


def compute_report(lead_time_days=30, safety_days=7, window_days=7):
    """Build the daily DRR report for every salable SKU.

    Returns a tuple ``(summary_text, rows)`` where rows is a list of dicts.
    """
    from part.models import Part

    rows = []
    for part in Part.objects.filter(salable=True, active=True):
        sold_7 = _units_sold(part, 7)
        sold_30 = _units_sold(part, 30)
        drr_7 = (sold_7 / Decimal(7)) if sold_7 else Decimal(0)
        drr_30 = (sold_30 / Decimal(30)) if sold_30 else Decimal(0)
        # Use the configurable window as the headline DRR
        sold_win = _units_sold(part, window_days)
        drr = (sold_win / Decimal(window_days)) if window_days else Decimal(0)

        stock = Decimal(str(part.total_stock or 0))
        days_cover = (stock / drr) if drr > 0 else None
        # Reorder point: prefer Part.minimum_stock if set, else compute from spec math
        rop = Decimal(str(part.minimum_stock or 0))
        if rop <= 0:
            rop = (drr * Decimal(lead_time_days)) + (drr * Decimal(safety_days))
        needs_reorder = stock <= rop and rop > 0

        rows.append({
            'sku': part.IPN or part.name,
            'name': part.name,
            'drr': drr,
            'drr_7': drr_7,
            'drr_30': drr_30,
            'stock': stock,
            'days_cover': days_cover,
            'rop': rop,
            'needs_reorder': needs_reorder,
        })

    # Build a readable Slack/plaintext summary
    lines = ['*Cuemath IMS - Daily Inventory Report*']
    if not rows:
        lines.append('_No salable SKUs found._')
    for r in rows:
        cover = f'{r["days_cover"]:.0f}d' if r['days_cover'] is not None else '∞'
        flag = '  :rotating_light: *REORDER NOW*' if r['needs_reorder'] else ''
        lines.append(
            f"• *{r['sku']}* — stock {r['stock']:.0f} | "
            f"DRR {r['drr']:.2f}/day (7d {r['drr_7']:.2f}, 30d {r['drr_30']:.2f}) | "
            f"cover {cover} | ROP {r['rop']:.0f}{flag}"
        )
    return '\n'.join(lines), rows


def post_to_slack(webhook_url, text):
    """POST a message to a Slack incoming webhook. Returns True on success."""
    if not webhook_url:
        logger.warning('Cuemath DRR: no Slack webhook configured; skipping send')
        return False
    try:
        resp = requests.post(webhook_url, json={'text': text}, timeout=15)
        if resp.ok:
            return True
        logger.error('Cuemath DRR: Slack returned %s: %s', resp.status_code, resp.text)
        return False
    except Exception as exc:  # noqa: BLE001
        logger.exception('Cuemath DRR: failed to post to Slack: %s', exc)
        return False


class CuemathDRRReportPlugin(ScheduleMixin, SettingsMixin, InvenTreePlugin):
    """Daily DRR / days-of-cover / reorder report pushed to Slack."""

    NAME = 'CuemathDRRReport'
    SLUG = 'cuemath-drr-report'
    TITLE = _('Cuemath DRR Daily Report')
    AUTHOR = 'Cuemath'
    DESCRIPTION = _('Computes Daily Run Rate, days of cover and reorder alerts; posts to Slack.')
    VERSION = '0.1.0'

    SETTINGS = {
        'SLACK_WEBHOOK_URL': {
            'name': _('Slack Incoming Webhook URL'),
            'description': _('URL used to post the daily report to a Slack channel'),
            'protected': True,
        },
        'LEAD_TIME_DAYS': {
            'name': _('Lead time (days)'),
            'description': _('Production + shipping lead time (spec: 20 + 10 = 30)'),
            'validator': int,
            'default': 30,
        },
        'SAFETY_DAYS': {
            'name': _('Safety stock (days)'),
            'description': _('Buffer days above lead time (spec proposes 7)'),
            'validator': int,
            'default': 7,
        },
        'DRR_WINDOW_DAYS': {
            'name': _('DRR window (days)'),
            'description': _('Rolling window used for the headline DRR figure'),
            'validator': int,
            'default': 7,
        },
    }

    SCHEDULED_TASKS = {
        'daily_report': {
            'func': 'send_daily_report',
            'schedule': 'D',
        },
    }

    def send_daily_report(self, *args, **kwargs):
        """Compute the report and post it to Slack. Also returns the text."""
        text, rows = compute_report(
            lead_time_days=int(self.get_setting('LEAD_TIME_DAYS', backup_value=30) or 30),
            safety_days=int(self.get_setting('SAFETY_DAYS', backup_value=7) or 7),
            window_days=int(self.get_setting('DRR_WINDOW_DAYS', backup_value=7) or 7),
        )
        webhook = self.get_setting('SLACK_WEBHOOK_URL')
        sent = post_to_slack(webhook, text)
        logger.info('Cuemath DRR daily report computed (%d SKUs, slack_sent=%s)', len(rows), sent)
        return text
