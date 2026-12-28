import logging
import time
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from shop import letters, orders, payments
from shop.models import Notice, Order, Refund
from shop.stock import offers

log = logging.getLogger(__name__)
FORGET = timedelta(days=14)


def one_by_one(rows):
    """
    Each of them locked, in a transaction of its own. What another process has at the moment is
    skipped, and so is what it finished in the meantime.
    """
    for pk in list(rows.order_by("pk").values_list("pk", flat=True)):
        with transaction.atomic():
            if row := rows.select_for_update(skip_locked=True, of=("self",)).filter(pk=pk).first():
                yield row


class Command(BaseCommand):
    help = (
        "Closes orders that nobody paid, gives money back that’s still owed, and sends the emails that "
        "wait. Run it every ten minutes. Two at once do no harm."
    )

    def add_arguments(self, parser):
        parser.add_argument("--every", type=int, metavar="SECONDS", help="Go on for ever.")

    def handle(self, every=None, **options):
        while True:
            done = {
                "closed": self.close_orders(),
                "forgotten": self.forget_orders(),
                "refunded": self.refund(),
                "told of a new date": self.tell_news(),
                "told that it’s back": self.tell_that_it_is_back(),
            }
            text = ", ".join(f"{count} {what}" for what, count in done.items() if count)
            self.stdout.write(text or "Nothing to do.")
            if not every:
                return
            time.sleep(every)

    def close_orders(self):
        count = 0
        for order in Order.objects.filter(status="new", held_until__lte=timezone.now()):
            try:
                # Asks Stripe first, in case its message about the payment never reached us.
                orders.give_up(order)
            except payments.Trouble:
                log.exception("Can’t ask about order %s", order.pk)
            else:
                count += 1
        return count

    def forget_orders(self):
        """Names and addresses of people who never bought anything."""
        old = Order.objects.filter(status="expired", created__lt=timezone.now() - FORGET)
        return old.filter(refunds=None).delete()[1].get("shop.Order", 0)

    def refund(self):
        return sum(payments.try_to_refund(r) for r in one_by_one(Refund.objects.filter(done=None)))

    def tell_news(self):
        count = 0
        for order in one_by_one(Order.objects.filter(owes_news=True)):
            # It may have been bottled or cancelled in the meantime.
            if order.status == "paid" and order.planned:
                if not letters.try_to_send(order, "delayed"):
                    continue
                count += 1
            order.owes_news = False
            order.save(update_fields=["owes_news"])
        return count

    def tell_that_it_is_back(self):
        waiting = Notice.objects.filter(product__is_listed=True).select_related("product")
        products = {notice.product for notice in waiting}
        back = [product for product, offer in offers(products).items() if offer.can_order]
        count = 0
        for notice in one_by_one(waiting.filter(product__in=back)):
            try:
                letters.send_notice(notice)
            except Exception:
                log.exception("No email for notice %s", notice.pk)
            else:
                notice.delete()
                count += 1
        return count
