set -e
source ~/vega/env
Xvfb :88 -screen 0 1440x900x24 -nolisten tcp &
for i in {1..30}; do xdotool getdisplaygeometry && break; sleep 1; done
openbox &
sleep 1
vega virtual-device start --no-gl-accel --display-res=1280,720 --timeout 180
for i in {1..30}; do
    if vega device list | grep -q 'VirtualDevice.*x86_64'; then
        exec python3 /opt/tvlab/server.py
    fi
    sleep 2
done
echo 'Vega x86_64 device failed to connect' >&2
exit 1
