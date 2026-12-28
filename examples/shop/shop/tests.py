import json
import time
from datetime import timedelta
from decimal import Decimal
from functools import partial
from io import StringIO
from threading import Barrier, Thread
from unittest import mock

import stripe
from django.core import mail
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from frontroom.testing import SiteChecks

from . import orders, payments
from .management.commands.shop_chores import Command
from .models import (
    Batch,
    Country,
    Ingredient,
    Notice,
    Order,
    Product,
    Rate,
    RecipeLine,
    Refund,
    Zone,
)
from .stock import offers, quote

PERSON = {"name": "Gita Rao", "email": "gita@example.com"}


def make_product(name="Red", **more):
    more = {
        "slug": name.lower(),
        "kind": "Chilli sauce",
        "price": Decimal("7.50"),
        "most": 20,
        **more,
    }
    return Product.objects.create(name=name, **more)


def make_batch(product, made=10, days=0, **more):
    day = timezone.localdate() + timedelta(days=days)
    if made is not None:
        more = {"status": "on_sale", "best_before": day + timedelta(days=300), **more}
    return Batch.objects.create(product=product, made=made, due=day, **more)


def make_zone():
    zone = Zone.objects.create(name="Here", takes="a day", free_from=50)
    Rate.objects.create(zone=zone, up_to=1000, price=Decimal("3.60"))
    Rate.objects.create(zone=zone, up_to=5000, price=Decimal("5.90"))
    return Country.objects.create(code="SI", name="Slovenia", zone=zone)


def entry(product, n=1, text=""):
    return {"key": f"{product.pk}{text}", "product": product.pk, "text": text, "n": n}


def place(*basket, is_pickup=True, country=None, **more):
    seen = quote(basket, country, is_pickup).seen
    return orders.place(basket, seen, country, is_pickup, **{**PERSON, **more})


def left(product):
    return offers([product])[product].left


