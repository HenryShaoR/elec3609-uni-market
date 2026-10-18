from datetime import timedelta
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone


class CompletionMigrationTests(TransactionTestCase):
    def test_legacy_orders_and_ticket_associations_are_conservative(self):
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(latest))
        before = [node for node in latest if node[0] not in ('orders', 'moderation', 'payments')] + [('orders', '0004_order_shipping_address'), ('moderation', '0002_drop_order_reports'), ('payments', '0002_alter_transaction_type')]
        executor.migrate(before)
        apps = executor.loader.project_state(before).apps
        User = apps.get_model('accounts', 'User')
        Product = apps.get_model('catalog', 'Product')
        Category = apps.get_model('catalog', 'Category')
        Order = apps.get_model('orders', 'Order')
        Report = apps.get_model('moderation', 'Report')
        buyer = User.objects.create(username='legacy_buyer', email='buyer@sydney.edu.au')
        seller = User.objects.create(username='legacy_seller', email='seller@sydney.edu.au')
        stranger = User.objects.create(username='legacy_stranger', email='stranger@sydney.edu.au')
        category = Category.objects.create(name='Legacy')
        paid_time = timezone.now() - timedelta(days=30)
        def order(number, status='paid'):
            product = Product.objects.create(seller=seller, category=category, title=number, price=50, condition='good')
            result = Order.objects.create(number=number, buyer=buyer, seller=seller, product=product, price=50, status=status, expires_at=paid_time, closed_at=paid_time)
            Order.objects.filter(pk=result.pk).update(created_at=paid_time-timedelta(days=1))
            return result
        paid = order('UM-LEGACY')
        completed = order('UM-DONE', 'completed')
        ambiguous = order('UM-AMBIG')
        Order.objects.create(number='UM-AMBIG2', buyer=buyer, seller=seller, product=ambiguous.product, price=50, status='paid', expires_at=paid_time)
        old = order('UM-OLD')
        ticket = Report.objects.create(reporter=buyer, product=paid.product, reason='scam', status='open')
        unrelated = Report.objects.create(reporter=stranger, product=paid.product, reason='scam', status='open')
        uncertain = Report.objects.create(reporter=buyer, product=ambiguous.product, reason='scam', status='open')
        predating = Report.objects.create(reporter=buyer, product=old.product, reason='scam', status='open')
        Report.objects.filter(pk=predating.pk).update(created_at=paid_time-timedelta(days=2))
        MigrationExecutor(connection).migrate(latest)
        from orders.models import Order as CurrentOrder
        from moderation.models import Report as CurrentReport
        paid = CurrentOrder.objects.get(pk=paid.pk)
        self.assertEqual(paid.paid_at, paid_time)
        self.assertIsNone(paid.completion_due_at)
        self.assertIsNone(paid.completion_remaining)
        self.assertEqual(paid.status, 'under_review')
        self.assertGreater(paid.completion_paused_at, paid_time)
        self.assertFalse(paid.complete(automatic=True))
        ticket = CurrentReport.objects.get(pk=ticket.pk)
        self.assertEqual(ticket.order_id, paid.pk)
        ticket.resolve('dismissed')
        paid.refresh_from_db()
        self.assertEqual(paid.status, 'paid')
        self.assertIsNone(paid.completion_due_at)
        self.assertFalse(paid.complete(automatic=True))
        completed = CurrentOrder.objects.get(pk=completed.pk)
        self.assertIsNone(completed.paid_at)
        self.assertIsNone(completed.completion_due_at)
        for pk in (unrelated.pk, uncertain.pk, predating.pk):
            self.assertIsNone(CurrentReport.objects.get(pk=pk).order_id)
