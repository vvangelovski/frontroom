# The site on its own server

One server with Docker or Podman, and three containers: the site, PostgreSQL, and Caddy, which does
https. Everything that differs between servers is in `/srv/site/secrets` there, and never in git.

## Set it up

1. Make a server with Ubuntu 26.04 and your ssh key, and give it [first-boot.sh](first-boot.sh) as
   "user data" (Hetzner: *Cloud config*). For Podman, change `docker` to `podman` at its top. After about
   five minutes, `ssh root@ADDRESS tail /var/log/first-boot.log` says READY.
2. Let the domain, and `www.` in front of it, lead to the address of the server (records A and AAAA).
   Leave the records for mail (MX, TXT) as they are.
3. Commit the site, then send it. The first time it stops and asks for settings:

   ```sh
   deploy/push.sh site@ADDRESS
   ssh site@ADDRESS 'bash /srv/site/releases/*/deploy/site init example.org you@example.org'
   deploy/push.sh site@ADDRESS
   ```

   For `www.`, put `OTHER_DOMAINS=www.example.org` into `/srv/site/secrets/web/site.env` before the second
   push.

4. Make your account: `ssh -t site@ADDRESS site manage createsuperuser`. To begin with the content of
   the examples, run `site seed` with the site's seed commands before that. It shuts their accounts.
5. Backups: fill in `/srv/site/secrets/backup.env`, then `site backup` and `site check-backup`.
   **Save `RESTIC_PASSWORD` in your password manager.** If the server is lost, that and the address of
   the backups are all you need. Without the password, the backups can't be read.
6. Email: fill in `EMAIL_...` in `/srv/site/secrets/web/site.env`, then `site up` and
   `site test-email you@example.org`.

## Bring content along

What you entered on your own computer can come too, if the site ran on PostgreSQL there (`PGDATABASE`).
It replaces everything on the server, accounts too:

```sh
pg_dump -Fc "$PGDATABASE" | ssh site@ADDRESS 'cat > mine.dump'
ssh -t site@ADDRESS site restore-dump mine.dump
tar -c -C media . | ssh site@ADDRESS "docker exec -i site-web tar -x -C /srv/media"   # or podman
```

Afterwards nobody may have the password of the examples any more: `site manage changepassword NAME`, or shut
those accounts in Backroom. From SQLite there's no such way.

## Every day

| To | Run |
| --- | --- |
| Send a new version | `deploy/push.sh site@ADDRESS`. If it doesn't start, the one before runs again. With Podman visitors see errors for up to twelve seconds, since everything starts again |
| See how it is | `ssh site@ADDRESS site status` |
| Read the log | `ssh -t site@ADDRESS site logs` |
| Change a setting | Edit `site.env` there, then `site up` |
| Take in security fixes | The server itself updates every night, and restarts at 4:30 if it has to. Python, PostgreSQL and Caddy: `site refresh`, once a month. Django and Wagtail: raise them in `requirements.txt`, test, push |
| Everything else | `site help` |

Each night at about 2:15 the database, the uploads and the settings go to the backups. They stay for 7
days, 5 weeks and 6 months. Every Sunday the server restores the last one beside the real database, to
see that it can.

## A release that doesn't start

`site release` waits 90 seconds for it, and then runs the one before again. Visitors see an error for two to three
minutes, so send releases when few people are there. The command ends with an error, and says which copy of the
database it made before.

**Only the code goes back. The database keeps the changes of the new release.** Look whether the old one can live with
them: open both admins, and add something. The website alone doesn't tell: in a drill it showed every page and took orders, and
only a new dish was refused.

- **It can?** Then leave the database alone.
- **It can't?** `site restore-dump FILE` with the file that it named puts the database back too. **Everything that people
  entered since the release began is lost**, also what worked. Look what that is first. It's still in the database called
  `replaced`, until the next restore.

A release that starts and turns out wrong later goes back by hand: `site release NAME`, with the name that `site status` shows
as *Before*. The same goes for the database there.

## Change the database in steps

So that the release before can always run with the new database, one release does one of these:

| Release | The model | The migration |
| --- | --- | --- |
| 1. Add | A new field with `db_default=`, or `null=True`. With only `default=`, the old code can't add a record any more | As `makemigrations` writes it |
| 2. Use | Old data copied over, and the code reads the new field | Your own `RunPython` |
| 3. Forget | The old field is gone from the code, and its column stays. It needs a `db_default` or `null=True` before that | `SeparateDatabaseAndState(state_operations=[RemoveField(...)])` |
| 4. Drop | | `RunSQL("ALTER TABLE ... DROP COLUMN ...")` |

Between two of them the site has to run for a while: you can go back one step, not two. While 4 changes the database, the
release from before is still answering visitors, so if that one still reads the column, they get errors.

## The server is gone

Make a new one, as in step 1 to 3. Before the second push, put the old `RESTIC_REPOSITORY` and
`RESTIC_PASSWORD` into the new `backup.env`, and give the new server's key to the Storage Box. After it,
run `site restore`. It asks for a yes, and the accounts and passwords are those from before. What was entered after the
last backup is lost. The settings from before are in the backup too. As the user `site`:

```sh
( set -a; . /srv/site/secrets/backup.env
  restic dump latest /srv/site/secrets/web/site.env --path /srv/site/secrets/web )
```

## A new PostgreSQL

The files of 18 can't be read by 19. Don't just change the number in `compose.yaml`. `site backup`, then
`site down`, remove the volume `site_db` (**this deletes the database**, so only after
`site check-backup` was good and the person said yes), change the number, `site release` again, and
`site restore`.
