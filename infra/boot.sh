#!/bin/bash
set -eo pipefail
cat >/etc/systemd/system/lab-expiry.timer <<'UNIT'
[Timer]
OnBootSec=4h
Unit=poweroff.target
[Install]
WantedBy=timers.target
UNIT
systemctl enable --now lab-expiry.timer
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=4 update
apt-get -o Acquire::Retries=4 install -y curl jq build-essential lz4 unzip python3-dev nodejs npm xvfb xdotool openbox scrot libgl1-mesa-dri libegl1 libgtk-3-0t64 libpulse0 libasound2t64 libnss3 libxkbcommon-x11-0 libxcb-cursor0 libslirp0 libusb-1.0-0 libvirglrenderer1 dbus-x11 qemu-system-x86 qemu-system-gui libsdl2-2.0-0 libgl1
modprobe kvm_intel
test -c /dev/kvm
useradd -m -s /bin/bash -G kvm tester
install -d /opt/tvlab
echo 'ARCHIVE' | base64 -d | tar xz -C /opt/tvlab
curl --retry 3 -fsSL https://sdk-installer.vega.labcollab.net/get_vvm.sh -o /tmp/get_vvm.sh
cd /home/tester
runuser -u tester -- env NONINTERACTIVE=true VEGA_SDK_VERSION=2.0.15159 bash /tmp/get_vvm.sh
cat >/etc/systemd/system/tvlab.service <<'UNIT'
[Unit]
After=network-online.target
Wants=network-online.target
[Service]
User=tester
WorkingDirectory=/home/tester
IPAddressDeny=169.254.169.254/32
Environment=TVLAB_RUN=RUN_IDENTIFIER
Environment=DISPLAY=:88
Environment=LIBGL_ALWAYS_SOFTWARE=1
ExecStart=/bin/bash /opt/tvlab/start.sh
Restart=on-failure
RestartSec=10
[Install]
WantedBy=multi-user.target
UNIT
systemctl enable --now tvlab