class StockTests(TestCase):
    def setUp(self):
        self.red = make_product()

    def test_what_is_on_offer(self):
        def kind():
            return offers([self.red])[self.red].kind

        self.assertEqual(kind(), "gone")
        planned = make_batch(self.red, None, 20, is_announced=False)
        self.assertEqual(kind(), "gone")
        Batch.objects.update(is_announced=True)
        self.assertEqual(kind(), "soon")
        Batch.objects.update(in_advance=5)
        self.assertEqual(kind(), "advance")
        old = make_batch(self.red, 3, best_before=timezone.localdate() + timedelta(days=29))
        self.assertEqual(kind(), "advance")
        old.best_before += timedelta(days=1)
        old.save()
        self.assertEqual(kind(), "now")
        orders.pull(old)
        self.assertEqual(kind(), "advance")
        place(entry(self.red, 5))
        self.assertEqual(kind(), "soon")
        self.assertEqual(planned.lines.get().quantity, 5)

    def test_the_bottles_that_keep_the_shortest_go_first(self):
        new, old = make_batch(self.red, 10, 0), make_batch(self.red, 3, -50, kept_back=1)
        order = place(entry(self.red, 4))
        self.assertEqual({x.batch: x.quantity for x in order.lines.all()}, {old: 2, new: 2})
        self.assertEqual(order.total, 30)

    def test_two_lines_of_the_same_product_share_what_is_left(self):
        self.red.takes_text = True
        self.red.save()
        make_batch(self.red, 3)
        basket = [entry(self.red, 2, "Ana"), entry(self.red, 2, "Ben")]
        found = quote(basket, None, True)
        self.assertEqual([i.quantity for i in found.items], [2, 1])
        self.assertIn("only 3 left", found.items[1].problem)
        Product.objects.update(most=2)
        found = quote(basket, None, True)
        self.assertEqual([i.quantity for i in found.items], [2, 0])

    def test_shipping(self):
        country = make_zone()
        make_batch(self.red, 100)
        for n, price in [(1, "3.60"), (3, "3.60"), (4, "5.90"), (6, "5.90"), (7, "0")]:
            with self.subTest(n=n):
                self.assertEqual(quote([entry(self.red, n)], country).shipping, Decimal(price))
        found = quote([entry(self.red, 19)], country)
        self.assertIsNone(found.shipping)
        self.assertFalse(found.can_order)
        self.assertFalse(quote([entry(self.red)]).can_order)  # Nobody said where to.
        self.assertEqual(quote([entry(self.red, 19)], None, True).shipping, 0)

    def test_an_order_that_is_not_paid_holds_its_bottles_for_a_while(self):
        make_batch(self.red, 3)
        order = place(entry(self.red, 2))
        self.assertEqual(left(self.red), 1)
        Order.objects.update(held_until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(left(self.red), 3)
        orders.give_up(order)
        self.assertEqual(left(self.red), 3)

    def test_people_only_pay_what_they_saw(self):
        make_batch(self.red, 10)
        basket = [entry(self.red, 2)]
        seen = quote(basket, None, True).seen
        for changes in [{"price": 9}, {"is_listed": False}, {"most": 1}]:
            with self.subTest(changes=changes):
                before = {name: getattr(self.red, name) for name in changes}
                Product.objects.update(**changes)
                with self.assertRaises(orders.Changed):
                    orders.place(basket, seen, None, True, **PERSON)
                Product.objects.update(**before)
        # On sale before, in advance now.
        Batch.objects.update(status="planned", in_advance=10)
        with self.assertRaises(orders.Changed):
            orders.place(basket, seen, None, True, **PERSON)
        self.assertFalse(Order.objects.exists())


class PaymentTests(TestCase):
    def setUp(self):
        self.red = make_product()
        self.batch = make_batch(self.red, 3)

    def do(self, function, *args, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return function(*args, **kwargs)

    def test_a_payment_counts_once(self):
        order = place(entry(self.red, 2))
        for _ in range(3):
            order = self.do(orders.pay, order, "pi_1")
        self.assertEqual((order.status, left(self.red)), ("paid", 1))
        self.assertEqual([m.subject for m in mail.outbox], [f"Your order {order.number}"])
        self.assertFalse(Refund.objects.exists())

    def test_a_second_payment_goes_back(self):
        order = place(entry(self.red, 2))
        for payment in ["pi_1", "pi_2", "pi_2", "pi_1"]:
            order = self.do(orders.pay, order, payment)
        refund = Refund.objects.get()
        self.assertEqual((refund.payment, refund.amount), ("pi_2", 15))
        self.assertIsNotNone(refund.done)
        self.assertEqual((order.status, order.payment), ("paid", "pi_1"))

    def test_a_late_payment(self):
        first, second = place(entry(self.red, 2)), place(entry(self.red, 1))
        Order.objects.update(held_until=timezone.now() - timedelta(minutes=1))
        # Nobody took them in the meantime.
        self.assertEqual(self.do(orders.pay, second, "pi_1").status, "paid")
        place(entry(self.red, 1))
        # Two are needed, one is left.
        first = self.do(orders.pay, first, "pi_2")
        self.assertEqual(first.status, "cancelled")
        self.assertEqual(first.refunds.get().amount, 15)
        self.assertIn("too late", mail.outbox[-1].subject)
        self.assertEqual(left(self.red), 1)

    def test_a_payment_for_a_batch_that_was_pulled(self):
        order = place(entry(self.red))
        orders.pull(self.batch)
        order = self.do(orders.pay, order, "pi_1")
        self.assertEqual(order.status, "cancelled")
        self.assertEqual(order.refunds.count(), 1)

    def test_cancel_send_and_refund(self):
        order = self.do(orders.pay, place(entry(self.red, 2)), "pi_1")
        with self.assertRaises(orders.NotNow):
            orders.cancel(order, by_customer=True)  # It's bottled already.
        self.do(orders.cancel, order)
        self.assertEqual((left(self.red), order.refunds.count()), (3, 1))
        for function in [orders.cancel, orders.send, orders.refund]:
            with self.subTest(function=function), self.assertRaises(orders.NotNow):
                function(order)
        order = self.do(orders.pay, place(entry(self.red, 2)), "pi_2")
        self.do(orders.send, order, "RR 123")
        self.assertIn("ready to collect", mail.outbox[-1].subject)
        self.do(orders.refund, order)
        # Those bottles are gone.
        self.assertEqual((left(self.red), order.refunds.count()), (1, 1))

    def test_a_refund_that_fails_is_tried_again(self):
        order = self.do(orders.pay, place(entry(self.red)), "pi_1")
        with (
            override_settings(STRIPE_SECRET_KEY="sk_test_x"),
            mock.patch.object(payments, "ask", side_effect=payments.Trouble),
            self.assertLogs("shop.payments"),
        ):
            self.do(orders.cancel, order)
        self.assertIsNone(order.refunds.get().done)
        call_command("shop_chores", stdout=StringIO())
        self.assertIsNotNone(order.refunds.get().done)

    def test_an_email_that_fails_does_not_undo_the_order(self):
        with (
            mock.patch("shop.letters.send_mail", side_effect=OSError),
            self.assertLogs("shop.letters"),
        ):
            order = self.do(orders.pay, place(entry(self.red)), "pi_1")
        order.refresh_from_db()
        self.assertEqual(order.status, "paid")


class BatchTests(TestCase):
    def setUp(self):
        self.red = make_product()
        self.batch = make_batch(self.red, None, 20, in_advance=8)
        self.order = orders.pay(place(entry(self.red, 6)), "pi_1")

    def fill(self, made):
        best_before = timezone.localdate() + timedelta(days=300)
        Batch.objects.filter(pk=self.batch.pk).update(made=made, best_before=best_before)
        return orders.put_on_sale(self.batch)

    def test_fewer_bottles_than_were_ordered(self):
        with self.assertRaisesMessage(orders.NotNow, "First fill in"):
            orders.put_on_sale(self.batch)
        with self.assertRaisesMessage(orders.NotNow, "2 more than there are"):
            self.fill(4)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.status, "planned")
        self.assertEqual(self.fill(10).due, timezone.localdate())
        self.assertEqual(left(self.red), 4)

    def test_nothing_leaves_before_it_exists_or_after_it_was_pulled(self):
        with self.assertRaisesMessage(orders.NotNow, "isn’t bottled yet"):
            orders.send(self.order)
        self.assertEqual(list(Order.objects.waiting()), [self.order])
        self.fill(10)
        self.assertEqual(list(Order.objects.to_pack()), [self.order])
        orders.pull(self.batch)
        with self.assertRaisesMessage(orders.NotNow, "was pulled"):
            orders.send(self.order)
        self.assertEqual(list(Order.objects.held_up()), [self.order])
        self.assertEqual(list(Order.objects.to_pack()), [])

    def test_the_customer_changes_their_mind(self):
        orders.cancel(self.order, by_customer=True)
        self.assertEqual(left(self.red), 8)

    def test_the_label_stays_as_it_was_printed(self):
        salt = Ingredient.objects.create(name="salt")
        RecipeLine.objects.create(product=self.red, ingredient=salt, grams=10)
        batch = self.fill(10)
        Product.objects.update(name="Rouge")
        RecipeLine.objects.all().delete()
        batch = Batch.objects.get(pk=batch.pk)
        self.assertEqual(batch.label()["name"], "Red")
        self.assertEqual(len(batch.label()["ingredients"]), 1)


class LabelTests(TestCase):
    def test_order_percentages_and_allergens(self):
        red = make_product()
        for name, grams, shown, allergen in [
            ("salt", 8, True, ""),
            ("chillies", 700, True, ""),
            ("mustard seeds", 92, False, "mustard"),
            ("Worcester sauce", 200, False, "fish"),
        ]:
            ingredient = Ingredient.objects.create(name=name, allergen=allergen)
            RecipeLine.objects.create(
                product=red, ingredient=ingredient, grams=grams, is_shown=shown
            )
        found = self.client.get("/sauces/red/")
        self.assertContains(
            found,
            "chillies 70%, Worcester sauce (<strong>fish</strong>), <strong>mustard seeds</strong>, salt 0.8%.",
        )
        self.assertNotContains(found, "700")

    def test_nutrition_is_all_or_nothing(self):
        red = make_product()
        red.fat = 1
        with self.assertRaises(ValidationError):
            red.full_clean()


class ChoresTests(TestCase):
    def setUp(self):
        self.red = make_product()

    def run_chores(self):
        out = StringIO()
        call_command("shop_chores", stdout=out)
        sent, mail.outbox = mail.outbox, []
        return out.getvalue().strip(), sent

    def test_each_notice_once(self):
        for email in ["a@example.com", "b@example.com"]:
            Notice.objects.create(product=self.red, email=email)
        self.assertEqual(self.run_chores(), ("Nothing to do.", []))
        make_batch(self.red)
        with (
            mock.patch("shop.letters.send_mail", side_effect=OSError),
            self.assertLogs("shop.management.commands.shop_chores"),
        ):
            self.run_chores()
        self.assertEqual(Notice.objects.count(), 2)
        _text, sent = self.run_chores()
        self.assertEqual(sorted(m.to[0] for m in sent), ["a@example.com", "b@example.com"])
        self.assertIn("/sauces/red/", sent[0].body)
        self.assertFalse(Notice.objects.exists())

    def test_a_new_date(self):
        batch = make_batch(self.red, None, 20, in_advance=8)
        order = orders.pay(place(entry(self.red)), "pi_1")
        Order.objects.update(owes_news=True)
        batch.due += timedelta(days=7)
        batch.save()
        _, sent = self.run_chores()
        self.assertIn(f"{batch.due.day} {batch.due:%B}", sent[0].body)
        self.assertIn(order.get_absolute_url(), sent[0].body)
        self.assertEqual(self.run_chores()[1], [])

    def test_orders_that_nobody_paid(self):
        make_batch(self.red)
        order = place(entry(self.red))
        self.run_chores()
        order.refresh_from_db()
        self.assertEqual(order.status, "new")
        Order.objects.update(held_until=timezone.now())
        self.run_chores()
        order.refresh_from_db()
        self.assertEqual(order.status, "expired")
        Order.objects.update(created=timezone.now() - timedelta(days=15))
        self.assertIn("1 forgotten", self.run_chores()[0])
        self.assertFalse(Order.objects.exists())


class FakeStripe:
    """Answers like Stripe's API, below its own library, and writes down what it was asked."""

    def __init__(self):
        self.asked, self.sessions, self.is_down = [], {}, False
        self.name = "fake"

    def request(self, method, url, headers, post_data=None, **kwargs):
        if self.is_down:
            raise stripe.APIConnectionError("Down")
        path = url.removeprefix("https://api.stripe.com/v1/")
        self.asked.append((method, path, post_data, headers))
        status, answer = 200, {"id": "re_1", "object": "refund", "status": "succeeded"}
        if path == "checkout/sessions":
            name = f"cs_test_{len(self.sessions) + 1}"
            answer = self.sessions[name] = {
                "id": name, "object": "checkout.session", "url": f"https://checkout.stripe.com/{name}",
                "status": "open", "payment_status": "unpaid", "payment_intent": None,
            }  # fmt: skip
        elif path.startswith("checkout/sessions/"):
            answer = self.sessions[path.split("/")[2]]
            if path.endswith("/expire"):
                if answer["status"] != "open":
                    status = 400
                    answer = {"error": {"type": "invalid_request_error", "message": "Not open"}}
                else:
                    answer["status"] = "expired"
        return json.dumps(answer), status, {}

    request_with_retries = request

    def paid(self, name, payment="pi_1"):
        self.sessions[name].update(status="complete", payment_status="paid", payment_intent=payment)


@override_settings(STRIPE_SECRET_KEY="sk_test_x", STRIPE_WEBHOOK_SECRET="whsec_test")
class StripeTests(TestCase):
    """With Stripe's own library, and a made-up Stripe behind it."""

    def setUp(self):
        self.stripe = FakeStripe()
        client = stripe.StripeClient("sk_test_x", http_client=self.stripe)
        self.enterContext(mock.patch.object(payments, "client", return_value=client))
        self.red = make_product()
        make_batch(self.red, 3)
        self.country = make_zone()
        self.order = place(entry(self.red, 2), is_pickup=False, country=self.country, city="Ptuj")

    def tell(self, kind, session, secret="whsec_test", number=None, at=None):
        session = {**session, "metadata": {"order": str(number or self.order.pk)}}
        body = json.dumps(
            {"id": "evt_1", "object": "event", "type": kind, "data": {"object": session}}
        )
        header = stripe.WebhookSignature.generate_signature_header(body, secret, at)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                "/payments/stripe/", body, "application/json", headers={"Stripe-Signature": header}
            ).status_code

    def status(self):
        self.order.refresh_from_db()
        return self.order.status

    def test_the_page_to_pay_on(self):
        url = payments.start(self.order)
        self.assertEqual(url, "https://checkout.stripe.com/cs_test_1")
        self.assertEqual(payments.start(self.order), url)
        ((method, _, sent, _),) = self.stripe.asked
        self.assertEqual(method, "post")
        for part in ["=750", "=360", "=eur", "=Shipping", "mode=payment"]:
            self.assertIn(part, sent)
        self.assertNotIn("Ptuj", sent)

    def test_a_message_that_it_is_paid(self):
        payments.start(self.order)
        session = self.stripe.sessions["cs_test_1"]
        self.assertEqual(self.tell("checkout.session.completed", session), 200)
        self.assertEqual(self.status(), "new")  # It says "unpaid".
        self.stripe.paid("cs_test_1")
        for _ in range(2):
            self.assertEqual(self.tell("checkout.session.completed", session), 200)
        self.assertEqual((self.status(), self.order.payment), ("paid", "pi_1"))
        self.assertEqual(len(mail.outbox), 1)

    def test_messages_from_somebody_else(self):
        payments.start(self.order)
        self.stripe.paid("cs_test_1")
        session = self.stripe.sessions["cs_test_1"]
        kind = "checkout.session.completed"
        self.assertEqual(self.tell(kind, session, secret="whsec_other"), 400)
        self.assertEqual(self.tell(kind, session, at=int(time.time()) - 3600), 400)
        self.assertEqual(self.client.post("/payments/stripe/", b"x", "text/plain").status_code, 400)
        self.assertEqual(self.client.get("/payments/stripe/").status_code, 405)
        # Signed, but about something that isn't ours.
        self.assertEqual(self.tell(kind, session, number="999999"), 200)
        self.assertEqual(self.tell(kind, session, number="x"), 200)
        self.assertEqual(self.status(), "new")

    def test_back_from_stripe_before_its_message(self):
        payments.start(self.order)
        address = f"{self.order.get_absolute_url()}paid/"
        self.client.get(address)
        self.assertEqual(self.status(), "new")
        self.stripe.paid("cs_test_1")
        self.assertContains(self.client.get(address, follow=True), "Paid, thank you")

    def test_the_page_closes(self):
        payments.start(self.order)
        session = {**self.stripe.sessions["cs_test_1"], "status": "expired"}
        self.tell("checkout.session.expired", session)
        self.assertEqual((self.status(), left(self.red)), ("expired", 3))

    def test_changing_the_order_after_paying_in_another_tab(self):
        payments.start(self.order)
        self.stripe.paid("cs_test_1")
        page = self.client.post(self.order.get_absolute_url(), {"change": "1"}, follow=True)
        self.assertContains(page, "Paid, thank you")
        self.assertEqual(self.status(), "paid")

    def test_changing_the_order_closes_the_page(self):
        payments.start(self.order)
        page = self.client.post(self.order.get_absolute_url(), {"change": "1"}, follow=True)
        self.assertEqual(page.request["PATH_INFO"], "/basket/")
        self.assertContains(page, "Red")
        self.assertEqual(self.stripe.sessions["cs_test_1"]["status"], "expired")

    def test_a_message_that_never_came(self):
        payments.start(self.order)
        self.stripe.paid("cs_test_1")
        Order.objects.update(held_until=timezone.now() - timedelta(minutes=1))
        call_command("shop_chores", stdout=StringIO())
        self.assertEqual(self.status(), "paid")

    def test_stripe_is_down(self):
        self.stripe.is_down = True
        address = self.order.get_absolute_url()
        with self.assertLogs("website.views"):
            page = self.client.post(address, {"pay": "1"})
        self.assertContains(page, "doesn’t open at the moment", status_code=422)
        self.stripe.is_down = False
        page = self.client.post(address, {"pay": "1"})
        self.assertRedirects(
            page, "https://checkout.stripe.com/cs_test_1", fetch_redirect_response=False
        )

    def test_a_refund(self):
        self.order = orders.pay(self.order, "pi_1")
        with self.captureOnCommitCallbacks(execute=True):
            orders.cancel(self.order)
        refund = self.order.refunds.get()
        method, path, sent, headers = self.stripe.asked[-1]
        self.assertEqual((method, path), ("post", "refunds"))
        self.assertIn("payment_intent=pi_1", sent)
        self.assertIn("amount=1860", sent)
        self.assertIn(f"refund-{refund.pk}-pi_1", str(headers))
        self.assertIsNotNone(refund.done)

    def test_nobody_can_pretend(self):
        page = self.client.post(f"{self.order.get_absolute_url()}pretend/", {"yes": "1"})
        self.assertEqual(page.status_code, 404)

    def test_the_settings(self):
        with override_settings(STRIPE_SECRET_KEY="", DEBUG=False):
            self.assertEqual([m.id for m in payments.check_keys(None)], ["shop.E001"])
        with override_settings(STRIPE_WEBHOOK_SECRET=""):
            self.assertEqual([m.id for m in payments.check_keys(None)], ["shop.W001"])
        self.assertEqual(payments.check_keys(None), [])


