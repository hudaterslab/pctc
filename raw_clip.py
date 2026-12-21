#!/usr/bin/env python3
"""원본 저장기(12/17): 카메라 원본을 메모리(/dev/shm)에 최근 150초만 두고, 필요한 순간만 ~/raw_clips에 남깁니다.

앱(multi_event_port.py)과 따로 돕니다. 이 프로그램이 죽어도 감지는 계속됩니다. 앱 폴더에 두고 system_config.json
raw_clip.enabled가 true일 때만 돕니다(앱도 같은 값을 봄). 카메라 주소와 이벤트는 cameras.csv·cameras.json에서 읽습니다.

실행(cron, 죽으면 1분 안에 다시 켜짐):
  * * * * * flock -n $HOME/.raw_clip.lock python3 $HOME/pctc/raw_clip.py
보관 표시(원본과 앱 이벤트 파일을 ~/raw_clips/keep/으로 복사, 자동으로 지우지 않음):
  python3 raw_clip.py keep <이벤트 번호>

저장 자리: ~/raw_clips/<날짜>/<종류>/<시각>_<이벤트>/<카메라>.mp4, info.json. 로그: ~/raw_clips/raw_clip.log
종류: alarm(알람) near(날 뻔함) landing(착지 표본) idle(평상시 1시간에 10초)
한도 바꾸기(선택, system_config.json raw_clip 아래, 없으면 이 파일 기본값): day_max_gb {종류: GB}, gap_sec {종류: 초},
alarm_gap_sec {이벤트 또는 "*": 초}, skip_events [이벤트](기본 seaside_person), total_max_gb. 저장기가 1초마다 다시 읽음."""
import csv
import glob
import json
import logging
import math
import os
import re
import shutil
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler
from urllib.parse import quote, urlsplit

APP_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.expanduser("~/raw_clips")
REQ_DIR = "/dev/shm/cctv_clip/req"   # multi_event_port.py RAW_CLIP_REQ_DIR과 같아야 함
SEG_DIR = "/dev/shm/cctv_clip/seg"

RING_SEC = 150.0        # 메모리에 남기는 길이
SEG_SEC = 5             # 조각 길이(키프레임에서 잘려 실제로는 조금 더 김)
LATE_SEC = 30.0         # 구간이 끝나고 이만큼 지나도 조각이 안 오면(카메라 끊김) 있는 것만 저장
STALL_SEC = 30.0        # 조각이 이만큼 안 늘면 ffmpeg를 다시 켬
RETRY_SEC = 10.0
MERGE_MAX_SEC = 120.0   # 합친 구간 상한(메모리에 남은 길이 안에서 끝나게)
TOTAL_MAX_GB, KEEP_MAX_GB, DISK_MAX_PCT = 20.0, 10.0, 85.0

KINDS = ("alarm", "near", "landing", "idle")   # 앞쪽이 우선(합치면 앞쪽 종류로 저장)
WINDOW = {"alarm": (30, 30), "near": (30, 30), "landing": (5, 55), "idle": (0, 10)}   # 앞·뒤 초
NEAR_LATE = ("cone_ng", "no_helmet", "no_vest")   # 끝난 뒤에야 아는 이벤트: 날 뻔함을 앞 45초·뒤 15초로
# 12/21 사용자 승인 2안: alarm 1.5GB·idle 0.8GB, landing 3시간에 하나, 같은 알람 5분에 하나(콘 NG·헤드압착은 모두 남김)
DAY_MAX_GB = {"alarm": 1.5, "near": 1.0, "landing": 0.8, "idle": 0.8}
GAP_SEC = {"near": 300.0, "landing": 10800.0}     # 이벤트 종류마다 이 간격에 하나
# 알람: 같은 이벤트·같은 카메라 묶음은 이 간격에 하나({이벤트 또는 "*": 초}, 0이면 제한 없음)
ALARM_GAP_SEC = {"*": 300.0, "cone_ng": 0.0, "yt_head_crush": 0.0}
# 원본을 따로 남기지 않는 이벤트(12/21 사용자: 해측은 앱 이벤트 저장 규칙대로만). 이것만 켜진 카메라는 녹화도 안 함.
SKIP_EVENTS = ("seaside_person",)
# system_config.json raw_clip 아래 같은 이름(소문자) 키로 덮어씀. 기본값은 여기에만 둠(앱 SYS_CFG에 넣으면 단말 파일에 박힘).
DEFAULTS = {"day_max_gb": DAY_MAX_GB, "gap_sec": GAP_SEC, "alarm_gap_sec": ALARM_GAP_SEC, "skip_events": SKIP_EVENTS,
            "total_max_gb": TOTAL_MAX_GB}

