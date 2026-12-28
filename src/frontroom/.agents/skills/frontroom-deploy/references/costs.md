# What it costs a month

`python scripts/costs.py` asks Hetzner for today's prices and what can be had. This table is for when
that can't run. Say its date when you use it. Prices are in euros, for Germany, **without VAT**.

Checked on 2026-12-27, partly on sites that follow Hetzner's prices
([cloudtally.eu](https://cloudtally.eu/hetzner-cloud-prices),
[trackvps.com](https://trackvps.com/hetzner-cloud-pricing)), since Hetzner's own page needs a browser.

| Server | CPUs, memory, disk | Server | With IPv4 and backups | |
| --- | --- | --- | --- | --- |
| CX23 | 2, 4 GB, 40 GB | 5.49 | **9.19** | The one to want. Often sold out |
| CAX11 | 2 (ARM), 4 GB, 40 GB | 5.99 | 9.69 | Often sold out. Not tried with this kit |
| CPX12 | 1, 2 GB, 40 GB | 11.49 | 15.19 | Enough for a small site |
| CPX22 | 2, 4 GB, 80 GB | 19.49 | 23.19 | When the cheap ones are sold out and it needs room |

What's in the sum: the IPv4 address 0.50, and a Storage Box BX11 (1 TB) for backups 3.20. Hetzner's page
speaks of a one-time setup fee for the box without saying how much; `costs.py` shows it.

Not in the sum:

- The domain, a year at a time, from wherever it's bought.
- Email. Several services send a few thousand mails a month for free, with a limit for each day.
  Look up the current limits before naming one.
- Hetzner's own "Backups" of the whole server: 20% of the server. They're easy, but they sit in the same
  account, so they come on top of ours and don't replace them.
- VAT, for people and in some countries for companies.

Prices went up a lot in 2026, and some sizes now cost more than a bigger one. So always compare what can
be had today. A server that's switched off still costs money. Only deleting it ends that.

## How big

Measured with the directory site of the examples: the three containers used 240 MB together with
nobody on the site, and the disk held 0.5 GB for each release (three are kept). 2 GB of memory is enough
to begin with. Start small: Hetzner can move a server to a bigger size in a few minutes, but never to
one with a smaller disk.
