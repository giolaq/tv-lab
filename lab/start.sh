set -e
source ~/vega/env
Xvfb :88 -screen 0 1440x900x24 -nolisten tcp &
for i in {1..30}; do xdotool getdisplaygeometry && break; sleep 1; done
openbox &
sleep 1
vega virtual-device start --no-gl-accel --display-res=1280,720 --timeout 180
for i in {1..30}; do
    if vega device list | grep -q 'VirtualDevice.*x86_64'; then
        # The Linux VVD places a modal over the remote on nested KVM hosts.
        # Acknowledge only this advisory, leaving other dialogs for the user.
        title='Emulator Running in Nested Virtualization'
        warning=$(xdotool getactivewindow)
        if [ "$(xdotool getwindowname "$warning")" = "$title" ]; then
            echo "VVD warns that nested virtualization can reduce performance"
            read -r width height < <(xdotool getwindowgeometry --shell "$warning" |
                awk -F= '/^WIDTH=/{w=$2} /^HEIGHT=/{h=$2} END{print w,h}')
            xdotool windowactivate --sync "$warning"
            xdotool mousemove --window "$warning" "$((width - 50))" "$((height - 22))" click 1
            sleep 1
            xdotool mousemove 1420 880
        fi
        if [ "$(xdotool getactivewindow getwindowname)" = "$title" ]; then
            echo 'Nested virtualization advisory still visible' >&2
            exit 1
        fi
        exec python3 /opt/tvlab/server.py
    fi
    sleep 2
done
echo 'Vega x86_64 device failed to connect' >&2
exit 1