log = logging.getLogger("raw_clip")


def mask(text):
    """카메라 주소의 계정을 가립니다."""
    return re.sub(r"://\S*@", "://***@", str(text))


def camera_key(url):
    """앱 extract_ip와 같은 카메라 이름(cameras.json의 키)."""
    parsed = urlsplit(url if "://" in url else f"rtsp://{url}")
    host = parsed.netloc.rsplit("@", 1)[-1].strip("[]").split(":")[0].split(".")[-1]
    path, query = (re.sub(r"[^a-zA-Z0-9]", "_", v) for v in (parsed.path, parsed.query))
    return f"{host}{path}_{query}".strip("_") or "unknown_cam"


def camera_url(url):
    """앱 apply_camera_password와 같음: 비밀번호 자리가 비어 있으면 CAM_PASSWORD를 넣습니다."""
    password = os.environ.get("CAM_PASSWORD", "")
    m = re.match(r"(\w+://)([^/@]*)@(.*)$", url)
    if not password or not m:
        return url
    user, _, current = m[2].partition(":")
    if current and current not in ("<PASSWORD>", "%3CPASSWORD%3E", "${CAM_PASSWORD}", "$CAM_PASSWORD"):
        return url
    return f"{m[1]}{user}:{quote(password, safe='')}@{m[3]}"


def config():
    """system_config.json의 raw_clip 묶음."""
    with open(os.path.join(APP_DIR, "system_config.json"), encoding="utf-8") as f:
        return json.load(f).get("raw_clip") or {}


def enabled():
    return bool(config().get("enabled"))


def apply_config(conf):
    """설정의 한도·간격·제외 이벤트를 기본값 위에 덮어씁니다. 값이 이상하면 ValueError(전 값을 그대로 씀)."""
    global DAY_MAX_GB, GAP_SEC, ALARM_GAP_SEC, SKIP_EVENTS, TOTAL_MAX_GB
    try:
        num = lambda key: {**DEFAULTS[key], **{str(k): float(v) for k, v in (conf.get(key) or {}).items()}}
        day, gap, alarm_gap = num("day_max_gb"), num("gap_sec"), num("alarm_gap_sec")
        skip = tuple(str(e) for e in conf.get("skip_events", DEFAULTS["skip_events"]))
        total = float(conf.get("total_max_gb", DEFAULTS["total_max_gb"]))
    except (TypeError, ValueError, AttributeError) as e:
        raise ValueError(f"raw_clip 한도 설정이 이상함: {e}") from None
    if set(day) - set(KINDS):
        raise ValueError(f"raw_clip.day_max_gb에 모르는 종류: {sorted(set(day) - set(KINDS))}")
    DAY_MAX_GB, GAP_SEC, ALARM_GAP_SEC, SKIP_EVENTS, TOTAL_MAX_GB = day, gap, alarm_gap, skip, total


def load_cameras():
    """{카메라 키: 주소}, 이벤트가 켜진 카메라만. 파일은 앱과 같은 것을 읽습니다."""
    with open(os.path.join(APP_DIR, "cameras.json"), encoding="utf-8") as f:
        conf = json.load(f)
    cams = {}
    with open(os.path.join(APP_DIR, "cameras.csv"), encoding="utf-8-sig") as f:
        for row in csv.reader(f):
            url = re.sub(r"\s+", "", (row[0] if row else "").encode("ascii", "ignore").decode())
            events = (conf.get(camera_key(url)) or {}).get("events") or ()
            if url and not url.startswith("#") and any(e not in SKIP_EVENTS for e in events):
                cams[camera_key(url)] = camera_url(url)
    return cams


