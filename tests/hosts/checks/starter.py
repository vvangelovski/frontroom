"""What ``wagtail start`` made, with its welcome on the first page and its search. ``tests/starter.py`` has the rest."""

from .world import HostTests, make_pages, seed_talks

ADDRESSES = ["/search/"]


def seed():
    make_pages()
    seed_talks()


class Always(HostTests):
    def test_the_first_page_of_wagtail(self):
        page = self.see(self.home)
        self.assertContains(page, "Welcome to your new Wagtail site!")
        self.assertContains(page, "css/welcome_page.css")
        self.assertContains(page, "js/school.js")

    def test_the_search_of_wagtail(self):
        self.assertContains(self.client.get("/search/", {"query": "About"}), "/about/")
