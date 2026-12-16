# 항만 AI CCTV (pctc)

## 프로젝트 개요
- 크레인 카메라 영상을 DeepX NPU 단말에서 판정하는 PCTC(평택) 항만 AI CCTV. 이벤트 7종: 콘 미제거 출차(콘 NG)+컨테이너 OCR, YT 헤드압착, 위험구역 사람 진입(HDS), 해측 추락(seaside_person), 안전모·조끼 미착용, 작업중 트럭출발(early_depart).
- 12/03부터 이 저장소는 PCTC 전용이다. HJIT(인천) 전용인 과속(레이더)·Backreach와 HJIT/PCTC 현장 고르기는 걷어냈고 HJIT 코드는 별도 저장소에 있다(걷어내기 전 커밋 태그 `before-pctc-only-20261202`).
- 프로그램은 `multi_event_port.py` 한 파일(예전 이름 `multi_event_integrated.py`. `.trail/learnings`의 옛 이름은 이 파일을 뜻함).
- README.md는 GitLab 기본 템플릿이라 참고할 내용이 없다. 원격 저장소: `http://192.168.1.173/hudaters_lab1/pctc.git`.

## 구조·실행
- `multi_event_port.py`: 전체 앱. 기본 설정값은 파일 앞쪽 `SYS_CFG` 기본값(모델 키 `models`, 관제 주소 `RECEIVER_DEFAULT_URL`, `event_config.*`).
- `install.sh`: 단말 설치(NPU 드라이버, 패키지, 크레인 ID, 서비스 `port_cctv_ai`). `--config-only`는 관제 설정만 다시 한다. 사용법은 파일 머리 주석을 볼 것.
- `download.sh`: 허깅페이스 `HudatersU/port`에서 `.dxnn`·`.onnx` 모델을 `multi_event_port.py` 옆으로 받는다(sha256이 같으면 건너뜀).
- `setup_remote.sh`: 단말 원격 접속 설정(Tailscale, x11vnc 5900, 자동 로그인, SSH).
- `cameras_gantry.csv`: 173 서버 RTSP 시험 스트림(`gantry142~146`). 이름의 146은 146 단말이 아니라 스트림 이름이다.
- `container_dict.txt`, `plate_dict.txt`: 컨테이너·번호판 OCR 문자 사전.
- `docs/deliverables/`: 산출물과 시험 스크립트. git에 올리지 않는다(untracked 유지).
- 실행: `python3 multi_event_port.py --gui`. 처음에는 GUI 설정 마법사로 `cameras.json`을 만들어야 한다. 이 파일이 없으면 서비스가 시작하지 않는다.
- 서비스가 돌고 있으면 `sudo systemctl stop port_cctv_ai` 후 `--gui`로 실행한다(같이 돌면 NPU 메모리가 넘친다). 로그: `journalctl -u port_cctv_ai -f`, `CCTV_EVENT_ALERT/logs`.
- `*.json`, `*.csv`, `*.dxnn`, `*.onnx`는 gitignore 대상이다. `system_config.json`, `cameras.json`, `cameras.csv`, 모델은 단말마다 따로 있다.

