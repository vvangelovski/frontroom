# Sites that Frontroom goes into, and comes out of again

Small Wagtail sites that were there before Frontroom, made for these tests. Each goes through
[the guide for an existing site](../../docs/existing-site.md) on one database that has pages, drafts, older versions, people and bookings in it. These are controlled
tests with made-up data. They aren't reports from anybody's real site.

**All of them**, from the root of the repository, with Frontroom installed as [CONTRIBUTING.md](../../CONTRIBUTING.md) says:

```sh
pip install -e .
python tests/test_hosts.py
```

It takes two to four minutes, and needs Python 3.12 or later and nothing else. `tox -e django61` and `tox -e django52` run it too. One or some of them: `python tests/test_hosts.py members sites`.

## What happens to each

| Stage | What's done | What's looked at |
| --- | --- | --- |
| Before | The site is made and filled | `checks/baseline.py`, and a snapshot of addresses, permissions, pages, versions and records |
| The block | Steps 1 and 3 to 7 of the guide | The same checks unchanged, and the same snapshot. Then the block for visitors and editors, `checks/block.py` |
| Backroom | Step 2 | All of that again, and `checks/staff.py` |
| Out | "Take it out again": the conversion, the code, both packages | The checks from the start again, and `checks/removed.py`: what was published, what was only a draft, and an older version that's published again |

The class `Always` in the file of a host is part of the first row, so it's asked four times or more.

## The sites

| Site | What's different | Its own checks |
| --- | --- | --- |
| [plain](plain) | What `wagtail start` makes in one file, with settings in Wagtail and an own page to log in | [plain.py](checks/plain.py) |
| [layouts](layouts) | A layout with two streams, its own markup and styles, a staff action that books | [layouts.py](checks/layouts.py), [in_browser.py](checks/in_browser.py) |
| [languages](languages) | English and German, `i18n_patterns` and translated pages | [languages.py](checks/languages.py) |
| [members](members) | A user model with a UUID, an email address and no `username`. Speakers see only their own talks | [members.py](checks/members.py) |
| [desk](desk) | An admin with its own querysets, action, permissions, read-only fields and view, and a second `AdminSite` | [desk.py](checks/desk.py) |
| [sites](sites) | Two Wagtail sites with talks of their own | [sites.py](checks/sites.py) |
| [both](both) | Two sites in two languages. The block is on the German page of the second one | [both.py](checks/both.py) |
| [starter](../starter.py) | What `wagtail start` makes today, in an empty environment, with the built package and a real `pip uninstall` | [starter.py](checks/starter.py) |

In each folder, `host/` is what differs from [the small site](../existing_site) before Frontroom, `block/` is what its developers write for the block, and `staff/`
for Backroom. Where one is missing, the lines of the guide fit as they are.

## From the question to the test

| Question | Test | Run |
| --- | --- | --- |
| Does the starter of Wagtail take the package, and pip take it out? | `StarterTests` | `tox -e starter`. With Django 5.2: `tox -e starter -- "Django~=5.2.0"` |
| Do addresses, logins and permissions stay the same? | `Baseline`, `look_at_addresses` and `look_at_people` in `checks/snapshot.py` | `python tests/test_hosts.py plain` |
| Do drafts and older versions survive it? | `Content` in `checks/removed.py`, `compare_after` in `tests/test_hosts.py` | `python tests/test_hosts.py plain layouts` |
| What if somebody deletes the code first? | `Hidden` and `Kept` in `checks/unconverted.py` | `python tests/test_hosts.py HostTests.test_plain_without_the_conversion` |
| Can an editor take the block off, and get it back? Can it be closed for a while? | `Block.test_an_editor_takes_it_off_and_gets_it_back`, `Block.test_closed_for_a_while` | `python tests/test_hosts.py plain` |
| Can I leave Backroom for another day, or go back to Django's admin? | `ExistingSiteTests` | `python tests/test_existing_site.py` |
| Can one site see or book what's on the other? | `TwoSites`, `GermanSouth` | `python tests/test_hosts.py sites both` |
| Does it work with my user model? Do people still see only what's theirs? | `members.Always` | `python tests/test_hosts.py members` |
| Does Backroom ask my `ModelAdmin`? | `desk.Always`, `desk.WithBackroom` | `python tests/test_hosts.py desk` |
| My own markup, a block in a layout, a search and pages | `TwoBlocks` | `python tests/test_hosts.py layouts` |
| My own steps when a form is sent, and a receipt | `SaveTests` in [the small school](../courses_site/website/tests.py) | `cd tests/courses_site && python manage.py test website` |
| Do the website and staff share my function, also for the last seat? | `TwoBlocks.test_website_and_staff_share_the_rule` | `python tests/test_hosts.py layouts` |
| And at the same moment? | `LastSeat` in `checks/race.py` | `python tests/postgres.py hosts` |
| Is what I typed safe while the numbers change? Phone, wide screen, keyboard | `InBrowser` | `tox -e browser` |
| What if there's no answer, a slow one, or somebody's login ends? | `InBrowser.test_no_answer_and_an_answer_again`, and [the browser tests of the small school](../courses_site/website/test_browser.py) | `tox -e browser` |
| Who owns a new record, and can one be given away? | `members.Always`, and [the tests of the studios](../courses_site/studios/tests.py) | `python tests/test_hosts.py members` |

`tox -e postgres` and `tox -e browser` need [some more](../../CONTRIBUTING.md): the programs of PostgreSQL, and a browser. The one for `starter` needs a network, for pip.
For another browser, `E2E_BROWSER=firefox tox -e browser`, or `webkit`. Those run the tests with the tag `browsers`. WebKit isn't Safari.

## One more site

Make a folder with what's different, a file in `checks/` with a class `Always`, and a line in `HOSTS` in [test_hosts.py](../test_hosts.py).
