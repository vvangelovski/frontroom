# What was tried, and what wasn't

On 2026-12-28, with the versions of that day. Nothing was made at a provider.

| | Docker | Podman |
| --- | --- | --- |
| `first-boot.sh` by way of cloud-init on Ubuntu 26.04, in a virtual machine | yes | yes |
| First release with `push.sh`, https with a certificate of its own, uploads, both admins | yes | yes |
| Nightly backup over sftp, trying it, restoring it | yes | yes |
| Coming back after a restart | yes | yes |
| A release that doesn't start: the one before runs again | yes | yes, in a container |
| Rebuilding everything from the backup alone | yes | yes, in a container |
| A new release while people visit: nobody saw an error, the longest wait was 3 seconds | yes | no |
| Mail, to a test server without encryption | yes | no |

**The two in a container** ran later that day, with rootless Podman 4.9.3, podman-compose 1.0.6 and restic 0.18.1, in a
container with Ubuntu 24.04. There was no systemd, no firewall and no ssh: `git archive` was unpacked in the place of
`push.sh`, and the backups went to another folder. The certificate was Caddy's own.

| | What was seen |
| --- | --- |
| A release that doesn't start, with a migration in it | The one before answered again after two and a half minutes: the page, a login at `/cms/` and one at `/data/`, the same records and the same two uploaded files |
| Its new column, `CharField(default="")` | Stayed in the database, and the old release couldn't add a record any more. `site restore-dump` with the file that it named took 14 seconds, and then it could |
| The server deleted, a new one with only the backup and its password | 67 seconds from an empty server that had the images to a restored site, 1 MB of data. Everything as above was the same, also the accounts. A record from after the backup was gone |

They found two mistakes, both corrected:

- With Podman, no release after the first went through: "Another release is on its way". The programs that watch the
  containers kept the lock. A site that has the files from before gets the new ones with `add_deploy.py --replace`, and
  the next release goes through.
- The command to get the old settings out of a backup found nothing.

restic 0.16, which Ubuntu 24.04 has, can't make these backups. It has to be 0.17 or later.

**Not tried:** going back with Podman on Ubuntu 26.04 itself, a real server at Hetzner, a certificate from Let's Encrypt, a real Storage Box or S3, a real
mail service with TLS, ARM, and a server with less than 2 GB. `costs.py` ran against made-up answers in the
form of Hetzner's. Whoever does one of these first should look closer, and correct this list.