# ---------- 카메라 → 메모리 조각 ----------
def start_ffmpeg(key, url):
    folder = os.path.join(SEG_DIR, key)
    os.makedirs(folder, exist_ok=True)
    # setpriv --pdeathsig: 이 프로그램이 강제로 죽어도 ffmpeg가 남아 메모리를 채우지 않게.
    # shortcut: 주소가 ps에 보임(앱·record.py와 같음). ffmpeg 4.4에는 인자를 파일로 주는 길이 없음(7.0부터 -/i), 올리면 바꿀 것.
    p = subprocess.Popen(
        ["setpriv", "--pdeathsig", "KILL", "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
         "-rtsp_transport", "tcp", "-stimeout", "5000000", "-i", url, "-map", "0:v:0", "-c", "copy",
         "-f", "segment", "-segment_time", str(SEG_SEC), "-segment_format", "mpegts", "-strftime", "1",
         os.path.join(folder, "%s.ts")],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    os.set_blocking(p.stderr.fileno(), False)   # 따로 읽는 스레드 없이 루프에서 조금씩 읽음
    return p


def stop_ffmpeg(st):
    if st["p"] is not None:
        st["p"].kill()
        st["p"].wait()
        st["p"].stderr.close()
        st["p"] = None


def watch_cameras(procs, cams, now):
    """카메라마다 ffmpeg 하나를 켜 두고, 죽거나 멈추면 다시 켭니다. procs: {키: {url, p, t(켠 시각), err(마지막 오류)}}"""
    for key in [k for k in procs if cams.get(k) != procs[k]["url"]]:   # 빠졌거나 주소가 바뀐 카메라
        stop_ffmpeg(procs.pop(key))
        log.info(f"{key} 끔(설정에서 빠지거나 주소가 바뀜)")
    for key, url in cams.items():
        st = procs.setdefault(key, {"url": url, "p": None, "t": 0.0, "err": None})
        if st["p"] is not None:
            err = mask((st["p"].stderr.read() or b"").decode("utf-8", "replace").strip())[-300:]
            segs = segments(key)
            fresh = max(st["t"], segs[-1]["end"] if segs else 0.0)
            why = err or None
            # 카메라 시각 값이 멈추면 ffmpeg가 조각을 안 자르고 한 파일에 계속 씀(12/20~21 6대, 20분 438MB).
            # 자라는 파일은 수정 시각이 늘 새로워 정리에 안 걸려 /dev/shm이 차고, 저장 크기 계산을 부풀려 가짜 한도 거절이 남.
            giant = bool(segs) and segs[-1]["end"] - segs[-1]["name"] > STALL_SEC
            if st["p"].poll() is not None:
                why = f"ffmpeg 끝남(코드 {st['p'].returncode}) {err}"
            elif now - fresh > STALL_SEC:
                why = f"{STALL_SEC:g}초 넘게 영상이 안 와 다시 켬"
            elif giant:
                why = f"조각이 {STALL_SEC:g}초 넘게 안 잘려 다시 켬(카메라 시각 값 멈춤)"
            if why and re.sub(r"0x\w+", "", why) != st["err"]:   # 같은 오류가 되풀이되면 한 번만
                st["err"] = re.sub(r"0x\w+", "", why)
                log.warning(f"{key} {why}")
            if st["p"].returncode is not None or now - fresh > STALL_SEC or giant:
                stop_ffmpeg(st)
                if giant:
                    try:
                        os.remove(segs[-1]["path"])   # 구간을 맞춰 자를 수 없어 저장에 못 씀
                    except OSError:
                        pass
            elif st["err"] and segs and segs[-1]["end"] > st["t"] + 2 * SEG_SEC:
                st["err"] = None
                log.info(f"{key} 영상 다시 들어옴")
        if st["p"] is None and now - st["t"] >= RETRY_SEC:
            st["p"], st["t"] = start_ffmpeg(key, url), now


def segments(key):
    """카메라의 조각을 시각 순으로: [{path, name(연 시각, 초), start, end, size}]. end는 파일을 마지막으로 쓴 시각,
    start는 앞 조각에 이어지면 그 끝, 아니면 name입니다(이름은 초 아래가 없음)."""
    out = []
    for path in sorted(glob.glob(os.path.join(SEG_DIR, key, "*.ts"))):
        try:
            st, name = os.stat(path), float(os.path.basename(path)[:-3])
        except (OSError, ValueError):
            continue
        start = out[-1]["end"] if out and abs(out[-1]["end"] - name) < 1.5 else name
        out.append({"path": path, "name": name, "start": start, "end": st.st_mtime, "size": st.st_size})
    return out


def prune_ring(now, jobs):
    """RING_SEC가 지난 조각을 지웁니다(저장을 기다리는 구간의 조각은 남김)."""
    cutoff = min([now - RING_SEC] + [a - 1.0 for job in jobs for a, _ in job["cams"].values()])
    for path in glob.glob(os.path.join(SEG_DIR, "*", "*.ts")):
        try:
            if os.path.getmtime(path) < cutoff:
                os.remove(path)
        except OSError:
            pass


def pick(segs, a, b):
    """구간 [a, b]를 덮는 조각들. 이름이 초 단위라 앞을 1초 넉넉히 봅니다(모자라지 않게).
    구간보다 RING_SEC 넘게 먼저 열린 조각(안 잘리고 자란 것)은 빼서 저장 크기를 부풀리지 않게 합니다."""
    return [s for s in segs if s["end"] > a - 1.0 and a - RING_SEC < s["name"] < b]


# ---------- 요청 ----------
def window(kind, event):
    return (45, 15) if kind == "near" and event in NEAR_LATE else WINDOW[kind]


def add_request(jobs, kind, event, cams, t, info, now):
    """요청을 저장할 일에 넣습니다. 같은 카메라의 시간이 겹치는 일이 기다리고 있으면 합칩니다."""
    before, after = window(kind, event)
    a, b = t - before, t + after
    entry = {"kind": kind, "event": event, "t": t, "info": info}
    for job in jobs:
        shared = [job["cams"][c] for c in cams if c in job["cams"]]
        if shared and all(a <= e and b >= s and max(b, e) - min(a, s) <= MERGE_MAX_SEC for s, e in shared):
            for c in cams:
                s, e = job["cams"].get(c, (a, b))
                job["cams"][c] = (min(a, s), max(b, e))
            job["requests"].append(entry)
            return
    jobs.append({"cams": {c: (a, b) for c in cams}, "requests": [entry]})


def gap_sec(kind, event):
    if kind == "alarm":
        return ALARM_GAP_SEC.get(event, ALARM_GAP_SEC.get("*", 0.0))
    return GAP_SEC.get(kind, 0.0)


def gap_key(kind, event, cams):
    """간격을 세는 단위: 알람은 이벤트·카메라 묶음마다(다른 YT 카메라 알람을 막지 않게), 나머지는 이벤트마다."""
    return (kind, event, *sorted(cams)) if kind == "alarm" else (kind, event)


def read_requests(jobs, known, last, now):
    """앱이 남긴 요청 파일을 읽고 지웁니다. 깨진 것, 모르는 카메라뿐인 것, 이미 지나간 것, 간격 안의 것은 버립니다.
    shortcut: 읽자마자 지워서, 저장을 기다리는 1분 사이에 저장기가 죽으면 그 요청은 없어짐. 자주 죽으면 저장 뒤에 지울 것."""
    for path in sorted(glob.glob(os.path.join(REQ_DIR, "*"))):
        try:
            if path.endswith(".tmp"):   # 앱이 쓰다 죽어 남은 것만 지움
                if now - os.path.getmtime(path) > 60:
                    os.remove(path)
                continue
            with open(path, encoding="utf-8") as f:
                req = json.load(f)
            kind, event, t = req["kind"], re.sub(r"\W", "_", str(req["event"])), float(req["t"])
            if event in SKIP_EVENTS:   # 원본을 남기지 않는 이벤트: 로그 없이 버림(해측은 하루 수백 건)
                os.remove(path)
                continue
            cams = [c for c in req["cams"] if c in known]
            if kind not in WINDOW or not math.isfinite(t) or t > now + 60 or not cams:
                raise ValueError(f"종류·시각·카메라가 맞지 않음(카메라 {req['cams']})")
            if t + window(kind, event)[1] < now - RING_SEC:
                log.info(f"지나간 요청 버림: {kind} {event} {now - t:.0f}초 전")
            elif abs(t - last.get(key := gap_key(kind, event, cams), -math.inf)) < (gap := gap_sec(kind, event)):
                log.info(f"간격 {gap:g}초 안이라 건너뜀: {kind} {event}")
            else:
                last[key] = t
                add_request(jobs, kind, event, cams, t, req.get("info") or {}, now)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            log.warning(f"요청 파일을 못 읽어 버림({os.path.basename(path)}): {e}")
        try:
            os.remove(path)
        except OSError:
            pass


def add_idle(jobs, known, tried, now):
    """평상시: 1시간마다 모든 카메라 10초. 이번 시간 것이 이미 있으면(다시 켜진 경우) 하지 않습니다."""
    hour = time.strftime("%Y%m%d/idle/%H", time.localtime(now))
    if known and hour not in tried:
        tried.clear()
        tried.add(hour)
        if not glob.glob(os.path.join(OUT_DIR, hour + "*")):
            add_request(jobs, "idle", "idle", list(known), now + 15, {}, now)   # 막 켠 때는 카메라가 붙을 시간이 필요함


# ---------- 저장 ----------
def tree_bytes(path):
    return sum(os.lstat(os.path.join(d, f)).st_size for d, _, names in os.walk(path) for f in names)


def job_ready(job, now):
    """구간을 덮는 조각이 모두 닫혔는지: 구간이 끝난 뒤에 시작한 조각이 있으면 됨. 카메라가 끊겼으면 LATE_SEC까지만 기다림."""
    return all(now > b + LATE_SEC or (now > b and (segments(c) or [{"name": 0}])[-1]["name"] >= b)
               for c, (_, b) in job["cams"].items())


def save_job(job, now):
    """조각을 다시 압축하지 않고 이어 붙여 카메라마다 mp4로 남기고 info.json을 씁니다. 저장한 폴더를 돌려줍니다."""
    main = min(job["requests"], key=lambda r: KINDS.index(r["kind"]))   # 종류 우선, 같으면 먼저 온 요청
    kind, at = main["kind"], time.localtime(main["t"])
    name = f"{kind} {main['event']} {time.strftime('%H:%M:%S', at)}"
    picked = {c: pick(segments(c), a, b) for c, (a, b) in job["cams"].items()}
    need = sum(s["size"] for segs in picked.values() for s in segs)
    if not need:
        log.warning(f"저장 못 함(그 시각 영상이 없음): {name} 카메라 {sorted(picked)}")
        return None
    disk = shutil.disk_usage(OUT_DIR)
    pct = 100.0 * disk.used / (disk.used + disk.free)
    if pct > DISK_MAX_PCT:
        log.warning(f"디스크 {pct:.0f}% 사용이라 저장 안 함: {name}")
        return None
    kind_dir = os.path.join(OUT_DIR, time.strftime("%Y%m%d", at), kind)
    if tree_bytes(kind_dir) + need > DAY_MAX_GB[kind] * 1e9:
        log.warning(f"{kind} 하루 한도 {DAY_MAX_GB[kind]:g}GB를 넘어 저장 안 함: {name}")
        return None
    base = folder = os.path.join(kind_dir, f"{time.strftime('%H%M%S', at)}_{main['event']}")
    n = 1
    while os.path.exists(folder):
        n += 1
        folder = f"{base}_{n}"
    os.makedirs(folder)
    info = {"kind": kind, "requests": [dict(r, time=iso(r["t"])) for r in job["requests"]], "cams": {}}
    for cam, segs in picked.items():
        a, b = job["cams"][cam]
        out = os.path.join(folder, f"{cam}.mp4")
        if not segs or not join_segments(segs, out):
            info["cams"][cam] = {"saved": False}
            log.warning(f"{name} {cam} 저장 못 함({'이어 붙이기 실패' if segs else '그 시각 영상이 없음'})")
            continue
        # 빠진 시간 = 구간 앞뒤로 모자란 시간 + 조각 사이 틈(카메라 끊김)
        edges = [a] + [v for s in segs for v in (s["start"], s["end"])] + [b]
        missing = sum(max(0.0, y - x) for x, y in zip(edges[::2], edges[1::2]))
        info["cams"][cam] = {"saved": True, "start": iso(segs[0]["start"]), "end": iso(segs[-1]["end"]),
                             "want": [iso(a), iso(b)], "event_at_sec": round(main["t"] - segs[0]["start"], 1),
                             "missing_sec": round(missing, 1), "bytes": os.path.getsize(out)}
    with open(os.path.join(folder, "info.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1, ensure_ascii=False)
    log.info(f"저장 {os.path.relpath(folder, OUT_DIR)} 요청 {len(job['requests'])}건, {tree_bytes(folder) / 1e6:.0f}MB, "
             f"빠진 시간 {max((c.get('missing_sec', 0) for c in info['cams'].values()), default=0):g}초")
    return folder


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t)) + f".{int(t % 1 * 10)}"


def join_segments(segs, out):
    """조각 길이를 차례로 더해 잇는 concat 방식이라, 중간에 카메라가 다시 붙어 시각이 처음으로 돌아가도 이어집니다."""
    cmd = ["nice", "-n", "10", "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
           "-protocol_whitelist", "pipe,file", "-i", "pipe:0", "-map", "0:v:0", "-c", "copy", out]
    try:
        r = subprocess.run(cmd, input="".join(f"file 'file:{s['path']}'\n" for s in segs), capture_output=True,
                           text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning(f"이어 붙이기 실패: {e}")
        return False
    if r.returncode != 0:
        log.warning(f"이어 붙이기 실패(코드 {r.returncode}): {mask(r.stderr.strip())[-300:]}")
    return r.returncode == 0 and os.path.isfile(out) and os.path.getsize(out) > 0


def trim_total():
    """날짜 폴더 합이 TOTAL_MAX_GB를 넘으면 오래된 저장부터 폴더째 지웁니다. keep과 로그는 보지 않습니다."""
    days = os.path.join(OUT_DIR, "[0-9]" * 8)
    clips = sorted((c.split(os.sep)[-3], os.path.basename(c), tree_bytes(c), c) for c in glob.glob(os.path.join(days, "*", "*")))
    total = sum(c[2] for c in clips)
    for _, _, size, path in clips:
        if total <= TOTAL_MAX_GB * 1e9:
            break
        shutil.rmtree(path, ignore_errors=True)
        total -= size
        log.info(f"전체 {TOTAL_MAX_GB:g}GB를 넘어 지움: {os.path.relpath(path, OUT_DIR)}")
    for folder in glob.glob(os.path.join(days, "*")) + glob.glob(days):
        try:
            os.rmdir(folder)   # 빈 폴더만 지워짐
        except OSError:
            pass


# ---------- 보관 표시 ----------
def keep(event_id):
    """이벤트 번호가 든 원본 폴더와 앱 이벤트 파일(사진·영상·기록)을 keep/<번호>/로 복사합니다."""
    if not re.fullmatch(r"[\w-][\w.-]*", event_id):
        return f"이벤트 번호가 이상합니다: {event_id}"
    copies = []
    for path in glob.glob(os.path.join(OUT_DIR, "[0-9]" * 8, "*", "*", "info.json")):
        with open(path, encoding="utf-8") as f:
            if any(r["info"].get("event_id") == event_id for r in json.load(f)["requests"]):
                folder = os.path.dirname(path)
                copies += [(p, os.path.join("raw", os.path.relpath(p, OUT_DIR))) for p in glob.glob(folder + "/*")]
    raw_count = len(copies)
    events = os.path.join(APP_DIR, "CCTV_EVENT_ALERT", "events")
    for d, _, names in os.walk(events):
        for name in names:
            path, found = os.path.join(d, name), []
            if event_id in os.path.relpath(path, events):
                found = [path]
            elif name.endswith(".meta.json"):   # 영상은 이름에 번호가 없고 옆 meta.json에만 있음
                with open(path, encoding="utf-8", errors="replace") as f:
                    if f'"{event_id}"' in f.read():
                        stem = glob.escape(path[:-len(".meta.json")])
                        found = glob.glob(stem + ".*") + glob.glob(stem + "_orig.*") + glob.glob(stem + "_rect.*")
            copies += [(p, os.path.join("app", os.path.relpath(p, events))) for p in found]
    if not copies:
        return f"이벤트를 찾지 못했습니다: {event_id}"
    root = os.path.join(OUT_DIR, "keep")
    copies = [(src, os.path.join(root, event_id, rel)) for src, rel in copies]
    size = sum(os.path.getsize(src) for src, dst in copies if not os.path.exists(dst))
    if tree_bytes(root) + size > KEEP_MAX_GB * 1e9:
        return f"보관 {KEEP_MAX_GB:g}GB가 차서 더 받지 않습니다. {root}에서 필요 없는 것을 지우고 다시 하세요."
    os.makedirs(root, exist_ok=True)
    if shutil.disk_usage(root).free < size + 5e9:
        return "디스크 여유가 5GB보다 적어져 복사하지 않습니다."
    for src, dst in copies:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    print(f"보관함: {os.path.join(root, event_id)} (원본 {raw_count}개, 앱 파일 {len(copies) - raw_count}개, {size / 1e6:.0f}MB)")
    if not raw_count:
        print("원본은 없습니다(이벤트 뒤 1분 안이면 저장이 끝난 다음 다시 하세요).")
    return None


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "keep":
        sys.exit(keep(sys.argv[2]))
    if len(sys.argv) > 1:
        sys.exit(__doc__)
    if not enabled():
        return   # cron이 1분마다 다시 봄
    for folder in (OUT_DIR, REQ_DIR, SEG_DIR):
        os.makedirs(folder, exist_ok=True)
    handler = RotatingFileHandler(os.path.join(OUT_DIR, "raw_clip.log"), maxBytes=5_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.info("원본 저장기 시작")
    procs, jobs, last, tried, cams = {}, [], {}, set(), {}
    while True:
        try:
            now = time.time()
            prune_ring(now, jobs)   # 맨 앞: 아래가 계속 실패해도 메모리가 차지 않게
            try:
                conf = config()
                if not conf.get("enabled"):
                    log.info("raw_clip.enabled가 꺼져 끝냅니다")
                    return
                apply_config(conf)
                cams = load_cameras()   # 관제가 이벤트를 켜고 끄면 cameras.json이 바뀜
            except (OSError, ValueError) as e:
                log.warning(f"설정 파일을 못 읽어 전 값을 씀: {e}")
            watch_cameras(procs, cams, now)
            read_requests(jobs, cams, last, now)
            add_idle(jobs, cams, tried, now)
            for job in [j for j in jobs if job_ready(j, now)]:
                jobs.remove(job)
                if save_job(job, now):
                    trim_total()
        except Exception:
            log.error(mask(logging.Formatter().formatException(sys.exc_info())))
        time.sleep(1.0)


if __name__ == "__main__":
    main()
