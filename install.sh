#!/bin/bash
# 항만 AI CCTV(multi_event_port.py) 단말기 설치 스크립트. 다시 돌려도 이미 된 것은 건너뜁니다.
#   bash install.sh                 : 전체 설치(패키지, NPU 드라이버·펌웨어, 설정, 모델, 서비스). 크레인 ID를 묻습니다.
#   bash install.sh --config-only   : 관제 설정만 다시 합니다(크레인 ID, cameras.csv → cctv 번호). 카메라를 바꾼 뒤에 씁니다.
#   CRANE_ID=1 bash install.sh      : 크레인 ID를 묻지 않고 이 값으로 넣습니다.
# cctv 번호는 묻지 않습니다. 프로그램이 cameras.csv 줄 순서대로 1, 2, 3...을 붙이므로, 그 번호를 모두 관제 전송 대상으로 넣습니다.
# 모델은 download.sh로 허깅페이스(HudatersU/port)에서 받습니다(6단계, 같은 파일은 건너뜀). 허깅페이스에 없는 현장 모델은
# 6단계가 이름을 경고로 찍으니 다른 단말에서 옮겨 넣으세요.
# 설치가 끝나면 AI 프로그램이 부팅 때마다 서비스(cctv_port.service, 8단계)로 켜져 단말 화면(:0)에 GUI 창을 띄웁니다
# (system_config.json gui.display ":0". 화면에 못 붙으면 화면 없이 돕니다. 서비스 ExecStart에는 --gui가 없습니다).
#   상태: systemctl status cctv_port     출력 보기: journalctl -u cctv_port -f  또는 ~/cctv_log.sh
#   손으로(--gui) 직접 실행하려면 먼저 멈추세요: sudo systemctl stop cctv_port (같이 돌면 NPU 메모리가 넘칩니다)
#
# 앱 서비스 규칙(8단계). 아래 다섯 파일은 "없을 때만" 만들고, 이미 있으면 내용이 달라도 건드리지 않습니다.
#   /etc/systemd/system/cctv_port.service        : 언더 4대는 손으로 넣은 다른 꼴이라 덮어쓰면 안 됩니다. 새로 쓰는 꼴은 탑 4대와 같습니다.
#   /etc/systemd/system/cctv_port.service.d/gui.conf : 시작 전에 ~/wait_x.sh로 화면(:0)을 기다림, TimeoutStartSec=180.
#       [Unit] After=graphical.target은 넣지 않습니다(WantedBy=multi-user.target과 순서 고리가 생겨 12/11 재부팅 뒤 앱 시작이 지워졌음).
#   ~/wait_x.sh, ~/cctv_log.sh, ~/.config/autostart/cctv-log.desktop(로그 창) : 현장 8대와 같은 내용.
#   이 파일들을 새 내용으로 바꾸려면 지우고 다시 돌리세요. gui.conf만 새로 넣었을 때는 도는 앱을 다시 켜지 않습니다(다음 시작부터 적용).
#   예전 이름의 서비스(cctv_ai.service, port_cctv_ai.service)는 끄고 지웁니다.
#
# 다시 돌릴 때 건너뛰는 것: 설치된 파이썬 패키지(버전 올리기 안 함), 같은 버전 펌웨어 플래시, 내용이 같은 서비스 파일 쓰기.
# 앱은 cctv_port.service를 새로 썼거나 서비스가 꺼져 있을 때만 (다시) 켭니다. 코드만 바꿨으면 이 스크립트를 돌리지 마세요.
# 이미 있던 cctv_port.service도 파일은 그대로 두지만 enable은 하고, 꺼져 있으면 켭니다(12/10 판은 둘 다 안 했음).
#
# 한계(12/13): 이 스크립트는 가짜 명령 시험으로만 확인했습니다(PCTC 시험 단말이 없음). 실제 단말에서 처음부터 돌려 본 적이 없습니다.
#   "같은 펌웨어면 플래시 안 함"은 dxrt-cli -s 출력에서 "FW version : v2.5.6" 꼴을 읽는다고 보고 만든 것이고, 실제 출력 꼴은
#   확인하지 못했습니다. 판을 못 읽으면 플래시를 시도합니다. 실제 단말에서 확인하기 전에는 믿지 마세요.
# 도는 현장 단말에서 돌리면 생기는 일(그래서 새 단말용입니다. 현장은 코드만 올리고 앱만 다시 켭니다):
#   - 서비스가 꺼져 있으면 앱을 켭니다(손으로 켠 앱이 돌고 있으면 안 켬). 옛 서비스 파일을 지우고 daemon-reload를 합니다.
#   - apt-get update 뒤 설치라 ffmpeg·GStreamer·VAAPI 드라이버가 저장소 새 판으로 오를 수 있습니다.
#   - numpy가 1.26.4가 아니면 1.26.4로 바꿉니다(4호기 언더는 2.2.6). 다른 pip 패키지는 없는 것만 깝니다.
#   - 펌웨어 판을 못 읽거나 다르면 플래시를 시도합니다(앱이 NPU를 쓰는 중의 영향은 확인 못 함).
#   - download.sh가 sha256이 다른 모델을 허깅페이스 것으로 바꿉니다(옛 파일은 <이름>_bak_<날짜>로 남김. 언더 4대 plate.dxnn이 해당).
#   - 랜카드·CPU 전력 서비스가 없거나 다르면 쓰고 바로 적용합니다(4호기 언더에는 없음). grub에 pcie_aspm=off가 없으면 넣습니다.
#   - 터미널에서 돌리면 크레인 ID를 묻습니다(엔터 = 그대로).

# ---- 사용자·경로 ----
ACTUAL_USER=${SUDO_USER:-$USER}
USER_HOME=$(getent passwd "$ACTUAL_USER" | cut -d: -f6)
# 스크립트가 있는 폴더(어디서 실행해도 같음)
PROJECT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

