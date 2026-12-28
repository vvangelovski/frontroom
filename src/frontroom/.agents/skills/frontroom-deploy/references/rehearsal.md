# A rehearsal on a rented server

For whoever wants to close the gaps in [tried.md](tried.md) before a site matters. **It costs money, and nobody has done it
yet.** It takes about half a day. Nothing in it is for a server that people already use.

## Before

- A yes from whoever pays, to the sum below with today's prices from `python scripts/costs.py`, and to deleting it all at the
  end of the day.
- A project of its own at the provider, with nothing else in it. Then deleting the project deletes everything.
- A subdomain of a domain whose DNS you can change, such as `rehearsal.example.org`. Its records get a TTL of 5 minutes. No
  other record is touched.
- A mailbox of your own to receive one test mail, and an account at a mail service, if mail is to be tried.
- A site with made-up content, in git. Never a copy of real records.

## What it costs

With the prices of 2026-12-27, without VAT: two servers of the size CX23 are 5.49 euros a month each and are paid by the
hour, so a day of both is under 1 euro. The IPv4 addresses are cents. A Storage Box is 3.20 a month and may have a setup fee.
Look up whether it's paid by the month: then **count on 5 to 10 euros in all**. If the sum is above that, ask again.

## Steps, and what has to come out

| | Do | Good when |
| --- | --- | --- |
| 1 | `deploy/README.md`, "Set it up", on a server with Ubuntu 26.04 | `/var/log/first-boot.log` says READY |
| 2 | The subdomain leads there, `CERTIFICATE=` empty, `site up` once | A browser shows the page without a warning. Not more than 5 tries a week: Let's Encrypt counts |
| 3 | `site test-email` to yourself | It arrives, not as spam |
| 4 | `ssh root@ADDRESS reboot` | The page is back by itself. Write down the minutes |
| 5 | From two networks, such as Wi-Fi and a phone: 21 times the same public form from one | The 21st is refused there, and the other can still send |
| 6 | `site backup` to the Storage Box, `site check-backup` | Both good. Note the time, then enter one more record |
| 7 | A release with a migration and `raise RuntimeError("rehearsal")` at the end of `config/wsgi.py` | The one before answers again. Write down for how long there were errors. A record can be added and changed in both admins |
| 8 | `site down` on the first server. A second server, and "The server is gone" | Accounts, pages, records and pictures are there, and the one from step 6 isn't. Write down the minutes, and the time between backup and loss |
| 9 | Next morning, if it stays that long: `site status` | The nightly backup has a new date |

## Stop

At once, and go to "After", if one of these happens:

- The bill or the prices shown are above the sum that got the yes.
- DNS of anything but the subdomain would have to change.
- Real names, records or passwords turn up on it.
- Somebody else's traffic arrives there, or the provider writes about abuse.
- Half a day is over and step 6 isn't reached. Write down where it stuck: that's a result too.

## After

1. Copy the numbers and the errors out. Not the logs, since they have addresses in them.
2. Delete both servers, their addresses, the Storage Box and its backups, the records in DNS, the key at the mail service.
   A server that's only switched off still costs money.
3. Look at the provider's list of resources: it's empty. Look at the bill the next day.
4. Correct `tried.md`: the date, the provider, what went well and what didn't. Failures too.
