#!/bin/bash
# Makes a fresh Ubuntu 26.04 ready for the site: Docker or Podman, a firewall, updates that
# install themselves, a user "site", and timers for backups. Give it to the provider as the
# "user data" of a new server (cloud-init runs it once, as root), or run it with sudo on a
# server that you have. Running it again does no harm. It takes a few minutes, and says so in
# /var/log/first-boot.log.

# docker or podman. Podman has no service that runs as root; Docker is better known.
ENGINE=${ENGINE:-docker}

set -euo pipefail
exec > >(tee -a /var/log/first-boot.log) 2>&1
[ "$(id -u)" = 0 ] || { echo "Run this with sudo."; exit 1; }
. /etc/os-release
[ "$ID $VERSION_ID" = "ubuntu 26.04" ] || { echo "This is made for Ubuntu 26.04, not $PRETTY_NAME."; exit 1; }
case $ENGINE in
  docker) engine="docker.io docker-buildx docker-compose-v2" ;;
  podman) engine="podman podman-compose passt uidmap" ;;
  *) echo "ENGINE is docker or podman."; exit 1 ;;
esac

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get -y upgrade
# shellcheck disable=SC2086 # Several packages, on purpose.
apt-get -y install $engine ufw unattended-upgrades curl python3 openssh-client
# Else it brings its manual with fonts and all.
apt-get -y install --no-install-recommends restic
echo "$ENGINE" >/etc/site-engine

# A little memory to spare, for small servers while they build.
if [ ! -e /swapfile ] && [ -z "$(swapon --noheadings)" ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo "/swapfile none swap sw 0 0" >>/etc/fstab
fi

# The user of the site. It gets in with the same keys as root, and has no password.
id site >/dev/null 2>&1 || useradd --create-home --home-dir /srv/site --shell /bin/bash site
chmod 700 /srv/site
install -d -m 700 -o site -g site /srv/site/.ssh
# Only whole keys: some providers put a line there that sends people away.
grep -hE '^(ssh-|ecdsa-|sk-)' /root/.ssh/authorized_keys "/home/${SUDO_USER:-ubuntu}/.ssh/authorized_keys" \
  2>/dev/null | sort -u >/srv/site/.ssh/authorized_keys || true
[ -s /srv/site/.ssh/authorized_keys ] || echo "NO KEY for the user site. Put yours in /srv/site/.ssh/authorized_keys."
# The first time it meets the computer for the backups, it remembers its key.
printf 'Host *\n  StrictHostKeyChecking accept-new\n' >/srv/site/.ssh/config
chown site:site /srv/site/.ssh/*
chmod 600 /srv/site/.ssh/*
# Its programs go on after it logs out, and start with the computer.
loginctl enable-linger site

if [ "$ENGINE" = docker ]; then
  # Whoever may talk to Docker is as good as root.
  usermod -aG docker site
  if [ ! -e /etc/docker/daemon.json ]; then
    # The usual log of Docker grows until the disk is full.
    echo '{"log-driver": "local", "live-restore": true}' >/etc/docker/daemon.json
    systemctl restart docker
  fi
else
  # So that a program without special rights can answer at the ports 80 and 443.
  echo "net.ipv4.ip_unprivileged_port_start=80" >/etc/sysctl.d/80-site.conf
  sysctl -q -p /etc/sysctl.d/80-site.conf
fi

# In with a key only. This file comes first, and the first one counts.
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\n' \
  >/etc/ssh/sshd_config.d/00-site.conf
systemctl reload ssh 2>/dev/null || true

ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443
ufw --force enable

cat >/etc/apt/apt.conf.d/60site <<'END'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:30";
END

cat >/usr/local/bin/site <<'END'
#!/bin/sh
# The real one comes with each release.
[ -x /srv/site/current/deploy/site ] || { echo "No release yet." >&2; exit 1; }
exec /srv/site/current/deploy/site "$@"
END
chmod 755 /usr/local/bin/site

unit() { cat >"/etc/systemd/user/$1"; }
unit site.service <<'END'
[Unit]
Description=Start the site with the computer
ConditionUser=site
ConditionPathExists=/srv/site/current

[Service]
Type=oneshot
RemainAfterExit=yes
KillMode=none
ExecStart=/usr/local/bin/site up
TimeoutStartSec=600

[Install]
WantedBy=default.target
END
for job in "backup|*-*-* 02:15|Back up the site" \
  "check-backup|Sun *-*-* 03:15|Try the last backup" "tasks|hourly|What the site does every hour"; do
  IFS='|' read -r name when what <<<"$job"
  unit "site-$name.service" <<END
[Unit]
Description=$what
ConditionUser=site
ConditionPathExists=/srv/site/current

[Service]
Type=oneshot
ExecStart=/usr/local/bin/site $name
END
  unit "site-$name.timer" <<END
[Unit]
Description=$what
ConditionUser=site

[Timer]
OnCalendar=$when
RandomizedDelaySec=300
Persistent=true

[Install]
WantedBy=timers.target
END
done
systemctl --global enable site.service site-backup.timer site-check-backup.timer site-tasks.timer
# This user started before the units were there.
systemctl restart "user@$(id -u site).service"

echo "READY with $ENGINE"
if [ -e /var/run/reboot-required ]; then echo "Restarting once, for the updates."; shutdown -r +1; fi