SYSTEMD_DIR="/etc/systemd/system"
AI_SERVICE_NAME="cctv_port.service"   # 12/11 현장 8대 이름 통일(헬스체크·record.py가 이 이름을 봄)
OLD_AI_SERVICE_NAMES="cctv_ai.service port_cctv_ai.service"   # 예전 HAI 설치(~/hai/multi_event.py)와 12/11 전 이름, 8단계에서 지움
NIC_STABILITY_SERVICE_NAME="hai-nic-stability.service"
NIC_STABILITY_SCRIPT_PATH="/usr/local/sbin/hai-nic-stability.sh"
POWER_LIMIT_SERVICE_NAME="hai-power-limit.service"
POWER_LIMIT_SCRIPT_PATH="/usr/local/sbin/hai-power-limit.sh"
CAM_CONFIG_FILE="$PROJECT_DIR/cameras.json"
CAM_CSV_FILE="$PROJECT_DIR/cameras.csv"
SYS_CONFIG_FILE="$PROJECT_DIR/system_config.json"
TARGET_SCRIPT="$PROJECT_DIR/multi_event_port.py"
DX_DIR="$USER_HOME/dx-runtime"
NUMPY_VERSION="1.26.4"
DX_FW_TAG="v2.5.6"
DX_FW_VERSION="2.5.6"
DX_FW_DIR="$DX_DIR/dx_fw"
NETWORK_TUNING_FILE="/etc/sysctl.d/99-network-tuning.conf"
GRUB_FILE="/etc/default/grub"
APT_PACKAGES=(
    ssh ethtool                                   # 원격 접속(openssh-server 포함), 랜카드 설정
    ffmpeg intel-media-va-driver-non-free vainfo  # 영상 변환·VAAPI(무료 빌드에는 GPU 크기 조절 커널이 없음)
    gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-plugins-bad
    gstreamer1.0-plugins-ugly gstreamer1.0-libav gstreamer1.0-vaapi libgstreamer1.0-0 libgstreamer-plugins-base1.0-0
)
UNITS_CHANGED=0   # 서비스 파일을 하나라도 바꿨으면 1(daemon-reload를 끝에 한 번만)

step() {
    echo "-----------------------------------------------------"
    echo " $*"
    echo "-----------------------------------------------------"
}

# sudo로 실행했으면 원래 사용자로, 아니면 그대로 실행합니다(설정 파일 소유자를 사용자로 유지).
as_user() {
    if [ "$(id -u)" -eq 0 ] && [ "$ACTUAL_USER" != "root" ]; then
        sudo -u "$ACTUAL_USER" "$@"
    else
        "$@"
    fi
}

# 표준 입력 내용을 root 파일로 씁니다. 내용이 이미 같으면 쓰지 않고 1을 돌려줍니다(바뀌었으면 0).
write_root_file() {
    local path=$1 mode=$2 tmp
    tmp=$(mktemp)
    cat > "$tmp"
    if sudo cmp -s "$tmp" "$path"; then
        rm -f "$tmp"
        return 1
    fi
    sudo install -D -m "$mode" "$tmp" "$path"
    rm -f "$tmp"
    return 0
}

# 서비스 파일을 쓰고, 바뀌었으면 UNITS_CHANGED=1. 반환은 write_root_file과 같음(바뀌었으면 0).
write_unit() {
    if write_root_file "$SYSTEMD_DIR/$1" 0644; then
        UNITS_CHANGED=1
        echo "-> $1 서비스 파일을 썼습니다."
        return 0
    fi
    echo "-> $1 서비스 파일이 이미 같습니다."
    return 1
}

# 표준 입력 내용을 사용자 소유 파일로 씁니다. 이미 있으면 내용이 달라도 그대로 둡니다. 끝났을 때 파일이 있으면 0.
write_user_file_if_absent() {
    local path=$1 mode=$2
    if [ -e "$path" ]; then
        cat > /dev/null
        echo "-> $path 가 이미 있어 그대로 둡니다."
        return 0
    fi
    if as_user mkdir -p "$(dirname "$path")" && as_user tee "$path" > /dev/null && as_user chmod "$mode" "$path"; then
        echo "-> $path 를 만들었습니다."
        return 0
    fi
    echo "⚠️ $path 를 만들지 못했습니다."
    return 1
}

pip_install() {
    python -m pip install "$@" || python -m pip install "$@" --break-system-packages
}

numpy_version() {
    python -c 'import numpy; print(numpy.__version__)' 2>/dev/null
}

# 단말 NPU 펌웨어 버전(dxrt-cli -s의 "FW version : v2.5.6" 줄). 못 읽으면 빈 값.
npu_fw_version() {
    command -v dxrt-cli > /dev/null 2>&1 || return 0
    dxrt-cli -s 2>/dev/null | sed -n 's/.*FW version *: *v\{0,1\}\([0-9][0-9.]*\).*/\1/p' | head -1
}

# system_config.json이 없으면 통합본을 import해 기본값으로 만듭니다(load_system_config(), 카메라 처리는 시작하지 않음).
# 앱이 import될 때 설정 파일을 쓰는 성질에 기댑니다. 앱이 그때 파일을 쓰지 않게 바뀌면 이 함수도 같이 고쳐야 합니다.
# 아래 configure_receiver는 설정 키 crane_id, receiver.cctv_ids, receiver.enabled를 씁니다(이름을 바꾸면 같이 고칠 것).
ensure_system_config() {
    if [ ! -f "$SYS_CONFIG_FILE" ]; then
        echo "-> multi_event_port.py 기본값으로 system_config.json을 만듭니다..."
        (cd "$PROJECT_DIR" && as_user python3 -c 'import multi_event_port' > /dev/null 2>&1) || true
    fi
    if [ ! -f "$SYS_CONFIG_FILE" ]; then
        echo "⚠️ system_config.json을 만들지 못했습니다. multi_event_port.py를 한 번 직접 실행해 주세요."
        return 1
    fi
    echo "-> system_config.json: $SYS_CONFIG_FILE"
}

