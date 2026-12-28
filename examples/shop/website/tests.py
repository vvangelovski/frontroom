from datetime import timedelta

from django.core import mail
from django.test import TestCase
from django.utils import timezone

from frontroom.testing import GeneralChecks, SiteChecks
from shop import orders
from shop.models import Batch, Notice, Order, Product

SEEDS = ["seed_shop", "seed_website"]


class Checks(GeneralChecks, TestCase):
    seeds = SEEDS
    roles = {
        "admin": ["/cms/", "/data/"],
        "maker": ["/data/"],
        "packer": ["/data/"],
        "writer": ["/cms/"],
    }
    hidden = [
        "Durian",
        "9200",
        "Gloves",
        "oven is too small",
        "waiting0",
        "Klara Bizjak",
        "Example Street",
    ]


class ShopTests(SiteChecks, TestCase):
    """From the outside: what strangers send, and what they get back."""

    seeds = SEEDS

    def setUp(self):
        super().setUp()
        self.sent = {
            "name": "Gita Rao",
            "email": "gita@example.com",
            "street": "1 Example Street",
            "more": "",
            "postcode": "2250",
            "city": "Ptuj",
            "phone": "",
            "wish": "Leave it with the neighbour",
        }

    def put(self, slug, n=1, **more):
        return self.client.post(f"/sauces/{slug}/", {"n": n, **more}, follow=True)

    def go(self, to="SI", **numbers):
        """Says where to, and goes on to the address."""
        return self.client.post("/basket/", {"to": to, "order": "1", **numbers}, follow=True)

    def order(self, page=None, **changes):
        page = page or self.client.get("/checkout/")
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                "/checkout/",
                {**self.sent, "seen": page.context["quote"].seen, **changes},
                follow=True,
            )

    def test_from_the_shelf_to_a_paid_order(self):
        self.assertContains(self.put("green-alibi", 2), "€15")
        self.put("the-last-word", 1, text="Uncle Drago")
        page = self.go()
        self.assertEqual(page.request["PATH_INFO"], "/checkout/")
        self.assertContains(page, "Order and pay €32.60")
        page = self.order(page)
        self.assertContains(page, "Pretend to pay")
        order = Order.objects.get(name="Gita Rao")
        self.assertEqual((order.status, str(order.total), order.country_id), ("new", "32.60", "SI"))
        self.assertEqual(self.client.get("/basket/").context["quote"].items, [])
        with self.captureOnCommitCallbacks(execute=True):
            page = self.client.post(page.request["PATH_INFO"], {"yes": "1"}, follow=True)
        self.assertContains(page, "Paid, thank you")
        self.assertContains(page, "for Uncle Drago")
        self.assertIn(order.get_absolute_url(), mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ["gita@example.com"])

    def test_without_paying_and_back_to_the_basket(self):
        self.put("green-alibi", 2)
        page = self.order(self.go())
        page = self.client.post(page.request["PATH_INFO"], follow=True)
        self.assertContains(page, "Not paid yet")
        self.assertContains(self.client.get("/basket/"), "isn’t paid yet")
        page = self.client.post(page.request["PATH_INFO"], {"change": "1"}, follow=True)
        self.assertEqual([i.quantity for i in page.context["quote"].items], [2])
        self.assertEqual(Order.objects.get(name="Gita Rao").status, "expired")

    def test_in_advance_and_cancelled_by_the_customer(self):
        self.assertContains(self.put("pineapple-incident"), "It goes out after")
        page = self.order(self.go())
        with self.captureOnCommitCallbacks(execute=True):
            page = self.client.post(page.request["PATH_INFO"], {"yes": "1"}, follow=True)
        self.assertContains(page, "now we cook")
        with self.captureOnCommitCallbacks(execute=True):
            page = self.client.post(page.request["PATH_INFO"], {"cancel": "1"}, follow=True)
        page = self.client.get(page.request["PATH_INFO"])
        self.assertContains(page, "We gave back €12.60")
        # A second time does nothing.
        page = self.client.post(page.request["PATH_INFO"], {"cancel": "1"}, follow=True)
        self.assertContains(page, "Cancelled")
        self.assertEqual(Order.objects.get(name="Gita Rao").refunds.count(), 1)

    def test_collecting_it(self):
        self.put("green-alibi")
        page = self.go("pickup")
        self.assertNotContains(page, "Postcode")
        self.order(page, street="Not asked for", city="Nowhere")
        order = Order.objects.get(name="Gita Rao")
        self.assertEqual((order.is_pickup, order.street, str(order.total)), (True, "", "7.50"))

    def test_a_price_that_changes_while_they_type(self):
        self.put("green-alibi", 2)
        page = self.go()
        Product.objects.filter(slug="green-alibi").update(price=8)
        page = self.order(page)
        self.assertContains(page, "Something changed", status_code=422)
        self.assertContains(page, "€19.60", status_code=422)
        self.assertContains(page, "Leave it with the neighbour", status_code=422)
        self.assertFalse(Order.objects.filter(name="Gita Rao").exists())
        self.assertContains(self.order(page), "Pretend to pay")

    def test_somebody_else_takes_the_last_ones(self):
        self.put("orange-alert", 5)
        page = self.go()
        batch = Batch.objects.get(product__slug="orange-alert", status="on_sale")
        Batch.objects.filter(pk=batch.pk).update(kept_back=10)  # Two are left now.
        page = self.order(page)
        self.assertEqual(page.request["PATH_INFO"], "/basket/")
        self.assertContains(page, "only 2 left")
        # They have seen it, so the next time it's as it is.
        page = self.client.get("/basket/")
        self.assertNotContains(page, "only 2 left")
        self.assertEqual(page.context["quote"].count, 2)

    def test_the_basket_refuses_nonsense(self):
        self.put("the-last-word", 2)
        for n in ["-1", "x", "", "9" * 50, "1.5"]:
            with self.subTest(n=n):
                self.assertEqual(self.put("green-alibi", n).status_code, 422)
        key = self.client.get("/basket/").context["quote"].items[0].key
        page = self.client.post("/basket/", {f"n-{key}": "99", "to": "XX"}, follow=True)
        self.assertContains(page, "2 per order at most")
        for n in ["-3", "x", "9" * 50, "٣"]:
            self.client.post("/basket/", {f"n-{key}": n, "to": "pickup"})
            self.assertEqual(self.client.get("/basket/").context["quote"].count, 2)
        self.client.post("/basket/", {"remove": key})
        self.assertContains(self.client.get("/basket/"), "nothing in it")
        self.assertRedirects(self.client.get("/checkout/"), "/basket/")

    def test_what_is_refused(self):
        self.put("green-alibi")
        self.go()
        for changes in [
            {"name": ""},
            {"email": "x"},
            {"street": ""},
            {"leave_empty": "x"},
            {"seen": "x"},
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(self.order(**changes).status_code, 422)
        self.assertFalse(Order.objects.filter(name="Gita Rao").exists())

    def test_fields_that_are_not_theirs(self):
        self.put("green-alibi")
        self.order(
            self.go(), status="paid", total="0", shipping="0", country="FR", code="abc", note="x"
        )
        order = Order.objects.get(name="Gita Rao")
        self.assertEqual(
            (order.status, str(order.total), order.country_id, order.note),
            ("new", "11.10", "SI", ""),
        )

    def test_a_text_for_a_label_that_has_none(self):
        self.put("green-alibi", 1, text="Uncle Drago")
        self.assertNotContains(self.client.get("/basket/"), "Drago")

    def test_a_notice(self):
        address = "/sauces/smoke-break/"
        before = Notice.objects.count()
        for email in ["Gita@example.com", "gita@example.com"]:
            page = self.client.post(address, {"email": email}, follow=True)
            self.assertContains(page, "Noted")
        self.assertEqual(Notice.objects.count(), before + 1)
        self.assertEqual(self.client.post(address, {"email": "x"}).status_code, 422)
        # It isn't sold there, whatever somebody sends.
        self.assertEqual(self.client.post(address, {"n": 1}).status_code, 422)

    def test_what_is_not_on_the_website(self):
        self.assertEqual(self.client.get("/sauces/durian-trial/").status_code, 404)
        self.assertEqual(self.client.post("/sauces/durian-trial/", {"n": 1}).status_code, 404)
        self.put("green-alibi")
        Product.objects.update(is_listed=False)
        self.assertContains(self.client.get("/basket/"), "nothing in it")

    def test_somebody_elses_order(self):
        number = Order.objects.first().pk
        for code in [str(number), f"MP-{1000 + number}", "x" * 24]:
            for rest in ["", "paid/", "pretend/"]:
                self.assertEqual(self.client.get(f"/orders/{code}/{rest}").status_code, 404)

    def test_every_state_of_an_order(self):
        """Each opens, and says something else."""
        batch = Batch.objects.get(product__slug="green-alibi")
        address = batch.lines.first().order.get_absolute_url()
        headings = set()
        soon = timezone.now() + timedelta(minutes=5)
        for changes in [
            {"status": "new", "held_until": soon + timedelta(minutes=30)},
            {"status": "new", "held_until": soon},
            {"status": "expired"},
            {"status": "paid"},
            {"status": "sent", "sent": soon},
            {"status": "cancelled"},
            {"status": "refunded"},
        ]:
            Order.objects.update(**changes)
            page = self.client.get(address)
            text = page.content.decode()
            headings.add(text.split("<h1>")[1].split("</h1>")[0])
        self.assertEqual(len(headings), 7, headings)
        Order.objects.update(status="paid")
        orders.pull(batch)
        self.assertContains(self.client.get(address), "looking into it")
