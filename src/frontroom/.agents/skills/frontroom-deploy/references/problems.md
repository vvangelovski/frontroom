# When something is odd

| What you see | What it is |
| --- | --- |
| The browser warns about the certificate | `CERTIFICATE=tls internal` is still in `site.env`, or the domain doesn't lead here yet. `site logs caddy` says which. The ports 80 and 443 must be open, also in a firewall at the provider |
| `site logs caddy` says "too many certificates" or "rate limited" | Let's Encrypt has a limit for each week. Stop trying, use `tls internal` until the domain leads here, then empty it once |
| `site status` says DOESN'T ANSWER, and `site-web` is up | It answers `/healthz`, so something that it needs is gone. `site logs web` has the line: "The database doesn't answer" |
| A visitor saw an error page | `X-Request-ID` in the headers of the answer. `docker logs site-web 2>&1 \| grep NUMBER`, or `podman`, finds its lines |
| The page says "Bad Request (400)" | The address isn't `DOMAIN` in `site.env`. Others go in `OTHER_DOMAINS` |
| "CSRF verification failed" when logging in | Something else is in front, such as Cloudflare, and talks http to the server. Let it use https ("Full (strict)") |
| All visitors have the same address, so public forms say "that's a lot at once" | Something else is in front. Add its addresses as `trusted_proxies` to the `Caddyfile`, and pass on the address that Caddy worked out: `header_up X-Forwarded-For {client_ip}` |
| No mail arrives, and `site test-email` waits and fails | The port. Hetzner blocks 25 and 465 for new customers; 587 is open. Then the password. Then SPF and DKIM of the domain, which the mail service shows |
| `site test-email` works, but errors on the site send none | `ADMIN_EMAIL` is empty, or the service doesn't let you send from `EMAIL_FROM` |
| `collectstatic` stops the build with "could not be found" | A CSS file names a picture or font that isn't there. Fix the file: browsers miss it too |
| The build is killed, or the server hangs meanwhile | Not enough memory. `free -m`, and a look whether `/swapfile` is on |
| "permission denied" for the Docker socket | `site` was run by another user. `ssh site@...`, or `sudo -iu site` |
| Podman: it says it can't use port 80 | `sysctl net.ipv4.ip_unprivileged_port_start` has to say 80. First-boot sets it in `/etc/sysctl.d/80-site.conf` |
| "Another release is on its way", and none is | With Podman and a `deploy/site` from before 2026-12-28, the first release keeps the lock. Take over the new files with `add_deploy.py --replace`, commit, and push |
| Podman: everything stops when you log out | `loginctl enable-linger site` |
| `site backup` says the repository is locked | A backup was cut off. If none is running: `restic unlock`, with the lines of `backup.env` in the environment |
| The disk is full | `site status`. Old releases and dumps go by themselves; `docker system df` or `podman system df` shows the rest. The database called `replaced`, from the last restore, can go too |
| A new release breaks, and the old one can't live with the new database either | `site restore-dump` with the file that the release named. What was entered since is lost, so say that first |

## Another provider

Only `first-boot.sh` knows about the server, and it wants Ubuntu 26.04. Any provider with that works in
the same way. Look up: how to pass "user data" or "cloud-init", whether its own firewall lets 80 and 443
in, and which ports for mail are blocked. Without user data: copy the file there and run it with `sudo`.
