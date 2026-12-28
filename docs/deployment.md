# Deployment

For whoever puts a site online that was made with `frontroom new`. It assumes that the site runs on your computer, is in git, and that you can
use `ssh`.

A Frontroom site is an ordinary Django project, so any host for Django with Python 3.12 and PostgreSQL can run it. Frontroom also brings files for
one way that we tried: a server with Ubuntu and three containers, for the site, PostgreSQL and Caddy.

## Wherever it runs

A new site has settings for your own computer. The README inside your project lists what to change before it goes public. Then let Django look, with
the settings of the server:

```sh
DJANGO_SETTINGS_MODULE=config.production python manage.py check --deploy
```

`config.production` is the name in the files below. Use yours if you have others. [What each message means](checks.md#with---deploy).

**Don't run the seeds** on a server. Their accounts have a password that everyone knows.

## Add the files for a server

They come with the package, so you don't need a checkout. In the folder of your project, with its environment active:

```sh
SKILL="$(python -c 'import frontroom; print(frontroom.__path__[0])')/.agents/skills/frontroom-deploy"
python "$SKILL/scripts/add_deploy.py" .
```

It adds `deploy/`, `config/production.py`, `config/server.py`, `config/wsgi.py` and `.dockerignore`. It leaves alone what's there and differs, and says so.

**Then follow `deploy/README.md` in your project.** [The same file here](../src/frontroom/.agents/skills/frontroom-deploy/assets/deploy/README.md) lets you
read it first. Its commands that begin with `deploy/` run on your computer, in the root of your project. Those with `site` run on the server.

With a coding agent, use [the skill](../src/frontroom/.agents/skills/frontroom-deploy/SKILL.md). It's told to show the price and wait for your yes before
anything that costs money.

## See that it worked

On the server, `site status` says that the site answers and when the last backup was made. From another computer, look whether `https://` works without a
warning, whether you can log in at `/cms/` and `/data/`, and whether a public form arrives. [Health and logs](health.md) has two addresses for a
monitor.

## Backups and recovery

Each night the database, the uploads and the settings go to a place that you name, encrypted. Each Sunday the server restores the last one beside the real
database, to see that it can. Before you call the site finished:

1. Fill in the settings for backups, and run `site backup` and `site check-backup`.
2. Save `RESTIC_PASSWORD` somewhere other than the server. Without it the backups can't be read.

If the server is lost, everything since the last backup is lost, which can be a day. `deploy/README.md` has the steps for
[a lost server](../src/frontroom/.agents/skills/frontroom-deploy/assets/deploy/README.md#the-server-is-gone) and for
[a release that doesn't start](../src/frontroom/.agents/skills/frontroom-deploy/assets/deploy/README.md#a-release-that-doesnt-start).

## What was tried

| Where | What it shows | Tried |
| --- | --- | --- |
| **Your own computer** | The demo, a new site and all tests | For each change |
| **Containers** on one computer | Releases, going back, damaged backups, everything deleted and restored | Once, with Docker and Podman |
| **Virtual machines** with Ubuntu 26.04 | The whole way: first start, firewall, https with a certificate of its own, nightly backup, restarts | Once, with Docker and Podman |
| **A server at a provider** | Real certificates, real mail, another computer for the backups | **Not yet** |

With Podman, visitors see errors for up to twelve seconds in each release. [The full list](../src/frontroom/.agents/skills/frontroom-deploy/references/tried.md)
has the results, and [the rehearsal](../src/frontroom/.agents/skills/frontroom-deploy/references/rehearsal.md) says how to try it on a rented server first.

[The lab](../lab/README.md) has measurements and drills. It needs a checkout of the repository, and its commands run from the root of that. The numbers are from one
computer, and don't say what your server can do.

## When not to

One server is down while it restarts for updates, and stays down if it dies until somebody acts. If you need more than that, or nobody will look at it once a
month, take a managed host.

## Next

[Health and logs](health.md), and [the system checks](checks.md).
