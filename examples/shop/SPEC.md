# What Mild Panic has to do

## In one sentence

People buy hot sauce that's made a hundred bottles at a time, and always know whether it's here, when it
comes back, and what's in it.

## Records

- **Product**: name, what it is by law, about, heat, colour, bottle size, weight, price, most per order, whether
  people can have a name put on the label, on the website, recipe, storage, may contain, nutrition.
- **Ingredient**: name, and which of the 14 allergens of the EU it is or contains.
- **Batch**: product, number, date, bottles filled, bottles kept back, best before, how many can be ordered in
  advance, our note, status, and the label as it was printed.
- **Order**: number, name, email, address or pick-up, shipping, total, status, tracking.
- **Order line**: one product from one batch, how many, the price then, the name for the label.
- **Refund**: order, amount, why, when it was done.
- **Notice**: an email address that waits for a product.
- **Zone**: countries, prices by weight, free from an amount.

## Statuses

| Record | Status | Who moves it on | On the website? |
| --- | --- | --- | --- |
| Batch | planned | the maker | "Back in February", or orders in advance |
| | on sale | the maker, once the bottles are counted | what's left |
| | pulled | the maker | no |
| Order | waiting for payment | made by the customer; holds its bottles for 40 minutes | its own page |
| | never paid | by itself, or the customer | its own page. The bottles are free again |
| | paid | the payment | its own page |
| | sent | the packer. Ready to collect, for pick-up | its own page |
| | cancelled | the maker, or the customer before a pre-order is bottled | its own page. The bottles are free again |
| | refunded after sending | the maker | its own page. The bottles don't come back |

## People

| Role | Wagtail | Backroom | Sees and changes |
| --- | --- | --- | --- |
| admin | yes | yes | everything |
| maker | no | yes | the shop, without people's accounts |
| packer | no | yes | orders, and marks them as sent. Reads batches |
| writer | yes | no | the pages |

## Pages

- Front page: every sauce as a bottle that's as full as its batch, and what's made next. In Wagtail, with blocks.
- How it's made, and Shipping: by hand in Wagtail, the second with the prices from the records.
- One product, with its label. Basket. Address and payment. One order, at an address nobody can guess.

## What strangers can send

- An order. It waits for the payment, then shows as paid.
- An email address for one product. They get one email when it's back, and then the address is deleted.

## Must hold

- Never more bottles sold than there are, also when many people order at the same moment, and never more ordered in
  advance than allowed.
- What people pay is what they saw. When a price, the stock or a date has changed since, they see it first.
- A payment counts once, however often it's reported. One that comes too late or twice goes back.
- A batch can't go on sale with fewer bottles than were ordered in advance.
- An order can't be sent while part of it isn't bottled, or its batch was pulled.
- For every batch we can say who got it.
- Price, status, batch and shipping are never taken from a public form.
- One email for each notice, also when two processes send at once.

## Must never show

- The recipe's weights, our notes, products and batches that aren't announced, who ordered, who waits.
- An allergen without emphasis.

## Look

The pink of the medicine you take afterwards. Pale green glass. The sauces are the only other colours.

## Not now

VAT and invoices, accounts for customers, discount codes, returns, subscriptions, parcel labels from the post office,
several currencies and languages.