## 장비·서버·모델
- 접속 계정·비밀번호·카메라 계정은 여기에 적지 않는다. SSH 별칭은 `~/.ssh/config`에 있다.
- 12/11에 현장 8대 Tailscale 이름을 `pctc-N-under`(언더, 옛 `pctc-gc00N`)·`pctc-N-top`(탑, 옛 `pctc-gc00N-2`)으로 바꿨다(IP 그대로). SSH 별칭은 새 이름·옛 이름 둘 다 된다. OS 이름 변경은 `docs/tools/hostname_8.cmd`. VNC 8대 보기: `docs/tools/vnc_8.cmd`.
- 146 단말(시험 단말, PL64): `hudaters@192.168.1.146` (별칭 `cpphai-test`). 과속 시험 단말이라 12/03부터 HJIT 저장소를 쓴다.
- 173 서버: `dhkim@192.168.1.173` (별칭 `fish-server`). GitLab, 시험 RTSP 스트림(:18554, `~/cone_streams`), 모델 학습을 맡는다. Tailscale 주소 `100.123.1.173`(hudaters-173-server). 사무실 밖에서는 192.168.1.173에 안 닿으므로 터널(`ssh -N -o HostName=100.123.1.173 -D 127.0.0.1:18081 fish-server`)을 띄우고 `git -c http.proxy=socks5h://127.0.0.1:18081 push origin main`으로 푸시한다(원격 주소를 Tailscale 주소로 바꾸면 저장된 GitLab 로그인과 안 맞음, 12/08).
- .13 단말(과속 현장용): `hudaters@192.168.1.13` (별칭 `port-13`). 12/03부터 HJIT 저장소를 쓴다(이 저장소 코드를 넣지 않는다).
- gc-004 단말(PCTC 4호기, `pctc-gc004`): `hudaters@100.69.110.2` (Tailscale). 클론 위치 `~/pctc`. 앱이 서비스로 돌고 있을 수 있으니 올리기 전에 상태를 먼저 확인한다.
- gc-001 단말(PCTC 1호기, `pctc-gc001`): `hudaters@100.108.84.33` (Tailscale, 12/03 연결). 내부망 `enp3s0 192.168.1.31`(카메라 망), `eno2 192.168.50.101`. `~/pctc`는 있지만 `cameras.json`이 없고 앱 서비스도 없다(12/03). 옛 `~/hai`(`multi_event.py`)가 남아 있다. 12/03에 닿은 장비: 112~116 XNP-6341RH(PTZ, 114는 샤시 위, 115·116은 해측), 211 QNO-C6083R(측면, 광각 상태), 스피커 219(SPA-H200, SIP 응답). 210·212·213·218은 응답 없음. 카메라 계정은 2호기와 같다. 화면보호기(xscreensaver)는 12/03에 껐다.
- gc-002 단말(PCTC 2호기): `hudaters@100.115.95.31` (Tailscale). 클론 위치 `~/pctc`. PLC·CPS 도커(`localhost:24000`)가 이 단말에 있다. 그 크레인 CPS 알람 서버는 `192.168.1.3:4010`(12/03 단말 `cps_alarm.host` 확인). gc-002 내부망 `enp3s0 192.168.1.32`, `eno2 192.168.50.102`.
- gc-002·gc-004의 서비스 이름은 `cctv_port`다(옛 `install.sh`에 서비스 단계가 없어 따로 넣음, `port_cctv_ai` 아님). 두 단말 모두 sudo에 비밀번호가 필요하다. 재시작은 사용자가 `sudo systemctl restart cctv_port`로 하거나, MainPID에 SIGINT를 보내면 `Restart=always`로 15초 뒤 다시 켜진다.
- gc-003 단말(PCTC 3호기, `pctc-gc003`): `hudaters@100.72.112.32` (Tailscale). 클론 위치 `~/pctc`. 내부망 `enp3s0 192.168.1.33`(카메라 망), `eno2 192.168.50.103`. PLC 도커 `localhost:24000`이 응답한다. 12/01에 2호기 설정을 끝자리만 바꿔 옮겼다: 230~233 콘 NG(묶음 `3`), 234·235·237 해측(스피커 238), 236 YT 헤드압착·HDS. 관제 번호는 2호기와 같은 순서(230~235=1~6, 237=7, 236=8, 사용자 결정). 해측 위험 구역·관제 ROI·236 PLC 보정값은 비워 두었고 `plc_cps.use_for_events`는 false다(236 보정 전). 스피커 238(SPA-H200)은 해측(사용자 확인 12/01), 239는 확인 안 됨(12/01 ping 무응답). 192.168.1.3은 ping만 되고 4010이 닫혀 있다(12/01). 앱 서비스는 아직 없다: 2호기와 같은 `cctv_port.service`를 `~/cctv_port.service`에 두었으니 사용자가 sudo로 등록한다. 옛 `cctv_ai.service`(`~/hai/multi_event.py`)가 enabled로 남아 있다(`cctv_port`와 Conflicts). 모델은 2호기와 같게 맞췄고 예전 `cone`·`side`는 `*_bak_20261201.dxnn`으로 남겼다. 측면 카메라 230~233은 12/01에 2호기에서 복사한 `cam_zoom.py`로 896단계에 맞췄다(전에는 광각 끝이었음).
- 3-2 단말(`pctc-gc003-2`, 신규 PL64): `hudaters@100.99.36.45` (Tailscale, ssh 별칭 `pctc-gc003-2`). 3호기 카메라 망에 있다: `enp3s0 192.168.1.37`, `eno2 192.168.50.107`. 12/07에 230·233·236·237 카메라, 스피커 238, CPS 알람 서버 192.168.1.3이 닿았다. PLC API(`localhost:24000`)는 없다. gc-003이 꺼져 있을 때 3호기 카메라는 이 단말로 확인한다.
- PCTC 콘 NG 측면 카메라: 4호기 240~243(묶음 `4`), 2호기 220~223(묶음 `2`), Hanwha QNO-C6083R. 크레인마다 카메라 망(192.168.1.x)이 따로라 그 크레인 단말에서만 닿는다.
- 측면 카메라 줌 기준: 광각 끝에서 896단계(광각 대비 2.44배, 11/25 240 기준). 카메라가 줌 값을 알려 주지 않아 단말 `~/pctc/cam_zoom.py`(`apply <ip> 896`)로 맞추고 `camera_zoom.json`에 기록한다.
- 모델(`SYS_CFG["models"]`): `face.dxnn`, `plate.dxnn`, `topdown.dxnn`, `side.dxnn`, `cone.dxnn`, `container_ocr_detector.dxnn`, `container_rec_48x320.dxnn`, `hanjin_cctv_v2.dxnn`(해측·안전모·조끼 사람), `helmet_260622.dxnn`, `vest.dxnn`, 컨테이너 OCR CPU용 `container_ocr.onnx`.
- `.dxnn`은 `dx_engine`이 있는 DeepX 단말에서만 돈다. 개발 PC에서는 side·cone 추론을 할 수 없다.
- 관제: PCTC 관제(`RECEIVER_DEFAULT_URL`, 마법사는 주소만 묻는다). 영상은 헬스체크 `activeStreaming`이 true일 때만 보낸다. 단말 자신의 PLC·CPS(`localhost:24000/api/v1/edge/cpsPlc`)를 늘 받는다. `plc_cps.use_for_events`(기본 꺼짐)를 켜야 판정에 쓴다: YT 헤드압착·HDS(`yt_zone_person`) 대상 YT = 스프레더 잠김(`spreader_twistLock`) + `trolley_pos`가 속한 차선의 화면 띠(`plc_lanes`, 지금은 더미라 보정 필요) 안에 샤시 중심. CPS 차선은 로그에만 남긴다(11/24). 갠트리 이동 중(`gantry_cmd`)에는 콘 판정을 쉰다. 값이 없거나 `stale_sec` 넘게 안 바뀌면 영상만으로 판정한다.

