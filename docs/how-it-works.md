# How it works

For Django developers who want to know where their code goes, and which package does what. It assumes that you know models, forms and
`ModelAdmin`. The names here are from [the tutorial](tutorial.md), a library that lends tools.

## From the model to the page

| Part | In the tutorial | Who provides it | What it does |
| --- | --- | --- | --- |
| Model | `Tool`, `Loan` | You | Stores the records. Its queryset method `public()` says what visitors may see |
| Block | `ToolsBlock` | You, from Frontroom's `DataBlock` | Chooses the records, and names the search, the form and the template |
| Page | `ContentPage` | You or `frontroom new`, with Frontroom's `DataPageMixin` before Wagtail's `Page` | Holds the blocks, and takes the forms |
| Template | `website/blocks/tools.html` | You | Shows the records. It can include `frontroom/form.html` |
| Editor | `/cms/` | Wagtail | People put the block on a page, write its heading, and publish |
| Admin | `LoanAdmin` | You, with Django's `ModelAdmin`. Backroom shows it | Staff change the records |

An editor chooses **where** records show. The block chooses **which**. When staff change a tool, the page shows it the next time it's
loaded. Nobody publishes the page again.

## From the form to the database

1. A visitor sends the form to the address of the page.
2. `DataPageMixin` finds the block that the form belongs to. If the block isn't on the page any more, nothing is saved.
3. The form is made with `records`, what this visitor may choose. That's how a tool that isn't listed is refused.
4. `PublicFormMixin` refuses programs that fill in every field. One IP address can send 20 forms in ten minutes.
5. Django checks the fields. With a mistake, the visitor gets the page again with status 422, the errors, and what they typed.
6. Your `save()` runs. It's the save of a `ModelForm`, or it calls a function of your application, a *service*. That function decides who
   gets the last place, in a transaction of its own. A `ValidationError` from it is shown in the form.
7. The visitor gets the page with a confirmation, or another page if the form has `get_success_url()`.

[Custom form handling](blocks.md#custom-form-handling) has the code for a service.

## Who may do what

There are three separate questions, and Frontroom answers none of them for you:

- **Which records are public?** `get_records()` says so. For a block it's the only filter between your database and the page, so filter there and not in the
  template. Views of your own need the same filter.
- **Who may edit pages?** Wagtail's groups and page permissions.
- **Who may see and change records?** Django's permissions: *staff status* opens Backroom, and each model has its own. For people who may see only
  their own records there's [`OwnedAdmin`](owners.md), which says what it limits and what it doesn't.

Models and business rules belong to your application. They work without Frontroom, and stay if you take it out.

## One login, or the one you have

- **A new site** from `frontroom new` has one page to log in, for both admins. It takes people to the admin they may use. Accounts are ordinary
  Django users. The addresses are `/cms/` and `/data/`, and there's no setting for others.
- **An existing site** keeps its addresses and its own pages to log in, if you follow [the guide](existing-site.md). You don't get the shared
  page there.

Visitors have no accounts in either.

## What updates by itself

An element with `data-live="20"` is looked up again every 20 seconds: the browser asks for the page's own address over ordinary HTTP, and
replaces that element. There's no second server and no open connection.

- Only those elements change. Forms belong beside them, so what somebody types is left alone.
- If an answer doesn't come, the last numbers stay, with a note that they may be out of date.
- A number is news and reserves nothing. Your service checks again when the form is sent.

[Live parts](live.md) has the details. The restaurant's pages keep up in another way, with Turbo. That code is part of the example.

## What's in the package, and what isn't

| Topic | In Frontroom | Not in Frontroom |
| --- | --- | --- |
| Payments | Nothing | The [shop example](../examples/shop/README.md#payments) has its own code for Stripe. It was tested against Stripe's mock server, not with a real account |
| Email | The files for a server have settings for a mail server. Wagtail uses it for forgotten passwords | Emails to visitors. The [salon example](../examples/salon/README.md#emails-and-reminders) has its own code for confirmations and reminders, and prints them instead of sending |
| Accounts | One page to log in for staff, in a new site | Accounts for visitors |
| Limits, such as the last ticket | A way to show the refusal in the form | The rule. It's in your service or your database |
| Pagination | Page numbers stay in the address beside a search | The pages themselves: [use Django's `Paginator`](blocks.md#pagination) |
| Maps | A template with [Leaflet](blocks.md#maps) | Map tiles, and looking up coordinates |

## Change the look

| What | Where |
| --- | --- |
| Colours, type and width of the website | Set the variables from the top of [`frontroom/site.css`](../src/frontroom/static/frontroom/site.css) in your own file. In a new site that's `website/static/website/site.css` |
| Logo and icons | `logo.svg`, `mark.svg` and `icon.svg` in `website/static/website/` |
| The frame around each page | A template that extends `frontroom/base.html`, with [the blocks that are supported](compatibility.md#templates) |
| Backroom | `ACCENT`, `SIDEBAR_COLOR` and `LOGO` in the setting `BACKROOM`. See [its own guide](https://django-backroom.readthedocs.io/en/latest/guides/look.html) |

In an existing site, keep your own base template and styles. The block's template is ordinary HTML of yours.

## Next

Build it yourself in [the tutorial](tutorial.md), or read about [blocks](blocks.md).
