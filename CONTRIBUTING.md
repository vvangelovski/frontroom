# Working on Frontroom

You need Python 3.12 or later and a checkout:

```sh
git clone https://github.com/vvangelovski/frontroom
cd frontroom
python -m pip install tox
```

Run these from the root of the repository:

| Command | Tests | Needs |
| --- | --- | --- |
| `tox -e django61,lint` | The package, a new site, the tutorial, the existing-site guide with [several kinds of site](tests/hosts/README.md), and all examples. Then the style of the code | Nothing else. Begin with this one |
| `tox -e django52` | The same with Django 5.2. `django60` works too | |
| `tox -e cleaninstall` | The built package in an empty environment, a site made with it, and the demo | |
| `tox -e starter` | The built package in the site that `wagtail start` makes, and out again | A network, for pip |
| `tox -e postgres` | The sites on PostgreSQL, and many people who want the last place | The programs of PostgreSQL, such as from `apt install postgresql`. It makes its own server |
| `tox -e browser` | Live parts, the restaurant, the directory, the salon, a site with a look of its own and the demo in a browser | `playwright install chromium`, or `CHROMIUM=/path/to/it` |
| `E2E_BROWSER=firefox tox -e browser` | A short round in another browser. `webkit` works too | `playwright install --with-deps firefox` |

With `E2E_TRACES=traces`, a browser test that fails leaves a recording there, for `playwright show-trace`.
[The lab](lab/README.md) has what takes longer: many people at once, and drills for a server that fails.

## The documentation is tested

- **[The tutorial](docs/tutorial.md)** is followed from top to bottom: each file, change, command and expected output. The skill has
  a copy of it, for people who have only the package. Don't edit that copy. Run `python tests/tutorial.py` after a change.
- **[The guide for an existing site](docs/existing-site.md)** is applied to a small site and taken out again.
- **Code with the name of a file above it** in the other guides has to be in [the small site](tests/courses_site) that the tests run.
- **Code after *From*, with a link,** in [Extending Frontroom](docs/extending.md) and [the self-service guide](docs/self-service.md) has to be in that file.
- **Links** between files, and to headings, have to lead somewhere.

The README is also the page on PyPI. The build turns its relative links into addresses at the tag of that version.

## Security

[Report a hole privately](SECURITY.md), not in an issue.