## 판정 로직 핵심 규칙
- 콘 NG 흐름: side 모델로 컨테이너 검출 → 원본 해상도에서 모서리 크롭 → cone 모델 → NG이면 container_ocr_detector와 OCR 순으로 돈다. 콘 크롭은 LANDED·DEPARTING 단계에서만 한다.
- 콘 NG 묶음: 한 크레인 차선의 카메라 4대가 판정기 하나를 같이 쓴다(`event_config.cone_ng.groups`, 카메라 IP로 묶음). 카메라끼리 같은 객체인지는 따지지 않는다(사용자 결정). 한 카메라에서 나면 묶인 카메라도 함께 저장한다.
- 증거 영상은 카메라끼리 섞지 않는다. 콘을 본 카메라와 OCR한 카메라만 쓰고, 4분할 영상(`group_video`)을 만든다.
- 관제 전송: 콘 NG는 `api_event_type` 15. 컨테이너 상자와 함께 콘 상자(`label: cone`)도 보내고, OCR 결과는 bbox JSON 끝에 붙인다.
- 콘 NG의 한계: `max_containers` 1이면 트윈 리프트에서 가장 큰 컨테이너만 본다. 폭 기준 `min_w_frac` 0.3에 20ft가 걸러질 수 있다. 전역으로 낮추면 먼 배경 컨테이너가 들어온다.
- 납작콘은 지금 측면 카메라 화질로는 보이지 않는다. 영상 보정이나 기울기 판정은 효과가 없어 뺐다. 카메라 위치를 바꿔야 풀린다.
- 관측 횟수: 착지 뒤에 관측 Hz를 낮추는 방식은 효과가 없고 세션을 쪼개서 뺐다. `idle_observe_hz` 3.0만 남겼다.
- 해측 추락: 현장에서 거리 보정을 할 수 없다. 위험구역은 화면에 한 번 그린 그대로 쓴다(카메라가 크레인 빔에 달려 안벽 끝선이 화면에서 제자리). 색으로 끝선을 찾아 구역을 옮기던 가변 ROI는 배가 붙으면 끝선을 못 찾아 판정이 멈춰서 11/25에 뺐다. 다시 제안하지 않는다.
- 해측 사람 검출은 `hanjin_cctv_v2`(모델 키 `HANJIN_V2`, person·signalman. lowerbody는 11/26에 뺌)를 쓴다. 바로 위에서 보는 돔 카메라는 `foot: "center"`(박스 가운데).
- 옛 단말 설정에 `speeding`·`backreach` 이벤트가 남아 있으면 앱이 경고하고 뺀다(`drop_unknown_events`). 관제 주소에 `/pctc/`가 없으면 시작할 때 경고한다.
- 녹화: 이벤트 앞뒤 30초(`REC_PRE_SEC`/`REC_POST_SEC`).

