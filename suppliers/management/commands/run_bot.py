from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Run the LaKrish Mart Supplier Telegram Bot'

    def handle(self, *args, **options):
        self.stdout.write('Starting Telegram bot...')
        from telegram_bot.bot import main
        main()
