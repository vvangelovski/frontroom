"""What people do while the block is there. It stays in the database."""

from django.core.cache import cache
from django.test import Client

from home.models import HomePage

from .world import address, beside, home, stored, variant, variant_talk


def with_blocks(page, heading):
    """After what's on the page already, so that this has to keep its place."""
    make = getattr(variant(), "placed", lambda heading: [stored("talks", {"heading": heading})])
    page.body = [*page.body.raw_data, *make(heading)]
    return page


def write():
    cache.clear()
    published = with_blocks(home(), "Tea & talks")
    published.save_revision().publish()

    # Only in a draft.
    with_blocks(beside("about"), "Not published yet").save_revision()

    # Only in an older version.
    news = beside("news")
    before = list(news.body.raw_data)
    with_blocks(news, "Last month").save_revision().publish()
    news = HomePage.objects.get(pk=news.pk)
    news.body = before
    news.save_revision().publish()

    # On a page for those who know the password.
    with_blocks(beside("members"), "For members").save_revision().publish()

    # Somebody books, and their booking has to outlive the block.
    page = HomePage.objects.get(pk=published.pk)
    path, host = address(page)
    sent = {"block": page.get_data_blocks()[0].id, "talk": variant_talk().pk}
    answer = Client(HTTP_HOST=host).post(
        path, {**sent, "name": "Rosamund", "email": "r@example.com"}
    )
    assert answer.status_code == 302, answer.content.decode()
