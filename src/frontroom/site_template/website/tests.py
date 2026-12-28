from django.test import TestCase

from frontroom.testing import GeneralChecks

SEEDS = ["seed_website"]


class Checks(GeneralChecks, TestCase):
    seeds = SEEDS
    # Everyone from the seeds, with the admins they may use.
    roles = {"admin": ["/cms/", "/data/"], "writer": ["/cms/"]}
    # Texts from the seeds that strangers may never see, such as the name of a draft.
    hidden = []
