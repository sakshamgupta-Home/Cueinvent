"""Fire the Cuemath DRR report on demand (for testing the daily Slack job).

    python manage.py cuemath_drr_test            # compute + print, and send if a
                                                 # Slack webhook is configured
    python manage.py cuemath_drr_test --no-send  # compute + print only
"""

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    """Compute the DRR report immediately and optionally post it to Slack."""

    help = 'Run the Cuemath DRR daily report now (prints, and posts to Slack if configured).'

    def add_arguments(self, parser):
        """Command arguments."""
        parser.add_argument(
            '--no-send', action='store_true', help='Print the report but do not post to Slack.'
        )

    def handle(self, *args, **options):
        """Build the report and (optionally) send it."""
        # Import here so Django apps are loaded first
        import sys

        sys.path.insert(0, 'src/backend/InvenTree/plugins')
        from cuemath_drr import compute_report, post_to_slack

        text, rows = compute_report()
        self.stdout.write(self.style.MIGRATE_HEADING('Cuemath DRR report'))
        self.stdout.write(text)

        if options['no_send']:
            return

        # Try to read the webhook from the loaded plugin instance
        webhook = None
        try:
            from plugin.registry import registry

            plugin = registry.get_plugin('cuemath-drr-report')
            if plugin:
                webhook = plugin.get_setting('SLACK_WEBHOOK_URL')
        except Exception as exc:  # noqa: BLE001
            self.stdout.write(self.style.WARNING(f'Could not load plugin settings: {exc}'))

        if webhook:
            ok = post_to_slack(webhook, text)
            self.stdout.write(
                self.style.SUCCESS('Posted to Slack.') if ok
                else self.style.ERROR('Slack post failed (see logs).')
            )
        else:
            self.stdout.write(
                self.style.WARNING(
                    'No Slack webhook configured on the cuemath-drr-report plugin; '
                    'printed only. Set it under Settings -> Plugins.'
                )
            )
