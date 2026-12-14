from django.core.management.base import BaseCommand
from django.utils import timezone
from shop.models import ListSnapshot
from shop.pagination import RETENTION


class Command(BaseCommand):
    help = 'Delete list snapshots older than the seven-day browsing window.'

    def handle(self, *args, **options):
        count, _ = ListSnapshot.objects.filter(created_at__lte=timezone.now()-RETENTION).delete()
        self.stdout.write(self.style.SUCCESS(f'Deleted {count} expired snapshot/page records.'))