class AtOnceTests(TransactionTestCase):
    """Real threads with a connection each, all let go at the same moment."""

    def setUp(self):
        self.red, self.blue = make_product(), make_product("Blue")

    def at_once(self, *jobs):
        barrier, results = Barrier(len(jobs)), [None] * len(jobs)

        def run(number, job):
            try:
                connection.ensure_connection()
                barrier.wait(10)
                results[number] = job()
            except Exception as error:
                results[number] = error
            finally:
                connection.close()

        threads = [Thread(target=run, args=pair) for pair in enumerate(jobs)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        return results

    def check(self, *batches):
        for batch in Batch.objects.with_taken():
            self.assertLessEqual(batch.taken, batch.for_sale)

    def test_eight_people_want_the_last_three(self):
        make_batch(self.red, 3)
        basket = [entry(self.red, 1)]
        seen = quote(basket, None, True).seen
        for _ in range(4):
            Order.objects.all().delete()
            results = self.at_once(*[lambda: orders.place(basket, seen, None, True, **PERSON)] * 8)
            self.assertEqual(sum(isinstance(r, Order) for r in results), 3, results)
            self.assertEqual(sum(isinstance(r, orders.Changed) for r in results), 5, results)
            self.check()

    def test_baskets_the_other_way_round(self):
        """They mustn't wait for each other for ever."""
        make_batch(self.red, 4)
        make_batch(self.blue, 4)
        one, two = [entry(self.red), entry(self.blue)], [entry(self.blue), entry(self.red)]
        for _ in range(3):
            Order.objects.all().delete()
            jobs = [
                partial(orders.place, b, quote(b, None, True).seen, None, True, **PERSON)
                for b in [one, two] * 4
            ]
            results = self.at_once(*jobs)
            self.assertEqual(sum(isinstance(r, Order) for r in results), 4, results)
            self.check()

    def test_a_payment_that_is_reported_by_many(self):
        make_batch(self.red, 4)
        for payments_ in [["pi_1"] * 6, ["pi_1", "pi_2"] * 3]:
            order = place(entry(self.red))
            mail.outbox = []
            results = self.at_once(*[lambda p=p, o=order: orders.pay(o, p) for p in payments_])
            self.assertTrue(all(isinstance(r, Order) for r in results), results)
            self.assertEqual(len(mail.outbox), 1)
            self.assertEqual(order.refunds.count(), len(set(payments_)) - 1)

    def test_a_late_payment_against_a_new_order(self):
        make_batch(self.red, 1)
        for _ in range(4):
            Refund.objects.all().delete()
            Order.objects.all().delete()
            late = place(entry(self.red))
            Order.objects.update(held_until=timezone.now() - timedelta(minutes=1))
            basket = [entry(self.red)]
            seen = quote(basket, None, True).seen
            _, new = self.at_once(
                lambda late=late: orders.pay(late, "pi_1"),
                lambda b=basket, s=seen: orders.place(b, s, None, True, **PERSON),
            )
            late.refresh_from_db()
            self.assertEqual(late.status == "paid", isinstance(new, orders.Changed), new)
            self.check()

    def test_sending_while_the_batch_is_pulled(self):
        for _ in range(4):
            batch = make_batch(self.red, 1)
            order = orders.pay(place(entry(self.red)), "pi_1")
            sent, pulled = self.at_once(
                lambda o=order: orders.send(o), lambda b=batch: orders.pull(b)
            )
            self.assertIsInstance(pulled, Batch)
            self.assertIsInstance(sent, Order | orders.NotNow)

    def test_two_processes_send_notices(self):
        make_batch(self.red)
        for number in range(6):
            Notice.objects.create(product=self.red, email=f"p{number}@example.com")
        results = self.at_once(*[lambda: Command().tell_that_it_is_back()] * 4)
        self.assertEqual(sum(results), 6, results)
        self.assertEqual(len(mail.outbox), 6)


class StaffTests(SiteChecks, TestCase):
    """In Backroom, as the people who work there."""

    seeds = ["seed_shop", "seed_website"]

    def change(self, batch, **changes):
        """Saves the form of a batch as it is, with these changes."""
        address = f"/data/shop/batch/{batch.pk}/change/"
        form = self.client.get(address).context["form"]
        sent = {name: form[name].value() for name in form.fields}
        sent = {
            name: value
            for name, value in {**sent, **changes}.items()
            if value is not None and value is not False
        }
        return self.client.post(address, sent)

    def test_from_planned_to_the_post_office(self):
        self.log_in("maker")
        batch = Batch.objects.get(product__name="Pineapple Incident")
        self.press(batch, "Put on sale")
        self.assertEqual(batch.status, "planned")
        best_before = timezone.localdate() + timedelta(days=300)
        page = self.change(batch, made=12, best_before=best_before)
        self.assertEqual(page.status_code, 302)
        self.press(batch, "Put on sale")
        self.assertEqual(batch.status, "planned")  # 22 are paid for.
        self.change(batch, made=70)
        self.press(batch, "Put on sale")
        self.assertEqual(batch.status, "on_sale")
        self.assertNotEqual(self.change(batch, made=20).status_code, 302)

        order = Order.objects.filter(lines__batch=batch, is_pickup=False).first()
        self.log_in("packer")
        address = self.buttons(order)["Mark as sent"]
        self.assertContains(self.client.post(address), "Tracking number", status_code=422)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(address, {"tracking": "RR 123 SI"})
        order.refresh_from_db()
        self.assertEqual((order.status, order.tracking), ("sent", "RR 123 SI"))
        self.assertIn("RR 123 SI", mail.outbox[-1].body)
        self.assertEqual(self.buttons(order), {})

    def test_what_a_packer_may_not_do(self):
        self.log_in("packer")
        order = Order.objects.to_pack().first()
        self.assertEqual(list(self.buttons(order)), ["Mark as sent"])
        for name in ["cancel", "refund"]:
            address = f"/data/shop/order/{order.pk}/"
            self.client.post(self.buttons(order)["Mark as sent"].replace("/send/", f"/{name}/"))
            order.refresh_from_db()
            self.assertEqual(order.status, "paid", address)
        for address in ["product/", "notice/", "zone/"]:
            self.assertEqual(self.client.get(f"/data/shop/{address}").status_code, 403)
        self.assertNotContains(self.client.get("/data/"), "Sold in")

    def test_who_got_a_batch(self):
        self.log_in("maker")
        batch = Batch.objects.get(product__name="Beet It", status="on_sale")
        self.press(batch, "Pull from sale")
        self.assertEqual(batch.status, "pulled")
        page = self.client.get(f"/data/shop/order/?lines__batch__id__exact={batch.pk}")
        self.assertEqual(page.context["cl"].result_count, batch.lines.count())
        self.assertContains(self.client.get("/data/"), "To cancel, batch pulled")
        order = Order.objects.held_up().first()
        self.assertEqual(list(self.buttons(order)), ["Cancel and refund"])

    def test_finding_an_order_by_its_number(self):
        self.log_in("packer")
        order = Order.objects.to_pack().first()
        page = self.client.get("/data/shop/order/", {"q": order.number.lower()})
        self.assertIn(order, page.context["cl"].result_list)
        for query in ["MP-", "MP-٣", "9" * 40]:
            self.assertEqual(self.client.get("/data/shop/order/", {"q": query}).status_code, 200)

    def test_paper(self):
        self.log_in("packer")
        order = Order.objects.to_pack().filter(is_pickup=False).first()
        self.assertContains(self.client.get(f"/data/shop/order/{order.pk}/slip/"), order.street)
        batch = Batch.objects.get(product__name="Burnt Onion")
        page = self.client.get(f"/data/shop/batch/{batch.pk}/labels/")
        self.assertContains(page, "<strong>fish</strong>")
        self.assertContains(page, f"Batch {batch.number}")
        product = Product.objects.first()
        address = f"/data/shop/product/{product.pk}/label/"
        self.assertEqual(self.client.get(address).status_code, 403)
        self.log_in("maker")
        self.assertEqual(self.client.get(address).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(f"/data/shop/order/{order.pk}/slip/").status_code, 302)

    def test_filters(self):
        self.log_in("maker")
        for name in ["pack", "wait", "cancel", "refund"]:
            self.assertEqual(self.client.get(f"/data/shop/order/?do={name}").status_code, 200)

    def test_a_new_date(self):
        self.log_in("maker")
        batch = Batch.objects.get(product__name="Pineapple Incident")
        page = self.change(batch, due=batch.due + timedelta(days=7))
        self.assertEqual(page.status_code, 302)
        self.press(batch, "Email the new date")
        waiting = Order.objects.waiting().count()
        self.assertEqual(Order.objects.filter(owes_news=True).count(), waiting)