# 관제 전송 설정: 크레인 ID(crane_id)를 묻고, cctv 번호(receiver.cctv_ids)는 cameras.csv에서 자동으로 채웁니다.
# 둘 다 있으면 관제 전송(receiver.enabled)을 켜고, 하나라도 없으면 끕니다. 바뀌면 원래 파일을 .bak.날짜로 남깁니다.
configure_receiver() {
    [ -f "$SYS_CONFIG_FILE" ] || return 1
    local current_crane crane
    current_crane=$(python3 -c 'import json, sys; print(str(json.load(open(sys.argv[1], encoding="utf-8")).get("crane_id") or ""))' "$SYS_CONFIG_FILE" 2>/dev/null)
    crane="${CRANE_ID:-}"
    if [ -z "$crane" ] && [ -t 0 ]; then
        read -r -p ">> 이 단말기의 크레인 ID(crane_id)를 입력하세요 (예: 1) [현재: ${current_crane:-없음}, 엔터=그대로]: " crane
    fi
    crane="${crane:-$current_crane}"
    as_user python3 - "$SYS_CONFIG_FILE" "$CAM_CSV_FILE" "$crane" << 'PY'
import json
import os
import re
import shutil
import sys
import time

cfg_path, csv_path, crane = sys.argv[1], sys.argv[2], sys.argv[3].strip()
with open(cfg_path, encoding="utf-8") as f:
    cfg = json.load(f)
before = json.dumps(cfg, sort_keys=True, ensure_ascii=False)

# cameras.csv 읽기: multi_event_port.py의 load_rtsp_list_from_csv와 같은 규칙입니다
# (빈 줄·# 줄·제목 줄 제외, 첫 칸, 공백·비ASCII 제거, 중복 제거). 프로그램은 이 순서로 cctv 번호 1, 2, 3...을 붙입니다.
urls = []
if os.path.exists(csv_path):
    with open(csv_path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            first = line.split(",")[0].strip()
            if first.lower() in ("url", "rtsp", "rtsp_url", "camera_url"):
                continue
            url = re.sub(r"\s+", "", first.encode("ascii", "ignore").decode("ascii").strip())
            if url and url not in urls:
                urls.append(url)
else:
    print(f"⚠️ cameras.csv가 없어 cctv 번호를 채우지 못했습니다: {csv_path}")
    print("   cameras.csv를 만든 뒤 'bash install.sh --config-only'를 실행하세요.")

receiver = cfg.get("receiver")
if not isinstance(receiver, dict):
    receiver = cfg["receiver"] = {}
cfg["crane_id"] = crane
if os.path.exists(csv_path):
    receiver["cctv_ids"] = list(range(1, len(urls) + 1))
cctv_ids = receiver.get("cctv_ids") or []
receiver["enabled"] = bool(crane) and bool(cctv_ids)

if json.dumps(cfg, sort_keys=True, ensure_ascii=False) != before:
    backup = f"{cfg_path}.bak.{time.strftime('%Y%m%d_%H%M%S')}"
    shutil.copy2(cfg_path, backup)
    tmp = cfg_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=4, ensure_ascii=False)
    os.replace(tmp, cfg_path)
    print(f"-> system_config.json 관제 설정을 저장했습니다 (이전 파일: {os.path.basename(backup)})")
else:
    print("-> system_config.json 관제 설정이 이미 같습니다.")

def masked(url):
    return re.sub(r"//([^:/@]+):[^@/]*@", r"//\1:***@", url)

print(f"   crane_id: {crane or '(비어 있음)'}")
for number, url in enumerate(urls, 1):
    print(f"   cctv {number}: {masked(url)}")
print(f"   receiver.cctv_ids: {cctv_ids}")
if receiver["enabled"]:
    print("   관제 전송: 켜짐")
else:
    print("⚠️ 관제 전송: 꺼짐 (크레인 ID와 cameras.csv 카메라가 모두 있어야 켜집니다)")
PY
}

