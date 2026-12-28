from wagtail import blocks

from dining.models import Branch, Dish
from frontroom.datablocks import DataBlock

MOST_ON_PAGE = 6


def with_hours(branches):
    found = list(branches.prefetch_related("hours"))
    for branch in found:
        branch.closes = branch.closes_at()
    return found


class BranchesBlock(DataBlock):
    heading = blocks.CharBlock(default="Our restaurants", max_length=100)

    def get_records(self, value, request):
        return with_hours(Branch.objects.public()[:MOST_ON_PAGE])

    def get_context(self, value, parent_context=None):
        context = super().get_context(value, parent_context)
        count = Branch.objects.public().count()
        context["count"] = count if count > MOST_ON_PAGE else None
        return context

    class Meta:
        icon = "site"
        label = "Restaurants"
        description = (
            "The restaurants, with hours and a link to each menu. The first six, if there are more."
        )
        template = "website/blocks/branches.html"


class FavouritesBlock(DataBlock):
    heading = blocks.CharBlock(default="What people come back for", max_length=100)

    def get_records(self, value, request):
        # Only what's on the menu somewhere that guests can go.
        return (
            Dish.objects.filter(
                is_listed=True, is_favourite=True, places__branch__in=Branch.objects.public()
            )
            .select_related("section")
            .distinct()
        )

    class Meta:
        icon = "pick"
        label = "Favourite dishes"
        description = "The dishes marked as favourite in Backroom."
        template = "website/blocks/favourites.html"
