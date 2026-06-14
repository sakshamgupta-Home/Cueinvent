"""Cuemath Shopify connector (SCAFFOLD).

Goal (spec R7): a Shopify ``orders/create`` webhook lands here and creates a
SalesOrder in InvenTree, so website orders flow in automatically. Channel-map
fields (``shopify_variant_id`` -> internal SKU) live in Part metadata to avoid the
SKU-identity-chaos trap.

STATUS: scaffold. Settings + webhook endpoint are wired; the handler body is a
TODO that activates once Shopify API credentials are provided.
"""

from django.utils.translation import gettext_lazy as _

import structlog

from plugin import InvenTreePlugin
from plugin.mixins import SettingsMixin, UrlsMixin

logger = structlog.get_logger('inventree')


class CuemathShopifyPlugin(SettingsMixin, UrlsMixin, InvenTreePlugin):
    """Ingest Shopify orders into InvenTree as SalesOrders."""

    NAME = 'CuemathShopify'
    SLUG = 'cuemath-shopify'
    TITLE = _('Cuemath Shopify Connector')
    AUTHOR = 'Cuemath'
    DESCRIPTION = _('Creates SalesOrders from Shopify orders/create webhooks.')
    VERSION = '0.1.0'

    SETTINGS = {
        'SHOP_DOMAIN': {
            'name': _('Shopify store domain'),
            'description': _('e.g. my-store.myshopify.com'),
        },
        'API_TOKEN': {
            'name': _('Shopify Admin API token'),
            'description': _('Admin API access token'),
            'protected': True,
        },
        'WEBHOOK_SECRET': {
            'name': _('Webhook HMAC secret'),
            'description': _('Used to verify incoming webhook signatures'),
            'protected': True,
        },
    }

    def setup_urls(self):
        """Expose the webhook endpoint at /plugin/cuemath-shopify/webhook/."""
        from django.urls import path

        return [path('webhook/', self.webhook_view, name='shopify-webhook')]

    def webhook_view(self, request, *args, **kwargs):
        """Handle a Shopify orders/create webhook.

        TODO (needs credentials):
          1. Verify the HMAC signature using WEBHOOK_SECRET.
          2. Parse the order JSON (customer, line items, shopify_variant_id, qty).
          3. Map each shopify_variant_id -> internal Part via Part metadata.
          4. Create/update a SalesOrder + line items (idempotent on shopify order id).
        """
        from django.http import JsonResponse

        logger.info('Cuemath Shopify webhook received (scaffold — not yet processing)')
        return JsonResponse({'status': 'accepted', 'note': 'scaffold'}, status=202)