## 작업 규칙
- 단말 시험은 사용자가 직접 실행하는 경우가 많다. 준비만 하고, 실행 방법을 알려 준다.
- 커밋 메시지는 한국어로 `<이벤트>: 무엇을 바꿨는지(날짜)` 형식을 따른다(예: `콘 NG: ...(11/18)`, `YT 사람 진입: ...`).
- `multi_event_port.py`의 줄끝은 LF로 유지한다.
- 시험에서 효과가 없다고 판정된 코드는 머지 전에 걷어낸다.

## 하지 말 것
- `.claude/settings.json`, `docs/`를 커밋하지 않는다.
- 비밀번호, 토큰, 카메라·VNC 계정을 파일이나 커밋에 남기지 않는다.
- 같은 객체 매칭(지면 좌표 등)이나 미터 단위 거리 보정을 다시 제안하지 않는다. 사용자가 이미 기각했다.

## trail
- 코드를 찾을 때는 grep·파일 읽기 전에 `trail ask "<질문>"`부터 쓴다. 작업 전 `.trail/learnings/`에서 관련 기록을 확인한다.
- 원인·결정·버린 방법처럼 코드만으로 알 수 없는 것을 알아내면 `trail note`로 남긴다. 같은 규칙이 이미 있으면 새로 만들지 않고 기존 기록을 고친다.
- 12/16부터 `.trail/`(learnings·훅 스크립트·README)은 저장소에 커밋해 팀과 같이 쓴다(main 8c82b2f). `cache/`와 상태줄 스크립트는 `.trail/.gitignore`로 뺀다. learning을 커밋하기 전에 비밀번호·토큰·카메라 계정이 없는지 확인한다.
