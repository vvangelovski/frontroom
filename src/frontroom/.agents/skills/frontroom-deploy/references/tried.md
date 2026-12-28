# What was tried, and what wasn't

On 2026-12-28, with the versions of that day. Nothing was made at a provider.

| | Docker | Podman |
| --- | --- | --- |
| `first-boot.sh` by way of cloud-init on Ubuntu 26.04, in a virtual machine | yes | yes |
| First release with `push.sh`, https with a certificate of its own, uploads, both admins | yes | yes |
| Nightly backup over sftp, trying it, restoring it | yes | yes |
| Coming back after a restart | yes | yes |
| A release that doesn't start: the one before runs again | yes | no |
| Rebuilding everything from the backup alone | yes | no |
| A new release while people visit: nobody saw an error, the longest wait was 3 seconds | yes | no |
| Mail, to a test server without encryption | yes | no |

**Not tried:** a real server at Hetzner, a certificate from Let's Encrypt, a real Storage Box or S3, a real
mail service with TLS, ARM, and a server with less than 2 GB. `costs.py` ran against made-up answers in the
form of Hetzner's. Whoever does one of these first should look closer, and correct this list.
