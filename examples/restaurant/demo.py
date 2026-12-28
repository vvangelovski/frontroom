"""What ``frontroom demo restaurant`` runs and says. Needs nothing else of the launcher."""

SEEDS = ["seed_dining", "seed_website"]

TEXT = """\
Long Pepper is open. It's made up, and so is everything in it.

  Kitchen  {kitchen}
           Log in as mill-manager, password example
  Guest    {guest}
           Table 4. Open this one in a private window, or in another browser

Put the two side by side. Nothing has to be reloaded.

  1. Guest: Add a Coffee, at the bottom of the menu. Then "Check and send", and "Send to the kitchen".
  2. Kitchen: the order is there within four seconds. Press Start, then Ready.
  3. Guest: the order says "Being cooked", then "Ready".
  4. Guest: Add a Shopska, press "Check and send", and wait there.
     Kitchen: press Shopska under "What we're out of".
     Guest: press "Send to the kitchen". It's refused, because the last one is gone.

  Website  {address}/
  Pages    {address}/cms/   as writer, password example
  Records  {address}/data/  as office, password example"""


def introduce(address):
    """The text, and the page to open first."""
    from dining.models import Table

    table = Table.objects.get(branch__slug="old-mill", name="4")
    kitchen = f"{address}/service/old-mill/kitchen/"
    guest = f"{address}{table.get_absolute_url()}"
    return TEXT.format(address=address, kitchen=kitchen, guest=guest), kitchen
