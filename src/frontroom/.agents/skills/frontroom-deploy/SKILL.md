---
name: frontroom-deploy
description: Use when a site made with frontroom (Wagtail and django-backroom) has to go online on a server of its own, such as at Hetzner or any provider with Ubuntu, with Docker or Podman - or when someone asks what hosting it costs, or about its https, email, backups, restoring, secrets, updates or a release that broke on such a server.
---

# A Wagtail and Backroom site on its own server

One server, three containers: the site, PostgreSQL, and Caddy for https. The same files run with Docker
and with Podman. `scripts/add_deploy.py` adds them to the site; `deploy/README.md` there is for the owner.

## Money and what can't be undone

Ask first, and wait for a yes, before each of these: making or changing anything that costs money (server,
IP address, Storage Box, domain, a mail service), changing DNS of a domain in use, restoring over data that
people have entered, and deleting a server, volume or backup.

The question names what it is, **what it costs a month with VAT or without, and the new total**. For
example: "I'd make a CX23 in Nuremberg (5.49), an IPv4 address (0.50) and a Storage Box for backups
(3.20): 9.19 euros a month without VAT, until you delete them. Shall I?" One yes covers what the question
named, nothing else. "Put it online" isn't that yes: they haven't seen the price.

Never ask for a password, token or key in the chat. People type them in themselves: `hcloud context
create NAME` asks for the token, and secrets go straight into the files on the server.

## Steps

Paths are from this skill's folder.

1. **Ask** what you can't guess: the domain and who can change its DNS, the address for the
   administrator, and whether the site promises any emails. Look at what's there: does the domain have a
   website or mail already (`dig` or a look in the browser; mail records stay as they are), and does the
   site have real content or still that of the template? Docker or Podman: Docker, unless they have a
   preference. Podman has nothing running as root, and whoever gets into the user `site` isn't root either.
   But with each release its visitors see errors for up to twelve seconds, and with Docker they don't.
2. **Costs.** `python scripts/costs.py`, or `references/costs.md` with its date. Show the table with the
   total before anything is made. The cheapest sizes are often sold out, so have a second choice.
3. **Add the files**: `python scripts/add_deploy.py SITE`. The site has to be in git. In its
   `requirements.txt`, put a commit in the place of `@main` after `frontroom`, or each build may bring
   another one. Run its tests as its README says. Then build it here with
   `docker build -f deploy/Containerfile .` (or `podman`). With neither, install
   `deploy/requirements.txt` in its environment too and run `BUILDING=1
   DJANGO_SETTINGS_MODULE=config.production python manage.py collectstatic --noinput --dry-run`.
   Commit.
4. **Make the server**, after the yes. In Hetzner's console: Ubuntu 26.04, an ssh key, and the whole of
   `deploy/first-boot.sh` under *Cloud config*. Or:

   ```sh
   hcloud server create --name NAME --type cx23 --location nbg1 --image ubuntu-26.04 \
     --ssh-key KEY --user-data-from-file deploy/first-boot.sh
   ```

   No key in the account (`hcloud ssh-key list`)? Take the public half of the one on the computer that will
   run `push.sh`. If there's none, ask before making one with `ssh-keygen`. The private half never leaves
   that computer.

   The Storage Box comes later, since it needs the key that `site init` shows. The person makes it in
   Hetzner's console, because it wants a password: SSH support on, that key pasted in, in another place
   than the server, and automatic snapshots on. Those keep the backups if somebody gets into the server.

   On a server they have already, look at what else runs there first: the script turns on a firewall and
   turns off passwords for ssh. Run it with `sudo` only if that's fine for the rest.
5. **Go on with `deploy/README.md`**, from its step 2: DNS, first release, account, backups, email.
   The domain doesn't lead there yet? `CERTIFICATE=tls internal` in `site.env` until it does. Real
   certificates have a weekly limit, so don't try them again and again.
6. **Check**, all of it, before saying it's online:
   - `site status`: the site answers, and both dates for the backup are from today.
   - From outside: `https://DOMAIN/` without a warning, `http://` and `www.` lead there, a login at `/cms/`
     and `/data/`, a picture uploaded and seen, a document that opens, a public form sent.
   - `site manage shell -c "from django.contrib.auth.models import User; print(User.objects.filter(is_active=True))"`
     shows no account from the examples.
   - `site test-email` arrived, if the site sends any.
   - `site logs web` has no line of `frontroom.health`. Each answer of the site has an `X-Request-ID`, and `grep` finds it there.
   - After `ssh root@ADDRESS reboot`, it comes back by itself.
7. **Hand over**: what it costs a month and where that's cancelled, that `RESTIC_PASSWORD` is saved
   somewhere else (ask them to confirm it), `site refresh` once a month, and what's still open.

## What must stay so

- Secrets live in `/srv/site/secrets` only. Not in git, the image, `compose.yaml` or the chat.
- Only Caddy faces the internet. The site listens at `127.0.0.1`, the database nowhere. Docker goes
  around the firewall for every other published port.
- `config/settings.py` stays for people's own computers. What the server needs is in
  `config/production.py`, and what differs between servers in `site.env`.
- Without a backup somewhere else that was restored once, it isn't finished. The provider's own copies of
  the server are extra: they vanish with the account.
- The seeds make accounts with a known password. On a server use only `site seed`, which shuts them.
- Going back after a release that doesn't start takes back the code, never a migration. So the release before has
  to run with the new database. Deleting or renaming a column breaks it: first stop using it, then delete it in
  the next release. A new field with only `default=` breaks it too, as soon as somebody adds a record, because the
  old code doesn't fill it in. Give it `db_default=` as well (Django 5.0), or `null=True`. `deploy/README.md` has the steps.
- `site restore-dump` and `site restore` lose what people entered since. Say how much that is, in hours or records, and wait
  for a yes.

## When not to

More than one server, no minute of outage allowed, or nobody who'd look at it once a month: a managed host
is the better choice. Say so. One server has an outage when it restarts for updates, and stays down if it
dies until somebody runs the steps under "The server is gone".

What was tried, and what never was, is in `references/tried.md`. Say it before the first real server. If the site matters,
offer the rehearsal in `references/rehearsal.md` first. It costs a few euros, so it needs its own yes.

When something is odd, read `references/problems.md`. It also has another provider. A new major version
of PostgreSQL is in `deploy/README.md`.