# ---- 1. 시스템 패키지·파이썬 패키지 ----
step_packages() {
    step "1. 시스템 패키지·파이썬 패키지"
    sudo apt-get update
    # 커널이 든 non-free VAAPI 드라이버는 multiverse 저장소에 있습니다(무료 빌드는 scale_vaapi·vaapipostproc가 실패해
    # 카메라 영상이 CPU 디코딩으로 넘어감, 2026-10-20 i3-1215U 확인). 설치하면 무료 빌드는 자동으로 빠집니다.
    if ! apt-cache show intel-media-va-driver-non-free > /dev/null 2>&1; then
        echo "-> multiverse 저장소를 켭니다 (intel-media-va-driver-non-free)..."
        sudo add-apt-repository -y multiverse
        sudo apt-get update
    fi
    sudo apt-get install -y "${APT_PACKAGES[@]}"

    # python 명령을 python3로 연결
    sudo ln -sf /usr/bin/python3 /usr/bin/python

    # 없는 패키지만 설치합니다(설치된 것의 버전은 올리지 않음: 다시 돌려도 현장 버전이 바뀌지 않게).
    local missing=() mod pkg
    for pair in pytz:pytz psutil:psutil requests:requests cv2:opencv-python; do
        mod=${pair%%:*}; pkg=${pair#*:}
        python -c "import $mod" > /dev/null 2>&1 || missing+=("$pkg")
    done
    [ "$(numpy_version)" = "$NUMPY_VERSION" ] || missing+=("numpy==$NUMPY_VERSION")
    if [ ${#missing[@]} -gt 0 ]; then
        echo "-> 파이썬 패키지 설치: ${missing[*]}"
        pip_install "${missing[@]}"
    else
        echo "-> 파이썬 패키지(numpy==$NUMPY_VERSION, pytz, psutil, requests, opencv-python)가 이미 있습니다."
    fi

    if command -v gst-inspect-1.0 > /dev/null 2>&1; then
        gst-inspect-1.0 rtspsrc > /dev/null 2>&1 || echo "[GStreamer] rtspsrc plugin missing"
        gst-inspect-1.0 rtph264depay > /dev/null 2>&1 || echo "[GStreamer] rtph264depay plugin missing"
        gst-inspect-1.0 avdec_h264 > /dev/null 2>&1 || echo "[GStreamer] avdec_h264 plugin missing"
        gst-inspect-1.0 vaapih264dec > /dev/null 2>&1 || gst-inspect-1.0 vah264dec > /dev/null 2>&1 || \
            echo "[GStreamer] VAAPI H264 decoder missing; CPU decoder fallback will be used"
    fi
    # GPU 크기 조절(VAAPI VideoProc) 확인: 실패하면 카메라 영상이 CPU 디코딩으로 동작합니다.
    if command -v ffmpeg > /dev/null 2>&1 && [ -e /dev/dri/renderD128 ]; then
        if LIBVA_DRIVER_NAME=iHD ffmpeg -hide_banner -nostdin -loglevel error \
            -init_hw_device vaapi=va:/dev/dri/renderD128 -filter_hw_device va \
            -f lavfi -i testsrc=size=640x360:rate=30 \
            -vf "format=nv12,hwupload,scale_vaapi=w=320:h=180,hwdownload,format=nv12" \
            -frames:v 5 -f null - > /dev/null 2>&1; then
            echo "-> [VAAPI] GPU 크기 조절(scale_vaapi) 확인: OK"
        else
            echo "[경고] VAAPI GPU 크기 조절(scale_vaapi)이 실패했습니다. 카메라 영상이 CPU 디코딩으로 동작합니다."
            echo "       intel-media-va-driver-non-free 설치 상태를 확인하세요 (dpkg -l | grep intel-media)."
        fi
    fi
    sudo usermod -aG render,video "$ACTUAL_USER" 2>/dev/null || true
}

# ---- 2. 네트워크 커널 조정·PCIe 절전 끄기 ----
step_network() {
    step "2. 네트워크 커널 조정·PCIe 절전(ASPM) 끄기"
    if write_root_file "$NETWORK_TUNING_FILE" 0644 << 'EOL'
# Network interface backlog queue and socket buffer limits.
net.core.netdev_max_backlog = 65536
net.core.rmem_max = 16777216
net.core.wmem_max = 16777216
net.ipv4.tcp_rmem = 4096 87380 16777216
net.ipv4.tcp_wmem = 4096 65536 16777216
EOL
    then
        if sudo sysctl -p "$NETWORK_TUNING_FILE" > /dev/null 2>&1; then
            echo "-> 네트워크 커널 조정을 적용했습니다."
        else
            echo "[경고] 네트워크 커널 조정을 적용하지 못했습니다."
        fi
    else
        echo "-> 네트워크 커널 조정이 이미 같습니다(부팅 때 적용됨)."
    fi

    if [ -f "$GRUB_FILE" ] && command -v update-grub > /dev/null 2>&1; then
        if ! grep -q '^GRUB_CMDLINE_LINUX_DEFAULT=' "$GRUB_FILE"; then
            echo "[경고] GRUB_CMDLINE_LINUX_DEFAULT가 없어 ASPM 설정을 건너뜁니다."
        elif grep -q 'pcie_aspm=off' "$GRUB_FILE"; then
            echo "-> pcie_aspm=off가 이미 있습니다."
        else
            sudo sed -i 's/^\(GRUB_CMDLINE_LINUX_DEFAULT="[^"]*\)"/\1 pcie_aspm=off"/' "$GRUB_FILE"
            sudo update-grub > /dev/null 2>&1
            echo "-> pcie_aspm=off는 다음 재부팅 뒤 적용됩니다."
        fi
    else
        echo "-> GRUB(update-grub)이 없어 ASPM 설정을 건너뜁니다."
    fi
}

# ---- 3. DeepX NPU 드라이버·런타임 ----
step_npu_runtime() {
    step "3. DeepX NPU 드라이버·런타임"
    local engine_ready=false cli_ready=false
    if python3 -c 'import dx_engine' > /dev/null 2>&1; then engine_ready=true; echo "-> dx_engine import: OK"; else echo "-> dx_engine import: 없음"; fi
    if command -v dxrt-cli > /dev/null 2>&1; then cli_ready=true; echo "-> dxrt-cli: OK ($(command -v dxrt-cli))"; else echo "-> dxrt-cli: 없음"; fi
    if systemctl is-active --quiet dxrt.service 2>/dev/null; then echo "-> dxrt.service: active"; else echo "-> dxrt.service: 꺼짐 또는 없음"; fi

    if [ "$engine_ready" != "true" ]; then
        echo "-> 'dx_engine'이 없어 공식 패키지를 받습니다..."
        local dl="$USER_HOME/Downloads"
        sudo -u "$ACTUAL_USER" mkdir -p "$dl"
        sudo -u "$ACTUAL_USER" wget -q --show-progress -P "$dl" https://github.com/DEEPX-AI/dx_rt_npu_linux_driver/raw/refs/heads/main/release/2.4.0/dxrt-driver-dkms_2.4.0-2_all.deb
        sudo -u "$ACTUAL_USER" wget -q --show-progress -P "$dl" https://github.com/DEEPX-AI/dx_rt/raw/refs/heads/main/release/3.3.2/libdxrt_3.3.2_all.deb
        sudo apt-get install -y "$dl/dxrt-driver-dkms_2.4.0-2_all.deb"
        sudo apt-get install -y "$dl/libdxrt_3.3.2_all.deb"
        sudo systemctl restart dxrt.service 2>/dev/null || true   # 설치 직후 장치 인식
    else
        echo "✅ dx_engine(런타임)이 이미 설치되어 있습니다."
    fi

    if [ ! -d "$DX_DIR" ]; then
        echo "-> 펌웨어·라이브러리용 dx-runtime 저장소를 받습니다(서브모듈 포함)..."
        sudo -u "$ACTUAL_USER" git clone --recurse-submodules https://github.com/DEEPX-AI/dx-runtime.git "$DX_DIR"
    else
        echo "-> 기존 dx-runtime 저장소를 씁니다: $DX_DIR"
        sudo -u "$ACTUAL_USER" git -C "$DX_DIR" submodule update --init --recursive || true
    fi
    if [ "$engine_ready" != "true" ] || [ "$cli_ready" != "true" ]; then
        echo "-> dx-runtime 내장 설치 스크립트(install.sh)로 빠진 것을 채웁니다..."
        (cd "$DX_DIR" && sudo bash install.sh)
    else
        echo "-> dx_engine과 dxrt-cli가 있어 dx-runtime install.sh를 건너뜁니다."
    fi

    # dx-runtime 설치가 numpy를 바꿀 수 있어 버전이 다를 때만 다시 고정합니다.
    if [ "$(numpy_version)" != "$NUMPY_VERSION" ]; then
        echo "-> numpy를 $NUMPY_VERSION 로 고정합니다 (지금: $(numpy_version || echo 없음))..."
        pip_install "numpy==$NUMPY_VERSION"
    fi
    if [ "$(numpy_version)" != "$NUMPY_VERSION" ]; then
        echo "[오류] numpy $NUMPY_VERSION 고정에 실패했습니다 (지금: $(numpy_version || echo 없음))."
        exit 1
    fi
    echo "[numpy] version verified: $NUMPY_VERSION"
}

# ---- 4. NPU 펌웨어 ----
step_npu_firmware() {
    step "4. NPU 펌웨어 $DX_FW_VERSION"
    local current
    current=$(npu_fw_version)
    if [ "$current" = "$DX_FW_VERSION" ]; then
        echo "-> 단말 펌웨어가 이미 v$DX_FW_VERSION 입니다. 플래시를 건너뜁니다."
    else
        echo "-> 단말 펌웨어: ${current:-읽지 못함} → v$DX_FW_VERSION 로 올립니다."
        if [ ! -d "$DX_FW_DIR" ]; then
            echo "[오류] dx_fw 서브모듈 경로를 찾을 수 없습니다: $DX_FW_DIR"
            exit 1
        fi
        if [ "$(sudo -u "$ACTUAL_USER" git -C "$DX_FW_DIR" describe --tags --exact-match 2>/dev/null)" != "$DX_FW_TAG" ]; then
            if ! sudo -u "$ACTUAL_USER" git -C "$DX_FW_DIR" fetch --tags --force; then
                echo "[오류] dx_fw 태그 정보를 가져오지 못했습니다."
                exit 1
            fi
            if ! sudo -u "$ACTUAL_USER" git -C "$DX_FW_DIR" checkout --detach "$DX_FW_TAG"; then
                echo "[오류] dx_fw $DX_FW_TAG 고정에 실패했습니다."
                exit 1
            fi
        fi
        if [ ! -f "$DX_FW_DIR/m1/$DX_FW_VERSION/mdot2/fw.bin" ] || [ ! -f "$DX_FW_DIR/m1m/$DX_FW_VERSION/mdot2/fw.bin" ]; then
            echo "[오류] dx_fw $DX_FW_VERSION 펌웨어 파일을 찾을 수 없습니다."
            exit 1
        fi
        if command -v dxrt-cli > /dev/null 2>&1; then
            echo "-> M.2 / PCIe 펌웨어 $DX_FW_VERSION 업데이트를 시도합니다..."
            dxrt-cli -u "$DX_FW_DIR/m1/$DX_FW_VERSION/mdot2/fw.bin" || echo "⚠️ [안내] 펌웨어 업데이트 건너뜀 (동일 버전이거나 재부팅 필요)"
            dxrt-cli -u "$DX_FW_DIR/m1m/$DX_FW_VERSION/mdot2/fw.bin" > /dev/null 2>&1 || true
        else
            echo "⚠️ 'dxrt-cli' 명령어를 찾을 수 없어 펌웨어 업데이트를 건너뜁니다."
        fi
    fi

    if ! python3 -c 'import dx_engine' > /dev/null 2>&1; then
        echo "❌ [에러] 드라이버 설치 후에도 dx_engine을 불러올 수 없습니다(NPU 장치가 커널에 등록되지 않음)."
        echo "   >> 'sudo reboot'로 재부팅한 뒤 이 스크립트를 다시 실행해 주세요."
        exit 1
    fi
    echo "✅ dx_engine을 불러올 수 있습니다."
}

# ---- 5. system_config.json·관제 설정 ----
step_config() {
    step "5. system_config.json 준비·관제 설정(크레인 ID, cctv 번호)"
    if ensure_system_config; then
        configure_receiver
    fi
}

# ---- 6. 모델 받기·확인 ----
step_models() {
    step "6. 모델 받기·확인"
    # 허깅페이스(HudatersU/port)에서 받습니다(download.sh). 같은 파일(sha256)은 건너뛰고, 내용이 다르면 옛 파일을 <이름>_bak_<날짜>로
    # 남기고 허깅페이스 것으로 바꿉니다. 설정(models)이 가리키는데 폴더에 없는 모델은 download.sh가 끝날 때 경고로 찍습니다
    # (받기가 실패해도 찍음. 허깅페이스에 없는 현장 모델은 다른 단말에서 옮겨 넣어야 합니다).
    if [ -f "$PROJECT_DIR/download.sh" ]; then
        as_user bash "$PROJECT_DIR/download.sh" || echo "⚠️ 모델 받기가 끝나지 않았습니다. 인터넷 연결을 확인하고 $PROJECT_DIR 에서 bash download.sh 를 다시 실행하세요."
    else
        echo "⚠️ download.sh가 없어 모델을 받지도 확인하지도 않았습니다: $PROJECT_DIR/download.sh"
    fi
    # 컨테이너 번호 OCR은 container_ocr.onnx가 있으면 CPU(onnxruntime)로, 없으면 NPU(.dxnn)로 읽습니다.
    # ONNX 파일이 있는데 onnxruntime이 없으면 OCR이 꺼지므로 그때만 설치합니다(numpy 버전은 그대로).
    if [ -f "$PROJECT_DIR/container_ocr.onnx" ] && ! python -c 'import onnxruntime' > /dev/null 2>&1; then
        echo "-> container_ocr.onnx가 있어 onnxruntime을 설치합니다..."
        pip_install onnxruntime "numpy==$NUMPY_VERSION"
    fi
}

# ---- 7. 단말 안정화 서비스(랜카드·CPU 전력) ----
write_support_services() {
    step "7. 단말 안정화 서비스(랜카드 NIC, CPU 전력 한도)"
    NIC_CHANGED=0
    POWER_CHANGED=0
    write_root_file "$NIC_STABILITY_SCRIPT_PATH" 0755 << 'EOL' && NIC_CHANGED=1
#!/bin/bash
set -u

ETHTOOL_BIN="$(command -v ethtool || true)"

if [ -z "$ETHTOOL_BIN" ]; then
    echo "[hai-nic-stability] ethtool is not installed"
    exit 0
fi

for DEVICE_PATH in /sys/class/net/*; do
    IFACE="$(basename "$DEVICE_PATH")"

    case "$IFACE" in
        lo|docker*|br-*|veth*|virbr*|tailscale*|tun*|tap*)
            continue
            ;;
    esac

    # Only handle physical Ethernet interfaces. This excludes Wi-Fi and virtual adapters.
    if [ ! -e "$DEVICE_PATH/device" ] || [ -e "$DEVICE_PATH/wireless" ]; then
        continue
    fi

    if [ "$(cat "$DEVICE_PATH/type" 2>/dev/null || true)" != "1" ]; then
        continue
    fi

    "$ETHTOOL_BIN" -G "$IFACE" rx 4096 tx 4096 \
        && echo "[hai-nic-stability] $IFACE ring: RX/TX 4096" \
        || echo "[hai-nic-stability] $IFACE ring setting skipped or unsupported"

    "$ETHTOOL_BIN" -K "$IFACE" tso off gso off gro off \
        && echo "[hai-nic-stability] $IFACE TSO/GSO/GRO: disabled" \
        || echo "[hai-nic-stability] $IFACE offload setting skipped or unsupported"

    "$ETHTOOL_BIN" --set-eee "$IFACE" eee off \
        && echo "[hai-nic-stability] $IFACE EEE: disabled" \
        || echo "[hai-nic-stability] $IFACE EEE setting skipped or unsupported"
done
EOL
    write_unit "$NIC_STABILITY_SERVICE_NAME" << EOL && NIC_CHANGED=1
[Unit]
Description=HAI Ethernet NIC stability settings
After=NetworkManager.service

[Service]
Type=oneshot
ExecStart=$NIC_STABILITY_SCRIPT_PATH

[Install]
WantedBy=multi-user.target
EOL

    # 일부 미니PC(PL64 등)는 RAPL MMIO 쪽 단기 전력 한도(PL2)가 0W로 들어가 있어, 부하가 걸려도 CPU가 최저 400MHz에 묶입니다.
    # MMIO PL2를 MSR 쪽 PL2와 같은 값(없으면 39W)으로 올리고, 부팅 때마다 다시 적용합니다(재부팅하면 원래 값으로 돌아가기 때문).
    write_root_file "$POWER_LIMIT_SCRIPT_PATH" 0755 << 'EOL' && POWER_CHANGED=1
#!/bin/bash
set -u

MMIO=/sys/class/powercap/intel-rapl-mmio:0
MSR=/sys/class/powercap/intel-rapl:0
DEFAULT_PL2_UW=39000000

if [ ! -d "$MMIO" ]; then
    echo "[hai-power-limit] RAPL MMIO not found; nothing to do"
    exit 0
fi

TARGET="$(cat "$MSR/constraint_1_power_limit_uw" 2>/dev/null || echo 0)"
[ "${TARGET:-0}" -gt 0 ] || TARGET=$DEFAULT_PL2_UW
CUR="$(cat "$MMIO/constraint_1_power_limit_uw" 2>/dev/null || echo 0)"

if [ "${CUR:-0}" -lt "$TARGET" ]; then
    echo "$TARGET" > "$MMIO/constraint_1_power_limit_uw" \
        && echo "[hai-power-limit] MMIO PL2: $((CUR / 1000000))W -> $((TARGET / 1000000))W" \
        || echo "[hai-power-limit] MMIO PL2 setting failed"
else
    echo "[hai-power-limit] MMIO PL2 already $((CUR / 1000000))W; unchanged"
fi
EOL
    write_unit "$POWER_LIMIT_SERVICE_NAME" << EOL && POWER_CHANGED=1
[Unit]
Description=HAI CPU power limit unlock (RAPL MMIO PL2)

[Service]
Type=oneshot
ExecStart=$POWER_LIMIT_SCRIPT_PATH

[Install]
WantedBy=multi-user.target
EOL
}

# ---- 8. AI 프로그램 자동 실행 서비스 ----
# 부팅 때마다 multi_event_port.py를 실행하고, 꺼지면 15초 뒤 다시 켭니다. system_config.json gui.display(기본 ":0")
# 화면에 붙을 수 있으면 그 화면에 GUI 창을 띄우고, 못 붙으면 화면 없이 돕니다(gui.conf가 시작 전에 wait_x.sh로 화면을 기다림).
# 시작 질문(CLI 디버그 출력, 설정 다시 하기)에는 ExecStart의 yes ""가 엔터(기본값 = 아니오)를 넣습니다. 앱이 터미널이 아닐 때
# 묻지 않게 바뀐 뒤에도, 묻던 옛 코드로 되돌렸을 때 켜지도록 남겨 둡니다.
# 카메라 설정 마법사는 화면이 필요하므로, cameras.json이 없으면 서비스가 시작하지 않습니다(먼저 --gui로 직접 실행해 마법사로 만드세요).
# 프로그램 로그는 CCTV_EVENT_ALERT/logs에 남고, 화면 출력은 journalctl -u cctv_port 또는 ~/cctv_log.sh로 봅니다.
# 새로 쓰는 서비스 파일은 탑 4대의 것과 글자까지 같습니다(Description의 "background"도 그대로 둠).
write_app_service() {
    step "8. AI 프로그램 자동 실행 서비스 ($AI_SERVICE_NAME)"
    APP_CHANGED=0
    OLD_REMOVED=""
    local old wait_ok gui_conf="$SYSTEMD_DIR/$AI_SERVICE_NAME.d/gui.conf"
    for old in $OLD_AI_SERVICE_NAMES; do
        [ -f "$SYSTEMD_DIR/$old" ] || continue
        # 예전 HAI 설치의 cctv_ai.service와 12/11 전 이름 port_cctv_ai.service는 끄고 지웁니다(같이 돌면 NPU 메모리가 넘칩니다).
        sudo systemctl disable --now "$old" 2>/dev/null || true
        sudo rm -f "$SYSTEMD_DIR/$old"
        UNITS_CHANGED=1
        OLD_REMOVED="$OLD_REMOVED $old"
        echo "-> 예전 자동 실행 서비스($old)를 지웠습니다."
    done

    if [ -f "$SYSTEMD_DIR/$AI_SERVICE_NAME" ]; then
        echo "-> $AI_SERVICE_NAME 이 이미 있어 건드리지 않습니다(손으로 넣은 서비스 보존)."
    else
        write_app_unit && APP_CHANGED=1
    fi

    if [ -z "$USER_HOME" ] || [ ! -d "$USER_HOME" ]; then
        echo "⚠️ 사용자 홈 폴더를 찾지 못해 wait_x.sh·cctv_log.sh·gui.conf를 넣지 않았습니다."
        return 0
    fi
    # 아래 세 파일의 내용은 현장 8대의 것과 같습니다(12/13 수집본 sha256으로 확인).
    write_user_file_if_absent "$USER_HOME/wait_x.sh" 0755 << 'EOL'
#!/bin/bash
# 서비스 시작 전에 단말 화면(:0)이 뜰 때까지 최대 90초 기다립니다(12/10). 부팅 직후 화면보다 앱이 먼저 켜지면 화면 없이 떠서.
# 못 붙어도 0으로 끝나 서비스는 켜집니다(앱이 화면 없이 돎).
for i in $(seq 1 45); do
    DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority xset -q >/dev/null 2>&1 && exit 0
    sleep 2
done
exit 0
EOL
    wait_ok=$?
    # shortcut: 로그 파일 경로가 ~/pctc로 박혀 있음(현장과 같은 내용), 앱을 다른 폴더에 깔면 이 줄을 고칠 것(서비스가 있으면 journal을 봐서 안 씀).
    write_user_file_if_absent "$USER_HOME/cctv_log.sh" 0755 << 'EOL'
#!/bin/bash
# CCTV 앱 로그 끝부분을 계속 보여 줍니다(12/10). 앱이 서비스(cctv_port 또는 port_cctv_ai)로 돌면 그 서비스 기록(journal)을,
# 아니면 앱 로그 파일을 따라갑니다. 이 창을 닫아도 앱에는 영향이 없고, 바탕화면 "CCTV 로그"로 다시 열 수 있습니다.
# ssh로 볼 때: ssh <단말> ~/cctv_log.sh
SVC=""
for s in cctv_port port_cctv_ai; do systemctl is-active -q $s && { SVC=$s; break; }; done
[ -z "$SVC" ] && for s in cctv_port port_cctv_ai; do systemctl is-enabled -q $s 2>/dev/null && { SVC=$s; break; }; done
printf '\033]0;CCTV 로그 (%s)\007' "${SVC:-파일}"
[ -n "$SVC" ] && exec journalctl -u "$SVC" -f -n 200 -o cat
exec tail -n 200 -F "$HOME/pctc/CCTV_EVENT_ALERT/logs/cctv_$(date +%Y%m%d).log"
EOL
    # 로그인하면 로그 창이 뜹니다(다음 로그인부터).
    write_user_file_if_absent "$USER_HOME/.config/autostart/cctv-log.desktop" 0644 << EOL
[Desktop Entry]
Type=Application
Name=CCTV 로그
Comment=CCTV 앱 로그 끝부분 보기(창을 닫아도 앱은 계속 돎)
Exec=x-terminal-emulator -e $USER_HOME/cctv_log.sh
Icon=utilities-terminal
Terminal=false
EOL

    if [ -f "$gui_conf" ]; then
        echo "-> gui.conf가 이미 있어 그대로 둡니다."
    elif [ "$wait_ok" != 0 ]; then
        # ExecStartPre가 없는 파일을 가리키면 서비스가 켜지지 않습니다.
        echo "⚠️ wait_x.sh가 없어 gui.conf를 넣지 않았습니다(부팅 직후 화면보다 앱이 먼저 켜지면 화면 없이 돕니다)."
    # [Unit] After=graphical.target은 넣지 않습니다(머리 주석). 다음 시작부터 적용되므로 APP_CHANGED는 그대로 둡니다.
    elif write_root_file "$gui_conf" 0644 << EOL
[Service]
ExecStartPre=/bin/bash $USER_HOME/wait_x.sh
TimeoutStartSec=180
EOL
    then
        UNITS_CHANGED=1
        echo "-> gui.conf를 넣었습니다(시작 전에 화면을 기다림, 다음 시작부터 적용)."
    fi
}

# cctv_port.service를 씁니다(없을 때만 부름). 탑 4대의 서비스 파일과 같은 내용입니다.
write_app_unit() {
    write_unit "$AI_SERVICE_NAME" << EOL
[Unit]
Description=Port AI CCTV event detection (multi_event_port.py, background)
Requires=dxrt.service
After=network-online.target dxrt.service
Wants=network-online.target
ConditionPathExists=$TARGET_SCRIPT
ConditionPathExists=$CAM_CSV_FILE
ConditionPathExists=$CAM_CONFIG_FILE

[Service]
Type=simple
User=$ACTUAL_USER
WorkingDirectory=$PROJECT_DIR
Environment=PYTHONUNBUFFERED=1 LANG=ko_KR.UTF-8
# NPU·랜카드가 자리 잡을 때까지 잠깐 기다립니다.
ExecStartPre=/bin/sleep 15
ExecStart=/bin/bash -c 'yes "" | exec /usr/bin/python3 -u $TARGET_SCRIPT'
Restart=always
RestartSec=15
TimeoutStopSec=30
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOL
}

# 서비스 파일을 다 쓴 뒤: daemon-reload 한 번, 켜기(enable), 바뀐 것만 다시 시작.
start_services() {
    step "9. 서비스 켜기"
    if [ "$UNITS_CHANGED" = 1 ]; then
        sudo systemctl daemon-reload
    fi
    local old
    for old in $OLD_REMOVED; do sudo systemctl reset-failed "$old" 2>/dev/null || true; done
    sudo systemctl enable "$NIC_STABILITY_SERVICE_NAME" "$POWER_LIMIT_SERVICE_NAME" > /dev/null 2>&1
    if [ "$NIC_CHANGED" = 1 ]; then sudo systemctl start "$NIC_STABILITY_SERVICE_NAME"; echo "-> 랜카드 설정을 적용했습니다."; fi
    if [ "$POWER_CHANGED" = 1 ]; then sudo systemctl start "$POWER_LIMIT_SERVICE_NAME"; fi
    if [ -r /sys/class/powercap/intel-rapl-mmio:0/constraint_1_power_limit_uw ]; then
        echo "-> CPU 단기 전력 한도(MMIO PL2): $(( $(cat /sys/class/powercap/intel-rapl-mmio:0/constraint_1_power_limit_uw) / 1000000 ))W"
    fi

    sudo systemctl enable "$AI_SERVICE_NAME" > /dev/null 2>&1
    if pgrep -u "$ACTUAL_USER" -f "python3? .*multi_event_port\.py" > /dev/null && ! systemctl is-active --quiet "$AI_SERVICE_NAME"; then
        # 직접 실행한 프로그램이 돌고 있으면 지금은 켜지 않습니다(같이 돌면 NPU 메모리가 넘칩니다). 다음 부팅부터 자동 실행.
        echo "⚠️ 직접 실행한 multi_event_port.py가 돌고 있어 서비스는 지금 켜지 않았습니다(다음 부팅부터 자동 실행)."
        echo "   바로 서비스로 바꾸려면 직접 실행한 프로그램을 끈 뒤: sudo systemctl start $AI_SERVICE_NAME"
    elif [ ! -f "$CAM_CONFIG_FILE" ]; then
        echo "⚠️ cameras.json이 없어 서비스가 시작하지 않습니다. 먼저 화면으로 직접 실행해 카메라 설정 마법사를 마치세요:"
        echo "   cd $PROJECT_DIR && python3 multi_event_port.py --gui"
        echo "   마법사가 끝나면 프로그램을 끄고: sudo systemctl start $AI_SERVICE_NAME"
    elif [ "$APP_CHANGED" = 1 ] || ! systemctl is-active --quiet "$AI_SERVICE_NAME"; then
        sudo systemctl restart "$AI_SERVICE_NAME"
        echo "-> $AI_SERVICE_NAME 을 켰습니다(부팅 때마다 자동 실행)."
    else
        echo "-> $AI_SERVICE_NAME 이 이미 돌고 있고 서비스 파일을 새로 쓰지 않아 다시 시작하지 않습니다."
        echo "   코드를 바꿨으면 앱만 다시 켜세요: sudo systemctl restart $AI_SERVICE_NAME"
    fi
    echo "   상태: systemctl status $AI_SERVICE_NAME   출력: journalctl -u $AI_SERVICE_NAME -f"
    echo "   손으로(--gui) 직접 실행할 때는 먼저 멈추세요: sudo systemctl stop $AI_SERVICE_NAME"

    sudo systemctl enable --now ssh > /dev/null 2>&1 || true
}

main() {
    if [ "${1:-}" = "--config-only" ]; then
        step "관제 설정만 다시 합니다 (크레인 ID, cameras.csv → cctv 번호)"
        ensure_system_config || exit 1
        configure_receiver
        exit $?
    fi
    if [ ! -f "$TARGET_SCRIPT" ]; then
        echo "❌ [설치 중단] 이 폴더에 'multi_event_port.py' 파일이 없습니다: $PROJECT_DIR"
        exit 1
    fi
    echo "====================================================="
    echo " 항만 AI CCTV 단말 설치 (multi_event_port.py)"
    echo "====================================================="
    step_packages
    step_network
    step_npu_runtime
    step_npu_firmware
    step_config
    step_models
    write_support_services
    write_app_service
    start_services
    echo "====================================================="
    echo " 🎉 설치 완료"
    echo " ※ AI 추론이 정상 동작하지 않으면 PC를 한 번 껐다 켜 주세요(Cold Boot 권장)."
    echo " ※ PCIe 절전 끄기(pcie_aspm=off)와 render/video 그룹은 재부팅 후 적용됩니다."
    echo " ※ 카메라(cameras.csv)를 바꾸면 'bash install.sh --config-only'로 cctv 번호를 다시 맞추세요."
    echo "====================================================="
}

# source install.sh 로 불러오면 함수만 정의합니다(시험용).
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    main "$@"
fi
