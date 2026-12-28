# What was tried, and what wasn't

**No site is known to run on this in public.** All of it was tried on 2026-12-28 with the versions of that day and made-up
records, by the people and programs that wrote it. Nothing was made at a provider.

| Where | What it says |
| --- | --- |
| **Virtual machines** with Ubuntu 26.04 | The whole way: first start, firewall, ssh, timers, restarts |
| **Containers** on a computer with Ubuntu 24.04 | Releases, the database, backups. Not the system around them: no systemd, firewall or ssh, `git archive` in the place of `push.sh`, backups in a folder beside |
| **A provider** | Nothing yet. [The rehearsal](rehearsal.md) says how, what it costs and when to stop |

| | VM, Docker | VM, Podman | Containers, Docker | Containers, rootless Podman |
| --- | --- | --- | --- | --- |
| `first-boot.sh` by way of cloud-init | yes | yes | | |
| First release, https with a certificate of its own, uploads, both admins | yes | yes | yes | yes |
| Nightly backup over sftp | yes | yes | | |
| Trying a backup and restoring it | yes | yes | yes | yes |
| Coming back after a restart of the server | yes | yes | | |
| A release that doesn't start: the one before runs again | yes | | yes | yes |
| Going back by hand after one that starts | | | yes | yes |
| Changing the database in steps, and back one step from each | | | yes | yes |
| Damaged backups | | | yes | yes |
| The limit on forms, with a made-up `X-Forwarded-For` | | | yes | yes |
| A container that stops comes back, `/readyz` and the log say what's gone | | | yes | yes |
| Everything gone, back from the backup alone | yes | | yes | yes |
| A release while people visit | no errors, 3 seconds at most | | no errors, 2 seconds at most | errors, 12 seconds at most |
| Mail, to a test server without encryption | yes | | | |

## The drills in containers

`python lab/stack.py` in the repository runs them again, in about ten minutes. It was the restaurant of the examples, with
restic 0.18.1.

| | Docker 29 | Podman 4.9.3, podman-compose 1.0.6 |
| --- | --- | --- |
| A release that changes the database and doesn't start | Visitors had errors for 83 seconds, and the command ended after 2 minutes | Errors for 3 minutes, and the command ended after 3 minutes and a quarter |
| Its new column, with only `default=` | The old release showed every page and took an order. A new dish was refused. `site restore-dump` took 16 seconds, and the order was gone | The same. 15 seconds |
| The same column with `db_default=` | The old release could write everything. Nothing to restore | The same |
| Three releases that add a column, forget it and drop it | No visitor had an error, the longest wait was 2 seconds. After each, going back one worked, with writing in both admins | **In each release visitors had errors, for up to 12 seconds.** Going back worked, also with writing in both admins |
| PostgreSQL stops by itself | Back in about a second. While it was gone: 503 at `/readyz`, an error page, and one line in the log | The same |
| A copy of the backup with one wrong byte | In the database: refused, nothing changed. In the uploads: refused by `site check-backup`; `site restore` puts the database back, says that uploads are missing, and the site runs | The same |
| Everything deleted | 18 seconds to an empty site and 39 to the restored one, with the images there already and 2 MB of data. Records, accounts, passwords and the checksums of 11 files were the same. Both admins and a new order worked | 24 and 43 seconds, all the same |

**Why Podman has errors with each release:** podman-compose takes down all containers when anything in `compose.yaml` is
different, the database and Caddy too, and each release has another name. It was the same with podman-compose 1.5.0, which
Ubuntu 26.04 has: 11 seconds. Docker only changes the container of the site. If that matters to you, take Docker.

**How much is lost** depends on the age of the backup. Here it was 40 seconds old, and the two orders since then were gone. On a
server it's made once a night, so **it can be a day**. If that's too much, run `site backup` more often.

These found mistakes, all corrected:

- `site check-backup` said that a backup with damaged uploads can be restored, and `site restore` left the site off then.
- After two failed releases and a good one, the one to go back to had been deleted. It stays now.
- Without a mail server the log had a mail of hundreds of lines for each error, and the line that counts was hard to find.

`python lab/drills.py` has the smaller ones, without containers: a process killed in the middle of an order leaves nothing
behind, and whoever sends again has one order. Somebody who's filling in a form beside a live part keeps what they typed while
the network or the site is away.

An earlier series with Podman found two more, corrected too. No release after the first went through ("Another release is on
its way"): a site with the files from before gets the new ones with `add_deploy.py --replace`. And the command to get the old
settings out of a backup found nothing.

restic 0.16, which Ubuntu 24.04 has, can't make these backups. It has to be 0.17 or later.

## Not tried

Going back with Podman on Ubuntu 26.04 itself, a real server at Hetzner, a certificate from Let's Encrypt, a real Storage Box or S3, a real
mail service with TLS, ARM, and a server with less than 2 GB. Nor a large site: the biggest backup here had 2 MB. `costs.py`
ran against made-up answers in the form of Hetzner's. Whoever does one of these first should look closer, and correct this
list. [The rehearsal](rehearsal.md) has the steps.
