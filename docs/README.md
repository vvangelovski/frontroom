# Frontroom documentation

Frontroom shows records from your Django models on Wagtail pages, and takes forms from visitors. These pages are for the
beta 0.1.0b3.

New here? [Try the restaurant](../README.md#try-the-restaurant), then follow [the tutorial](tutorial.md).

## Try it, or start a project

You need Python 3.12 or later, a virtual environment and a browser. SQLite is enough. There's no Node, Docker or database server
to install.

- [The restaurant demo](../examples/restaurant/README.md): two commands, and two windows to try it with
- [Tutorial](tutorial.md): build a tool library from an empty folder, with staff, a search, a form and tests
- [Examples](examples.md): six complete sites, and what to take from each

## Add it to a Wagtail site

- [Integrating with an existing Wagtail site](existing-site.md): one block, with every address staying as it is
- [How to see that it worked](existing-site.md#see-that-it-worked), and the [system checks](checks.md)
- [Taking it out again](existing-site.md#take-it-out-again). **Read this before you delete a block from the code**, or editors lose
  what they wrote
- [Only Backroom, for your staff](existing-site.md#only-backroom-for-your-staff), without Frontroom
- [Extending it](extending.md): your own markup, business rules, look and work for staff, and what isn't possible

## Understand it

- [How it works](how-it-works.md): from the model to the page and back, and which package does what

## Solve a problem

| I want to | Read |
| --- | --- |
| Put a block inside a layout, or two on one page | [Blocks in a layout](blocks.md#in-a-layout), [several searches on a page](blocks.md#several-searches-on-a-page) |
| Show a long list in pages | [Pagination](blocks.md#pagination) |
| Save a form through my own function, or show a receipt | [Custom form handling](blocks.md#custom-form-handling) |
| Use my own markup or my own styles | [Your own markup](extending.md#your-own-markup), [your own look](extending.md#your-own-look) |
| Use the business rules that I have | [The rules that you have](extending.md#the-rules-that-you-have) |
| Keep several sites or languages apart | [Several sites and languages](extending.md#several-sites-and-languages) |
| Show places on a map | [Maps](blocks.md#maps) |
| Update numbers while somebody fills in a form | [Live parts](live.md) |
| Let staff see only their own records | [Ownership](owners.md) |
| Let visitors come back to something of their own, and change it | [Something of their own](self-service.md), an experiment |
| Change the colours, the logo or the templates | [Change the look](how-it-works.md#change-the-look) |
| Find out what's wrong with my setup | [Troubleshooting](#troubleshooting) |

## Look something up

- [Public API and compatibility](compatibility.md): every name that's meant for your code, and how likely it is to change
- [Settings](compatibility.md#settings)
- [System checks](checks.md): each `frontroom.E…` and `frontroom.W…`
- [Changelog](../CHANGELOG.md)

## Run and maintain a site

- [Deployment](deployment.md): what a server needs, the ready-made files, and what was tried
- [Before it goes public](checks.md#with---deploy): what `check --deploy` looks at
- [Health and logs](health.md)
- [Backups and recovery](deployment.md#backups-and-recovery)
- [The lab](../lab/README.md): measurements and drills, and what they don't say

## Contribute or use a coding agent

- [Working on Frontroom](../CONTRIBUTING.md): the tests, and what they need
- [The skill to build a site](../src/frontroom/.agents/skills/frontroom/SKILL.md), for Claude Code, Codex, Cursor and others
- [The skill to put one on a server](../src/frontroom/.agents/skills/frontroom-deploy/SKILL.md)
- [Report a security hole](../SECURITY.md)

Both skills come with the package. This shows where they are:

```sh
python -c "import frontroom; print(frontroom.__path__[0] + '/.agents/skills')"
```

## Troubleshooting

Begin with `python manage.py check`. Its messages have a link to [what each one means](checks.md).

| You see | What to do |
| --- | --- |
| `No matching distribution found for frontroom` | Python is older than 3.12. Make the environment with a newer one |
| `The demo needs what Frontroom alone doesn't` | The extra is missing: `python -m pip install "frontroom[demo]"` |
| `Port 8000 is taken` | Leave out `--port`, and the demo finds a free one |
| `'wagtailsites' is not a registered namespace` in Wagtail | Sites made with 0.1.0b1 lack an app. Add `"wagtail.sites"` above `"wagtail.users"` in `INSTALLED_APPS`. There's nothing to migrate |
| A page breaks because a template isn't found | [E001](checks.md#e001) |
| Visitors send a form and nothing is saved | [E002](checks.md#e002): `DataPageMixin` is missing or isn't first |
| Every page of Wagtail's admin breaks | [E003](checks.md#e003): Backroom has no address |
| People see a field *Leave this empty* | Your styles need [one rule](existing-site.md#add-it) that hides it |

[The tutorial has more](tutorial.md#if-something-goes-wrong), for a new site.
