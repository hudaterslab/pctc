import os
import sys

os.environ["GST_VAAPI_DISPLAY"] = "drm"
os.environ["GST_VAAPI_DRM_DEVICE"] = "/dev/dri/renderD128"
os.environ["LIBVA_DRIVER_NAME"] = "iHD"
os.environ["GST_VAAPI_ALL_DRIVERS"] = "1"
os.environ["GST_PLUGIN_FEATURE_RANK"] = "vah264dec:MAX,vah265dec:MAX"
import gc
import json
import csv
import copy
import functools
import shutil
import subprocess
import cv2
import math
import numpy as np
import time
import datetime
import traceback
import threading
import queue
import logging
import psutil
import atexit
from collections import Counter, deque, defaultdict
import concurrent.futures
import re
import requests
import socket
import sqlite3
import pytz
from urllib.parse import urlsplit, quote
from logging.handlers import TimedRotatingFileHandler, QueueHandler, QueueListener
import argparse
import signal
from pathlib import Path
from dataclasses import dataclass
from statistics import median
try:
    import fcntl  # 리눅스 파이프 크기 조절(영상 수신기). 윈도우에는 없습니다.
except ImportError:
    fcntl = None

requests.packages.urllib3.disable_warnings(requests.packages.urllib3.exceptions.InsecureRequestWarning)


# ============================================================================
# § [1/20] config — 설정·상수  (나중 파일: port_cctv/config.py)
# § 담은 것: 이벤트 이름·모델 클래스 표·관제 상수, 기본 설정(load_system_config)과 SYS_CFG, 공용 실행기(사진 저장·관제 전송·영상 마무리)
# § 쓰는 섹션: 이 섹션보다 위(없음)만
# § 나눌 때: import 때 system_config.json을 기본값과 합쳐 다시 씀(install.sh가 이것으로 파일을 만듦). PROJECT_ROOT는 __file__ 기준이라 진입 파일 폴더로 바꿀 것
# ============================================================================
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))

CONFIG_COMMON_FILE = os.path.join(PROJECT_ROOT, "system_config.json")

CONFIG_CAMERAS_FILE = os.path.join(PROJECT_ROOT, "cameras.json")

CAMERA_LIST_FILE = os.path.join(PROJECT_ROOT, "cameras.csv")

EVENT_ROOT_DIR = os.path.join(PROJECT_ROOT, "CCTV_EVENT_ALERT")

SCREEN_WIDTH = 1280

SCREEN_HEIGHT = 720

WATCHDOG_TIMEOUT = 30.0

# 사진 가리기(얼굴·번호판)에 쓰는 공통 사람·차량 번호입니다. topdown·side·한진 모델 검출을 이 번호로 바꿔 넘깁니다.
# (예전 과속 모델 번호를 그대로 쓴 것이라 번호가 띄엄띄엄입니다.)
ID_G_TRUCK = 0        # trunklinetruck

ID_G_CAR = 1          # normalvehicle

ID_G_PERSON = 6       # person(지금 모델에는 없는 자리)

ID_PERSON_LOW = 7     # lowerbody(지금 모델에는 없는 자리)

# 번호판을 가릴 차량 번호
TARGET_VEHICLES = [ID_G_CAR, ID_G_TRUCK]

# ------------------------------------------------------------
# 항만 이벤트(PCTC): 콘 미제거 출차(cone_ng), YT 헤드압착(yt_head_crush, yt_zone_person), 해측 추락, 안전모·조끼, 작업중 트럭출발
# ------------------------------------------------------------
CONE_NG_EVENT = "cone_ng"

# YT 헤드압착(협의안 v2 02): 헤드압착 알람과 양하 중 위험구역 사람 진입 알람을 이벤트 둘로 나눴습니다.
# 쿨다운이 이벤트 이름 단위라서, 하나로 묶으면 사람 알람 때문에 헤드압착 알람이 쿨다운에 막힙니다.
YT_HEAD_CRUSH_EVENT = "yt_head_crush"

YT_ZONE_PERSON_EVENT = "yt_zone_person"

YT_EVENTS = (YT_HEAD_CRUSH_EVENT, YT_ZONE_PERSON_EVENT)

# 해측 추락 방지: 크레인에서 비스듬히 내려다보는 카메라 묶음(보통 3대)으로 안벽 끝 위험 구역의 사람을 봅니다.
SEASIDE_PERSON_EVENT = "seaside_person"

# 안전모 미착용(hai multi_event.py HelmetDetector를 옮김, 11/28): 사람은 한진 모델(해측과 같은 사람 자리), 머리는 안전모 전용 모델.
NO_HELMET_EVENT = "no_helmet"

# 안전조끼 미착용(11/29): 사람은 한진 모델(안전모와 같음), 조끼는 조끼 모델(VEST)을 사람 몸 둘레 원본 크롭에서 돌립니다.
# 관제 번호가 없어 단말에만 저장합니다(api_event_type None).
NO_VEST_EVENT = "no_vest"

# 작업중 트럭출발 감지(12/01, 관제 17 EARLY_DEPART): 스프레더가 컨테이너를 잡은 채(트위스트락 잠김) 샤시 높이 근처에 있는데
# YT가 출발하면 냅니다(양하·적하 모두). PLC로 그 상태인지 보고, 콘(side)·실빔 카메라로 트럭이 움직이는지 봅니다.
EARLY_DEPART_EVENT = "early_depart"

# 한진 모델 사람만 쓰는 이벤트(topdown 자리에서 한진 모델을 돌림). 해측은 person_model로 topdown이나 해측 전용 모델(SEASIDE)도 고를 수 있습니다.
HANJIN_PERSON_EVENTS = (SEASIDE_PERSON_EVENT, NO_HELMET_EVENT, NO_VEST_EVENT)

# 사람 자리(엔진 결과 last_topdown_res·추적기 trk_topdown)를 쓰는 이벤트입니다.
PERSON_TOPDOWN_EVENTS = (*YT_EVENTS, *HANJIN_PERSON_EVENTS)

# topdown.dxnn 모델 키(system_config.json models 등의 키)입니다. 이 모델을 쓰는 이벤트(YT)는 모두
# 엔진 하나와 추적기 하나(Camera.trk_topdown)를 같이 씁니다. 사람·차량도 9클래스 topdown이 찾습니다.
TOPDOWN_MODEL = "TOPDOWN"

# topdown.dxnn 클래스(1280x736). 0~8은 9클래스 모델과 같고, 13클래스 모델(12/10 train_v1)은 9~12를 더 냅니다.
# 9클래스 모델도 이 이름표로 그대로 돕니다(9~12를 안 낼 뿐). 트위스트락은 cone.dxnn이 찾습니다.
# 14클래스 모델(12/23 v6·v7)의 13번 EXTRA(비정형 화물)는 판정에 안 써서 이름표에 넣지 않습니다(넣으면 기본 점수 기준이 붙어
# 판정에 들어옴). load_event_models가 버립니다.
TOPDOWN_CLASS_NAMES = ("YT_HEADER", "CONTAINER_40FT", "CONTAINER_20FT", "YT_CHASSIS_EMPTY", "YT_CHASSIS_HALF",
                       "TANK_20FT", "SPREADER", "PERSON", "VEHICLE",
                       "GRAB_SPREADER_20FT", "GRAB_SPREADER_40FT", "FLOOR_CONE_GROUP", "GRAB_SPREADER_TWIN")

# 컨테이너를 집은 스프레더(13클래스): 이름 → 짐 크기(vision_map 착지 키). 트윈(20ft 둘)은 40ft 자리. 상자는 스프레더 상자 그대로.
TOPDOWN_GRAB = {"GRAB_SPREADER_20FT": "20", "GRAB_SPREADER_40FT": "40", "GRAB_SPREADER_TWIN": "40"}

# 바닥 콘 무더기는 사람 오검출을 막는 네거티브 클래스(12/10 사용자): 점수 기준에 안 넣어 추론에서 버립니다.
TOPDOWN_NEGATIVE = ("FLOOR_CONE_GROUP",)

# 올린 topdown이 13·14클래스이고 짐 집은 스프레더 점수 기준이 있으면 True(check_topdown_class_count가 정함): 영상 크레인 상태가
# 첫 사이클부터 빈 SPREADER를 빈 스프레더로 봅니다. 9클래스면 False(짐 집은 스프레더를 한 번 보기 전까지 짐 상태 모름).
TOPDOWN_HAS_GRAB = False

# hanjin_cctv_v2.dxnn(한진 CCTV 사람 모델, 옆·비스듬한 시점, 8클래스) 모델 키. 해측 추락 방지 사람 검출의 기본입니다
# (event_config.seaside_person.person_model). 해측만 켠 카메라는 topdown 자리(엔진 결과·추적기 trk_topdown)에 이 모델을
# 돌리고, 사람 2종(person·signalman)을 topdown PERSON 번호로 바꿔 넣습니다(hanjin_persons_as_topdown). lowerbody는 쓰지 않습니다(11/26 결정).
HANJIN_MODEL = "HANJIN_V2"

HANJIN_CLASS_NAMES = ("helmet", "head", "person", "normalvehicle", "lowerbody", "signalman", "trunklinetruck", "xband")

HANJIN_PERSON_IDS = tuple(HANJIN_CLASS_NAMES.index(name) for name in ("person", "signalman"))

HANJIN_VEHICLE_IDS = tuple(HANJIN_CLASS_NAMES.index(name) for name in ("normalvehicle", "trunklinetruck"))

# 해측 전용 사람 모델(12/17, 2클래스 사람·볼라드) 모델 키. event_config.seaside_person.person_model을 "SEASIDE"로 적은 단말에서만
# 해측에 씁니다(파일이 없으면 HANJIN_V2, seaside_person_model). 안전모·조끼는 늘 HANJIN_V2입니다.
SEASIDE_MODEL = "SEASIDE"

# bollard는 볼라드를 사람과 가르려고 배운 클래스라 판정·화면에 쓰지 않습니다(사람 번호만 topdown PERSON으로 바꿈).
SEASIDE_CLASS_NAMES = ("person", "bollard")

SEASIDE_PERSON_IDS = (SEASIDE_CLASS_NAMES.index("person"),)

# helmet_260622.dxnn(안전모 전용, PPU, 2클래스) 모델 키. 안전모 미착용 이벤트가 사람 머리의 착용 여부를 봅니다.
HELMET_MODEL = "HELMET"

HELMET_CLASS_NAMES = ("helmet", "no_helmet")

# 안전조끼 모델(vest.dxnn) 키와 클래스. 173 dataset_align/specialized_dataset/01_PPE(정리본, ACTIVE) 순서로 학습
# (작업 폴더 dataset_platform/dhkim/261129_vest_dhkim). 조끼 미착용은 vest만 씁니다.
VEST_MODEL = "VEST"

VEST_CLASS_NAMES = ("helmet", "head", "person", "vest", "lowerbody")

# 사람 크롭 PPE 모델(ppe3_crop_v8s_320.dxnn, 12/07): 사람 상자(좌우 15%·위 10%·아래 5% 여유)를 원본에서 잘라 320으로 한 번 돌려
# 안전모·맨머리·조끼를 같이 찾습니다. system_config.json models.PPE_CROP에 파일을 적으면 HELMET·VEST 모델 대신 씁니다(없으면 옛 두 모델).
PPE_CROP_MODEL = "PPE_CROP"

PPE_CROP_CLASS_NAMES = ("helmet", "head", "vest")

# YT·해측 이벤트 tid = 이 값 + topdown 추적 번호(콘 900,000+와 겹치지 않게).
TOPDOWN_TID_BASE = 3_000_000

# 개인정보 블러용으로 topdown 클래스 번호를 메인 모델 번호로 바꿉니다(사람=얼굴 블러, 차량·YT=번호판 블러).
TOPDOWN_PRIVACY_CLASS = {TOPDOWN_CLASS_NAMES.index(name): main_id for name, main_id in (
    ("YT_HEADER", ID_G_TRUCK), ("YT_CHASSIS_EMPTY", ID_G_TRUCK), ("YT_CHASSIS_HALF", ID_G_TRUCK),
    ("PERSON", ID_G_PERSON), ("VEHICLE", ID_G_CAR))}


# side.dxnn(콘 카메라 화면) 클래스. 콘 NG 컨테이너(0·1), NG 사진 사람(3)을 씁니다. 12/14 7클래스 모델(side_full7)은
# 5 shelter·6 chassis를 더했고 4 YT_HEADER는 운전석 부분만입니다(트레일러는 chassis). 5클래스 모델도 그대로 돕니다.
SIDE_CLASS_NAMES = ("container", "tank", "spreader", "person", "YT_HEADER", "shelter", "chassis")

# container_ocr_detector.dxnn(컨테이너 번호 OCR의 글자 영역) 클래스. 0 BIC 컨테이너 번호, 1 TYPE 크기·형식 코드
CONTAINER_OCR_DET_CLASS_NAMES = ("BIC", "TYPE")

# 모델의 클래스 이름(model_confidences에 이름으로 적음). 이름이 빈 칸은 아직 없는 클래스입니다(번호로는 적을 수 있음).
MODEL_CLASS_NAMES = {TOPDOWN_MODEL: TOPDOWN_CLASS_NAMES,
                     HANJIN_MODEL: HANJIN_CLASS_NAMES, SEASIDE_MODEL: SEASIDE_CLASS_NAMES, HELMET_MODEL: HELMET_CLASS_NAMES, VEST_MODEL: VEST_CLASS_NAMES,
                     PPE_CROP_MODEL: PPE_CROP_CLASS_NAMES,
                     "FACE": ("face",),
                     "PLATE": ("plate",), "SIDE": SIDE_CLASS_NAMES, "CONE": ("cone",),
                     "CONTAINER_OCR_DET": CONTAINER_OCR_DET_CLASS_NAMES}

# 관제 receiver(새 API) 이벤트 번호 → 이름(PCTC). 12(Backreach)·13(과속)은 HJIT 번호라 이 저장소에서 뺐습니다.
RECEIVER_EVENT_NAMES = {10: "QC_APRON_HDS", 11: "YT_HEAD_CRUSH",
                        14: "SEASIDE_DETECT", 15: "CONTAINER_CONE_DETECT", 16: "PPE_DETECT", 17: "EARLY_DEPART"}

# PCTC 관제 receiver 기본 주소(마법사에서 고칠 수 있음). 주소 뒤에 /img·/video·/roi/img·/health를 붙입니다(문서: <루트>/docs).
# HJIT(인천) 관제는 별도 저장소의 코드가 맡습니다(12/03 분리).
RECEIVER_DEFAULT_URL = "http://210.182.112.138/pctc/receiver/api/v1/cctv"

# 이벤트 영상(앞뒤 30초)은 헬스체크 응답의 activeStreaming이 true일 때만 관제로 보냅니다. 값을 받기 전과 false면 사진만 보내고
# 영상은 단말에 그대로 남깁니다(11/25 사용자 결정 "PCTC는 사진만", 11/26 activeStreaming).
# 헬스체크 응답의 관제 설정(HealthCheckDaemon._apply_active_settings가 채움). 켠 뒤 처음 받기 전과 헬스체크가 실패하는 동안은
# 마지막 값을 씁니다(처음에는 activeSettings 없음 = 모두 보냄, activeStreaming 없음 = 영상 안 보냄).
RECEIVER_ACTIVE_SETTINGS = {}      # {관제 이벤트 이름(RECEIVER_EVENT_NAMES 값): bool} false면 그 이벤트는 현장 알람만 끔(receiver_alarm_off)

# {관제 이벤트 이름: 현장 방송 횟수}(헬스체크 응답 activeSettings soundNum, 0 = 방송 안 함(12/11 사용자), 99 = 무한, 12/10 사용자). 받기 전이면 SITE_SOUND_REPEAT
RECEIVER_SOUND_NUM = {}
# {관제 이벤트 이름: 현장 방송 크기 %}(헬스체크 응답 activeSettings volume, 1~100, 12/23). 받기 전이면 단말 site_sound_volume(site_sound_volume)
RECEIVER_SOUND_VOLUME = {}
# 관제 activeStreaming(bool, 받기 전 None): 이벤트 영상을 관제로 보내는지. 헬스체크가 ["on"]만 바꾸고 다시 묶지 않아,
# 나중에 모듈로 나눠도 전송 대기열·녹화기가 같은 dict를 봅니다(전역 global 대신).
RECEIVER_ACTIVE_STREAMING = {"on": None}


def deep_merge_dict(base, override):
    """딕셔너리를 깊은 병합(Deep Merge)하는 유틸리티 함수"""
    result = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = deep_merge_dict(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


# 설정 정리(12/13): 아래 목록 두 개는 단말 8대 설정 조사 표에서 스크립트로 뽑은 것입니다(손으로 고칠 때는 경로를 그대로 적기).
# 버리는 옛 키: 코드가 읽지 않는 키(이벤트 enabled, receiver.site, HJIT 과속·레이더·Backreach, 원본 해상도 캡처, MAIN_V2 등).
# 단말 파일에 남아 있으면 읽을 때 빼서, 다시 쓸 때 파일에서 사라집니다. 여기 없는 모르는 키(손으로 적은 실험 키)는 그대로 남깁니다.
# model_confidences.HANJIN_V2.lowerbody는 넣지 않았습니다(지우면 한진 모델 클래스별 점수 기준이 달라짐).
OBSOLETE_CONFIG_KEYS = (
    "event_config.cone_ng.enabled", "event_config.yt_head_crush.enabled", "event_config.yt_zone_person.enabled",
    "event_config.seaside_person.enabled", "event_config.no_helmet.enabled", "event_config.no_vest.enabled",
    "event_config.early_depart.enabled", "receiver.site", "event_config.no_helmet.min_person_score",
    "event_config.no_vest.min_person_score", "event_config.speeding.enabled", "event_config.speeding.cooldown_sec",
    "event_config.speeding.api_event_type", "event_config.speeding.blur_face", "event_config.speeding.blur_plate",
    "event_config.speeding.speed_limit_kmh", "event_config.speeding.margin_kmh",
    "event_config.speeding.track_timeout_sec", "event_config.speeding.redetect_guard_sec",
    "event_config.speeding.redetect_guard_m", "event_config.speeding.same_box_guard_sec",
    "event_config.speeding.measure_m", "event_config.speeding.lane_min_samples",
    "event_config.speeding.track_keep_sec", "event_config.speeding.api_wait_sec",
    "event_config.speeding.same_plate_guard_sec", "event_config.speeding.zone.min_range_m",
    "event_config.speeding.zone.max_range_m", "event_config.speeding.zone.max_abs_lateral_m",
    "event_config.speeding.margin_ratio", "event_config.speeding.min_span_sec", "event_config.speeding.min_samples",
    "event_config.speeding.min_quality", "event_config.speeding.same_vehicle_guard_sec",
    "event_config.speeding.same_vehicle_guard_m", "event_config.speeding.same_vehicle_trail_m",
    "event_config.speeding.same_vehicle_trail_lat_m", "event_config.speeding.same_vehicle_trail_kmh",
    "event_config.backreach.enabled", "event_config.backreach.cooldown_sec", "event_config.backreach.api_event_type",
    "event_config.backreach.blur_face", "event_config.backreach.blur_plate", "event_config.backreach.idle_infer_fps",
    "event_config.backreach.spreader_on_sec", "event_config.backreach.spreader_miss_frames", "models.MAIN_V2",
    "model_confidences.MAIN_V2.person", "model_confidences.MAIN_V2.lowerbody",
    "model_confidences.MAIN_V2.normalvehicle", "model_confidences.MAIN_V2.trunklinetruck",
    "model_output_formats.MAIN_V2", "model_engine_pool_sizes.MAIN_V2", "video_decode.max_pts_lag_sec",
    "fullres_capture.enabled", "fullres_capture.ring_dir", "fullres_capture.ring_sec",
    "fullres_capture.replay_pre_sec", "fullres_capture.replay_post_sec", "fullres_capture.pre_sec",
    "fullres_capture.post_sec", "fullres_capture.every_n", "fullres_capture.events", "fullres_capture.jpeg_quality",
    "fullres_capture.hwaccel", "plr.enabled", "plr.ocr_cpu_model", "plr.pose_model", "plr.ocr_dict",
    "plr.ocr_cpu_threads", "plr.det_conf", "plr.max_dt_sec", "plr.vehicle_margin", "plr.plate_padding",
    "plr.compare_csv", "radar_camera.latency_offset_sec", "radar_camera.homography", "radar_camera.image_size",
    "radar_camera.assoc_gate_px", "radar_camera.display_speed", "radar_camera.calibration_collect",
    "radar_camera.calibration_dir", "radars.344113.radar_camera.latency_offset_sec",
    "radars.344113.radar_camera.homography", "radars.344113.radar_camera.image_size",
    "radars.344113.radar_camera.calibration_collect", "radars.344114.radar_camera.latency_offset_sec",
    "radars.344114.radar_camera.homography", "radars.344114.radar_camera.image_size",
    "radars.344114.radar_camera.calibration_collect",
)

# 내부 값: 기본값 표(default_config)와 읽는 코드는 그대로 두고, 값이 기본값과 같으면 system_config.json에 쓰지 않습니다.
# 단말 파일에 다른 값이 적혀 있으면 그대로 읽고 그대로 남깁니다. 앱 밖 프로그램이 파일에서 읽는 키(logging.dir·retention_days,
# OUTPUT_RETENTION_DAYS·OUTPUT_CLEANUP_INTERVAL_SEC, event_api.verify_tls, early_depart.api_event_type)는 넣지 않았습니다.
INTERNAL_CONFIG_KEYS = (
    "health_check.interval_sec", "health_check.verify_tls", "video_api.verify_tls", "send_queue.enabled",
    "roi_snapshot.verify_tls", "system_performance.target_fps", "system_performance.opencv_threads",
    "logging.event_audit_enabled", "logging.disk_free_warn_gb", "event_config.cone_ng.api_event_type",
    "event_config.cone_ng.logic", "event_config.cone_ng.source_max_width", "event_config.cone_ng.source_max_fps",
    "event_config.yt_head_crush.api_event_type", "event_config.yt_zone_person.api_event_type",
    "event_config.seaside_person.api_event_type", "event_config.seaside_person.person_model",
    "event_config.no_helmet.api_event_type", "event_config.early_depart.logic",
    "event_config.early_depart.source_max_width", "event_config.early_depart.source_max_fps",
    "model_output_formats.FACE", "model_output_formats.PLATE", "model_output_formats.TOPDOWN",
    "model_output_formats.HANJIN_V2", "model_output_formats.SEASIDE", "model_output_formats.PPE_CROP", "model_output_formats.SIDE",
    "model_output_formats.CONE", "model_output_formats.CONTAINER_OCR_DET", "model_engine_pool_sizes.FACE",
    "model_engine_pool_sizes.PLATE", "model_engine_pool_sizes.TOPDOWN", "model_engine_pool_sizes.HANJIN_V2",
    "model_engine_pool_sizes.SEASIDE",
    "model_engine_pool_sizes.PPE_CROP", "model_engine_pool_sizes.SIDE", "model_engine_pool_sizes.CONE",
    "model_engine_pool_sizes.CONTAINER_OCR_DET", "model_use_ort.TOPDOWN", "video_decode.backend",
    "video_decode.fps_limit", "video_decode.gstreamer_latency_ms", "video_decode.gstreamer_protocols",
    "video_decode.stats_log_interval_sec", "container_ocr.enabled", "container_ocr.ocr_npu_model",
    "container_ocr.ocr_dict", "container_ocr.result_csv", "BATCH_SIZE", "video_record.codec", "video_record.preset",
    "INTERACTIVE_INPUT_GUARD_SEC", "VISUAL_ALARM_DURATION",
)


def config_get(config, path):
    """점 경로("a.b.c")의 값입니다. 없으면 None."""
    for name in path.split("."):
        config = config.get(name) if isinstance(config, dict) else None
    return config


def config_pop(config, path):
    """점 경로의 키를 빼고, 그 때문에 빈 표가 된 윗 표도 뺍니다(원래 비어 있던 표는 그대로). 그 키를 뺐으면 True."""
    head, _, rest = path.partition(".")
    if not isinstance(config, dict) or head not in config:
        return False
    if rest and not (config_pop(config[head], rest) and config[head] == {}):
        return False
    del config[head]
    return True


def load_system_config():
    default_config = {
        # 새 관제 receiver API. receiver.enabled를 켜고 crane_id, cctv_ids를 넣어야 전송합니다.
        "crane_id": "",
        "cctv_server_id": "1",
        # image_max_width: 관제로 보내는 이벤트 사진 가로 상한(px). 넘으면 비율대로 줄이고 상자 좌표·크기도 맞춰 보냅니다(YT 1280 → 640,
        #   12/10 사용자 "YT 카메라도 640*360으로"). 단말에 남기는 원본 증거 사진은 그대로. 0이면 줄이지 않음
        "receiver": {"enabled": False, "cctv_ids": [], "base_url": RECEIVER_DEFAULT_URL, "image_max_width": 640},
        "health_check": {"interval_sec": 60, "verify_tls": True},
        # timeout_sec(사진·영상·ROI 사진 전송): 모두 60초(12/08 사용자). 업로드가 느린 현장(4호기 11/27, 1080p 한 장 12~15초)에서
        #   ROI 사진 20초가 잘리는 일이 있었습니다(1-2 12/08).
        "event_api": {"verify_tls": True, "timeout_sec": 60},
        "video_api": {"verify_tls": True, "timeout_sec": 60},
        # 관제 전송 대기열(send_queue_*, 12/08). enabled: 끄면 예전처럼 한 번만 보냄. drain_batch: 헬스체크 성공 한 번에 다시 보낼 최대 건수.
        # retry_read_timeout: 응답을 기다리다 시간이 넘은 건도 다시 보냄. 관제가 이미 저장했을 수 있어 두 번 들어갈 수 있음
        #   (관제에 중복 거르기 없음, 12/03 7일간 2호기 17건·4호기 2건). 끄면 그런 건은 held로 남기고 다시 안 보냄.
        # max_attempts: 한 줄을 이만큼 보내도(헬스체크가 성공하는 동안) 안 되면 held로 두고 그만 보냄. 1호기 탑은 올리는 속도가
        #   초당 6~10KB라 500KB 넘는 사진은 60초 안에 못 보내(12/08), 끝없이 다시 보내며 관제에 겹쳐 쌓이지 않게.
        "send_queue": {"enabled": True, "drain_batch": 10, "retry_read_timeout": True, "max_attempts": 10},
        "roi_snapshot": {"interval_sec": 3600, "verify_tls": True, "timeout_sec": 60},
        # PCTC 인터페이스 서버의 크레인 PLC·CPS 최신 값(문서: http://<단말>:24000/docs). PCTC 단말마다 이 서버가 docker로
        # 같이 떠 있어(포트 24000) 자기 자신에게 묻습니다.
        # use_for_events: 받은 값을 판정에 씁니다(YT 헤드압착·위험구역 사람
        #   진입의 대상 YT = 트롤리 위치, 갠트리 이동 중(gantry_cmd)에는 콘 판정을 쉬고 처음부터). CPS 차선은 로그에만 남깁니다.
        #   기본 켬(12/03, 2호기 시험 설정). PLC 보정 전인 단말은 단말 설정에 false를 적습니다(꺼지면 로그만, 판정은 영상만).
        # stale_sec: plc_update_at(차선은 lane_updated_at)이 이 시간(초) 넘게 안 바뀌면 끊긴 것으로 보고 영상만으로 판정합니다.
        #   PLC가 값이 그대로여도 주기적으로 보낸다고 보고 정한 값입니다(보내는 주기 확인 필요).
        "plc_cps": {"url": "http://localhost:24000/api/v1/edge/cpsPlc", "interval_sec": 1.0, "timeout_sec": 3.0,
                    "use_for_events": True, "stale_sec": 5.0,
                    # 공중 잠김(12/08): 마지막 착지 신호(spreader_landPin)에서 이 초 넘게 지나 잠기면 짐 없는 잠김으로 보고, 풀릴 때까지
                    # 판정에는 안 잠긴 것으로 줍니다(낙하 자리 운반 창·HDS 잠김 구역·잠김 동안 감시 유지·작업중 출발). 0이면 끔.
                    # 2호기 12/07~08 잠김 263회 중 정상 257회는 착지 신호와 같은 초(최대 1초)에 잠겼고, 공중 6회는 10~55초 전이거나
                    # 10분 안에 없었음(12/07 12:58 잠근 채 들어 올려 42초 운반, 15:44 잠근 채 17분 움직임).
                    "air_lock_land_sec": 3.0},
        # 크레인 상태(CraneState, 12/03 그림자 단계): PLC 값만으로 크레인 상태 하나를 정해 [CRANE] 로그와 이벤트 기록에 남깁니다.
        # 판정에는 아직 안 씁니다. lanes: 차선 이름·트롤리 범위(2호기 11/28~12/03 PLC 기록에서 잠김·풀림이 몰린 곳,
        # A 3150~3250·B 3950~4050). ship_t 이상은 배 쪽. low_h: hoist_pos가 이 값 이상(이보다 낮음)이면 "낮음"(사용자 12/03).
        "crane_state": {"lanes": [["A", 3100, 3300], ["B", 3900, 4100]], "ship_t": 4500, "low_h": 2000,
                        "descend_min": 30, "descend_win_sec": 2.0, "descend_hold_sec": 3.0, "gantry_hold_sec": 5.0},
        # PCTC 캐빈실 경고음: 이벤트가 나면 지팬스 CPS 단말(TCP 서버 host:port)에 재생할 음성 파일 이름을 보냅니다.
        # host가 비어 있으면(기본) 보내지 않습니다. cps_name·cps_ip는 그 크레인 CPS의 이름·IP(예 "RMQC#102", 비우면 host).
        # sounds: 이벤트 → CPS 단말에 있는 음성 파일 이름(지팬스에 보낸 4가지). 값을 ""로 두면 그 이벤트는 안 보냅니다.
        # 캐빈실은 YT 이벤트(HDS·헤드압착)만(12/11 사용자). 콘 NG 03_cone_departure.wav·해측 04_seaside_fall.wav는 빈 값.
        # result_wait_sec: 결과 응답(성공)을 기다리는 시간, 지나면 연결을 끊습니다(현장 요구 2초, 11/30. 12/03 다시 확인).
        "cps_alarm": {"host": "", "port": 4010, "cps_name": "", "cps_ip": "", "connect_timeout_sec": 3.0,
                      "result_wait_sec": 2.0,
                      "sounds": {"yt_zone_person": "01_hds_person_zone.wav", "yt_head_crush": "02_yt_head_crush.wav",
                                 "cone_ng": "", "seaside_person": "",
                                 "early_depart": ""}},
        # 현장 스피커 방송 시간대 [시작, 끝](단말 시각 KST). 시작 시각부터 끝 시각 직전까지만 방송하고, 시작이 끝보다 늦으면
        # 자정을 넘깁니다. 시간대 밖에 난 이벤트는 방송만 안 합니다(판정·저장·관제 전송은 그대로). 비우면([]) 항상 방송합니다.
        # 카메라의 speaker_enable이 꺼져 있으면 시간대와 상관없이 방송하지 않습니다(12/04, cron speaker_hours.py를 대신함).
        "site_sound_hours": ["06:00", "18:00"],
        # 현장 스피커로 보내는 음성 크기(원래 음성 파일의 %, 1~100). 스피커(SPA-H200) 설정 페이지에 볼륨 항목이 없어
        # 앱이 보내는 소리를 줄입니다(12/10 사용자). 100이면 원래 크기, 20이면 약 -14dB.
        "site_sound_volume": 100,
        "system_performance": {
            "target_fps": 10.0,
            "dynamic_cpu_adjust_enabled": False,
            # OpenCV 내부 스레드 수(cv2.setNumThreads). 기본(코어 수)이면 카메라 스레드마다 연산 하나를 8개로 쪼개
            # 기다리는 동안 CPU를 써서, 실제 시간의 4~7배를 CPU로 씁니다.
            "opencv_threads": 1
        },
        "logging": {
            "dir": "./CCTV_EVENT_ALERT/logs",
            "retention_days": 14,
            "event_audit_enabled": True,
            "disk_free_warn_gb": 5.0
        },
        "event_config": {
            # 콘 미제거 출차: 양하 후 착지한 컨테이너에 콘이 달린 채 YT가 출발하면 NG.
            # 원본 1920폭 프레임으로 받습니다(ConeNgDetector.stream_spec, 공통 수신기 FrameReader). 판정은 세션당 1회라 cooldown 0.
            "cone_ng": {
                "cooldown_sec": 0, "api_event_type": 15, "blur_face": True, "blur_plate": False,
                # 같은 크레인 차선을 보는 카메라 IP 묶음 {"그룹 이름": ["ip", ...]}. 묶이지 않은 카메라는 혼자 판정합니다.
                "groups": {},
                # 판정 기준값(CONE_NG_DEFAULTS) 중 바꿀 것만. 모델(side·cone)과 점수 기준은 models·model_confidences의 SIDE·CONE
                "logic": {},
                # 콘을 찾을 컨테이너 수: 판정 대상이 될 수 있는 것(점수·크기 조건 통과) 중 면적 큰 순.
                # 판정은 주 컨테이너 하나만 따라가므로 1. 카메라당 NPU 호출 = 1 + 2 x 이 값
                "max_containers": 1,
                # 컨테이너가 없는(IDLE) 동안 관측 횟수 상한(Hz). 0이면 제한 없음. 모서리 콘 크롭은 착지·출발 단계에서만 돌립니다.
                "idle_observe_hz": 3.0,
                # 콘 카메라의 디코더 출력(원본 프레임) 가로 상한(topdown 1280, 그 밖 720). 720폭에서는 콘이 작아 잡히지 않습니다.
                "source_max_width": 1920,
                # 콘 카메라가 초당 받는 장수 상한(0 = 제한 없음). 1080p 30fps를 모두 내려받으면 실시간을 못 따라갑니다.
                "source_max_fps": 10.0,
                # 컨테이너 번호 인식: 착지해 있는 동안 컨테이너가 가장 크게 보인 원본 프레임을 카메라마다 N장 모아 읽습니다.
                # "LANDED": 착지(정차) 뒤 ocr_landed_delay_sec가 지나면 NG를 기다리지 않고 세션마다 한 번 읽습니다.
                # "NG": NG 이벤트 때 읽습니다(LANDED로 이미 읽었으면 그 결과를 씁니다).
                "ocr_on": ["NG"],
                "ocr_landed_delay_sec": 5.0,
                "ocr_frames_per_camera": 5,
                "ocr_min_gap_sec": 1.0,
                "ocr_container_margin": 0.05,
                # 묶음(groups) 4분할 영상: YT가 출발하면 그 순간 앞 REC_PRE_SEC·뒤 REC_POST_SEC를 묶인 카메라마다 녹화해
                # 2x2 한 영상으로 합칩니다(관제로 보내지 않고 단말에만 저장). 카메라가 1대인 그룹은 만들지 않습니다.
                "group_video": True,
                # 카메라 ROI(관제 roiSettings, cameras.json roi_poly_norm)로 차선 밖 컨테이너를 뺄지. 12/15 사용자 "언더 이벤트들은
                # roi 이용을 하지않는다"로 기본 끔(화면 전체, max_containers·min_w_frac만). 배경 컨테이너가 들어오면 단말 설정에서 켬
                "use_camera_roi": False
            },
            # YT 헤드압착(관제 11)과 양하 중 위험구역 사람 진입(관제 10 QC_APRON_HDS). topdown 모델을 씁니다.
            # 판단 기준값(정지 5초, 이탈 5초 등)은 YT_DEFAULT_CONFIG이고, 바꿀 값만 yt_head_crush에 적습니다(두 이벤트가 같이 씀).
            # 사람 진입만 쓰는 값(person_hold_sec, 끊김 허용 프레임 person_miss_frames, 위험구역 가로 비율
            # danger_zone_width_ratio)은 yt_zone_person에 적습니다.
            # 헤드압착은 목숨과 연결되어 쿨다운이 5초이고(12/10 사용자 결정 50 → 5), 위험이 이어지면 같은 컨테이너에도 다시 알람합니다
            # (YTHeadCrushDetector.alarm_once_per_object).
            YT_HEAD_CRUSH_EVENT: {"cooldown_sec": 5, "api_event_type": 11,
                                  "blur_face": True, "blur_plate": True},
            # 사람 진입은 사람(추적 번호)마다 쿨다운 60초(12/16 사용자 결정 30 → 60, 12/10에 600 → 30).
            YT_ZONE_PERSON_EVENT: {"cooldown_sec": 60, "api_event_type": 10,
                                   "blur_face": True, "blur_plate": True},
            # 해측 추락 방지(관제 14 SEASIDE_DETECT). 판정 기준값은 SEASIDE_DEFAULT_CONFIG이고 바꿀 값만 여기에 적습니다.
            # groups: 같은 크레인 카메라 묶음 {"묶음 이름": ["ip", ...]}(마법사가 정함). 카메라별 끝선·위험 구역·색과
            # 제외 구역은 cameras.json 카메라의 event_config.seaside_person에 마법사가 적습니다.
            # person_model: 사람 검출 모델 "HANJIN_V2"(hanjin_cctv_v2, 옆·비스듬한 시점) 또는 "TOPDOWN"(topdown PERSON),
            # "SEASIDE"(해측 전용 2클래스, 12/17. 파일이 없으면 HANJIN_V2).
            # 쿨다운 60초(12/17 사용자 확인, 12/07의 600초에서 바꿈. 묶음 쿨다운 group_cooldown_sec도 60초).
            SEASIDE_PERSON_EVENT: {"cooldown_sec": 60, "api_event_type": 14,
                                   "blur_face": True, "blur_plate": False, "groups": {}, "person_model": "HANJIN_V2"},
            # 안전모 미착용(hai에서 옮김). 관제 이벤트 번호 16 PPE_DETECT(11/30 관제 준비됨, 안전모만 보냄. 그 전에는 None = 단말에만 저장).
            # 사람 머리 쪽(위 40%)에 미착용 머리가 겹친 상태가 min_streak_sec 넘게 이어진 구간을 window_sec 안에서
            # 합쳐 trigger_total_sec가 되면 냅니다(사이가 max_gap_sec 안이면 같은 구간). 머리 위쪽 끝이 화면 위 ignore_top_ratio 안인 사람은 보지 않습니다.
            # 차량(한진 normalvehicle·trunklinetruck) 상자 안에 머리가 있고 발이 상자 위에서 in_vehicle_foot_ratio 안이면
            # 운전석 안 사람으로 보고 그 사람(추적 번호)을 더 보지 않습니다(11/29 220 YT 운전자 오탐).
            # 색 판정(12/01, 12/03부터 기본 켬 0.075): helmet_color_min_height_ratio가 0보다 크면, 상자 높이가 화면 높이의 그 비율 이상인 사람은
            # 안전모 모델이 머리를 못 찾았을 때(안전모도 맨머리도 없음) 사람 상자 맨 위(위 12%, 가운데 40%)의 안전모 색
            # (helmet_color_hsv [H 최소, H 최대, S 최소, S 최대, V 최소]: 흰·노랑·주황·파랑) 화소 비율을 봅니다.
            # helmet_color_min_ratio 이상이면 쓴 것, 아니면 미착용으로 셉니다(맨머리를 본 것이 아니라 안전모를 못 본 것).
            # color_on_source: 색을 추론 프레임(640) 대신 수신 원본(1920)에서 봅니다(사람이 작은 화면용, 조끼도 같은 키).
            # shortcut: 색 범위·비율은 맨머리 표본 없이 정한 처음 값, 첫 운영 로그의 helmet_color_ratio 분포로 다시 정함
            # 12/03 기본값을 2호기 시험 설정으로(판정 시간 1초/2초, 색 판정 높이 0.075, 원본에서 색 보기).
            NO_HELMET_EVENT: {"cooldown_sec": 30, "api_event_type": 16, "blur_face": True,
                              "blur_plate": True, "min_streak_sec": 1.0, "trigger_total_sec": 2.0, "max_gap_sec": 1.5,
                              "window_sec": 30.0, "ignore_top_ratio": 0.2, "in_vehicle_foot_ratio": 0.55,
                              "helmet_color_min_height_ratio": 0.075, "helmet_color_min_ratio": 0.25,
                              "helmet_color_hsv": [[0, 180, 0, 60, 170], [20, 35, 90, 255, 120],
                                                   [0, 20, 140, 255, 120], [95, 130, 90, 255, 70]],
                              "color_on_source": True, "min_box_hw_ratio": 1.4, "groups": {}, "group_cooldown_sec": 30.0,
                              # 12/14 side 7클래스: 사람 상자의 0.8 이상이 대피소 안이면 그 프레임 판정 안 함(ppe_side_skip, 0이면 끔)
                              # 12/15 최근 shelter_hold_sec(갠트리 이동 때 비움)·chassis_hold_sec 안에 본 상자도 씀(0이면 지금 관측만)
                              "shelter_min_ioa": 0.8, "shelter_hold_sec": 60.0, "chassis_hold_sec": 10.0,
                              # 12/15 사람 상자 높이가 화면 높이의 0.152(640x360에서 55px, 처음 45px에서 올림)보다 작으면 판정 안 함(0이면 끔)
                              "min_person_h_ratio": 0.152},
            # 안전조끼 미착용(11/29): 안전모와 같은 시간 규칙. 사람 몸(위 10~80%) 안에 조끼 상자가 조끼 면적의 vest_min_ioa 넘게
            # 들어가면 입은 것. 조끼 모델은 vest_infer_interval_sec마다만 돌림(NPU 아낌). 관제 번호 없음 = 단말에만 저장
            # (관제 PPE_DETECT 16은 안전모와 같이 쓰도록 준비됐지만 조끼는 보내지 않음, 11/30 사용자 결정).
            # 색 판정(11/30): 사람 상자 높이가 화면 높이의 vest_color_min_height_ratio 이상(몸이 보임)이면 몸통(위 20~60%,
            # 가운데 60%)에서 형광 조끼 색(vest_color_hsv [H 최소, H 최대, S 최소, V 최소], OpenCV HSV)인 화소 비율을 보고,
            # vest_color_min_ratio 이상이면 입은 것으로 봅니다(조끼 모델 상자와 둘 중 하나만 맞아도 입음). 비율 0이면 색 판정 끔.
            # 기본값은 11/29~30 2호기 220·222 no_vest 140건(640x360)의 몸통 색 분포로 정한 처음 값입니다.
            # 12/07 주황을 [2, 16, 110, 60] → [2, 22, 80, 60]으로 넓힘(사용자 요청): 관제 사진 판독(11/30~12/04)에서 조끼 입은
            # 136명 중 몸통 색으로 입었다고 본 사람 40 → 49, 진짜 안 입은 22명은 넓혀도 0(H 0부터·V 50까지 넓히면 1~2명이 입음으로 바뀜).
            # 12/03 기본값을 2호기 시험 설정으로(판정 시간 1초/2초, 몸통 색 판정 높이 0.055, 원본에서 색 보기). 착용 기억 60초는 그대로.
            NO_VEST_EVENT: {"cooldown_sec": 30, "api_event_type": None, "blur_face": True,
                            "blur_plate": True, "min_streak_sec": 1.0, "trigger_total_sec": 2.0, "max_gap_sec": 1.5,
                            "window_sec": 30.0, "ignore_top_ratio": 0.2, "in_vehicle_foot_ratio": 0.55,
                            "vest_min_ioa": 0.5, "vest_infer_interval_sec": 0.5,
                            "vest_color_min_height_ratio": 0.055, "vest_color_min_ratio": 0.15,
                            "vest_color_hsv": [[25, 60, 100, 80], [2, 22, 80, 60]], "color_on_source": True,
                            # 12/21 사용자 결정: 조끼만 1.4 → 1.8, 허리 숙인·대피소 안 사람(PAC-167·105). 12/19~21 언더 조끼 알람 244건
                            # 기록 재생(알람 뒤 30초까지): 1.4로 다시 나는 241건 중 8건 안 냄·10건 늦게 냄(재현 185건만 보면 6·6),
                            # 판독 정탐 10건은 같은 시각. 화면 아래 끝에 닿은 상자(다리 잘린 사람)는 min_box_hw_ratio_bottom(1.4)을 씀
                            "min_box_hw_ratio": 1.8, "min_box_hw_ratio_bottom": 1.4,
                            # 12/07 밤 범위: 4호기 녹화 20·21시 몸통 판독(주황 조끼 30·노랑 조끼 34·검은·회색 우비 23)에서 입은 사람
                            # 26 → 41, 안 입은 사람 0 → 0. 2호기 관제 사진 밤(입음 121·안 입음 11)에서 42 → 105, 안 입음 0 → 1
                            "vest_color_hsv_night": [[25, 60, 50, 60], [0, 18, 80, 40]], "night_hours": [17.5, 7.5],
                            "worn_confirm_sec": 1.0, "worn_memory_sec": 60.0, "groups": {}, "group_cooldown_sec": 30.0,
                            # 12/14 대피소는 안전모와 같고, 사람 상자의 0.5 이상이 샤시와 겹쳐도 그 프레임 판정 안 함(조끼만)
                            "shelter_min_ioa": 0.8, "chassis_min_ioa": 0.5, "shelter_hold_sec": 60.0, "chassis_hold_sec": 10.0,
                            "min_person_h_ratio": 0.152, "occluded_head_ratio": 0.35},
            # PPE 묶음(12/02): groups {"묶음 이름": [카메라 키, ...]}(콘 카메라 + PPE 카메라, 안전모·조끼 같은 묶음을 적음).
            # 묶음 안 한 대가 안전모(또는 조끼) 이벤트를 내면 group_cooldown_sec 동안 묶음의 다른 카메라는 같은 이벤트를 안 냄
            # (같은 사람이 여러 화면에 잡혀 2~3건으로 나가지 않게, 같은 사람인지는 따지지 않음).
            # 12/03부터 안전모·조끼는 쿨다운 하나(cooldown_sec, 기본 30초, 12/08 사용자 결정으로 600 → 30)를 모든 카메라가 같이 씁니다(ppe_shared_claim, 사용자 결정).
            # 그래서 묶음 쿨다운은 사실상 쓰이지 않고 묶음은 나머지 카메라 사진을 남기는 데만 씁니다.
            # 작업중 트럭출발 감지(관제 17 EARLY_DEPART). PLC가 꼭 있어야 하고(plc_cps.use_for_events, 값이 끊기면 판정 안 함),
            # 판정 기준값은 EARLY_DEPART_DEFAULTS이고 바꿀 것만 logic에 적습니다(감시 높이 hoist_min_pos, 트롤리 범위 등).
            # groups: 같은 크레인 차선을 보는 카메라 묶음 {"묶음 이름": [카메라 키, ...]}(마법사가 정함, 콘 NG 묶음과 따로).
            # 묶음 안 한 대라도 출발을 보면 그 잠김 동안 이벤트 한 건. 세션당 한 번이라 cooldown 0.
            # side 모델은 콘 NG와 같은 엔진(ConeObserver)을 쓰고, 한 카메라에 콘 NG도 켜져 있으면 콘 NG 검출을 같이 씁니다.
            EARLY_DEPART_EVENT: {"cooldown_sec": 0, "api_event_type": 17, "blur_face": True,
                                 "blur_plate": False, "groups": {}, "logic": {},
                                 "source_max_width": 1280, "source_max_fps": 10.0,
                                 "use_camera_roi": False}   # 콘 NG와 같음(12/15 카메라 ROI 안 씀)
        },
        # NPU 모델. 키는 model_confidences·model_output_formats·model_engine_pool_sizes와 같습니다.
        # - FACE(face): 사진 얼굴 가리기. PLATE(plate): 사진 번호판 가리기(모든 이벤트, 앱 시작 때 항상 올림)
        # - TOPDOWN(topdown 1280x736, 9클래스): YT 헤드압착·사람 진입
        # - SIDE(side 640x384, 5클래스: 0 container, 1 tank, 2 spreader, 3 person, 4 YT_HEADER): 콘 NG의 컨테이너(0·1),
        #   NG 사진 얼굴 가리기용 사람(3). 5클래스 모두 콘 카메라 화면에 그립니다.
        # - CONE(cone 640x384, 1클래스 콘): 콘 NG 모서리 크롭(1280x736을 반으로 줄여 넣음)
        # - CONTAINER_OCR_DET(container_ocr_detector 1280x736, 2클래스: 0 BIC, 1 TYPE): 컨테이너 번호 OCR의 글자 영역.
        #   콘 NG가 처음 난 뒤에 올립니다(container_ocr).
        # - HANJIN_V2(hanjin_cctv_v2, PPU, 8클래스): 해측 추락 방지·안전모 미착용 사람(person·signalman). 그 카메라에만 올림
        # - SEASIDE(해측 전용 640x640, 2클래스: 0 person, 1 bollard): person_model이 "SEASIDE"인 단말의 해측 카메라에만 올림
        # - HELMET(helmet_260622, PPU, 2클래스: 0 helmet, 1 no_helmet): 안전모 미착용 머리. 안전모 카메라에만 올림
        # side·cone은 raw 출력이어야 합니다(PPU는 장치에서 0.25 미만을 버려 콘 0.01 기준을 못 씀).
        "models": {
            "FACE": "face.dxnn",
            "PLATE": "plate.dxnn",
            "TOPDOWN": "topdown.dxnn",
            "HANJIN_V2": "hanjin_cctv_v2.dxnn",
            "SEASIDE": "seaside.dxnn",
            "HELMET": "helmet_260622.dxnn",
            "VEST": "vest.dxnn",
            "SIDE": "side.dxnn",
            "CONE": "cone.dxnn",
            "CONTAINER_OCR_DET": "container_ocr_detector.dxnn"
        },
        # 모델별·클래스별 점수 기준. 모델마다 {"클래스": 기준}이고, 적지 않은 클래스는 버립니다(모델이 찾아도 쓰지 않음).
        # 클래스는 이름(대소문자 무관, model_class_names) 또는 번호("7")로 적습니다.
        # - topdown: 9클래스 모두 0.25(YT 헤드압착·사람 진입이 같이 씀)
        # - side: 컨테이너·탱크 0.25, NG 사진 얼굴 가리기용 사람 0.5, 스프레더·YT_HEADER 0.25(화면 표시만, 판정에는 안 씀)
        # - cone: 콘 0.01
        # - container_ocr_detector: 컨테이너 번호 영역 BIC·TYPE 0.25
        # - PPU 출력 모델(얼굴)은 장치가 약 0.25 아래를 먼저 버려서 그보다 낮은 값은 효과가 없습니다.
        # 검출한 뒤의 판정 기준은 이벤트 설정에 따로 있습니다(콘 판정 cone_ng.logic container_conf 0.7·cone_conf 0.05).
        "model_confidences": {
            "FACE": {"face": 0.35},
            "PLATE": {"plate": 0.1},
            # PERSON 0.5: 12/10 사용자 결정(오탐). 13클래스 모델로 12/10 탑 4대를 보니 0.25~0.5 사람 상자의 35~40%가 실제 작업자라 놓침이 는다.
            "TOPDOWN": {**{name: 0.25 for name in TOPDOWN_CLASS_NAMES if name not in TOPDOWN_NEGATIVE}, "PERSON": 0.5},
            # 차량은 안전모 판정에서 운전석 안 사람을 빼는 데만 씁니다(11/29 PL64: 220 YT·트럭 점수 0.36~0.61).
            "HANJIN_V2": {"person": 0.5, "signalman": 0.5, "normalvehicle": 0.3, "trunklinetruck": 0.3},
            # 0.7: 12/17 사용자 결정(볼라드 사진 31장 헛검출 0.41이면 5장, 0.7이면 0장). bollard는 적지 않아 버립니다.
            "SEASIDE": {"person": 0.7},
            # 머리 크롭에서 점수 중앙값이 0.83이라 hai 값 0.85면 절반이 빠지고, 0.25면 모자 쓴 사람(0.28)이 들어옵니다(11/28 PL64 시험).
            "HELMET": {"helmet": 0.2, "no_helmet": 0.5},   # helmet 0.2: 12/03 2호기 시험 설정
            # 12/07 4호기 미탐 감시 판독: 맨머리 0.3이면 후드 25명 중 21명을 맨머리로 보고, 우산 3명 중 2명·안전모 보인 8명은 안 봄
            "PPE_CROP": {"helmet": 0.2, "head": 0.3, "vest": 0.2},
            "VEST": {"vest": 0.2},   # 12/03 2호기 시험 설정(전 0.4)
            "SIDE": {"container": 0.25, "tank": 0.25, "spreader": 0.25, "person": 0.5, "YT_HEADER": 0.25,
                     "shelter": 0.4, "chassis": 0.4},
            "CONE": {"cone": 0.01},
            "CONTAINER_OCR_DET": {"BIC": 0.25, "TYPE": 0.25}
        },
        "model_output_formats": {
            "FACE": "ppu",
            "PLATE": "raw",
            "TOPDOWN": "raw",
            "HANJIN_V2": "ppu",
            "SEASIDE": "raw",
            "HELMET": "ppu",
            "VEST": "raw",
            "PPE_CROP": "raw",
            "SIDE": "raw",
            "CONE": "raw",
            "CONTAINER_OCR_DET": "raw"
        },
        # NPU 엔진 수. 엔진 하나는 한 번에 한 장만 처리해(코어 하나), 여러 카메라가 같은 모델을 쓰면 엔진이 많아야 코어
        # 3개를 나눠 씁니다. 엔진마다 NPU 메모리를 따로 씁니다. topdown(YT 카메라 여러 대)·
        # side·cone(콘 카메라 여러 대, 모서리 크롭 두 장)은 2개입니다. 엔진이 많을수록 NPU 메모리가 늘고 온도가 빨리 오릅니다.
        # container_ocr_detector는 NG 때 번호 OCR 스레드 하나만 써서 1개입니다.
        "model_engine_pool_sizes": {
            "FACE": 1,
            "PLATE": 1,
            "TOPDOWN": 2,
            "HANJIN_V2": 2,
            "SEASIDE": 2,
            "HELMET": 1,
            "VEST": 1,
            "PPE_CROP": 1,
            "SIDE": 2,
            "CONE": 2,
            "CONTAINER_OCR_DET": 1
        },
        # topdown(1280x736 NHWC 입력)은 DXRT ORT 후처리를 씁니다.
        "model_use_ort": {"TOPDOWN": True},
        "video_decode": {
            "backend": "gstreamer",
            "hw_acceleration": "auto",
            "hw_device": "/dev/dri/renderD128",
            "fallback_to_cpu": True,
            "fps_limit": 10.0,
            "gstreamer_latency_ms": 50,
            "gstreamer_protocols": "tcp",
            "stats_log_interval_sec": 60.0
        },
        # 컨테이너 번호 OCR(cone_ng NG 때). 번호 영역은 models.CONTAINER_OCR_DET(container_ocr_detector.dxnn, 0 BIC,
        # 1 TYPE, 점수 기준 model_confidences.CONTAINER_OCR_DET)으로 찾고, 글자는 PP-OCR 48x320으로 읽습니다.
        # 모델 구성은 CPU(ONNX, container_ocr.onnx)이고, ONNX 파일이 없는 동안은 NPU용 container_rec_48x320.dxnn으로 읽습니다.
        "container_ocr": {
            "enabled": True,
            "ocr_npu_model": "container_rec_48x320.dxnn",
            "ocr_cpu_model": "container_ocr.onnx",
            "ocr_dict": "container_dict.txt",
            "ocr_cpu_threads": 2,
            "min_votes": 3,
            "result_csv": "container_ocr.csv",
            # 콘 NG 사진은 번호를 읽은 뒤 관제로 보냅니다(detectedObjects에 containerNo 등). 이 시간 안에
            # 번호를 못 읽으면 기다리지 않고 번호 없이 보냅니다(첫 NG는 OCR 모델을 올리느라 몇 초 걸릴 수 있음).
            "api_wait_sec": 3.0
        },
        "BATCH_SIZE": 9,
        "CURRENT_FPS_LOG_INTERVAL_SEC": 60.0,
        # 관제 이벤트 영상: 이벤트 순간 앞·뒤 초(API 담당자 요청 총 1분)
        "REC_PRE_SEC": 30,
        "REC_POST_SEC": 30,
        # 이벤트 영상 H.264 변환(transcode_to_h264). 녹화는 mp4v 임시 파일로 받고, 구간이 끝나면 ffmpeg libx264(스레드 1,
        # 낮은 우선순위)로 바꿉니다. codec이 h264가 아니거나 ffmpeg가 실패하면 mp4v 그대로 보냅니다.
        # ultrafast는 veryfast의 약 절반 CPU, 파일은 약 2배입니다.
        # max_parallel 1: 여러 대가 같이 이벤트를 내도 변환은 한 번에 하나.
        # max_kbps: 비트레이트 상한(0 = 없음). 관제 서버는 21MB 영상을 413(너무 큼)으로 거절합니다(17MB는 통과).
        # 2000이면 60초 영상이 약 15MB를 넘지 않고, 단순한 화면은 상한에 닿지 않아 그대로입니다.
        "video_record": {"codec": "h264", "preset": "ultrafast", "crf": 26, "max_parallel": 1, "max_kbps": 2000},
        # 화면(GUI) 모드를 설정으로 켭니다(--gui와 같음). display ":0"(12/10 사용자: 기본 GUI)이면 서비스(ExecStart, 고치려면
        # sudo)를 그대로 두고 그 화면에 Monitor 창을 띄웁니다. 그 화면에 못 붙으면 화면 없이 돕니다. 비우면 꺼짐(11/29).
        # xauthority가 비면 ~/.Xauthority.
        "gui": {"display": ":0", "xauthority": ""},
        "OUTPUT_RETENTION_DAYS": 14,
        "OUTPUT_CLEANUP_INTERVAL_SEC": 86400,
        # 이벤트 폴더(CCTV_EVENT_ALERT/events) 용량 상한(GB, 12/17). 넘으면 오래된 파일부터 지우고 정리를 1시간마다 합니다. 0이면 끔.
        "event_max_gb": 80,
        # 원본 저장 요청(request_raw_clip, 12/17). 켜면 따로 도는 raw_clip.py가 그 순간 카메라 원본을 ~/raw_clips에 남깁니다.
        "raw_clip": {"enabled": False},
        "INTERACTIVE_INPUT_GUARD_SEC": 0.35,
        "VISUAL_ALARM_DURATION": 5.0
    }

    try:
        loaded_config = {}
        if os.path.exists(CONFIG_COMMON_FILE):
            with open(CONFIG_COMMON_FILE, 'r', encoding='utf-8') as f:
                loaded_config = json.load(f)
        for path in OBSOLETE_CONFIG_KEYS:
            config_pop(loaded_config, path)
        merged_config = deep_merge_dict(default_config, loaded_config)
        # 점수 기준은 모델마다 파일에 적힌 클래스만 씁니다(기본값의 클래스를 다시 채우지 않아, 지운 클래스는 버림).
        for key, table in (loaded_config.get("model_confidences") or {}).items():
            if isinstance(table, dict):
                merged_config["model_confidences"][key] = copy.deepcopy(table)
    except Exception as e:
        print(f"[Warning] 설정 파일 로드 실패. 기본값을 사용합니다: {e}")
        return default_config

    # 기본값을 합친 설정을 파일에 저장합니다(파일이 없으면 새로 만들고, 새 항목도 파일에 보이게).
    # 내부 값(INTERNAL_CONFIG_KEYS)은 기본값과 같으면 빼고 씁니다(10과 10.0처럼 형이 다르면 다른 값). 돌려주는 설정(SYS_CFG)에는 다 있습니다.
    try:
        file_config = copy.deepcopy(merged_config)
        for path in INTERNAL_CONFIG_KEYS:
            if (json.dumps(config_get(merged_config, path), sort_keys=True)
                    == json.dumps(config_get(default_config, path), sort_keys=True)):
                config_pop(file_config, path)
        with open(CONFIG_COMMON_FILE, 'w', encoding='utf-8') as f:
            json.dump(file_config, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"[Warning] 설정 파일 쓰기 실패: {e}")
    return merged_config

SYS_CFG = load_system_config()
cv2.setNumThreads(int(SYS_CFG["system_performance"]["opencv_threads"]))

BATCH_SIZE = SYS_CFG["BATCH_SIZE"]

IMAGE_SAVER_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=1)

# 관제 전송(이벤트 사진·영상, ROI 사진) 전용. 관제가 느려도 사진 저장(IMAGE_SAVER_POOL)을 막지 않고, 줄에는 파일 경로만
# 쌓입니다(사진은 저장한 파일을 읽어 보냄). 일꾼이 1개라 사진 → 영상 순서로 보냅니다.
EVENT_SEND_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="event-send")

# shortcut: 이 1000건은 메모리 줄이라 넘치면 대기열(SQLite)에 적기 전에 버려짐. 관제가 막혀도 보내기가 바로 실패해 줄이 잘 안 차서
#   그대로 둠. 넘쳤다는 경고가 실제로 나오면 넘친 건도 대기열에 적을 것.
EVENT_SEND_MAX_PENDING = 1000

# 관제 전송 대기열(12/08 사용자 "SQLite 적용 구현", 12/03 검토): 이벤트 사진·영상을 보내기 직전에 단말 SQLite에 한 줄 적고, 관제가
# 200·success true를 주면 지웁니다. 끊김·연결 시간 초과·5xx·408·429는 pending으로 남겨 헬스체크가 성공할 때(send_queue_kick)
# 오래된 것부터 다시 보내고, 앱을 다시 켜도 남습니다. 4xx·success false는 다시 보내도 같아 held, 보관 기간(14일)이 지나 파일이
# 지워졌으면 expired로 남기고 다시 안 보냅니다(지난 7일 사진 전송 실패 4호기 35%·2호기 13%가 다시 안 보내져 빠졌음, 12/03).
# ROI 사진·헬스체크는 넣지 않습니다(다음 정기 전송이 대신함). 앱 폴더마다 따로(~/pctc, ~/pctc_ppe), 보관 정리 밖(PROJECT_ROOT).
SEND_QUEUE_DB = os.path.join(PROJECT_ROOT, "send_queue.sqlite3")

SEND_QUEUE_LOCK = threading.Lock()

SEND_QUEUE_DRAINING = threading.Event()   # 다시 보내기가 전송 줄에 하나만 있게

SEND_QUEUE_META_KEYS = ("event_id", "event_name", "crane_id", "cctv_id", "api_event_type", "collected_at")

# 녹화가 끝난 영상의 H.264 변환·meta 저장·전송 예약. 카메라 녹화 스레드가 변환(1~2초)을 기다리며 화면을 쌓지 않게 따로 둡니다.
VIDEO_FINISH_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="video-finish")


# ============================================================================
# § [2/20] log — 로그  (나중 파일: port_cctv/log.py)
# § 담은 것: logger, 로그 큐 스레드(LOG_LISTENER)
# § 쓰는 섹션: 이 섹션보다 위(config)만
# § 나눌 때: import 때 로그 폴더·스레드를 만듦
# ============================================================================
LOG_DIR = SYS_CFG["logging"]["dir"]
os.makedirs(LOG_DIR, exist_ok=True)

# 파일 로그는 늘 DEBUG까지, 콘솔은 INFO까지 남깁니다(main에서 디버그 출력을 켜면 콘솔도 DEBUG).
logger = logging.getLogger("CCTV_SYSTEM")
logger.setLevel(logging.DEBUG)


formatter = logging.Formatter('%(asctime)s | %(levelname)-7s | [%(funcName)s] %(message)s', datefmt='%Y-%m-%d %H:%M:%S')

log_filename = datetime.datetime.now().strftime("cctv_%Y%m%d.log")

log_filepath = os.path.join(LOG_DIR, log_filename)

log_retention_days = max(1, int(SYS_CFG["logging"]["retention_days"]))

file_handler = TimedRotatingFileHandler(log_filepath, when="H", interval=1, backupCount=24 * log_retention_days, encoding='utf-8')
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(formatter)

stream_handler = logging.StreamHandler(sys.stdout)
stream_handler.setLevel(logging.INFO)
stream_handler.setFormatter(formatter)

# 비동기 로깅을 위한 큐(Queue) 설정
log_queue = queue.Queue(-1)

queue_handler = QueueHandler(log_queue)
queue_handler.setLevel(logging.DEBUG)
logger.addHandler(queue_handler)

LOG_LISTENER = QueueListener(log_queue, file_handler, stream_handler, respect_handler_level=True)
LOG_LISTENER.start()

# ============================================================================
# § [3/20] util — 공통 함수  (나중 파일: port_cctv/util.py)
# § 담은 것: 카메라 주소·ROI 좌표·IoU·JSON 변환·이벤트 id, 이벤트 기록(audit)·통신 통계, 보관 정리, 모자이크
# § 쓰는 섹션: 이 섹션보다 위(config, log)만
# ============================================================================
API_SEND_STATE = {"consecutive_failures": 0}

API_SEND_STATE_LOCK = threading.Lock()

EVENT_AUDIT_LOCK = threading.Lock()

def polygon_contour(points):
    """면적이 있는 다각형만 허용합니다. 빈 ROI는 전체 화면을 뜻하지 않습니다."""
    try:
        contour = np.asarray(points, dtype=np.float32)
    except (TypeError, ValueError):
        return None
    if contour.ndim != 2 or contour.shape[1] != 2 or len(contour) < 3:
        return None
    if not np.isfinite(contour).all() or cv2.contourArea(contour) <= 0:
        return None
    return contour

def detection_array(rows):
    """추론 결과 리스트를 트래커/로그가 기대하는 Nx6 numpy 배열 형태로 맞춥니다."""
    if rows is None or len(rows) == 0:
        return np.empty((0, 6))
    return np.array(rows, dtype=float)

def cleanup_old_files(root_dir, retention_days, label):
    """root_dir 안에서 마지막 수정이 retention_days보다 오래된 파일을 지우고 빈 폴더를 정리합니다."""
    if retention_days <= 0:
        logger.info(f"[Retention] {label} 보관 정리가 비활성화되어 있습니다.")
        return

    root_dir = os.path.abspath(root_dir)
    if not os.path.isdir(root_dir):
        logger.debug(f"[Retention] {label} 폴더가 아직 없습니다: {root_dir}")
        return

    cutoff_ts = time.time() - (float(retention_days) * 86400.0)
    removed_files = 0
    removed_dirs = 0

    for dirpath, dirnames, filenames in os.walk(root_dir, topdown=False):
        for filename in filenames:
            file_path = os.path.join(dirpath, filename)
            try:
                if os.path.getmtime(file_path) < cutoff_ts:
                    os.remove(file_path)
                    removed_files += 1
            except FileNotFoundError:
                continue
            except Exception as e:
                logger.warning(f"[Retention] 오래된 {label} 파일 삭제 실패: {file_path} | {e}")

        if dirpath == root_dir:
            continue

        try:
            if not os.listdir(dirpath):
                os.rmdir(dirpath)
                removed_dirs += 1
        except OSError:
            pass

    if removed_files or removed_dirs:
        logger.info(f"[Retention] {label} {retention_days}일 보관 정리 완료: 파일 {removed_files}개, 빈 폴더 {removed_dirs}개 삭제")

def run_output_retention_cleanup(retention_days):
    """이벤트 산출물(사진·영상·기록)과 실행 로그를 보관 기간만큼만 남깁니다."""
    cleanup_old_files(EVENT_ROOT_DIR, retention_days, "이벤트 산출물")
    cleanup_old_files(LOG_DIR, retention_days, "실행 로그")
    cleanup_event_size(float(SYS_CFG["event_max_gb"]))

def cleanup_event_size(max_gb, busy_sec=3600.0):
    """이벤트 폴더(EVENT_ROOT_DIR/events)가 max_gb를 넘으면 오래된 파일부터 지웁니다. 로그(EVENT_ROOT_DIR/logs)는 보지 않고,
    busy_sec 안에 고친 파일(녹화·변환·전송 중일 수 있음)은 지우지 않습니다. 빈 폴더는 다음 cleanup_old_files가 정리합니다."""
    if max_gb <= 0:
        return
    files = []
    for dirpath, _, filenames in os.walk(os.path.join(EVENT_ROOT_DIR, "events")):
        for filename in filenames:
            try:
                st = os.lstat(os.path.join(dirpath, filename))
                files.append((st.st_mtime, st.st_size, os.path.join(dirpath, filename)))
            except OSError:
                continue
    total, limit, removed = sum(f[1] for f in files), max_gb * 1e9, 0
    if total <= limit:
        return
    before, newest = total, time.time() - busy_sec
    for mtime, size, path in sorted(files):
        if total <= limit or mtime > newest:
            break
        try:
            os.remove(path)
            total, removed = total - size, removed + 1
        except OSError as e:
            logger.warning(f"[Retention] 용량 정리 삭제 실패: {path} | {e}")
    logger.info(f"[Retention] 이벤트 폴더 {before / 1e9:.1f}GB가 상한 {max_gb:g}GB를 넘어 오래된 파일 {removed}개 삭제 → {total / 1e9:.1f}GB")

RAW_CLIP_REQ_DIR = "/dev/shm/cctv_clip/req"   # raw_clip.py REQ_DIR과 같아야 함

def request_raw_clip(kind, event, cams, t, info=None, monotonic=False):
    """원본 저장기(raw_clip.py)에 저장 요청 파일 하나를 남깁니다(raw_clip.enabled가 꺼져 있으면 아무것도 안 함).
    kind: alarm(알람)·near(날 뻔함)·landing(착지 표본), cams: 카메라 키들, t: 그 순간의 시각(time.time(), time.monotonic()이면 monotonic=True).
    저장 구간·한도는 저장기가 정합니다. 실패해도 감지를 막지 않습니다."""
    if not SYS_CFG["raw_clip"]["enabled"]:
        return
    try:
        if monotonic:
            t = time.time() - (time.monotonic() - t)
        os.makedirs(RAW_CLIP_REQ_DIR, exist_ok=True)
        if len(os.listdir(RAW_CLIP_REQ_DIR)) >= 200:   # 저장기가 안 돌면 쌓이므로 여기서 멈춤
            logger.warning(f"[RAW CLIP] 요청이 200개 쌓여 버립니다(raw_clip.py가 도는지 볼 것). {kind} {event}")
            return
        path = os.path.join(RAW_CLIP_REQ_DIR, f"{time.time_ns()}_{threading.get_ident()}")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(to_json_safe({"kind": kind, "event": event, "cams": list(cams), "t": float(t), "info": info or {}}),
                      f, ensure_ascii=False)
        os.replace(path + ".tmp", path + ".json")
    except Exception as e:
        logger.warning(f"[RAW CLIP] 저장 요청 실패({kind} {event}): {e}")

os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'
os.environ["QT_QPA_PLATFORM"] = "xcb"
os.environ["OPENCV_LOG_LEVEL"] = "FATAL"
os.environ["OPENCV_FFMPEG_DEBUG"] = "0"
# 카메라 메타데이터(Data) 트랙은 받지 않습니다.
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp|stimeout;3000000|max_delay;500000"

def sanitize_camera_url(url: str) -> str:
    """RTSP URL에서 공백과 ASCII가 아닌 글자를 지웁니다."""
    return re.sub(r'\s+', '', str(url or "").encode('ascii', 'ignore').decode('ascii'))

def apply_camera_password(url: str) -> str:
    """CAM_PASSWORD 환경변수가 있으면 비밀번호가 비어 있는 RTSP URL에 URL 인코딩하여 넣습니다."""
    password = os.environ.get("CAM_PASSWORD", "")
    if not password or not url or "://" not in url:
        return url
    scheme, rest = url.split("://", 1)
    netloc, sep, path = rest.partition("/")
    if "@" not in netloc:
        return url
    userinfo, host = netloc.rsplit("@", 1)
    user, _, current = userinfo.partition(":")
    if current and current not in ("<PASSWORD>", "%3CPASSWORD%3E", "${CAM_PASSWORD}", "$CAM_PASSWORD"):
        return url
    return f"{scheme}://{user}:{quote(password, safe='')}@{host}{sep}{path}"

def extract_ip(rtsp_url: str) -> str:
    """RTSP URL에서 식별용 고유 ID(IP+Channel)를 추출합니다."""
    try:
        clean_url = sanitize_camera_url(rtsp_url)
        if "://" not in clean_url:
            clean_url = f"rtsp://{clean_url}"

        parsed = urlsplit(clean_url)
        host = parsed.netloc.rsplit("@", 1)[-1].strip("[]").split(":")[0].split(".")[-1]

        # Path와 Query(채널 정보 등)를 포함하여 고유한 키 생성
        path = re.sub(r'[^a-zA-Z0-9]', '_', parsed.path)
        query = re.sub(r'[^a-zA-Z0-9]', '_', parsed.query)

        uid = f"{host}{path}_{query}".strip('_')
        return uid if uid else "unknown_cam"
    except Exception as e:
        logger.warning(f"고유 식별자 추출 실패: {e}")
        return "unknown_cam"

def load_rtsp_list_from_csv(csv_path):
    """CSV 파일에서 카메라 RTSP URL 목록을 로드합니다."""
    if not os.path.exists(csv_path):
        logger.error(f"카메라 목록 CSV를 찾을 수 없습니다: {csv_path}")
        return []

    rtsp_list = []
    try:
        with open(csv_path, 'r', encoding='utf-8-sig') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                first_col = line.split(',')[0].strip()
                if first_col.lower() in ['url', 'rtsp', 'rtsp_url', 'camera_url']:
                    continue
                url = sanitize_camera_url(first_col)
                if url:
                    rtsp_list.append(url)
    except Exception as e:
        logger.error(f"카메라 리스트 로드 중 예외 발생: {e}")

    unique_list = list(dict.fromkeys(rtsp_list))
    logger.info(f"카메라 CSV 로드 완료: {len(unique_list)}대")
    return unique_list

def calculate_iou(box1, box2):
    """두 BBox 간의 IoU(Intersection over Union)를 계산합니다."""
    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])

    inter_area = max(0, x2 - x1) * max(0, y2 - y1)
    if inter_area == 0:
        return 0

    box1_area = (box1[2] - box1[0]) * (box1[3] - box1[1])
    box2_area = (box2[2] - box2[0]) * (box2[3] - box2[1])

    return inter_area / (box1_area + box2_area - inter_area)

def to_json_safe(value):
    """numpy 값, tuple, deque 등을 JSON 저장 가능한 기본 타입으로 바꿉니다."""
    if isinstance(value, dict):
        return {str(k): to_json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, deque)):
        return [to_json_safe(v) for v in value]
    if isinstance(value, np.ndarray):
        return to_json_safe(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, datetime.datetime):
        return value.isoformat()
    return value

def int_box(box):
    return [int(round(float(v))) for v in box]

def now_kst():
    return datetime.datetime.now(pytz.timezone('Asia/Seoul'))

def safe_id_part(value):
    text = str(value if value is not None else "-")
    text = re.sub(r"[^0-9A-Za-z_.-]+", "_", text).strip("_")
    return text or "-"

def make_event_id(cam_id, ip, event_name, tid, fid, ts=None):
    ts = ts or now_kst()
    stamp = ts.strftime('%Y%m%dT%H%M%S%f')[:-3]
    return (
        f"{stamp}_cam{safe_id_part(cam_id)}_{safe_id_part(ip)}_"
        f"{safe_id_part(event_name)}_tid{safe_id_part(tid)}_fid{safe_id_part(fid)}"
    )

# 검증 로그(11/30): 이벤트 기록(append_event_audit_record)에 들어오는 단계(판정·저장·현장 알람·관제 전송)를 이벤트마다 모아
# 판정 뒤 REC_POST_SEC + EVENT_RESULT_EXTRA_SEC에 [EVENT RESULT] 한 줄로, 단계·결과 건수와 통신(헬스체크·PLC_CPS) 성공·실패 수를
# COMM_STATS_SEC마다 [COMM] 한 줄로 남깁니다. 그 뒤에 온 단계는 이벤트 기록 파일(event_날짜.jsonl)에만 남습니다.
EVENT_RESULT_EXTRA_SEC = 90.0   # 녹화 끝(REC_POST_SEC) 뒤 영상 인코딩·전송(최대 60초)을 기다리는 시간

COMM_STATS_SEC = 600.0

_EVENT_RESULTS = {}

_COMM_STATS = {"t0": time.monotonic(), "counts": Counter()}

_VERIFY_LOCK = threading.Lock()


def _emit_event_result(event_id):
    with _VERIFY_LOCK:
        entry = _EVENT_RESULTS.pop(event_id, None)
    if entry:
        head = " ".join(f"{k}={entry['head'][k]}" for k in ("cctv_id", "event_name") if k in entry["head"])
        logger.info(f"[EVENT RESULT] event_id={event_id} {head} | " + " | ".join(f"{k} {v}" for k, v in entry["stages"].items()))


def comm_stat(name, status):
    """통신·전송 결과 한 건을 셉니다. COMM_STATS_SEC가 지났으면 그동안의 건수를 [COMM] 한 줄로 남기고 다시 셉니다."""
    with _VERIFY_LOCK:
        stats = _COMM_STATS
        stats["counts"][(name, status)] += 1
        span = time.monotonic() - stats["t0"]
        if span < COMM_STATS_SEC:
            return
        counts, stats["counts"], stats["t0"] = stats["counts"], Counter(), time.monotonic()
    names = sorted({n for n, _ in counts})
    logger.info(f"[COMM] 최근 {span / 60:.0f}분: " + " | ".join(
        f"{n} " + " ".join(f"{s} {c}" for (m, s), c in sorted(counts.items()) if m == n) for n in names))


def _verify_record(record, stage, status, extra):
    comm_stat(stage, status)
    event_id = (record or {}).get("event_id")
    if not event_id:
        return
    info = dict(record or {}, **(extra or {}))
    detail = status + "".join(f" {info[k]}" for k in ("reason", "result_code") if info.get(k))
    if info.get("elapsed_ms") is not None:
        detail += f" {info['elapsed_ms']}ms"
    if info.get("status_code") is not None:
        detail += f" HTTP {info['status_code']}"
    with _VERIFY_LOCK:
        entry = _EVENT_RESULTS.get(event_id)
        if entry is None:
            entry = _EVENT_RESULTS[event_id] = {"head": {}, "stages": {}}
            timer = threading.Timer(float(SYS_CFG["REC_POST_SEC"]) + EVENT_RESULT_EXTRA_SEC, _emit_event_result, (event_id,))
            timer.daemon = True
            timer.start()
        for key in ("cctv_id", "event_name"):
            if info.get(key) is not None:
                entry["head"][key] = info[key]
        entry["stages"][stage] = detail


def append_event_audit_record(record, stage="event", status="ok", extra=None):
    try:
        _verify_record(record, stage, status, extra)
    except Exception as e:   # 검증 로그 때문에 저장·전송이 멈추지 않게
        logger.warning(f"[EVENT RESULT] 기록 실패 event_id={(record or {}).get('event_id', '-')}: {e}")
    if not SYS_CFG["logging"]["event_audit_enabled"]:
        return
    try:
        audit_record = dict(record or {})
        if extra:
            audit_record.update(extra)
        audit_record.setdefault("ts", now_kst().isoformat())
        audit_record["audit_stage"] = stage
        audit_record["artifact_status"] = status
        ts_text = str(audit_record.get("ts", ""))
        day = ts_text[:10].replace("-", "") if len(ts_text) >= 10 else now_kst().strftime('%Y%m%d')
        audit_path = os.path.join(EVENT_ROOT_DIR, "logs", f"event_{day}.jsonl")
        with EVENT_AUDIT_LOCK:
            _write_jsonl_records(audit_path, [audit_record])
    except Exception as e:
        logger.error(f"[EVENT AUDIT] write failed | event_id={(record or {}).get('event_id', '-')} | {e}")

def log_disk_health(paths):
    """디스크 남은 용량이 logging.disk_free_warn_gb보다 적을 때만 경고합니다."""
    threshold_gb = float(SYS_CFG["logging"]["disk_free_warn_gb"])
    seen_roots = set()
    for label, path in paths:
        target = os.path.abspath(path or PROJECT_ROOT)
        while not os.path.exists(target):
            parent = os.path.dirname(target)
            if parent == target:
                target = PROJECT_ROOT
                break
            target = parent
        if target in seen_roots:
            continue
        seen_roots.add(target)
        try:
            usage = shutil.disk_usage(target)
            free_gb = usage.free / (1024 ** 3)
            total_gb = usage.total / (1024 ** 3)
            if free_gb < threshold_gb:
                logger.warning(
                    f"⚠️ [DISK HEALTH] label={label} path={target} free_gb={free_gb:.2f} "
                    f"total_gb={total_gb:.2f} threshold_gb={threshold_gb:.2f}"
                )
        except Exception as e:
            logger.warning(f"[DISK HEALTH] check failed | label={label} path={path} | {e}")

def record_api_send_state(ok, event_id="-"):
    with API_SEND_STATE_LOCK:
        failures = API_SEND_STATE["consecutive_failures"]
        if ok:
            if failures > 0:
                logger.info(f"[API SEND RECOVERED] event_id={event_id or '-'} previous_failures={failures}")
            API_SEND_STATE["consecutive_failures"] = 0
            return

        failures += 1
        API_SEND_STATE["consecutive_failures"] = failures
        if failures in (1, 3, 10) or failures % 10 == 0:
            logger.warning(f"[API SEND DEGRADED] event_id={event_id or '-'} consecutive_failures={failures}")

def normalize_roi_points(points, width, height):
    if not points or width <= 0 or height <= 0:
        return []
    return [[round(float(x) / width, 6), round(float(y) / height, 6)] for x, y in points]

def denormalize_roi_points(points, width, height):
    if not points or width <= 0 or height <= 0:
        return []
    return [[int(round(float(x) * width)), int(round(float(y) * height))] for x, y in points]


def control_roi_poly_norm(conf):
    """관제와 주고받는 ROI 다각형(정규화). 해측 카메라는 판정에 쓰는 위험 구역(event_config.seaside_person.zone_norm),
    나머지는 roi_poly_norm입니다.
    shortcut: 해측과 roi_poly_norm을 쓰는 이벤트를 한 카메라에 같이 켜면 관제에는 위험 구역만 오갑니다. 그런 카메라가 생기면 나눠 보냅니다."""
    conf = conf or {}
    if SEASIDE_PERSON_EVENT in (conf.get("events") or []):
        return ((conf.get("event_config") or {}).get(SEASIDE_PERSON_EVENT) or {}).get("zone_norm") or []
    return conf.get("roi_poly_norm") or []

def create_mosaic_image(images, screen_w=SCREEN_WIDTH, screen_h=SCREEN_HEIGHT):
    """여러 카메라의 영상을 하나의 모자이크 화면으로 합성합니다."""
    if not images:
        return None

    count = len(images)
    cols = max(1, math.ceil(math.sqrt(count)))
    rows = max(1, math.ceil(count / cols))

    cell_w = screen_w // cols
    cell_h = screen_h // rows

    mosaic = np.zeros((rows * cell_h, cols * cell_w, 3), dtype=np.uint8)

    for i, img in enumerate(images):
        r, c = divmod(i, cols)
        x, y = c * cell_w, r * cell_h

        if img is None:
            cell_img = np.zeros((cell_h, cell_w, 3), dtype=np.uint8)
            cv2.putText(cell_img, "No Signal", (10, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 1)
        else:
            # 비율을 지켜 칸 안에 넣고 남는 곳은 검게 둡니다(226처럼 세로 화면이 가로 칸에서 늘어나지 않게, 11/29).
            h, w = img.shape[:2]
            scale = min(cell_w / w, cell_h / h)
            nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
            cell_img = np.zeros((cell_h, cell_w, 3), dtype=np.uint8)
            ox, oy = (cell_w - nw) // 2, (cell_h - nh) // 2
            cell_img[oy:oy + nh, ox:ox + nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)

        mosaic[y:y+cell_h, x:x+cell_w] = cell_img
        cv2.rectangle(mosaic, (x, y), (x+cell_w, y+cell_h), (100, 100, 100), 1)

    return mosaic

def _write_jsonl_records(path, records):
    """기록을 JSONL(한 줄에 기록 하나) 파일 끝에 덧붙입니다."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'a', encoding='utf-8') as f:
            for record in records:
                f.write(json.dumps(to_json_safe(record), ensure_ascii=False) + "\n")
    except Exception as e:
        logger.error(f"[InferLog] JSONL write failed: {path} | {e}")


class PeriodicWorker:
    """정해진 주기로 같은 일을 하는 백그라운드 스레드(PLC 수신, 관제 헬스체크)의 기반 클래스.
    하위 클래스는 tick()(한 주기에 할 일)과 interval(초)을 정하고, 준비가 끝나면 start()를 부릅니다.
    - tick()에서 난 예외는 on_error()가 로그로 남기고 다음 주기에 다시 합니다(스레드가 죽지 않음).
    - 기다림은 wait_after(started)가 정합니다. 기본은 tick을 시작한 때부터 interval이 될 때까지 남은 시간."""
    thread_name = None    # 스레드 이름(None이면 파이썬 기본 이름)

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._run, name=self.thread_name, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False

    def _run(self):
        self.on_start()
        while self.running:
            started = time.monotonic()
            try:
                self.tick()
            except Exception as e:
                self.on_error(e)
            self.wait_after(started)

    def on_start(self):
        """스레드가 처음 돌 때 한 번."""

    def tick(self):
        raise NotImplementedError

    def on_error(self, e):
        logger.error(f"🚨 [{type(self).__name__}] 반복 중 예외(다음 주기에 다시 함): {e}\n{traceback.format_exc()}")

    def wait_after(self, started):
        time.sleep(max(0.0, self.interval - (time.monotonic() - started)))


# ============================================================================
# § [4/20] infer — NPU 추론  (나중 파일: port_cctv/infer.py)
# § 담은 것: dx_engine 확인(HAS_DX_ENGINE), 모델 경로·출력 형식·클래스 점수 기준, NpuModel, SimpleTracker
# § 쓰는 섹션: 이 섹션보다 위(config, log, util)만
# § 나눌 때: dx_engine이 없는 PC에서도 import 되어야 함. check_topdown_class_count가 config의 TOPDOWN_HAS_GRAB을 global로 다시 묶고 yt 섹션이 읽음(나누면 yt가 굳은 값을 봄): RECEIVER_ACTIVE_STREAMING처럼 dict 칸으로 바꿀 것
# ============================================================================
def check_topdown_class_count(count):
    """올린 topdown.dxnn의 클래스 수가 이름표(TOPDOWN_CLASS_NAMES)의 9클래스·13클래스 구성이나 14클래스(13번 EXTRA는 버림)와 맞는지 봅니다. 다르면 클래스
    번호가 어긋나 YT·사진 블러가 엉뚱한 물체를 보므로 경고합니다(이름표는 그대로). 13·14클래스인데 짐 집은 스프레더 점수 기준이
    없으면 그 클래스를 버리게 되므로(model_confidences는 파일에 적힌 클래스만 씀) 알려 줍니다."""
    global TOPDOWN_HAS_GRAB
    names = TOPDOWN_CLASS_NAMES
    TOPDOWN_HAS_GRAB = False
    if count not in (9, len(names), len(names) + 1):
        logger.warning(f"[MODEL] topdown.dxnn 클래스 수({count})가 이름표(9 또는 {len(names)}클래스)와 달라 클래스 번호가 "
                       f"맞지 않습니다. 9·13·14클래스 topdown을 쓰세요.")
        return
    logger.info(f"[MODEL] topdown 클래스 {count}개: {', '.join(names[:count])}")
    if count == len(names) + 1:
        logger.info(f"[MODEL] 14클래스 topdown: {len(names)}번 EXTRA(비정형 화물)는 판정에 쓰지 않고 버립니다")
    if count >= len(names):   # 14클래스도 컨테이너를 든 스프레더(9·10·12)는 13클래스와 같음
        table = {str(k).lower() for k in (SYS_CFG["model_confidences"].get(TOPDOWN_MODEL) or {})}
        miss = [n for n in TOPDOWN_GRAB if n.lower() not in table]
        if miss:
            logger.warning(f"[MODEL] {count}클래스 topdown인데 model_confidences.TOPDOWN에 {', '.join(miss)}가 없어 짐 집은 "
                           f"스프레더를 버립니다. 영상 크레인 상태가 짐 상태를 쓰려면 넣으세요(SPREADER와 같은 값).")
        TOPDOWN_HAS_GRAB = not miss


def _selfcheck_topdown_class_count():
    """자체 검사(앱은 안 부름. 손으로, 사본 폴더에서: python3 -c "import multi_event_port as m; m._selfcheck_topdown_class_count()"):
    클래스 수만 흉내 낸 가짜 엔진(dx_engine 없이)으로 load_event_models → infer를 9·13·14·15클래스로 지납니다(12/23).
    후보 셋: 0번 0.9, 9번(GRAB_20FT) 0.8, 마지막 클래스 0.95. 설정에 번호 "13" 기준을 일부러 적어 둡니다."""
    import types
    global NpuModel, TOPDOWN_HAS_GRAB
    real, conf, grab = NpuModel, SYS_CFG["model_confidences"].get(TOPDOWN_MODEL), TOPDOWN_HAS_GRAB

    class _Engine:
        def __init__(self, n):
            self.n = n

        def run(self, _):
            out = np.zeros((1, 4 + self.n, 1000), dtype=np.float32)
            for i, (cls, score) in enumerate(((0, 0.9), (9, 0.8), (self.n - 1, 0.95))):
                if cls < self.n:
                    out[0, :4, i], out[0, 4 + cls, i] = (200 + 300 * i, 300, 100, 100), score
            return [out]

    def fake(n):
        class _Fake(real):
            def __init__(self, *a, **k):
                self.engine_path, self.output_format, self.max_det, self.match_input_shape = "fake", "raw", 1000, True
                self.input_width, self.input_height = 1280, 736
                self.engines_ref, self.engine_pool = [_Engine(n)], queue.Queue()
                self.engine_pool.put(self.engines_ref[0])
        return _Fake

    def run(n, table):
        global NpuModel
        SYS_CFG["model_confidences"][TOPDOWN_MODEL], NpuModel = table, fake(n)
        app = types.SimpleNamespace(event_models={}, models_cfg={TOPDOWN_MODEL: "fake.dxnn"})
        load_event_models(app, [YT_EVENTS[0]])
        model = app.event_models[TOPDOWN_MODEL]
        return TOPDOWN_HAS_GRAB, sorted(int(c) for c in model.infer(np.zeros((720, 1280, 3), np.uint8))[:, 5]), model.class_conf

    try:
        full = {**{name: 0.25 for name in TOPDOWN_CLASS_NAMES if name not in TOPDOWN_NEGATIVE}, "13": 0.25}
        nograb = {k: v for k, v in full.items() if k not in TOPDOWN_GRAB}
        assert run(9, full)[:2] == (False, [0, 8]), run(9, full)
        g13, c13, t13 = run(13, full)
        assert (g13, c13) == (True, [0, 9, 12]) and 13 in t13, (g13, c13, t13)
        g14, c14, t14 = run(14, full)   # 13클래스와 같은 집음, 13번은 "13" 기준이 있어도 안 나옴
        assert (g14, c14) == (True, [0, 9]) and 13 not in t14, (g14, c14, t14)
        assert run(13, nograb)[:2] == run(14, nograb)[:2] == (False, [0]), (run(13, nograb), run(14, nograb))
        assert run(15, full)[0] is False                # 그 밖의 수: 경고하고 집음 끔(지금처럼)
    finally:
        SYS_CFG["model_confidences"][TOPDOWN_MODEL], NpuModel, TOPDOWN_HAS_GRAB = conf, real, grab


def model_class_names(model_key):
    """모델의 {클래스 번호: 이름}(이름이 빈 칸은 뺌)."""
    return {index: name for index, name in enumerate(MODEL_CLASS_NAMES.get(model_key, ())) if name}


def model_class_ids(model_key):
    """model_confidences에 쓰는 클래스 이름(소문자) → 번호."""
    return {name.lower(): index for index, name in model_class_names(model_key).items()}


def class_confidences(model_key):
    """model_confidences.<모델>의 클래스별 값을 {클래스 번호: 기준}으로 바꿉니다. 적지 않은 클래스는 버립니다(infer).
    모르는 클래스 이름이나 숫자가 아닌 값은 경고하고 뺍니다."""
    entry = SYS_CFG["model_confidences"].get(model_key)
    if not isinstance(entry, dict):
        return {}
    ids = model_class_ids(model_key)
    table = {}
    for key, value in entry.items():
        name = str(key).strip()
        if name.isdigit():
            class_id = int(name)
        elif name.lower() in ids:
            class_id = ids[name.lower()]
        else:
            logger.warning(f"[MODEL] {model_key} 점수 기준: 모르는 클래스 '{key}'를 뺍니다"
                           f"(이름: {', '.join(ids) or '없음, 번호로 적기'})")
            continue
        try:
            table[class_id] = float(value)
        except (TypeError, ValueError):
            logger.warning(f"[MODEL] {model_key} 점수 기준: '{key}' 값 {value!r}을 숫자로 읽지 못해 뺍니다")
    return table


def apply_class_confidences(model, model_key):
    """모델에 클래스별 기준(NpuModel.class_conf)을 붙이고, 클래스별 기준을 로그 한 줄로 남깁니다."""
    model.class_conf = class_confidences(model_key)
    if not model.class_conf:
        logger.warning(f"[MODEL] {model_key} 점수 기준: model_confidences.{model_key}에 적힌 클래스가 없어 "
                       f"이 모델은 아무것도 찾지 않습니다")
        return
    names = model_class_names(model_key)
    logger.info(f"[MODEL] {model_key} 점수 기준: " + ", ".join(
        f"{names.get(k, k)}({k})={v:g}" for k, v in sorted(model.class_conf.items())))


def resolve_model_path(model_path):
    """설정 파일의 모델 경로가 상대 경로면 프로젝트 폴더 기준 절대 경로로 바꿉니다."""
    if not model_path:
        return model_path
    if os.path.isabs(model_path):
        return model_path
    return os.path.join(PROJECT_ROOT, model_path)

def get_model_output_format(model_key):
    return SYS_CFG["model_output_formats"][model_key]

def get_model_engine_pool_size(model_key):
    """모델 엔진 수(model_engine_pool_sizes). 엔진마다 NPU 메모리를 따로 씁니다."""
    return max(1, int(SYS_CFG["model_engine_pool_sizes"][model_key]))

# dx_engine이 없으면(NPU 없는 PC) HAS_DX_ENGINE을 False로 두고 계속 실행합니다.
HAS_DX_ENGINE = False

try:
    from dx_engine import InferenceEngine, InferenceOption
    HAS_DX_ENGINE = True
except ImportError:
    logger.warning(" [환경 알림] dx_engine 모듈을 찾을 수 없습니다. 서버(GPU/CPU) 환경으로 간주합니다.")

class NpuModel:
    # 클래스별 점수 기준 {클래스 번호: 기준}(apply_class_confidences). 적지 않은 클래스는 버립니다.
    # None(기준을 붙이지 않은 모델)이면 infer의 conf_override 하나를 모든 클래스에 씁니다.
    class_conf = None

    def __init__(self, engine_path, output_format="raw", pool_size=1,
                 use_ort=None, match_input_shape=False, max_det=None):
        if not HAS_DX_ENGINE:
            raise RuntimeError("dx_engine is not installed; NpuModel can only run on a DeepX/NPU runtime.")

        self.engine_path = engine_path
        self.output_format = self._output_format(output_format)
        self.pool_size = max(1, int(pool_size or 1))
        self.engine_pool = queue.Queue(maxsize=self.pool_size)
        self.engines_ref = []
        self.match_input_shape = match_input_shape
        self.max_det = max_det

        try:
            io = InferenceOption()
            if use_ort is not None:
                io.use_ort = bool(use_ort)
            for _ in range(self.pool_size):
                engine = InferenceEngine(self.engine_path, io)
                self.engine_pool.put(engine)
                self.engines_ref.append(engine)

            self._load_input_shape(self.engines_ref[0])
            logger.info(
                f"[DeepX] 모델 로드 성공: {os.path.basename(self.engine_path)} "
                f"(output={self.output_format}, pool={self.pool_size}, "
                f"input={self.input_width}x{self.input_height})"
            )
        except Exception as e:
            logger.error(f"[DeepX Load Fail] 엔진 초기화 실패 ({engine_path}): {e}")
            raise e

    def __del__(self):
        self.release()

    def release(self):
        while hasattr(self, "engine_pool") and not self.engine_pool.empty():
            try:
                self.engine_pool.get_nowait()
            except Exception:
                break
        for engine in getattr(self, "engines_ref", []):
            try:
                dispose = getattr(engine, "dispose", None)
                if callable(dispose):
                    dispose()
            except Exception:
                pass
        self.engines_ref = []

    @staticmethod
    def _output_format(output_format):
        """설정의 출력 형식: "ppu"(장치가 거른 상자 목록) 또는 "raw"(거르지 않은 출력, 앞 4칸 = 중심 x·y·폭·높이)."""
        fmt = str(output_format or "").strip().lower()
        if fmt == "yolo":   # 단말 system_config.json에 남아 있는 raw의 옛 이름
            fmt = "raw"
        if fmt not in ("ppu", "raw"):
            raise ValueError(f"모델 출력 형식은 ppu 또는 raw여야 합니다: {output_format!r}")
        return fmt

    def prepare(self, img):
        """추론 입력 준비: letter_box(비율 유지, 회색 114 여백) → BGR→RGB 텐서. (텐서, 배율, 여백, 원래 크기)를 돌려줍니다."""
        npu_input, scale, offset = self.letter_box(img)
        return self._prepare_input_tensor(npu_input), scale, offset, img.shape[:2]

    def infer(self, img, conf_override=None, prepared=None):
        """prepared(같은 그림을 같은 입력 모양으로 준비한 결과)를 주면 그림 준비를 건너뜁니다."""
        if prepared is None:
            if img is None:
                return np.empty((0,6))
            prepared = self.prepare(img)
        input_tensor, scale, offset, (h_orig, w_orig) = prepared
        engine = self.engine_pool.get()

        try:
            # 클래스별 기준(model_confidences)이 있으면 그중 가장 낮은 값까지 받은 뒤 클래스마다 거르고, 적지 않은 클래스는
            # 버립니다. NMS는 클래스마다 따로라, 낮은 점수 상자가 늘어도 다른 클래스·더 높은 점수 상자는 그대로입니다.
            class_conf = self.class_conf
            if class_conf is not None and not class_conf:
                return np.empty((0, 6))
            run_thres = (min(class_conf.values()) if class_conf
                         else conf_override if conf_override is not None else 0.40)
            output_tensor = engine.run([input_tensor])

            if self.output_format == "ppu":
                raw_dets = self.postprocess_ppu(output_tensor, conf_thres=run_thres)
            else:
                raw_dets = self.postprocess(output_tensor, conf_thres=run_thres)

            if not raw_dets:
                return np.empty((0,6))

            res = []
            dw, dh = offset

            for box, score, cls_id in raw_dets:
                if class_conf and float(score) < class_conf.get(int(cls_id), float("inf")):
                    continue
                x1 = np.clip((box[0] - dw) / scale, 0, w_orig)
                y1 = np.clip((box[1] - dh) / scale, 0, h_orig)
                x2 = np.clip((box[2] - dw) / scale, 0, w_orig)
                y2 = np.clip((box[3] - dh) / scale, 0, h_orig)
                res.append([x1, y1, x2, y2, score, cls_id])

            # 클래스별 기준으로 다 걸러져도 (0, 6) 모양으로 돌려줍니다.
            return np.array(res, dtype=float).reshape(-1, 6)
        except Exception as e:
            logger.error(f"NPU Inference Error: {e}")
            return np.empty((0,6))
        finally:
            self.engine_pool.put(engine)

    def raw_num_classes(self):
        """raw 출력([1, 4+클래스 수, 후보 수])의 클래스 수입니다. topdown·콘 모델이 맞는 모델인지 볼 때 씁니다
        (check_topdown_class_count, ConeObserver). 회색 빈 그림 한 장을 넣어 실제 출력 모양으로 셉니다.
        raw 출력이 아니거나 셀 수 없으면 None."""
        if self.output_format != "raw" or not self.engines_ref:
            return None
        engine = self.engine_pool.get()
        try:
            blank = np.full((self.input_height, self.input_width, 3), 114, dtype=np.uint8)
            outputs = engine.run([self._prepare_input_tensor(blank)])
            counts = [count for count in (self._raw_class_count(np.shape(o)) for o in outputs) if count]
        except Exception as e:
            logger.warning(f"[DeepX] 클래스 수 확인 실패({os.path.basename(self.engine_path)}): {e}")
            return None
        finally:
            self.engine_pool.put(engine)
        return counts[0] if counts else None

    @staticmethod
    def _raw_class_count(shape):
        dims = [int(x) for x in shape if int(x) > 1]
        if len(dims) == 2 and max(dims) >= 1000 and min(dims) > 4:
            return min(dims) - 4
        return None

    def _load_input_shape(self, engine):
        """입력 크기를 읽습니다. 모델은 모두 NHWC [1, 높이, 폭, 3] 입력입니다."""
        shape = [int(v) for v in engine.get_input_tensors_info()[0]["shape"]]
        if len(shape) != 4 or shape[-1] != 3:
            raise ValueError(f"NHWC [1, 높이, 폭, 3] 입력 모델이 아닙니다: {shape}")
        self.input_height, self.input_width = shape[1], shape[2]
        # 1280x736은 1280x720 그림을 줄이지 않고 위아래 8px만 채워 넣는 변환본입니다(9클래스 topdown).
        if self.match_input_shape and shape not in ([1, 1280, 1280, 3], [1, 736, 1280, 3]):
            raise ValueError(f"topdown 모델은 [1,1280,1280,3] 또는 [1,736,1280,3] NHWC 입력이 필요합니다: {shape}")

    def letter_box(self, img, new_shape=None):
        if new_shape is None:
            new_shape = (self.input_height, self.input_width)
        h, w = img.shape[:2]
        scale = min(new_shape[0]/h, new_shape[1]/w)
        if self.match_input_shape:
            # topdown 모델의 학습/변환 입력과 같은 반올림·중앙 여백입니다.
            nw, nh = int(round(w * scale)), int(round(h * scale))
        else:
            nw, nh = int(w*scale), int(h*scale)

        # 크기가 이미 맞으면(1280x720 그림 → 가로 1280 모델) 크기 바꾸기를 건너뜁니다.
        resized = img if (nw, nh) == (w, h) else cv2.resize(img, (nw, nh))
        canvas = np.full((new_shape[0], new_shape[1], 3), 114, dtype=np.uint8)

        dw, dh = (new_shape[1] - nw) // 2, (new_shape[0] - nh) // 2
        canvas[dh:dh+nh, dw:dw+nw] = resized

        return canvas, scale, (dw, dh)

    def _prepare_input_tensor(self, npu_input):
        input_tensor = cv2.cvtColor(npu_input, cv2.COLOR_BGR2RGB)
        # PPU 모델과 topdown은 SDK가 알려 준 입력 모양 [1, 높이, 폭, 3]에 맞춰 배치 차원을 붙입니다.
        # 그 밖의 raw 출력 모델(번호판·side·cone)은 HWC 그대로 넣습니다.
        if self.output_format == "ppu" or self.match_input_shape:
            input_tensor = input_tensor[np.newaxis]
        return np.ascontiguousarray(input_tensor, dtype=np.uint8)

    def postprocess(self, output_tensor, conf_thres=0.40, iou_thres=0.45):
        try:
            pred = np.array(output_tensor[0])

            # 모델 출력 배열 형태 보정
            if pred.ndim == 3 and pred.shape[1] < pred.shape[2]:
                pred = pred.transpose((0, 2, 1))
            if pred.ndim == 3:
                pred = pred[0]

            class_scores = pred[:, 4:]
            if class_scores.shape[1] == 1:
                # 클래스가 하나인 모델은 xywh 뒤에 점수 칸이 하나뿐입니다.
                scores = class_scores[:, 0]
                class_ids = np.zeros(scores.shape, dtype=np.int32)
            else:
                scores = np.max(class_scores, axis=1)
                class_ids = np.argmax(class_scores, axis=1)

            # Confidence 필터링
            mask = scores > conf_thres
            pred = pred[mask]
            scores = scores[mask]
            class_ids = class_ids[mask]

            if len(pred) == 0:
                return []

            # NMSBoxes 포맷 맞춤 (x_min, y_min, width, height)
            boxes_xywh = pred[:, :4].copy()
            boxes_xywh[:, 0] = boxes_xywh[:, 0] - boxes_xywh[:, 2] / 2  # 중심 X -> 최소 X
            boxes_xywh[:, 1] = boxes_xywh[:, 1] - boxes_xywh[:, 3] / 2  # 중심 Y -> 최소 Y

            # Class-Aware NMS
            max_wh = 7680
            class_offset = class_ids * max_wh
            boxes_shifted = boxes_xywh.copy()
            boxes_shifted[:, 0] += class_offset
            boxes_shifted[:, 1] += class_offset

            indices = cv2.dnn.NMSBoxes(boxes_shifted.tolist(), scores.tolist(), conf_thres, iou_thres)

            results = []
            if len(indices) > 0:
                for i in indices.flatten()[:self.max_det]:
                    x_min, y_min, w, h = boxes_xywh[i]
                    results.append([[x_min, y_min, x_min + w, y_min + h], scores[i], class_ids[i]])

            return results
        except Exception as e:
            logger.error(f"NPU Postprocess Error ({os.path.basename(self.engine_path)}): {e}")
            return []

    def postprocess_ppu(self, output_tensor, conf_thres=0.40, iou_thres=0.45):
        try:
            raw_data = output_tensor[0]
            if isinstance(raw_data, bytes):
                flat = np.frombuffer(raw_data, dtype=np.uint8).copy()
            else:
                flat = np.ascontiguousarray(raw_data).view(np.uint8).ravel().copy()

            if len(flat) == 0:
                return []

            stride = 32
            if len(flat) % stride != 0:
                logger.error(f"[DeepX PPU] 출력 버퍼 길이({len(flat)})가 {stride}의 배수가 아닙니다.")
                return []

            flat_stride = flat.reshape(len(flat) // stride, stride)
            boxes_raw = np.ascontiguousarray(flat_stride[:, :16]).view(np.float32).reshape(-1, 4)
            scores = np.ascontiguousarray(flat_stride[:, 20:24]).view(np.float32).flatten()
            labels = np.ascontiguousarray(flat_stride[:, 24:28]).view(np.uint32).flatten()

            mask = scores >= conf_thres
            if not np.any(mask):
                return []

            boxes_raw = boxes_raw[mask]
            scores = scores[mask]
            labels = labels[mask]

            cx = boxes_raw[:, 0]
            cy = boxes_raw[:, 1]
            bw = boxes_raw[:, 2]
            bh = boxes_raw[:, 3]

            x1 = cx - bw * 0.5
            y1 = cy - bh * 0.5
            x2 = cx + bw * 0.5
            y2 = cy + bh * 0.5

            max_wh = 7680
            class_offset = labels.astype(np.float32) * max_wh
            boxes_shifted = np.column_stack([x1 + class_offset, y1 + class_offset, bw, bh])

            indices = cv2.dnn.NMSBoxes(boxes_shifted.tolist(), scores.tolist(), conf_thres, iou_thres)
            if indices is None or len(indices) == 0:
                return []

            results = []
            for i in np.array(indices).reshape(-1):
                results.append([[x1[i], y1[i], x2[i], y2[i]], scores[i], labels[i]])

            return results
        except Exception as e:
            logger.error(f"NPU PPU Postprocess Error ({os.path.basename(self.engine_path)}): {e}")
            return []

class SimpleTracker:
    def __init__(self, max_lost=30, history_len=60): # 15FPS 기준 약 4초 분량의 궤적 저장
        self.next_id = 1
        self.tracks = {}
        self.max_lost = max_lost
        self.history_len = history_len

    def update(self, detections):
        used_dets = set()

        for tid, trk in self.tracks.items():
            best_iou = 0
            best_idx = -1

            for i, det in enumerate(detections):
                if i in used_dets:
                    continue
                if int(det[5]) != trk['cls']:
                    continue

                iou = calculate_iou(trk['bbox'], det[:4])
                if iou > best_iou:
                    best_iou = iou
                    best_idx = i

            if best_iou > 0.2:
                # 중심점 좌표 계산 및 히스토리에 누적
                cx = int((detections[best_idx][0] + detections[best_idx][2]) / 2)
                cy = int((detections[best_idx][1] + detections[best_idx][3]) / 2)

                self.tracks[tid].update({
                    'bbox': detections[best_idx][:4],
                    'lost': 0,
                    'conf': detections[best_idx][4]
                })
                self.tracks[tid]['history'].append((cx, cy))
                used_dets.add(best_idx)
            else:
                self.tracks[tid]['lost'] += 1

        self.tracks = {tid: t for tid, t in self.tracks.items() if t['lost'] <= self.max_lost}

        res_tracks = []
        for i, det in enumerate(detections):
            if i not in used_dets:
                cx = int((det[0] + det[2]) / 2)
                cy = int((det[1] + det[3]) / 2)
                self.tracks[self.next_id] = {
                    'bbox': det[:4], 'lost': 0, 'cls': int(det[5]), 'conf': det[4],
                    'history': deque([(cx, cy)], maxlen=self.history_len) # 신규 객체 궤적 초기화
                }
                self.next_id += 1

        for tid, trk in self.tracks.items():
            if trk['lost'] == 0:
                res_tracks.append([*trk['bbox'], tid, trk['conf'], trk['cls']])

        return np.array(res_tracks)


# ============================================================================
# § [5/20] plc — PLC·크레인 상태  (나중 파일: port_cctv/plc.py)
# § 담은 것: PLC·CPS 최신값(PLC_CPS_LATEST)과 읽기(plc_cps_now), 공중 잠김 거르기(PlcAirLock), 크레인 상태(CraneState), 수신 스레드(PlcCpsPoller)
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer)만
# § 나눌 때: 판정 코드는 plc_cps_now()로만 읽음
# ============================================================================
# PCTC 크레인 PLC·CPS 최신 값(인터페이스 서버 GET plc_cps.url, PlcCpsPoller가 채움). 판정에서는 plc_cps_now()로 읽습니다.
# data: 응답 dict, received_at: 받은 time.time(),
# plc_changed_at·lane_changed_at: plc_update_at·lane_updated_at이 마지막으로 바뀐 time.monotonic()(앱을 켠 뒤 처음 받은 값은 안 셈),
# plc_bad·lane_bad: 판정에 못 쓰는 값이면 그 이유(plc_cps_problem), 괜찮으면 None
# crane: 크레인 상태 요약(CraneState.snapshot, PlcCpsPoller가 PLC를 받을 때마다 통째로 바꿔 넣음, 12/03 그림자 단계)
PLC_CPS_LATEST = {"data": None, "received_at": None, "plc_changed_at": None, "lane_changed_at": None,
                  "plc_bad": None, "lane_bad": None, "crane": None}

class PlcAirLock:
    """착지 신호 없이 잠긴 잠김(공중 잠김, 짐 없는 스프레더)을 가려 판정에 줄 PLC 값을 안 잠긴 것으로 바꿉니다(12/08).
    update(plc, now, limit)를 PLC 값을 받을 때마다 부르고, 바꾼(또는 그대로인) 값을 돌려받습니다. 앱을 켰을 때 이미 잠겨 있으면
    잠긴 순간을 못 봐 그대로 둡니다. 재생 스크립트도 이 클래스로 같은 판단을 합니다."""

    def __init__(self):
        self.land_at = self.prev = None
        self.air = False

    def update(self, plc, now, limit):
        if plc is None:
            return None
        if plc.get("spreader_landPin") is True:
            self.land_at = now
        locked = plc.get("spreader_twistLock") is True
        if locked and self.prev is False:
            self.air = bool(limit) and (self.land_at is None or now - self.land_at > float(limit))
            if self.air:
                ago = "없음" if self.land_at is None else f"{now - self.land_at:.0f}초 전"
                logger.info(f"[PLC_CPS] 착지 신호 없이 잠김(마지막 착지 {ago}, 기준 {float(limit):g}초): 짐 없는 잠김으로 보고 "
                            f"풀릴 때까지 판정에는 안 잠긴 것으로 씀. H={plc.get('hoist_pos')} T={plc.get('trolley_pos')}")
        elif not locked:
            self.air = False
        self.prev = locked
        return dict(plc, spreader_twistLock=False, air_lock=True) if locked and self.air else plc


PLC_AIR_LOCK = PlcAirLock()

PLC_FLAG_KEYS = ("hoist_cmd", "trolley_cmd", "gantry_cmd", "spreader_landPin", "spreader_twistLock",
                 "spreader_twinMode", "hatchCover_mode")

PLC_INT_KEYS = ("hoist_pos", "trolley_pos", "gantry_pos", "spreader_length")


def plc_cps_problem(data):
    """판정에 쓰기 전 값 검사 → (PLC 문제, 차선 문제), 문제가 없으면 None. 서버는 형식(400)만 보고 범위는 보지 않습니다.
    위치(mm)는 0점을 몰라(호이스트는 레일 아래로 내려가면 음수일 수 있음) 정수인지만 봅니다."""
    bad = [k for k in PLC_FLAG_KEYS if not isinstance(data.get(k), bool)]
    bad += [k for k in PLC_INT_KEYS if type(data.get(k)) is not int]   # bool도 int라서 type으로 봅니다
    if not bad and data["spreader_length"] not in (20, 40, 45, 400):   # 400 = 트윈(yt_plc_target)
        bad.append(f"spreader_length={data['spreader_length']}(20·40·45·400(트윈)이 아님)")
    lane = data.get("lane")
    return ", ".join(bad) or None, None if type(lane) is int and lane >= 1 else f"lane={lane}"


def plc_cps_ingest(data, now):
    """GET 응답 하나를 PLC_CPS_LATEST에 넣습니다(now = time.monotonic()). 서버는 마지막 값을 계속 돌려주므로,
    plc_update_at·lane_updated_at이 이전 응답과 달라졌을 때만 새로 들어온 값으로 봅니다."""
    prev = PLC_CPS_LATEST["data"]
    bads = dict(zip(("plc", "lane"), plc_cps_problem(data)))
    changed = {key: prev is not None and data.get(at_key) != prev.get(at_key)
               for key, at_key in (("plc", "plc_update_at"), ("lane", "lane_updated_at"))}
    for key, name in (("plc", "PLC"), ("lane", "차선")):
        if changed[key] and bads[key] and bads[key] != PLC_CPS_LATEST[key + "_bad"]:
            logger.warning(f"[PLC_CPS] {name} 값 이상이라 판정에 안 씀: {bads[key]}")
    PLC_CPS_LATEST.update(data=data, received_at=time.time(), plc_bad=bads["plc"], lane_bad=bads["lane"])
    if not bads["plc"]:
        PLC_AIR_LOCK.update(data, now, SYS_CFG["plc_cps"].get("air_lock_land_sec"))
    for key in ("plc", "lane"):
        if changed[key]:
            PLC_CPS_LATEST[key + "_changed_at"] = now


def plc_cps_now(now=None):
    """판정에 쓸 PLC·CPS 값 {"plc": 값 dict 또는 None, "lane": CPS 차선 또는 None, "why": {"plc"·"lane": 못 쓰는 이유}}.
    None이면 그 값 없이 지금까지처럼 영상만으로 판정합니다. 못 쓰는 경우: plc_cps.use_for_events 꺼짐,
    앱을 켠 뒤 시각(plc_update_at·lane_updated_at)이 한 번도 안 바뀜(서버에 남은 시험 값·옛 값), stale_sec 넘게 안 바뀜(끊김),
    값 이상(plc_cps_problem)."""
    cfg, latest = SYS_CFG["plc_cps"], PLC_CPS_LATEST
    now = time.monotonic() if now is None else now
    out = {"plc": None, "lane": None, "why": {}}
    for key in ("plc", "lane"):
        at, bad = latest[f"{key}_changed_at"], latest[f"{key}_bad"]
        if not cfg.get("use_for_events"):
            out["why"][key] = "use_for_events 꺼짐"
        elif at is None:
            out["why"][key] = "앱을 켠 뒤 새 값이 안 옴"
        elif now - at > float(cfg["stale_sec"]):
            out["why"][key] = f"{now - at:.0f}초째 안 바뀜(기준 {float(cfg['stale_sec']):g}초)"
        elif bad:
            out["why"][key] = f"값 이상({bad})"
    data = latest["data"]
    if "plc" not in out["why"]:
        out["plc"] = {k: data[k] for k in PLC_FLAG_KEYS + PLC_INT_KEYS}
        if PLC_AIR_LOCK.air and out["plc"]["spreader_twistLock"] is True:
            out["plc"].update(spreader_twistLock=False, air_lock=True)   # 공중 잠김: 짐 없는 잠김(PlcAirLock)
    if "lane" not in out["why"]:
        out["lane"] = data["lane"]
    return out


class CraneState:
    """PLC 값만으로 정하는 크레인 상태(12/03 사용자 설계). update(t, plc)를 PLC를 받을 때마다 부르고, plc가 None이면
    (끊김·멈춤·값 이상·use_for_events 꺼짐) 모름입니다. H = hoist_pos(클수록 낮음), T = trolley_pos(클수록 바다 쪽).
    선적·양하는 잠긴 곳으로 나눕니다(차선에서 낮게 잠김 = 선적, 11/28~12/01 잠김→풀림 1,180회 중 차선→배 659·배→차선 432).
    이벤트 동작(사용자 결정 12/03, 3단계에서 판정에 씀): HDS 구역은 HDS_ZONE 상태에서 켜고 자리는 지금 T를 따름,
    헤드압착은 HEAD_CRUSH 상태, VIDEO_ONLY 상태는 지금처럼 영상만으로 판정. 같은 규칙의 오프라인 계산기와 검증 결과는
    docs/deliverables/크레인상태_20261203(git 미추적)에 있습니다."""
    (UNKNOWN, HIGH, EMPTY_DOWN, EMPTY_HOVER, LANDED, LOAD_LIFT, CARRY_HIGH, DISCHARGE_DOWN, AFTER_DISCHARGE, SHIP_LOW,
     LAND_OFF_LANE) = ("UNKNOWN", "HIGH", "EMPTY_DOWN", "EMPTY_HOVER", "LANDED", "LOAD_LIFT", "CARRY_HIGH",
                       "DISCHARGE_DOWN", "AFTER_DISCHARGE", "SHIP_LOW", "LAND_OFF_LANE")
    KO = {UNKNOWN: "모름", HIGH: "위에서 대기", EMPTY_DOWN: "빈 스프레더 내려옴", EMPTY_HOVER: "빈 스프레더 낮게 멈춤",
          LANDED: "착지·잠김", LOAD_LIFT: "선적 들어 올림", CARRY_HIGH: "잠김·위", DISCHARGE_DOWN: "양하 내려옴",
          AFTER_DISCHARGE: "양하 뒤 올라감", SHIP_LOW: "배 쪽 낮음", LAND_OFF_LANE: "육측 차선 밖 낮음"}
    HDS_ZONE = frozenset((EMPTY_DOWN, LANDED, LOAD_LIFT, DISCHARGE_DOWN))
    HEAD_CRUSH = frozenset((EMPTY_DOWN, DISCHARGE_DOWN, LOAD_LIFT))
    VIDEO_ONLY = frozenset((UNKNOWN, LAND_OFF_LANE))

    def __init__(self, cfg):
        self.cfg = cfg
        self.state, self.since = self.UNKNOWN, None
        self.lock_id = 0
        self.lock_kind = None      # "선적"(차선에서 낮게 잠김) / "선적 운반"(2000을 넘음) / "양하" / None(잠긴 순간을 못 봄)
        self.locked_prev = self.pin_prev = None   # None = 직전 값을 모름(앱 시작·PLC 복구 직후)
        self.after_discharge = False
        self.gantry_at = self.descend_at = None
        self.lane = None
        self.recent_h = deque()    # (t, H) descend_win_sec 동안

    def update(self, t, plc):
        c = self.cfg
        if plc is None:
            self.locked_prev = self.pin_prev = self.descend_at = None
            self.recent_h.clear()
            return self._set(t, self.UNKNOWN)
        T, H = plc["trolley_pos"], plc["hoist_pos"]
        locked, pin = plc["spreader_twistLock"] is True, plc["spreader_landPin"] is True
        self.lane = next((str(name) for name, lo, hi in c["lanes"] if lo <= T < hi), None)
        low = H >= c["low_h"]
        if plc["gantry_cmd"] is True:
            self.gantry_at = t
        self.recent_h.append((t, H))
        while t - self.recent_h[0][0] > c["descend_win_sec"]:
            self.recent_h.popleft()
        if H - self.recent_h[0][1] >= c["descend_min"]:
            self.descend_at = t
        if locked and self.locked_prev is False:                   # 잠긴 순간
            self.lock_id += 1
            self.lock_kind = "선적" if self.lane and low else "양하"
        elif locked and self.locked_prev is None:                  # 잠긴 채로 시작: 어디서 잠겼는지 모름
            self.lock_kind = None
        if locked and not low and self.lock_kind == "선적":        # 선적 들어 올림은 2000을 넘으면 끝
            self.lock_kind = "선적 운반"
        if not locked and self.locked_prev:                        # 풀린 순간: 차선에서 낮게 풀리면 양하 끝
            self.after_discharge = bool(self.lane and low)
            self.lock_kind = None
        # 다시 내려앉음(같은 차선 다시 잡기). 양하는 내려앉음과 풀림이 같은 1초에 함께 들어오는 일이 많아 풀린 순간은 뺌
        if not locked and pin and self.pin_prev is False and self.locked_prev is False:
            self.after_discharge = False
        if not low:
            self.after_discharge = False
        self.locked_prev, self.pin_prev = locked, pin

        if not low:
            s = self.CARRY_HIGH if locked else self.HIGH
        elif not self.lane and not (locked and self.lock_kind == "선적"):
            s = self.SHIP_LOW if T >= c["ship_t"] else self.LAND_OFF_LANE
        elif locked:
            s = self.LANDED if pin else self.LOAD_LIFT if self.lock_kind == "선적" else self.DISCHARGE_DOWN
        elif self.after_discharge:
            s = self.AFTER_DISCHARGE
        elif pin:
            s = self.LANDED
        elif self.descend_at is not None and t - self.descend_at <= c["descend_hold_sec"]:
            s = self.EMPTY_DOWN
        else:
            s = self.EMPTY_HOVER                                   # 낮게 멈춤: HDS 안 켬(사용자 12/03)
        return self._set(t, s)

    def gantry_moving(self, t):
        return self.gantry_at is not None and t - self.gantry_at <= self.cfg["gantry_hold_sec"]

    def _set(self, t, s):
        if s != self.state:
            self.state, self.since = s, t
        return s

    def snapshot(self, t):
        return {"state": self.state, "name": self.KO[self.state], "since_sec": round(t - (self.since or t), 1),
                "lane": self.lane, "lock_id": self.lock_id, "lock_kind": self.lock_kind,
                "gantry_moving": self.gantry_moving(t)}


# 화면에 크레인 상태·PLC 값을 그리는 카메라(PLC를 쓰는 이벤트)와 잠긴 곳 영어 이름(Camera.draw, 글꼴이 한글을 못 그림)
PLC_HUD_EVENTS = (YT_HEAD_CRUSH_EVENT, YT_ZONE_PERSON_EVENT, CONE_NG_EVENT, EARLY_DEPART_EVENT)

LOCK_KIND_EN = {"선적": "LOAD", "선적 운반": "LOAD CARRY", "양하": "DISCHARGE"}


class PlcCpsPoller(PeriodicWorker):
    thread_name = "plc-cps"

    def __init__(self, cfg):
        self.url = str(cfg["url"]).strip()
        self.interval = max(0.2, float(cfg["interval_sec"]))
        self.timeout = max(0.5, float(cfg["timeout_sec"]))
        self._failures = 0
        self._last = None
        self._usable = None   # (PLC를 판정에 씀, 차선을 판정에 씀). 바뀔 때만 로그
        self.crane = CraneState(SYS_CFG["crane_state"])
        self._gantry = False
        self.start()

    def _fetch(self):
        response = requests.get(self.url, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()  # 문서의 StandardResponse가 아니라 값들만 담긴 dict가 옵니다(lane, hoist_pos, ...)
        if not isinstance(data, dict):
            raise ValueError(f"JSON 객체가 아닙니다: {str(data)[:200]}")
        return data

    def on_start(self):
        logger.info(f"[PLC_CPS] 수신 시작 url={self.url} interval={self.interval:g}s")

    def tick(self):
        try:
            data = self._fetch()
        except Exception as e:
            comm_stat("plc_cps", "failed")
            self._failures += 1
            if self._failures == 1:
                logger.warning(f"[PLC_CPS] 수신 실패(다시 될 때까지 남기지 않음): {e}")
        else:
            comm_stat("plc_cps", "ok")
            if self._failures:
                logger.info(f"[PLC_CPS] 수신 다시 됨 (연속 실패 {self._failures}회 뒤)")
                self._failures = 0
            plc_cps_ingest(data, time.monotonic())
            # 시각(*_at)만 바뀐 응답은 남기지 않습니다(주기적으로 보내면 매초 한 줄이 됨). 끊김은 아래 판정 사용 로그로 봅니다.
            values = {k: v for k, v in data.items() if not k.endswith("_at")}
            if values != self._last:
                self._last = values
                if all(v is None for v in data.values()):
                    logger.info("[PLC_CPS] 데이터 없음 (모든 값 null: CPS·PLC가 아직 보내지 않음)")
                else:
                    logger.info("[PLC_CPS] " + " ".join(f"{k}={v}" for k, v in data.items()))
        state = plc_cps_now()
        usable = (state["plc"] is not None, state["lane"] is not None)
        if usable != self._usable:
            self._usable = usable
            logger.info("[PLC_CPS] 판정에 씀: " + ", ".join(
                f"{name} {'예' if ok else '아니오(' + state['why'][key] + ')'}"
                for (key, name), ok in zip((("plc", "PLC"), ("lane", "차선")), usable)))
        self._update_crane(state["plc"])

    def _update_crane(self, plc):
        """크레인 상태를 갱신하고 PLC_CPS_LATEST["crane"]에 넣습니다(통째로 바꿔 넣어 읽는 쪽은 잠금 없이 읽음)."""
        crane, now = self.crane, time.monotonic()
        prev, prev_since = crane.state, crane.since
        s = crane.update(now, plc)
        PLC_CPS_LATEST["crane"] = crane.snapshot(now)
        if s != prev:
            took = f"{now - prev_since:.0f}초 뒤" if prev_since is not None else "처음"
            what = ("PLC 없음" if plc is None else
                    f"T={plc['trolley_pos']} H={plc['hoist_pos']} 잠김 {plc['spreader_twistLock']} "
                    f"착지 {plc['spreader_landPin']} 차선 {crane.lane or '-'} 잠금 #{crane.lock_id} {crane.lock_kind or ''}")
            logger.info(f"[CRANE] {crane.KO[prev]} → {crane.KO[s]} ({took}) {what}".rstrip())
        gantry = crane.gantry_moving(now)
        if gantry != self._gantry:
            self._gantry = gantry
            logger.info(f"[CRANE] 갠트리 이동 {'시작' if gantry else '끝'}")


# ============================================================================
# § [6/20] container_ocr — 컨테이너 번호 OCR  (나중 파일: port_cctv/container_ocr.py)
# § 담은 것: ISO 6346 번호 검사, OCR 읽기(ContainerOcrReader)·투표, OCR 예약(request_container_ocr)
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc)만
# ============================================================================
# ---------- 컨테이너 표기 형식 검사 (ISO 6346) ----------
_ISO6346_LETTER_VALUES = {}

_v = 10
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    if _v % 11 == 0:
        _v += 1
    _ISO6346_LETTER_VALUES[_c] = _v
    _v += 1
del _v, _c

_ISO6346_LENGTH_CODES = set("12345ABCDEFGHKMNP") | {"L"}  # L(45ft)은 1995년판 코드지만 아직 쓰입니다

_ISO6346_HEIGHT_CODES = set("02456789") | set("CDEFLMNPRSTU")

_ISO6346_TYPE_BASE = (["G0", "G1", "G2", "G3", "V0", "V2", "V4", "R0", "R1", "R2", "R3",
                       "H0", "H1", "H2", "H5", "H6", "U0", "U1", "U2", "U3", "U4", "U5",
                       "B0", "B1", "B3", "B4", "B5", "B6", "P0", "P1", "P2", "P3", "P4", "P5",
                       "S0", "S1", "S2"] + ["T%d" % i for i in range(10)])

_ISO6346_ALT = dict(zip("0123456789", "ABDGJMVWXY"))  # 강도 낮춘 컨테이너의 4번째 글자

_ISO6346_TYPE_CODES = set(_ISO6346_TYPE_BASE) | {t[0] + _ISO6346_ALT[t[1]] for t in _ISO6346_TYPE_BASE}

# 확장 코드: 공개 코드표에는 없지만 탱크 컨테이너에 쓰여 인정하는 K 계열(결과에 표시)
CONTAINER_EXTENSION_TYPE_CODES = frozenset("K%d" % i for i in range(10))


def container_number_ok(s):
    """컨테이너 번호 형식 검사: 영문 4자(4번째 U/J/Z) + 숫자 7자, 체크디지트 일치."""
    if len(s) != 11 or not container_owner_ok(s[:4]) or not (s[4:].isascii() and s[4:].isdigit()):
        return False
    total = sum((_ISO6346_LETTER_VALUES[ch] if ch.isalpha() else int(ch)) * (2 ** i) for i, ch in enumerate(s[:10]))
    return total % 11 % 10 == int(s[10])


def container_owner_ok(s):
    """두 줄 표기 윗줄(소유자 코드) 모양."""
    return len(s) == 4 and s.isascii() and s.isalpha() and s.isupper() and s[3] in "UJZ"


def container_serial_ok(s):
    """두 줄 표기 아랫줄(일련번호 + 체크디지트) 모양."""
    return len(s) == 7 and s.isascii() and s.isdigit()


def container_size_type_ok(s):
    """크기·형식 코드 형식 검사: ISO 6346 코드표 또는 확장 코드."""
    return (len(s) == 4 and s[0] in _ISO6346_LENGTH_CODES and s[1] in _ISO6346_HEIGHT_CODES
            and (s[2:] in _ISO6346_TYPE_CODES or s[2:] in CONTAINER_EXTENSION_TYPE_CODES))


def container_size_type_is_extension(s):
    return container_size_type_ok(s) and s[2:] in CONTAINER_EXTENSION_TYPE_CODES


# ---------- 컨테이너 번호 OCR: 컨테이너 크롭 → 번호 상자 검출 → PP-OCR 48x320 CTC → 형식 검사 → 투표 ----------
class ContainerOcrReader:
    """번호·크기형식 코드 영역 검출(container_ocr_detector.dxnn 0 BIC 컨테이너 번호, 1 TYPE 크기·형식 코드)과
    인식(PP-OCR SVTR_LCNet, CTC). 글자 인식은 CPU(ONNX)가 기본이고, ONNX 파일이 없으면 NPU(dxnn)로 읽습니다.

    규칙:
    1) 상자 크롭 = 학습 크롭과 같은 AABB 내림/올림 + 2px (여백 10%는 세로 표기를 크게 떨어뜨림)
    2) 크롭 높이 >= 1.5 x 폭이면 세로 표기로 보고 90도 반시계 회전
    3) 높이 48 비율 유지, 폭 <= 320, 오른쪽 128 채운 uint8 BGR 48x320. NPU는 그대로, CPU(ONNX)는 /255, (x-0.5)/0.5, CHW
    4) CTC 빔 상위 3개 중 형식 검사를 처음 통과한 것(통과 없으면 인식 실패)"""
    OCR_H, OCR_W = 48, 320
    NUMBER_CLASS, SIZE_TYPE_CLASS = 0, 1  # container_ocr_detector.dxnn: 0 BIC(컨테이너 번호), 1 TYPE(크기·형식 코드)

    def __init__(self, cfg):
        self.cfg = cfg
        # 번호 영역 모델·출력 형식·엔진 수·점수 기준은 models·model_output_formats·model_engine_pool_sizes·
        # model_confidences의 CONTAINER_OCR_DET
        self.det = NpuModel(resolve_model_path(SYS_CFG["models"]["CONTAINER_OCR_DET"]),
                            output_format=get_model_output_format("CONTAINER_OCR_DET"),
                            pool_size=get_model_engine_pool_size("CONTAINER_OCR_DET"))
        apply_class_confidences(self.det, "CONTAINER_OCR_DET")
        count = self.det.raw_num_classes()
        if count is not None and count != len(CONTAINER_OCR_DET_CLASS_NAMES):
            raise RuntimeError(f"번호 영역 모델 {os.path.basename(str(self.det.engine_path))}(클래스 {count}개)이 "
                               f"BIC·TYPE 2클래스 모델이 아닙니다. models.CONTAINER_OCR_DET을 "
                               f"container_ocr_detector.dxnn으로 바꾸세요.")
        with open(resolve_model_path(cfg["ocr_dict"]), encoding="utf-8") as f:
            self.chars = ["blank"] + [line.rstrip("\n") for line in f]
        self.ocr_npu = self.ocr_cpu = None
        npu_path = resolve_model_path(cfg.get("ocr_npu_model"))
        cpu_path = resolve_model_path(cfg.get("ocr_cpu_model"))
        if cpu_path and os.path.exists(cpu_path):
            import onnxruntime as ort
            options = ort.SessionOptions()
            options.intra_op_num_threads = max(1, int(cfg.get("ocr_cpu_threads", 2)))
            options.inter_op_num_threads = 1
            options.add_session_config_entry("session.set_denormal_as_zero", "1")
            self.ocr_cpu = ort.InferenceSession(cpu_path, options, providers=["CPUExecutionProvider"])
            self._cpu_input = self.ocr_cpu.get_inputs()[0].name
        elif npu_path and os.path.exists(npu_path):
            self.ocr_npu = InferenceEngine(npu_path)
        else:
            raise RuntimeError("컨테이너 OCR 모델(cpu/npu)을 찾지 못했습니다.")
        self.ocr_name = ("cpu " + os.path.basename(cpu_path)) if self.ocr_cpu else ("npu " + os.path.basename(npu_path))
        logger.info(f"[CONTAINER_OCR] 모델 로드: det={os.path.basename(str(self.det.engine_path))} ocr={self.ocr_name}")

    def ocr_input(self, piece):
        if piece.shape[0] >= 1.5 * piece.shape[1]:
            piece = cv2.rotate(piece, cv2.ROTATE_90_COUNTERCLOCKWISE)
        h, w = piece.shape[:2]
        resized_w = min(self.OCR_W, int(math.ceil(self.OCR_H * w / float(h))))
        canvas = np.full((self.OCR_H, self.OCR_W, 3), 128, np.uint8)
        canvas[:, :resized_w] = cv2.resize(piece, (resized_w, self.OCR_H))
        return canvas

    def recognize(self, piece):
        x = np.ascontiguousarray(self.ocr_input(piece))
        if self.ocr_npu is not None:
            prob = self.ocr_npu.run([x])[0]
        else:
            xf = ((x.astype(np.float32) / 255.0 - 0.5) / 0.5).transpose(2, 0, 1)[None]
            prob = self.ocr_cpu.run(None, {self._cpu_input: xf})[0]
        return self._beam_topk(np.asarray(prob, np.float64).reshape(-1, len(self.chars)))

    def _beam_topk(self, prob, k=3, beam=10, topc=5, min_p=1e-4):
        """CTC prefix beam search 상위 k개 [(문자열, 글자당 기하평균 확률)]."""
        beams = {"": (1.0, 0.0)}  # 접두어 -> (공백으로 끝난 확률, 글자로 끝난 확률)
        for row in prob:
            cand = [int(c) for c in np.argsort(row)[::-1][:topc] if c != 0 and row[c] >= min_p]
            nxt = {}

            def add(key, pb, pn):
                ob, on = nxt.get(key, (0.0, 0.0))
                nxt[key] = (ob + pb, on + pn)
            for prefix, (pb, pn) in beams.items():
                add(prefix, (pb + pn) * row[0], 0.0)
                last = prefix[-1] if prefix else None
                for c in cand:
                    ch, p = self.chars[c], row[c]
                    if ch == last:
                        add(prefix, 0.0, pn * p)
                        add(prefix + ch, 0.0, pb * p)
                    else:
                        add(prefix + ch, 0.0, (pb + pn) * p)
            beams = dict(sorted(nxt.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:beam])
        out = sorted(((t, v[0] + v[1]) for t, v in beams.items() if t), key=lambda kv: -kv[1])[:k]
        return [(t, float(p ** (1.0 / max(1, len(t))))) for t, p in out]

    def read_image(self, image):
        """컨테이너 크롭 한 장 → {'numbers': [...], 'size_types': [...], 'boxes': [...]} (형식 통과한 것만)."""
        h, w = image.shape[:2]
        dets = self.det.infer(image)  # 점수 기준 model_confidences.CONTAINER_OCR_DET의 BIC·TYPE
        boxes = []
        for d in dets:
            x1, y1, x2, y2 = (float(v) for v in d[:4])
            cx1, cy1 = max(0, math.floor(x1) - 2), max(0, math.floor(y1) - 2)
            cx2, cy2 = min(w, math.ceil(x2) + 2), min(h, math.ceil(y2) + 2)
            if cx2 - cx1 < 4 or cy2 - cy1 < 4:
                continue
            boxes.append({"cls": int(d[5]), "box": [x1, y1, x2, y2], "conf": round(float(d[4]), 4),
                          "cands": self.recognize(image[cy1:cy2, cx1:cx2])})
        numbers, number_conf, used = [], {}, set()
        bic = sorted([i for i, b in enumerate(boxes) if b["cls"] == self.NUMBER_CLASS], key=lambda i: -boxes[i]["conf"])
        # 두 줄 표기: 소유자 코드 4자로 읽힌 상자 바로 아래의 7자 상자를 이어 붙인 뒤 체크디지트
        for i in bic:
            u = boxes[i]
            if i in used or not u["cands"] or not container_owner_ok(u["cands"][0][0]):
                continue
            below = [j for j in bic if j != i and j not in used and self._is_below(u["box"], boxes[j]["box"])]
            for j in sorted(below, key=lambda j: boxes[j]["box"][1] - u["box"][3]):
                combos = sorted(((a + b, pa * pb) for a, pa in u["cands"] for b, pb in boxes[j]["cands"]
                                 if container_owner_ok(a) and container_serial_ok(b)), key=lambda c: -c[1])[:3]
                hit = next((c for c in combos if container_number_ok(c[0])), None)
                if hit:
                    numbers.append(hit[0])
                    number_conf[hit[0]] = max(number_conf.get(hit[0], 0.0), hit[1] ** 0.5)
                    used.update((i, j))
                    break
        for i in bic:
            if i not in used:
                hit = next(((t, p) for t, p in boxes[i]["cands"] if container_number_ok(t)), None)
                if hit:
                    numbers.append(hit[0])
                    number_conf[hit[0]] = max(number_conf.get(hit[0], 0.0), hit[1])
        size_types = [hit for hit in (next((t for t, _ in b["cands"] if container_size_type_ok(t)), None)
                                      for b in boxes if b["cls"] == self.SIZE_TYPE_CLASS) if hit]
        return {"numbers": numbers, "number_conf": {k: round(v, 4) for k, v in number_conf.items()},
                "size_types": size_types,
                "boxes": [{"cls": b["cls"], "box": [round(v, 1) for v in b["box"]], "conf": b["conf"],
                           "cands": [[t, round(p, 4)] for t, p in b["cands"]]} for b in boxes]}

    @staticmethod
    def _is_below(u, l):
        """l 상자가 u 상자 바로 아래(두 줄 표기 짝): 윗변이 u 높이 절반보다 아래, 간격 1.5배 높이 이내, 가로로 겹침."""
        uh = u[3] - u[1]
        return l[1] >= u[1] + 0.5 * uh and (l[1] - u[3]) <= 1.5 * uh and min(u[2], l[2]) - max(u[0], l[0]) > 0


def finalize_container_number(frame_reads, min_votes=3):
    """프레임마다 형식 통과한 번호를 모아 투표합니다.
    1위가 min_votes표 이상이고 2위의 2배 이상이면 '확정', 표가 있으면 '불확실', 없으면 '인식 실패'.
    표가 같으면 인식 확률(글자당 기하평균) 합이 큰 번호를 앞에 둡니다(불확실이어도 대표 번호가 그럴듯하도록)."""
    counts, conf = Counter(), Counter()
    for r in frame_reads:
        for n in set(r["numbers"]):
            counts[n] += 1
            conf[n] += float((r.get("number_conf") or {}).get(n, 0.0))
    votes = sorted(counts.items(), key=lambda kv: (-kv[1], -conf[kv[0]]))
    if votes and votes[0][1] >= min_votes and (len(votes) == 1 or votes[0][1] >= 2 * votes[1][1]):
        status = "확정"
    elif votes:
        status = "불확실"
    else:
        status = "인식 실패"
    codes = Counter(c for r in frame_reads for c in set(r["size_types"])).most_common()
    code = codes[0][0] if codes else ""
    return {"number": votes[0][0] if votes else "", "status": status, "votes": votes[:5],
            "size_type": code, "size_type_extension": bool(code) and container_size_type_is_extension(code),
            "size_type_votes": codes[:3]}


CONTAINER_OCR_READER = None

CONTAINER_OCR_ERROR = None

CONTAINER_OCR_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="container-ocr")


def get_container_ocr_reader():
    global CONTAINER_OCR_READER, CONTAINER_OCR_ERROR
    if CONTAINER_OCR_READER is None and CONTAINER_OCR_ERROR is None:
        try:
            CONTAINER_OCR_READER = ContainerOcrReader(SYS_CFG["container_ocr"])
        except Exception as e:
            CONTAINER_OCR_ERROR = str(e)
            logger.error(f"[CONTAINER_OCR] 초기화 실패 → 컨테이너 번호 인식을 끕니다: {e}")
    return CONTAINER_OCR_READER


def request_container_ocr(cam, event_id, event_name, frames):
    """NG 이벤트의 컨테이너 크롭들로 번호 인식을 예약합니다(카메라 스레드를 막지 않음).
    반환 (결과 폴더, Future). Future는 끝나면 run_container_ocr 결과(실패하면 None)이고, 관제 사진 전송이 기다립니다.
    OCR이 꺼져 있거나 크롭이 없으면 (None, None)."""
    if not SYS_CFG["container_ocr"]["enabled"] or not frames:
        return None, None
    out_dir = os.path.join(EVENT_ROOT_DIR, "events", cam.ip, "container_ocr", str(event_name), str(event_id))
    meta = {"event_id": event_id, "event_name": event_name, "cam_id": cam.cam_id, "ip": cam.ip}
    return out_dir, CONTAINER_OCR_POOL.submit(_run_container_ocr_safe, out_dir, meta, frames)


def request_group_container_ocr(group_name, session, frames):
    """착지(정차) OCR(ocr_on "LANDED"): 이벤트 없이 묶음 세션마다 한 번 읽습니다(관제로 보내지 않음).
    결과는 events/cone_group/<그룹>/container_ocr/LANDED/<세션 id>/container_ocr.json. 반환은 request_container_ocr와 같습니다."""
    if not SYS_CFG["container_ocr"]["enabled"] or not frames:
        return None, None
    sid = f"{now_kst().strftime('%Y%m%dT%H%M%S')}_{safe_id_part(group_name)}_s{session}"
    out_dir = os.path.join(EVENT_ROOT_DIR, "events", "cone_group", safe_id_part(group_name), "container_ocr", "LANDED", sid)
    meta = {"event_id": sid, "event_name": "LANDED", "cam_id": "-", "ip": str(group_name), "session": session}
    return out_dir, CONTAINER_OCR_POOL.submit(_run_container_ocr_safe, out_dir, meta, frames)


def _run_container_ocr_safe(out_dir, meta, frames):
    try:
        return run_container_ocr(out_dir, meta, frames)
    except Exception as e:
        logger.error(f"[CONTAINER_OCR] 처리 실패 event_id={meta.get('event_id')} | {e}\n{traceback.format_exc()}")
        return None


def container_ocr_api_fields(ocr_future, wait_sec):
    """콘 NG 사진의 detectedObjects(JSON)에 더할 컨테이너 번호. API는 바꾸지 않고 이 JSON에만 넣습니다(관제 요청).
    containerNo: 번호(못 읽으면 ""), containerSizeType: 크기·형식 코드(예: 45G1),
    ocrStatus: 확정 / 불확실 / 인식 실패(finalize_container_number), 시간초과(wait_sec 안에 못 읽음), 처리 실패."""
    try:
        result = ocr_future.result(timeout=max(0.0, float(wait_sec)))
    except concurrent.futures.TimeoutError:
        return {"containerNo": "", "containerSizeType": "", "ocrStatus": "시간초과"}
    except Exception:
        result = None
    final = (result or {}).get("final")
    if not final:
        return {"containerNo": "", "containerSizeType": "", "ocrStatus": "처리 실패"}
    return {"containerNo": str(final.get("number") or ""), "containerSizeType": str(final.get("size_type") or ""),
            "ocrStatus": str(final.get("status") or "")}


def run_container_ocr(out_dir, meta, frames):
    cfg = SYS_CFG["container_ocr"]
    reader = get_container_ocr_reader()
    if reader is None:
        return None
    started = time.monotonic()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, f in enumerate(frames):
        name = f"crop_{i:02d}_{f['cam']}.jpg".replace(":", "_")
        cv2.imwrite(str(out_dir / name), f["crop"], [cv2.IMWRITE_JPEG_QUALITY, 95])
        r = reader.read_image(f["crop"])
        r.update({"file": name, "cam": f["cam"], "t": f["t"], "container_box": f["box"], "crop_offset": f["offset"]})
        rows.append(r)
    final = finalize_container_number(rows, int(cfg["min_votes"]))
    # 번호를 읽은 카메라(증거): 대표 번호를 읽은 크롭이 가장 많은 카메라와 그중 확률이 가장 높은 크롭
    hits = [r for r in rows if final["number"] and final["number"] in r["numbers"]]
    by_cam = Counter(r["cam"] for r in hits).most_common()
    final["ocr_cam"] = by_cam[0][0] if by_cam else ""
    best = max((r for r in hits if r["cam"] == final["ocr_cam"]),
               key=lambda r: float((r.get("number_conf") or {}).get(final["number"], 0.0)), default=None)
    final["ocr_file"] = best["file"] if best else ""
    result = dict(meta, created_at=now_kst().isoformat(), final=final, frames=rows,
                  models={"det_model": os.path.basename(reader.det.engine_path), "ocr_model": reader.ocr_name},
                  elapsed_sec=round(time.monotonic() - started, 3))
    tmp = out_dir / ".container_ocr.tmp"
    tmp.write_text(json.dumps(to_json_safe(result), ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(out_dir / "container_ocr.json")

    # 이벤트 단위 누적표 (엑셀에서 바로 열도록 UTF-8 BOM)
    csv_path = Path(LOG_DIR) / str(cfg["result_csv"])
    new_file = not csv_path.exists()
    with open(csv_path, "a", encoding="utf-8-sig" if new_file else "utf-8", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["created_at", "event_id", "event_name", "cam_id", "ip", "number", "status", "votes",
                             "size_type", "size_type_extension", "frames", "elapsed_sec", "dir"])
        writer.writerow([result["created_at"], meta["event_id"], meta["event_name"], meta["cam_id"], meta["ip"],
                         final["number"], final["status"], " ".join(f"{n}:{c}" for n, c in final["votes"]),
                         final["size_type"], final["size_type_extension"], len(rows), result["elapsed_sec"], str(out_dir)])
    logger.info(f"[CONTAINER_OCR] event_id={meta['event_id']} 번호='{final['number']}'({final['status']}, "
                f"표 {final['votes'][:3]}) 크기·형식='{final['size_type']}' 읽은 카메라={final['ocr_cam'] or '-'} frames={len(rows)} "
                f"elapsed={result['elapsed_sec']}s dir={out_dir}")
    return result


# ============================================================================
# § [7/20] receiver_io — 관제·현장 출력  (나중 파일: port_cctv/receiver_io.py)
# § 담은 것: 관제 주소·전송 여부·끄는 시간, 관제 전송 대기열(SQLite), 현장 스피커(SIP), CPS 캐빈 알람, 관제 파일 전송
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr)만
# ============================================================================
def receiver_url(config_key):
    suffixes = {"event_api": "/img", "video_api": "/video", "roi_snapshot": "/roi/img", "health_check": "/health"}
    base = str(SYS_CFG["receiver"]["base_url"] or "").strip().rstrip("/")
    return base + suffixes[config_key] if base else ""


def receiver_camera_allowed(cctv_id):
    ids = SYS_CFG["receiver"]["cctv_ids"]
    return isinstance(ids, list) and str(cctv_id) in {str(value) for value in ids}


def receiver_send_enabled(cctv_id=None):
    config = SYS_CFG["receiver"]
    if config["enabled"] is not True or not str(SYS_CFG["crane_id"] or "").strip():
        return False
    if cctv_id is None:
        return isinstance(config["cctv_ids"], list) and bool(config["cctv_ids"])
    return receiver_camera_allowed(cctv_id)


def receiver_collected_at(event_ts):
    """이미지와 영상에 같은 검출 시각을 KST ISO 문자열로 전달합니다."""
    value = datetime.datetime.fromisoformat(str(event_ts).replace("Z", "+00:00"))
    kst = pytz.timezone("Asia/Seoul")
    value = kst.localize(value) if value.tzinfo is None else value.astimezone(kst)
    return value.replace(tzinfo=None).isoformat(timespec="milliseconds")


def receiver_event_type(event_name, configured=None):
    """관제 이벤트 번호(event_config.<이벤트>.api_event_type). 카메라별 설정 값(configured)이 있으면 그것입니다."""
    if configured is None:
        configured = SYS_CFG["event_config"].get(event_name, {}).get("api_event_type")
    return int(configured) if configured is not None else None


def local_db_exec(table_sql, sql, args=()):
    """단말 SQLite(SEND_QUEUE_DB) 한 문장: 표가 없으면 table_sql로 만들고 실행 → SELECT면 줄 목록, 아니면 (lastrowid, rowcount).
    DB 오류는 부른 쪽으로 올립니다."""
    with SEND_QUEUE_LOCK:
        conn = sqlite3.connect(SEND_QUEUE_DB, timeout=5)
        try:
            with conn:
                conn.execute(table_sql)
                cur = conn.execute(sql, args)
                return cur.fetchall() if sql.lstrip().upper().startswith("SELECT") else (cur.lastrowid, cur.rowcount)
        finally:
            conn.close()


def send_queue_exec(sql, args=()):
    """대기열 DB 한 문장(SELECT면 줄 목록, 아니면 (lastrowid, rowcount)). 꺼져 있거나 DB 오류면 None: 대기열 없이 예전처럼 한 번 보냅니다."""
    if not SYS_CFG["send_queue"].get("enabled", True):
        return None
    try:
        return local_db_exec("CREATE TABLE IF NOT EXISTS send_queue (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at REAL, "
                             "kind TEXT, file_path TEXT, config_key TEXT, event_meta TEXT, extra_fields TEXT, status TEXT, "
                             "attempts INTEGER DEFAULT 0, last_try REAL, last_error TEXT)", sql, args)
    except Exception as error:
        logger.warning(f"[SEND QUEUE] DB 오류(이번 건은 대기열 없이 보냄): {error}")
        return None


def send_queue_outcome(response=None, error=None):
    """보내기 결과 → done(지움) / pending(다시 보냄) / held(다시 안 보냄, 업무상 거절) / expired(파일 없음)."""
    if response is not None:
        if receiver_response_ok(response):
            return "done"
        return "pending" if response.status_code >= 500 or response.status_code in (408, 429) else "held"
    if isinstance(error, requests.exceptions.ReadTimeout):
        return "pending" if SYS_CFG["send_queue"].get("retry_read_timeout", True) else "held"
    if isinstance(error, requests.exceptions.RequestException):
        return "pending"   # 연결 실패·연결 시간 초과 등: 관제가 못 받음
    return "expired" if isinstance(error, FileNotFoundError) else "held"


def send_queue_finish(queue_id, outcome, reason=""):
    if queue_id is None:
        return
    if outcome == "done":
        send_queue_exec("DELETE FROM send_queue WHERE id=?", (queue_id,))
    else:
        cap = int(SYS_CFG["send_queue"].get("max_attempts", 10) or 0)
        send_queue_exec("UPDATE send_queue SET status=CASE WHEN ?='pending' AND ?>0 AND attempts+1>=? THEN 'held' ELSE ? END, "
                        "attempts=attempts+1, last_try=?, last_error=? WHERE id=?",
                        (outcome, cap, cap, outcome, time.time(), str(reason)[:500], queue_id))


def send_queue_recover(retention_days):
    """앱을 켤 때: 보내던 중 꺼진 건(sending)을 다시 pending으로, 보관 기간이 지난 held·expired 줄은 지우고 남은 건수를 적습니다."""
    send_queue_exec("UPDATE send_queue SET status='pending' WHERE status='sending'")
    if retention_days and retention_days > 0:
        send_queue_exec("DELETE FROM send_queue WHERE status IN ('held', 'expired') AND created_at < ?",
                        (time.time() - float(retention_days) * 86400.0,))
    rows = send_queue_exec("SELECT status, COUNT(*) FROM send_queue GROUP BY status")
    if rows:
        logger.info(f"[SEND QUEUE] 관제 전송 대기열 {SEND_QUEUE_DB}: {dict(rows)} (pending은 헬스체크 성공 때 다시 보냄)")


def send_queue_kick():
    """헬스체크가 성공할 때 부릅니다: 다시 보낼 건이 있으면 다시 보내기를 전송 줄(EVENT_SEND_POOL)에 하나만 넣습니다."""
    if SEND_QUEUE_DRAINING.is_set():
        return
    rows = send_queue_exec("SELECT COUNT(*) FROM send_queue WHERE status='pending'")
    if rows and rows[0][0]:
        SEND_QUEUE_DRAINING.set()
        if submit_event_send(_send_queue_drain) is None:
            SEND_QUEUE_DRAINING.clear()


def _send_queue_drain():
    """전송 일꾼(EVENT_SEND_POOL): pending을 drain_batch건까지 다시 보냅니다. 아직 안 해 본 것부터 오래된 순, 그다음 마지막으로
    해 본 지 오래된 순이라 늘 실패하는 한 줄(예: 큰 영상에 504)이 뒤 줄을 막지 않습니다. 다시 실패해 pending으로 남으면(관제가
    아직 안 됨) 거기서 멈추고 다음 헬스체크 성공을 기다립니다. 영상은 관제 activeStreaming이 true일 때만 고릅니다."""
    try:
        batch = max(1, int(SYS_CFG["send_queue"].get("drain_batch", 10)))
        rows = send_queue_exec("SELECT id, kind, file_path, config_key, event_meta, extra_fields FROM send_queue "
                               "WHERE status='pending' AND (kind != 'video' OR ?) ORDER BY COALESCE(last_try, 0), id LIMIT ?",
                               (RECEIVER_ACTIVE_STREAMING["on"] is True, batch)) or []
        sent = failed = 0
        for queue_id, kind, path, config_key, meta, extra in rows:
            claimed = send_queue_exec("UPDATE send_queue SET status='sending' WHERE id=? AND status='pending'", (queue_id,))
            if not claimed or claimed[1] != 1:
                continue
            if _send_receiver_file(path, kind, config_key, json.loads(meta), json.loads(extra), queue_id=queue_id):
                sent += 1
                continue
            failed += 1
            still = send_queue_exec("SELECT status FROM send_queue WHERE id=?", (queue_id,))
            if still and still[0][0] == "pending":
                break
        left = send_queue_exec("SELECT COUNT(*) FROM send_queue WHERE status='pending'")
        if sent or failed:
            logger.info(f"[SEND QUEUE] 다시 보냄 성공 {sent}건, 실패 {failed}건, 남은 pending {left[0][0] if left else '?'}건")
    except Exception as error:
        logger.error(f"[SEND QUEUE] 다시 보내기 오류: {error}")
    finally:
        SEND_QUEUE_DRAINING.clear()


def receiver_response_ok(response):
    if not 200 <= response.status_code < 300:
        return False
    try:
        payload = response.json()
        return isinstance(payload, dict) and payload.get("success") is True
    except (ValueError, TypeError):
        return False


# cameras.json 카메라별 receiver_event_status {이벤트 이름: false}로 사람이 끈 이벤트: 판정·녹화는 그대로 하고
# 관제 전송(사진·영상)만 막습니다. 관제가 헬스체크 activeSettings(eventStatus)로 끈 이벤트는 반대로 현장 알람(스피커·CPS
# 캐빈)만 끄고 판정·저장·관제 전송은 합니다(receiver_alarm_off, 11/30 사용자 결정. 11/26에는 관제 전송만 막았음).
# {str(cctv_id): {이벤트 이름: bool}} — Camera가 설정을 읽을 때마다 채웁니다.
RECEIVER_EVENT_STATUS_BY_CAM = {}


def receiver_alarm_off(api_event_type):
    """관제 activeSettings에서 eventStatus false인 이벤트(관제 이벤트 번호)면 True: 현장 알람을 내지 않습니다."""
    return api_event_type is not None and \
        RECEIVER_ACTIVE_SETTINGS.get(RECEIVER_EVENT_NAMES.get(int(api_event_type))) is False


def receiver_event_send_allowed(cctv_id, event_name):
    flags = RECEIVER_EVENT_STATUS_BY_CAM.get(str(cctv_id))
    return not (isinstance(flags, dict) and flags.get(event_name) is False)


# cameras.json 카메라별 receiver_event_off_hours {이벤트 이름: ["17:30", "08:00"]}(시작, 끝): 이 시간대에 난 이벤트는
# 판정·녹화는 그대로 하고 관제 전송(사진·영상)만 막습니다. 시작 시각부터 끝 시각 직전까지이고, 시작이 끝보다
# 늦으면 자정을 넘깁니다(17:30~다음 날 08:00). 보내는 시각이 아니라 이벤트 시각(KST)으로 봅니다. 이 값이 없는 이벤트는
# 항상 보냅니다. 마법사는 RECEIVER_OFF_HOURS_DEFAULT에 있는 이벤트를 고른 카메라에 그 기본값을 적습니다(지금은 없음).
RECEIVER_OFF_HOURS_DEFAULT = {}

# {str(cctv_id): {이벤트 이름: (시작 분, 끝 분)}} — Camera가 설정을 읽을 때마다 채웁니다.
RECEIVER_OFF_HOURS_BY_CAM = {}


def _clock_minutes(text):
    """"17:30" → 자정부터 센 분(1050)."""
    hour, minute = (int(part) for part in str(text).split(":"))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"{text!r}은 00:00~23:59 밖")
    return hour * 60 + minute


def wizard_receiver_off_hours(events, old_hours):
    """마법사가 cameras.json에 적을 receiver_event_off_hours: 고른 이벤트 중 기본값이 있는 것에 기본값을 적고,
    전에 적어 둔 값이 있으면 그 값을 둡니다. 고르지 않은 이벤트 것은 뺍니다."""
    hours = {name: list(value) for name, value in RECEIVER_OFF_HOURS_DEFAULT.items() if name in events}
    if isinstance(old_hours, dict):
        hours.update({name: value for name, value in old_hours.items() if name in events})
    return hours


def parse_receiver_off_hours(conf, label):
    """카메라 설정의 receiver_event_off_hours를 {이벤트 이름: (시작 분, 끝 분)}으로 바꿉니다. 잘못 적은 값은 경고하고
    뺍니다(그 이벤트는 항상 보냄)."""
    parsed = {}
    for name, value in ((conf or {}).get("receiver_event_off_hours") or {}).items():
        try:
            start, end = (_clock_minutes(text) for text in value)
        except (TypeError, ValueError) as error:
            logger.warning(f"[{label}] receiver_event_off_hours.{name} 값 {value!r}을 읽지 못해 관제 전송을 끄지 않습니다"
                           f'(["17:30", "08:00"]처럼 적으세요): {error}')
            continue
        parsed[name] = (start, end)
    return parsed


def receiver_event_off_hours(cctv_id, event_name, when):
    """when(datetime, KST)이 그 카메라·이벤트의 관제 전송 꺼짐 시간대 안이면 True."""
    window = (RECEIVER_OFF_HOURS_BY_CAM.get(str(cctv_id)) or {}).get(event_name)
    if not window:
        return False
    start, end = window
    minute = when.hour * 60 + when.minute
    if start <= end:
        return start <= minute < end
    return minute >= start or minute < end


# 현장 IP 스피커 방송. cameras.json 카메라별 ip_speaker(스피커 주소, 예 "172.16.45.97")와 sound(경고 음성 파일 이름,
# 예 "03_cone_departure.wav". 프로젝트의 sounds 폴더에서 찾습니다. ffmpeg이 읽는 형식이면 wav·mp3·mp4 등 모두, 절대 경로를
# 적으면 그 파일)가 둘 다 적혀 있으면 그 스피커로 음성을 한 번 냅니다. 하나라도 "none"(기본값, 마법사가 적음)이면
# 방송 없이 이벤트만 냅니다.
# 방송은 같은 카메라의 speaker_enable이 true일 때만 합니다(기본값 false, 마법사가 false로 적음).
# 주소와 음성을 적어 둔 채로 speaker_enable만 바꿔 방송을 켜고 끕니다(cameras.json만 고치면 앱을 다시 켜지 않아도 됨).
# 언제 내나:
#   - 콘 NG·해측·YT 헤드압착·YT 사람 진입(12/02)·안전모·조끼 미착용(SITE_SOUND_DETECT_EVENTS): 판정 순간. 관제 전송·회선과 상관없이 현장에 바로 알립니다.
#     PCTC는 이벤트마다 스피커가 달라(콘 = 육측, 해측 = 해측, 헤드압착 = 헤드압착 스피커) 그 이벤트 카메라에 그 스피커를 적습니다.
# shortcut: 음성은 카메라마다 하나라, 한 카메라에 위 이벤트를 둘 이상 켜면 같은 음성이 납니다. 그런 카메라가 생기면 이벤트별 음성으로.
# 스피커(Inter-M IP-1015HS)에는 계정·교환기 없이 SIP 전화를 직접 걸어(sip:<주소>) 음성을 G.711(PCMU) RTP로 보냅니다.
# 스피커 SIP 계정을 가려야 하면 ip_speaker를 "97@172.16.45.97"처럼 적습니다.
SITE_SOUND_NONE = "none"

SITE_SOUND_DIR = os.path.join(PROJECT_ROOT, "sounds")   # 경고 음성 파일 폴더(깃에 같이 올라감)

SITE_SOUND_MAX_SEC = 60.0     # 방송 한 번(반복 포함)의 최대 길이(초). 더 길면 여기서 끊습니다.

SITE_SOUND_REPEAT = 3         # 방송 한 번에 음성을 이만큼 이어서 틉니다(12/01 사용자: 모든 알람 3번씩). 전화는 한 통.

                              # 관제가 이벤트별 soundNum을 주면 그 값을 씁니다(site_sound_repeat, 12/10). 0이면 방송 안 함(12/11). 이 값은 받기 전 기본값
SITE_SOUND_BY_CAM = {}        # {str(cctv_id): (스피커 주소, 음성 파일)} — Camera가 설정을 읽을 때마다 채웁니다(방송 안 하면 None).

SITE_SOUND_BUSY = {}          # {스피커 주소: 지금 트는 음성 파일(첫 방송을 고르는 중이면 None)} — 방송 중인 스피커

# 스피커 대기열(12/01 사용자: 같이 나면 콘 3번 → PPE 3번). 방송 중에 난 이벤트는 버리지 않고 여기 두었다가 앞 방송이 끝나면
# 냅니다. {스피커 주소: [(우선순위, 들어온 시각, 음성, tag, record)]}. 우선순위 0(콘·그 밖)을 1(PPE)보다 먼저, 같으면 먼저 온 것.
# 같은 음성이 이미 나가는 중이거나 대기 중이면 한 번만 냅니다(안전모·조끼가 같이 나도 PPE 음성 한 번).
SITE_SOUND_PENDING = {}

SITE_SOUND_LOW_PRIORITY = (NO_HELMET_EVENT, NO_VEST_EVENT)

SITE_SOUND_GATHER_SEC = 0.5     # 첫 방송이 PPE뿐이면 이만큼 기다려, 같이 난 콘이 있으면 콘부터 냅니다

SITE_SOUND_MAX_WAIT_SEC = 60.0  # 앞 방송을 이보다 오래 기다린 방송은 늦은 알람이라 내지 않습니다

# 스피커가 다른 단말 방송 중(SIP 486 Busy, 4호기 248은 언더·탑이 같이 씀)이면 버리지 않고 대기열 맨 앞에 두었다가 이만큼 쉬고
# 다시 겁니다(SITE_SOUND_MAX_WAIT_SEC까지, 12/09 사용자 "겹칠때면 큐에 잡아서 순차재생"). 한 방송은 약 12초입니다.
SITE_SOUND_BUSY_RETRY_SEC = 2.0

SITE_SOUND_LOCK = threading.Lock()

SITE_SOUND_ACTIVE = {}          # {스피커 주소: 통화 끊기(BYE) 함수} — 지금 통화 중인 방송. 앱을 끌 때 끊습니다(graceful_shutdown)

# SIP 세션 타이머(RFC 4028, 12/09): 앱이 BYE 없이 죽어도 스피커가 갱신 없는 통화를 만료 약 30초 전에 스스로 끊습니다.
# 120초면 약 88초에 끊겨 최대 방송 길이(SITE_SOUND_MAX_SEC 60초)보다 깁니다. 12/09 현장 SPA-H200 여섯 대(218·219·238·239·
# 248·249)가 모두 받았고, 90초로 걸면 BYE 없이 둔 통화를 60초에 끊었습니다(2호기 228·229는 단말이 안 닿아 못 봄).
SITE_SOUND_SESSION_EXPIRES = 120

SITE_SOUND_CALLS_TABLE = ("CREATE TABLE IF NOT EXISTS site_sound_calls (call_id TEXT PRIMARY KEY, speaker TEXT, pid INTEGER, "
                          "from_h TEXT, to_h TEXT, dialog_uri TEXT, started REAL)")

# 판정 순간에 방송하는 이벤트. 안전모·조끼 미착용은 육측 스피커로 안내합니다(12/01).
SITE_SOUND_DETECT_EVENTS = (CONE_NG_EVENT, SEASIDE_PERSON_EVENT, YT_HEAD_CRUSH_EVENT, YT_ZONE_PERSON_EVENT, NO_HELMET_EVENT,
                            NO_VEST_EVENT,
                            EARLY_DEPART_EVENT)

# 이벤트별 음성(12/01): 한 카메라에 콘 NG와 작업중 트럭출발을 같이 켜면 음성을 나눠야 해서, 카메라 설정 sound_by_event
# {"이벤트": "음성 파일"}에 적은 이벤트는 그 음성을 냅니다(적지 않은 이벤트는 sound). {str(cctv_id): {이벤트: 절대 경로}}
SITE_SOUND_EVENT_BY_CAM = {}

SIP_COMPACT_HEADERS = {"v": "via", "f": "from", "t": "to", "i": "call-id", "m": "contact", "l": "content-length",
                       "c": "content-type"}

# GUI 표출(11/30): 스피커(육측·해측 SIP)와 캐빈실(CPS) 알람의 마지막 상태. 요청 → 성공 응답(또는 실패)까지 바뀝니다.
# {("sip", 스피커 주소) 또는 ("cps", 이벤트 이름): (글자, "wait"·"ok"·"fail", time.monotonic())}. 글꼴이 한글을 못 그려 영어로 씁니다.
SPEAKER_HUD = {}

SPEAKER_HUD_SEC = 10.0   # 마지막 상태를 화면에 두는 시간(초)


def speaker_hud(key, text, state):
    SPEAKER_HUD[key] = (text, state, time.monotonic())


def wizard_site_sound(events, old_conf):
    """마법사가 cameras.json에 적을 speaker_enable·ip_speaker·sound: 방송하는 이벤트(SITE_SOUND_DETECT_EVENTS)를
    고른 카메라에 묻지 않고 false·"none"·"none"으로 적어 둡니다(사람이 나중에 채움). 전에 적어 둔 값은 그대로 둡니다."""
    if not any(name in events for name in SITE_SOUND_DETECT_EVENTS):
        return {}
    old_conf = old_conf or {}
    out = {"speaker_enable": old_conf.get("speaker_enable") is True,
           **{key: old_conf.get(key) or SITE_SOUND_NONE for key in ("ip_speaker", "sound")}}
    by_event = old_conf.get("sound_by_event")
    if isinstance(by_event, dict):
        kept = {name: v for name, v in by_event.items() if name in events}
        if kept:
            out["sound_by_event"] = kept   # 이벤트별 음성(사람이 적은 값)은 고른 이벤트 것만 그대로 둡니다
    return out


def site_sound_conf(conf):
    """카메라 설정의 ip_speaker·sound → (스피커 주소, 음성 파일 절대 경로). speaker_enable이 true가 아니거나, 주소가 없거나
    "none"이면 None(방송 안 함). 공통 sound가 없거나 "none"이어도 sound_by_event에 음성이 있으면 (주소, "")로 두고
    그 이벤트만 방송합니다(play_site_sound)."""
    if (conf or {}).get("speaker_enable") is not True:
        return None
    speaker, sound = (str(conf.get(key) or "").strip() for key in ("ip_speaker", "sound"))
    if not speaker or speaker.lower() == SITE_SOUND_NONE:
        return None
    if not sound or sound.lower() == SITE_SOUND_NONE:
        return (speaker, "") if site_sound_event_conf(conf) else None
    return speaker, sound if os.path.isabs(sound) else os.path.join(SITE_SOUND_DIR, sound)


def site_sound_event_conf(conf):
    """카메라 설정 sound_by_event {이벤트: 음성 파일} → {이벤트: 절대 경로}("none"·빈 값은 뺌)."""
    out = {}
    table = (conf or {}).get("sound_by_event")
    if not isinstance(table, dict):
        if table:
            logger.warning(f"[SITE SOUND] sound_by_event는 이벤트: 음성 파일 모양(dict)이어야 해서 무시합니다: {table!r}")
        return out
    for event, sound in table.items():
        sound = str(sound or "").strip()
        if sound and sound.lower() != SITE_SOUND_NONE:
            out[str(event)] = sound if os.path.isabs(sound) else os.path.join(SITE_SOUND_DIR, sound)
    return out


def sip_parse(data):
    """SIP 메시지 → (첫 줄, {소문자 헤더 이름: 값}, 본문). 줄임 헤더 이름(v·f·t·i·m·l·c)은 긴 이름으로 바꿉니다."""
    head, _, body = data.decode("utf-8", "replace").partition("\r\n\r\n")
    lines = head.split("\r\n")
    headers = {}
    for line in lines[1:]:
        name, _, value = line.partition(":")
        name = name.strip().lower()
        headers.setdefault(SIP_COMPACT_HEADERS.get(name, name), value.strip())
    return lines[0], headers, body


def site_sound_call(speaker, sound, tag, connect_timeout=2.0, repeat=None, volume=None):
    """스피커에 SIP 전화를 걸어 음성 파일을 SITE_SOUND_REPEAT번 이어서 틀고 끊습니다. 방송을 끝까지 보냈으면 True,
    스피커가 통화 중(SIP 486 Busy)이라 거절했으면 None, 그 밖의 실패는 False.
    connect_timeout(성공 응답 200 OK를 기다리는 시간, 현장 요구 2초, 11/30)이 지나면 세션을 끝냅니다(CANCEL, 늦게 온 200 OK는 ACK·BYE)."""
    hud = ("sip", speaker)
    target = speaker[4:] if speaker.lower().startswith("sip:") else speaker
    host, _, port = target.rsplit("@", 1)[-1].partition(":")
    uri = f"sip:{target}"
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    player, recorded = None, False
    try:
        sock.connect((host, int(port or 5060)))
        local_ip, local_port = sock.getsockname()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind((local_ip, 0))
            rtp_port = probe.getsockname()[1]          # ffmpeg이 RTP를 내보낼 우리 쪽 포트
        call_id, from_tag = os.urandom(12).hex(), os.urandom(4).hex()
        from_header = f"<sip:pctc@{local_ip}>;tag={from_tag}"

        def request(method, cseq, request_uri, to_header, branch, body=""):
            lines = [f"{method} {request_uri} SIP/2.0",
                     f"Via: SIP/2.0/UDP {local_ip}:{local_port};branch=z9hG4bK{branch};rport",
                     "Max-Forwards: 70", f"From: {from_header}", f"To: {to_header}", f"Call-ID: {call_id}",
                     f"CSeq: {cseq} {method}", f"Contact: <sip:pctc@{local_ip}:{local_port}>", "User-Agent: pctc"]
            if method == "INVITE":
                lines += ["Supported: timer", f"Session-Expires: {SITE_SOUND_SESSION_EXPIRES};refresher=uac"]
            if body:
                lines.append("Content-Type: application/sdp")
            lines.append(f"Content-Length: {len(body.encode())}")
            sock.send(("\r\n".join(lines) + "\r\n\r\n" + body).encode())

        session = int(time.time())
        sdp = "\r\n".join(["v=0", f"o=pctc {session} {session} IN IP4 {local_ip}", "s=pctc", f"c=IN IP4 {local_ip}", "t=0 0",
                           f"m=audio {rtp_port} RTP/AVP 0", "a=rtpmap:0 PCMU/8000", "a=ptime:20"]) + "\r\n"
        invite_branch = os.urandom(6).hex()
        request("INVITE", 1, uri, f"<{uri}>", invite_branch, sdp)
        started = time.monotonic()
        logger.info(f"[SITE SOUND] 요청 보냄(INVITE {uri}, 성공 응답 {connect_timeout:g}초까지 기다림). {tag}")
        speaker_hud(hud, f"SPK {host} REQ", "wait")

        # 1. 스피커가 받을 때까지(200 OK). 응답이 전혀 없으면 INVITE를 다시 보냅니다.
        deadline, resend_at, resend_gap, answered = started + connect_timeout, started + 0.5, 0.5, False
        status, headers, body = 0, {}, ""
        while time.monotonic() < deadline:
            sock.settimeout(max(0.05, min(resend_at, deadline) - time.monotonic()))
            try:
                first, headers, body = sip_parse(sock.recv(8192))
            except socket.timeout:
                if not answered and time.monotonic() >= resend_at:
                    request("INVITE", 1, uri, f"<{uri}>", invite_branch, sdp)
                    resend_gap = min(resend_gap * 2, 4.0)
                    resend_at = time.monotonic() + resend_gap
                continue
            if not first.startswith("SIP/2.0 ") or " INVITE" not in headers.get("cseq", ""):
                continue
            answered, resend_at = True, deadline
            status = int(first.split()[1])
            logger.info(f"[SITE SOUND] 응답 {first[8:]} ({time.monotonic() - started:.2f}초). {tag}")
            if status >= 200:
                break
        if status < 200:
            if answered:
                request("CANCEL", 1, uri, f"<{uri}>", invite_branch)
            logger.warning(f"[SITE SOUND] {connect_timeout:g}초 안에 성공 응답이 없어 세션을 끝냅니다"
                           f"({'울리기만 함, CANCEL' if answered else '응답 없음'}). {tag}")
            speaker_hud(hud, f"SPK {host} FAIL NO ANSWER {connect_timeout:g}s", "fail")
            # 끝낸 뒤 늦게 온 INVITE 응답: 200 OK면 ACK·BYE로 끊고(스피커가 통화를 붙잡지 않게), 487 등은 ACK만 합니다.
            end = time.monotonic() + 1.0
            while time.monotonic() < end:
                sock.settimeout(max(0.05, end - time.monotonic()))
                try:
                    first, headers, _ = sip_parse(sock.recv(8192))
                except socket.timeout:
                    break
                if not first.startswith("SIP/2.0 ") or " INVITE" not in headers.get("cseq", "") or int(first.split()[1]) < 200:
                    continue
                to_header = headers.get("to", f"<{uri}>")
                if int(first.split()[1]) < 300:
                    contact = re.search(r"<([^>]+)>", headers.get("contact", ""))
                    dialog_uri = contact.group(1) if contact else uri
                    request("ACK", 1, dialog_uri, to_header, os.urandom(6).hex())
                    request("BYE", 2, dialog_uri, to_header, os.urandom(6).hex())
                else:
                    request("ACK", 1, uri, to_header, invite_branch)
                logger.info(f"[SITE SOUND] 끝낸 뒤 온 응답 {first[8:]}에 {'ACK·BYE' if int(first.split()[1]) < 300 else 'ACK'}"
                            f"로 답함. {tag}")
                break
            return False
        if status >= 300:
            request("ACK", 1, uri, headers.get("to", f"<{uri}>"), invite_branch)
            if status == 486:
                logger.info(f"[SITE SOUND] 스피커가 통화 중입니다(SIP 486, 다른 방송 중). {tag}")
                speaker_hud(hud, f"SPK {host} BUSY", "fail")
                return None
            logger.warning(f"[SITE SOUND] 스피커가 전화를 거절했습니다(SIP {status}). {tag}")
            speaker_hud(hud, f"SPK {host} FAIL SIP {status}", "fail")
            return False
        volume = site_sound_volume() if volume is None else volume   # 이벤트 방송은 대기열에 넣을 때 정한 크기(play_site_sound)
        # 반복 횟수: 관제 soundNum(이벤트별, site_sound_repeat) 또는 SITE_SOUND_REPEAT. -1(관제 99 = 무한)은 최대 길이까지
        repeat = SITE_SOUND_REPEAT if repeat is None else int(repeat)
        times = f"{SITE_SOUND_MAX_SEC:g}초까지 반복" if repeat < 0 else f"{repeat}번"
        logger.info(f"[SITE SOUND] 성공 응답 받음(200 OK, {time.monotonic() - started:.2f}초) → 음성 보냄(크기 {volume:.0%}, {times}). {tag}")
        speaker_hud(hud, f"SPK {host} OK {time.monotonic() - started:.2f}s PLAY", "ok")
        to_header = headers.get("to", f"<{uri}>")
        contact = re.search(r"<([^>]+)>", headers.get("contact", ""))
        dialog_uri = contact.group(1) if contact else uri
        ack_branch = os.urandom(6).hex()
        request("ACK", 1, dialog_uri, to_header, ack_branch)
        SITE_SOUND_ACTIVE[speaker] = lambda: request("BYE", 2, dialog_uri, to_header, os.urandom(6).hex())
        # 이 프로세스가 BYE 없이 죽으면 다음 실행이 이 기록으로 끊습니다(site_sound_hangup_leftovers).
        recorded = site_sound_call_db("INSERT OR REPLACE INTO site_sound_calls (call_id, speaker, pid, from_h, to_h, dialog_uri, "
                                      "started) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                      (call_id, speaker, os.getpid(), from_header, to_header, dialog_uri, time.time())) is not None
        audio = re.search(r"^m=audio (\d+) ", body, re.M)
        address = re.search(r"^c=IN IP4 (\S+)", body, re.M)
        if not audio:
            request("BYE", 2, dialog_uri, to_header, os.urandom(6).hex())
            logger.warning(f"[SITE SOUND] 스피커 응답에 음성 포트가 없어 끊습니다. {tag}")
            return False

        # 2. 음성 파일을 G.711(PCMU) 20ms RTP로 실시간 속도에 맞춰 보냅니다.
        player = subprocess.Popen(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-re", "-stream_loop", str(-1 if repeat < 0 else max(0, repeat - 1)),
             "-i", sound, "-vn", "-t", str(SITE_SOUND_MAX_SEC),
             "-af", f"volume={volume:g},aresample=8000,asetnsamples=n=160:p=0", "-ac", "1", "-c:a", "pcm_mulaw", "-f", "rtp",
             f"rtp://{address.group(1) if address else host}:{audio.group(1)}?localrtpport={rtp_port}&pkt_size=172"],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        hung_up = False
        sock.settimeout(0.2)
        while player.poll() is None:
            try:
                first, headers, _ = sip_parse(sock.recv(8192))
            except socket.timeout:
                continue
            if first.startswith("SIP/2.0 200") and " INVITE" in headers.get("cseq", ""):
                request("ACK", 1, dialog_uri, to_header, ack_branch)      # 200 OK가 다시 왔으면 ACK를 다시 보냄
            elif first.startswith("BYE "):
                # 스피커가 먼저 끊음(최대 통화 시간 등): 200 OK로 답하고 보내기를 멈춥니다.
                reply = ["SIP/2.0 200 OK"] + [f"{name}: {headers[key]}" for name, key in
                                              (("Via", "via"), ("From", "from"), ("To", "to"), ("Call-ID", "call-id"),
                                               ("CSeq", "cseq")) if key in headers] + ["Content-Length: 0"]
                sock.send(("\r\n".join(reply) + "\r\n\r\n").encode())
                hung_up = True
                player.terminate()
        error = (player.stderr.read() or b"").decode("utf-8", "replace").strip()
        code = player.wait()
        if not hung_up:
            time.sleep(0.3)   # 마지막 소리가 스피커에서 다 나오게 잠깐 두고 끊습니다.
            request("BYE", 2, dialog_uri, to_header, os.urandom(6).hex())
            sock.settimeout(1.0)
            try:
                logger.info(f"[SITE SOUND] 끊음(BYE → {sip_parse(sock.recv(8192))[0][8:]}). {tag}")
            except socket.timeout:
                logger.info(f"[SITE SOUND] 끊음(BYE, 1초 안에 응답 없음). {tag}")
        if hung_up or code != 0:
            logger.warning(f"[SITE SOUND] 방송이 중간에 끝났습니다({'스피커가 끊음' if hung_up else f'ffmpeg {code}: {error[-300:]}'}). {tag}")
            return False
        return True
    except Exception as error:
        logger.warning(f"[SITE SOUND] 방송 실패: {error}. {tag}")
        return False
    finally:
        SITE_SOUND_ACTIVE.pop(speaker, None)
        if recorded:
            site_sound_call_db("DELETE FROM site_sound_calls WHERE call_id = ?", (call_id,))
        if player is not None and player.poll() is None:
            player.kill()
        sock.close()


def site_sound_call_db(sql, args=()):
    """방송 중인 스피커 통화 기록(관제 대기열과 같은 SQLite 파일, 12/09). DB 오류면 경고만 남기고 None(방송은 그대로)."""
    try:
        return local_db_exec(SITE_SOUND_CALLS_TABLE, sql, args)
    except Exception as error:
        logger.warning(f"[SITE SOUND] 통화 기록 DB 오류: {error}")
        return None


def site_sound_hang_up_all(why):
    """이 프로세스가 지금 통화 중인 방송을 모두 BYE로 끊습니다(앱을 끌 때, SIGTERM을 받았을 때)."""
    for speaker, hang_up in list(SITE_SOUND_ACTIVE.items()):
        try:
            hang_up()
            logger.info(f"[SITE SOUND] {why} 방송 중인 통화를 끊었습니다(BYE). speaker={speaker}")
        except Exception as error:
            logger.warning(f"[SITE SOUND] {why} 통화 끊기 실패: {error}. speaker={speaker}")


def site_sound_on_sigterm(signum, frame):
    """SIGTERM(systemctl stop·탑 재시작 스크립트)을 Ctrl-C처럼 받습니다: 방송 통화부터 끊고 main 종료 경로(finally·atexit)를 탑니다.
    main에서 겁니다(시험·재생 도구가 이 파일을 import할 때는 걸지 않음)."""
    site_sound_hang_up_all("SIGTERM을 받아")
    raise KeyboardInterrupt


def sip_send_bye(speaker, dialog_uri, from_h, to_h, call_id, cseq=3, wait=1.5):
    """새 소켓으로 통화 하나를 끊습니다(BYE) → 응답 코드(없으면 None). 스피커는 Call-ID·태그만 맞으면 다른 포트에서 온
    BYE도 받습니다(12/09 SPA-H200 여섯 대 확인). CSeq 3은 앞 실행이 보냈을 수 있는 BYE(2)보다 크게 잡은 것입니다."""
    target = speaker[4:] if speaker.lower().startswith("sip:") else speaker
    host, _, port = target.rsplit("@", 1)[-1].partition(":")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((host, int(port or 5060)))
        local_ip, local_port = sock.getsockname()
        lines = [f"BYE {dialog_uri} SIP/2.0", f"Via: SIP/2.0/UDP {local_ip}:{local_port};branch=z9hG4bK{os.urandom(6).hex()};rport",
                 "Max-Forwards: 70", f"From: {from_h}", f"To: {to_h}", f"Call-ID: {call_id}", f"CSeq: {cseq} BYE",
                 "User-Agent: pctc", "Content-Length: 0"]
        sock.send(("\r\n".join(lines) + "\r\n\r\n").encode())
        end = time.monotonic() + wait
        while time.monotonic() < end:
            sock.settimeout(max(0.05, end - time.monotonic()))
            try:
                first, headers, _ = sip_parse(sock.recv(8192))
            except socket.timeout:
                break
            if first.startswith("SIP/2.0 ") and " BYE" in headers.get("cseq", ""):
                return int(first.split()[1])
    return None


def site_sound_hangup_leftovers():
    """앞 실행이 방송 중에 BYE 없이 죽어(SIGKILL·비정상 종료·전원 끊김) 남긴 스피커 통화를 끊습니다(main 시작, 12/09).
    이 폴더 앱은 하나만 돌므로(acquire_single_instance_lock 뒤에 부름) 남은 기록은 모두 끝난 프로세스 것입니다."""
    for call_id, speaker, pid, from_h, to_h, dialog_uri in site_sound_call_db(
            "SELECT call_id, speaker, pid, from_h, to_h, dialog_uri FROM site_sound_calls") or []:
        try:
            code = sip_send_bye(speaker, dialog_uri, from_h, to_h, call_id)
            logger.warning(f"[SITE SOUND] 앞 실행(PID {pid})이 남긴 방송 통화를 끊었습니다(BYE → {code or '응답 없음'}; "
                           f"481이면 이미 끊겨 있던 것). speaker={speaker}")
        except OSError as error:
            logger.warning(f"[SITE SOUND] 앞 실행(PID {pid})이 남긴 통화 끊기 실패: {error}. speaker={speaker}")
        site_sound_call_db("DELETE FROM site_sound_calls WHERE call_id = ?", (call_id,))


def _site_sound_play(speaker, sound, tag, record, retry_busy=False):
    """음성 하나를 방송하고 결과를 화면 상태 줄·감사 기록에 남깁니다. retry_busy이고 스피커가 통화 중(486)이면
    기록을 남기지 않고 None을 돌려줍니다(_site_sound_worker가 다시 겁니다)."""
    started = time.monotonic()
    hud = ("sip", speaker)
    try:
        ok = site_sound_call(speaker, sound, tag, repeat=record.get("repeat"), volume=record.get("volume"))
        if ok is None and retry_busy:
            return None
        elapsed = {"elapsed_ms": round((time.monotonic() - started) * 1000)}
        if ok:
            logger.info(f"[SITE SOUND] 방송 끝({time.monotonic() - started:.1f}초). {tag}")
            speaker_hud(hud, f"SPK {speaker} DONE {time.monotonic() - started:.1f}s", "ok")
        elif SPEAKER_HUD.get(hud, (None, None))[1] != "fail":
            speaker_hud(hud, f"SPK {speaker} FAIL", "fail")   # 이유는 위 [SITE SOUND] 로그
        # 실패 이유는 화면 상태 줄과 같은 짧은 글(NO ANSWER 2s, SIP 486 …)
        reason = None if ok else SPEAKER_HUD.get(hud, ("",))[0].partition(" FAIL")[2].strip() or "failed"
        append_event_audit_record(record, stage="site_sound", status="ok" if ok else "failed",
                                  extra=dict(elapsed, reason=reason))
        return bool(ok)
    except Exception as error:
        logger.warning(f"[SITE SOUND] 방송 처리 실패: {error}. {tag}")
        return False


def _site_sound_worker(speaker):
    """이 스피커 대기열을 우선순위(콘 먼저, PPE 나중) 순서로 하나씩 방송하고, 비면 스피커를 놓습니다."""
    gather = True
    while True:
        with SITE_SOUND_LOCK:
            queue = SITE_SOUND_PENDING.get(speaker) or []
            wait = gather and bool(queue) and all(item[0] for item in queue)
        if wait:
            time.sleep(SITE_SOUND_GATHER_SEC)
        gather = False
        with SITE_SOUND_LOCK:
            queue = SITE_SOUND_PENDING.get(speaker) or []
            if not queue:
                SITE_SOUND_PENDING.pop(speaker, None)
                SITE_SOUND_BUSY.pop(speaker, None)
                return
            queue.sort(key=lambda item: item[:2])
            priority, queued_at, sound, tag, record = queue.pop(0)
            SITE_SOUND_BUSY[speaker] = sound
        waited = time.monotonic() - queued_at
        if waited > SITE_SOUND_MAX_WAIT_SEC:
            logger.info(f"[SITE SOUND] 앞 방송을 {waited:.0f}초 기다려 늦은 알람이라 내지 않습니다. {tag}")
            append_event_audit_record(record, stage="site_sound", status="skipped", extra={"reason": "stale"})
            continue
        if waited > 1.0:
            logger.info(f"[SITE SOUND] 앞 방송이 끝나 이어서 냅니다({waited:.1f}초 기다림). {tag}")
        retry = waited + SITE_SOUND_BUSY_RETRY_SEC <= SITE_SOUND_MAX_WAIT_SEC
        if _site_sound_play(speaker, sound, tag, record, retry_busy=retry) is None and retry:
            # 다른 단말이 이 스피커로 방송 중: 대기열 맨 앞(처음 들어온 시각 그대로)에 두고 잠시 뒤 다시 겁니다.
            with SITE_SOUND_LOCK:
                SITE_SOUND_PENDING.setdefault(speaker, []).append((priority, queued_at, sound, tag, record))
            time.sleep(SITE_SOUND_BUSY_RETRY_SEC)


def site_sound_volume(event_name=None, api_event_type=None):
    """현장 방송 크기(ffmpeg volume 배율 0.01~1)를 정하는 곳은 여기 하나입니다. 관제 헬스체크 응답의 이벤트별 volume
    (RECEIVER_SOUND_VOLUME, 원래 음성의 % 1~100)이 있으면 단말 설정 대신 그 값을 씁니다(12/23 기본안 "대신하기").
    아직 못 받았거나 관제 번호가 없는 이벤트, 이벤트를 안 준 호출은 SYS_CFG site_sound_volume(%, 1~100)이고,
    잘못 적은 단말 값은 경고하고 원래 크기(1)입니다. 이벤트 찾는 법은 site_sound_repeat와 같습니다."""
    api_type = api_event_type if api_event_type is not None else (receiver_event_type(event_name) if event_name else None)
    remote = RECEIVER_SOUND_VOLUME.get(RECEIVER_EVENT_NAMES.get(api_type)) if api_type is not None else None
    if remote is not None:
        return remote / 100   # "곱하기"로 바꾸려면 이 줄에서 아래 단말 값에 곱합니다
    value = SYS_CFG.get("site_sound_volume", 100)
    try:
        if not isinstance(value, bool) and 1 <= float(value) <= 100:
            return float(value) / 100
    except (TypeError, ValueError):
        pass
    logger.warning(f"[SITE SOUND] site_sound_volume 값 {value!r}을 읽지 못해 원래 크기로 방송합니다(1~100 사이 숫자로 적으세요).")
    return 1.0


def site_sound_repeat(event_name, api_event_type=None):
    """이 이벤트 방송을 몇 번 이어 틀지: 관제 헬스체크 응답의 이벤트별 soundNum(RECEIVER_SOUND_NUM), 아직 못 받았거나 관제
    번호가 없는 이벤트면 SITE_SOUND_REPEAT. 0은 0 그대로(방송 안 함, 12/11 사용자), 99(무한)는 -1로 돌려주고, 방송 한 번 최대 길이(SITE_SOUND_MAX_SEC)까지 이어 틉니다.
    api_event_type은 카메라가 정한 관제 이벤트 번호(카메라별 설정 포함), 없으면 공통 설정에서 찾습니다."""
    api_type = api_event_type if api_event_type is not None else (receiver_event_type(event_name) if event_name else None)
    value = RECEIVER_SOUND_NUM.get(RECEIVER_EVENT_NAMES.get(api_type)) if api_type is not None else None
    if value is None:
        return SITE_SOUND_REPEAT
    return -1 if value >= 99 else value


def site_sound_off_hours(when):
    """when(datetime, KST)이 현장 스피커 방송 시간대(SYS_CFG site_sound_hours) 밖이면 True.
    값이 비어 있으면 항상 방송(False)이고, 잘못 적은 값은 경고하고 항상 방송합니다."""
    hours = SYS_CFG.get("site_sound_hours")
    if not hours:
        return False
    try:
        start, end = (_clock_minutes(text) for text in hours)
    except (TypeError, ValueError) as error:
        logger.warning(f'[SITE SOUND] site_sound_hours 값 {hours!r}을 읽지 못해 항상 방송합니다(["06:00", "18:00"]처럼 적으세요): {error}')
        return False
    minute = when.hour * 60 + when.minute
    inside = start <= minute < end if start <= end else minute >= start or minute < end
    return not inside


def play_site_sound(cctv_id, event_id, event_name=None, api_event_type=None):
    """이 카메라에 현장 스피커 방송이 설정돼 있으면(ip_speaker·sound) 별도 스레드로 음성을 냅니다(부른 쪽을 붙잡지 않음).
    판정 순간(Camera 이벤트 처리)에 부릅니다.
    event_name이 카메라 설정 sound_by_event에 있으면 그 음성을 냅니다(SITE_SOUND_EVENT_BY_CAM).
    방송 중이면 대기열에 넣어 앞 방송 뒤에 냅니다(같이 나면 콘 먼저, PPE 나중, _site_sound_worker).
    방송을 시작했거나 대기열에 넣었으면 True. 설정이 없으면 아무것도 하지 않고, 방송하지 않는 이유가 있으면 로그만 남깁니다."""
    conf = SITE_SOUND_BY_CAM.get(str(cctv_id))
    record = {"event_id": event_id, "cctv_id": cctv_id}
    if not conf:
        append_event_audit_record(record, stage="site_sound", status="skipped", extra={"reason": "not_configured"})
        return False
    if site_sound_off_hours(now_kst()):
        logger.info(f"[SITE SOUND] 방송 시간대({'~'.join(map(str, SYS_CFG['site_sound_hours']))}) 밖이라 방송하지 않습니다. "
                    f"event_id={event_id} cam={cctv_id}")
        append_event_audit_record(record, stage="site_sound", status="skipped", extra={"reason": "off_hours"})
        return False
    speaker, sound = conf
    sound = (SITE_SOUND_EVENT_BY_CAM.get(str(cctv_id)) or {}).get(event_name, sound)
    if not sound:
        append_event_audit_record(record, stage="site_sound", status="skipped", extra={"reason": "no_sound_for_event"})
        return False
    repeat = site_sound_repeat(event_name, api_event_type)
    # 크기도 횟수처럼 대기열에 넣을 때 값으로 정합니다(배율 0.01~1, 감사 기록에도 남음)
    record.update(speaker=speaker, sound=os.path.basename(sound), repeat=repeat,
                  volume=site_sound_volume(event_name, api_event_type))
    tag = f"event_id={event_id} cam={cctv_id} speaker={speaker} sound={os.path.basename(sound)}"
    if repeat == 0:
        # 관제가 이 이벤트의 방송 횟수(soundNum)를 0으로 주면 현장 스피커로 방송하지 않습니다(12/11 사용자).
        # 판정·저장·관제 전송은 그대로이고, 관제가 1 이상으로 바꾸면 다음 헬스체크 응답부터 다시 방송합니다.
        logger.info(f"[SITE SOUND] 방송하지 않습니다(관제 soundNum 0). {tag} event={event_name}")
        append_event_audit_record(record, stage="site_sound", status="skipped", extra={"reason": "sound_num_zero"})
        return False
    reason, start, waiting = None, False, 0
    if not os.path.isfile(sound):
        reason = f"음성 파일 없음({sound})"
    else:
        with SITE_SOUND_LOCK:
            queue = SITE_SOUND_PENDING.setdefault(speaker, [])
            if SITE_SOUND_BUSY.get(speaker) == sound or any(item[2] == sound for item in queue):
                reason = "같은 음성이 이미 나가는 중이거나 대기 중"
            else:
                queue.append((1 if event_name in SITE_SOUND_LOW_PRIORITY else 0, time.monotonic(), sound, tag, record))
                waiting = len(queue)
                start = speaker not in SITE_SOUND_BUSY
                if start:
                    SITE_SOUND_BUSY[speaker] = None
    if reason:
        logger.info(f"[SITE SOUND] 방송하지 않습니다({reason}). {tag}")
        append_event_audit_record(record, stage="site_sound", status="skipped",
                                  extra={"reason": "same_sound" if "같은 음성" in reason else "sound_file_missing"})
        return False
    if start:
        logger.info(f"[SITE SOUND] 방송 시작. {tag}")
        threading.Thread(target=_site_sound_worker, args=(speaker,), daemon=True, name="site-sound").start()
    else:
        logger.info(f"[SITE SOUND] 앞 방송 뒤에 냅니다(대기 {waiting}건). {tag}")
    return True


# PCTC 캐빈실 경고음(지팬스 CPS 단말의 USB 스피커, SYS_CFG cps_alarm). 지팬스 11/24 메일: CPS 단말이 TCP 서버(4010),
# 우리 단말이 클라이언트. 이벤트마다 접속해 XML 한 건을 보내고, 결과(ResultCode)를 result_wait_sec까지 기다린 뒤 끊습니다.
# heartbeat는 보내지 않습니다(지팬스: 선택 사항, 서버는 안 보냄). 관제 전송 성공·꺼짐 시간대와 상관없이 판정 순간에 보냅니다.
CPS_ALARM_BUSY = set()   # 지금 보내는 중인 (CPS 주소, 음성 파일). 같은 크레인 카메라 여럿이 한꺼번에 내면 한 번만 보냅니다.


def cps_alarm_frame(cps_name, cps_ip, alarm, current_time):
    """지팬스 CPS 알람 요청(11/23 프로토콜 cpsAlarmRequest) → 보낼 바이트. 앞에 SUB(0x1A), 끝에 ESC(0x1B)+CRLF.
    지팬스가 줄 단위로 읽을 수 있어 XML 안에는 줄바꿈을 넣지 않습니다."""
    xml = ("<cpsAlarmRequest><header><serviceInfo><serviceID>hjncCps.HandleAlarmInfo</serviceID>"
           "<protocol>XML</protocol><serviceAlias>CPS</serviceAlias></serviceInfo></header>"
           f'<body class="handleAlarmInfoParam"><CpsName>{cps_name}</CpsName><CpsIP>{cps_ip}</CpsIP>'
           f"<CpsAlarm>{alarm}</CpsAlarm><CurrentTime>{current_time}</CurrentTime></body></cpsAlarmRequest>")
    return b"\x1a" + xml.encode("utf-8") + b"\x1b\r\n"


def cps_alarm_send(host, port, frame, connect_timeout, result_wait):
    """프레임 하나를 보내고 응답(cpsAlarmResponse)을 result_wait초까지 기다린 뒤 끊습니다 → (ResultCode, ResultMsg).
    응답이 없으면 None. 접속·전송 실패는 OSError로 올립니다."""
    reply = b""
    with socket.create_connection((host, port), timeout=connect_timeout) as sock:
        sock.sendall(frame)
        deadline = time.monotonic() + result_wait
        while b"\x1b" not in reply:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            sock.settimeout(left)
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                break
            if not chunk:
                break
            reply += chunk
    logger.info(f"[CPS ALARM] 받은 원문 {reply!r}")   # 결과 코드가 프로토콜과 다를 때(11/30 FAIL_EXT) 그대로 보려고
    # 정규식으로 읽습니다: 지팬스 예시는 여는·닫는 태그 이름이 다르기도 합니다(cpsInfoResponse … /cpsInfoRequest).
    text = reply.decode("utf-8", "replace")
    found = [re.search(f"<{tag}>(.*?)</{tag}>", text, re.S) for tag in ("ResultCode", "ResultMsg")]
    if not found[0]:
        return None
    return found[0].group(1).strip(), found[1].group(1).strip() if found[1] else ""


def _cps_alarm_worker(cfg, key, frame, tag, hud, record):
    wait, started, name = float(cfg["result_wait_sec"]), time.monotonic(), f"CABIN {key[1][:2]}"
    status, extra = "failed", {}
    try:
        result = cps_alarm_send(key[0], int(cfg["port"]), frame, float(cfg["connect_timeout_sec"]), wait)
        took = time.monotonic() - started
        extra = {"elapsed_ms": round(took * 1000)}
        if result is None:
            logger.warning(f"[CPS ALARM] {wait:g}초 안에 결과 응답이 없어 연결을 끊음. {tag}")
            speaker_hud(hud, f"{name} FAIL NO REPLY {wait:g}s", "fail")
            extra["reason"] = "no_reply"
        elif result[0] == "SUCCESS":
            logger.info(f"[CPS ALARM] 재생 정상({result[1]}, 응답 {took:.2f}초). {tag}")
            speaker_hud(hud, f"{name} OK {took:.2f}s", "ok")
            status = "ok"
        else:
            logger.warning(f"[CPS ALARM] 재생 실패 {result[0]}: {result[1]} (응답 {took:.2f}초). {tag}")
            speaker_hud(hud, f"{name} FAIL {result[0]} {took:.2f}s", "fail")
        if result is not None:
            extra.update(result_code=result[0], result_msg=result[1])
    except OSError as e:
        logger.warning(f"[CPS ALARM] 보내지 못함: {e}. {tag}")
        speaker_hud(hud, f"{name} FAIL CONNECT", "fail")
        extra = {"reason": f"connect: {e}"}
    finally:
        append_event_audit_record(record, stage="cps_alarm", status=status, extra=extra)
        with SITE_SOUND_LOCK:
            CPS_ALARM_BUSY.discard(key)


def send_cps_alarm(event_name, event_id):
    """cps_alarm.host와 이 이벤트의 음성 파일이 있으면 별도 스레드로 CPS 단말에 알람을 보냅니다(판정을 붙잡지 않음).
    보내기 시작했으면 True."""
    cfg = SYS_CFG["cps_alarm"]
    host = str(cfg.get("host") or "").strip()
    alarm = str((cfg.get("sounds") or {}).get(event_name) or "").strip()
    record = {"event_id": event_id, "event_name": event_name, "cps": f"{host}:{cfg['port']}", "alarm": alarm}
    if not host or not alarm:
        reason = "no_host" if not host else "no_sound_for_event"
        append_event_audit_record(record, stage="cps_alarm", status="skipped", extra={"reason": reason})
        return False
    key = (host, alarm)
    tag = f"event_id={event_id} event={event_name} cps={host}:{cfg['port']} alarm={alarm}"
    with SITE_SOUND_LOCK:
        busy = key in CPS_ALARM_BUSY
        CPS_ALARM_BUSY.add(key)
    if busy:
        logger.info(f"[CPS ALARM] 같은 알람을 아직 보내는 중이라 건너뜀. {tag}")
        append_event_audit_record(record, stage="cps_alarm", status="skipped", extra={"reason": "busy"})
        return False
    frame = cps_alarm_frame(cfg.get("cps_name") or "", str(cfg.get("cps_ip") or "").strip() or host, alarm,
                            now_kst().isoformat(timespec="seconds"))
    logger.info(f"[CPS ALARM] 보냄(결과 응답 {float(cfg['result_wait_sec']):g}초까지 기다림) {frame!r}. {tag}")
    hud = ("cps", event_name)
    speaker_hud(hud, f"CABIN {alarm[:2]} REQ", "wait")
    threading.Thread(target=_cps_alarm_worker, args=(cfg, key, frame, tag, hud, record), daemon=True,
                     name="cps-alarm").start()
    return True


def _send_receiver_file(file_path, file_field, config_key, event_meta, extra_fields=None, queue_id=None):
    """녹화/저장이 완료된 파일만 보내고 HTTP 및 업무 처리 결과를 함께 확인합니다. 보내기 직전에 관제 전송 대기열에 적고
    결과대로 지우거나 남깁니다(send_queue_*). queue_id는 대기열에서 다시 보낼 때의 줄 번호입니다."""
    config = SYS_CFG[config_key]
    event_id = event_meta.get("event_id", "-")
    audit = dict(event_meta, **{file_field + "_path": str(file_path)})
    stage = "api_send" if file_field == "image" else "video_api_send"
    reason = None
    if not receiver_send_enabled(event_meta.get("cctv_id")):
        reason = "receiver_disabled_or_camera_excluded"
    elif not receiver_event_send_allowed(event_meta.get("cctv_id"), event_meta.get("event_name")):
        reason = "event_disabled_in_config"  # cameras.json에서 끈 이벤트: 전송만 막음(판정·저장은 했음)
    elif not receiver_url(config_key):
        reason = "missing_url"
    elif not event_meta.get("crane_id") or not event_meta.get("collected_at"):
        reason = "missing_event_identity"
    elif event_meta.get("api_event_type") is None:
        reason = "unknown_event_type"
    elif receiver_event_off_hours(event_meta.get("cctv_id"), event_meta.get("event_name"),
                                  datetime.datetime.fromisoformat(str(event_meta["collected_at"]))):
        reason = "event_off_hours"  # cameras.json receiver_event_off_hours 시간대에 난 이벤트: 전송만 막음(판정·저장은 했음)
    if reason:
        logger.info("[API SKIP] event_id=%s kind=%s reason=%s", event_id, file_field, reason)
        append_event_audit_record(audit, stage=stage, status="skipped", extra={"reason": reason})
        if queue_id is not None:   # 다시 보내려던 건인데 그 사이 끈 이벤트·근무 외 등: 보내지 않기로 한 것이라 지움
            send_queue_finish(queue_id, "done")
        return False
    try:
        data = {"craneId": str(event_meta["crane_id"]), "cctvId": int(event_meta["cctv_id"]),
                "cctvServerId": str(SYS_CFG["cctv_server_id"]),
                "eventType": int(event_meta["api_event_type"]), "collectedAt": event_meta["collected_at"]}
        if data["cctvId"] < 1 or data["eventType"] < 1:
            raise ValueError("cctvId and eventType must be positive integers")
        data.update(extra_fields or {})
        if not os.path.isfile(file_path) or os.path.getsize(file_path) == 0:
            raise FileNotFoundError(f"{file_field} file is missing or empty")
        if queue_id is None:
            row = send_queue_exec(
                "INSERT INTO send_queue (created_at, kind, file_path, config_key, event_meta, extra_fields, status) "
                "VALUES (?, ?, ?, ?, ?, ?, 'sending')",
                (time.time(), file_field, str(file_path), config_key,
                 json.dumps(to_json_safe({k: event_meta.get(k) for k in SEND_QUEUE_META_KEYS}), ensure_ascii=False),
                 json.dumps(to_json_safe(extra_fields or {}), ensure_ascii=False)))
            queue_id = row[0] if row else None
        else:
            audit["resend_queue_id"] = queue_id
        started = time.monotonic()
        mime = "image/jpeg" if file_field == "image" else "video/mp4"
        with open(file_path, "rb") as handle:
            response = requests.post(
                receiver_url(config_key), data=data, files={file_field: (os.path.basename(file_path), handle, mime)},
                verify=config["verify_tls"], timeout=config.get("timeout_sec", 10),
            )
        success = receiver_response_ok(response)
        send_queue_finish(queue_id, send_queue_outcome(response=response), f"HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            payload = {"message": response.text[:1000]}
        details = {"status_code": response.status_code, "elapsed_ms": round((time.monotonic() - started) * 1000),
                   "response": payload}
        append_event_audit_record(audit, stage=stage, status="ok" if success else "failed", extra=details)
        record_api_send_state(success, event_id)
        log = logger.info if success else logger.error
        log("[API SEND %s] kind=%s event_id=%s crane=%s cam=%s eventType=%s collectedAt=%s HTTP=%s response=%s",
            "OK" if success else "FAIL", file_field, event_id, data["craneId"], data["cctvId"],
            data["eventType"], data["collectedAt"], response.status_code, str(payload)[:1000])
        return success
    except Exception as error:
        logger.error("[API SEND FAIL] kind=%s event_id=%s error=%s", file_field, event_id, error)
        append_event_audit_record(audit, stage=stage, status="failed", extra={"reason": str(error)})
        record_api_send_state(False, event_id)
        send_queue_finish(queue_id, send_queue_outcome(error=error), error)
        return False


def send_event_image_to_receiver(image_path, event_name, crane_id, cctv_id, bboxes,
                                 img_width=None, img_height=None, event_id=None, api_event_type=None,
                                 event_ts=None):
    meta = {"event_id": event_id or "-", "event_name": event_name, "crane_id": crane_id, "cctv_id": cctv_id,
            "api_event_type": receiver_event_type(event_name, api_event_type),
            "collected_at": receiver_collected_at(event_ts) if event_ts else None}
    extra = {"detectedObjects": json.dumps(to_json_safe(bboxes or []), ensure_ascii=False)}
    if img_width is not None:
        extra["imageWidth"] = int(img_width)
    if img_height is not None:
        extra["imageHeight"] = int(img_height)
    return _send_receiver_file(image_path, "image", "event_api", meta, extra)

def submit_event_send(fn, *args):
    """관제 전송을 EVENT_SEND_POOL에 예약합니다. 관제가 오래 막혀 EVENT_SEND_MAX_PENDING건 넘게 밀리면 보내지 않고
    경고만 남깁니다(사진·영상 파일은 단말에 저장되어 있음)."""
    if EVENT_SEND_POOL._work_queue.qsize() > EVENT_SEND_MAX_PENDING:
        logger.warning(f"[SEND] 관제 전송이 {EVENT_SEND_MAX_PENDING}건 넘게 밀려 이번 전송을 건너뜁니다: {getattr(fn, '__name__', fn)}")
        return None
    return EVENT_SEND_POOL.submit(fn, *args)


# ============================================================================
# § [8/20] media — 사진·영상 저장  (나중 파일: port_cctv/media.py)
# § 담은 것: H.264 변환, 보정(rectify), 이벤트 사진 저장·전송 예약, 이벤트 녹화기(VideoRecorder)
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io)만
# ============================================================================
def shrink_to_receiver_width(img):
    """관제로 보낼 사진 가로가 receiver.image_max_width(기본 640)보다 크면(YT 1280×720) 비율대로 줄인 사진과 배율을,
    아니면 (그 사진, 1.0)을 돌려줍니다. 0이면 줄이지 않습니다."""
    max_w = int((SYS_CFG.get("receiver") or {}).get("image_max_width") or 0)
    h, w = img.shape[:2]
    if not max_w or w <= max_w:
        return img, 1.0
    s = max_w / float(w)
    return cv2.resize(img, (max_w, max(1, int(round(h * s)))), interpolation=cv2.INTER_AREA), s


# 이벤트 영상 동시 변환 수(video_record.max_parallel). 카메라 여러 대가 같은 순간 이벤트를 내도
# 변환이 한꺼번에 몰려 판정·추론과 CPU를 다투지 않게 줄을 세웁니다.
_ENCODE_SLOTS = threading.BoundedSemaphore(max(1, int(SYS_CFG["video_record"]["max_parallel"])))


def transcode_to_h264(src, dst, fps=None, vf="pad=ceil(iw/2)*2:ceil(ih/2)*2"):
    """관제 영상은 H.264로 보냅니다(API 담당자 요청). OpenCV는 H.264로 바로 못 써서(avc1 실패)
    mp4v로 쓴 녹화 파일을 FFmpeg libx264로 바꿉니다. 브라우저에서 바로 재생되게 yuv420p·앞쪽 moov(+faststart),
    홀수 크기는 짝수로 채웁니다. fps를 주면 저장된 시각 대신 초당 fps장 간격으로 다시 매겨(입력 -r)
    재생 시간을 실제 녹화 시간에 맞춥니다. 실패하면 False(호출한 쪽이 mp4v 그대로 보냄).
    설정은 video_record: preset·crf, 변환은 max_parallel개씩만(스레드 1, nice 10), 복잡한 화면은 max_kbps로 비트레이트를
    막아 관제 업로드 한도를 넘지 않게 합니다."""
    cfg = SYS_CFG["video_record"]
    cmd = (["nice", "-n", "10"] if shutil.which("nice") else []) + [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    if fps:
        cmd += ["-r", f"{float(fps):.3f}"]
    max_kbps = int(float(cfg["max_kbps"] or 0))
    rate_cap = ["-maxrate", f"{max_kbps}k", "-bufsize", f"{2 * max_kbps}k"] if max_kbps > 0 else []
    cmd += ["-i", src, "-vf", vf, "-c:v", "libx264",
            "-preset", str(cfg["preset"]), "-crf", str(cfg["crf"]), *rate_cap,
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", "-threads", "1", dst]
    try:
        with _ENCODE_SLOTS:
            result = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, timeout=120)
    except Exception as e:
        logger.warning(f"[VIDEO] H.264 변환 실패({os.path.basename(src)}): {e}")
        return False
    if result.returncode != 0 or not os.path.isfile(dst) or os.path.getsize(dst) == 0:
        err = (result.stderr or "").strip()[-300:]
        logger.warning(f"[VIDEO] H.264 변환 실패({os.path.basename(src)}) rc={result.returncode}: {err}")
        return False
    return True


# ----------------------------------------------------------------------------
# 보정(rectify, 11/28 1단계): 카메라 설정 rectify(cameras.json, 코드 기본값 없음)
#   {"ref_w": 720, "ref_h": 1280, "H": [9개, 행 우선], "send": false}
# H는 ref_w×ref_h 원본 화면 좌표 → 같은 크기 보정 화면(바닥 차선이 세로, 가로선이 가로) 좌표입니다. 판정·검출은 늘 원본으로
# 하고, 증거 사진·영상을 보정본(<이름>_rect.jpg·.mp4)으로 한 벌 더 남깁니다. send true(2단계)면 관제에 보정 사진·영상·
# 보정 좌표를 보냅니다. 226 행렬은 바닥이 보정 화면 y 0~1036/1280에 들어가고 양옆이 조금 잘립니다(1단계는 그대로 둠).
# ----------------------------------------------------------------------------
RECTIFY_FILL = (40, 40, 40)   # 보정 화면에서 원본이 없는 곳


def rectify_matrix(cfg, width, height):
    """width×height 화면용 보정 행렬 H_f = S·H·S⁻¹, S = diag(width/ref_w, height/ref_h, 1). cfg가 없으면 None.
    cfg는 카메라 설정 rectify 또는 이벤트 meta의 rectify(ref_w·ref_h = 그 사진 크기, H = 그 크기용 H_f)입니다."""
    if not cfg:
        return None
    S = np.diag([width / float(cfg["ref_w"]), height / float(cfg["ref_h"]), 1.0])
    return S @ np.asarray(cfg["H"], dtype=float).reshape(3, 3) @ np.linalg.inv(S)


def rectify_box(Hf, box, width, height):
    """상자 [x1, y1, x2, y2]의 네 꼭짓점을 H_f로 옮긴 뒤 감싸는 상자(화면 안으로 자름)."""
    x1, y1, x2, y2 = [float(v) for v in box[:4]]
    pts = cv2.perspectiveTransform(np.array([[[x1, y1], [x2, y1], [x2, y2], [x1, y2]]], dtype=float), Hf)[0]
    xs, ys = np.clip(pts[:, 0], 0, width - 1), np.clip(pts[:, 1], 0, height - 1)
    return [int(round(xs.min())), int(round(ys.min())), int(round(xs.max())), int(round(ys.max()))]


def rectify_image(img, Hf):
    return cv2.warpPerspective(img, Hf, (img.shape[1], img.shape[0]), borderMode=cv2.BORDER_CONSTANT,
                               borderValue=RECTIFY_FILL)


def rect_path(path):
    """보정본 파일 이름: <이름>_rect.<확장자>"""
    stem, ext = os.path.splitext(path)
    return f"{stem}_rect{ext}"


def rectify_video(src, dst, Hf, size, fps=None):
    """녹화 원본(src, H.264로 바꾸는 것과 같은 mp4v)을 보정 영상(dst, H.264)으로 한 번 더 인코딩합니다(transcode_to_h264와
    같은 변환 줄·nice·스레드 1). FFmpeg perspective는 원본 밖을 가장자리 색으로 늘려 채우므로, 어두운 테두리 1px을 붙여 돌린 뒤
    잘라 사진(warpPerspective)과 같은 색으로 채웁니다. 네 점(왼위·오위·왼아래·오아래)은 보정 화면 모서리(테두리 밖 1px)를
    H_f⁻¹로 원본에 옮긴 것입니다(sense=source). 실패하면 False(원본 영상만 남음)."""
    w, h = int(size[0]), int(size[1])
    inv = np.linalg.inv(Hf)
    quad = []
    for x, y in ((-1, -1), (w + 1, -1), (-1, h + 1), (w + 1, h + 1)):
        p = inv @ [x, y, 1.0]
        quad += [p[0] / p[2] + 1, p[1] / p[2] + 1]
    vf = (f"pad=iw+2:ih+2:1:1:color=0x282828,perspective={':'.join(f'{v:.3f}' for v in quad)}:sense=source,"
          f"crop={w}:{h}:1:1,pad=ceil(iw/2)*2:ceil(ih/2)*2")
    return transcode_to_h264(src, dst, fps, vf=vf)


def send_event_video_to_receiver(video_path, event_meta, width, height, frame_count, fps, codec="h264"):
    # derationMs는 Receiver OpenAPI의 실제 필드명입니다. codec은 실제 파일 코덱(h264, 변환 실패 때만 mp4v)입니다.
    extra = {"videoWidth": width, "videoHeight": height,
             "derationMs": round(frame_count / max(float(fps), 0.1) * 1000), "codec": codec}
    return _send_receiver_file(video_path, "video", "video_api", event_meta, extra)


def _draw_event_api_image(frame, event_type, bbox, tid, objects_meta=None):
    """관제로 보낼 사진: 객체 상자를 빨간색으로 그리고 라벨은 이벤트 이름만 적습니다(고객사 요청).
    이벤트 대상(tid)은 가는 선, 같이 찍힌 객체는 굵은 선입니다."""
    api_img = frame.copy()
    for obj in objects_meta or [{'box': bbox, 'tid': tid}]:
        x1, y1, x2, y2 = int_box(obj.get('box', bbox))
        is_target = tid is not None and obj.get('tid') is not None and int(obj['tid']) == int(tid)
        cv2.rectangle(api_img, (x1, y1), (x2, y2), (0, 0, 255), 1 if is_target else 2)
        if obj.get('label') == 'cone':
            continue  # 콘 NG의 콘 상자는 작아서 글자 없이 상자만
        cv2.putText(api_img, str(event_type), (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2,
                    cv2.LINE_AA)
    return api_img


def _write_image_file(path, image, label="image", event_id="-"):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        ok = cv2.imwrite(path, image)
        if not ok:
            logger.error(f"[EVIDENCE SAVE FAIL] event_id={event_id or '-'} label={label} path={path} reason=cv2.imwrite_false")
            return False
        logger.debug(f"[EVIDENCE SAVE OK] event_id={event_id or '-'} label={label} path={path}")
        return True
    except Exception as e:
        logger.error(f"[EVIDENCE SAVE FAIL] event_id={event_id or '-'} label={label} path={path} | {e}")
        return False


def _save_and_send_task(img, img_path, api_img, api_img_path, api_params, api_base=None):
    """사진 저장 일꾼(IMAGE_SAVER_POOL): 사진 두 장을 파일로 쓰고, 관제 전송은 파일 경로만 넘겨 EVENT_SEND_POOL에 맡깁니다
    (관제가 느려도 저장이 밀리지 않고, 전송 줄이 화면을 붙잡지 않음)."""
    event_id = api_params['event_id']
    audit_base = {
        "event_id": event_id,
        "ts": api_params['event_ts'],
        "event_name": api_params['event_name'],
        "crane_id": api_params['crane_id'],
        "cctv_id": api_params['cctv_id'],
        "ip": api_params['ip'],
        "image_path": img_path,
        "api_img_path": api_img_path
    }
    for path, image, label in ((img_path, img, "event_image"), (api_img_path, api_img, "api_image")):
        ok = _write_image_file(path, image, label=label, event_id=event_id)
        append_event_audit_record(audit_base, stage=f"{label}_saved", status="ok" if ok else "failed",
                                  extra={"saved_path" if ok else "failed_path": path})
        if not ok:
            return
    rect = api_params.get('rect')
    warped = None
    if rect is not None:
        # 보정 사진(가린 사진을 보정): 증거 사진 보정본과, 보정 좌표로 상자를 다시 그린 관제 사진 보정본. 실패하면 원본만.
        try:
            warped = rectify_image(img, rect["Hf"])
            rect_api = _draw_event_api_image(warped, api_params['event_name'], rect["bbox"], rect["tid"], rect["bboxes"])
            for path, image, label in ((rect_path(img_path), warped, "event_image_rect"),
                                       (rect_path(api_img_path), rect_api, "api_image_rect")):
                if not _write_image_file(path, image, label=label, event_id=event_id):
                    raise OSError(f"저장 실패 {path}")
        except Exception as e:
            logger.warning(f"[RECTIFY] 보정 사진을 못 만들어 원본만 남깁니다 event_id={event_id}: {e}")
            rect = None
    if rect is not None and rect["send"]:
        # 보정 2단계: 관제에 보정 사진과 보정 좌표를 보냅니다(사진 크기는 원본과 같음).
        api_img_path = rect_path(api_img_path)
        api_params = dict(api_params, bboxes=rect["bboxes"])
    elif rect is not None:
        logger.info(f"[RECTIFY] send false(1단계)라 관제에는 원본을 보냅니다. 보냈다면: 사진 {rect_path(api_img_path)}, "
                    f"상자 {len(rect['bboxes'])}개, {rect['ref_w']}x{rect['ref_h']} event_id={event_id}")
    sent_rect = rect is not None and rect["send"]
    api_params = _fit_api_image(warped if sent_rect else (img if api_base is None else api_base), api_img_path, api_params,
                                rect["bbox"] if sent_rect else api_params.get('bbox'), rect["tid"] if sent_rect else api_params.get('tid'))
    submit_event_send(_send_event_image_task, api_img_path, api_params)


def _fit_api_image(base, api_img_path, api_params, bbox, tid):
    """관제로 보낼 사진이 가로 receiver.image_max_width(기본 640)보다 크면(YT 1280×720) 그 비율로 줄인 사진에 상자를 다시 그려
    api_img_path에 덮어쓰고, 보내는 상자 좌표·사진 크기도 같은 비율로 줄인 api_params를 돌려줍니다. 작으면 그대로."""
    small, s = shrink_to_receiver_width(base)
    if s == 1.0:
        return api_params
    h, w = base.shape[:2]
    size = (small.shape[1], small.shape[0])
    scale = lambda box: [int(round(float(v) * s)) for v in box]
    bboxes = [dict(b, box=scale(b["box"])) for b in api_params['bboxes']]
    small = _draw_event_api_image(small, api_params['event_name'], scale(bbox) if bbox is not None else None, tid, bboxes)
    if not _write_image_file(api_img_path, small, label="api_image_small", event_id=api_params['event_id']):
        return api_params   # 못 줄이면 원본 크기로 보냄(앞에서 쓴 원본 사진·좌표 그대로)
    logger.debug(f"[API IMAGE] 관제 사진 {w}x{h} → {size[0]}x{size[1]} event_id={api_params['event_id']}")
    return dict(api_params, bboxes=bboxes, img_width=size[0], img_height=size[1])


def _send_event_image_task(api_img_path, api_params):
    """관제 전송 일꾼(EVENT_SEND_POOL): 저장한 관제용 사진을 보냅니다."""
    event_id = api_params['event_id']
    bboxes = api_params['bboxes']
    ocr_future = api_params.get('ocr_future')
    if ocr_future is not None:
        # 콘 NG: 로컬 저장은 저장 일꾼이 이미 했고, 관제 전송만 컨테이너 번호를 읽을 때까지 기다립니다.
        fields = container_ocr_api_fields(ocr_future, SYS_CFG["container_ocr"]["api_wait_sec"])
        # 번호는 컨테이너 객체(cone_ng) 끝에만 붙이고, 콘 객체(cone)는 상자·점수만 보냅니다.
        bboxes = [b if b.get("label") == "cone" else dict(b, **fields) for b in bboxes]
        logger.info(f"[CONTAINER_OCR] 관제 사진에 번호 포함 event_id={event_id} containerNo='{fields['containerNo']}' "
                    f"sizeType='{fields['containerSizeType']}' status={fields['ocrStatus']}")
    try:
        send_event_image_to_receiver(
            image_path=api_img_path,
            event_name=api_params['event_name'],
            crane_id=api_params['crane_id'],
            cctv_id=api_params['cctv_id'],
            bboxes=bboxes,
            img_width=api_params['img_width'],
            img_height=api_params['img_height'],
            event_id=event_id,
            api_event_type=api_params.get("api_event_type"),
            event_ts=api_params["event_ts"],
        )
    except Exception as e:
        logger.error(f"[Task 내부 API 호출 에러] {e}")

def save_event_image_with_mark(frame, ip, event_type, bbox, tid, crane_id, cctv_id, objects_meta, event_id, event_ts,
                               api_event_type, ocr_future=None, rectify=None, api_overlay=None):
    """원본 프레임 이미지를 로컬에 저장하고 탐지 메타데이터를 API 큐에 등록합니다.
    ocr_future(콘 NG)가 있으면 컨테이너 번호를 읽은 뒤 detectedObjects에 넣어 보냅니다(container_ocr_api_fields).
    rectify(카메라 설정)가 있으면 보정 좌표(rect_bboxes)·보정 행렬을 돌려주는 meta에 넣고, 보정 사진은 저장 일꾼이 만듭니다.
    api_overlay(사진 → 사진)가 있으면 관제 사진에만 상자 전에 그려 넣습니다(YT 격자·위험구역). 증거 원본 사진은 그대로."""
    if IMAGE_SAVER_POOL._work_queue.qsize() > 50:
        logger.warning("이미지 저장 큐가 포화 상태입니다. 저장을 스킵합니다.")
        return

    try:
        img = frame.copy()
        x1, y1, x2, y2 = map(int, bbox)

        dpath = os.path.join(EVENT_ROOT_DIR, "events", ip, "images", str(event_type))
        api_dpath = os.path.join(EVENT_ROOT_DIR, "events", ip, "images_api", str(event_type))
        os.makedirs(dpath, exist_ok=True)
        os.makedirs(api_dpath, exist_ok=True)

        fname = f"{safe_id_part(event_id)}.jpg"
        img_path = os.path.join(dpath, fname)
        api_img_path = os.path.join(api_dpath, fname)
        evidence_paths = {
            "event_id": event_id,
            "ts": event_ts,
            "image_path": img_path,
            "api_img_path": api_img_path,
            "image_basename": fname
        }

        api_base = img if api_overlay is None else api_overlay(img.copy())
        api_img = _draw_event_api_image(api_base, event_type, [x1, y1, x2, y2], tid, objects_meta)

        h, w = frame.shape[:2]

        ai_detected_bboxes = []
        for o in objects_meta:
            item = {"box": [int(b) for b in o['box']], "label": o['label'], "score": round(float(o['score']), 2)}
            if o.get('tid') is not None:
                item["tid"] = int(o['tid'])
            ai_detected_bboxes.append(item)

        api_params = {
            'api_event_type': api_event_type,
            'ip': ip,
            'event_id': event_id,
            'event_ts': event_ts,
            'event_name': event_type,
            'crane_id': str(crane_id),
            'cctv_id': int(cctv_id),
            'bboxes': ai_detected_bboxes,
            'img_width': w,
            'img_height': h,
            'ocr_future': ocr_future,
            'rect': None,
            'bbox': [x1, y1, x2, y2],
            'tid': tid,
        }
        if rectify:
            try:
                # 보정 좌표: 상자 네 꼭짓점을 이 사진 크기용 H_f로 옮긴 감싸는 상자. meta의 rectify는 카메라 설정과 같은 모양
                # (ref_w·ref_h = 이 사진 크기, H = H_f)이라 녹화기가 영상 크기에 맞춰 다시 쓸 수 있습니다.
                Hf = rectify_matrix(rectify, w, h)
                rect = {"ref_w": w, "ref_h": h, "H": [float(v) for v in Hf.flatten()], "send": bool(rectify.get("send"))}
                rect_bboxes = [dict(b, box=rectify_box(Hf, b["box"], w, h)) for b in ai_detected_bboxes]
                api_params['rect'] = dict(rect, Hf=Hf, bboxes=rect_bboxes, bbox=rectify_box(Hf, [x1, y1, x2, y2], w, h),
                                          tid=tid)
                evidence_paths.update(rect_bboxes=rect_bboxes, rectify=rect, rect_image_path=rect_path(img_path),
                                      rect_api_img_path=rect_path(api_img_path))
            except Exception as e:
                logger.warning(f"[RECTIFY] 보정 설정을 못 써 원본만 남깁니다(cameras.json rectify 확인) event_id={event_id}: {e}")

        IMAGE_SAVER_POOL.submit(_save_and_send_task, img, img_path, api_img, api_img_path, api_params, api_base)
        append_event_audit_record(
            {
                "event_id": event_id,
                "ts": event_ts,
                "event_name": event_type,
                "crane_id": str(crane_id),
                "cctv_id": int(cctv_id),
                "ip": ip,
                "tid": int(tid),
                "bbox": [x1, y1, x2, y2],
                "image_path": img_path,
                "api_img_path": api_img_path,
                "image_basename": fname
            },
            stage="evidence_queued",
            status="queued"
        )
        return evidence_paths

    except Exception as e:
        logger.error(f"[EventLogic Error] 이미지 마킹 중 예외 발생: {e}")
        return None


def record_frame_from_display(display_fr, size):
    """녹화용 그림(Camera.draw(for_record=True) 결과)을 녹화 크기(size = (가로, 세로), 추론 프레임 크기)로 맞춥니다.
    콘(가로 1280) 카메라는 화면이 추론 프레임보다 커서 줄입니다(녹화 메모리는 예전과 같음).
    관제 요청으로 시각(Event Time)은 적지 않습니다."""
    w, h = int(size[0]), int(size[1])
    if display_fr.shape[1] != w or display_fr.shape[0] != h:
        return cv2.resize(display_fr, (w, h), interpolation=cv2.INTER_AREA)
    return display_fr


class VideoRecorder:
    """이벤트 영상 녹화기(카메라마다 하나).

    관제 영상은 이벤트마다 이벤트 순간 앞 REC_PRE_SEC(30초)·뒤 REC_POST_SEC(30초), 총 1분입니다(API 담당자 요청).
    이벤트가 겹쳐도 이벤트마다 따로 1분 영상을 만듭니다(겹친 시간의 화면은 두 영상에 같이 들어감).
    녹화되는 화면은 메인 루프가 처리한 장수라 초당 10장보다 적고 고르지 않아, 재생 시간은 화면 시각으로 맞춥니다(_finish_closed_clip).
    """
    # 녹화 스레드에 쌓아 둘 화면 수 상한(초당 10장 30초 분량). 정상일 때는 바로 비워져 닿지 않고, 저장이 밀릴 때 메모리를 지킵니다.
    MAX_QUEUED_FRAMES = 300

    def __init__(self, ip):
        self.ip = ip
        self.pre_sec = float(SYS_CFG["REC_PRE_SEC"])
        self.post_sec = float(SYS_CFG["REC_POST_SEC"])
        # 최근 화면은 앞 pre_sec(+2초 여유)만큼만 시각 기준으로 남깁니다. 초당 15장으로 쳐도 넘지 않게 개수 상한도 둡니다.
        self.buffer = deque(maxlen=int(15 * (self.pre_sec + 2.0)))
        self.write_queue = queue.Queue()
        self.dropped = 0   # 녹화 대기열이 MAX_QUEUED_FRAMES를 넘어 버린 화면 수(풀리면 로그 남기고 0)
        self.lock = threading.Lock()
        # 녹화 중인 이벤트 구간(이벤트마다 하나): event, meta, time(이벤트 순간), start, end, fps(시각을 모를 때 쓸 값)
        self.clips = []
        self.running = True

        self.thread = threading.Thread(target=self._writer_loop, daemon=True)
        self.thread.start()

    def update(self, frame, infer_meta=None, timestamp=None, orig=None):
        """orig: 상자·글자를 그리지 않은 같은 크기 원본. 주면 이벤트 영상 옆에 <이름>_orig.mp4로 남깁니다(단말에만, 12/12 사용자)."""
        if frame is None: return
        ts = timestamp or time.time()
        item = (frame.copy(), infer_meta, ts, None if orig is None else orig.copy())
        with self.lock:
            self.buffer.append(item)
            while self.buffer and self.buffer[0][2] < ts - self.pre_sec - 2.0:
                self.buffer.popleft()
            if not self.clips:
                return
            # 이벤트 뒤 post_sec가 지난 구간은 닫고(이 화면은 넣지 않음), 아직 열린 구간이 있으면 이 화면을 녹화합니다.
            for clip in [clip for clip in self.clips if ts > clip["end"]]:
                self.clips.remove(clip)
                self.write_queue.put(("__clip_end__", clip))
            if not self.clips:
                return
            if self.write_queue.qsize() >= self.MAX_QUEUED_FRAMES:
                # 저장이 밀려 화면이 쌓이면 이 화면은 버립니다(영상에서 그만큼 빠짐). 구간 시작·끝 표시는 버리지 않습니다.
                if self.dropped == 0:
                    logger.warning(f"[VIDEO] {self.ip} 녹화 대기열이 {self.MAX_QUEUED_FRAMES}장을 넘어 화면을 버립니다(저장 지연).")
                self.dropped += 1
                return
            if self.dropped:
                logger.warning(f"[VIDEO] {self.ip} 녹화 대기열이 풀렸습니다. 버린 화면 {self.dropped}장.")
                self.dropped = 0
            self.write_queue.put(item)

    def trigger(self, event_name, event_meta=None, now=None, on_raw_done=None):
        """이벤트 순간(now)을 가운데 둔 구간을 엽니다. 앞 pre_sec는 최근 화면에서 넣고, 뒤 post_sec는 update가 채웁니다.
        on_raw_done을 주면 H.264 변환·관제 전송 없이 mp4v 임시 파일만 남기고, 끝나면 on_raw_done(파일 상태 또는 None)을
        부릅니다(콘 묶음 4분할 영상이 카메라별 녹화를 모아 합칠 때)."""
        now = time.time() if now is None else now
        clip = {"event": event_name, "meta": event_meta, "time": now, "start": now - self.pre_sec,
                "end": now + self.post_sec, "fps": 3.0, "on_raw_done": on_raw_done}
        with self.lock:
            pre_frames = [item for item in self.buffer if item[2] >= clip["start"]]
            self.clips.append(clip)
            self.write_queue.put(("__clip_start__", clip, pre_frames))
        logger.info(f" [녹화시작] {self.ip} - {event_name} (이벤트 앞 {self.pre_sec:g}초·뒤 {self.post_sec:g}초, "
                    f"앞 화면 {len(pre_frames)}장)")

    @staticmethod
    def _finish_clip(raw_path, fpath, fps=None):
        """녹화가 끝난 mp4v 임시 파일(raw_path)을 H.264(fpath)로 바꿉니다. fps를 주면 재생 속도를 실제 녹화 속도에 맞춥니다.
        실패하거나 video_record.codec이 h264가 아니면 mp4v 파일을 그대로 fpath로 옮깁니다. 돌려주는 값은 실제 코덱
        (h264 또는 mp4v)이고, 관제 영상 전송의 codec에 씁니다."""
        want_h264 = str(SYS_CFG["video_record"]["codec"]).lower() == "h264"
        if want_h264 and transcode_to_h264(raw_path, fpath, fps):
            try:
                os.remove(raw_path)
            except OSError:
                pass
            return "h264"
        try:
            os.replace(raw_path, fpath)
        except OSError as e:
            logger.error(f"[VIDEO] 녹화 파일 정리 실패({raw_path}): {e}")
        return "mp4v"

    def _queue_video_upload(self, fpath, frame_count, size, meta, codec, fps):
        """새 receiver API: 녹화가 끝난 영상을 그 이벤트의 사진과 같은 collectedAt으로 보냅니다."""
        if not isinstance(meta, dict) or not meta.get("event_id"):
            return
        event_id = str(meta["event_id"])
        if RECEIVER_ACTIVE_STREAMING["on"] is not True:
            why = "관제 activeStreaming false" if RECEIVER_ACTIVE_STREAMING["on"] is False else "관제 activeStreaming 아직 없음"
            logger.info(f"[VIDEO API] 영상을 관제로 보내지 않습니다({why}, 사진만). 단말에 남김: {fpath} event_id={event_id}")
            return
        rect = meta.get("rectify")
        if rect and rect.get("send") and meta.get("rect_video_path"):
            fpath, codec = meta["rect_video_path"], "h264"   # 보정 2단계: 보정 영상을 보냅니다(크기는 원본과 같음)
        elif rect:
            logger.info(f"[RECTIFY] send {bool(rect.get('send'))}라 관제에는 원본 영상을 보냅니다. 보정 영상: "
                        f"{meta.get('rect_video_path') or '못 만듦'}, {size[0]}x{size[1]} event_id={event_id}")
        try:
            submit_event_send(send_event_video_to_receiver, fpath, copy.deepcopy(meta),
                              size[0], size[1], frame_count, fps, codec)
        except Exception as e:
            logger.error(f"[VIDEO API] 전송 예약 실패 event_id={meta.get('event_id')} | {e}")

    def _open_clip(self, clip, frame, fps):
        """구간 하나의 녹화 파일을 엽니다. OpenCV는 H.264로 바로 못 써서 mp4v 임시 파일(.mp4v.mp4, 확장자가 .mp4여야
        mp4로 씀)에 쓰고, 구간이 끝나면 H.264로 바꿔 .mp4에 둡니다(_close_clip)."""
        dpath = os.path.join(EVENT_ROOT_DIR, "events", self.ip, "videos", clip["event"])
        os.makedirs(dpath, exist_ok=True)
        time_str = datetime.datetime.fromtimestamp(clip["time"]).strftime('%Y%m%d_%H%M%S')
        base = stem = os.path.join(dpath, f"{time_str}_{self.ip}_{clip['event']}")
        n = 1
        while os.path.exists(stem + ".mp4") or os.path.exists(stem + ".mp4v.mp4"):
            n += 1
            stem = f"{base}_{n}"
        h, w = frame.shape[:2]
        state = {"clip": clip, "fpath": stem + ".mp4", "raw": stem + ".mp4v.mp4", "size": (w, h),
                 "orig_path": stem + "_orig.mp4", "orig_raw": stem + "_orig.mp4v.mp4", "orig_writer": None,
                 "infer_log_path": stem + ".infer.jsonl", "meta_path": stem + ".meta.json",
                 "frames": 0, "first_ts": None, "last_ts": None, "infer_log": None, "ts": [],
                 "writer": cv2.VideoWriter(stem + ".mp4v.mp4", cv2.VideoWriter_fourcc(*'mp4v'), fps, (w, h))}
        try: state["infer_log"] = open(state["infer_log_path"], 'w', encoding='utf-8')
        except Exception: pass
        return state

    def _write_entry(self, entry, item):
        """구간에 화면 한 장을 씁니다. 파일은 첫 화면이 올 때 엽니다."""
        frame, infer_meta, ts, orig = item
        if entry["state"] is None:
            entry["state"] = self._open_clip(entry["clip"], frame, entry["fps"])
        state = entry["state"]
        if orig is not None:
            if state["orig_writer"] is None:
                state["orig_writer"] = cv2.VideoWriter(state["orig_raw"], cv2.VideoWriter_fourcc(*'mp4v'), entry["fps"],
                                                       (orig.shape[1], orig.shape[0]))
            state["orig_writer"].write(orig)
        if state["infer_log"] and infer_meta is not None:
            try:
                log_record = dict(infer_meta)
                log_record["video_frame_index"] = state["frames"]
                state["infer_log"].write(json.dumps(to_json_safe(log_record), ensure_ascii=False) + "\n")
            except Exception: pass
        state["writer"].write(frame)
        state["frames"] += 1
        state["ts"].append(ts)
        if state["first_ts"] is None:
            state["first_ts"] = ts
        state["last_ts"] = ts

    def _close_clip(self, state):
        """파일을 닫고, H.264 변환·meta 저장·전송 예약은 VIDEO_FINISH_POOL에 맡깁니다(변환하는 동안 녹화 스레드가 밀리지 않게)."""
        state["writer"].release()
        if state["orig_writer"] is not None:
            state["orig_writer"].release()
        if state["infer_log"]:
            state["infer_log"].close()
        if state["clip"].get("on_raw_done"):
            # 묶음 4분할 영상용 녹화(ConeGroupVideo): 변환·전송 없이 mp4v 임시 파일 상태만 넘깁니다. 원본은 카메라별로 따로 마무리.
            if state["orig_writer"] is not None:
                VIDEO_FINISH_POOL.submit(self._finish_orig, state)
            state["clip"]["on_raw_done"](state)
            return
        VIDEO_FINISH_POOL.submit(self._finish_closed_clip, state)

    @staticmethod
    def _clip_fps(state):
        """재생 속도 = 실제로 녹화한 장수 ÷ 걸린 시간. 1분 구간이면 영상도 약 1분입니다."""
        frames, span = state["frames"], state["last_ts"] - state["first_ts"]
        return (frames - 1) / span if frames > 1 and span > 0 else state["clip"]["fps"]

    def _finish_orig(self, state):
        """그림 없는 원본(mp4v 임시)을 H.264 <이름>_orig.mp4로 바꿉니다(관제로는 안 보냄). 실패하면 mp4v를 그대로 그 이름으로."""
        if state["orig_writer"] is None:
            return
        try:
            self._finish_clip(state["orig_raw"], state["orig_path"], self._clip_fps(state))
        except Exception as e:
            logger.error(f"[VIDEO] {self.ip} 원본 영상 마무리 실패: {e}")

    def _finish_closed_clip(self, state):
        try:
            clip, frames = state["clip"], state["frames"]
            fps = self._clip_fps(state)
            meta = clip["meta"]
            rect_cfg = meta.get("rectify") if isinstance(meta, dict) else None
            if rect_cfg:
                # 보정 영상: H.264 변환(_finish_clip)이 녹화 원본(mp4v)을 지우기 전에 같은 원본으로 한 번 더 인코딩합니다.
                # 녹화 화면에 그린 상자·글자도 같이 보정됩니다. 실패하면 원본 영상만(rect_video_path None).
                rect_video = rect_path(state["fpath"])
                try:
                    ok = rectify_video(state["raw"], rect_video, rectify_matrix(rect_cfg, *state["size"]), state["size"], fps)
                except Exception as e:
                    logger.warning(f"[RECTIFY] 보정 영상을 못 만들어 원본만 남깁니다({os.path.basename(rect_video)}): {e}")
                    ok = False
                meta["rect_video_path"] = rect_video if ok else None
            codec = self._finish_clip(state["raw"], state["fpath"], fps)
            if isinstance(meta, dict):
                meta.update({"video_path": state["fpath"], "infer_log_path": state["infer_log_path"],
                             "recorded_fps": round(fps, 3), "video_frames": frames, "video_codec": codec,
                             "orig_video_path": state["orig_path"] if state["orig_writer"] is not None else None})
                try:
                    with open(state["meta_path"], 'w', encoding='utf-8') as f_meta:
                        json.dump(to_json_safe(meta), f_meta, indent=4, ensure_ascii=False)
                except Exception as e:
                    logger.error(f"메타데이터 저장 실패: {e}")
            logger.info(f"[VIDEO] {os.path.basename(state['fpath'])} {frames}장 {frames / fps:.1f}초({fps:.1f}fps, {codec}) "
                        f"이벤트 앞 {clip['time'] - state['first_ts']:.1f}초·뒤 {state['last_ts'] - clip['time']:.1f}초"
                        f"{', 원본 ' + os.path.basename(state['orig_path']) if state['orig_writer'] is not None else ''}")
            self._queue_video_upload(state["fpath"], frames, state["size"], meta, codec, fps)
        except Exception as e:
            logger.error(f"[VIDEO] {self.ip} 영상 마무리 실패: {e}")
        self._finish_orig(state)   # 관제 전송 예약 뒤에(원본 변환이 전송을 늦추지 않게)

    def _handle_item(self, entries, item):
        """녹화 스레드가 받은 것 하나(구간 시작·끝 또는 화면)를 처리합니다."""
        kind = item[0] if isinstance(item[0], str) else None
        if kind == "__clip_start__":
            _, clip, pre_frames = item
            times = [frame_item[2] for frame_item in pre_frames]
            span = times[-1] - times[0] if len(times) > 1 else 0.0
            # 파일은 앞 화면의 실제 속도로 엽니다(H.264 변환이 실패해 mp4v를 그대로 보내도 재생 시간이 크게 틀리지 않게).
            entry = {"clip": clip, "state": None, "fps": (len(times) - 1) / span if span > 0 else clip["fps"]}
            entries.append(entry)
            for frame_item in pre_frames:
                self._write_entry(entry, frame_item)
        elif kind == "__clip_end__":
            entry = next((e for e in entries if e["clip"] is item[1]), None)
            if entry is None:
                return
            entries.remove(entry)
            if entry["state"] is not None:
                self._close_clip(entry["state"])
            elif entry["clip"].get("on_raw_done"):
                entry["clip"]["on_raw_done"](None)
            else:
                logger.warning(f"[VIDEO] {self.ip} - {item[1]['event']}: 녹화된 화면이 없어 영상을 만들지 않았습니다.")
        else:
            # 이 화면 시각이 구간(이벤트 앞 pre_sec ~ 뒤 post_sec) 안인 구간마다 씁니다.
            for entry in entries:
                if entry["clip"]["start"] <= item[2] <= entry["clip"]["end"]:
                    self._write_entry(entry, item)

    def _writer_loop(self):
        entries = []   # 녹화 중인 구간: {"clip": 구간, "state": 파일 상태(첫 화면에서 엶), "fps": 파일을 열 때 쓸 값}
        while self.running:
            try: item = self.write_queue.get(timeout=1.0)
            except queue.Empty: continue
            try:
                self._handle_item(entries, item)
            except Exception as e:
                logger.error(f"[VIDEO] {self.ip} 녹화 처리 실패: {e}")
            # 처리한 것을 다음 것이 올 때까지 붙잡지 않습니다(구간 시작에 딸린 앞 화면 목록은 녹화 1건에 수백 MB).
            item = None


# ============================================================================
# § [9/20] reader — 영상 수신  (나중 파일: port_cctv/reader.py)
# § 담은 것: RTSP 수신기(FrameReader: GStreamer·ffmpeg VAAPI·OpenCV), 처리 속도 맞추기(FramePacer)
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media)만
# ============================================================================
class FrameReader:
    """모든 카메라 공통 영상 수신기. 이벤트가 stream_reader를 바꾸지 않으면 이 수신기로 받습니다(BaseEventDetector.stream_spec).

    카메라마다 같은 방식이고, 다른 것은 숫자 두 개(max_fps 초당 장수, source_max_width 그림 가로 상한)뿐입니다.
    카메라가 자기 이벤트들이 적어 둔 값을 모아 정합니다(Camera._reader_spec).
    - GStreamer(기본): GPU 디코딩 → GPU 메모리에 있을 때 초당 max_fps장만 남김(버리기만 하고 같은 그림을 복제하지 않음)
      → GPU에서 크기 조절·NV12 → 남긴 장만 내려받기 → 1장짜리 대기 칸(파이썬이 늦게 읽으면 다 만든 오래된 그림을
      통째로 버려 디코더·네트워크 수신이 멈추지 않음) → 파이프 → 파이썬(1MB 파이프, 미리 잡아 둔 버퍼에 바로 읽기)
    - 대체 경로(GStreamer가 안 될 때): FFmpeg VAAPI 파이프 → OpenCV. 대체 경로도 초당 max_fps장만 넘깁니다.
    - 읽는 쪽: read(include_source)는 (추론용 프레임, fid, 연결 여부[, 원본 프레임]), get_frame_meta(fid)는 받은 시각 등입니다.
    자기 수신 방식이 있는 이벤트는 이 클래스를 물려받은 수신기를 씁니다(지금은 없음)."""
    # OpenCV 대체 경로에서 프레임 PTS(CAP_PROP_POS_MSEC)도 기록할지. 물려받은 수신기가 켜는 자리입니다.
    _OPENCV_PTS = False

    def __init__(self, url, ip, max_fps=None, source_max_width=720, inference_size=None, start=True):
        self.url = apply_camera_password(sanitize_camera_url(url))
        self.ip = ip
        # 초당 받는 장수 상한(None = 전부)과 디코더 출력(원본 프레임) 가로 상한. Camera._reader_spec이 정합니다.
        self.max_fps = max_fps
        self.source_max_width = source_max_width
        # 추론용 프레임 크기 상한 (w, h). None이면 원본 프레임을 그대로 추론에 씁니다.
        self.inference_size = inference_size
        # 추론용 프레임 축소 보간. 콘 전용 카메라는 이 프레임을 얼굴·녹화·화면에만 써서 Camera가 INTER_LINEAR로 바꿉니다.
        self.inference_interp = cv2.INTER_AREA
        self.frame = None
        self.source_frame = None
        self.source_shape = None
        self.fid = 0
        # 최신 프레임 1개만 들고, 받은 시각 같은 정보는 fid별 메타로 따로 둡니다.
        self.frame_meta = None
        self._frame_meta_history = deque(maxlen=256)
        self._seq = 0
        self._last_read_seq = 0
        self.running = True
        self.connected = False
        self.last_t = time.time()
        self.lock = threading.Lock()
        self.decode_cfg = SYS_CFG["video_decode"]
        self._decode_mode = "init"
        self._decode_restarts = 0
        self._pipeline_started_mono = time.monotonic()
        # GStreamer에서 첫 프레임을 연속으로 못 받으면 그 시각까지 GStreamer를 건너뜁니다(_run_gstreamer_pipe).
        self._gst_skip_until = 0.0
        self._gst_no_frame_count = 0
        # 끄는 중(종료 신호로 ffprobe가 끝남) 표시. _stopping이 한 번 읽고 지웁니다.
        self._probe_stopped_by_signal = False
        self._stream_warn_startup = 0
        self._stream_warn_runtime = 0
        self._stats_window_start = time.monotonic()
        self._stats_frames = 0
        self._stats_reads = 0
        self._stats_dropped = 0
        self._stats_dropped_total = 0

        if start:
            threading.Thread(target=self._run, daemon=True).start()

    def _publish_frame(self, fr, source_fr, pts=None, is_key=None):
        """디코딩된 최신 프레임으로 바꿉니다. 이전 프레임을 아무도 읽지 않았다면 드롭으로 셉니다(read).
        공통 수신기는 PTS 대신 받은 시각(recv_monotonic)을 남깁니다(_pts_meta)."""
        recv_mono = time.monotonic()
        with self.lock:
            self._seq += 1
            pts_meta = self._pts_meta(pts, recv_mono)
            self.fid += 1
            meta = {
                "fid": self.fid,
                "seq": self._seq,
                "pts": pts_meta["pts"],
                "pts_smoothed": pts_meta["pts_smoothed"],
                "frame_interval": pts_meta["frame_interval"],
                "pts_lag": pts_meta["pts_lag"],
                "is_key": is_key,
                "recv_monotonic": recv_mono,
                "recv_time": time.time(),
                "ring_dir": pts_meta["ring_dir"],
            }
            self.frame = fr
            self.source_frame = source_fr
            self.frame_meta = meta
            self._frame_meta_history.append(meta)
            self.last_t = time.time()
            self._stats_frames += 1
        self._maybe_log_stream_stats()

    def _pts_meta(self, pts, recv_mono):
        """프레임 메타의 PTS 칸. 공통 수신기는 PTS를 남기지 않습니다."""
        return {"pts": None, "pts_smoothed": None, "frame_interval": None, "pts_lag": None, "ring_dir": None}

    def _maybe_log_stream_stats(self):
        now = time.monotonic()
        elapsed = now - self._stats_window_start
        if elapsed < max(5.0, float(self.decode_cfg["stats_log_interval_sec"])):
            return
        with self.lock:
            frames, reads, dropped = self._stats_frames, self._stats_reads, self._stats_dropped
            pending = 1 if self._seq > self._last_read_seq else 0
            meta = self.frame_meta or {}
            self._stats_frames = self._stats_reads = self._stats_dropped = 0
            self._stats_window_start = now
        interval = meta.get("frame_interval")
        lag = meta.get("pts_lag")
        # 값이 있을 때만 붙입니다: PTS(GStreamer 경로는 없음), HEVC 경고(H.264면 늘 0).
        # reconnects는 처음 연결을 빼고 다시 연결한 횟수입니다(_decode_restarts는 연결할 때마다 셈).
        extra = ""
        if interval:
            extra += f" pts_interval_ms={interval * 1000:.2f}"
        if lag is not None:
            extra += f" pts_lag_ms={lag * 1000:.0f}"
        if self._stream_warn_startup or self._stream_warn_runtime:
            extra += f" hevc_warn_startup={self._stream_warn_startup} hevc_warn_runtime={self._stream_warn_runtime}"
        logger.info(
            "[STREAM STATS] CAM:%s mode=%s decode_fps=%.1f read_fps=%.1f dropped=%d dropped_total=%d "
            "pending=%d reconnects=%d%s",
            self.ip, self._decode_mode, frames / elapsed, reads / elapsed, dropped, self._stats_dropped_total,
            pending, max(0, self._decode_restarts - 1), extra
        )
    def get_frame_meta(self, fid):
        """fid에 해당하는 수신 PTS/드롭 정보를 돌려줍니다. 오래되어 밀려났으면 None입니다."""
        with self.lock:
            for meta in reversed(self._frame_meta_history):
                if meta["fid"] == fid:
                    return dict(meta)
        return None
    def _inference_frame(self, source_fr):
        """원본 프레임을 모델 입력(inference_size) 안에 비율 유지로 줄인 추론용 프레임. 이미 작거나 크기가 없으면 원본 그대로."""
        if not self.inference_size:
            return source_fr
        h, w = source_fr.shape[:2]
        in_w, in_h = self.inference_size
        ratio = min(in_w / float(w), in_h / float(h))
        if ratio >= 1.0:
            return source_fr
        size = (max(1, int(round(w * ratio))), max(1, int(round(h * ratio))))
        return cv2.resize(source_fr, size, interpolation=self.inference_interp)
    def read(self, include_source=False):
        with self.lock:
            if self._seq > self._last_read_seq:
                # 읽기 전에 덮어쓴 프레임은 최신 프레임 유지 정책으로 버려진 것입니다.
                if self._last_read_seq > 0:
                    skipped = self._seq - self._last_read_seq - 1
                    self._stats_dropped += skipped
                    self._stats_dropped_total += skipped
                self._last_read_seq = self._seq
                self._stats_reads += 1
            if include_source:
                return self.frame, self.fid, self.connected, self.source_frame
            return self.frame, self.fid, self.connected

    def _mask_pipeline_text(self, text):
        return re.sub(r"(?i)(rtsp://)([^/@\s]+)@", r"\1***@", str(text))

    def _short_external_output(self, text, limit=800):
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
        text = self._mask_pipeline_text(str(text or "").strip())
        text = re.sub(r"\s+", " ", text)
        if len(text) > limit:
            return text[:limit] + "..."
        return text

    def _ensure_clean_url(self, context):
        clean_url = sanitize_camera_url(self.url)
        if clean_url != self.url:
            logger.warning(
                f"[CAM:{self.ip}] {context} sanitized runtime stream URL: "
                f"{self._mask_pipeline_text(repr(self.url))} -> "
                f"{self._mask_pipeline_text(repr(clean_url))}"
            )
            self.url = clean_url
        return self.url

    def _drain_binary_log_pipe(self, pipe, line_buffer):
        try:
            for raw_line in iter(pipe.readline, b""):
                line = self._short_external_output(raw_line)
                if line:
                    line_buffer.append(line)
        except Exception:
            pass
        finally:
            try:
                pipe.close()
            except Exception:
                pass

    def _set_decode_pipeline(self, mode):
        """수신 경로가 (다시) 시작될 때: 경로 이름(통계 로그), 연결 횟수, 시작 시각."""
        self._decode_mode = mode
        self._decode_restarts += 1
        self._pipeline_started_mono = time.monotonic()

    def _open_capture(self):
        cap = cv2.VideoCapture()
        cap.open(self.url, cv2.CAP_FFMPEG, [
            cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_NONE,
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000,
            cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000,
        ])
        if cap.isOpened():
            self._set_decode_pipeline("opencv_ffmpeg_cpu")
        return cap

    def _should_use_ffmpeg_vaapi_pipe(self):
        backend = str(self.decode_cfg["backend"]).strip().lower()
        if backend in ("opencv", "cv2", "ffmpeg_opencv", "gstreamer", "gst", "gst_vaapi"):
            return False

        mode = str(self.decode_cfg["hw_acceleration"]).strip().lower()
        if mode in ("", "none", "off", "cpu", "false", "0"):
            return False

        if not sys.platform.startswith("linux"):
            return False

        hw_device = str(self.decode_cfg["hw_device"]).strip()
        if mode not in ("auto", "vaapi") or not hw_device or not os.path.exists(hw_device):
            return False

        return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))

    def _should_use_gstreamer_pipe(self):
        backend = str(self.decode_cfg["backend"]).strip().lower()
        if backend in ("opencv", "cv2", "ffmpeg_opencv", "ffmpeg", "ffmpeg_vaapi", "vaapi"):
            return False

        # 첫 프레임이 연속으로 안 나오면 5분 동안 GStreamer를 건너뜁니다.
        if time.time() < self._gst_skip_until:
            return False

        if backend not in ("auto", "gstreamer", "gst", "gst_vaapi"):
            return False

        if not sys.platform.startswith("linux"):
            return False

        gst_launch = shutil.which("gst-launch-1.0")
        gst_inspect = shutil.which("gst-inspect-1.0")
        if not gst_launch or not gst_inspect:
            return False

        return bool(shutil.which("ffprobe"))

    def _probe_stream_info(self):
        probe_url = self._ensure_clean_url("ffprobe")
        cmd = ["ffprobe", "-v", "error"]
        if probe_url.lower().startswith("rtsp://"):
            cmd.extend(["-rtsp_transport", "tcp", "-allowed_media_types", "video", "-stimeout", "5000000"])
        cmd.extend([
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,codec_name",
            "-of", "json",
            probe_url,
        ])

        try:
            result = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=8,
                text=True
            )
            out = (result.stdout or "").strip()
            err = (result.stderr or "").strip()
        except Exception as e:
            if not self.running:
                return None
            logger.warning(f"[CAM:{self.ip}] ffprobe stream info failed: {e}")
            return None

        if result.returncode != 0:
            if result.returncode in (-signal.SIGINT, -signal.SIGTERM) or not self.running:
                # 프로그램을 끌 때(Ctrl+C 신호로 ffprobe가 같이 끝남, rc=-2)는 실패가 아니므로 경고하지 않고,
                # 다른 수신 방법으로 넘어가지 않게 표시합니다(_stopping).
                self._probe_stopped_by_signal = True
                logger.debug(f"[CAM:{self.ip}] ffprobe stopped rc={result.returncode}")
                return None
            logger.warning(
                f"[CAM:{self.ip}] ffprobe stream info failed: rc={result.returncode} "
                f"stderr={self._short_external_output(err)} stdout={self._short_external_output(out)}"
            )
            return None

        try:
            data = json.loads(out)
            streams = data.get("streams", [])
            if not streams:
                raise ValueError("no video stream")
            stream = streams[0]
            width, height = int(stream.get("width") or 0), int(stream.get("height") or 0)
            codec = str(stream.get("codec_name") or "").strip().lower()
            if width > 0 and height > 0:
                return width, height, codec
        except Exception as e:
            logger.warning(
                f"[CAM:{self.ip}] ffprobe stream info parse failed: {e} "
                f"stdout={self._short_external_output(out)} stderr={self._short_external_output(err)}"
            )

        logger.warning(
            f"[CAM:{self.ip}] ffprobe returned no usable video info: "
            f"stdout={self._short_external_output(out)} stderr={self._short_external_output(err)}"
        )
        return None

    def _probe_stream_shape(self):
        info = self._probe_stream_info()
        if info is None:
            return None
        width, height, _ = info
        return width, height

    def _scaled_output_shape(self, width, height):
        """디코더 출력(원본 프레임) 크기. 가로 source_max_width(기본 720) 이하로 비율 유지 축소하고 확대는 하지 않습니다.
        1280x720 출력은 30fps 카메라에서 VAAPI 다운로드가 실시간을 못 따라가 지연이 누적됩니다.
        콘은 720폭에서 너무 작아 잡히지 않아(최고 0.02, 1920폭 0.77) 콘 카메라만 원본 폭을 씁니다."""
        max_w = int(self.source_max_width)
        if width <= max_w:
            return width, height
        ratio = max_w / float(width)
        out_height = max(2, int(round((height * ratio) / 2.0) * 2))
        return max_w, out_height

    def _ffmpeg_keep_filter(self):
        """FFmpeg에서 초당 max_fps장만 남기는 select 필터(제한이 없으면 ""). 1/max_fps초 칸마다 첫 프레임 하나만 남겨
        버리기만 하고 원래 PTS는 그대로 둡니다. 15fps → 10장처럼 나눠떨어지지 않아도 초당 max_fps장이 남습니다."""
        if not self.max_fps:
            return ""
        rate = f"{float(self.max_fps):g}"
        return f"select=isnan(prev_selected_t)+gt(floor(t*{rate})\\,floor(prev_selected_t*{rate}))"

    def _gst_element_exists(self, element_name):
        try:
            subprocess.run(
                ["gst-inspect-1.0", element_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
                check=True
            )
            return True
        except Exception:
            return False

    def _first_gst_element(self, candidates):
        for element_name in candidates:
            if self._gst_element_exists(element_name):
                return element_name
        return None

    def _select_gstreamer_decoder(self, codec):
        codec = str(codec or "").strip().lower()
        mode = str(self.decode_cfg["hw_acceleration"]).strip().lower()
        allow_hw = mode not in ("", "none", "off", "cpu", "false", "0")

        if codec in ("h264", "avc1"):
            depay, parser = "rtph264depay", "h264parse"
            # VA 플러그인(vah*)을 먼저 씁니다. 단말기(GStreamer 1.20)에서 vaapih*dec는 첫 프레임을 받지 못해 CPU로 넘어갔습니다.
            hw_candidates = ["vah264dec", "vaapih264dec"]
            cpu_candidates = ["avdec_h264", "openh264dec"]
        elif codec in ("hevc", "h265"):
            depay, parser = "rtph265depay", "h265parse"
            hw_candidates = ["vah265dec", "vaapih265dec"]
            cpu_candidates = ["avdec_h265"]
        else:
            return None

        decoder = None
        decoder_kind = "cpu"
        if allow_hw:
            decoder = self._first_gst_element(hw_candidates)
            decoder_kind = "vaapi" if decoder else "cpu"
        if decoder is None:
            decoder = self._first_gst_element(cpu_candidates)
        if decoder is None:
            return None

        return depay, parser, decoder, decoder_kind

    def _gstreamer_cmd(self, codec, out_w, out_h):
        """공통 GStreamer 수신 명령(모든 카메라 같은 순서). 이 코덱을 풀 디코더가 없으면 (None, None)."""
        decoder_info = self._select_gstreamer_decoder(codec)
        if decoder_info is None:
            return None, None
        depay, parser, decoder, decoder_kind = decoder_info
        latency_ms = int(self.decode_cfg["gstreamer_latency_ms"] or 50)
        protocols = str(self.decode_cfg["gstreamer_protocols"] or "tcp").strip().lower()

        cmd = [
            "gst-launch-1.0", "-q",
            "rtspsrc", f"location={self.url}", f"protocols={protocols}",
            f"latency={latency_ms}", "drop-on-latency=true", "tcp-timeout=3000000",
            "!", depay,
            "!", parser,
            "!", decoder
        ]
        # 1) 디코딩 직후 초당 max_fps장만 남깁니다. 버린 장은 크기 조절·변환을 하지 않습니다.
        #    drop-only·max-rate는 GStreamer 1.20에서 프레임 속도 정보가 없는 카메라(Hanwha, framerate 0/1)면
        #    assertion으로 죽어(4호기 11/27) 고정 속도로 맞춥니다. 카메라가 이보다 느리면 같은 그림을 복제합니다.
        if self.max_fps:
            cmd.extend(["!", "videorate", "!", f"video/x-raw,framerate={max(1, int(round(float(self.max_fps))))}/1"])
        # 2) 크기 조절·NV12(CPU). vah264dec 출력을 vaapipostproc로 줄이면 1.20에서 0장이라(4호기 11/27) 쓰지 않습니다.
        #    videoconvert는 디코더 출력을 파이썬이 읽기 좋은 촘촘한(Dense) NV12로 폅니다(스트라이드 찌그러짐 방지).
        cmd.extend([
            "!", "videoconvert",
            "!", "videoscale",
            "!", f"video/x-raw,format=NV12,width={out_w},height={out_h}"
        ])
        # 3) 1장짜리 대기 칸: 파이썬이 늦게 읽으면 다 만든 오래된 그림 한 장을 통째로 버립니다. 대기 칸이 없으면
        #    파이프에 막힌 동안 디코더·네트워크 수신까지 멈추고, 그 사이 패킷이 버려져 그림이 깨집니다.
        cmd.extend([
            "!", "queue", "max-size-buffers=1", "max-size-bytes=0", "max-size-time=0", "leaky=downstream",
            "!", "fdsink", "fd=1", "sync=false"
        ])
        return cmd, decoder_kind

    def _grow_pipe(self, pipe):
        """리눅스 파이프(기본 64KB)를 1MB로 키웁니다. 1920 프레임(약 3MB)을 약 48번이 아니라 3~4번에 읽어,
        읽을 때마다 파이썬 잠금(GIL)을 놓았다 다시 잡는 횟수를 줄입니다. 키우지 못하면(커널 상한 등) 그대로 둡니다."""
        if fcntl is None:
            return
        try:
            fcntl.fcntl(pipe.fileno(), getattr(fcntl, "F_SETPIPE_SZ", 1031), 1 << 20)
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    @staticmethod
    def _read_frame_into(pipe, view):
        """프레임 한 장(view 크기)을 파이프에서 미리 잡아 둔 버퍼에 바로 채웁니다. 다 채우기 전에 끝나면(EOF) False."""
        size, got = len(view), 0
        while got < size:
            n = pipe.readinto(view[got:])
            if not n:
                return False
            got += n
        return True

    def _run_gstreamer_pipe(self):
        info = self._probe_stream_info()
        if info is None:
            return False

        in_w, in_h, codec = info
        out_w, out_h = self._scaled_output_shape(in_w, in_h)
        self.source_shape = (in_w, in_h)

        # 파이프 전송량 50% 감축 (BGR: 3 bytes -> NV12: 1.5 bytes)
        frame_size = out_w * out_h * 3 // 2
        cmd, _ = self._gstreamer_cmd(codec, out_w, out_h)
        if cmd is None:
            return False

        proc = None
        # GStreamer 오류 출력은 파이프가 차서 멈추지 않게 따로 계속 읽어 둡니다(최근 30줄).
        gst_stderr_lines = deque(maxlen=30)
        gst_stderr_thread = None
        first_frame_timer = None

        try:
            # bufsize=0: 파이썬 버퍼를 거치지 않고 아래에서 미리 잡아 둔 버퍼에 바로 읽습니다(_read_frame_into).
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    bufsize=0)
            if proc.stderr is not None:
                gst_stderr_thread = threading.Thread(target=self._drain_binary_log_pipe, args=(proc.stderr, gst_stderr_lines), daemon=True)
                gst_stderr_thread.start()
            if proc.stdout is None:
                return False
            self._grow_pipe(proc.stdout)

            self.connected = True
            self._set_decode_pipeline("gstreamer_pipe_nv12")
            self.last_t = time.time()
            first_frame_logged = False
            # 파이프는 떴는데 첫 프레임이 안 나오면 읽기가 계속 멈춰 있으므로,
            # 10초 안에 첫 프레임이 없으면 프로세스를 끝내고 실패로 돌려줍니다(→ VAAPI/OpenCV 대체).
            first_frame_seen, no_first_frame = threading.Event(), threading.Event()

            def _no_first_frame(p=proc):
                if not first_frame_seen.is_set():
                    no_first_frame.set()
                    try:
                        p.kill()
                    except Exception:
                        pass
            first_frame_timer = threading.Timer(10.0, _no_first_frame)
            first_frame_timer.daemon = True
            first_frame_timer.start()

            # 프레임 한 장 크기의 버퍼를 한 번만 잡고 매 프레임 다시 씁니다(BGR 변환 결과는 새 배열이라 덮어써도 됨).
            buf = bytearray(frame_size)
            view = memoryview(buf)
            yuv_img = np.frombuffer(buf, dtype=np.uint8).reshape((out_h * 3 // 2, out_w))
            while self.running:
                if time.time() - self.last_t > WATCHDOG_TIMEOUT:
                    break

                if not self._read_frame_into(proc.stdout, view):
                    break

                # NV12 → BGR 변환
                source_fr = cv2.cvtColor(yuv_img, cv2.COLOR_YUV2BGR_NV12)
                self._publish_frame(self._inference_frame(source_fr), source_fr)
                if not first_frame_logged:
                    first_frame_logged = True
                    first_frame_seen.set()
                    self._gst_no_frame_count = 0

            if not first_frame_logged:
                # 프레임을 하나도 못 받았으면 성공이 아니라 실패: 다음 방식(VAAPI/OpenCV)으로 넘어가게 함
                # 연속 2번이면 5분 동안 GStreamer를 건너뜁니다(_should_use_gstreamer_pipe).
                count = self._gst_no_frame_count + 1
                self._gst_no_frame_count = count
                if count >= 2:
                    self._gst_skip_until = time.time() + 300.0
                reason = "first_frame_timeout" if no_first_frame.is_set() else "no_frame_before_exit"
                if gst_stderr_thread is not None:
                    gst_stderr_thread.join(timeout=0.5)
                logger.warning(f"[CAM:{self.ip}] GStreamer에서 영상 프레임을 받지 못했습니다({reason}, 연속 {count}회). "
                               f"다른 수신 방식으로 넘어갑니다. GStreamer 출력: {' | '.join(list(gst_stderr_lines)[-2:]) or '-'}")
                return False
            return True
        except Exception as e:
            logger.warning(f"[CAM:{self.ip}] GStreamer pipe failed: {e}")
            return False
        finally:
            if first_frame_timer is not None:
                first_frame_timer.cancel()
            self.connected = False
            if proc is not None:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

            if gst_stderr_thread is not None:
                try:
                    gst_stderr_thread.join(timeout=0.2)
                except Exception:
                    pass

    def _run_ffmpeg_vaapi_pipe(self):
        """대체 경로 1: FFmpeg VAAPI 디코딩. 초당 max_fps장만 먼저 남기고(버리기만, 복제 없음) 남은 장만 크기를 줄입니다."""
        shape = self._probe_stream_shape()
        if shape is None:
            return False

        in_w, in_h = shape
        out_w, out_h = self._scaled_output_shape(in_w, in_h)
        self.source_shape = (in_w, in_h)
        frame_size = out_w * out_h * 3
        hw_device = str(self.decode_cfg["hw_device"]).strip()

        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error"]
        if self.url.lower().startswith("rtsp://"):
            cmd.extend(["-rtsp_transport", "tcp", "-stimeout", "3000000", "-fflags", "nobuffer", "-flags", "low_delay"])
        cmd.extend(["-hwaccel", "vaapi", "-hwaccel_device", hw_device, "-i", self.url, "-an"])

        vf_chain = []
        keep = self._ffmpeg_keep_filter()
        if keep:
            vf_chain.append(keep)
        if (out_w, out_h) != (in_w, in_h):
            vf_chain.append(f"scale={out_w}:{out_h}")
        if vf_chain:
            cmd.extend(["-vf", ",".join(vf_chain)])

        # passthrough: 고른 프레임만 내보냅니다(빈 시간을 같은 프레임 복제로 채우지 않음).
        cmd.extend(["-vsync", "passthrough", "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"])

        proc = None
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    bufsize=0)
            if proc.stdout is None:
                return False
            self._grow_pipe(proc.stdout)

            self.connected = True
            self._set_decode_pipeline("ffmpeg_vaapi_pipe")
            self.last_t = time.time()

            buf = bytearray(frame_size)
            view = memoryview(buf)
            while self.running:
                if time.time() - self.last_t > WATCHDOG_TIMEOUT:
                    break

                if not self._read_frame_into(proc.stdout, view):
                    break

                # 버퍼는 다음 프레임에 다시 쓰므로 프레임은 복사해 넘깁니다.
                fr = np.frombuffer(buf, dtype=np.uint8).reshape((out_h, out_w, 3)).copy()
                self._publish_frame(self._inference_frame(fr), fr)

            return True
        except Exception as e:
            logger.warning(f"[CAM:{self.ip}] FFmpeg VAAPI pipe failed: {e}")
            return False
        finally:
            self.connected = False
            if proc is not None:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

    def _stopping(self):
        """프로그램을 끄는 중인지(running False, 또는 종료 신호로 ffprobe가 끝남). 끄는 중에는 수신 경로가 끝나도
        경고하지 않고 다른 수신 방법(FFmpeg·OpenCV)으로 넘어가지 않습니다."""
        stopped = self._probe_stopped_by_signal
        self._probe_stopped_by_signal = False
        return stopped or not self.running

    def _run(self):
        while self.running:
            if self._should_use_gstreamer_pipe():
                used_gstreamer_pipe = self._run_gstreamer_pipe()
                if used_gstreamer_pipe:
                    continue
                if self._stopping():
                    time.sleep(0.2)
                    continue
                if not self.decode_cfg["fallback_to_cpu"]:
                    time.sleep(5)
                    continue
                logger.warning(f"[CAM:{self.ip}] GStreamer pipe unavailable; trying FFmpeg/OpenCV fallback")

            if self._should_use_ffmpeg_vaapi_pipe():
                used_vaapi_pipe = self._run_ffmpeg_vaapi_pipe()
                if used_vaapi_pipe:
                    continue
                if self._stopping():
                    time.sleep(0.2)
                    continue
                if not self.decode_cfg["fallback_to_cpu"]:
                    time.sleep(5)
                    continue
                logger.warning(f"[CAM:{self.ip}] VAAPI pipe unavailable; trying OpenCV FFmpeg reader")

            if self._stopping():
                continue
            self._run_opencv()

    def _run_opencv(self):
        """마지막 대체 경로: OpenCV(FFmpeg, CPU 디코딩). 프레임은 모두 디코딩(grab)하지만, 초당 max_fps장만
        BGR로 꺼내(retrieve) 줄인 뒤 넘깁니다(나머지는 BGR 변환·축소 없이 버림)."""
        cap = self._open_capture()
        if not cap.isOpened():
            logger.error(f" [CAM:{self.ip}] RTSP 연결 실패. 5초 후 재시도합니다.")
            time.sleep(5)
            return

        self.connected = True
        logger.info(f"[CAM:{self.ip}] 카메라 스트림 연결 성공.")
        self.last_t = time.time()
        last_slot = None

        try:
            while self.running and cap.isOpened():
                if time.time() - self.last_t > WATCHDOG_TIMEOUT:
                    logger.error(f" [CAM:{self.ip}] 카메라 수신 타임아웃({WATCHDOG_TIMEOUT}s). 재연결을 시도합니다.")
                    break

                if not cap.grab():
                    break
                if self.max_fps:
                    # 1/max_fps초 칸마다 첫 프레임 하나만 꺼냅니다.
                    slot = int(time.monotonic() * float(self.max_fps))
                    if slot == last_slot:
                        continue
                    last_slot = slot
                ret, fr = cap.retrieve()
                if not ret or fr is None:
                    continue

                disp_w, disp_h = self._scaled_output_shape(fr.shape[1], fr.shape[0])
                if (disp_w, disp_h) != (fr.shape[1], fr.shape[0]):
                    fr = cv2.resize(fr, (disp_w, disp_h), interpolation=cv2.INTER_AREA)
                pts = None
                if self._OPENCV_PTS:
                    pos_msec = cap.get(cv2.CAP_PROP_POS_MSEC)
                    pts = pos_msec / 1000.0 if pos_msec and pos_msec > 0 else None
                self._publish_frame(self._inference_frame(fr), fr, pts=pts)
        finally:
            self.connected = False
            try: cap.release()
            except Exception as e: logger.error(f"카메라 리소스 해제 중 예외: {e}")


class FramePacer:
    """AI 처리 간격 맞추기(초당 target_fps번 이하, CameraWorker).

    직전 처리 뒤 1/target_fps초가 안 돼 도착한 프레임을 버리면, 도착 간격이 조금만 흔들려도 10장 중 3~4장이
    버려집니다. 그래서 버리지 않고 처리할 시각까지 기다렸다가 그때의 최신 프레임을 처리합니다.
    늦게 온 만큼은 다음 한 번에서만 당겨 써서 평균은 target_fps를 넘지 않습니다."""

    def __init__(self):
        self.next_due = None

    def delay(self, now):
        """지금 처리하려면 기다려야 할 초(0이면 바로 처리)."""
        return 0.0 if self.next_due is None else max(0.0, self.next_due - now)

    def processed(self, now, interval):
        """처리를 시작했다고 기록합니다. 다음 처리 시각 = max(예정 시각, 지금 - 간격) + 간격."""
        start = now if self.next_due is None else max(self.next_due, now - interval)
        self.next_due = start + interval


# 이벤트가 stream_reader에 적는 수신기 이름 → 클래스(Camera._reader_spec). 새 수신기를 만들면 여기에 더합니다.
# 이름 문자열로 globals()를 찾지 않아 나중에 모듈로 나눠도 그대로 됩니다.
READER_CLASSES = {"FrameReader": FrameReader}


# ============================================================================
# § [10/20] events_base — 판정기 공통  (나중 파일: port_cctv/events/base.py)
# § 담은 것: 판정기 기반 클래스(BaseEventDetector), ROI 안 판정, topdown 트랙 가리기 번호 바꾸기
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader)만
# § 나눌 때: 판정기는 이 섹션과 그 위만 씀(Camera·관제 전송을 직접 부르지 않음)
# ============================================================================
def fps_cap(value, default):
    """설정의 초당 장수 상한. 0 이하면 제한 없음(None), 읽을 수 없으면 default."""
    try:
        value = float(default if value is None else value)
    except (TypeError, ValueError):
        value = float(default)
    return value if value > 0 else None


class FrameContext:
    """판정기 입력(frame_inputs)을 만들 때 쓰는 이번 프레임 값. Camera._run_logic이 프레임마다 하나 만듭니다."""
    __slots__ = ("fr", "fid", "t_main", "t_topdown", "yt_snapshot")

    def __init__(self, fr, fid, t_main, t_topdown, yt_snapshot):
        self.fr, self.fid, self.t_main, self.t_topdown, self.yt_snapshot = fr, fid, t_main, t_topdown, yt_snapshot


class BaseEventDetector:
    gui_name = "BASE"
    # ---- 영상 수신 이름표: 카메라가 자기 이벤트들의 이름표를 모아 수신기를 하나 만듭니다(Camera._reader_spec). ----
    # 새 이벤트는 아무것도 적지 않으면 공통 수신기(FrameReader)로 초당 video_decode.fps_limit(기본 10)장, 가로 720으로 받습니다.
    # 다르게 받아야 하는 이벤트만 아래 값(또는 stream_spec)을 바꿉니다.
    stream_reader = "FrameReader"    # 수신기 클래스 이름. 자기 수신 방식이 있는 이벤트만 바꿉니다(지금은 모두 공통 수신기).
    stream_max_width = 720           # 원본 그림 가로 상한(더 큰 그림이 필요한 이벤트만 키움)
    stream_all_frames = False        # True면 프레임을 줄이지 않고 모두 받습니다.
    # 같은 객체(추적 번호)에 같은 이벤트는 한 번만 냅니다. 위험이 이어지는 동안 쿨다운마다 다시 내야 하는 이벤트만 False.
    alarm_once_per_object = True
    cooldown_per_object = False   # True면 쿨다운을 카메라가 아니라 객체(추적 번호)마다 셉니다(12/01~12/07 YT 사람 진입이 씀)

    @classmethod
    def stream_spec(cls):
        """이 이벤트가 바라는 영상 수신 (수신기 이름, 초당 장수 상한(None = 전부), 원본 가로 상한)."""
        max_fps = None if cls.stream_all_frames else fps_cap(SYS_CFG["video_decode"]["fps_limit"], 10.0)
        return cls.stream_reader, max_fps, int(cls.stream_max_width)

    def __init__(self, config, roi_poly=None, roi_lines=None):
        self.config = config
        self.roi_poly = np.array(roi_poly, dtype=np.int32) if roi_poly and len(roi_poly) >= 3 else np.empty((0, 2), dtype=np.int32)
        self.roi_lines = roi_lines or []

    def process(self, tracks, track_map, frame, fid, **kwargs):
        return []

    # ---- Camera._run_logic이 부르는 훅: 이벤트 이름으로 가르지 않고 판정기가 자기 입력·알람 전 확인·저장 전후 일을 정합니다.
    #      새 이벤트는 필요한 훅만 재정의합니다(기본은 아무것도 하지 않음). ----
    def frame_inputs(self, cam, ctx):
        """process()에 넘길 kwargs(이번 프레임, ctx = FrameContext). 기본은 사진 가리기용 추적(privacy_tracks)만."""
        return {'privacy_tracks': ctx.t_main}

    def claim(self, camera_key, now, cooldown):
        """카메라 쿨다운을 지난 이벤트를 정말 낼지(묶음·공용 쿨다운). False면 이번 이벤트는 내지 않습니다."""
        return True

    def on_fired(self, ev):
        """이벤트를 내기로 정한 직후(사진·알람 전)."""

    def before_save(self, cam, ev, event_id, event_name):
        """사진 저장 전에 예약할 일. 반환 (OCR 결과 폴더, OCR Future), 없으면 (None, None)."""
        return None, None

    def companions(self, camera_key, event_id, trace):
        """사진 저장 뒤 묶인 다른 카메라 그 순간 사진. 반환 dict(이벤트 meta group_companions), None이면 남기지 않음."""
        return None


def point_in_polygon(poly, x, y):
    inside, n = False, len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
            inside = not inside
    return inside


def topdown_privacy_tracks(t_topdown):
    """YT topdown 트랙을 개인정보 블러용 메인 모델 번호(사람·차량)로 바꿉니다(트랙이 없으면 None)."""
    rows = []
    for t in (t_topdown if t_topdown is not None else []):
        class_id = TOPDOWN_PRIVACY_CLASS.get(int(t[6]))
        if class_id is not None:
            rows.append([float(t[0]), float(t[1]), float(t[2]), float(t[3]), int(t[4]), float(t[5]), class_id])
    return np.asarray(rows, dtype=float).reshape(-1, 7)


def save_group_companions(group, source_key, event_id):
    """묶음 카메라 한 대에서 이벤트가 나면 묶인 나머지 카메라도 같은 이벤트로 함께 남깁니다(같은 객체인지는 따지지 않음).
    group은 묶음 판정기(ConeNgGroup·SeaSideGroup: KIND, RECORDERS, members, video). 카메라마다 그 순간 녹화 화면
    (VideoRecorder 최근 화면) 1장을 events/<KIND>/<그룹>/companions/<event_id>/에 저장하고, 묶음 4분할 영상 meta에
    event_id를 남깁니다. 반환 {카메라 키: 사진 경로}(이벤트 meta의 group_companions)."""
    if group is None:
        return {}
    out = {}
    for key in group.members:
        if key == source_key or key not in group.RECORDERS:
            continue
        recorder = group.RECORDERS[key][0]
        with recorder.lock:
            item = recorder.buffer[-1] if recorder.buffer else None
        if item is None:
            continue
        path = os.path.join(EVENT_ROOT_DIR, "events", group.KIND, safe_id_part(group.name), "companions",
                            str(event_id), f"{safe_id_part(key)}.jpg")
        IMAGE_SAVER_POOL.submit(_write_image_file, path, item[0], "group_companion", event_id)
        out[key] = path
    if group.video is not None:
        group.video.event_ids.append(event_id)
    logger.info(f"[{group.KIND.upper()}] group={group.name} event_id={event_id} 이벤트 카메라={source_key} "
                f"함께 저장={sorted(out)}")
    return out


class EventGroup:
    """같은 크레인 카메라 묶음(콘·트럭출발·해측·PPE)의 기반 클래스. 같은 객체인지는 따지지 않습니다(사용자 결정).
    - 묶음 이름: 설정 groups에서 이 카메라가 든 묶음, 없으면 자기 카메라 키(1대 묶음)
    - 등록부(_groups)는 하위 클래스마다 따로 둡니다(__init_subclass__). 카메라 워커 스레드들이 같이 부르므로 잠금 안에서 만듭니다.
    - scope를 주면 (scope, 묶음 이름)으로 따로 둡니다(PPE는 안전모·조끼가 서로 막지 않게 이벤트마다).
    - 하위 클래스가 정할 것: KIND(묶음 결과 폴더 events/<KIND>/<묶음>/), RECORDERS(카메라 키 -> (VideoRecorder, cam_id)),
      START_LOG(묶음을 처음 만들 때 남길 로그, {name}·{members}). 로그에 더 넣을 묶음은 start_log를 재정의"""
    KIND = "group"
    RECORDERS = {}
    START_LOG = "[GROUP] 묶음 '{name}' 시작 (카메라 {members})"

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        cls._groups = {}
        cls._registry_lock = threading.Lock()

    @classmethod
    def for_camera(cls, camera_key, cfg, scope=None):
        name = next((g for g, members in (cfg.get("groups") or {}).items() if camera_key in members), camera_key)
        key = name if scope is None else (scope, name)
        with cls._registry_lock:
            if key not in cls._groups:
                cls._groups[key] = cls(name, cfg)
                logger.info(cls.start_log(name, (cfg.get("groups") or {}).get(name, [camera_key]), scope, cfg))
            return cls._groups[key]

    @classmethod
    def start_log(cls, name, members, scope, cfg):
        """묶음을 처음 만들 때 남길 로그 한 줄."""
        return cls.START_LOG.format(name=name, members=members)

    def __init__(self, name, cfg):
        self.name, self.cfg = name, cfg
        self.lock = threading.Lock()
        self.video = None   # 묶음 4분할 영상(만드는 묶음만). save_group_companions가 event_id를 붙임

    @property
    def members(self):
        return (self.cfg.get("groups") or {}).get(self.name) or []

    def claim(self, camera_key, now):
        """이 카메라가 이벤트를 내도 되는지(묶음 쿨다운). 기본은 쿨다운 없음."""
        return True

    def on_event(self, camera_key, event_id):
        """이벤트를 낸 뒤: 묶인 카메라가 2대 이상이면 나머지 카메라 그 순간 사진을 남깁니다."""
        return save_group_companions(self, camera_key, event_id) if len(self.members) >= 2 else {}


class SourceFrameDetector(BaseEventDetector):
    """원본 프레임(큰 그림에서 콘·컨테이너를 찾음)과 카메라 시각(카메라 여러 대를 같은 시간축으로 묶음)을 받는 판정기(콘 NG·작업중 트럭출발).
    group_class(묶음 판정기)의 이름 있는 묶음에 든 카메라면 이벤트 뒤 나머지 카메라 그 순간 사진을 함께 남깁니다."""
    group_class = None

    # 카메라 ROI는 use_camera_roi가 켜졌을 때만 씁니다(12/15 사용자 "언더 이벤트들은 roi 이용을 하지않는다", 기본 끔).
    # 넣는 값(처음 만들 때·_inject_roi_to_handlers)은 받아 두어 설정만 켜면 다시 씁니다.
    @property
    def roi_poly(self):
        return self._camera_roi if self.config.get("use_camera_roi", False) else np.empty((0, 2), dtype=np.int32)

    @roi_poly.setter
    def roi_poly(self, value):
        self._camera_roi = value

    def frame_inputs(self, cam, ctx):
        meta = cam.current_frame_meta or {}
        camera_time_of = getattr(cam.reader, 'camera_time_of', None)
        return {
            'privacy_tracks': ctx.t_main,
            'camera_key': cam.camera_key,
            'source_frame': cam.reader.source_frame,
            # PTS가 없는 GStreamer 수신(콘 카메라 기본)은 같은 기준(PC monotonic)의 받은 시각을 씁니다.
            'camera_time': (camera_time_of(meta.get("pts")) if callable(camera_time_of) and meta.get("pts") is not None
                            else meta.get("recv_monotonic")),
        }

    def companions(self, camera_key, event_id, trace):
        group_name = trace.get('group')
        if self.group_class is None or not group_name or group_name == camera_key:
            return None
        # 묶음 카메라: 나머지 카메라도 같은 이벤트로 그 순간 화면을 함께 남깁니다(남긴 것이 없어도 빈 dict를 meta에 둠).
        return save_group_companions(self.group_class._groups.get(group_name), camera_key, event_id)


class TopdownDetector(BaseEventDetector):
    """topdown(또는 한진 사람 모델) 추적 결과를 받는 판정기(YT·해측·안전모·조끼).
    사진 가리기는 그 트랙을 메인 모델 번호(사람·차량)로 바꿔 씁니다(topdown_privacy_tracks)."""

    def frame_inputs(self, cam, ctx):
        return {
            'privacy_tracks': topdown_privacy_tracks(ctx.t_topdown),
            'topdown_tracks': ctx.t_topdown,
            'camera_key': cam.camera_key,
        }


# ============================================================================
# § [11/20] cone_ng — 콘 미제거 출차(cone_ng)  (나중 파일: port_cctv/events/cone_ng.py)
# § 담은 것: 카메라별 착지 상태, 묶음 판정(ConeNgFusion·ConeNgGroup), 콘 관측기, 4분할 영상, ConeNgDetector
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader, events_base)만
# ============================================================================
# 콘 미제거 출차(cone_ng) 판정 + NG 때 컨테이너 번호 OCR
# 크레인 한 차선을 보는 카메라들(event_config.cone_ng.groups)이 판정기(ConeNgFusion) 하나를 함께 씁니다.
# 카메라마다: 원본 프레임 → 컨테이너 검출(side.dxnn) → 컨테이너 아래 두 모서리 크롭 → 콘 검출(cone.dxnn) → ConeCameraObs.
# NG가 나면 착지해 있는 동안 모아 둔 원본 컨테이너 크롭으로 번호를 읽습니다(별도 스레드, 이벤트 폴더 container_ocr.json).
# 아래 판정 로직(CONE_NG_DEFAULTS ~ ConeNgFusion)은 콘 판정 담당자 코드(cone_ng.py v4)를 옮긴 것입니다.
# 고칠 때는 그쪽 단위 테스트(test_cone_ng.py)를 이 코드에 대해 다시 돌립니다.
CONE_NG_DEFAULTS = dict(
    container_conf=0.7,    # container/tank box threshold (white reefers score 0.75-0.85; the false boxes
                           # that a higher value used to hide are now removed by the size gates and the
                           # landed-container lock below)
    min_w_frac=0.3,        # ignore far background containers narrower than this (fraction of frame width)
    full_frame_frac=(0.97, 0.7),  # ignore boxes this wide AND this tall: the model's whole-road false box
    bottom_edge_frac=0.98, # ignore boxes reaching the bottom of the frame: trucks in the near lane, and a
                           # camera whose view swung away (PTZ / shake) for a few seconds
    cone_conf=0.05,        # cone (cone.dxnn) threshold inside the corner crops
    smooth_n=5,            # median over the last N samples (box jitter) ...
    gap_reset_sec=0.5,     # ... restarted after a detection gap this long, so old positions don't linger
    desc_min_frac=0.05,    # bottom edge must come down >= 5% of frame height before a landing counts ...
    top_edge_frac=0.03,    # ... or the container first shows up touching the top of the frame (lowered in from
                           #     above; with a tight framing only its last few cm of descent are visible) and
                           #     has not travelled sideways (a truck driving in with a container has)
    desc_top_follow=0.3,   # 12/21: ... and the top edge must come down too, by this fraction of the bottom's drop. A bottom
                           # that drops while the top stays is a container standing on a truck uncovered by a truck passing in
                           # the near lane (3호기 230 11:50:41: bottom 616→688, top 293→288 → false landing → cone NG).
                           # 0.3 not 0.5: a real landing (4호기 241 12/20 02:38:58) only cleared at 0.51 (12/21 user).
                           # A container lowered in through the top edge still counts by top_edge_frac. 0 = off
    still_frac=0.01,       # max cx / bottom range (fraction of frame w / h) during landed_sec
    still_max_gap=0.6,     # ... with no detection gap longer than this inside the window (a terminal judging
                           # every 2-3rd frame of 7.5 fps leaves 0.40 s gaps)
    landed_sec=1.5,
    chassis_gap_frac=0.0,  # 12/18: not landed while its bottom is this far (fraction of frame h) above the top of every
                           # chassis under it (hanging over an empty chassis, 12/16 13:20 2호기 220: +0.36). Landed seen at
                           # -0.04 (1호기) .. -0.10 (2호기): the side view puts the container bottom inside the chassis box.
                           # No chassis box = video-only as before (1호기 212·213 rarely see one)
    lift_frac=0.03,        # bottom edge rising this much after landing (while not moving sideways) = lifted again
    height_tol_frac=0.06,  # while moving sideways the bottom may drift this much (perspective as the truck pulls
                           # away: 20-37 px seen); beyond it the container left the chassis height (spreader)
    move_frac=0.02,        # horizontal shift from the landed position = truck starts moving (38 px at 1920)
    frame_edge_px=10,      # a box edge this close to the frame edge is cut off there: its corner is not used for the
                           # shift (NPU boxes stop 4-9 px short of the edge)
    rest_frac=0.005,       # last time the unsmoothed corners were this close to the landed position = it was
                           # still standing (the "cone before the move" window ends there)
    depart_sec=2.0,        # it is a departure once it has kept moving this long, or ...
    line_up_max_frac=0.08, # ... has travelled this far (154 px at 1920; lining-up moves seen: 30-90 px).
    stop_sec=0.5,          # A stop (shift changing < stop_frac of W over stop_sec) before either is the driver
    stop_frac=0.003,       # lining up under the crane: re-anchor there, not a departure
    lineup_sec=10.0,       # 12/21 user: a move that starts within this long after landing is a departure only once it has
                           # travelled line_up_max_frac; depart_sec does not end it. A loading YT lining up slowly under the
                           # crane (2호기 221 02:01:28, 222 02:31:06, 4호기 240 06:21:09 on 12/21: cones fitted, then lifted)
                           # is not a departure. A stop still re-anchors as before. 0 = off. Do not raise above 10: the real
                           # 2호기 221 01:44:26 alarm moved 11.6 s after landing. With the code defaults (depart_sec 2.0,
                           # line_up_max_frac 0.08) a slow real departure (~15 px/s) can be ~5.5 s later (synthetic, review)
    landed_jump_frac=0.12, # landed and not leaving yet: a box whose left / right / top edge jumped this far (fraction of
                           # frame w / h) from the previous sample is another object (a whole-row box, the spreader, a truck
                           # in the near lane), not ours moving: ignored like an occlusion. 12/04 2호기 replay: 21 of 27 cone
                           # NGs on a container that never left came from such boxes (1-10 in a row, jumps 0.25-0.65); real
                           # departures moved <= 0.08 per sample before the departure was decided. Cost: a burst of 2-3+
                           # such boxes while the truck is really pulling away loses that departure (session resets)
    cone_window_sec=2.0,   # ARMED banner: cones seen this recently ...
    cone_min_hits=3,       # ... on at least this many camera samples
    cone_min_strong=2,     # ... of which at least this many at cone_strong_conf or more
    cone_strong_conf=0.6,  # 12/03 0.3 → 0.6 (2호기 시험 설정); real cones on a standing container score 0.4-0.8
    cone_corner_dx=0.08,   # a cone sits at a bottom corner: centre within 8% of box width of x1 or x2 ...
    cone_dy=(-0.2, 0.085), # ... and near the bottom edge (fraction of box height, + = below the edge).
                           # The chassis rear bracket under the corner sits at +0.10..+0.15.
    cone_hold_sec=2.0,     # NG, per camera: dense cones (as above) in the 2 s before that camera saw the move ...
    carry_sec=3.0,         # ... and the cone seen again on that camera's corner within 3 s after it moved
    carry_min_hits=1,      #     (an attached cone travels with the container; one held by a lasher does not)
    carry_min_conf=0.6,    # 12/03 0.3 → 0.6 (2호기 시험 설정); chassis brackets on a moving truck score 0.03-0.55
    end_sec=3.0,           # no container on any camera this long = session over
)


@dataclass
class ConeCameraObs:
    cam: str
    t: float                      # common time base (seconds) shared by all cameras of the group
    frame_wh: tuple
    containers: list              # [{'xyxy': [x1,y1,x2,y2], 'conf': float}]
    cones: list                   # [{'xyxy': ..., 'conf': float, 'object_index': index into containers}]
    chassis: tuple = ()           # [{'xyxy': ..., 'conf': float}] side model chassis boxes (7-class side)


class ConeCameraState:
    """Follows the main container in one camera and derives descended / landed / lifted / departed."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.reset()

    def reset(self):
        self.box = None
        self.raw = deque(maxlen=self.cfg['smooth_n'])
        self.hist = deque()           # (t, cx, bottom) smoothed
        self.last_seen = None
        self.min_bottom = None
        self.min_top = None           # smoothed top edge when min_bottom was taken (desc_top_follow)
        self.descended = False
        self.anchor = None            # (t, cx, bottom, x1, x2) where it landed (or last lined up)
        self.moving_since = None
        self.departed_t = None
        self.rest_t = None            # last time it stood at the landed position (raw corners)
        self.shift_hist = deque()     # (t, shift) while landed, for stop detection
        self.repositions = 0
        self.cone_ts = deque()        # (t, best corner-cone score) per sample
        self.cone_boxes = deque()     # (t, [{'xyxy', 'conf'}]) corner cones per sample, for the NG report
        self.entry = None             # first sighting: {'top': touched the top edge, 'cx': [min, max] since}
        self.hang_t = None            # last time it was seen hanging above the chassis under it (chassis_gap_frac)
        self.hang_logged = False
        self.top_block_logged = False   # desc_top_follow block logged once per session

    @property
    def landed(self):
        return self.anchor is not None

    def _pick(self, containers, w, h):
        fw, fh = self.cfg['full_frame_frac']
        conf = self.cfg['container_conf']

        def ok(c):
            bw, bh = c['xyxy'][2] - c['xyxy'][0], c['xyxy'][3] - c['xyxy'][1]
            return (c['conf'] >= conf and bw >= self.cfg['min_w_frac'] * w
                    and not (bw >= fw * w and bh >= fh * h)
                    and c['xyxy'][3] < self.cfg['bottom_edge_frac'] * h)
        good = [(i, c) for i, c in enumerate(containers) if ok(c)]
        if not good:
            return None, None
        if self.box is not None:
            i, c = max(good, key=lambda ic: calculate_iou(ic[1]['xyxy'], self.box))
            if calculate_iou(c['xyxy'], self.box) > 0.3 and not self._jumped(c['xyxy'], w, h):
                return i, c
            if self.anchor is not None:
                # Landed: stay on that container. Another big box (a truck passing in the near lane)
                # while ours is hidden is an occlusion, not our container moving.
                return None, None
        area = lambda c: (c['xyxy'][2] - c['xyxy'][0]) * (c['xyxy'][3] - c['xyxy'][1])
        return max(good, key=lambda ic: area(ic[1]))

    def update(self, o):
        cfg, (w, h), t = self.cfg, o.frame_wh, o.t
        idx, c = self._pick(o.containers, w, h)
        if c is None:
            if self.last_seen is not None and t - self.last_seen >= cfg['end_sec']:
                self.reset()
            return
        if self.anchor is None and self.box is not None and calculate_iou(c['xyxy'], self.box) <= 0.3:
            # Not landed yet and the tracked box became another object (e.g. a truck passing in the
            # near lane, then ours): start this object's descent evidence afresh.
            last_seen = self.last_seen
            self.reset(); self.last_seen = last_seen
        if self.last_seen is not None and t - self.last_seen > cfg['gap_reset_sec']:
            self.raw.clear()  # after a gap the median must not be held at the old position
        cx_now = (c['xyxy'][0] + c['xyxy'][2]) / 2
        if self.entry is None:
            self.entry = dict(top=c['xyxy'][1] <= cfg['top_edge_frac'] * h, cx=[cx_now, cx_now])
        else:
            self.entry['cx'] = [min(self.entry['cx'][0], cx_now), max(self.entry['cx'][1], cx_now)]
        self.box, self.last_seen = c['xyxy'], t
        x1, y1, x2, y2 = c['xyxy']
        self.raw.append(((x1 + x2) / 2, y2, x1, x2, y1))
        cx, bottom = median(p[0] for p in self.raw), median(p[1] for p in self.raw)
        top = median(p[4] for p in self.raw)
        sx1, sx2 = median(p[2] for p in self.raw), median(p[3] for p in self.raw)
        self.hist.append((t, cx, bottom))
        while self.hist and self.hist[0][0] < t - 10.0:
            self.hist.popleft()

        corner = [k for k in o.cones if k.get('object_index') == idx
                  and k['conf'] >= cfg['cone_conf'] and self._at_corner(c['xyxy'], k['xyxy'])]
        if corner:
            self.cone_ts.append((t, max(k['conf'] for k in corner)))
            mid = (c['xyxy'][0] + c['xyxy'][2]) / 2
            self.cone_boxes.append((t, [{'xyxy': list(k['xyxy']), 'conf': k['conf'], 'box': list(c['xyxy']),
                                         'side': 'left' if (k['xyxy'][0] + k['xyxy'][2]) / 2 < mid else 'right'}
                                        for k in corner]))
        while self.cone_ts and self.cone_ts[0][0] < t - cfg['cone_hold_sec'] - 30.0:
            self.cone_ts.popleft()
        while self.cone_boxes and self.cone_boxes[0][0] < t - cfg['cone_hold_sec'] - 30.0:
            self.cone_boxes.popleft()

        if self.anchor is None:
            if self.min_bottom is None or bottom < self.min_bottom:
                self.min_bottom, self.min_top = bottom, top
            # Lowered by the spreader: it came down (or appeared at the top edge) without travelling
            # sideways. A truck driving in with its container travels sideways.
            e = self.entry
            still_sideways = e is not None and e['cx'][1] - e['cx'][0] < cfg['move_frac'] * w
            drop = bottom - self.min_bottom
            top_ok = not cfg['desc_top_follow'] or top - self.min_top >= cfg['desc_top_follow'] * drop
            came_down = (drop >= cfg['desc_min_frac'] * h and top_ok) or (e is not None and e['top'])
            if drop >= cfg['desc_min_frac'] * h and not top_ok and not self.top_block_logged:
                self.top_block_logged = True
                logger.info(f"[CONE_NG] {o.cam} 내려옴 아님: 아래 끝만 {drop:.0f}px({drop / h:.2f}) 내려오고 "
                            f"위 끝은 {(top - self.min_top) / drop:.2f}배(기준 {cfg['desc_top_follow']})")
            if came_down and still_sideways:
                self.descended = True
            gap = self._chassis_gap(c['xyxy'], bottom, o.chassis, h)
            if gap is not None and gap > cfg['chassis_gap_frac']:
                self.hang_t = t
            # Not landed if it hung above the chassis anywhere in the stillness window (a frame missing the chassis
            # box must not land it; 12/18 review. With no chassis box at all it lands on video alone, as before)
            hung = self.hang_t is not None and t - self.hang_t <= cfg['landed_sec']
            if self.descended and self._still(t, w, h) and hung and not self.hang_logged:
                self.hang_logged = True
                logger.info(f"[CONE_NG] {o.cam} 착지 미룸: 컨테이너가 샤시 위에 떠 있음(" + (
                    f"샤시 위 끝 − 아래 끝 {gap:+.2f}, 화면 높이 비율)" if gap is not None and gap > cfg['chassis_gap_frac']
                    else f"{t - self.hang_t:.1f}초 전, 지금 프레임은 샤시 안 보이거나 닿음)"))
            if self.descended and self._still(t, w, h) and not hung:
                self.anchor = (t, cx, bottom, sx1, sx2)
                self.rest_t = t
            return

        at, acx, abottom, ax1, ax2 = self.anchor
        if (self.moving_since is None and self.departed_t is None
                and bottom - abottom >= 0.5 * cfg['lift_frac'] * h and self._still(t, w, h)):
            # Landing was confirmed while it was still settling: re-anchor where it came to rest.
            self.anchor = (at, cx, bottom, sx1, sx2)
            at, acx, abottom, ax1, ax2 = self.anchor
        shift = self._shift(cx - acx, sx1, sx2, ax1, ax2, w, cfg['frame_edge_px'])
        if abottom - bottom >= cfg['lift_frac'] * h and abs(shift) < cfg['move_frac'] * w:
            # Spreader picked it up again: back to "hanging", needs a new descent to land.
            self.anchor, self.descended, self.min_bottom, self.min_top = None, False, bottom, top
            self.moving_since = self.departed_t = None
            self.shift_hist.clear()
            return
        if self.departed_t is not None:
            return
        if abs(self._shift(cx_now - acx, x1, x2, ax1, ax2, w, cfg['frame_edge_px'])) < cfg['rest_frac'] * w:
            self.rest_t = t
        self.shift_hist.append((t, shift))
        while self.shift_hist and self.shift_hist[0][0] < t - 2 * cfg['stop_sec']:
            self.shift_hist.popleft()
        # The truck carries the container at chassis height; a sideways move of a container that
        # left the chassis height is the spreader / trolley, not a departure.
        at_height = abs(bottom - abottom) < cfg['height_tol_frac'] * h
        if abs(shift) < cfg['move_frac'] * w or not at_height:
            self.moving_since = None
            return
        if self.moving_since is None:
            self.moving_since = t
            return
        lining_up = cfg['lineup_sec'] and self.moving_since - at <= cfg['lineup_sec']
        if abs(shift) >= cfg['line_up_max_frac'] * w or (t - self.moving_since >= cfg['depart_sec'] and not lining_up):
            self.departed_t = t  # a stall after this no longer cancels it
        elif t - self.moving_since >= cfg['stop_sec'] and self._stopped(t, shift, w):
            # Moved a little and stopped again: lining up under the crane, not leaving.
            self.anchor = (at, cx, bottom, sx1, sx2)
            self.moving_since = None
            self.shift_hist.clear()
            self.repositions += 1
            self.rest_t = t

    def _jumped(self, box, w, h):
        """Landed and not leaving yet: an edge that jumped far from the previous box means the box is another object,
        not ours moving (a truck pulling away moves a little per sample)."""
        if self.anchor is None or self.departed_t is not None:
            return False
        j, b = self.cfg['landed_jump_frac'], self.box
        return abs(box[0] - b[0]) > j * w or abs(box[2] - b[2]) > j * w or abs(box[1] - b[1]) > j * h

    @staticmethod
    def _chassis_gap(box, bottom, chassis, h):
        """(highest top of the chassis boxes under the container (overlapping >= 30% of its width) - its bottom) / h,
        > 0 = it hangs above them. None = no chassis under it."""
        bw = box[2] - box[0]
        tops = [k['xyxy'][1] for k in chassis if min(box[2], k['xyxy'][2]) - max(box[0], k['xyxy'][0]) >= 0.3 * bw]
        return (min(tops) - bottom) / h if tops else None

    def _stopped(self, t, shift, w):
        past = [p for p in self.shift_hist if p[0] <= t - self.cfg['stop_sec']]
        return bool(past) and abs(shift - past[-1][1]) < self.cfg['stop_frac'] * w

    @staticmethod
    def _shift(dcx, x1, x2, ax1, ax2, w, edge=3):
        """Horizontal shift of the container from where it landed, from the corners inside the frame.
        A box cut by the frame edge changes width as the truck moves, so its centre is unreliable."""
        s = [x1 - ax1] if x1 > edge and ax1 > edge else []
        s += [x2 - ax2] if x2 < w - edge and ax2 < w - edge else []
        if len(s) == 2:
            return min(s, key=abs) if s[0] * s[1] > 0 else 0.0  # both corners must move the same way
        return s[0] if s else dcx

    def _at_corner(self, box, cone):
        x1, _, x2, y2 = box
        bw, bh = x2 - x1, box[3] - box[1]
        cx, cy = (cone[0] + cone[2]) / 2, (cone[1] + cone[3]) / 2
        lo, hi = self.cfg['cone_dy']
        return min(abs(cx - x1), abs(cx - x2)) <= self.cfg['cone_corner_dx'] * bw and lo <= (cy - y2) / bh <= hi

    def _still(self, t, w, h):
        span = self.cfg['landed_sec']
        win = [p for p in self.hist if p[0] >= t - span]
        if not win or win[0][0] > t - 0.9 * span:
            return False
        if any(b[0] - a[0] > self.cfg['still_max_gap'] for a, b in zip(win, win[1:])):
            return False
        cxs, bs = [p[1] for p in win], [p[2] for p in win]
        return max(cxs) - min(cxs) <= self.cfg['still_frac'] * w and max(bs) - min(bs) <= self.cfg['still_frac'] * h

    def cones_dense(self, t, since):
        """Dense corner cones in [since, t] on this camera."""
        cs = [c for ts, c in self.cone_ts if since <= ts <= t]
        return (len(cs) >= self.cfg['cone_min_hits']
                and sum(c >= self.cfg['cone_strong_conf'] for c in cs) >= self.cfg['cone_min_strong'])

    def last_corner_cones(self, t):
        """NG 보고용: 모서리(왼쪽·오른쪽)마다 t 이전 carry_sec 안에서 마지막으로 찾은 콘 [{'xyxy', 'conf'}](원본 좌표).
        콘은 프레임마다 한쪽만 잡히기도 해서 마지막 한 프레임이 아니라 모서리별로 모읍니다. 그사이 트럭이 움직였으면
        그때 컨테이너의 같은 쪽 아래 모서리가 지금 상자(self.box)까지 옮겨 간 만큼 콘도 옮깁니다. 없으면 []."""
        latest = {}
        for ts, cones in reversed(self.cone_boxes):
            if ts > t:
                continue
            if ts < t - self.cfg['carry_sec'] or len(latest) == 2:
                break
            for k in cones:
                latest.setdefault(k['side'], k)
        out = []
        for side in ('left', 'right'):
            k = latest.get(side)
            if k is None:
                continue
            x1, y1, x2, y2 = k['xyxy']
            if self.box is not None:
                col = 0 if side == 'left' else 2
                dx, dy = self.box[col] - k['box'][col], self.box[3] - k['box'][3]
                x1, x2, y1, y2 = x1 + dx, x2 + dx, y1 + dy, y2 + dy
            out.append({'xyxy': [x1, y1, x2, y2], 'conf': k['conf']})
        return out

    def cone_departed_with_it(self, t):
        """This camera saw its container leave with a cone: dense cones just before it moved and the
        cone again on the moving corner afterwards."""
        ms, cfg = self.moving_since, self.cfg
        if self.departed_t is None or ms is None:
            return False
        rest = self.rest_t if self.rest_t is not None and self.rest_t <= ms else ms
        if not self.cones_dense(rest, rest - cfg['cone_hold_sec']):  # while it was still standing
            return False
        carried = [c for ts, c in self.cone_ts if ms <= ts <= min(t, ms + cfg['carry_sec'])
                   and c >= cfg['carry_min_conf']]
        return len(carried) >= cfg['carry_min_hits']

    def cone_evidence(self, t):
        """Corner-cone numbers behind the departure check, for the NG / DEPARTED_OK records (same windows as
        cone_departed_with_it): standing = hits, hits at cone_strong_conf+, best score in the cone_hold_sec before
        the move (needs cone_min_hits / cone_min_strong); carried = hits at carry_min_conf+ and best score in the
        carry_sec after it (needs carry_min_hits)."""
        ms, cfg = self.moving_since, self.cfg
        if ms is None:
            return None
        rest = self.rest_t if self.rest_t is not None and self.rest_t <= ms else ms
        standing = [c for ts, c in self.cone_ts if rest - cfg['cone_hold_sec'] <= ts <= rest]
        carried = [c for ts, c in self.cone_ts if ms <= ts <= min(t, ms + cfg['carry_sec'])]
        return {"standing_hits": len(standing),
                "standing_strong": sum(c >= cfg['cone_strong_conf'] for c in standing),
                "standing_best": round(max(standing, default=0.0), 3),
                "carried_hits": sum(c >= cfg['carry_min_conf'] for c in carried),
                "carried_best": round(max(carried, default=0.0), 3)}

    @property
    def stage(self):
        if self.box is None:
            return 'IDLE'
        if self.departed_t is not None:
            return 'DEPARTING'
        if self.landed:
            return 'LANDED'
        return 'DESCENDING' if self.descended else 'CONTAINER'


class ConeNgFusion:
    """Group-level session over all cameras of one lane. update() returns new events."""

    def __init__(self, cfg=None):
        self.cfg = {**CONE_NG_DEFAULTS, **(cfg or {})}
        self.cams = {}
        self.session = 0
        self.active = False
        self.last_present = None
        self._new_session_flags()

    def _new_session_flags(self):
        self.armed_sent = self.ng_sent = False
        self.departed = False
        self.depart_cams = []
        self.move_start = None
        self.ng_event = None
        self.cone_evidence = {}   # 출발한 카메라마다 판단에 쓴 콘 숫자(ConeCameraState.cone_evidence)

    def update(self, o):
        cfg = self.cfg
        cam = self.cams.setdefault(o.cam, ConeCameraState(cfg))
        cam.update(o)
        t, events = o.t, []

        seen = [s.last_seen for s in self.cams.values() if s.box is not None and s.last_seen is not None]
        if seen and t - max(seen) < cfg['end_sec']:
            if not self.active:
                self.active, self.session = True, self.session + 1
                self._new_session_flags()
            self.last_present = max(seen)
        elif self.active and t - self.last_present >= cfg['end_sec']:
            if self.departed and not self.ng_sent:
                events.append(dict(self._event('DEPARTED_OK', t, move_cams=self.depart_cams),
                                   cone_evidence=self.cone_evidence))
            self.active = False
            return events
        if not self.active:
            return events

        cone_cams = self._cone_cams(t, t - cfg['cone_window_sec'])
        landed = any(s.landed for s in self.cams.values())
        if landed and cone_cams and not self.armed_sent:
            self.armed_sent = True
            events.append(self._event('ARMED', t, cone_cams=cone_cams))
        move_cams = sorted(k for k, s in self.cams.items() if s.departed_t is not None)
        if move_cams:
            self.departed, self.depart_cams = True, move_cams
            first = min(self.cams[k].moving_since for k in move_cams)
            self.move_start = first if self.move_start is None else min(self.move_start, first)
            self.cone_evidence = {k: self.cams[k].cone_evidence(t) for k in move_cams}
            # Evidence is never mixed across cameras: one camera must see the cone, the move and the
            # cone travelling with the container.
            held = [k for k in move_cams if self.cams[k].cone_departed_with_it(t)]
            if held and not self.ng_sent:
                self.ng_sent = True
                self.ng_event = dict(self._event('NG', t, cone_cams=held, move_cams=move_cams),
                                     cone_evidence=self.cone_evidence)
                events.append(self.ng_event)
        return events

    def _cone_cams(self, t, since):
        """Cameras with dense corner cones in [since, t] (ARMED banner / OCR trigger)."""
        return sorted(k for k, s in self.cams.items() if s.cones_dense(t, since))

    def _event(self, kind, t, cone_cams=(), move_cams=()):
        return dict(type=kind, t=round(t, 3), session=self.session, cone_cams=list(cone_cams),
                    move_cams=list(move_cams), move_start=self.move_start and round(self.move_start, 3),
                    boxes={k: s.box for k, s in self.cams.items() if s.box is not None})

    @property
    def state(self):
        """One word for the overlay banner."""
        if not self.active:
            return 'IDLE'
        if self.ng_sent:
            return 'NG'
        stages = {s.stage for s in self.cams.values()}
        if 'DEPARTING' in stages:
            return 'DEPARTING'
        if 'LANDED' in stages:
            t = self.last_present
            return 'ARMED' if self._cone_cams(t, t - self.cfg['cone_window_sec']) else 'LANDED'
        if 'DESCENDING' in stages:
            return 'DESCENDING'
        return 'CONTAINER'


# ---------- 콘 검출: 원본 프레임 → 컨테이너 → 아래 모서리 크롭 → 콘 ----------
def _cone_corner_roi(box, side, frame_w, frame_h):
    """컨테이너 아래 모서리 중심의 16:9 크롭 창(1080p에서 640x360 ~ 1280x720)."""
    x1, y1, x2, y2 = box
    unit = max(1, math.ceil(min(frame_h * 2 / 3, max(frame_h / 3, 0.8 * (y2 - y1))) / 9))
    rw, rh = 16 * unit, 9 * unit
    cx = x1 if side == "left" else x2
    rx, ry = math.floor(cx - rw / 2), math.floor(y2 - rh / 2)
    clipped = [max(0, rx), max(0, ry), min(frame_w, rx + rw), min(frame_h, ry + rh)]
    return {"requested": [rx, ry, rx + rw, ry + rh], "xyxy": clipped, "wh": (rw, rh), "scale": 1280.0 / rw}


def _cone_crop_canvas(image, roi):
    """크롭 창을 1280x720으로 키우고 위아래 8px을 채운 1280x736 입력(창이 프레임 밖이면 114로 채움, 늘이지 않음)."""
    rx, ry = roi["requested"][:2]
    x1, y1, x2, y2 = roi["xyxy"]
    rw, rh = roi["wh"]
    crop = np.full((rh, rw, 3), 114, np.uint8)
    crop[y1 - ry:y2 - ry, x1 - rx:x2 - rx] = image[y1:y2, x1:x2]
    content = cv2.resize(crop, (1280, 720), interpolation=cv2.INTER_LINEAR)
    return cv2.copyMakeBorder(content, 8, 8, 0, 0, cv2.BORDER_CONSTANT, value=(114, 114, 114))


class ConeObserver:
    """콘 카메라 화면 검출(side.dxnn: 0 container, 1 tank, 2 spreader, 3 person, 4 YT_HEADER, 7클래스면 5 shelter, 6 chassis)과
    모서리 크롭의 콘 검출(cone.dxnn: 0 콘). 판정에는 컨테이너·탱크만, NG 사진 얼굴 가리기에는 사람만 쓰고, 모든 클래스를 화면에 그립니다.

    두 모델 모두 NPU(NpuModel) raw 출력이어야 합니다. 콘은 0.05 아래 점수까지 판정에 쓰므로
    장치에서 0.25 미만을 버리는 PPU 출력은 쓸 수 없습니다.
    NPU는 한 장씩 차례로 넣으면 코어 하나만 씁니다(컨테이너 58ms, 콘 39ms). 엔진을 여러 개 두고 모서리 크롭을
    스레드로 동시에 넣어, 카메라 여러 대와 크롭 두 장이 코어 3개를 나눠 쓰게 합니다."""
    CONTAINER_CLASSES = (0, 1)
    PERSON_CLASS = 3  # side.dxnn 사람(NG 사진 얼굴 가리기용, people)
    # 콘 모델은 콘 전용 cone.dxnn(1클래스, 0번 콘)입니다. 클래스 수가 1이 아니면(다른 모델을 적었으면) 콘을 찾지 않고 경고합니다.
    CONE_CLASS = 0

    def __init__(self, cfg):
        self.cfg = cfg
        self.logic = {**CONE_NG_DEFAULTS, **(cfg.get("logic") or {})}
        # 모델·출력 형식·엔진 수·점수 기준은 models·model_output_formats·model_engine_pool_sizes·model_confidences의 SIDE·CONE
        models = SYS_CFG["models"]
        cone_pool = get_model_engine_pool_size("CONE")
        self.det_container = NpuModel(resolve_model_path(models["SIDE"]),
                                      output_format=get_model_output_format("SIDE"),
                                      pool_size=get_model_engine_pool_size("SIDE"))
        self.det_cone = NpuModel(resolve_model_path(models["CONE"]),
                                 output_format=get_model_output_format("CONE"), pool_size=cone_pool)
        apply_class_confidences(self.det_container, "SIDE")
        apply_class_confidences(self.det_cone, "CONE")
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=max(2, cone_pool), thread_name_prefix="cone-npu")
        side_count = self.det_container.raw_num_classes()
        self.has_chassis = side_count == len(SIDE_CLASS_NAMES) and any(
            str(k).lower() == "chassis" for k in (SYS_CFG["model_confidences"].get("SIDE") or {}))
        if side_count not in (None, 5, len(SIDE_CLASS_NAMES)):
            logger.warning(f"[CONE_NG] side 모델 클래스 수({side_count})가 5나 {len(SIDE_CLASS_NAMES)}가 아니라 클래스 번호가 맞지 않습니다.")
        elif side_count == len(SIDE_CLASS_NAMES):
            table = {str(k).lower() for k in (SYS_CFG["model_confidences"].get("SIDE") or {})}
            miss = [n for n in SIDE_CLASS_NAMES[5:] if n not in table]
            if miss:
                logger.warning(f"[CONE_NG] {side_count}클래스 side인데 model_confidences.SIDE에 {', '.join(miss)}가 없어 그 클래스를 "
                               f"버립니다(안전모·조끼 샤시·대피소 거르기가 안 됨).")
        cone_name = os.path.basename(str(self.det_cone.engine_path))
        cone_count = self.det_cone.raw_num_classes()
        self.cone_class = self.CONE_CLASS if cone_count == 1 else None
        logger.info(f"[CONE_NG] 모델 로드: side={os.path.basename(str(self.det_container.engine_path))} "
                    f"cone={cone_name} (엔진 {self.det_container.pool_size}/{cone_pool}, 콘 클래스 {self.cone_class})")
        if self.cone_class is None:
            logger.warning(f"[CONE_NG] 콘 모델 {cone_name}(클래스 {cone_count}개)이 콘 전용 1클래스 모델이 아니라 "
                           f"콘을 찾지 않습니다. models.CONE을 cone.dxnn으로 바꾸세요.")

    def people(self, image):
        """NG 사진 얼굴 가리기용 사람(side.dxnn 3번). privacy_tracks 모양 [x1, y1, x2, y2, tid, 점수, 클래스]이고,
        클래스는 얼굴 블러가 보는 메인 모델 사람 번호(ID_G_PERSON)로 적습니다. NG 때 한 번만 부릅니다."""
        dets = self.det_container.infer(image)  # 점수 기준 model_confidences.SIDE person
        return [[float(d[0]), float(d[1]), float(d[2]), float(d[3]), -1, float(d[4]), ID_G_PERSON]
                for d in dets if int(d[5]) == self.PERSON_CLASS]

    def _target(self, c, w, h):
        """판정이 주 컨테이너로 고를 수 있는 상자(ConeCameraState._pick과 같은 점수·크기·화면 조건)."""
        x1, y1, x2, y2 = c["xyxy"]
        fw, fh = self.logic["full_frame_frac"]
        return (c["conf"] >= self.logic["container_conf"] and x2 - x1 >= self.logic["min_w_frac"] * w
                and not (x2 - x1 >= fw * w and y2 - y1 >= fh * h) and y2 < self.logic["bottom_edge_frac"] * h)

    def _corner_cones(self, image, box, side, idx):
        if self.cone_class is None:
            return []
        h, w = image.shape[:2]
        roi = _cone_corner_roi(box, side, w, h)
        vx1, vy1, vx2, vy2 = roi["xyxy"]
        if vx2 <= vx1 or vy2 <= vy1:
            return []
        rx, ry = roi["requested"][:2]
        scale = roi["scale"]
        out = []
        for d in self.det_cone.infer(_cone_crop_canvas(image, roi)):  # 점수 기준 model_confidences.CONE
            if int(d[5]) != self.cone_class:
                continue
            a, b, cc, dd = (float(v) for v in d[:4])
            m = [a / scale + rx, (b - 8) / scale + ry, cc / scale + rx, (dd - 8) / scale + ry]
            mx, my = (m[0] + m[2]) / 2, (m[1] + m[3]) / 2
            if not (vx1 <= mx < vx2 and vy1 <= my < vy2):
                continue  # 채운 자리(프레임 밖)에 중심이 있는 검출은 버립니다
            m = [max(vx1, m[0]), max(vy1, m[1]), min(vx2, m[2]), min(vy2, m[3])]
            if m[2] > m[0] and m[3] > m[1]:
                out.append({"xyxy": m, "conf": float(d[4]), "object_index": idx})
        return out

    def observe(self, image, keep_container=None, with_cones=True):
        """image(원본 BGR)에서 컨테이너 박스와 그 아래 모서리의 콘을 찾습니다.
        반환 (containers, cones, others): containers는 면적 큰 순 [{'xyxy', 'conf', 'cls'}](0 컨테이너, 1 탱크),
        cones는 [{'xyxy', 'conf', 'object_index'}] (object_index = containers 안 위치),
        others는 컨테이너·탱크 밖 클래스(2 스프레더, 3 사람, 4 YT_HEADER, 5 대피소, 6 샤시) [{'xyxy', 'conf', 'cls'}].
        with_cones=False면 모서리 크롭 추론을 건너뜁니다(콘을 판정에 쓰지 않는 단계)."""
        h, w = image.shape[:2]
        dets = self.det_container.infer(image)  # 점수 기준 model_confidences.SIDE
        boxes = [{"xyxy": [float(v) for v in d[:4]], "conf": float(d[4]), "cls": int(d[5])} for d in dets]
        containers = [b for b in boxes if b["cls"] in self.CONTAINER_CLASSES]
        others = [b for b in boxes if b["cls"] not in self.CONTAINER_CLASSES]
        if keep_container is not None:
            containers = [c for c in containers if keep_container(c["xyxy"])]
        containers.sort(key=lambda c: -(c["xyxy"][2] - c["xyxy"][0]) * (c["xyxy"][3] - c["xyxy"][1]))
        targets = [i for i, c in enumerate(containers) if self._target(c, w, h)]
        max_containers = self.cfg.get("max_containers")
        if not with_cones:
            targets = []
        jobs = [self._pool.submit(self._corner_cones, image, containers[i]["xyxy"], side, i)
                for i in (targets[:max_containers] if max_containers else targets) for side in ("left", "right")]
        cones = [k for j in jobs for k in j.result()]
        if len(cones) > 1:
            # 이웃 크롭(같은 컨테이너의 왼쪽·오른쪽, 겹친 컨테이너)에서 같은 콘을 두 번 찾은 것을 합칩니다.
            keep = cv2.dnn.NMSBoxes([[c["xyxy"][0], c["xyxy"][1], c["xyxy"][2] - c["xyxy"][0], c["xyxy"][3] - c["xyxy"][1]]
                                     for c in cones], [c["conf"] for c in cones], 0.0, 0.5)
            cones = [cones[int(i)] for i in np.array(keep).reshape(-1)]
        return containers, cones, others


CONE_OBSERVER = None

CONE_OBSERVER_ERROR = None

_CONE_OBSERVER_LOCK = threading.Lock()


def get_cone_observer():
    global CONE_OBSERVER, CONE_OBSERVER_ERROR
    with _CONE_OBSERVER_LOCK:
        if CONE_OBSERVER is None and CONE_OBSERVER_ERROR is None:
            try:
                CONE_OBSERVER = ConeObserver(SYS_CFG["event_config"][CONE_NG_EVENT])
            except Exception as e:
                CONE_OBSERVER_ERROR = str(e)
                logger.error(f"[CONE_NG] 모델 초기화 실패 → 콘 미제거 출차 판정을 끕니다: {e}")
    return CONE_OBSERVER


# 콘 카메라 화면에 그리는 side.dxnn 나머지 클래스: 번호 -> (표시 이름, BGR 색)
SIDE_OTHER_DRAW = {2: ("SPREADER", (255, 128, 0)), 3: ("PERSON", (203, 102, 255)), 4: ("YT_HEADER", (255, 255, 0)),
                   5: ("SHELTER", (0, 200, 255)), 6: ("CHASSIS", (180, 120, 60))}

CONE_GROUP_RECORDERS = {}   # 콘 카메라 키 -> (VideoRecorder, cam_id): 묶음 4분할 영상이 카메라별 녹화를 씁니다

CONE_GROUP_VIDEO_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="cone-group-video")


class ConeGroupVideo:
    """묶음 4분할 영상 하나: 묶인 카메라(앞 4대)마다 같은 순간 앞 REC_PRE_SEC·뒤 REC_POST_SEC를 녹화(mp4v 임시)하고,
    모두 끝나면 화면 시각을 맞춰 2x2(초당 10장)로 합쳐 H.264로 남깁니다. 칸 순서는 groups에 적은 순서(왼위·오른위·왼아래·오른아래).
    콘을 본 카메라는 빨간 테두리(CONE), 번호를 읽은 카메라는 초록 테두리(OCR)입니다. 단말에만 저장합니다
    (events/cone_group/<그룹>/videos). 해측 묶음(SeaSideGroupVideo)은 아래 묶음 종류 값만 바꿔 같이 씁니다."""
    KIND = "cone_group"              # 저장 폴더 events/<KIND>/<그룹>/videos, 녹화 이름
    RECORDERS = CONE_GROUP_RECORDERS # 묶음 카메라 키 -> (VideoRecorder, cam_id)
    HIT_TAG = "CONE"                 # 이벤트를 본 카메라 표시(빨간 테두리)
    LOG = "[CONE_GROUP_VIDEO]"
    FPS = 10.0
    MAX_TILE_W = 960

    def __init__(self, group, session, members, cone_cams, ocr_request):
        self.group, self.session, self.members = group, session, list(members)[:4]
        self.cone_cams, self.ocr_request = set(cone_cams), ocr_request
        self.event_ids = []   # 이 세션에 난 묶음 이벤트(save_group_companions가 더함, meta.json에 남김)
        self.time = time.time()
        self.parts = {}
        self.pending = set()
        self.lock = threading.Lock()

    def start(self):
        recorders = {k: self.RECORDERS[k] for k in self.members if k in self.RECORDERS}
        if not recorders:
            logger.warning(f"{self.LOG} group={self.group} 녹화기가 있는 카메라가 없어 4분할 영상을 만들지 않습니다.")
            return
        self.pending = set(recorders)
        logger.info(f"{self.LOG} group={self.group} session={self.session} 4분할 녹화 시작 "
                    f"(카메라 {self.members}, {self.HIT_TAG} {sorted(self.cone_cams)})")
        for key, (recorder, _) in recorders.items():
            recorder.trigger(self.KIND, now=self.time, on_raw_done=lambda state, key=key: self._part_done(key, state))

    def _part_done(self, key, state):
        with self.lock:
            self.parts[key] = state
            self.pending.discard(key)
            if self.pending:
                return
        CONE_GROUP_VIDEO_POOL.submit(self._compose_safe)

    def _compose_safe(self):
        try:
            self._compose()
        except Exception as e:
            logger.error(f"{self.LOG} group={self.group} 합치기 실패: {e}\n{traceback.format_exc()}")
        finally:
            for state in self.parts.values():
                for path in ((state["raw"], state["infer_log_path"]) if state else ()):
                    try:
                        os.remove(path)
                    except OSError:
                        pass

    def _ocr_cam(self):
        """번호를 읽은 카메라(착지 OCR 결과). 아직 읽는 중이면 최대 60초 기다립니다."""
        future = self.ocr_request[1] if self.ocr_request else None
        if future is None:
            return ""
        try:
            result = future.result(timeout=60)
        except Exception:
            return ""
        return str(((result or {}).get("final") or {}).get("ocr_cam") or "")

    def _compose(self):
        ocr_cam = self._ocr_cam()
        sizes = [s["size"] for s in self.parts.values() if s]
        if not sizes:
            logger.warning(f"{self.LOG} group={self.group} 녹화된 화면이 없어 4분할 영상을 만들지 않았습니다.")
            return
        w, h = sizes[0]
        scale = min(1.0, self.MAX_TILE_W / float(w))
        tw, th = int(w * scale) // 2 * 2, int(h * scale) // 2 * 2
        slots = []
        for key in self.members + [None] * (4 - len(self.members)):
            state = self.parts.get(key) if key else None
            cam_id = self.RECORDERS.get(key, (None, "-"))[1] if key else "-"
            tags = [t for t, on in ((self.HIT_TAG, key in self.cone_cams), ("OCR", key == ocr_cam)) if on and key]
            slots.append({"key": key, "label": f"CAM{cam_id} {key} {' '.join(tags)}".strip() if key else "",
                          "tags": tags, "ts": state["ts"] if state else [],
                          "cap": cv2.VideoCapture(state["raw"]) if state else None, "idx": -1, "tile": None})

        dpath = os.path.join(EVENT_ROOT_DIR, "events", self.KIND, safe_id_part(self.group), "videos")
        os.makedirs(dpath, exist_ok=True)
        stem = os.path.join(dpath, f"{datetime.datetime.fromtimestamp(self.time).strftime('%Y%m%d_%H%M%S')}_"
                                   f"{safe_id_part(self.group)}_s{self.session}")
        raw, fpath = stem + ".mp4v.mp4", stem + ".mp4"
        writer = cv2.VideoWriter(raw, cv2.VideoWriter_fourcc(*'mp4v'), self.FPS, (2 * tw, 2 * th))
        t0 = self.time - float(SYS_CFG["REC_PRE_SEC"])
        n_out = int((float(SYS_CFG["REC_PRE_SEC"]) + float(SYS_CFG["REC_POST_SEC"])) * self.FPS)
        blank = np.zeros((th, tw, 3), np.uint8)
        try:
            for n in range(n_out):
                tau = t0 + n / self.FPS
                tiles = []
                for s in slots:
                    # 이 시각까지 녹화된 마지막 화면(없으면 검은 화면)
                    while s["cap"] is not None and s["idx"] + 1 < len(s["ts"]) and s["ts"][s["idx"] + 1] <= tau:
                        ok, frame = s["cap"].read()
                        s["idx"] += 1
                        if ok:
                            s["tile"] = cv2.resize(frame, (tw, th), interpolation=cv2.INTER_AREA)
                    tile = (s["tile"] if s["tile"] is not None else blank).copy()
                    if self.HIT_TAG in s["tags"] or "OCR" in s["tags"]:
                        color = (0, 0, 255) if self.HIT_TAG in s["tags"] else (0, 200, 0)
                        cv2.rectangle(tile, (2, 2), (tw - 3, th - 3), color, 4)
                    if s["label"]:
                        # 칸 이름은 위 가운데: 녹화 화면(GUI 그림)의 왼쪽 위 CAM·FPS, 오른쪽 위 이벤트 목록,
                        # 왼쪽 아래 콘·해측 상태 글자와 겹치지 않게 합니다.
                        lw = cv2.getTextSize(s["label"], cv2.FONT_HERSHEY_SIMPLEX, 0.7, 4)[0][0]
                        org = (max(10, (tw - lw) // 2), 28)
                        cv2.putText(tile, s["label"], org, cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4, cv2.LINE_AA)
                        cv2.putText(tile, s["label"], org, cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
                    tiles.append(tile)
                writer.write(np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:])]))
        finally:
            writer.release()
            for s in slots:
                if s["cap"] is not None:
                    s["cap"].release()
        codec = VideoRecorder._finish_clip(raw, fpath, self.FPS)
        meta = {"group": self.group, "session": self.session, "time": self.time, "members": self.members,
                "event_ids": list(self.event_ids), f"{self.HIT_TAG.lower()}_cams": sorted(self.cone_cams), "ocr_cam": ocr_cam,
                "container_ocr_dir": self.ocr_request[0] if self.ocr_request else None,
                "video_path": fpath, "video_codec": codec, "fps": self.FPS, "frames": n_out,
                "camera_frames": {k: (len(s["ts"]) if s else 0) for k, s in self.parts.items()}}
        with open(stem + ".meta.json", "w", encoding="utf-8") as f:
            json.dump(to_json_safe(meta), f, indent=4, ensure_ascii=False)
        logger.info(f"{self.LOG} {os.path.basename(fpath)} {n_out / self.FPS:.0f}초 2x2({2 * tw}x{2 * th}, {codec}) "
                    f"{self.HIT_TAG}={sorted(self.cone_cams)} OCR={ocr_cam or '-'} 카메라별 장수={meta['camera_frames']}")


class ConeNgGroup(EventGroup):
    """크레인 한 차선의 카메라들이 함께 쓰는 판정기와 NG 때 OCR에 넘길 원본 크롭.

    카메라 워커 스레드마다 update()를 부르므로 잠금 안에서 처리합니다. NG는 콘·출발·콘 이동을 모두 본
    카메라(cone_cams[0])의 다음 프레임에서 그 카메라 이벤트로 냅니다(증거 사진이 그 카메라 화면이 되도록)."""
    KIND = "cone_group"              # 묶음 결과 폴더 events/cone_group/<그룹>/ (save_group_companions)
    RECORDERS = CONE_GROUP_RECORDERS
    START_LOG = "[CONE_NG] 판정 그룹 '{name}' 시작 (카메라 {members})"

    def __init__(self, name, cfg):
        super().__init__(name, cfg)
        self.fusion = ConeNgFusion(cfg.get("logic") or {})
        self.pending = defaultdict(list)     # 카메라 -> 그 카메라가 낼 이벤트
        self.ocr_frames = defaultdict(list)  # 카메라 -> [{'t', 'area', 'box', 'crop', 'offset'}] (이번 세션)
        self._ocr_session = self._raw_session = None
        # 세션마다: 착지 OCR 예약 (결과 폴더, Future), 콘을 본 카메라, 4분할 영상을 만들었는지
        self._session = None
        self.landed_ocr = None
        self.cone_cams = set()
        self.video_started = False   # 이번 세션 4분할 영상(self.video = ConeGroupVideo)을 만들었는지
        self.gantry_moving = False

    def hold_for_gantry(self, plc):
        """PLC로 갠트리가 움직이는 중(gantry_cmd)이면 True: 묶인 카메라 모두 콘 판정을 쉽니다(plc는 plc_cps_now()["plc"],
        None이면 쉬지 않음). 카메라가 크레인과 같이 움직여 서 있는 컨테이너도 옆으로 밀려 보이므로, 움직이기 시작할 때
        판정 상태(착지 위치·세션)를 비우고 멈춘 뒤 처음부터 다시 봅니다(이동 전에 착지한 컨테이너는 판정하지 않음)."""
        moving = plc is not None and plc["gantry_cmd"] is True
        with self.lock:
            if moving == self.gantry_moving:
                return moving
            self.gantry_moving = moving
            if not moving:
                logger.info(f"[CONE_NG] group={self.name} 갠트리 멈춤(또는 PLC 값 없음) → 콘 판정 처음부터 다시")
                return False
            f = self.fusion
            dropped = f"세션 {f.session} 판정 없이 끝냄" if f.active else "진행 중 세션 없음"
            # DEPARTED_OK를 내는 세션 끝(ConeNgFusion.update)을 거치지 않고 바로 비웁니다. 다음 컨테이너는 새 세션입니다.
            # shortcut: 움직이기 직전에 정해진 NG(pending)는 남겨 두어 멈춘 뒤 첫 프레임 사진으로 나갑니다. 드물어서 그대로 둠.
            f.cams.clear()
            f.active, f.last_present = False, None
            f._new_session_flags()
            logger.info(f"[CONE_NG] group={self.name} 갠트리 이동 시작 → 콘 판정 쉼({dropped})")
            return True

    def update(self, camera_key, obs, image):
        with self.lock:
            events = self.fusion.update(obs)
            if self._session != self.fusion.session:
                self._session = self.fusion.session
                self.landed_ocr, self.cone_cams, self.video_started, self.video = None, set(), False, None
            self._collect_ocr_frame(camera_key, obs.t, image)
            for e in events:
                self.cone_cams.update(e["cone_cams"])
                if e["type"] == "NG":
                    target = e["cone_cams"][0] if e["cone_cams"] else camera_key
                    if self.landed_ocr and self.landed_ocr[1] is not None:
                        e["ocr_request"] = self.landed_ocr   # 착지 때 읽은 결과를 NG 사진에 씁니다
                    elif "NG" in (self.cfg.get("ocr_on") or []):
                        e["ocr_frames"] = [dict(f, cam=k) for k, fs in self.ocr_frames.items() for f in fs]
                    self.pending[target].append(e)
                else:
                    evidence = f" cone_evidence={e['cone_evidence']}" if e.get("cone_evidence") else ""
                    logger.info(f"[CONE_NG] group={self.name} {e['type']} session={e['session']} t={e['t']} "
                                f"cone_cams={e['cone_cams']} move_cams={e['move_cams']}{evidence}")
                    strong = any(v and (v["standing_strong"] or v["carried_hits"]) for v in (e.get("cone_evidence") or {}).values())
                    if e["type"] == "DEPARTED_OK" and (self.cone_cams or strong):   # 콘이 보였는데 NG는 아님
                        request_raw_clip("near", CONE_NG_EVENT, self.members or [self.name], e["t"],
                                         {"reason": "cone_seen_departed_ok", "session": e["session"],
                                          "cone_cams": sorted(self.cone_cams), "cone_evidence": e.get("cone_evidence")}, monotonic=True)
            landed = [s.anchor[0] for s in self.fusion.cams.values() if s.landed and s.departed_t is None]
            if landed and self._raw_session != self.fusion.session:   # 착지 표본(세션마다 한 번)
                self._raw_session = self.fusion.session
                request_raw_clip("landing", CONE_NG_EVENT, self.members or [self.name], min(landed),
                                 {"reason": "landed", "session": self.fusion.session}, monotonic=True)
            self._landed_ocr(obs.t)
            self._group_video(obs.t)
            out = self.pending.pop(camera_key, [])
            return out, self.fusion.state

    def _landed_ocr(self, t):
        """ocr_on "LANDED": 어느 카메라든 컨테이너가 착지(정차)한 지 ocr_landed_delay_sec가 지나면 그때까지 모은 크롭으로
        세션마다 한 번 번호를 읽습니다(NG를 기다리지 않음)."""
        if "LANDED" not in (self.cfg.get("ocr_on") or []) or self.landed_ocr is not None or not self.fusion.active:
            return
        landed = [s.anchor[0] for s in self.fusion.cams.values() if s.landed and s.departed_t is None]
        if not landed or t - min(landed) < float(self.cfg.get("ocr_landed_delay_sec", 5.0)):
            return
        frames = [dict(f, cam=k) for k, fs in self.ocr_frames.items() for f in fs]
        if not frames:
            return
        self.landed_ocr = request_group_container_ocr(self.name, self.fusion.session, frames)
        logger.info(f"[CONE_NG] group={self.name} 착지 OCR 요청 session={self.fusion.session} "
                    f"크롭 {len(frames)}장(카메라 {sorted(self.ocr_frames)})")

    def _group_video(self, t):
        """묶인 카메라가 2대 이상이면 YT가 출발한 순간(세션당 한 번) 앞뒤를 4분할 영상으로 남깁니다(ConeGroupVideo)."""
        if self.video_started or not self.fusion.departed or not self.cfg.get("group_video", True):
            return
        members = (self.cfg.get("groups") or {}).get(self.name) or []
        if len(members) < 2:
            return
        self.video_started = True
        cone_cams = self.cone_cams | set(self.fusion._cone_cams(t, t - 30.0))
        self.video = ConeGroupVideo(self.name, self.fusion.session, members, cone_cams, self.landed_ocr)
        self.video.start()

    def _collect_ocr_frame(self, camera_key, t, image):
        """착지해 있는(출발 전) 컨테이너가 가장 크게 보인 원본 프레임을 카메라마다 N장(min_gap 간격) 남깁니다.
        메모리를 줄이려고 컨테이너 영역만 잘라 둡니다."""
        if self._ocr_session != self.fusion.session:
            self._ocr_session = self.fusion.session
            self.ocr_frames.clear()
        state = self.fusion.cams.get(camera_key)
        if not self.fusion.active or state is None or not state.landed or state.departed_t is not None or state.box is None:
            return
        n_keep = int(self.cfg.get("ocr_frames_per_camera", 5))
        min_gap = float(self.cfg.get("ocr_min_gap_sec", 1.0))
        x1, y1, x2, y2 = state.box
        area = (x2 - x1) * (y2 - y1)
        frames = self.ocr_frames[camera_key]
        near = [f for f in frames if abs(f["t"] - t) < min_gap]
        if near and all(f["area"] >= area for f in near):
            return
        if not near and len(frames) >= n_keep and min(f["area"] for f in frames) >= area:
            return
        h, w = image.shape[:2]
        margin = float(self.cfg.get("ocr_container_margin", 0.05))
        mx, my = margin * (x2 - x1), margin * (y2 - y1)
        X1, Y1 = int(max(0, x1 - mx)), int(max(0, y1 - my))
        X2, Y2 = int(min(w, x2 + mx)), int(min(h, y2 + my))
        if X2 <= X1 or Y2 <= Y1:
            return
        for f in near:
            frames.remove(f)
        frames.append({"t": round(float(t), 3), "area": float(area), "box": [float(v) for v in state.box],
                       "crop": image[Y1:Y2, X1:X2].copy(), "offset": [X1, Y1]})
        if len(frames) > n_keep:
            frames.remove(min(frames, key=lambda f: f["area"]))
        frames.sort(key=lambda f: f["t"])


class ConeNgDetector(SourceFrameDetector):
    """콘 미제거 출차(NG): 양하 후 착지한 컨테이너에 콘이 달린 채 YT가 출발하면 NG입니다(판정은 ConeNgFusion).

    run_logic이 넘기는 값: camera_key, source_frame(수신기 원본 프레임, 가로 1920), camera_time(받은 시각).
    원본 프레임이 없으면 추론 프레임으로 대신하지만 콘·번호가 작아 권장하지 않습니다."""
    gui_name = "CONE_NG"
    group_class = ConeNgGroup
    TID_BASE = 900000  # 이벤트 tid = TID_BASE + 그룹 세션 번호(차량 추적 ID와 겹치지 않게)

    @classmethod
    def stream_spec(cls):
        """콘은 작은 콘을 찾으려고 원본 가로 cone_ng.source_max_width(기본 1920)로, 초당 cone_ng.source_max_fps(기본 10)장 받습니다.
        720폭에서는 콘이 너무 작아 잡히지 않습니다(최고 점수 0.02, 1920폭 0.77)."""
        cfg = SYS_CFG["event_config"][CONE_NG_EVENT]
        return cls.stream_reader, fps_cap(cfg["source_max_fps"], 10.0), int(cfg["source_max_width"])

    def before_save(self, cam, ev, event_id, event_name):
        # NG 컨테이너의 번호: 착지 중 모아 둔 원본 크롭으로 별도 스레드에서 읽습니다(container_ocr.json).
        # 사진 저장·전송보다 먼저 예약해, 관제 사진의 detectedObjects에 번호를 넣어 보냅니다.
        # 착지 OCR(ocr_on "LANDED")로 이미 읽고 있으면 그 결과를 씁니다.
        return (ev.get('container_ocr_request')
                or request_container_ocr(cam, event_id, event_name, ev.get('container_ocr_frames')))

    def __init__(self, config, roi_poly=None, roi_lines=None):
        super().__init__(config, roi_poly, roi_lines)
        self.group = None
        self._warned_no_source = False
        self._stats = None
        self._last_idle_t = None
        self.overlay = None  # GUI용 마지막 관측(원본 좌표): 컨테이너·모서리 크롭·콘·판정 단계
        self.overlay_fresh = True   # 이번 프레임에 관측했는지(대기 중 건너뛴 프레임은 False, 화면에서 얕게)
        self.last_obs = None  # 이번 프레임 side 검출 {'fid', 'wh', 'containers', 'others'}: 같은 카메라 작업중 트럭출발이 같이 씀
        self._gantry_obs, self._gantry_obs_t = None, None   # 갠트리 이동 중 안전모·조끼용 side 검출(ppe_side_obs)과 본 시각

    def ppe_side_obs(self, image, fid, t, has_person):
        """안전모·조끼의 대피소·샤시·운전석 거르기에 쓸 side 검출. 평소에는 콘 판정이 본 last_obs이고, 갠트리 이동으로 콘 판정이
        쉬는 동안은 사람이 있을 때만 idle_observe_hz로 따로 봅니다(12/21 2호기 222 20:10: 이동 15초째 샤시에 가린 사람이 조끼
        오탐). last_obs는 그대로 두어 콘 판정·작업중 트럭출발은 이 검출을 쓰지 않습니다."""
        if self.group is None or not self.group.gantry_moving:
            return self.last_obs
        hz = float(self.config.get("idle_observe_hz", 3.0))
        due = self._gantry_obs_t is None or hz <= 0 or not 0 <= t - self._gantry_obs_t < 1.0 / hz
        observer = get_cone_observer() if has_person and image is not None and due else None
        if observer is not None:
            _, _, others = observer.observe(image, with_cones=False)
            self._gantry_obs, self._gantry_obs_t = {"fid": fid, "wh": image.shape[1::-1], "others": others}, t
        return self._gantry_obs

    def _log_stats(self, camera_key, t, observe_ms, cones, state):
        """10초마다 판정 횟수(Hz)·관측 시간·모서리 콘 점수를 남깁니다(ARMED 조건: 2초 안 3회, 그중 2회 0.3 이상).
        컨테이너가 없던(전부 IDLE) 10초는 숫자가 모두 0이라 남기지 않습니다."""
        s = self._stats
        if s is None or t < s["t0"]:
            s = self._stats = {"t0": t, "n": 0, "ms": [], "cone": [], "stages": Counter()}
        s["n"] += 1
        s["ms"].append(observe_ms)
        cam = state.cams.get(camera_key) if state is not None else None
        if cam is not None and cam.cone_ts and cam.cone_ts[-1][0] == t:
            s["cone"].append(cam.cone_ts[-1][1])
        s["stages"][cam.stage if cam is not None else "-"] += 1
        if t - s["t0"] >= 10.0:
            span = t - s["t0"]
            if set(s["stages"]) != {"IDLE"}:
                logger.info(f"[CONE_NG] stats cam={camera_key} rate={s['n'] / span:.1f}Hz "
                            f"observe_ms={median(s['ms']):.0f}/{max(s['ms']):.0f} "
                            f"corner_cones={len(s['cone'])} strong={sum(c >= 0.3 for c in s['cone'])} "
                            f"best={max(s['cone'], default=0):.2f} stages={dict(s['stages'])} raw_cones={len(cones)}")
            self._stats = None

    def _make_overlay(self, observer, camera_key, wh, containers, cones, others, with_cones=True, t=None):
        """화면 표시용 관측 요약. 모서리 크롭은 observe()와 같은 기준(판정 대상 컨테이너, max_containers)으로 다시 구합니다."""
        w, h = wh
        fusion = self.group.fusion
        cam = fusion.cams.get(camera_key)
        targets = [i for i, c in enumerate(containers) if observer._target(c, w, h)] if with_cones else []
        max_containers = self.config.get("max_containers")
        rois = [_cone_corner_roi(containers[i]["xyxy"], side, w, h)["xyxy"]
                for i in (targets[:max_containers] if max_containers else targets) for side in ("left", "right")]
        picked = cam.box if cam is not None else None
        return {
            "wh": wh, "containers": containers, "others": others, "rois": rois, "picked": picked,
            "cones": [dict(k, corner=picked is not None and cam._at_corner(picked, k["xyxy"])) for k in cones],
            "strong": fusion.cfg["cone_strong_conf"],
            "state": fusion.state, "stage": cam.stage if cam is not None else "-",
            "session": fusion.session, "t": t,
        }

    def process(self, tracks, track_map, frame, fid, **kwargs):
        if frame is None:
            return []
        observer = get_cone_observer()
        if observer is None:
            return []
        camera_key = kwargs.get("camera_key")
        if self.group is None:
            self.group = ConeNgGroup.for_camera(camera_key, self.config)
        if self.group.hold_for_gantry(plc_cps_now()["plc"]):
            self.overlay = None
            return []
        image = kwargs.get("source_frame")
        if image is None:
            if not self._warned_no_source:
                logger.warning(f"[CONE_NG] {camera_key}: 원본 프레임이 없어 추론 프레임으로 판정합니다(정확도 낮음).")
                self._warned_no_source = True
            image = frame
        ih, iw = image.shape[:2]
        fh, fw = frame.shape[:2]
        sx, sy = fw / float(iw), fh / float(ih)

        # 차선 ROI(추론 프레임 좌표) 밖에 바닥 중심이 있는 컨테이너는 배경으로 보고 뺍니다.
        roi = self.roi_poly
        keep = ((lambda b: cv2.pointPolygonTest(roi, ((b[0] + b[2]) / 2 * sx, b[3] * sy), False) >= 0)
                if roi.size else None)
        t = kwargs.get("camera_time")
        t = float(t) if t is not None else time.monotonic()
        cam_state = self.group.fusion.cams.get(camera_key)
        stage = cam_state.stage if cam_state is not None else "IDLE"
        if stage == "IDLE":
            # 컨테이너가 없는 동안은 idle_observe_hz로만 봅니다(카메라 여러 대가 NPU·CPU를 나눠 쓰도록).
            idle_hz = float(self.config.get("idle_observe_hz", 3.0))
            if idle_hz > 0 and self._last_idle_t is not None and 0 <= t - self._last_idle_t < 1.0 / idle_hz:
                self.overlay_fresh = False
                return []
            self._last_idle_t = t
        # 콘은 착지 후(ARMED, 출발 전 콘)와 출발 중(콘이 따라가는지)에만 판정에 씁니다. 그 외 단계는 모서리 크롭을 건너뜁니다.
        with_cones = stage in ("LANDED", "DEPARTING")
        t_obs = time.perf_counter()
        containers, cones, others = observer.observe(image, keep_container=keep, with_cones=with_cones)
        observe_ms = (time.perf_counter() - t_obs) * 1000
        self.last_obs = {"fid": fid, "wh": (iw, ih), "containers": containers, "others": others, "image": image}
        events, _ = self.group.update(camera_key, ConeCameraObs(
            camera_key, t, (iw, ih), containers, cones, [o for o in others if o["cls"] == SIDE_CHASSIS_CLASS]), image)
        self._log_stats(camera_key, t, observe_ms, cones, self.group.fusion)
        self.overlay = self._make_overlay(observer, camera_key, (iw, ih), containers, cones, others, with_cones,
                                          t=round(t, 3))
        self.overlay_fresh = True

        triggered = []
        for e in events:
            box = e["boxes"].get(camera_key) or (containers[0]["xyxy"] if containers else [0, 0, iw, ih])
            bbox = [box[0] * sx, box[1] * sy, box[2] * sx, box[3] * sy]
            tid = self.TID_BASE + int(e["session"])
            privacy = self._event_people(observer, image, sx, sy) or kwargs.get("privacy_tracks", [])
            # 관제 detectedObjects: 컨테이너(label cone_ng) 다음에 이 카메라가 모서리에서 마지막으로 찾은 콘(label cone)
            state = self.group.fusion.cams.get(camera_key)
            cone_objs = [{"label": "cone", "box": [int(k["xyxy"][0] * sx), int(k["xyxy"][1] * sy),
                                                    int(k["xyxy"][2] * sx), int(k["xyxy"][3] * sy)],
                          "score": round(float(k["conf"]), 2)}
                         for k in (state.last_corner_cones(t) if state is not None else [])]
            triggered.append({
                "tid": tid,
                "bbox": bbox,
                "frame": frame.copy(),
                "fid": fid,
                "privacy_tracks": privacy,
                "privacy_fid": fid,
                "objects": [{"label": "cone_ng", "box": [int(v) for v in bbox], "score": 1.0, "tid": tid}] + cone_objs,
                "decision_trace": {
                    "detector": "ConeNgDetector", "group": self.group.name,
                    "reason": "flat_cone_reported" if e.get("reported") else "cone_on_departing_container",
                    "source": "operator" if e.get("reported") else "detector",
                    "session": e["session"], "t": e["t"], "move_start": e["move_start"],
                    "cone_cams": e["cone_cams"], "move_cams": e["move_cams"],
                    "cone_evidence": e.get("cone_evidence"),
                    "boxes_source": {k: [round(float(v), 1) for v in b] for k, b in e["boxes"].items()},
                    "ocr_frames": len(e.get("ocr_frames") or []),
                },
                "container_ocr_frames": e.get("ocr_frames") or [],
                "container_ocr_request": e.get("ocr_request"),
            })
        return triggered

    @staticmethod
    def _event_people(observer, image, sx, sy):
        """cone_ng만 켠 카메라는 매 프레임 사람을 찾지 않아 사람 트랙이 없고, 얼굴 블러는 사람 박스 안의 얼굴만 가립니다.
        그래서 NG 사진 한 장에 대해서만 원본 프레임(image)에서 side.dxnn 사람(ConeObserver.people)을 찾아
        추론 프레임 좌표(sx, sy배)의 privacy_tracks 모양([x1,y1,x2,y2,tid,score,cls])으로 돌려줍니다."""
        try:
            people = observer.people(image)
        except Exception as e:
            logger.warning(f"[CONE_NG] 블러용 사람 검출 실패: {e}")
            return []
        return [[p[0] * sx, p[1] * sy, p[2] * sx, p[3] * sy, *p[4:]] for p in people]


# 납작콘 신고(11/30): 납작콘은 측면 카메라 화질로 보이지 않아(판정 못 함) 작업자가 보고 알립니다. 앱 폴더에 flatcone 파일을
# 만들면(내용 = 카메라 IP 일부, 비우면 콘 카메라 첫 대) 메인 루프가 약 1초 안에 파일을 지우고 그 카메라에 콘 NG 하나를 넣습니다.
# 그 카메라의 다음 판정 프레임에서 실제 콘 NG와 같은 길(사진·묶음 저장, 녹화, 캐빈·육측 스피커 알람, 관제 15 전송,
# [EVENT RESULT] 로그)로 나갑니다. 단말 기록에는 reason flat_cone_reported, source operator로 남습니다(관제로는 안 감).
FLAT_CONE_REPORT_FILE = os.path.join(PROJECT_ROOT, "flatcone")

_FLAT_CONE_COUNT = [0]


def report_flat_cone(cams):
    try:
        with open(FLAT_CONE_REPORT_FILE, encoding="utf-8") as f:
            want = f.read().strip()
        os.remove(FLAT_CONE_REPORT_FILE)
    except OSError as e:
        logger.warning(f"[CONE_NG] 납작콘 신고 파일을 못 읽음: {e}")
        return False
    cam = next((c for c in cams if CONE_NG_EVENT in c.handlers and (not want or want in c.ip)), None)
    if cam is None:
        logger.warning(f"[CONE_NG] 납작콘 신고: 콘 NG 카메라가 없음(파일 내용 '{want}')")
        return False
    handler = cam.handlers[CONE_NG_EVENT]
    if handler.group is None:
        handler.group = ConeNgGroup.for_camera(cam.camera_key, handler.config)
    group = handler.group
    with group.lock:
        _FLAT_CONE_COUNT[0] += 1
        # 세션 번호는 실제 세션과 겹치지 않게(이벤트 tid = TID_BASE + 세션, 같은 tid는 한 번만 알람). 콘 NG 쿨다운은 0.
        session = 100000 + _FLAT_CONE_COUNT[0]
        group.pending[cam.camera_key].append({
            "type": "NG", "session": session, "t": round(time.time(), 3), "move_start": None,
            "cone_cams": [cam.camera_key], "move_cams": [], "boxes": {}, "cone_evidence": "flat_cone_reported",
            "reported": True, "ocr_frames": [dict(f, cam=k) for k, fs in group.ocr_frames.items() for f in fs]})
    logger.info(f"[CONE_NG] 납작콘 신고: CAM {cam.cam_id}({cam.ip}) 묶음 {group.name}의 다음 판정 프레임에서 콘 NG를 냄 "
                f"(session {session})")
    return True


# ============================================================================
# § [12/20] early_depart — 작업중 트럭출발(early_depart)  (나중 파일: port_cctv/events/early_depart.py)
# § 담은 것: 감시 구간(EarlyDepartGate), 카메라별 출발 판정, 묶음, EarlyDepartDetector
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader, events_base, cone_ng)만
# ============================================================================
# [작업중 트럭출발 감지 모듈 시작] early_depart (관제 17 EARLY_DEPART, 12/01)
# 스프레더가 컨테이너를 잡은 채(트위스트락 잠김) 샤시 높이 근처에 있는 동안 YT가 출발하면 이벤트입니다.
# 양하(샤시에 내려놓았지만 아직 안 풀었음, 또는 샤시 바로 위에 떠 있음)와 적하(샤시 위 컨테이너를 잡았지만 아직 안 들어 올림)
# 모두 같은 규칙입니다.
#  - 감시(PLC, EarlyDepartGate): twistLock이 gate_on_sec 넘게 잠겨 있고, hoist_pos가 hoist_min_pos 이상(값이 클수록 낮음,
#    샤시 높이 근처)이고, trolley_pos가 trolley_range 안(샤시 차선 위)이면 감시합니다. 잠금이 풀리거나 들어 올리거나
#    트롤리가 차선을 벗어나면 바로 끝냅니다(잠금을 풀고 출발하면 알람 없음, 12/01 사용자). PLC 값이 안 들어오는 것만
#    5초(plc_cps.stale_sec) 동안 새 값이 없으면 끝냅니다(gate_off_sec은 그 뒤 더 기다리는 시간, 12/16 사용자: 0).
#    들어 올림은 두 가지로 봅니다: hoist_pos가 hoist_min_pos보다 위, 또는 이번 잠금에서 차선 위 가장 낮았던 높이보다
#    lift_off_hoist 넘게 올라옴(컨테이너가 샤시에서 뜸. 뜬 뒤 트럭이 가는 것은 정상 출발, 12/02).
#    갠트리 이동은 보지 않습니다(12/01 사용자).
#    PLC 값을 못 쓰면(plc_cps_now()["plc"] None: 꺼짐·끊김·값 이상) 감시하지 않습니다.
#  - 출발(영상, side 모델, EarlyDepartCamState): 잡은 컨테이너(가장 큰 컨테이너 상자)를 기준으로 (1) 컨테이너 상자가
#    옆으로 감(샤시에 얹힌 채 트럭이 끌고 감. 크레인이 옮기는 중(PLC 호이스트·트롤리 위치가 변함)에는 세지 않음)
#    (2) 컨테이너가 내려앉을 자리 아래 샤시 띠의 가로 이동(프레임마다 광류의 가운데 값을 더함: 컨테이너는 떠 있고 트럭만 빠짐)을
#    잽니다. 하나라도 기준(컨테이너 cont_move_frac, 띠 move_frac)을 넘어 depart_sec 이어지거나 화면 폭의 line_up_max_frac 넘게
#    가면 출발입니다. 조금 움직였다 멈추면 자리 맞춤으로 보고 기준을 다시 잡습니다(콘 NG 출발 규칙과 같음).
#    YT_HEADER 이동은 판정에 쓰지 않습니다(12/01 사용자: 렌즈가 젖으면 못 잡고 옆 차선 헤더와 헷갈림).
#  - 묶음(EarlyDepartGroup): event_config.early_depart.groups(콘 NG 묶음과 따로). 묶음 안 한 대라도 출발을 보면 그 잠김
#    (감시 세션)에 이벤트 한 건, 그 카메라 화면으로 냅니다. 나머지 카메라는 그 순간 사진을 함께 남깁니다.
#  - 2호기 PLC 로그(11/25~12/01, 샤시 차선 위 잠김 1,614번): 잠김·풀림 때 hoist 2,780~2,870(중앙 약 2,820),
#    트롤리 3,000~4,000(배 쪽은 5,500 이상). 그래서 hoist 2,650 이상·트롤리 2,800~4,300을 처음 값으로 둡니다.
# shortcut: 실제 "잠긴 채 출발" 영상이 없어, 출발 감지는 정상 출발(잠금 해제 뒤) 영상으로만 확인한 처음 값입니다.
EARLY_DEPART_DEFAULTS = dict(
    hoist_min_pos=2650,          # 이 값 이상(샤시 높이 근처까지 내려옴)일 때만 감시. 샤시 위 잠김 높이 약 2,820
    lift_off_hoist=60,           # 이번 잠금에서 차선 위 가장 낮았던 hoist_pos보다 이만큼 넘게 올라오면 뜬 것으로 보고 감시를 끝냄
                                 # (0이면 안 봄, trolley_range가 없어도 안 봄). 2호기 12/01 PLC 138구간: hoist_min_pos만 보면
                                 # 뜨기 시작한 뒤에도 중앙 2초(최대 24초) 감시가 남았음. 줄이 느슨했다 팽팽해지는 폭(착지 핀이
                                 # 떨어질 때까지 hoist 중앙 12, 최대 47)보다 크게 둠
    trolley_range=[2800, 4300],  # 트롤리가 이 안(샤시 차선 위)일 때만 감시. [] 또는 null이면 보지 않음
    gate_on_sec=1.0,             # 잠금이 이만큼 이어져야 감시 시작(잠금 신호 깜빡임 거르기, PLC는 1초 간격)
    gate_off_sec=0.0,            # PLC가 끊긴 것으로 정해진(새 값이 plc_cps.stale_sec 5초 동안 없음) 뒤 더 기다리는 시간. 2 → 0(12/16 사용자: 합쳐서 5초).
                                 # 잠금 풀림·들어 올림·차선 밖은 정상 상태라 바로 끝냄(풀고 나서 출발하면 알람 없음, 12/01 사용자)
    observe_hz=10.0,             # 감시 중 side 모델 관측 횟수 상한(콘 NG 검출을 같이 쓰는 프레임은 세지 않음)
    container_conf=0.5,          # 기준으로 삼을 컨테이너·탱크 점수
    header_conf=0.4,             # 샤시 띠를 가리는 차로 볼 YT_HEADER 점수(헤더는 판정에 안 씀)
    min_w_frac=0.1,              # 컨테이너 상자 가로가 화면 폭의 이만큼은 돼야 기준으로 씀
    height_tol_frac=0.06,        # 컨테이너 바닥이 기준에서 이만큼(화면 높이 비율) 넘게 오르내리면 컨테이너 이동은 안 잼(로그용)
    band_height_frac=0.6,        # 샤시 띠: 컨테이너 바닥부터 컨테이너 높이의 이 비율만큼 아래
    band_max_width=320,          # 샤시 띠를 이 가로로 줄여 위상 상관(가벼움)
    flow_min_px=0.5,             # 샤시 띠 광류(줄인 그림 기준 px/프레임)가 이보다 큰 화소를 '움직이는 화소'로 셈
    flow_min_frac=0.25,          # 띠에서 움직이는 화소가 이 비율 이상이고 같은 쪽으로 움직일 때만 그 프레임 이동을 더함
    band_cover_max=0.2,          # 기준에 없던 상자(옆 차선 YT·컨테이너)가 띠를 이 비율 넘게 덮으면 그 프레임 띠 이동은 안 셈
    land_hoist_pos=2820,         # 컨테이너가 샤시에 내려앉았을 때의 hoist_pos(2호기 잠김·풀림 2,780~2,870). 떠 있을 때 샤시 띠를
                                 # 내려앉을 자리 아래로 잡는 데 씀(0이면 지금 바닥 바로 아래)
    container_height_cm=259,     # 컨테이너 높이(cm, 8.5ft). hoist 차이(cm)를 화면 px로 바꿀 때 씀
    cont_move_frac=0.04,         # 컨테이너 상자가 화면 폭의 이 비율 넘게 옆으로 가면 움직이는 중(1280폭 약 51px).
                                 # 들어 올릴 때 흔들림(2호기 12/01 재생 20px)보다 크게 둔 처음 값, 시험 로그로 조정
    cont_move_conf=0.8,          # 컨테이너 좌우 이동을 재는 상자의 최소 점수(선명한 화면 0.93~0.98, 물방울 낀 화면 0.5~0.6)
    cont_max_step_frac=0.03,     # 한 프레임(0.1초)에 화면 폭의 이만큼 넘게 튀면 검출 흔들림으로 보고 기준을 다시 잡음
    cont_band_agree=0.3,         # 샤시 띠가 보일 때: 띠 이동이 컨테이너 이동의 이 비율 이상 같은 쪽이어야 컨테이너 이동을 셈
    crane_move_hoist=30,         # PLC hoist_pos가 한 번(약 1초)에 이만큼 변하면 호이스트가 움직이는 중(착지 때 떨림 10~20)
    crane_move_trolley=40,       # PLC trolley_pos가 한 번에 이만큼 변하면 트롤리가 움직이는 중(멈춰 있을 때 떨림 ~28)
    crane_hold_sec=1.5,          # 마지막으로 변한 뒤 이 시간까지는 움직이는 중으로 봄(PLC 1초 간격)
    move_frac=0.02,              # 화면 폭의 이 비율 넘게 옮겨 가면 움직이는 중(1280폭 약 26px)
    depart_sec=2.0,              # 움직임이 이만큼 이어지면 출발, 또는 ...
    line_up_max_frac=0.08,       # ... 이만큼 가면 출발(자리 맞춤 이동 30~90px/1920보다 큼)
    stop_sec=0.5,                # 출발로 정하기 전에 stop_sec 동안 이동이 화면 폭 stop_frac 안으로 멈추면 자리 맞춤
    stop_frac=0.003,
    # 작업 샤시 확인(PAC-147, side 7클래스일 때만): 앞 차선으로 지나가는 다른 YT를 우리 트럭 출발로 세지 않게, 감시 중 같은 자리에
    # 서 있던 샤시 상자를 기준으로 두고 그 샤시가 보일 때만 이동을 셈. 상자 끝이 화면 안에 있으면 띠 대신 그 끝의 이동을 씀
    chassis_conf=0.7,            # 샤시 점수(0.8 → 0.7, 12/16 사용자. 서 있는 작업 샤시 0.87~0.94, 흐리게 지나가는 샤시는 거의 안 잡히거나 0.4~0.75)
    chassis_min_w_frac=0.1,      # 기준 샤시로 기억할 상자의 최소 가로(화면 폭 비율). 223번 왼쪽 아래 고정물(폭 138px, 점수 0.75~0.8)이 샤시로 잡힘
    chassis_ref_obs=3,           # 이만큼 이어서 같은 자리(chassis_ref_frac 안)면 기준 샤시
    chassis_ref_frac=0.02,
    chassis_step_frac=0.04,      # 0.1초에 화면 폭의 이만큼까지 옮겨 간 상자만 같은 샤시로 이음
    chassis_gap_max=5.0,         # 가렸다 다시 보일 때 chassis_step_frac의 최대 몇 배까지 옮겨 있어도 이을지
    chassis_y_frac=0.05,         # 위·아래 끝이 기준에서 화면 높이의 이 비율 안(앞 차선 샤시는 더 크고 높게 보임)
    chassis_person_frac=0.02,    # 샤시 끝에서 이 안에 사람이 겹치면 그 끝은 안 씀
    cut_near_frac=0.03,          # 앞 차선 차로 볼 상자: 아래 끝이 작업 샤시 아래 끝보다 화면 높이의 이만큼 넘게 아래(카메라에 더 가까움).
                                 # 그 차(YT 헤드·다른 샤시·다른 컨테이너)가 샤시·컨테이너 상자 끝에 붙어 바깥으로 이어지면 그 끝은 잘린 것이라 안 씀
                                 # (12/18 13:31 2호기 221: 지나가는 헤드가 샤시·컨테이너 오른쪽 끝을 같이 잘라 -249px·-165px로 알람.
                                 # 그 헤드 아래 끝은 샤시보다 76~110px 아래(1080 기준), 같은 차선 차는 같은 땅에 서 있어 아래 끝이 비슷함)
    chassis_flow_agree=0.2,      # 샤시가 움직였을 때 띠 흐름이 샤시 이동의 이 비율(또는 화면 폭의 chassis_flow_min) 이상 같은 쪽이거나,
    chassis_flow_min=0.02,       # 컨테이너가 같은 쪽으로 샤시의 절반 이상 갔어야 셈
    chassis_still_min=0.4,       # 기준 때 샤시 무늬(세로 윤곽이 있는 블록)가 이 비율 이상 제자리에 남아 있으면 안 움직인 것으로 봄
                                 # (12/16 2호기 원본 영상: 실제로 떠난 장면 20개 0~0.30, 다른 트럭이 샤시 끝을 가린 장면 0.48)
    chassis_track_hz=2.0,        # 감시 전에도 샤시를 따라가는 side 관측 횟수(콘 NG가 본 프레임은 그 검출을 그대로 씀)
    chassis_lost_sec=3.0,        # 기준 샤시가 이만큼 안 보이고 다른 샤시가 서 있으면 그 샤시를 새 기준으로
    chassis_keep_sec=30.0,       # 감시 전: 기준 샤시가 이만큼 안 보이면 떠난 것으로 보고 버림
    chassis_edge_px=10,          # 기준·지금 모두 화면 끝에서 이만큼 안이면(계속 잘려 있음) 그 끝은 이동에 안 씀
    max_gap_sec=1.0,             # 유효 관측(헤더·샤시 띠)이 이보다 오래 끊기면 '움직이는 중'을 처음부터 다시 셈(10fps 약 10장)
    stats_sec=10.0,              # 감시 중 카메라마다 이 간격으로 [EARLY_DEPART] stats 한 줄
)

EARLY_DEPART_RECORDERS = {}      # 카메라 키 -> (VideoRecorder, cam_id): 묶음 사진(save_group_companions)이 씁니다

SIDE_PERSON_CLASS = 3            # side.dxnn person
SIDE_YT_HEADER_CLASS = 4         # side.dxnn YT_HEADER
SIDE_SHELTER_CLASS = 5           # side 7클래스 shelter(대피소, 12/14)
SIDE_CHASSIS_CLASS = 6           # side 7클래스 chassis(샤시, 12/14)


class EarlyDepartGate:
    """PLC로 '잡은 채 샤시 근처' 감시 구간을 정합니다. 켜질 때마다 세션 번호가 늘어납니다(세션당 이벤트 한 번).
    호이스트·트롤리 위치가 변하는 중인지도 여기서 봅니다(moving): 크레인이 컨테이너를 옮기는 동안은 컨테이너 움직임을
    트럭이 끈 것으로 세지 않습니다."""

    def __init__(self, logic, name):
        self.logic, self.name = logic, name
        self.on = False
        self.session = 0
        self.why = "PLC 없음"
        self.code = "NO_PLC"           # 화면 글자용(영문)
        self.locked_since = None
        self.off_since = None          # 감시 중 조건이 처음 아니게 된 시각(gate_off_sec 여유)
        self.low_hoist = None          # 이번 잠금에서 차선 위 가장 낮았던 hoist_pos(가장 큰 값): 뜬 것을 알아보는 기준
        self.plc_at_on = None
        self.on_t = None
        self.hoist = None              # 마지막 hoist_pos(샤시 띠 자리를 정할 때 씀)
        self._last_pos = None          # 마지막으로 본 (hoist_pos, trolley_pos)
        self._move_t = {"hoist": None, "trolley": None}   # 그 값이 마지막으로 크게 변한 시각

    def moving(self, what, now):
        """what("hoist"·"trolley") 위치가 최근 crane_hold_sec 안에 변했으면 True(크레인이 옮기는 중)."""
        at = self._move_t[what]
        return at is not None and 0 <= now - at < float(self.logic["crane_hold_sec"])

    def update(self, plc, now):
        cfg = self.logic
        if plc is None:
            # 감시 중 끊김은 gate_off_sec 동안 이어 갑니다. 그동안 잠금 시각을 지우면 값이 돌아온 순간 '잠금 확인 중'이 되어
            # 감시가 끝나고 새 세션이 열립니다(유예가 소용없음, 12/02 고침). 감시가 끝난 뒤에만 지웁니다.
            on = self._set(False, "PLC 값 없음(끊김·꺼짐·값 이상)", None, now, "NO_PLC")
            if not on:
                self.locked_since = self.low_hoist = None
            return on
        pos = (plc["hoist_pos"], plc["trolley_pos"])
        if self._last_pos is not None and pos != self._last_pos:
            # PLC 값은 1초마다 바뀌고 그 사이 프레임은 같은 값을 다시 봅니다. 값이 바뀐 순간의 변화량으로 판단합니다.
            if abs(pos[0] - self._last_pos[0]) >= float(cfg["crane_move_hoist"]):
                self._move_t["hoist"] = now
            if abs(pos[1] - self._last_pos[1]) >= float(cfg["crane_move_trolley"]):
                self._move_t["trolley"] = now
        self._last_pos, self.hoist = pos, pos[0]
        locked = plc["spreader_twistLock"] is True
        self.locked_since = (self.locked_since if self.locked_since is not None else now) if locked else None
        lane = cfg.get("trolley_range") or []
        in_lane = len(lane) != 2 or lane[0] <= plc["trolley_pos"] <= lane[1]
        lift_off = float(cfg.get("lift_off_hoist") or 0)
        # 차선 위에서 잠겨 있는 동안 가장 낮았던 높이. 차선 범위가 없으면 배 안에서 잠근 높이가 기준이 될 수 있어 쓰지 않습니다.
        if locked and len(lane) == 2 and in_lane:
            self.low_hoist = plc["hoist_pos"] if self.low_hoist is None else max(self.low_hoist, plc["hoist_pos"])
        else:
            self.low_hoist = None
        if not locked:
            why, code = "잠금 안 됨", "UNLOCKED"
        elif now - self.locked_since < float(cfg["gate_on_sec"]):
            why, code = "잠금 확인 중", "LOCK_WAIT"
        elif plc["hoist_pos"] < int(cfg["hoist_min_pos"]):
            why, code = f"들어 올림(hoist {plc['hoist_pos']} < {cfg['hoist_min_pos']})", f"HIGH H{plc['hoist_pos']}"
        elif not in_lane:
            why, code = f"샤시 차선 밖(trolley {plc['trolley_pos']})", f"OUT_LANE T{plc['trolley_pos']}"
        elif lift_off > 0 and self.low_hoist is not None and plc["hoist_pos"] <= self.low_hoist - lift_off:
            why = f"들어 올림(뜸: hoist {plc['hoist_pos']}, 가장 낮았던 {self.low_hoist}에서 {lift_off:g} 넘게 올라옴)"
            code = f"LIFTED H{plc['hoist_pos']}"
        else:
            why, code = None, "ON"
        return self._set(why is None, why, plc, now, code)

    def _set(self, on, why, plc, now, code):
        if on:
            self.off_since = None
        elif self.on and code == "NO_PLC":
            # 감시 중 PLC 값이 안 들어옴: gate_off_sec 동안은 감시를 이어 갑니다(기준·이동 기록 유지).
            self.off_since = now if self.off_since is None else self.off_since
            if now - self.off_since < float(self.logic["gate_off_sec"]):
                self.why, self.code = f"감시 유지(조건 깨짐 {now - self.off_since:.1f}초: {why})", "HOLD"
                return True
        if on and not self.on:
            self.session += 1
            self.plc_at_on, self.on_t = dict(plc), now
            logger.info(f"[EARLY_DEPART] group={self.name} 감시 시작 session={self.session} hoist={plc['hoist_pos']} "
                        f"trolley={plc['trolley_pos']} landPin={plc['spreader_landPin']} "
                        f"length={plc['spreader_length']} twin={plc['spreader_twinMode']}")
        elif self.on and not on:
            logger.info(f"[EARLY_DEPART] group={self.name} 감시 끝 session={self.session} "
                        f"({now - self.on_t:.1f}초) 이유={why}")
            self.off_since = None
        self.on = on
        self.why = why or "감시 중"
        self.code = code
        return on


class EarlyDepartChassisTrack:
    """카메라 한 대의 작업 샤시(같은 자리에 서 있는 샤시). 감시 전부터 따라가서, 감시가 시작되는 순간 다른 차가 앞을 가려도
    어느 샤시가 우리 것인지 압니다(12/7~12/15 PAC-147 오탐 15건 중 11건이 5초 전부터 봐야 샤시가 잡힘)."""

    TEX_W, TEX_BW, TEX_BH = 640, 32, 20   # 무늬 비교 그림 가로, 블록 크기

    @classmethod
    def _edges(cls, gray):
        """세로 윤곽(가로 기울기) 그림, 가로 TEX_W. 샤시 들보의 가로선은 트럭이 움직여도 그대로라 쓰지 않습니다."""
        h, w = gray.shape[:2]
        small = cv2.resize(gray, (cls.TEX_W, int(round(h * cls.TEX_W / float(w)))), interpolation=cv2.INTER_AREA)
        return np.abs(cv2.Sobel(cv2.GaussianBlur(small, (3, 3), 0), cv2.CV_32F, 1, 0))

    @classmethod
    def _tex_blocks(cls, edges, box, w):
        k = cls.TEX_W / float(w)
        x1, y1, x2, y2 = (v * k for v in box)
        H, W = edges.shape
        top, bottom = int(y1 + 0.05 * (y2 - y1)), int(y1 + 0.75 * (y2 - y1))
        return [(x, y) for y in range(max(2, top), min(bottom, H - 2) - cls.TEX_BH, cls.TEX_BH)
                for x in range(max(2, int(x1) + 2), min(int(x2), W - 2) - cls.TEX_BW, cls.TEX_BW)
                if edges[y:y + cls.TEX_BH, x:x + cls.TEX_BW].mean() > 12]

    @classmethod
    def _still_frac(cls, ref, cur, blocks):
        """ref의 무늬 블록이 cur에서도 제자리(±2px)에 있는 비율. 블록이 적어 모르면 None."""
        if len(blocks) < 4:
            return None
        hit = sum(cv2.matchTemplate(cur[y - 2:y + cls.TEX_BH + 2, x - 2:x + cls.TEX_BW + 2],
                                    ref[y:y + cls.TEX_BH, x:x + cls.TEX_BW], cv2.TM_CCOEFF_NORMED).max() >= 0.8 for x, y in blocks)
        return hit / float(len(blocks))

    def __init__(self, logic):
        self.logic = logic
        self.run = []                 # 이어서 본 (상자, 윤곽 그림)
        self.drop()
        self.chassis, self.shift, self.edge_hidden, self.still, self.state = None, None, False, None, "noref"

    def drop(self):
        """기준을 버리고 다음에 서 있는 샤시를 다시 잡음."""
        self.ref = self.last = self.seen_t = self.tex = self.tex_t = None

    def _anchor(self, t, box, edges):
        self.ref, self.last, self.seen_t = box, box, t
        self.tex, self.tex_t = (edges, self._tex_blocks(edges, box, self.w)), t

    def _moved(self, box, frac):
        return any(abs(box[i] - self.ref[i]) > frac * self.w for i in (0, 2))

    def standing(self, t, hold_sec):
        """기준 샤시가 서 있는 채로 알려져 있는지(가려졌으면 hold_sec 안에 본 것까지)."""
        return self.ref is not None and t - self.seen_t <= hold_sec and not self._moved(self.last, self.logic["chassis_ref_frac"])

    def begin_watch(self, t):
        """감시 시작: 이미 움직이던 샤시는 기준으로 쓰지 않음."""
        if self.ref is not None and not self.standing(t, float(self.logic["chassis_keep_sec"])):
            self.drop()

    def observe(self, t, wh, others, gray, watching):
        """관측 하나. 결과: chassis(지금 상자, 가려졌거나 기준이 없으면 None), shift(기준에서 간 px, 끝이 안 보이면 None),
        edge_hidden(보이는 끝을 사람이 가림), still(제자리에 남은 무늬 비율), state(edge·band·hidden·noref)."""
        cfg, (w, h) = self.logic, wh
        self.w, self.h = w, h
        edges = self._edges(gray)
        boxes = [o["xyxy"] for o in others if o["cls"] == SIDE_CHASSIS_CLASS and o["conf"] >= cfg["chassis_conf"]]
        # 서 있는 샤시 찾기: 같은 자리에 chassis_ref_obs번. 화면을 가로질러 지나가는 샤시도 상자는 양 끝이 잘려 그대로이므로 무늬도 서 있어야 함
        wide = [b for b in boxes if b[2] - b[0] >= float(cfg["chassis_min_w_frac"]) * w]
        big = max(wide, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])) if wide else None
        n = int(cfg["chassis_ref_obs"])
        self.run = (self.run + [(big, edges)])[-n:] if big is not None else []
        parked = len(self.run) == n and all(abs(b[i] - big[i]) <= cfg["chassis_ref_frac"] * w for b, _ in self.run for i in (0, 2))
        if parked:
            still = self._still_frac(self.run[0][1], edges, self._tex_blocks(self.run[0][1], big, w))
            parked = still is None or still >= 0.6
        self.chassis, self.shift, self.edge_hidden, self.still = None, None, False, None
        if self.ref is not None:
            self.still = self._still_frac(self.tex[0], edges, self.tex[1])
            # 관측이 뜸할 때(감시 전)도 0.1초마다 chassis_step_frac씩 갈 수 있는 거리까지 같은 샤시로 이음
            step = cfg["chassis_step_frac"] * w * min(float(cfg["chassis_gap_max"]), max(1.0, (t - self.seen_t) * 10.0))
            tol_y = cfg["chassis_y_frac"] * h
            e = float(cfg["chassis_edge_px"])
            near = lambda b: [abs(b[i] - self.last[i]) <= step for i in (0, 2)]
            inside = (self.last[0] > e, self.last[2] < w - e)   # 화면 안에 보이던 끝
            # 두 끝이 다 가깝거나, 화면 안에 보이던 끝 하나가 가까우면 같은 샤시(다른 끝은 가려지거나 화면 밖으로 나가 크게 바뀔 수 있음)
            same = [b for b in boxes if (all(near(b)) or any(n_ and in_ for n_, in_ in zip(near(b), inside)))
                    and abs(b[1] - self.ref[1]) <= tol_y and abs(b[3] - self.ref[3]) <= tol_y]
            if self.still is not None and self.still >= float(cfg["chassis_still_min"]):
                # 무늬가 제자리: 상자 끝이 어떻게 보이든 트럭은 서 있음(앞을 지나가는 차·사람이 일부만 가린 것)
                self.chassis, self.shift, self.last, self.seen_t = self.ref, 0.0, self.ref, t
            elif same:
                self.last, self.seen_t = min(same, key=lambda b: abs(b[0] - self.last[0]) + abs(b[2] - self.last[2])), t
                self.chassis = self.last
                self._measure(others, w)
        if self.ref is None:
            if parked:
                self._anchor(t, big, edges)
                self.chassis = big
                self._measure(others, w)
        elif parked and self._moved(big, cfg["chassis_ref_frac"]) and self.shift != 0.0 and (
                t - self.seen_t >= float(cfg["chassis_lost_sec"]) or (not watching and self.chassis is not None)):
            # 자리를 옮겨 섰거나(감시 전), 기준 샤시가 안 보인 지 오래고 다른 샤시가 서 있음: 그 샤시가 작업 샤시
            self._anchor(t, big, edges)
            self.chassis, self.shift, self.edge_hidden = big, 0.0, False
        elif not watching:
            if t - self.seen_t >= float(cfg["chassis_keep_sec"]) or (
                    self.shift is not None and abs(self.shift) >= float(cfg["move_frac"]) * w):
                self.drop()   # 떠남
                self.chassis = self.shift = None
            elif parked and not self._moved(big, cfg["chassis_ref_frac"]) and t - self.tex_t >= 5.0:
                self.tex, self.tex_t = (edges, self._tex_blocks(edges, self.ref, w)), t   # 조명·실린 짐이 바뀐 것 따라가기
        self.state = "edge" if self.shift is not None else "band" if self.chassis is not None else \
            "noref" if self.ref is None else "hidden"

    @staticmethod
    def cut_ends(box, ref, blockers, floor, m):
        """box의 (왼쪽, 오른쪽) 끝이 앞 차선으로 지나가는 차에 잘렸는지. 잘린 끝은 기준(ref)보다 안쪽으로 줄어 있고, 그 끝에
        아래 끝이 floor보다 아래인(카메라에 더 가까운) 상자가 붙어서 바깥쪽으로 이어집니다. 트럭이 실제로 떠날 때 뒤쪽 끝은
        뒤에 아무것도 없고, 앞쪽 끝(자기 헤드 쪽)은 바깥으로 나가므로 걸리지 않습니다."""
        out = []
        for i, inward in ((0, box[0] > ref[0]), (2, box[2] < ref[2])):
            out.append(inward and any(
                b[3] > floor and min(b[3], box[3]) > max(b[1], box[1]) and b[0] - m <= box[i] <= b[2] + m
                and (b[0] < box[0] - m if i == 0 else b[2] > box[2] + m) for b in blockers))
        return out

    def blockers(self, others, containers=(), skip=None):
        """끝을 자를 수 있는 다른 차 상자(YT 헤드·다른 샤시·잡은 것이 아닌 컨테이너). skip은 잡은 컨테이너 상자."""
        cfg = self.logic
        return [o["xyxy"] for o in others if o["xyxy"] is not self.chassis and (
            (o["cls"] == SIDE_YT_HEADER_CLASS and o["conf"] >= cfg["header_conf"]) or o["cls"] == SIDE_CHASSIS_CLASS)] + \
            [c["xyxy"] for c in containers if c["xyxy"] is not skip and c["conf"] >= cfg["container_conf"]]

    def _measure(self, others, w):
        """지금 상자가 기준에서 옆으로 간 거리(shift)와 사람·지나가는 차가 끝을 가렸는지(edge_hidden)."""
        cfg, c, r = self.logic, self.chassis, self.ref
        e, m = float(cfg["chassis_edge_px"]), cfg["chassis_person_frac"] * w
        veh = self.cut_ends(c, r, self.blockers(others), r[3] + float(cfg["cut_near_frac"]) * self.h, m)
        # 사람이 가린 끝은 상자가 줄어든 것이라 안 씀(12/09 15:31 223: 걸어가는 작업자를 따라 왼쪽 끝이 530px 감)
        hid = [any(o["cls"] == SIDE_PERSON_CLASS and o["xyxy"][0] - m <= c[i] <= o["xyxy"][2] + m
                   and min(o["xyxy"][3], c[3]) > max(o["xyxy"][1], c[1]) for o in others) or v
               for i, v in zip((0, 2), veh)]
        cut = (max(c[0], r[0]) <= e, min(c[2], r[2]) >= w - e)   # 기준·지금 모두 화면 끝에서 잘린 끝
        d = [c[i] - r[i] for i, k, hd in zip((0, 2), cut, hid) if not k and not hd]
        self.edge_hidden = not d and any(hid)
        self.shift = (min(d, key=abs) if len(d) < 2 or d[0] * d[1] > 0 else 0.0) if d else None


class EarlyDepartCamState:
    """카메라 한 대: 잡은 컨테이너(가장 큰 컨테이너 상자)를 기준으로 두 가지 가로 움직임을 재서 출발을 정합니다.
    - container: 컨테이너 상자 자체가 옆으로 감(샤시에 얹힌 채 트럭이 끌고 감). 크레인(호이스트)이 옮기는 중이거나
      상자가 위아래로 옮겨졌으면 세지 않고 그 자리를 새 기준으로 잡습니다. 검출 흔들림을 거르려고 점수 cont_move_conf
      이상인 상자만, 한 번에 cont_max_step_frac 넘게 튀지 않은 값만 쓰고, 샤시 띠가 보이면 띠도 같은 쪽으로
      움직였을 때만 셉니다(띠가 안 보이는 화면에서는 컨테이너만으로 판정).
    - chassis_band: 컨테이너가 내려앉을 자리 바로 아래(샤시 자리) 화면이 옆으로 흘러감(컨테이너는 떠 있고 트럭만 빠짐).
    YT_HEADER는 판정에 쓰지 않고(12/01 사용자), 샤시 띠를 가리는 다른 차를 알아보는 데만 씁니다."""
    MOVE_KEYS = {"chassis": "move_frac", "chassis_band": "move_frac", "container": "cont_move_frac"}

    def __init__(self, logic):
        self.logic = logic
        self.reset()

    def reset(self):
        self.anchor = None            # {'t', 'wh', 'cont', 'heads', 'band': (띠 그림, [x1, y1, x2, y2], 줄인 비율)}
        self.prev_band = None         # 직전 프레임 띠 그림(광류)
        self.band_disp = 0.0          # 기준 뒤 띠의 누적 가로 이동(원본 px)
        self.cont_ref = None          # 컨테이너 좌우 이동의 기준 상자(크레인이 멈춘 뒤 처음 본 자리)
        self.cont_last = None         # 마지막으로 이은 컨테이너 상자
        self.cont_shift_last = None   # (시각, 그때 잰 컨테이너 좌우 이동): 한 번에 튄 값(검출 흔들림) 거르기
        self.last_valid_t = None      # 마지막 유효 관측 시각
        self.moving_since = None
        self.departed_t = None
        self.shift_hist = deque()     # (t, 이동 px, 무엇으로) 자리 맞춤(멈춤) 판단용
        self.repositions = 0
        self.last = None              # 마지막 측정 {'shift', 'by', 'parts', 'box'}

    def _band(self, gray, box, w, h, hoist):
        """샤시 띠 자리: 컨테이너가 내려앉았을 때의 바닥(지금 바닥 + 남은 내려갈 거리)부터 컨테이너 높이의
        band_height_frac만큼 아래. 남은 거리는 PLC 높이(land_hoist_pos - hoist, cm)를 컨테이너 상자 높이
        (container_height_cm)로 화면 px로 바꿉니다. 떠 있을 때 띠를 바닥 바로 아래로 잡으면 샤시가 아니라 빈 틈을 봅니다."""
        x1, y1, x2, y2 = box
        cfg = self.logic
        drop = 0.0
        if hoist is not None and float(cfg["land_hoist_pos"]) > 0:
            drop = max(0.0, float(cfg["land_hoist_pos"]) - hoist) * (y2 - y1) / float(cfg["container_height_cm"])
        top = y2 + drop
        rect = [int(max(0, x1)), int(max(0, top)), int(min(w, x2)), int(min(h, top + (y2 - y1) * float(cfg["band_height_frac"])))]
        if rect[2] - rect[0] < 32 or rect[3] - rect[1] < 16:
            return None
        return self._band_at(gray, rect)

    def _band_at(self, gray, rect):
        x1, y1, x2, y2 = rect
        scale = min(1.0, float(self.logic["band_max_width"]) / (x2 - x1))
        crop = gray[y1:y2, x1:x2]
        if scale < 1.0:
            crop = cv2.resize(crop, (max(8, int((x2 - x1) * scale)), max(8, int((y2 - y1) * scale))),
                              interpolation=cv2.INTER_AREA)
        return np.ascontiguousarray(crop), rect, scale

    @staticmethod
    def _pick_container(containers, logic, w):
        """잡은 컨테이너 = 가장 큰 컨테이너·탱크(콘 카메라는 작업 차선이 가장 가깝게 크게 보임). 스프레더는 화면에
        거의 안 보여(12/01 사용자) 쓰지 않습니다. 카메라 쪽 앞 차선에 다른 컨테이너가 서는 카메라는 작업 차선 ROI를 그립니다."""
        good = [c["xyxy"] for c in containers if c["conf"] >= logic["container_conf"]
                and c["xyxy"][2] - c["xyxy"][0] >= logic["min_w_frac"] * w]
        return max(good, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])) if good else None

    @staticmethod
    def _cover(rect, boxes):
        """rect를 boxes가 덮는 가장 큰 비율."""
        area = max(1.0, (rect[2] - rect[0]) * (rect[3] - rect[1]))
        best = 0.0
        for b in boxes:
            iw, ih = min(rect[2], b[2]) - max(rect[0], b[0]), min(rect[3], b[3]) - max(rect[1], b[1])
            if iw > 0 and ih > 0:
                best = max(best, iw * ih / area)
        return best

    def update(self, t, wh, containers, others, gray, hoist=None, hoist_moving=False, trolley_moving=False, track=None):
        """한 관측(containers·others는 카메라 ROI로 거른 것, hoist·*_moving은 PLC). track은 이번 관측까지 본 작업 샤시
        (EarlyDepartChassisTrack, side 모델이 샤시를 못 찾는 5클래스면 None). 반환: 이번에 출발로 정했으면 True."""
        cfg, (w, h) = self.logic, wh
        if self.departed_t is not None:
            return False
        if self.anchor is not None and (self.anchor["wh"] != tuple(wh) or trolley_moving):
            # 원본 크기가 바뀜, 또는 트롤리가 움직이는 중(화면 속 컨테이너 자리가 바뀜): 기준을 버리고 다시 잡습니다.
            self.reset()
        if trolley_moving:
            return False
        heads = [o["xyxy"] for o in others if o["cls"] == SIDE_YT_HEADER_CLASS and o["conf"] >= cfg["header_conf"]]
        if self.anchor is None:
            cont = self._pick_container(containers, cfg, w)
            if cont is None:
                return False
            self.anchor = {"t": t, "wh": tuple(wh), "cont": cont, "heads": heads, "band": self._band(gray, cont, w, h, hoist)}
            self.prev_band = self.anchor["band"][0] if self.anchor["band"] else None
            self.band_disp = 0.0
            self.cont_last = cont
            self.cont_ref = None
            self.last_valid_t = t
            self.shift_hist.clear()
            self.moving_since = None
            return False
        a, parts, boxes, info = self.anchor, {}, {}, {}
        has_chassis = track is not None
        chassis, ch_shift, edge_hidden = (track.chassis, track.shift, track.edge_hidden) if has_chassis else (None, None, False)
        if has_chassis and track.still is not None:
            info["chassis_still"] = round(track.still, 2)
        occluded = has_chassis and track.ref is not None and chassis is None   # 기준 샤시가 가려짐: 지나가는 차만 보임
        # 1) 컨테이너 좌우 이동: 직전에 이은 상자와 가장 많이 겹치는 컨테이너(옆 차선 컨테이너로 바뀌지 않게)
        near = [c for c in containers if c["conf"] >= cfg["container_conf"]
                and calculate_iou(c["xyxy"], self.cont_last) > 0.3]
        best = max(near, key=lambda c: calculate_iou(c["xyxy"], self.cont_last)) if near else None
        cont, cont_shift = (best["xyxy"] if best else None), None
        if occluded:
            self.cont_ref = None   # 앞 차선 YT의 컨테이너를 잡은 컨테이너로 잇지 않게
        elif cont is not None and has_chassis and self.cont_ref is not None and any(EarlyDepartChassisTrack.cut_ends(
                cont, self.cont_ref, track.blockers(others, containers, cont),
                (track.ref[3] if track.ref is not None else cont[3] + 0.4 * (cont[3] - cont[1])) + float(cfg["cut_near_frac"]) * h,
                cfg["chassis_person_frac"] * w)):
            # 앞 차선으로 지나가는 차가 컨테이너 상자 끝을 잘랐음: 줄어든 만큼을 이동으로 세지 않고 이번 관측은 건너뜁니다
            # (샤시 끝도 같이 잘려 둘이 '같은 쪽으로 갔다'고 맞아떨어짐, 12/18 13:31 2호기 221)
            info["container_cut"] = True
        elif cont is not None:
            self.cont_last = cont
            if hoist_moving or best["conf"] < cfg["cont_move_conf"]:
                # 크레인이 옮기는 중이거나 상자가 흐림(렌즈 물방울 등, 점수 낮음): 세지 않고 기준을 버립니다.
                self.cont_ref = None
            elif self.cont_ref is None or abs(cont[3] - self.cont_ref[3]) >= cfg["height_tol_frac"] * h:
                # 새 기준, 또는 위아래로 옮겨짐(크레인이 옮긴 것): 지금 자리를 기준으로
                self.cont_ref, self.cont_shift_last = cont, (t, 0.0)
            else:
                r = self.cont_ref
                c_shift = ConeCameraState._shift((cont[0] + cont[2] - r[0] - r[2]) / 2, cont[0], cont[2], r[0], r[2], w, 10)
                lt, ls = self.cont_shift_last
                if abs(c_shift - ls) > float(cfg["cont_max_step_frac"]) * w * max(1.0, (t - lt) * 10.0):
                    # 한 번에 튐: 트럭이 끄는 움직임이 아니라 검출 상자가 흔들린 것(2호기 12/01 재생: 물방울 낀 221에서
                    # 서 있는 컨테이너 상자 끝이 173px 튐). 지금 자리를 새 기준으로 잡습니다.
                    self.cont_ref, self.cont_shift_last = cont, (t, 0.0)
                else:
                    self.cont_shift_last, cont_shift = (t, c_shift), c_shift
        # 2) 샤시 띠 가로 이동(광류 누적)
        if a["band"] is not None:
            rect, scale = a["band"][1], a["band"][2]
            # 띠를 가리는 다른 물체(기준 때 없던 자리의 YT 헤드, 우리 것이 아닌 컨테이너): 앞 차선 차가 지나가며 가리면 띠가 움직여 보입니다.
            strangers = [b for b in heads if all(calculate_iou(b, ah) <= 0.3 for ah in a["heads"])] + \
                        [c["xyxy"] for c in containers if c["xyxy"] is not cont]
            cur = self._band_at(gray, rect)[0]
            covered = self._cover(rect, strangers) > cfg["band_cover_max"] \
                or (has_chassis and (chassis is None or edge_hidden))
            if self.prev_band is not None and cur.shape == self.prev_band.shape and not covered:
                flow = cv2.calcOpticalFlowFarneback(self.prev_band, cur, None, 0.5, 3, 15, 3, 5, 1.2, 0)
                fx = flow[..., 0]
                moving = np.abs(fx) > float(cfg["flow_min_px"])
                frac = float(moving.mean())
                step = float(np.median(fx[moving])) if frac >= float(cfg["flow_min_frac"]) else 0.0
                # 같은 쪽으로 움직이는 화소가 많아야(움직이는 화소 중 같은 부호 70% 이상) 이동으로 셈
                if step and float((np.sign(fx[moving]) == np.sign(step)).mean()) < 0.7:
                    step = 0.0
                self.band_disp += step / scale
                info["band_moving_frac"] = round(frac, 2)
            self.prev_band = cur
            if ch_shift is not None:
                # 샤시 끝이 보임: 샤시 상자가 실제로 간 거리로 잼. 서 있으면 쌓인 흐름(앞을 지나간 사람·차)을 버리고, 움직였으면
                # 띠 흐름도 같은 쪽이어야 셈(상자만 줄어든 것 거르기)
                info["band_flow"] = round(self.band_disp, 1)
                if abs(ch_shift) < float(cfg["move_frac"]) * w:
                    if abs(ch_shift) < 0.5 * float(cfg["move_frac"]) * w:
                        self.band_disp = 0.0
                    parts["chassis"], boxes["chassis"] = ch_shift, chassis
                elif (self.band_disp * ch_shift > 0 and abs(self.band_disp) >= min(
                        float(cfg["chassis_flow_agree"]) * abs(ch_shift), float(cfg["chassis_flow_min"]) * w)) \
                        or (cont_shift is not None and cont_shift * ch_shift > 0 and abs(cont_shift) >= 0.5 * abs(ch_shift)):
                    parts["chassis"], boxes["chassis"] = ch_shift, chassis
                else:
                    info["chassis_alone"] = round(ch_shift, 1)
            elif not covered:
                parts["chassis_band"] = self.band_disp
                boxes["chassis_band"] = rect
        if cont_shift is not None:
            band = parts.get("chassis", parts.get("chassis_band"))
            if (band is not None and abs(cont_shift) >= float(cfg["cont_move_frac"]) * w
                    and (band * cont_shift <= 0 or abs(band) < float(cfg["cont_band_agree"]) * abs(cont_shift))):
                # 트럭이 컨테이너를 끌면 그 아래 샤시도 같이 갑니다. 샤시 띠가 같이 안 움직였으면 컨테이너만 흔들린 것
                # (매달린 채 흔들림, 검출 흔들림)이라 세지 않고 로그에만 남깁니다.
                info["container_alone"] = round(cont_shift, 1)
            else:
                parts["container"], boxes["container"] = cont_shift, cont
        if not parts:
            return False
        if self.last_valid_t is not None and t - self.last_valid_t > float(cfg["max_gap_sec"]):
            # 관측이 끊겼던 사이는 움직였는지 모름: 끊기기 전부터 이어진 '움직이는 중'으로 치지 않습니다.
            self.moving_since = None
            self.shift_hist.clear()
        self.last_valid_t = t
        # 기준(컨테이너 cont_move_frac, 샤시 띠 move_frac)에 견줘 더 크게 움직인 쪽으로 판정합니다.
        limit = {k: float(cfg[self.MOVE_KEYS[k]]) * w for k in parts}
        by = max(parts, key=lambda k: abs(parts[k]) / limit[k])
        shift = parts[by]
        self.last = {"shift": shift, "by": by, "parts": {**{k: round(v, 1) for k, v in parts.items()}, **info},
                     "box": boxes[by]}
        self.shift_hist.append((t, shift, by))
        while self.shift_hist and self.shift_hist[0][0] < t - 2 * cfg["stop_sec"]:
            self.shift_hist.popleft()
        if abs(shift) < limit[by]:
            self.moving_since = None
            return False
        if self.moving_since is None:
            self.moving_since = t
        if abs(shift) >= cfg["line_up_max_frac"] * w or t - self.moving_since >= cfg["depart_sec"]:
            self.departed_t = t
            return True
        past = [p for p in self.shift_hist if p[0] <= t - cfg["stop_sec"] and p[2] == by]
        if t - self.moving_since >= cfg["stop_sec"] and past and abs(shift - past[-1][1]) < cfg["stop_frac"] * w:
            # 조금 움직였다 멈춤: 크레인 아래 자리 맞춤으로 보고 지금 자리를 새 기준으로 잡습니다.
            repositions = self.repositions + 1
            self.reset()
            self.repositions = repositions
            if track is not None:
                track.drop()
            logger.info(f"[EARLY_DEPART] 자리 맞춤으로 보고 기준을 다시 잡음 by={by} shift={shift:.0f}px "
                        f"(다시 잡은 횟수 {self.repositions})")
        return False

    @property
    def stage(self):
        if self.departed_t is not None:
            return "DEPART"
        if self.moving_since is not None:
            return "MOVING"
        return "WATCH" if self.anchor is not None else "WAIT"


class EarlyDepartGroup(EventGroup):
    """같은 차선을 보는 카메라 묶음의 감시 구간(PLC)과 카메라별 출발 판정. 카메라 워커마다 부르므로 잠금 안에서 처리합니다."""
    KIND = "early_depart_group"        # 묶음 결과 폴더 events/early_depart_group/<그룹>/ (save_group_companions)
    RECORDERS = EARLY_DEPART_RECORDERS
    START_LOG = "[EARLY_DEPART] 판정 그룹 '{name}' 시작 (카메라 {members})"

    def __init__(self, name, cfg):
        super().__init__(name, cfg)   # 묶음 4분할 영상은 만들지 않음(video는 늘 None)
        self.logic = {**EARLY_DEPART_DEFAULTS, **(cfg.get("logic") or {})}
        self.gate = EarlyDepartGate(self.logic, name)
        self.cams = {}
        self.sent_session = None
        self.tracks = {}                   # 카메라 키 -> EarlyDepartChassisTrack(감시 전에도 계속)

    def track(self, camera_key, t, wh, others, gray):
        """작업 샤시 추적에 관측 하나를 넣음. 반환 EarlyDepartChassisTrack."""
        with self.lock:
            tr = self.tracks.setdefault(camera_key, EarlyDepartChassisTrack(self.logic))
            tr.observe(t, wh, others, gray, watching=camera_key in self.cams)
            return tr

    def gate_update(self, plc, now):
        with self.lock:
            on = self.gate.update(plc, now)
            if not on and self.cams:
                self.cams.clear()
            return on, self.gate.session

    def update(self, camera_key, session, t, wh, containers, others, gray, track=None):
        """감시 중 한 카메라 관측(session = 관측 전에 gate_update로 받은 세션). 반환 (이벤트 dict 또는 None, 그 카메라 상태).
        관측(추론)하는 사이 다른 카메라가 감시를 끝냈거나 새 세션이 열렸으면 이 관측은 버립니다."""
        with self.lock:
            if not self.gate.on or self.gate.session != session:
                return None, self.cams.get(camera_key) or EarlyDepartCamState(self.logic)
            st = self.cams.get(camera_key)
            if st is None or st.session != session:
                st = self.cams[camera_key] = EarlyDepartCamState(self.logic)
                st.session = session
                if track is not None:
                    track.begin_watch(t)
            g = self.gate
            departed = st.update(t, wh, containers, others, gray, hoist=g.hoist,
                                 hoist_moving=g.moving("hoist", t), trolley_moving=g.moving("trolley", t), track=track)
            if not departed or self.sent_session == session:
                return None, st
            self.sent_session = session
            plc = self.gate.plc_at_on or {}
            moving = sorted(k for k, s in self.cams.items() if s.moving_since is not None or s.departed_t is not None)
            event = {"session": session, "t": round(t, 3), "move_start": round(st.moving_since, 3),
                     "by": st.last["by"], "shift_px": round(st.last["shift"], 1),
                     "shift_frac": round(st.last["shift"] / float(wh[0]), 4), "parts": st.last["parts"],
                     "box": st.last["box"], "repositions": st.repositions, "move_cams": moving,
                     "watch_for_sec": round(t - self.gate.on_t, 1) if self.gate.on_t is not None else None,
                     "plc_at_watch_start": {k: plc.get(k) for k in ("hoist_pos", "trolley_pos", "spreader_landPin",
                                                                    "spreader_length", "spreader_twinMode")}}
            logger.warning(f"[EARLY_DEPART] group={self.name} 잡은 채 트럭 출발 session={session} cam={camera_key} "
                           f"by={event['by']} shift={event['shift_px']}px parts={event['parts']} move_cams={moving}")
            return event, st


class EarlyDepartDetector(SourceFrameDetector):
    """작업중 트럭출발 감지. run_logic이 넘기는 값: camera_key, source_frame, camera_time(콘 NG와 같음),
    cone_obs(같은 카메라 콘 NG가 이번 프레임에 찾은 side 검출, 있으면 다시 추론하지 않음)."""
    gui_name = "EARLY DEPART"
    group_class = EarlyDepartGroup
    TID_BASE = 950000  # 이벤트 tid = TID_BASE + 감시 세션 번호(콘 900,000+와 겹치지 않게)

    @classmethod
    def stream_spec(cls):
        """원본 가로 early_depart.source_max_width(기본 1280)로, 초당 source_max_fps(기본 10)장 받습니다."""
        cfg = SYS_CFG["event_config"][EARLY_DEPART_EVENT]
        return cls.stream_reader, fps_cap(cfg.get("source_max_fps"), 10.0), int(cfg.get("source_max_width") or 1280)

    def frame_inputs(self, cam, ctx):
        # 콘 NG와 같은 원본·시각. 같은 카메라 콘 NG가 이번 프레임에 찾은 side 검출(last_obs)을 같이 씁니다.
        return {**super().frame_inputs(cam, ctx), 'cone_obs': getattr(cam.handlers.get(CONE_NG_EVENT), "last_obs", None)}

    def __init__(self, config, roi_poly=None, roi_lines=None):
        super().__init__(config, roi_poly, roi_lines)
        self.group = None
        self.overlay = None
        self._last_obs_t = None
        self._stats = None

    def _log_stats(self, camera_key, t, st, own_infer):
        s = self._stats
        if s is None or t < s["t0"]:
            s = self._stats = {"t0": t, "n": 0, "infer": 0, "max": {}, "by": Counter(), "stages": Counter()}
        s["n"] += 1
        s["infer"] += own_infer
        if st.last is not None:
            for key in st.MOVE_KEYS:   # 부위(컨테이너·샤시 띠)마다 이 구간 최대 이동(px): 기준값 조정용
                if key in st.last["parts"]:
                    s["max"][key] = max(s["max"].get(key, 0.0), abs(st.last["parts"][key]))
            s["by"][st.last["by"]] += 1
        s["stages"][st.stage] += 1
        if t - s["t0"] >= float(self.group.logic["stats_sec"]):
            span = t - s["t0"]
            logger.info(f"[EARLY_DEPART] stats cam={camera_key} session={self.group.gate.session} rate={s['n'] / span:.1f}Hz "
                        f"own_infer={s['infer']} max_shift_px={ {k: round(v) for k, v in s['max'].items()} } by={dict(s['by'])} "
                        f"stages={dict(s['stages'])} "
                        f"repositions={st.repositions}")
            self._stats = None

    def process(self, tracks, track_map, frame, fid, **kwargs):
        if frame is None:
            return []
        camera_key = kwargs.get("camera_key")
        if self.group is None:
            self.group = EarlyDepartGroup.for_camera(camera_key, self.config)
        t = kwargs.get("camera_time")
        t = float(t) if t is not None else time.monotonic()
        # 감시 구간 시간(잠금 확인·갠트리)도 카메라 시각으로 잽니다(콘 카메라 수신 시각 = PC monotonic, 묶음 카메라끼리 같은 기준).
        plc = plc_cps_now()["plc"]
        on, session = self.group.gate_update(plc, t)
        # PLC 값이 들어오는 동안은 감시 전에도 작업 샤시를 따라감(값이 없으면 감시가 열리지 않으니 관측도 안 함)
        observer = get_cone_observer() if on or plc is not None else None
        has_chassis = bool(getattr(observer, "has_chassis", False))
        if not on and not has_chassis:
            self.overlay = {"state": "OFF", "why": self.group.gate.code, "session": session}
            self._stats = None
            return []
        image = kwargs.get("source_frame")
        image = frame if image is None else image
        ih, iw = image.shape[:2]
        fh, fw = frame.shape[:2]
        sx, sy = fw / float(iw), fh / float(ih)
        cone_obs = kwargs.get("cone_obs")
        own_infer = 0
        if cone_obs is not None and cone_obs.get("fid") == fid and cone_obs.get("image") is not None:
            # 콘 NG가 이번 프레임에 본 원본과 검출을 그대로 씁니다(수신기가 그 사이 다음 원본을 내도 같은 그림으로 판정).
            image = cone_obs["image"]
            ih, iw = image.shape[:2]
            sx, sy = fw / float(iw), fh / float(ih)
            containers, others = cone_obs["containers"], cone_obs["others"]
            roi = self.roi_poly
            if roi.size:
                others = [o for o in others
                          if cv2.pointPolygonTest(roi, ((o["xyxy"][0] + o["xyxy"][2]) / 2 * sx, o["xyxy"][3] * sy), False) >= 0]
        else:
            hz = float(self.group.logic["observe_hz" if on else "chassis_track_hz"])
            if hz > 0 and self._last_obs_t is not None and 0 <= t - self._last_obs_t < 1.0 / hz:
                return []
            if observer is None:
                return []
            roi = self.roi_poly
            keep = ((lambda b: cv2.pointPolygonTest(roi, ((b[0] + b[2]) / 2 * sx, b[3] * sy), False) >= 0)
                    if roi.size else None)
            containers, _, others = observer.observe(image, keep_container=keep, with_cones=False)
            if keep is not None:
                others = [o for o in others if keep(o["xyxy"])]   # 차선 ROI 밖 헤더·스프레더도 뺌
            own_infer = 1
        self._last_obs_t = t
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        track = self.group.track(camera_key, t, (iw, ih), others, gray) if has_chassis else None
        if not on:
            self.overlay = {"state": "OFF", "why": self.group.gate.code, "session": session}
            self._stats = None
            return []
        event, st = self.group.update(camera_key, session, t, (iw, ih), containers, others, gray, track=track)
        self._log_stats(camera_key, t, st, own_infer)
        a = st.anchor or {}
        self.overlay = {"state": st.stage, "why": self.group.gate.code, "session": session, "wh": (iw, ih),
                        "anchor_cont": st.cont_ref if st.cont_ref is not None else a.get("cont"),
                        "band": a["band"][1] if a.get("band") else None,
                        "last": st.last, "move_frac": self.group.logic["move_frac"]}
        if event is None:
            return []
        box = event["box"]
        bbox = [box[0] * sx, box[1] * sy, box[2] * sx, box[3] * sy]
        tid = self.TID_BASE + int(session)
        observer = get_cone_observer()
        privacy = (ConeNgDetector._event_people(observer, image, sx, sy) if observer is not None else []) \
            or kwargs.get("privacy_tracks", [])
        return [{
            "tid": tid, "bbox": bbox, "frame": frame.copy(), "fid": fid,
            "privacy_tracks": privacy, "privacy_fid": fid,
            "objects": [{"label": "early_depart", "box": [int(v) for v in bbox], "score": 1.0, "tid": tid}],
            "decision_trace": {"detector": "EarlyDepartDetector", "group": self.group.name,
                               "reason": "truck_departed_while_locked", **{k: v for k, v in event.items() if k != "box"},
                               "box_source": [round(float(v), 1) for v in box]},
        }]


def early_depart_draw(fr, overlay, w_frame, h_frame, px, th, fs, hud_text, for_record):
    """화면 표시: 감시 중이면 기준 컨테이너(초록)·샤시 띠(노랑)와 지금 이동, 아래쪽 글자로 상태."""
    if overlay is None:
        return
    if overlay["state"] != "OFF" and overlay.get("wh"):
        ow, oh = overlay["wh"]
        sx, sy = w_frame / float(ow), h_frame / float(oh)

        def rect(b, color):
            cv2.rectangle(fr, (int(b[0] * sx), int(b[1] * sy)), (int(b[2] * sx), int(b[3] * sy)), color, th(1))
        if overlay["anchor_cont"] is not None:
            rect(overlay["anchor_cont"], (0, 200, 0))
        if overlay["band"] is not None:
            rect(overlay["band"], (0, 255, 255))
    last = overlay.get("last")
    move = f" {last['by']} {last['shift'] / float(overlay['wh'][0]) * 100:+.1f}%" if last and overlay.get("wh") else ""
    color = {"DEPART": (0, 0, 255), "MOVING": (255, 0, 255), "WATCH": (0, 165, 255), "WAIT": (0, 165, 255)}.get(
        overlay["state"], (160, 160, 160))
    text = f"EARLY_DEPART #{overlay['session']} {overlay['state']}{move}"
    if overlay["state"] == "OFF" and not for_record:
        text += f" ({overlay['why']})"
    hud_text(text, (px(10), h_frame - px(36)), color, 0.55)


# ============================================================================
# § [13/20] yt — YT 헤드압착·사람 진입(yt_head_crush, yt_zone_person)  (나중 파일: port_cctv/events/yt.py)
# § 담은 것: 양하 감시(YTDischargeMonitor), 영상 크레인 상태·격자 구역, YTHeadCrushDetector, YTZonePersonDetector, 화면 그리기
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader, events_base, cone_ng, early_depart)만
# ============================================================================
# [YT 헤드압착 모듈 시작] 항만 AI 이벤트 02 - YT 헤드압착 위험 감지
# ----------------------------------------------------------------------------
# 판단 순서 (협의안 v2 슬라이드 4·5):
#   YT·샤시 인식 → YT(헤드나 빈·반 샤시) 정지 5초 → 양하 감시 시작 →
#   스프레더 결착 컨테이너 인식·규격(20ft/40ft) → 적재영역(빨강) 설정 →
#   하락 예측 지점이 적재영역을 벗어난 상태가 5초 이상 → yt_head_crush (4번, 관제 11)
#   감시 중 빈 샤시로 만든 위험구역(노랑)에 작업자 → yt_zone_person (5번, 관제 10)
# ROI: 4번은 작업 차선(초록, 카메라 roi_poly_norm, 선택 = 그 안의 YT만 감시).
#      5번 위험구역(노랑)은 그리지 않습니다. 감시가 시작되면 빈 샤시 박스로 자동으로 만듭니다(yt_danger_zone).
# 통합본 연결:
#   - 모델·추적: topdown 엔진과 추적기(Camera.trk_topdown)를 같이 씁니다(NPU 메모리 추가 없음).
#     4번은 YT·컨테이너·스프레더, 5번은 작업자(PERSON)를 같은 topdown 검출에서 봅니다. 사진 얼굴·번호판 블러도
#     topdown PERSON·VEHICLE·YT 상자로 합니다.
#   - 감시 상태: 카메라마다 YTDischargeMonitor 하나(Camera.yt_monitor)를 프레임마다 한 번 갱신하고,
#     두 이벤트는 그 결과(yt_snapshot)를 받아 판단만 합니다.
#   - 감시 시작(정차)은 영상으로만 합니다. PLC 값을 쓸 수 있으면(plc_cps.use_for_events) 컨테이너가
#     매달린 YT를 트롤리 위치로 골라(plc_lanes) 그 YT만 이탈 시간·위험구역 사람을 셉니다. CPS가 안내한 차선과 달라도
#     셉니다(다른 차선에 내리는 것은 괜찮고, 그 자리 YT와 겹치는 것이 위험).
# 클래스 이름은 topdown 표(TOPDOWN_CLASS_NAMES)입니다.
YT_DEFAULT_CONFIG = {
    # 양하 감시 시작: YT 헤드나 빈·반 샤시가 이 시간 동안 서 있으면 감시합니다(빈 샤시가 없어도 됨, 11/28).
    # 12/03 5초 → 3초(2호기 226 시험 설정, 사용자 결정). 아래 arm_reseen_sec와 함께 씁니다.
    "arm_stop_sec": 3.0,
    # 감시를 켜려면 정차를 시작하고 이 시간(초) 뒤에 헤드나 빈·반 샤시를 다시 봐야 합니다(12/03).
    # YT가 굴러 들어오는 동안 한 대가 유닛 여러 개로 갈리고, 지나간 자리 유닛이 정차 첫 순간에 본 헤드를 기억한 채 감시를
    # 켜면 헤드압착 오탐이 납니다. 감시 시작 3초만 쓰면 226 재생(이벤트 구간 230개)에서 헤드압착이 0 → 14건(모두 오탐)이었고,
    # 이 값 2초를 함께 쓰면 0건(사람 진입 343 → 344건)이었습니다. 5초 시절에는 release_sec 3초 때문에 저절로 이렇게 동작했습니다.
    "arm_reseen_sec": 2.0,
    # 헤드를 못 보는 YT(샤시만 봄, 또는 헤드가 화면 밖에 선 YT)는 서고 나면 내려오는 짐·스프레더에 샤시가 가려 다시 못 봐 감시를 못 켰다(12/09 4호기 246:
    # 헤드가 화면 밖, 09:29~11:05 감시 7번 켬·131번 못 켬). 켜면 정차 arm_reseen_sec 뒤 그 자리(container_search_zone)에
    # 컨테이너·스프레더·차량이 보여도 샤시를 다시 본 것으로 칩니다(헤드를 다시 본 YT는 원래대로 켜짐). 카메라·단말 설정으로 켭니다.
    "arm_on_cover": False,
    # 정차한 컨테이너로 위험구역 켜기(12/09 4-2 사용자 "그냥 정차한 컨테이너 있으면 위험구역 활성화"): 컨테이너 상자가
    # arm_stop_sec 동안 서 있으면(정차 arm_reseen_sec 뒤에도 보임) 그 상자를 샤시로 보는 YT로 감시를 켜고 HDS 구역만 씁니다
    # (헤드 쪽을 몰라 헤드압착은 안 셈). 감시 중에는 그 상자와 겹침 0.5 이상인 컨테이너만 그 YT로 봐서, 옆으로 지나가는 차·짐이
    # 감시를 옮기거나 끝내지 못하게 합니다. 이 값을 켜면 다른 감시 중 YT도 같습니다(빈 샤시 겹침 0.5·헤드 겹침 0.3 미만은 무시,
    # 샤시만 보던 YT에 새 헤드를 붙이지 않음).
    "container_units": False,
    # 스프레더가 멈추면 위험구역 켜기(12/09 4-2 사용자: 컨테이너가 다 내려온 뒤에야 켜짐 → 1안). 트롤리가 서서 짐을 내리면 스프레더는
    # 화면 가운데(주점) 쪽으로 줄며 다가가 픽셀 위치로는 멈춤을 못 봅니다. 그래서 (가운데 - 화면 가운데) ÷ 상자 길이(높이에 따라
    # 안 변함)가 spreader_stop_ratio 안에 있으면 선 것으로 보고, 움직였다가 선 스프레더만 arm_stop_sec 뒤 감시를 켭니다(늘 같은
    # 자리에 잡히는 고정물 막기). 구역은 스프레더 상자를 땅 높이로 줄인 자리(서 있는 컨테이너·샤시에서 배운 40ft 길이로 축소,
    # 20ft는 상자 길이/폭이 3.5 미만)이고 HDS만 씁니다. spreader_max_sec 넘게 켜져 있으면 끕니다(세워 둔 스프레더).
    "spreader_units": False,
    "spreader_stop_ratio": 0.1,
    # 감시를 켠 뒤에는 이만큼 움직여야 끕니다(짐을 내리는 동안 흔들림·상자 떨림으로 0.2~5초마다 꺼지던 것 막기, 12/09 4-2 YT44).
    "spreader_depart_ratio": 0.35,
    "spreader_max_sec": 180.0,
    # 샤시 길이 대비 이 비율보다 많이 움직이면 정지 시간을 처음부터 다시 잽니다.
    "stop_move_ratio": 0.05,
    # 감시 중에는 컨테이너가 헤드를 일부 가려 박스가 흔들리므로, 이 비율 넘게 움직여야 출발로 봅니다.
    "depart_move_ratio": 0.25,
    "head_classes": ["YT_HEADER"],
    "empty_chassis_classes": ["YT_CHASSIS_EMPTY", "YT_CHASSIS_HALF"],
    # 반 샤시(20ft 하나가 실림)는 상자가 비어 있는 절반(20ft 길이)만 감쌉니다. 그래서 샤시 전체 길이(40ft)를
    # 상자 길이의 2배로 보고 바닥면 길이·여유·움직임 기준을 정하고, 헤드와 묶을 때 실린 20ft만큼 떨어져 있어도 묶습니다.
    "half_chassis_classes": ["YT_CHASSIS_HALF"],
    "container_classes": {"CONTAINER_40FT": "40ft", "CONTAINER_20FT": "20ft", "TANK_20FT": "20ft"},
    # 스프레더와 겹친 컨테이너만 하역 중으로 봅니다.
    "spreader_classes": ["SPREADER"],
    # 짐(일반화물) 실은 YT는 VEHICLE 하나로 잡힐 때가 많아, 감시 중 그 자리에 보이면 YT가 있는 것으로 봅니다(keep_alive).
    "vehicle_classes": ["VEHICLE"],
    # 사람 진입(5번)이 보는 topdown 클래스
    "person_classes": ["PERSON"],
    # 적재영역(빨강) = 샤시 박스를 차선 방향으로 샤시 길이 × 이 비율만큼 넓힌 영역입니다.
    # 정상 하역도 컨테이너가 샤시보다 2~4% 넘쳐서 0.05면 오알람이 나고, 0.15는 헤드 위험 영상만 알람합니다.
    "load_margin_ratio": 0.15,
    # 차선 폭 방향으로 컨테이너 중심이 샤시 중심에서 샤시 폭 × 이 비율 넘게 어긋나면 이탈입니다.
    "cross_offset_ratio": 0.5,
    # 하락 예측 지점이 적재영역을 벗어난 상태가 이 시간 이상 이어지면 알람합니다(협의안 5초).
    "deviation_hold_sec": 3.0,  # 12/08 팀장 지시 5초 → 3초(영상 방식, spreader_proxy hold_sec가 없을 때도 이 값)
    # 컨테이너 추적 방식에서 헤드압착으로 알람할 이탈 방향(12/07): head(헤드 쪽 끝 넘침), end(헤드를 못 봐 어느 끝인지 모름),
    # tail(헤드 반대쪽 끝), cross(옆으로 비켜 내림). 기본은 지금처럼 넷 다. 낙하 위치·스프레더 방식은 헤드가 F에 들 때만 세므로
    # 그와 맞추려면 카메라 설정에 ["head", "end"]를 적습니다(3호기 236: 뒤쪽 끝 넘침 76~84px로 헤드압착 오탐).
    "crush_directions": ["head", "end", "tail", "cross"],
    # 검출이 이 시간 이하로 끊기면 상태를 유지합니다.
    "lost_grace_sec": 1.0,
    # YT가 이 시간 동안 보이지 않으면 감시를 끝냅니다. 감시 전에는 헤드나 샤시, 감시 중에는 그 자리의 헤드·빈 샤시·컨테이너·스프레더·
    # 차량 중 하나라도 보이면 YT가 있는 것으로 봅니다(하역 중 헤드·샤시가 짐에 가려지는 건 괜찮음, _YTUnit.keep_alive).
    "release_sec": 3.0,
    # 선적 건너뛰기(12/08 체크리스트 2번, 사용자: 컨테이너가 샤시에 있고 빈 스프레더가 잡힌 이벤트):
    #  loaded_pass_sec: 운반 창이 아닌 창(PLC 적하 창·스프레더 방식)에서 그 YT 위에 이 초 안에 컨테이너가 잡혔고(가운데가 YT 구역 안,
    #   스프레더와 안 겹침) 스프레더가 내려앉을 자리 F의 가운데가 그 컨테이너 상자 안이면 짐을 집는 것으로 보고 헤드압착을 안 셈. F 가운데가
    #   헤드 쪽이면(스프레더가 비켜 헤드로 내려옴) 그대로 판정(12/08 사용자: 선적에서 스프레더가 YT로 올 때 헤드압착이 필요). 0이면 끔.
    #   2-2 226 12/08 적하 창 알람 9건 중 7건이 짐 위로 내려오는 모양(05:16:19 F는 컨테이너 두 개 위, 헤드 겹침 0.21).
    #  hds_on_loading: PLC 적하 창(빈 스프레더가 YT 짐을 집으러 내려옴)에도 HDS 구역을 켤지. 기본 끔(12/08 사용자: 선적은 짐을 집어
    #   올려 떠날 때 일정 높이까지 HDS = 잠김 + hds_lock_h). 226 12/07~08 HDS 193건 중 122건이 선적 접근.
    #  pickup_lock_h: PLC로 차선(plc_lanes 트롤리 범위 ± pickup_lane_margin_mm) 안 이 높이 이상(샤시 높이)에서 잠그면 YT에서 짐을 집어
    #   올리는 선적으로 보고, 트롤리가 잠근 자리에서 pickup_move_mm 넘게 움직이거나 짐이 가장 높이 올라간 곳에서 pickup_descend_mm 넘게
    #   다시 내려올 때까지 운반 창을 안 엶(짐이 헤드에서 멀어지는 중). 0이면 끔. 12/08 03:20·04:41 운반 창 알람 2건은 H 2837·2873 차선
    #   잠김 뒤 그 자리에서 들어 올리는 중. 12/01 15:17 실제 압착 시험은 차선 A(T 3184)에서 집어 T 6269까지 갔다 돌아와 내린 것이라
    #   트롤리가 움직인 뒤로는 보통 운반으로 봐 그대로 잡음.
    "loaded_pass_sec": 10.0,
    "hds_on_loading": False,
    "pickup_lock_h": 2650,
    "pickup_lane_margin_mm": 150,
    "pickup_move_mm": 300,
    "pickup_descend_mm": 100,
    # 낙하 위치·스프레더 방식에서 헤드가 지금 안 보일 때 마지막으로 본 헤드 상자를 쓰는 조건(12/08, _YTUnit.check_drop):
    # 본 지 head_memory_sec 안이고 그 상자가 F에 head_memory_min_ioa 넘게 들 때(가장자리에 걸친 정도로는 안 셈).
    # 헤드가 보이면 지금 상자만 씁니다. 전에는 기억한 헤드·이번 정차의 가장 큰 헤드를 min_ioa(0.2)로 써서 F 가장자리에 걸린
    # 오탐이 났습니다(2-2 226 12/08 05:16 기억한 헤드 겹침 0.21~0.25). 12/01 15:17 실제 압착은 기억한 헤드(본 지 3~5초) 겹침 0.65.
    # 스프레더·컨테이너가 헤드를 덮었는지로 가르는 방식은 버림: 226은 매달린 짐을 못 잡고 높이 뜬 스프레더는 화면에서
    # 바닥 자리와 다른 곳에 보여, 15:17 실제 압착에서 덮은 비율이 0이었음.
    "head_memory_sec": 10.0,
    "head_memory_min_ioa": 0.5,
    # 영상 크레인 상태(VisionCraneState, 12/09 사용자 설계): PLC를 못 쓰고 이 값이 true이며 vision_map(녹화로 배운 카메라별
    # 차선·착지 지도)이 있으면, 스프레더 상태로 HDS 위험구역·헤드압착을 판정합니다. 스프레더를 vision_lost_sec 넘게 못 보면
    # 상태 UNKNOWN(구역·헤드압착 없음). vision_min_ioa: 헤드가 예상 착지 자리에 이만큼 들어가면 헤드압착 시간을 셈(12/09 재생:
    # 216은 정상 하역에서도 차선 아래 헤드가 착지 상자 끝과 원근으로 약 0.4 겹쳐 0.3이면 오알람). vision_min_shift: 착지 자리가
    # 그 차선에 선 샤시·컨테이너보다 헤드 쪽으로 착지 길이 × 이 비율 넘게 나가야 셈. vision_head_score: 이 점수 미만 헤드는 안 씀.
    "yt_vision_state": False,
    "vision_map": None,
    "vision_lost_sec": 1.5,
    # 12/10 22시 사용자 "0.5로 바꾸고": 12/09 현장 시험 헤드압착 3장면(216 14:27·226 14:13·14:23)을 13클래스 검출로 다시 돌리면 0.6은
    # 226 14:23 하나만, 0.5는 셋 다 잡음(12/09 4.5시간 재생에서 0.5로 늘어난 다른 알람 0).
    # 12/11 사용자 "둘 다 푼 걸로" → 0.4(짐이 높을 때는 예상 착지 자리가 헤드와 0.3~0.48만 겹쳐 셈이 늦음, vision_hit_carry_high와 함께:
    # 12/09 시험 216 14:27 4.0초·226 14:13 1.2초·14:23 1.8초 빨라짐, 탑 4대 이벤트 클립 100개 새 알람 0)
    "vision_min_ioa": 0.4,
    # 짐 든 스프레더가 차선 위 s 1.3보다 높게 떠 있어도(CARRY_HIGH) 헤드압착 시간을 셈(12/11 사용자). 거짓이면 예전처럼 1.3 아래부터
    "vision_hit_carry_high": True,
    # 고정물(vision_map.fixed)을 거의 품은 스프레더 상자에서 고정물 쪽을 잘라 낸 뒤 남은 폭이 이보다 좁으면 스프레더로 안 봄(px, 1280 화면).
    # 12/10 236: 크레인 구조물만 잡힌 상자를 자르면 55~63px 띠가 남아 "높이 뜬 스프레더"로 보고 위험구역을 켰음. 구조물에 걸친 진짜 스프레더는 122px 남음
    "vision_fixed_min_width": 80,
    # 위 띠를 버리는 것은 원래 상자가 고정물 높이의 이 비율 넘게 길 때만(화면 높이를 채운 구조물 모양). 짧은 상자는 구조물에 걸친 진짜 스프레더
    "vision_fixed_full_ratio": 0.85,
    "vision_head_score": 0.5,
    "vision_min_shift": 0.1,
    # 짐 아래 헤드(head_under_load)는 헤드가 같은 자리(IoU 0.5)에 이 초 넘게 있었을 때만 셈(12/12 사용자 "둘 다 고침"): 떠 있는 짐 아래로
    # 지나가는 YT 헤드가 0.3초 만에 울렸음(3-2 14:22~14:29, 1-2 09:30·09:57). 시험 장면은 헤드가 20초 넘게 서 있어 안 늦어짐(12/12 검토 E4a). 0이면 끔
    "vision_head_stand_sec": 0.5,
    # 넓힌 가로 허용(cross_ratio > 1)으로만 차선에 붙은 스프레더 아래 헤드가 최근 1초 차선 방향으로 이 px/s 넘게 움직이면 head_under_load로
    # 안 셈(12/22 사용자 안 A: 236 12/20 19:44:57 YT가 들어와 서는 중 9.2px/s, 현장 시험·합성 알람은 0.8px/s 이하). 0이면 끔
    "vision_head_move_px_s": 5.0,
    # 빈 스프레더(surely_empty: 3초 안에 빈 것을 봤고, 5초 넘게 이어서 보였고, 10초 동안 든 것을 못 봄)면 영상 방식 헤드압착을 아예 안 셈: 상태 셈(head_under_load·
    # head_unseen_chassis)과 YT 통과(yt_passing_under_load) 모두(12/22 사용자, 216 12/19 23:42~23:45 묶음 오탐. 적하 때 빈 스프레더가 헤드 위로
    # 내려오는 것을 못 잡는 것을 알고 고름). false면 예전대로 셈. PLC 방식(226)은 이 값과 관계없음
    "vision_empty_no_crush": True,
    # 높이 매달려만 있으면 헤드압착을 안 셈(12/22 사용자 FH 안): s가 vision_high_s 넘으면 최근 30초 가장 높던 s보다 vision_high_fall 넘게
    # 낮아졌을 때(실제로 내려옴)만 셈. 낮게 매달린 것(s ≤ vision_high_s)은 그대로 셈: 12/11 236 시험1은 헤드 위 s 1.20에서 착지 없이
    # 1.10까지 매달렸다 올라감(12/12 '떠 있으면 안 셈은 안 됨'). 문턱 1.25(12/22 사용자): 시험1 처음 s 1.203이 1.20과 0.002 차이라 여유를 둠.
    # 216 12/19 23:44:47 오탐(CARRY_HIGH)이 1.20보다 하나 더 남는 것은 받아들임. 현장 시험 첫 알람은 236 1649만 +7초, 나머지 그대로.
    # 이미 세는 중이면 끊길 때까지 다시 안 봄. 둘 중 하나가 0이나 null이면 끔
    "vision_high_s": 1.25,
    "vision_high_fall": 0.03,
    # 헤드압착 셈 이어 세기(초, 12/11 사용자): 셈 조건이 이 시간 이하로 끊겼다 다시 맞으면 처음부터 다시 세지 않고 이어 셈. 0이면 끔.
    "vision_hit_gap_sec": 0.0,
    # 화면 좌우 끝에 걸린 든 스프레더는 안쪽 끝이 최근 1.5초에 이 px 넘게 안으로 들어올 때만 헤드압착을 셈(12/24 사용자, 236에서 10으로 확인).
    # 0이면 예전처럼 늘 셈. 236 하루 영상으로만 확인해 기본은 끔, 카메라 지도로 차선 위 컨테이너가 끝에 안 닿는지 본 단말 설정에만 넣음
    "vision_edge_in_px": 0.0,
    # 헤드를 못 본 YT(12/10 사용자, 3호기 236은 12/09 착지 42번 모두 헤드 못 봄): vision_nohead_chassis를 켜면 그 차선에 선 온 샤시
    # (길이가 40ft 착지 상자 × vision_nohead_full_ratio 이상)의 헤드 쪽 끝(lane_dir: -1 화면 위·왼쪽, 1 아래·오른쪽)보다 F가
    # vision_min_shift × L0 넘게 나가면 셈. 반 길이 물체(20ft·반 샤시)를 기준으로 쓰면 정상 작업에서 약 210px 넘쳐 보여 뺌
    # (12/09 재생: 216 41사이클 중 14:27:35 위험 장면 하나만, 236 42사이클 0). 헤드 방향이 작업마다 바뀌는 카메라(226·246)는 끔.
    "vision_nohead_chassis": False,
    "vision_nohead_full_ratio": 0.8,
    # 차선 가로 고정(vision_map.lanes[i].f_cross가 있는 차선만, 12/13 사용자 "F가 차선 가로로 바뀌면 이상"): 높이 든 스프레더는 원근으로
    # 지도 descent.bx보다 더 가로로 밀려 보여(236 20ft 정상 착지로 다시 맞춘 bx 698 대 지도 168) s 1.15 넘으면 차선이 안 잡힘. 차선 잡기
    # 가로 허용을 bx가 미는 쪽으로만 (s − 1) × L0 × 이 값만큼 넓힘. F 가로 자리는 f_cross 그대로라 넓혀도 F는 차선 밖으로 안 감
    "vision_cross_tol_per_s": 2.5,
    # YT 통과(12/10 사용자, YTDischargeMonitor._pass_chassis): 헤드압착 창이 열려 F가 있을 때 그 아래를 지나가는 YT(헤드·빈·반 샤시)가
    # pass_chassis_hold_sec 넘게 보이면 헤드압착. 지나감 = 앞뒤 끝이 같은 쪽으로 1초에 F 길이 × pass_chassis_min_speed 넘게 움직임.
    # 착지 자리 아래 섰던 것(짐 받는 YT·짐 받고 떠나는 YT)은 뺍니다. hold 0이면 끔.
    "pass_chassis_hold_sec": 2.0,
    "pass_chassis_min_ioa": 0.3,
    "pass_chassis_min_speed": 0.05,
    # 영상 방식 YT 통과는 스프레더가 실제로 내려오는 중(최근 4초 중 가장 높던 s보다 이만큼 넘게 낮음)일 때만 셈(12/12 사용자 "둘 다 고침":
    # 3-2 14:22~14:24 스프레더가 s 1.22 안팎에 떠 있는 동안 지나가는 YT마다 울림, 떠 있을 때 s는 ±0.03 흔들림). 0이면 예전처럼(HIGH만 뺌)
    "pass_chassis_desc_drop": 0.08,
    # ... 그리고 그동안 스프레더의 차선 쪽 끝(화면 끝에 안 잘리는 쪽)이 원근만큼 차선 쪽으로 같이 움직였을 때만(지도 값으로 셈한 이동량의 이 비율,
    # s 감소는 0.4까지만 침). 12/16 1-2 216 17:13: 배 위에 멈춘 스프레더가 화면 끝에 잘려 길이가 흔들리며 s만 2.06 → 1.11로 떨어지고 끝은
    # 제자리였는데, 들어오는 빈 YT에 울림. 잘린 상자·20ft↔40ft 바뀜은 정상 작업에도 흔해(12/17 사용자) 그것으로는 안 가름. 0이면 끔
    "pass_chassis_desc_move": 0.25,
    # 영상 방식 YT 통과는 스프레더가 차선 위에 있을 때만 셈(12/21 사용자: 컨테이너가 차선 옆에서 가로로 오는 중에 헤드가 F 아래를 지난 것은
    # 정상 진입, 246 12/20 02:16:34·226 12/21 08:07:37). 차선 위 = 지도로 원근을 뺀 가로 어긋남이 차선 잡기 기본 허용(tol)의 이 배수 안.
    # 화면 상자끼리 겹침으로 보면 높이 뜬 컨테이너는 원근으로 옆에 보여 하강 처음 약 4초(226·246)를 못 셈. 0이면 끔
    "pass_chassis_cross_tol": 2.0,
    # 영상 크레인 상태의 HDS 위험구역 폭(사람 진입 설정): 작업 차선(YT가 선 차선) 전체 + 좌우로 이 차선 수만큼(12/09 사용자: 작업 차선과
    # 좌우 차선 절반씩). 차선 폭은 vision_map 차선의 lane_px(녹화에서 옆 차선 YT 간격으로 잼, 착지 높이 px). lane_px가 없으면
    # danger_zone_width_ratio(40ft 길이 비율)를 씁니다. 바닥 흰 점선은 차선이 아니라 약 2.5m 눈금입니다(12/05).
    "hds_side_lanes": 0.5,
    # 격자 구역(12/09 사용자 설계·판독, YTGridZones): 카메라별 바닥 흰 점선 10칸을 grid_col_split개씩 나눈 열 × 화면 20행.
    # vision_map과 같이 있어야 씀. vision_grid에는 실제 흰 점선 11줄만 적음(나눈 선은 코드가 칸 가운데에 그음).
    # {"ref_w", "ref_h", "rows", "flip", "offset_px", "bounds": [{"x", "slope"} × 11]}(x = x + slope × (y − ref_h/2), 왼쪽부터)
    "vision_grid": None,
    "grid_col_split": 2,         # 흰 점선 칸 하나를 몇 열로 나눌지(12/10 사용자 "20×20": 2 → 20열 반 칸, 1이면 예전 10열)
    # 옆 위험구역: 작업 칸 열 ± 이 열·행 ± 이 행. 12/10 18시 사용자 "위험구역이랑 착지 지역을 따로 가져가지 말자" → 0(HDS 구역 = 작업 칸,
    # 화면도 한 구역). 그 전에는 1열(반 칸)·2행
    "grid_side_cols": 0,
    # 영상 방식 HDS 작업 칸 열 = 실제 작업 차선(점선 한 칸 = 2열, _ground_lane: 높이로 밀리지 않는 쪽 착지 상자 끝이 든 차선) ± 이 열
    # (PLC 방식 _plc_work_cols도 같은 값). 12/22 현장 요청 "작업차선만(총 2칸폭)" → 0(작업 차선 2열만). 12/10 21:42~12/22는 1(좌우
    # 반 칸씩 더해 4열, 236 관제 사진 "작업 차선의 좌우로 1칸씩"). 그 전에는 착지 컨테이너 상자가 걸친 열이라 비스듬히 보는 카메라에서
    # 높은 쪽(236 오른쪽)으로 2열 밀렸음. None이면 그 예전 방식(착지 상자 열)으로 돌아가니 옆 칸을 빼려면 0으로 적음
    "grid_work_lane_pad_cols": 0,
    # YT 먼저 보기(12/13 사용자 화이트보드, 시험용): 차선의 YT가 실은 것으로 작업을 가름. 실은 컨테이너면 선적이라 헤드압착·HDS 끔,
    # 빈 샤시 + 컨테이너 집은 스프레더가 내려오면 양하작업(YT가 앞으로 나갈 때까지 헤드압착·HDS 켬). 거짓이면 지금 단계 규칙 그대로
    "grid_op_from_yt": False,
    # 하차 구역 헤드 기억(head_mem)을 같은 차선에 다른 자리 헤드가 보이면 지움(12/13 사용자: 옛 자리 기억으로 오탐). 거짓이면 그대로
    "grid_head_mem_refresh": False,
    # 차선별 차량진입(12/13 사용자, grid_op_from_yt와 같이 켬): YT가 차선 한쪽 화면 끝으로 전진해 들어오면 켜고(방향은 그 차량진입마다 정함)
    # 헤드와 뒷부분(샤시·YT 위 컨테이너)이 둘 다 반대쪽 출구 끝으로 나가거나 들어온 끝으로 후진해 나가야 끔. 양하작업은 차량진입 동안 YT가 entry_stop_sec 서 있고 빈 샤시에 컨테이너 든 스프레더가
    # 올 때만 켜고, 차량진입이 꺼지거나 착지 뒤 빈 스프레더가 올라가면 해제. 작업 구분이 선적이면 헤드압착 끄고 HDS는 컨테이너 들고 올라갈
    # 때만. 헤드가 출구로 나가고 샤시만 남으면 그 차선만 샤시 출구 쪽 끝을 헤드 자리로(head_unseen_chassis). 거짓이면 grid_op_from_yt 그대로
    "grid_entry_state": False,
    "entry_max_sec": 600.0,   # 차량진입 최대 유지
    "entry_lost_sec": 30.0,   # 출구로 나간 흔적 없이 차선에 아무것도 안 보인 지 이만큼이면 끔(앱 시작 뒤 이 안에 선 YT는 입구 없이 켬)
    # 양하작업을 켜려면 YT(헤드·샤시·컨테이너 가운데)가 이만큼 entry_stop_px(1280×720 기준) 안에서만 움직여야 함(지나가기만 하는 YT 거름,
    # 위치 맞추는 작은 앞뒤 허용). 0이면 안 봄. 12/13 감독 세션 "일단 1초", 재생 0·1·2초 견준 뒤 정함
    "entry_stop_sec": 1.0,
    "entry_stop_px": 30.0,
    # 내려놓음(12/13 사용자 "GrabSpreader → Spreader로 바뀐 뒤 작업 종료가 느림"): 작업 차선에서 들기 상자를 본 뒤 착지했고 그 뒤 빈 스프레더가
    # 이만큼 이어지면 그 작업을 끝냄: 양하작업 해제, 작업구역·하차 구역·헤드압착을 스프레더가 그 차선을 떠나거나 들기 상자가 다시 보일 때까지
    # 끔(차량진입은 그대로). 0이면 안 봄(빈 스프레더가 올라갈 때 AFTER_DISCHARGE로만 해제)
    "flow_end_empty_sec": 1.0,
    # 영상 방식(PLC 아님): 양하작업 중 착지 뒤 빈 스프레더가 flow_end_empty_sec 이어지면 차선을 못 골라도 양하작업 해제(12/15, 1호기 탑 216은
    # 빈 스프레더가 올라가며 화면 끝에 걸려 차선을 못 골라 CARRY_HIGH로 가 위 두 해제를 못 타고 구역이 남음). 거짓이면 예전대로
    "vision_release_on_empty": True,
    # 양하작업 시작·다시 시작: 짐이 높이 s가 이 값 이상이거나 차선 밖일 때부터 들려 있어야 함(집으러 빈 채 내려와 닿기 직전에 들기로
    # 바뀐 것을 안 셈, 12/09 3호기 탑 13:09·13:32). 나타날 때부터 들고 있으면 낮아도 셈. 반 샤시에 더 내림·해제 뒤 다시 시작에만 봄
    # (빈 샤시를 본 첫 시작은 예전대로: 든 짐을 모델이 빈 스프레더로 내도 켜져야 함). 0이면 안 봄
    "flow_start_high_s": 0.0,
    # 스프레더 종류(든/빈): 빈 것은 최근 이 초 동안 더 많이 잡힌 쪽으로 정함(12/21 사용자 선택 1초, 1·2·3초 재생 비교). 0이면 1초 안에
    # 마지막으로 본 쪽(예전). 든 것은 한 번만 봐도 바로 인정(grab_vote_rise_now): 든 컨테이너를 v4a가 대부분 빈 것으로 잡아도 양하
    # 하강을 놓치지 않게(시험 3호기 12/11 16:49). 1초 안에 아무것도 못 봤으면 모름. 같으면 마지막으로 본 쪽. grab_vote_score: 점수 합으로 셈
    "grab_vote_sec": 1.0,
    "grab_vote_rise_now": True,
    "grab_vote_score": False,
    # (vision_release_on_empty) 착지 뒤 스프레더가 안 보이는(UNKNOWN, vision_lost_sec 지난 뒤) 채 이만큼 이어져도 해제. 0이면 안 봄.
    # 기본 0(끔): 12/15 재생에서 한 번도 안 돌아 검증 안 됨. 카메라별로 켤 때 예: 3.0
    "vision_release_gone_sec": 0.0,
    # 영상 방식: 차량진입이 없는 차선 위 빈 스프레더(HIGH·EMPTY_HOVER·EMPTY_DOWN, 양하작업 없음)는 단계 규칙으로 구역을 켜지 않음(12/15 사용자 A안, 4호기 탑 15:33:08·16:58:34)
    "vision_empty_no_entry_off": True,
    # 운전자 하차 칸을 양옆에서 이만큼 열씩 덜어냄(12/10 사용자 "주황색 구역 폭을 2칸 줄여줘" → 1, 헤드 자체 열보다 좁아지지는 않음)
    "grid_driver_trim_cols": 1,
    # 운전자 하차 칸 크기 [열, 행](12/10 20시 사용자 "운전자 위험구역은 5*5로"): 헤드 가운데가 있는 칸을 가운데로 한 고정 크기 칸.
    # 격자 끝에 걸리면 격자 안으로 밀어 크기를 지킴. 비우면(None·[]) 예전처럼 헤드를 driver_zone_ratio·len_ratio로 키운 칸(위 trim 적용)
    "grid_driver_cells": [5, 5],
    # 헤드가 화면 밖에 있는 정차 YT(헤드 못 봄, 샤시 끝이 화면 위·아래 끝에서 헤드 길이 안): 그 화면 끝에 [열, 행] 칸(12/10 사용자 "폭 5 길이 3").
    # 다른 하차 칸처럼 HDS 위험구역이 켜진 동안, 샤시가 작업 칸에 걸린 YT만(12/10 21시 사용자). 비우면 끔
    "grid_driver_edge_cells": [5, 3],
    # 영상 방식에서 지금 보이는 헤드가 없을 때 하차 칸 기준(12/10 사용자): 샤시가 작업 칸에 걸린 감시 중 YT가 마지막으로 검출한 헤드를
    # 3분 기억 헤드(head_seen)보다 먼저 씀. 그 헤드를 실제로 본 지 이 초 안일 때만(유닛은 그 자리에 스프레더·짐만 보여도 남아, YT가
    # 떠난 빈 자리에 구역이 남지 않게). 0이면 끔(예전처럼 3분 기억 헤드)
    "driver_unit_head_sec": 60.0,
    # PLC 방식(2-2 226) 하차 칸 헤드도 그 헤드를 실제로 본 지 이 초 안인 유닛만(12/12 사용자 "승인"): 들어올 때 화면 위에서 잠깐 잡힌 헤드를
    # 유닛이 32~308초 기억해 위쪽에 하차 구역이 생겨 오탐 6건(10:19~15:33). 10초면 그 6건이 빠지고 실제 헤드 옆 2건은 남음,
    # 대신 위험구역 켬 동안 14%는 하차 구역이 꺼짐(후보 유닛 모두 헤드를 본 지 10초 넘음). 0이면 끔(예전처럼 기억한 헤드 모두)
    "plc_driver_head_sec": 10.0,
    # 정상 진입한 YT의 헤드가 출구 쪽 화면 끝으로 나가 샤시·컨테이너만 보일 때(12/16 사용자): 위 초 제한이 지나도 차량진입이 꺼질 때까지
    # 나간 헤드 자리에 하차 칸(grid_driver_cells)을 둠. grid_entry_state를 켠 카메라만
    "grid_driver_keep_exit": True,
    # 위 하차 칸 크기 [열, 행](12/16 사용자 "차선 중심으로 4*2"): 작업 차선(작업 칸 열) 가운데, 헤드가 나간 화면 끝에 붙임. 적으면 헤드가
    # 나간 순간부터 이 크기(기억한 헤드 자리 5×5 대신). 5×5보다 좁아 샤시 앞쪽 옆 작업자는 덜 잡음(216 12/14~16 클립으로 재고 정함).
    # 비우면 grid_driver_cells 크기로, 기억한 헤드 칸이 없어진 뒤에만
    "grid_driver_exit_cells": [4, 2],
    # 운전자 하차 칸의 열을 작업 칸 열(작업 차선 2열)에 맞춤(12/22 현장 요청 "운전자 위험구역도 작업 차선으로"): 위 세 크기
    # (grid_driver_cells·edge_cells·exit_cells)의 열 수 대신 작업 칸 열을 쓰고 행은 그대로. 칸을 만든 상자(헤드, 화면 끝 칸은 샤시)가 선 점선 칸이
    # 작업 칸 열 밖이면 다른 차선 것이라 안 만듦(옮겨 그리지 않음. lanes 격자는 같은 차선의 다른 점선 칸도 같은 차선. 화면 밖으로 나간 헤드 자리 칸은 예외: 작업 칸 열 ±1로 받음). False면 예전 크기 그대로
    "grid_driver_lane_cols": True,
    # 하차 칸과 HDS 작업 구역이 겹친 곳은 HDS로만 봄(12/16 사용자): 작업 구역에 다 들어온 사람은 HDS로 기록하고 화면도 겹친 곳은 노랑만.
    # 경계에 걸친 사람은 하차 칸 안이면 그대로 하차. 거짓이면 예전처럼 하차 먼저
    "grid_driver_hds_first": True,
    # 격자 구역(작업+옆 위험구역·운전자 하차·차 진행 차로)은 사람 상자 전체가 들어와야 안으로 봄(12/10 사용자 "사람 객체가
    # 다 들어왔을 때", 이어서 "전부 완전 진입"). False면 예전처럼 조금만 겹쳐도 안. 격자가 아닌 구역(PLC·스프레더 방식)은 늘 조금만 겹쳐도 안.
    "grid_person_full_inside": True,
    # (사용자 결정 전, 기본 끔. 12/22) True면 작업·하차 칸은 사람 상자 전체의 가운데 점 하나가 구역 안이면 안으로 봄. 작업·하차 칸에서는
    # 위 grid_person_full_inside보다 이 설정이 먼저이고, 차 진행 차로와 격자가 아닌 구역은 그대로. 2열 구역에서 컨테이너 모서리 옆에 선
    # 작업자 상자가 경계를 1~18px 넘어 빠지는 것 때문에 준비함. 줄이기만 하는 규칙은 아님: 구역 위·아래 끝선에 걸친 사람이 새로 걸림
    "grid_person_center": False,
    "grid_side_rows": 0,         # 옆 위험구역: 작업 칸 행 ± 이 행(위 grid_side_cols와 같이 12/10 0)
    "lane_dir": 0,               # 작업 차선 진행 방향 기본값(+1 화면 아래, -1 위, 0 모름). 작업 칸을 달린 YT 2대 넘게 같은 쪽이면 그 값
    "head_len_px": 75.0,         # 헤드 길이(ref 화면 px): 하차 구역 헤드 자리 판단
    "grid_drift_check_sec": 60.0,  # 카메라 밀림 확인 주기(흰 점선 열 맞추기). 0이면 안 함
    "grid_drift_min_px": 6.0,    # 이만큼 넘게 3번 이어 밀리면 격자·학습 지도를 같이 옮김
    "grid_drift_max_px": 40.0,   # 이보다 크면 옮기지 않고 경고만(다시 배워야 함)
    # 스프레더가 잠겨 있는 동안(PLC를 쓸 때만)에는 감시 중인 YT가 안 보여도 감시를 끝내지 않고 마지막으로 본 헤드·샤시 자리로
    # 판정합니다(12/01). 226은 잠근 짐이 YT 옆에 매달리면 헤드·샤시 점수가 0.05 밑으로 떨어져 80초 동안 안 잡혔고, 그동안 헤드가
    # 낙하 자리에 55% 들어가 있었는데 감시가 3초 만에 끝나 알람이 없었습니다(12/01 15:17). 풀리면 release_sec 규칙으로 돌아갑니다.
    # shortcut: 가려진 사이 YT가 떠나면 풀릴 때까지 빈 자리를 헤드로 봄, 그런 오알람이 나오면 측면 카메라·재학습으로 YT 있음을 확인
    "keep_while_locked": True,
    # 하역 중 컨테이너를 찾는 범위 = YT 박스를 샤시 폭 × 이 비율만큼 사방으로 넓힌 영역입니다.
    # 사람 진입(5번)의 위험구역(노랑)과는 관계없습니다(그 가로는 danger_zone_width_ratio).
    "danger_margin_ratio": 0.5,
    # 위험구역(노랑) 안에 사람이 이 시간 이상 있으면 알람합니다(사람마다 따로, 구역을 나가면 다시 0초). 0이면 바로 알람합니다.
    # 사람 진입(yt_zone_person) 설정에 적습니다.
    "person_hold_sec": 1.0,  # 12/08 팀장 지시 3초 → 1초(작업 차선·양하 위험구역·운전자 하차 구역 같은 값)
    # 사람이 구역 안으로 안 잡힌 프레임(검출이 끊기거나 박스가 경계 밖으로 잠깐 흔들림)이 연속 이 수 이하면
    # 머문 시간을 이어 셉니다. 이보다 길면 구역을 나간 것으로 보고 다시 0초부터입니다. 사람 진입(yt_zone_person) 설정에 적습니다.
    "person_miss_frames": 3,
    # 이 시간(초) 넘게 10초 중앙값 상자가 static_person_px 안에 머문 "사람"은 물체로 보고 사람 진입에서 뺍니다(_StaticSpots). 0이면 안 뺌.
    # 226 topdown이 바닥에 쌓인 콘 더미를 PERSON 0.29~0.76으로 봐서 11/29 HDS 48건 중 7건이 오알람이었습니다. 그날 재생에서 서 있던
    # 작업자는 1.5px 안에 가장 오래 120초(재생 구간 끝까지라 더 길 수 있음), 콘 더미는 몇 시간 그대로였습니다. 처음에는 기본을 껐고,
    # 12/03부터 기본 180초(2호기 226 시험 설정). 0이면 안 뺍니다. px는 topdown 추론 화면 기준입니다. 사람 진입(yt_zone_person) 설정에 적습니다.
    "static_person_sec": 180,
    "static_person_px": 1.5,
    # 위험구역(노랑) 가로 = 빈 샤시 높이(차선 방향 길이) × 이 값, 샤시 가운데 기준입니다. 높이는 빈 샤시 그대로입니다.
    # 예: 1.5면 가로가 샤시 높이의 1.5배. 사람 진입(yt_zone_person) 설정에 적습니다. 12/03 기본 1.0 → 0.42(2호기 226 시험 설정).
    "danger_zone_width_ratio": 1.3,
    # 스프레더 방식(spreader_proxy) 카메라는 위험구역을 착지 지점(F) 기준으로(12/09 사용자: 20ft는 샤시 가운데가 아니라 착지 지점,
    # 2호기 PLC 방식과 같은 모양): 차선 방향은 F 길이 + 양 끝 F 길이 × hds_landing_margin_l(2호기 hds_margin_l 0.15), 가로 폭은 그대로.
    "hds_at_landing": True,
    "hds_landing_margin_l": 0.15,  # 12/08 사용자 "1호기처럼": 작업 차선 + 좌우 2차선(샤시 길이 × 1.3 / 2 = 가운데에서 ±2.5차선, 차선 약 112px)
    # 운전자 하차 구역(주황, 11/30 요청): 위 위험구역이 켜진 동안 감시 중인 YT 헤드 상자를 x축 양쪽으로 헤드 폭 × 이 값씩
    # 키운 구역을 하나 더 두고, 사람이 있으면 같은 사람 진입 이벤트(reason driver_alighting_zone)로 알람합니다
    # (머무름·제자리 빼기 기준도 같음). 0이면 끔. 현장 보정 전 처음 값이고, 사람 진입(yt_zone_person) 설정에 적습니다.
    "driver_zone_ratio": 1.0,
    "driver_zone_len_ratio": 1.5,   # 하차 구역을 헤드 앞뒤로 헤드 길이의 이만큼씩 더 넓힘(0 = 예전처럼 헤드 옆만)
    # 작업 차선 ROI(초록, 카메라 roi_poly_norm)가 있으면 그 안에 중심이 있는 YT만 감시합니다. 없으면 화면 전체입니다.
    "use_roi": True,
    # 헤드만 보이고 샤시가 안 보인 YT는 헤드 뒤(헤드가 움직여 온 쪽)에 가상 샤시를 두고 감시합니다(11/28).
    # 헤드+샤시 짝을 볼 때마다 차선 방향·샤시 길이(반 샤시는 상자 2배)·폭·헤드와의 간격을 그 짝으로 바꾸고, 아래는 짝을 보기
    # 전 처음 값입니다. axis "auto"는 헤드가 움직인 방향(그것도 모르면 헤드 상자의 짧은 변)을 차선 방향으로 보고,
    # length_px·width_px가 None이면 헤드 상자로 어림합니다(폭 = 헤드 폭, 길이 = 헤드 길이 × 4.5).
    # head_side는 헤드가 처음부터 서 있어 움직인 방향을 모를 때 헤드 쪽입니다: -1 = 작은 좌표(세로 차선이면 위), 1 = 큰 좌표.
    # 2호기 226(세로 화면, 아래에서 위로 달림)이 -1입니다. 다른 카메라는 yt_head_crush에 적습니다.
    "virtual_chassis": {"axis": "auto", "length_px": None, "width_px": None, "gap_px": 0, "head_side": -1},
    # PLC로 컨테이너가 매달린 YT 고르기(plc_cps.use_for_events가 켜져 있고 값이 최신일 때만, 아니면 영상만).
    # 차선마다 트롤리 위치 범위(mm, [시작, 끝))와 화면에서 그 차선이 차지하는 띠(차선을 가로지르는 방향 0~1, [시작, 끝)).
    # 스프레더가 잠겨 있으면 트롤리가 있는 차선의 띠 안에 샤시 가운데가 있는 YT만 "컨테이너가 위에 매달린 YT"로 봅니다
    # (트롤리가 어느 차선에도 없으면 그런 YT 없음). 헤드압착은 그 YT만 이탈 시간을 세고 규격은 스프레더 길이로,
    # 위험구역 사람 진입은 그 YT 구역만 켭니다. CPS 차선은 판정에 쓰지 않고 로그(보정 확인용)에만 남깁니다.
    # 더미 값입니다(4차선, 트롤리 4m 간격, 화면 4등분). 크레인·카메라마다 실제 트롤리 위치와 화면을 보고 보정해야 합니다.
    # shortcut: 차선을 화면의 곧은 띠로 봅니다. 원근 때문에 띠로 안 맞으면 차선마다 다각형으로 바꿉니다.
    "plc_lanes": [
        {"lane": 1, "trolley_mm": [0, 4000], "screen": [0.0, 0.25]},
        {"lane": 2, "trolley_mm": [4000, 8000], "screen": [0.25, 0.5]},
        {"lane": 3, "trolley_mm": [8000, 12000], "screen": [0.5, 0.75]},
        {"lane": 4, "trolley_mm": [12000, 16000], "screen": [0.75, 1.0]},
    ],
    # 스프레더 방식(12/01, 3호기 236, 기본 None = 끔): PLC 없이 영상만으로 판정할 때, 매달린 컨테이너가 안 잡히는 카메라용입니다
    # (236은 내려오는 19초 동안 SPREADER만 잡히고 CONTAINER는 착지한 뒤에야 잡힘). 스프레더 상자를 offset_px만큼 옮긴 것을
    # 짐이 내려앉을 바닥면 F로 보고, PLC 낙하 위치 방식과 같은 기준(check_drop: 헤드가 F에 min_ioa 넘게 듦 / 헤드를 못 봤으면
    # F가 샤시 끝 밖으로 나감)으로 deviation_hold_sec 동안 이어지면 헤드압착입니다. 사람 진입 위험구역도 F가 그 YT 자리에
    # 닿아 있는 동안만 켭니다(없으면 YT가 서 있는 내내 켜져 짐 없는 YT 옆 사람·착지 뒤 콘 작업자에 울림, 12/01 3건 중 2건).
    # 카메라 설정 yt_head_crush에 적습니다: {"offset_px": [dx, dy], "ref_w": 414, "ref_h": 736, "min_ioa": 0.3}
    #   offset_px: 스프레더 상자 → 착지한 컨테이너 자리(ref_w × ref_h 화면 기준 px). 스프레더가 높이 있어 카메라 쪽으로 밀려 보이는 만큼입니다.
    # shortcut: 오프셋이 고정값이라 착지 직전 높이에서만 맞음(더 높이 있으면 F가 옆으로 밀려 판정이 늦어짐), 높이를 알게 되면 높이별로
    # 높이 보정(12/02): spreader_proxy에 "height"를 적으면 고정 offset_px 대신 스프레더 상자 길이로 높이 배율을 구해 F를 잡습니다.
    #   {"len_px": {"20": 117, "40": 230}, "width_px": 64, "nadir": [347, 362], "max_scale": 1.25, "hold_sec": 1.0}
    #   len_px·width_px: 착지 높이에서 보이는 길이·폭(ref 화면 px, 샤시 위 컨테이너 상자 크기로 잼). nadir: 카메라 바로 아래 점.
    #   배율 s = 상자 길이 / len_px(길이/폭 < aspect_20(2.6)이면 20ft, 아니면 40ft·트윈). F = nadir 기준으로 상자를 1/s로 줄인 것.
    #   s > max_scale(아직 높이 있음)인 상자는 안 씁니다. hold_sec: 이 방식의 유지 시간(없으면 deviation_hold_sec).
    #   재생(12/02): 236 밤 오알람 5건 → 0/37, 가상 위험 25/26. 226(nadir [-62, 480], len 135·257) 가상 위험 68/72, 착지 약 6초 전.
    "spreader_proxy": None,
}


def yt_height_footprint(box, hcfg, proxy, frame_size):
    """스프레더 상자 → (높이 배율 s, 낙하 자리 F) 또는 None(spreader_proxy.height). s 1이면 착지 높이, 클수록 높이 있음.
    위아래 끝에 잘린 상자는 길이를 못 재서 None. 좌우 끝에 잘린 상자는 길이로 s를 구하고(40ft로 봄: s가 작게 나와 알람 쪽으로 안전)
    안 잘린 변에서 s × width_px로 폭을 다시 잡습니다. shortcut: 세로 차선(길이 = 화면 세로)만 봅니다. 가로 차선 카메라는 축을 바꿔야 함."""
    kx, ky = frame_size[0] / proxy["ref_w"], frame_size[1] / proxy["ref_h"]
    x1, y1, x2, y2 = box[0] / kx, box[1] / ky, box[2] / kx, box[3] / ky
    edge = float(hcfg.get("edge_px", 8))
    if y1 <= edge or y2 >= proxy["ref_h"] - edge:
        return None
    w, h = x2 - x1, y2 - y1
    left, right = x1 <= edge, x2 >= proxy["ref_w"] - edge
    if (left and right) or w < 1 or h < 1:
        return None
    if left or right:
        s = max(1.0, h / float(hcfg["len_px"]["40"]))
        width = s * float(hcfg["width_px"])
        x1, x2 = (x2 - width, x2) if left else (x1, x1 + width)
    else:
        s = max(1.0, h / float(hcfg["len_px"]["20" if h / w < float(hcfg.get("aspect_20", 2.6)) else "40"]))
    cx, cy = (float(v) for v in hcfg["nadir"])
    return s, [(cx + (x1 - cx) / s) * kx, (cy + (y1 - cy) / s) * ky, (cx + (x2 - cx) / s) * kx, (cy + (y2 - cy) / s) * ky]


def _yt_box_area(box):
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _yt_intersection(a, b):
    return _yt_box_area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])


def yt_roi_sides(poly, y):
    """ROI 다각형의 높이 y에서 왼쪽·오른쪽 선 x. y가 다각형 위아래를 벗어나면 가장 가까운 끝에서 잽니다."""
    ys = [p[1] for p in poly]
    y = min(max(y, min(ys)), max(ys))
    xs = []
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if min(y1, y2) <= y <= max(y1, y2):
            xs += [x1, x2] if y1 == y2 else [x1 + (x2 - x1) * (y - y1) / (y2 - y1)]
    return min(xs), max(xs)


def _yt_center(box):
    return ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)


def _yt_expand(box, dx, dy):
    return [box[0] - dx, box[1] - dy, box[2] + dx, box[3] + dy]


def _yt_union(*boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _yt_point_in_box(point, box):
    return box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]


def _yt_boxes_touch(a, b):
    """두 박스가 겹치거나 경계가 닿으면 True."""
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def yt_danger_zone(chassis_box, axis, width_ratio, chassis_length=None, landing_box=None, landing_margin_l=0.15):
    """빈 샤시 박스로 만든 위험구역(노랑) [x1, y1, x2, y2].

    높이(차선 방향)는 샤시 박스 그대로이고, 가로(차선을 가로지르는 방향)는 샤시 길이 × width_ratio를
    샤시 가운데에 둡니다. axis는 차선 방향("y" 세로 차선, "x" 가로 차선)입니다.
    chassis_length: 샤시 전체 길이(YTUnit.length, 반 샤시는 상자 2배). 주면 폭을 이 길이로 잡습니다(12/09: 20ft 하나 실린
      트윈 샤시가 반 샤시로 잡히면 상자가 빈 절반만이라 폭이 절반이 되던 것). 없으면 상자 길이(예전과 같음).
    landing_box: 스프레더가 내려앉을 자리 F(spreader_proxy). 주면 2호기 PLC 방식처럼 착지 지점 기준으로 잡습니다(12/09 사용자:
      20ft는 샤시 가운데가 아니라 착지 지점): 차선 방향은 F 길이 + 양 끝 F 길이 × landing_margin_l, 가로는 F 가운데에 같은 폭."""
    x1, y1, x2, y2 = chassis_box
    along = 1 if axis == "y" else 0
    length = float(chassis_length) if chassis_length else (y2 - y1 if along else x2 - x1)
    half = length * width_ratio / 2.0
    if landing_box is not None:
        fx1, fy1, fx2, fy2 = [float(v) for v in landing_box[:4]]
        if along:
            grow = (fy2 - fy1) * landing_margin_l
            center = (fx1 + fx2) / 2.0
            return [center - half, fy1 - grow, center + half, fy2 + grow]
        grow = (fx2 - fx1) * landing_margin_l
        center = (fy1 + fy2) / 2.0
        return [fx1 - grow, center - half, fx2 + grow, center + half]
    if along:
        center = (x1 + x2) / 2.0
        return [center - half, y1, center + half, y2]
    center = (y1 + y2) / 2.0
    return [x1, center - half, x2, center + half]


def yt_vision_zone_ratio(cfg, lane_px, length):
    """영상 크레인 상태 위험구역 폭을 yt_danger_zone의 width_ratio(길이 대비)로: 차선 폭 lane_px가 있으면
    작업 차선 + 좌우 hds_side_lanes 차선 = lane_px × (1 + 2 × hds_side_lanes), 없으면 danger_zone_width_ratio."""
    if lane_px and length:
        return float(lane_px) * (1.0 + 2.0 * float(cfg.get("hds_side_lanes", 0.5))) / float(length)
    return float(cfg["danger_zone_width_ratio"])


def yt_lane_polygon(box, lane_dir):
    """상자 [x1, y1, x2, y2]를 차선 방향(lane_dir, YTDischargeMonitor가 YT 진행으로 잡은 단위 벡터)으로 기울인 평행사변형
    네 점(왼쪽 위부터 시계 방향). 가운데·차선 방향 길이·가로지르는 폭은 상자 그대로이고, 긴 변이 차선과 나란합니다.
    lane_dir이 None이면 상자 네 꼭짓점입니다."""
    x1, y1, x2, y2 = [float(v) for v in box[:4]]
    if lane_dir is None:
        return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]
    ux, uy = lane_dir
    if abs(uy) >= abs(ux):   # 세로 차선: 위아래 변은 가로 그대로, 옆 변이 차선을 따름
        k, cy = ux / uy, (y1 + y2) / 2.0
        return [[x1 + k * (y1 - cy), y1], [x2 + k * (y1 - cy), y1], [x2 + k * (y2 - cy), y2], [x1 + k * (y2 - cy), y2]]
    k, cx = uy / ux, (x1 + x2) / 2.0
    return [[x1, y1 + k * (x1 - cx)], [x2, y1 + k * (x2 - cx)], [x2, y2 + k * (x2 - cx)], [x1, y2 + k * (x1 - cx)]]


def _yt_box_touches_polygon(box, poly):
    """상자와 볼록 다각형(위험구역 네 점)이 겹치면 True."""
    rect = np.array([[box[0], box[1]], [box[2], box[1]], [box[2], box[3]], [box[0], box[3]]], np.float32)
    return cv2.intersectConvexConvex(rect, np.array(poly, np.float32))[0] > 0


def yt_plc_target(plc, lane, cfg):
    """PLC로 본 지금 크레인의 작업 차선. PLC 값을 쓸 수 없으면 None(영상만으로 판정).
    {"cps_lane": CPS 차선(로그용, 없으면 None), "trolley_lane": 트롤리 위치가 든 차선(plc_lanes에 없으면 None),
     "locked": 스프레더 잠김, "screen": 트롤리 차선의 화면 띠(없으면 None), "size": 매달린 컨테이너 규격(트윈이면 20ft 둘 = 40ft)}"""
    if plc is None:
        return None
    row = next((row for row in cfg["plc_lanes"]
                if row["trolley_mm"][0] <= plc["trolley_pos"] < row["trolley_mm"][1]), None)
    return {"cps_lane": lane, "trolley_lane": row and row["lane"], "locked": plc["spreader_twistLock"],
            "screen": row and row["screen"],
            # 트윈이면 PLC가 길이를 400으로 보냅니다. 모드를 바꿀 때 길이·트윈이 1~33초 어긋나 둘 중 하나만 봐도 트윈입니다(2호기 11/27).
            "size": "40ft" if plc["spreader_twinMode"] or plc["spreader_length"] == 400 else f"{plc['spreader_length']}ft"}


def yt_plc_over(target, chassis_box, axis, frame_size):
    """잠근 컨테이너가 이 YT(샤시 박스, 차선 방향 axis 1=세로) 위에 있는지: 잠김, 샤시 가운데가 트롤리 차선의
    화면 띠 안. frame_size는 (가로, 세로) 픽셀입니다."""
    if not target["locked"] or target["screen"] is None:
        return False
    cross = 0 if axis == 1 else 1   # 차선을 가로지르는 방향(세로 차선이면 x)
    position = _yt_center(chassis_box)[cross] / frame_size[cross]
    return target["screen"][0] <= position < target["screen"][1]


@dataclass
class _YTObj:
    box: list
    tid: int
    score: float
    name: str
    cls: int = -1


def yt_unit_head(u):
    """운전자 하차 구역 기준 헤드: 마지막으로 검출된 헤드(head_last), 없으면 정차 때 기억한 자리(head_box).
    감시 중에는 다시 세는 기준 미만으로 움직여도 기억 자리를 안 고쳐서(헤드압착·정차 판단용), 하차 구역은 최신 헤드를 따라갑니다(12/10 사용자)."""
    return u.get("head_last") or u["head_box"]


def _yt_event_object(label, box, score, raw_tid, class_id):
    """공통 처리(사진·궤적·관제 detectedObjects)에 넘기는 객체입니다. 번호는 topdown 공통 규칙(TOPDOWN_TID_BASE +
    추적 번호)이고, 궤적을 찾을 수 있게 추적기 번호(raw_tid)를 함께 넣습니다."""
    return {"label": label, "box": [int(v) for v in box], "score": float(score),
            "tid": TOPDOWN_TID_BASE + int(raw_tid), "class_id": int(class_id), "raw_tid": int(raw_tid)}


# YT 신고(12/02): flatcone처럼 앱 폴더에 파일을 만들면(ythead = 헤드압착, ythds = 사람 진입, 내용 = 카메라 IP 일부, 비우면 그
# 이벤트 카메라 첫 대) 메인 루프가 약 1초 안에 파일을 지우고, 그 카메라의 다음 판정 프레임에서 실제 이벤트와 같은 길(사진·녹화,
# 캐빈·스피커 알람, 관제 전송)로 한 건을 냅니다. 상자는 화면 전체, 단말 기록에는 reason operator_reported·source operator.
YT_REPORT_FILES = {"ythead": (YT_HEAD_CRUSH_EVENT, 0), "ythds": (YT_ZONE_PERSON_EVENT, 7)}   # 파일 이름: (이벤트, topdown 클래스)

YT_REPORT_BOX_ORDER = {2: 1}   # 신고 상자: 20ft 컨테이너(2)는 40ft(1)와 같은 칸에 기억(헤드 0 → 스프레더 6 → 컨테이너 1)

YT_REPORT_BOX_SEC = 10.0        # 이 시간 안에 본 상자만 씁니다(오래된 자리는 안 씀)

_YT_REPORT_COUNT = [0]


def report_yt_event(cams):
    fired = False
    for name, (ename, _) in YT_REPORT_FILES.items():
        path = os.path.join(PROJECT_ROOT, name)
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                want = f.read().strip()
            os.remove(path)
        except OSError as e:
            logger.warning(f"[YT] 신고 파일 {name}을 못 읽음: {e}")
            continue
        cam = next((c for c in cams if ename in c.handlers and (not want or want in c.ip)), None)
        if cam is None:
            logger.warning(f"[YT] 신고 {name}: {ename} 카메라가 없음(파일 내용 '{want}')")
            continue
        _YT_REPORT_COUNT[0] += 1
        number = 100000 + _YT_REPORT_COUNT[0]   # 실제 추적 번호와 겹치지 않게
        if ename in cam.last_evt_t:
            cam.last_evt_t[ename] = 0           # 신고는 카메라 쿨다운에 막히지 않게(카메라 스레드가 도는 dict라 지우지 않고 0)
        cam.handlers[ename].reported = [*cam.handlers[ename].reported, number]
        logger.info(f"[YT] 신고 {name}: CAM {cam.cam_id}({cam.ip})의 다음 판정 프레임에서 {ename}를 냄 (tid {number})")
        fired = True
    return fired


def _yt_reported_events(handler, ename, frame, fid, kwargs):
    """report_yt_event가 쌓아 둔 신고를 이벤트로 바꿉니다(프레임이 없으면 다음 프레임으로 미룸). 상자는 마지막으로 본 YT 헤드,
    최근 YT_REPORT_BOX_SEC초 안에 헤드가 없으면 스프레더, 그것도 없으면 컨테이너, 다 없으면 화면 전체입니다(상자는 하나,
    12/02 사용자 결정)."""
    now = time.time()
    for obj in sorted(_yt_parse_tracks(kwargs.get('topdown_tracks')), key=lambda o: o.score):
        handler.report_seen[YT_REPORT_BOX_ORDER.get(obj.cls, obj.cls)] = (now, obj)   # 종류별 마지막 상자(같은 프레임이면 점수 높은 것)
    if not handler.reported or frame is None:
        return []
    numbers, handler.reported = handler.reported, ()
    h, w = frame.shape[:2]
    seen = next((handler.report_seen[k][1] for k in (0, 6, 1)
                 if k in handler.report_seen and now - handler.report_seen[k][0] <= YT_REPORT_BOX_SEC), None)
    class_id = seen.cls if seen else next(cid for event, cid in YT_REPORT_FILES.values() if event == ename)
    box = [float(v) for v in seen.box] if seen else [0.0, 0.0, float(w), float(h)]
    out = []
    for number in numbers:
        obj = _yt_event_object(TOPDOWN_CLASS_NAMES[class_id], box, seen.score if seen else 1.0, number, class_id)
        out.append({'tid': obj['tid'], 'bbox': list(box), 'frame': frame.copy(), 'fid': fid,
                    'privacy_tracks': kwargs.get('privacy_tracks', []), 'privacy_fid': fid, 'objects': [obj],
                    'decision_trace': {'detector': type(handler).__name__, 'reason': 'operator_reported',
                                       'source': 'operator', 'box_from': TOPDOWN_CLASS_NAMES[class_id] if seen else 'frame'}})
    return out


def _yt_parse_tracks(tracks):
    """topdown 트랙 배열 → _YTObj 목록(클래스 이름은 TOPDOWN_CLASS_NAMES). 트랙이 없으면(None) 빈 목록."""
    if tracks is None:
        return []
    objects = []
    for row in np.asarray(tracks, dtype=float).reshape(-1, 7):
        class_id = int(row[6])
        name = TOPDOWN_CLASS_NAMES[class_id] if 0 <= class_id < len(TOPDOWN_CLASS_NAMES) else f"class_{class_id}"
        objects.append(_YTObj([float(v) for v in row[:4]], int(row[4]), float(row[5]), name, class_id))
    return objects


def _yt_pair_heads(heads, chassis, half_classes=()):
    """헤드마다 차선 방향으로 붙어 있는 샤시를 짝짓습니다. 샤시가 안 보이면 None.
    반 샤시(half_classes)는 비어 있는 절반만 잡히므로, 헤드와 그 사이에 실린 20ft(상자 길이)만큼 떨어져 있어도 짝짓습니다."""
    pairs, used = [], set()
    for head in sorted(heads, key=lambda obj: -obj.score):
        best, best_gap = None, None
        for index, ch in enumerate(chassis):
            if index in used:
                continue
            axis = 1 if (ch.box[3] - ch.box[1]) >= (ch.box[2] - ch.box[0]) else 0
            cross = 1 - axis
            cross_len = ch.box[cross + 2] - ch.box[cross]
            overlap = min(head.box[cross + 2], ch.box[cross + 2]) - max(head.box[cross], ch.box[cross])
            if overlap < 0.5 * min(cross_len, head.box[cross + 2] - head.box[cross]):
                continue
            gap = max(0.0, max(head.box[axis], ch.box[axis]) - min(head.box[axis + 2], ch.box[axis + 2]))
            max_gap = cross_len + (ch.box[axis + 2] - ch.box[axis] if ch.name in half_classes else 0.0)
            if gap > max_gap:
                continue
            if best_gap is None or gap < best_gap:
                best, best_gap = index, gap
        if best is not None:
            used.add(best)
        pairs.append((head, chassis[best] if best is not None else None))
    return pairs


class _YTUnit:
    """한 자리에 멈춘 YT 한 대의 양하 감시 상태. 헤드+샤시, 헤드만(헤드 뒤에 가상 샤시), 샤시만 보인 YT가 있습니다(11/28).
    head나 chassis 중 하나는 None일 수 있습니다(chassis가 None이면 hint로 가상 샤시를 만듦)."""
    from_container = False   # 정차한 컨테이너로 만든 YT(container_units): HDS 구역만, 헤드압착 안 셈
    from_spreader = False    # 멈춘 스프레더로 만든 YT(spreader_units, from_container도 참): sp_key 스프레더 자리, sp_moved 움직인 적 있음
    sp_key = sp_anchor = None
    sp_moved = False
    sp_zone = None           # 영상 방식에서 스프레더로 켠·끈 위험구역 상태(바뀔 때만 로그)
    kept_cycle = kept_until = None   # 잠김 동안 감시 유지(keep_while_locked): 로그를 남긴 감시 회차, 유지한 마지막 프레임 시각

    def __init__(self, uid, head, chassis, t, half=False, name="", hint=None):
        self.uid = uid
        self.name = name   # 로그의 카메라 이름(CAM:번호(ip))
        self.waited = False   # 이번 정차에서 "정차 시간이 찼는데 감시를 못 켬"을 남겼는지
        self.half = half   # 반 샤시(상자 = 비어 있는 절반)
        self.cycle = 0
        self.armed = False
        self.armed_at = None
        self.stop_since = t
        self.empty_seen = None
        self.cover_seen = None   # 샤시만 본 YT 자리에 짐·스프레더가 보인 시각(arm_on_cover)
        self.head_seen = None if head is None else t
        self.last_seen = t
        self.head = head
        self.chassis = chassis   # 마지막으로 본 빈·반 샤시(샤시만 보인 YT에 헤드를 짝지을 때, view의 헤드 대신)
        self.travel = None       # 헤드가 마지막으로 달려온 (dx, dy). 가상 샤시를 그 반대쪽(지나온 쪽)에 둡니다.
        # 헤드를 봤으면 헤드 가운데로, 샤시만 봤으면 샤시 가운데로 정지를 잽니다.
        self.anchor = _yt_center((head or chassis).box)
        self.drive_from = self.anchor   # travel을 재는 기준점(헤드가 헤드 길이 이상 달릴 때마다, 갠트리 이동 중에 옮김)
        self.container = None
        self.container_seen = None
        self.evaluation = None
        self.dev_since = None
        self.drop = None          # PLC 낙하 위치 방식(plc_drop)에서 이 YT가 낙하 바닥면에 걸린 상태(check_drop)
        self.drop_since = None
        self.drop_logged = None   # "헤드를 못 봄" 로그를 남긴 창 번호(창마다 한 번)
        self.loaded_seen = None   # 이 YT 샤시 위에 컨테이너가 마지막으로 잡힌 시각(선적 건너뛰기, loaded_pass_sec)
        self.loaded_boxes = []    # 그때 컨테이너 상자들(트윈 20ft는 둘)
        self.pass_logged = None   # "선적이라 건너뜀" 로그를 남긴 창 번호
        # 스프레더 방식(spreader_proxy): F가 이 YT 자리에 닿아 있는지(None = 방식 안 씀), 마지막으로 닿은 시각, 화면·기록용 값
        self.spreader_over = None
        self.spreader_seen = None
        self.drop_box = None
        self.proxy = None
        # PLC·CPS로 본 이 YT: None(영상만) 또는 {"over": 잠근 컨테이너가 이 YT 위(yt_plc_over), "size", "cps_lane",
        # "trolley_lane"}. YTDischargeMonitor.update가 프레임마다 정합니다.
        self.plc = None
        if chassis is None:
            self.set_virtual(head.box, hint)
        else:
            # "detected" 헤드+샤시, "virtual" 헤드만(가상 샤시), "chassis_only" 샤시만(헤드 상자 = 샤시 상자)
            self.chassis_source = "detected" if head is not None else "chassis_only"
            self.set_geometry((head or chassis).box, chassis.box)

    def set_geometry(self, head_box, chassis_box, half=None):
        if half is not None:
            self.half = bool(half)
        self.head_box = list(head_box)
        self.chassis_box = list(chassis_box)
        width, height = chassis_box[2] - chassis_box[0], chassis_box[3] - chassis_box[1]
        self.axis = 1 if height >= width else 0
        # length = 샤시 전체(40ft) 길이. 반 샤시 상자는 그 절반이라 2배로 봅니다.
        self.length = max(1.0, max(width, height) * (2.0 if self.half else 1.0))
        self.width = max(1.0, min(width, height))
        # 0 = 헤드를 못 봐 어느 쪽이 헤드인지 모름(샤시만 보인 YT)
        self.head_side = 0 if self.head is None else \
            1 if _yt_center(head_box)[self.axis] > _yt_center(chassis_box)[self.axis] else -1

    def set_virtual(self, head_box, hint):
        """샤시가 안 보인 YT: 헤드 뒤(지나온 쪽)에 가상 샤시(전체 길이)를 둡니다. 차선 방향·크기·간격은 이 카메라에서
        마지막으로 본 헤드+샤시 짝(hint, YTDischargeMonitor._learn_chassis), 짝을 본 적 없으면 virtual_chassis 값입니다.
        헤드 쪽은 헤드가 멈추기 전 움직인 방향(YT는 헤드가 앞)이고, 처음부터 서 있었으면 virtual_chassis.head_side입니다."""
        axis = {"y": 1, "x": 0}.get(hint["axis"])
        if axis is None:
            # 헤드 상자는 정사각형에 가까워 움직인 방향을 먼저 보고, 그것도 없으면 짧은 변을 차선 방향으로 봅니다.
            axis = (1 if abs(self.travel[1]) >= abs(self.travel[0]) else 0) if self.travel else \
                (1 if head_box[3] - head_box[1] <= head_box[2] - head_box[0] else 0)
        cross = 1 - axis
        # 40ft 샤시(약 12.2m) ÷ 위에서 본 헤드 길이(약 2.7m) ≈ 4.5. 폭은 헤드 ≈ 샤시(약 2.5m)입니다.
        length = hint["length_px"] or 4.5 * (head_box[axis + 2] - head_box[axis])
        width = hint["width_px"] or head_box[cross + 2] - head_box[cross]
        gap = float(hint["gap_px"] or 0.0)
        side = hint["head_side"] if not self.travel or not self.travel[axis] else (1 if self.travel[axis] > 0 else -1)
        box = [0.0] * 4
        if side > 0:   # 헤드가 큰 좌표 쪽이면 샤시는 작은 좌표 쪽
            box[axis], box[axis + 2] = head_box[axis] - gap - length, head_box[axis] - gap
        else:
            box[axis], box[axis + 2] = head_box[axis + 2] + gap, head_box[axis + 2] + gap + length
        middle = (head_box[cross] + head_box[cross + 2]) / 2.0
        box[cross], box[cross + 2] = middle - width / 2.0, middle + width / 2.0
        self.chassis_source = "virtual"
        self.set_geometry(head_box, box, False)

    def disarm(self):
        self.armed = False
        self.armed_at = None
        self.container = None
        self.container_seen = None
        self.evaluation = None
        self.dev_since = None
        self.drop = self.drop_since = None

    def observe(self, head, chassis, t, cfg, hint, gantry=False):
        """이번 프레임의 헤드·샤시를 반영합니다(둘 중 하나는 None일 수 있음). gantry는 PLC로 본 갠트리 이동 중(최근 5초)."""
        if chassis is not None:
            self.chassis = chassis
        if head is None and self.head is not None:
            # 헤드로 재는 YT인데 이번 프레임은 그 자리(샤시 박스 안)에 샤시만 보임: 샤시를 본 것으로만 둡니다.
            # 다만 샤시가 유닛 샤시 자리에서 움직였으면 새 정차로 다시 셉니다. 그러면 옛 헤드(head_seen < stop_since)는
            # 낙하 판정에 안 씁니다(11/29 YT가 굴러 들어오며 한 번 잡힌 헤드가 남아 헤드압착 오알람 5건, 02:25는 초당 6px로
            # 기어 오며 감시가 켜짐). 기준은 헤드와 같습니다(감시 전 stop_move_ratio, 감시 중 depart_move_ratio. 서 있는 샤시 상자는 2~3px 흔들림).
            shift = None if chassis is None else [
                b - a for a, b in zip(_yt_center(self.chassis_box), _yt_center(chassis.box))]
            limit = (cfg["depart_move_ratio"] if self.armed else cfg["stop_move_ratio"]) * self.length
            if shift is not None and math.hypot(*shift) > limit:
                self.log_restart(t, cfg, f"헤드 없이 샤시 {math.hypot(*shift):.0f}px 움직임(기준 {limit:.0f}px)")
                dx, dy = shift
                self.anchor = (self.anchor[0] + dx, self.anchor[1] + dy)
                self.stop_since = t
                self.waited = False
                self.disarm()
                self.chassis_source = "detected"
                self.set_geometry([self.head_box[0] + dx, self.head_box[1] + dy, self.head_box[2] + dx, self.head_box[3] + dy],
                                  chassis.box, chassis.name in cfg["half_chassis_classes"])
            self.empty_seen = self.last_seen = t
            return
        if head is not None and self.head is None:
            # 샤시만 보던 YT에 헤드가 붙음: 한 YT로 합쳐 정차 시간은 이어 세고, 이제부터 헤드로 잽니다.
            self.head = head
            self.anchor = self.drive_from = _yt_center(head.box)
            self.chassis_source = "detected"
            self.set_geometry(head.box, self.chassis_box)
        box = (head or chassis).box
        center = _yt_center(box)
        ratio = cfg["depart_move_ratio"] if self.armed else cfg["stop_move_ratio"]
        moved = math.dist(center, self.anchor) > ratio * self.length
        if moved:
            # YT가 움직였으면 새 정차로 보고 처음부터 다시 판단합니다.
            self.log_restart(t, cfg, f"{'헤드' if head is not None else '샤시'} {math.dist(center, self.anchor):.0f}px "
                                     f"움직임(기준 {ratio * self.length:.0f}px)")
            dx, dy = center[0] - self.anchor[0], center[1] - self.anchor[1]
            if head is not None:
                # 가상 샤시 방향(travel)은 실제로 달려온 이동으로만 정합니다: 기준점에서 차선 방향으로 헤드 길이 이상.
                # 상자 흔들림(정지 기준 8~13px)은 정차만 다시 세고, 갠트리 이동 중(화면이 통째로 밀림)은 기준점만 옮깁니다(11/28).
                drive = (center[0] - self.drive_from[0], center[1] - self.drive_from[1])
                if gantry:
                    self.drive_from = center
                elif abs(drive[self.axis]) >= head.box[self.axis + 2] - head.box[self.axis]:
                    self.travel = drive
                    self.drive_from = center
            self.anchor = center
            self.stop_since = t
            self.waited = False
            self.empty_seen = None
            self.disarm()
            if chassis is None and self.chassis_source != "virtual":
                self.set_geometry(head.box, [self.chassis_box[0] + dx, self.chassis_box[1] + dy,
                                             self.chassis_box[2] + dx, self.chassis_box[3] + dy])
        if chassis is not None and (moved or not self.armed or self.chassis_source == "virtual"):
            # 감시 전에는 최신 박스를 따라가고, 감시 중에는 정차 위치(와 빈·반 샤시)를 고정합니다.
            # 가상 샤시는 감시 중이어도 짝지은 샤시가 보이면 그 샤시로 바꿉니다.
            if head is not None:
                self.chassis_source = "detected"
            self.set_geometry(box, chassis.box, chassis.name in cfg["half_chassis_classes"])
        elif chassis is None and self.chassis_source == "virtual" and (moved or not self.armed):
            self.set_virtual(head.box, hint)
        if head is not None:
            self.head = head
            self.head_seen = t
        self.last_seen = t
        if chassis is not None and chassis.name in cfg["empty_chassis_classes"]:
            self.empty_seen = t

    def log_restart(self, t, cfg, reason):
        """감시가 끝나거나, 정차 시간(arm_stop_sec)의 절반 넘게 센 정차가 처음부터 다시 시작될 때 이유를 한 줄 남깁니다
        (거의 다 됐다 실패한 순간, 정탐·오탐 분석용)."""
        stopped = t - self.stop_since
        if self.armed:
            logger.info(f"[YT] {self.name} YT{self.uid} 감시 끝(감시 {t - self.armed_at:.1f}초): {reason}")
        elif stopped >= cfg["arm_stop_sec"] / 2:
            logger.info(f"[YT] {self.name} YT{self.uid} 정차 {stopped:.1f}초에서 처음부터 다시 셈: {reason}")

    def _log_deviation_end(self, t, cfg, reason):
        """알람 기준(deviation_hold_sec)의 절반 넘게 이어진 이탈이 끝날 때 몇 초였는지 남깁니다."""
        hold = cfg["deviation_hold_sec"]
        if self.dev_since is None or t - self.dev_since < hold / 2:
            return
        result = "알람 기준 채움" if t - self.dev_since >= hold else f"알람 기준 {hold:g}초 못 채움"
        logger.info(f"[YT] {self.name} YT{self.uid} 이탈 {t - self.dev_since:.1f}초 만에 끝남({result}): {reason}")

    def update_arming(self, t, cfg):
        if self.armed:
            return
        # 정차 시간이 찬 순간 헤드나 빈·반 샤시 중 하나를 release_sec(3초) 안에 봤으면 켭니다(빈 샤시가 없어도 됨, 11/28:
        # 226은 빈·반 샤시를 20%만 잡음). 짐 실은 YT도 켜지지만 스프레더에 매달린 컨테이너가 없으면 알람할 것이 없습니다.
        # 본 시각은 정차 시작 + arm_reseen_sec 뒤여야 합니다(정차 첫 순간에만 본 지나간 자리 유닛 막기, 12/03).
        reseen_from = self.stop_since + float(cfg.get("arm_reseen_sec", 0.0))
        seen = [f"{what} {t - at:.1f}초 전" for what, at in (("헤드", self.head_seen), ("빈·반 샤시", self.empty_seen),
                                                                      ("그 자리 짐·스프레더", self.cover_seen))
                if at is not None and at >= reseen_from and t - at <= cfg["release_sec"]]
        if t - self.stop_since < cfg["arm_stop_sec"]:
            return
        if seen:
            self.armed = True
            self.armed_at = t
            self.cycle += 1
            source = {"detected": "", "virtual": "(가상 샤시)", "chassis_only": "(샤시만, 헤드 못 봄)"}[self.chassis_source]
            logger.info(f"[YT] {self.name} YT{self.uid} 감시 시작: 정차 {t - self.stop_since:.1f}초, "
                        f"{'·'.join(seen)}에 봄{source}")
        elif not self.waited:
            # 정차 시간이 찼는데 못 켠 이유를 이번 정차에 한 번만 남깁니다(조건이 채워지면 그때 켜짐).
            self.waited = True
            logger.info(f"[YT] {self.name} YT{self.uid} 정차 {t - self.stop_since:.1f}초가 찼는데 감시를 못 켬: "
                        f"정차 {float(cfg.get('arm_reseen_sec', 0.0)):g}초 뒤에 헤드·빈 샤시를 "
                        f"{cfg['release_sec']:g}초 안에 못 봄")

    def load_area(self, cfg):
        margin = cfg["load_margin_ratio"] * self.length
        return _yt_expand(self.chassis_box, margin if self.axis == 0 else 0.0, margin if self.axis == 1 else 0.0)

    def container_search_zone(self, cfg):
        """하역 중 컨테이너를 찾는 범위: YT(헤드+샤시) 박스를 샤시 폭 × danger_margin_ratio만큼 넓힌 영역."""
        margin = cfg["danger_margin_ratio"] * self.width
        return _yt_expand(_yt_union(self.head_box, self.chassis_box), margin, margin)

    def keep_alive(self, objects, t, cfg):
        """감시 중에는 헤드가 안 보여도 그 자리(container_search_zone)에 YT 헤드·빈 샤시·컨테이너·스프레더·차량이 하나라도
        보이면 YT가 있는 것으로 봅니다. 하역 중에는 헤드·샤시가 내려오는 짐·스프레더에 가려지고, 일반화물은 컨테이너로 잘 안
        잡히지만 스프레더는 거의 늘 잡힙니다(226 검출률 98%, 11/28). YT가 출발하거나(observe) 그 자리에 release_sec 동안 아무것도 없으면 감시가 끝납니다."""
        zone = self.container_search_zone(cfg)
        if any(_yt_point_in_box(_yt_center(o.box), zone) for o in objects):
            self.last_seen = t

    def track_container(self, containers, spreaders, t, cfg):
        if self.plc is not None and not self.plc["over"]:
            # PLC·CPS로 보면 이 YT 위에 잠근 컨테이너가 없습니다. 검출 깜빡임이 아니므로 끊김 허용(lost_grace_sec) 없이 바로 비웁니다.
            if self.container is not None:
                self._log_deviation_end(t, cfg, "PLC·CPS로 보면 이 YT 위에 잠근 컨테이너가 없음")
            self.container = self.container_seen = self.evaluation = self.dev_since = None
            return
        zone = self.container_search_zone(cfg)
        chassis_center = _yt_center(self.chassis_box)
        candidates = []
        for obj in containers:
            if not _yt_point_in_box(_yt_center(obj.box), zone):
                continue
            spreader = next((s for s in spreaders if _yt_intersection(obj.box, s.box)
                             >= 0.3 * min(_yt_box_area(obj.box), _yt_box_area(s.box))), None)
            if spreader is None:
                continue
            candidates.append((math.dist(_yt_center(obj.box), chassis_center), obj, spreader))
        if candidates:
            _, obj, spreader = min(candidates, key=lambda item: item[0])
            size = self.plc["size"] if self.plc is not None else cfg["container_classes"][obj.name]
            self.container = {"obj": obj, "size": size, "spreader": spreader}
            self.container_seen = t
            self.last_seen = t
            self.evaluation = self.evaluate(obj, self.container["size"], cfg)
            if self.evaluation["deviated"]:
                self.dev_since = self.dev_since if self.dev_since is not None else t
            else:
                self._log_deviation_end(t, cfg, "적재영역 안으로 돌아옴")
                self.dev_since = None
        elif self.container is not None and t - self.container_seen > cfg["lost_grace_sec"]:
            self._log_deviation_end(t, cfg, f"하역 중 컨테이너를 {t - self.container_seen:.1f}초 동안 못 봄")
            self.container = None
            self.container_seen = None
            self.evaluation = None
            self.dev_since = None

    def check_drop(self, drop, t, cfg, owner=None, heads=()):
        """PLC 낙하 위치 방식(plc_drop, 11/28): 창이 열린 동안 짐이 내려앉을 바닥면 F(drop["box"])에 걸린 시간을 셉니다.
        이번 정차에서 헤드를 봤으면 헤드 상자가 F에 min_ioa 넘게 들어감(head_under_load). 헤드가 지금 보이면 지금 상자만 쓰고,
        안 보이면(짐에 가려졌을 때 대비) 마지막으로 본 헤드 상자를 본 지 head_memory_sec 안이고 F에 head_memory_min_ioa 넘게
        들 때만 씁니다(12/08). 가로로 비켜 내리는 건 정상 작업이라 헤드가 F 밖이면 안 셉니다.
        헤드를 못 봤으면 F가 샤시 앞뒤 끝 밖으로 overhang_px 넘게 나감(head_unseen_overhang: 안 보이는 헤드가 그 끝에 있을 수 있음)."""
        self.container = self.container_seen = self.evaluation = self.dev_since = None   # 이 방식에서는 컨테이너 이탈을 안 셈
        hit = None
        if drop["open"] and drop.get("kind") != "carry" and float(cfg.get("loaded_pass_sec") or 0) > 0                 and self.loaded_seen is not None and self.loaded_seen >= self.stop_since                 and t - self.loaded_seen <= float(cfg["loaded_pass_sec"]) and drop.get("box")                 and any(_yt_point_in_box(_yt_center(drop["box"]), b) for b in self.loaded_boxes):
            # 샤시에 짐이 있는 YT로 빈 스프레더가 내려옴 = 그 짐을 집는 선적(스프레더는 짐 위에 내려앉음)
            if self.pass_logged != drop["carry"]:
                self.pass_logged = drop["carry"]
                logger.info(f"[YT] {self.name} YT{self.uid} 샤시 위 컨테이너({t - self.loaded_seen:.1f}초 전에 봄)를 집으러 오는 빈 스프레더라 "
                            f"헤드압착 판정 건너뜀(창 {drop.get('kind') or 'spreader'})")
            self.drop = self.drop_since = None
            return
        if drop["open"]:
            F = drop["box"]
            if self.head is not None and self.head_seen >= self.stop_since:
                box = self.head.box
                source = "current" if self.head_seen == t else "remembered"
                ioa = _yt_intersection(box, F) / max(1.0, _yt_box_area(box))
                need = drop["min_ioa"] if source == "current" else max(drop["min_ioa"], cfg["head_memory_min_ioa"])
                if source == "remembered" and t - self.head_seen > cfg["head_memory_sec"]:
                    need = float("inf")   # 오래전에 본 헤드는 그 자리에 아직 있다고 보지 않음
                if source == "remembered" and any(
                        _yt_intersection(h.box, F) <= 0 and _yt_box_area(h.box) >= 0.6 * _yt_box_area(box)
                        and min(h.box[2], box[2]) - max(h.box[0], box[0]) >= 0.5 * min(h.box[2] - h.box[0], box[2] - box[0])
                        and math.dist(_yt_center(h.box), _yt_center(box)) <= 2.0 * max(box[2] - box[0], box[3] - box[1])
                        for h in heads):
                    # 같은 차선 열에 지금 보이는 헤드가 F 밖에 있으면 기억한 헤드는 옮겨 간 것(12/21 사용자: 226 14:32:55 들어오던 YT 헤드가
                    # F 아래 끝에서 끊긴 뒤 F 밖에 다시 잡혀 멈췄는데, 9초 전 마지막 자리를 기억으로 써서 울림). 바로 옆(가운데 거리가 헤드 길이 2배 안)만:
                    # 앞에 선 다른 YT 헤드는 YT 한 대 길이만큼 떨어져 있어 기억을 지우지 않음.
                    # 다시 보인 헤드가 기억 헤드 넓이의 60% 이상일 때만(12/21 리뷰: 컨테이너가 헤드 대부분을 가려 F 밖 끝 조각만 잡히면 기억을 지워 진짜 헤드압착을 놓침).
                    # shortcut: 차선 열을 x 겹침으로 봄(세로 차선 226·216·236). 가로 차선 카메라에 쓰려면 y로 바꿈
                    need = float("inf")
                if ioa >= need:
                    hit = {"reason": "head_under_load", "box": list(box), "ioa": round(ioa, 3), "source": source}
            elif owner is not None and _yt_intersection(self.chassis_box, F) > 0:
                # 이 샤시는 헤드가 보이는 다른 유닛(같은 YT)의 샤시와 겹침: 헤드 위치는 그 유닛이 헤드로 판정함(226 12/21 09:54:26
                # YT212: 들어오던 YT가 더 나가며 옛 자리 반 샤시 유닛이 남아, 진짜 헤드(YT213)는 F 밖인데 옛 샤시 끝 밖 273px로 3번 울림)
                if self.drop_logged != drop["carry"]:
                    self.drop_logged = drop["carry"]
                    logger.info(f"[YT] {self.name} YT{self.uid} 낙하 위치가 샤시에 걸리지만 이 샤시의 헤드를 YT{owner}가 보고 있어 "
                                f"헤드 안 보임 판정 건너뜀")
            elif _yt_intersection(self.chassis_box, F) > 0:
                # shortcut: 세로 차선(226)만 봅니다(F와 같음). 가로 차선 카메라에 쓰려면 x 끝으로 바꿉니다.
                # head_end: 헤드가 붙는 샤시 끝만 봄("top" 화면 위, "bottom" 아래, 없으면 양쪽). PLC 방식은 update가 그 차선 YT의
                # 진행 방향으로 정함(12/19, 방향을 모르면 plc_drop 설정값). 양쪽을 보면 40ft 샤시 뒤에 내린 20ft가 샤시 뒤쪽을 가려 샤시가 짧게 잡힐 때 뒤 끝으로
                # 오알람(11/29 02:45).
                top, bottom = self.chassis_box[1] - F[1], F[3] - self.chassis_box[3]
                over = {"top": top, "bottom": bottom}.get(drop.get("head_end"), max(top, bottom))
                if self.drop_logged != drop["carry"]:
                    self.drop_logged = drop["carry"]
                    logger.info(f"[YT] {self.name} YT{self.uid} 낙하 위치가 샤시에 걸리는데 헤드를 못 봐 헤드압착 판정 못 함: "
                                f"컨테이너가 샤시 끝 밖으로 {over:.0f}px 나가는지로 봄(기준 {drop['overhang_px']:.0f}px, "
                                f"헤드 쪽 {drop.get('head_end') or '모름'})")
                if over >= drop["overhang_px"]:
                    hit = {"reason": "head_unseen_overhang", "box": list(self.chassis_box), "overhang_px": round(over, 1),
                           "source": "unseen", "head_end": drop.get("head_end")}
        if hit is None:
            self.drop = self.drop_since = None
            return
        self.drop_since = t if self.drop_since is None else self.drop_since
        hit["sec"] = round(t - self.drop_since, 2)
        self.drop = hit

    def evaluate(self, obj, size, cfg):
        """컨테이너 중심을 하락 예측 지점으로 보고, 규격 길이만큼의 바닥면이 적재영역 안인지 봅니다.

        매달린 컨테이너는 카메라에 가까워 박스가 실제보다 크게 보이므로 박스 크기 대신
        샤시 길이에 대한 규격 비율(40ft=샤시 전체, 20ft=절반, 45ft=45/40)로 바닥면을 추정합니다.
        반 샤시는 상자(비어 있는 절반)의 2배를 샤시 길이로 보므로, 20ft 바닥면이 그 빈 절반만 하고
        적재영역도 빈 절반 + 앞뒤 여유(샤시 전체 길이의 load_margin_ratio)입니다.
        """
        axis, cross = self.axis, 1 - self.axis
        start, end = self.chassis_box[axis], self.chassis_box[axis + 2]
        margin = cfg["load_margin_ratio"] * self.length
        half = self.length / 2.0 * {"20ft": 0.5, "40ft": 1.0, "45ft": 45 / 40}[size]
        center = _yt_center(obj.box)
        low, high = center[axis] - half, center[axis] + half
        over_low = max(0.0, (start - margin) - low)
        over_high = max(0.0, high - (end + margin))
        cross_offset = center[cross] - _yt_center(self.chassis_box)[cross]
        cross_out = abs(cross_offset) > cfg["cross_offset_ratio"] * self.width
        head_over = over_high if self.head_side > 0 else over_low
        tail_over = over_low if self.head_side > 0 else over_high
        if self.head_side == 0 and max(over_low, over_high) > 0:
            direction = "end"   # 샤시만 보인 YT: 헤드를 못 봐 어느 끝으로 넘쳤는지 모름
        elif head_over > 0:
            direction = "head"
        elif tail_over > 0:
            direction = "tail"
        elif cross_out:
            direction = "cross"
        else:
            direction = None
        footprint = [0.0, 0.0, 0.0, 0.0]
        footprint[axis], footprint[axis + 2] = low, high
        footprint[cross] = center[cross] - self.width / 2.0
        footprint[cross + 2] = center[cross] + self.width / 2.0
        return {
            "deviated": direction is not None,
            "direction": direction,
            "head_over_px": round(head_over, 1),
            "tail_over_px": round(tail_over, 1),
            "cross_offset_px": round(cross_offset, 1),
            "over_ratio": round(max(head_over, tail_over) / self.length, 3),
            "predicted_footprint": [round(v, 1) for v in footprint],
        }

    def view(self, t, cfg):
        deviation_sec = t - self.dev_since if self.dev_since is not None else 0.0
        container = None
        if self.container is not None:
            obj, spreader = self.container["obj"], self.container["spreader"]
            container = {"label": obj.name, "size": self.container["size"], "box": list(obj.box),
                         "tid": obj.tid, "score": obj.score, "class_id": obj.cls, "visible": self.container_seen == t,
                         "spreader_box": list(spreader.box) if spreader is not None else None}
        head = self.head or self.chassis   # 샤시만 보인 YT는 헤드 자리에 샤시(이벤트 객체도 샤시)
        return {
            "uid": self.uid, "cycle": self.cycle, "armed": self.armed,
            "head_box": list(self.head_box), "chassis_box": list(self.chassis_box),
            "head_last": list(self.head.box) if self.head is not None else None,   # 마지막으로 검출된 헤드(하차 구역 기준)
            "head_seen_ago": None if self.head_seen is None else round(t - self.head_seen, 2),   # 헤드를 실제로 본 뒤 지난 초
            "chassis_half": self.half, "chassis_length": round(self.length, 1),
            "chassis_source": self.chassis_source,
            "head_tid": head.tid, "head_score": head.score,
            "head_label": head.name, "head_class_id": head.cls,
            "axis": "y" if self.axis == 1 else "x", "head_side": self.head_side,
            "stopped_sec": round(t - self.stop_since, 2),
            "load_area": self.load_area(cfg),
            "container": container, "evaluation": copy.deepcopy(self.evaluation),
            "deviation_sec": round(deviation_sec, 2), "deviation_hold_sec": cfg["deviation_hold_sec"],
            "plc": copy.deepcopy(self.plc), "drop": copy.deepcopy(self.drop),
            "spreader_over": self.spreader_over, "proxy": copy.deepcopy(self.proxy),
        }


def yt_spreader_names(cfg):
    """스프레더로 볼 topdown 클래스: 설정 spreader_classes + 짐 집은 스프레더(TOPDOWN_GRAB, 13클래스). 단말 설정 파일에 옛 기본값
    ["SPREADER"]가 남아 있어도 짐 집은 스프레더를 스프레더로 봅니다."""
    return set(cfg["spreader_classes"]) | set(TOPDOWN_GRAB)


class VisionCraneState:
    """영상 크레인 상태(12/09 사용자 설계, 카메라 설정 yt_vision_state + vision_map): PLC 없이 스프레더 상자만으로 CraneState와 같은
    이름의 상태를 정하고, PLC 낙하 위치 방식(_plc_drop)과 같은 모양의 drop(open·box·hds_open·hds_zone…)을 냅니다. 그래서 HDS·화면은
    고치지 않고 쓰고, 헤드압착은 감시 켠 YT 없이 이 상태가 기억한 차선 헤드로 셉니다(vision_hit).
    카메라는 크레인 몸체에 달려 갠트리가 움직여도 차선·착지 자리가 화면에서 같습니다(12/09 녹화: 226·246 2시간 넘게 5px 안).
    vision_map은 녹화로 배운 값입니다(docs/deliverables/YT비전모드_20261209/yt_map_learn.py의 config): fixed(고정물 SPREADER 상자),
    parking(세워 두는 자리), lanes[{id, x_band, landing{크기: 착지 컨테이너 상자}, L0{크기: 착지 높이 스프레더 길이},
    sp_to_ground{크기: 착지 스프레더 가운데 → 컨테이너 가운데 dx·dy}, aspect{크기: 길이/폭}, descent{bx·by: (s−1)당 가운데 밀림,
    res_p90, s_max}}]. s = 스프레더 길이 ÷ L0(1 = 샤시 높이). 차선은 지금 (가운데, s)가 그 차선 내려오는 길(착지 가운데 +
    (bx, by) × (s − 1)) 가까이일 때만 고릅니다(상자 가운데를 띠에 바로 넣는 방식은 높이에 따른 화면 밀림으로 12/09 버림).
    스프레더가 vision_lost_sec 넘게 안 보이면 UNKNOWN(구역·헤드압착 없음). 지금 영상 방식으로 돌아가지 않는 것은 그 방식이 거른
    고정물(236 구조물)을 스프레더로 써서 구역을 켜기 때문입니다(12/09 재생: 236 UNKNOWN 동안 642초 켜짐)."""
    (UNKNOWN, HIGH, EMPTY_DOWN, EMPTY_HOVER, LANDED, LOAD_LIFT, CARRY_HIGH, DISCHARGE_DOWN, AFTER_DISCHARGE) = (
        "UNKNOWN", "HIGH", "EMPTY_DOWN", "EMPTY_HOVER", "LANDED", "LOAD_LIFT", "CARRY_HIGH", "DISCHARGE_DOWN", "AFTER_DISCHARGE")
    HDS_ZONE = frozenset((EMPTY_DOWN, LANDED, LOAD_LIFT, DISCHARGE_DOWN))      # CraneState와 같음(12/03 사용자 결정)
    HEAD_CRUSH = frozenset((EMPTY_DOWN, DISCHARGE_DOWN, LOAD_LIFT))
    ACTIVE = frozenset((EMPTY_DOWN, EMPTY_HOVER, LANDED, LOAD_LIFT, DISCHARGE_DOWN, AFTER_DISCHARGE))   # 매 프레임 추론
    # 헤드압착 시간을 세는 상태: HEAD_CRUSH + 착지·차선 위 멈춤(내려오는 3~4초 안에 다 못 세면 헤드 위에 내려앉은 것을 놓침)
    HIT_COUNT = HEAD_CRUSH | frozenset((LANDED, EMPTY_HOVER))

    def __init__(self, vmap, cfg, name=""):
        self.cfg, self.name = cfg, name
        self.lanes = [ln for ln in vmap.get("lanes") or [] if ln.get("L0") and ln.get("descent")]
        self.fixed, self.parking = vmap.get("fixed") or [], vmap.get("parking") or []
        self.hist = deque()   # (t, cx, cy, 길이, 길이/폭, 상자), 3초
        self.s_hist = deque() # (t, s, 상자 양 끝 자리) 4초: 실제로 내려오는 중인지(_descending)
        self.s_long = deque() # (t, s) 30초: 높이 매달려만 있는지(_high_hold)
        self.state, self.since, self.lane, self.size, self.s = self.UNKNOWN, None, None, None, None
        self.last_sp = self.loaded_at = self.land_since = self.hit_since = None
        self.chain = None     # 헤드압착 이어 세기 [처음 시작, 마지막으로 맞은 시각](chain_hit)
        self.pending = None   # (바꿀 상태, 처음 본 시각): 0.5초 이어져야 바꿈(LANDED는 land_since로 1.5초)
        self.heads = {}       # 차선 id → [그 자리에 처음 본 시각, 마지막으로 본 시각, 헤드 상자, 처음 본 자리 상자]
        self.head_hist = {}   # 차선 id → deque[(시각, 헤드 가운데 x, y)] 최근 1.5초
        self.bases = {}       # 차선 id → 같은 꼴: 그 차선에 선 샤시·컨테이너(헤드압착 기준 자리)
        self.f_box = None
        self.carry = 0        # 위험구역·헤드압착 창이 열린 횟수(로그·HDS 기록의 cycle)
        # 짐 상태(13클래스, 12/10): 짐 집은 스프레더(GRAB)를 한 번이라도 보면 그 카메라 모델이 짐 상태를 낸다고 보고(grab_model),
        # 그 뒤로는 빈 SPREADER = 빈 스프레더. 9클래스 모델이면 grab_model이 안 켜져 지금 규칙 그대로입니다.
        self.grab_model = False
        self.grab_at = self.empty_at = None   # 마지막으로 짐 집은 / 빈 스프레더를 고른 시각
        self.kinds = deque()                  # (시각, 든 스프레더인지, 점수): grab_vote_sec 동안(grab_state 다수결)
        self.view_at = None                   # 스프레더가 끊기지 않고(3초 안) 보이기 시작한 시각
        self.grab_size = None                 # 짐 크기("20"/"40")
        self.cut_logged = None                # 고정물 잘라 낸 띠를 버린 로그를 마지막으로 남긴 시각(1분에 한 줄)
        self.dirs = {}                        # 차선 id → 헤드가 있을 수 있는 방향들(격자가 씀, YTGridZones._entry)
        self.flow_on = False                  # 양하작업 중(격자가 씀, YTGridZones.flow)
        self.work_base = None                 # (작업 차선에 선 샤시·컨테이너 또는 배운 40ft 착지 자리, 차선 축, 차선 id): 뒤 YT 가리기(rear_unit)
        self.nohead = {}                      # 차선 id → 진행 방향: 헤드가 출구로 나가 샤시만 남은 차량진입 차선(격자가 씀, grid_entry_state)

    def _clean(self, box):
        """고정물과 0.5 넘게 겹치면 버리고, 고정물을 거의 품은 상자(합쳐짐, 236)는 고정물 쪽을 잘라 냅니다(지도 학습과 같음).
        잘라 낸 뒤 남은 폭이 vision_fixed_min_width보다 좁고 원래 상자가 고정물 높이의 vision_fixed_full_ratio 넘게 길면(화면 높이를 채운
        구조물 모양) 구조물만 잡힌 것으로 보고 버립니다(12/10 236). 짧은 상자는 구조물에 걸친 진짜 스프레더라(차선으로 다가올 때) 남깁니다:
        폭만 보면 12/09 재생에서 사이클마다 위험구역이 2~5초 늦게 켜졌음. 20px 미만 띠는 예전처럼 늘 버립니다."""
        b = list(box)
        min_w = float(self.cfg.get("vision_fixed_min_width", 80) or 20)
        full = float(self.cfg.get("vision_fixed_full_ratio", 0.85))
        for q in self.fixed:
            if calculate_iou(b, q) >= 0.5:
                return None
            if _yt_intersection(b, q) >= 0.6 * _yt_box_area(q) and b[2] - b[0] > q[2] - q[0]:
                qc = _yt_center(q)[0]
                keep_left = qc > _yt_center(b)[0]
                # 상자 가운데가 고정물 가운데와 거의 같으면 1~2px 떨림에 남길 쪽이 바뀌어 차선이 잡혔다 빠짐: 차선 쪽을 남김
                # (12/11 3-2 15:58 헤드압착 시험: 짐이 헤드 위·구조물 한가운데에 13초 떠 있는 동안 차선이 2초만 잡혀 미탐)
                if abs(qc - _yt_center(b)[0]) <= float(self.cfg.get("vision_fixed_tie_px", 15)) and self.lanes:
                    keep_left = min((sum(ln["x_band"]) / 2.0 for ln in self.lanes), key=lambda x: abs(x - qc)) < qc
                if keep_left:
                    b[2] = q[0]
                else:
                    b[0] = q[2]
                if b[2] - b[0] < 20:
                    return None
                if b[2] - b[0] < min_w and box[3] - box[1] >= full * (q[3] - q[1]):
                    now = time.time()
                    if self.cut_logged is None or now - self.cut_logged >= 60.0:
                        self.cut_logged = now
                        logger.info(f"[YT] vision {self.name} 고정물 잘라 낸 띠 {b[2] - b[0]:.0f}px < {min_w:g} → 스프레더로 안 봄 "
                                    f"(상자 {[round(v) for v in box]}, 고정물 {list(q)}, 1분에 한 번만 남김)")
                    return None
        return b

    def _set(self, state, t, note=""):
        if state == self.state:
            self.pending = None
            return
        if state not in (self.LANDED, self.UNKNOWN):
            if self.pending is None or self.pending[0] != state:
                self.pending = (state, t)
                return
            if t - self.pending[1] < 0.5:
                return
        if state in self.HDS_ZONE | self.HEAD_CRUSH and self.state not in self.HDS_ZONE | self.HEAD_CRUSH:
            self.carry += 1
        logger.info(f"[YT] vision {self.name} {self.state} → {state} (차선 {self.lane}, {self.size}ft, "
                    f"s {self.s if self.s is None else round(self.s, 2)}){note}")
        self.state, self.since, self.pending = state, t, None
        if state != self.LANDED:
            self.land_since = None

    @staticmethod
    def _remember(store, lane_id, t, box):
        """차선마다 같은 자리(처음 본 자리와 IoU 0.5)에 보인 상자를 [처음 본 시각, 마지막 시각, 지금 상자, 처음 자리]로 기억."""
        old = store.get(lane_id)   # 처음 본 자리와 견줌(앞 프레임과 견주면 천천히 지나가는 것도 선 것으로 봄)
        keep = old is not None and calculate_iou(old[3], box) >= 0.5
        store[lane_id] = [old[0] if keep else t, t, list(box), old[3] if keep else list(box)]

    def _head_speed(self, lane_id, t, a):
        """그 차선 헤드 가운데가 최근 1초 동안 a축(차선 방향)으로 움직인 속도(px/s). 0.3초 넘게 쌓이지 않았으면 0."""
        q = [x for x in self.head_hist.get(lane_id, ()) if t - x[0] <= 1.0]
        if len(q) < 2 or q[-1][0] - q[0][0] < 0.3:
            return 0.0
        return abs(q[-1][1 + a] - q[0][1 + a]) / (q[-1][0] - q[0][0])

    def _standing(self, store, lane_id, t):
        """지금(0.5초 안) 보이거나, 같은 자리에 2초 넘게 서 있다 head_memory_sec 안에 사라진 상자."""
        seen = store.get(lane_id)
        if seen is None:
            return None
        if t - seen[1] <= 0.5 or (seen[1] - seen[0] >= 2.0 and t - seen[1] <= float(self.cfg["head_memory_sec"])):
            return seen[2]
        return None

    def chain_hit(self, t, drop):
        """헤드압착 셈 이어 세기(12/11 사용자): 판정기로 가는 셈(격자 단계로 거른 뒤 vision_hit)이 vision_hit_gap_sec 이하로 끊겼다
        다시 맞으면 처음 시작부터 셈(끊긴 동안도 시간에 넣음). 0이면 끔(지금과 같음).
        12/11 3-2 16:05 시험은 셈이 1.3초 끊겨 알람이 3초 늦었고, 12/09 226 14:13 시험은 겹침이 0.5 언저리를 오가 여러 번 처음부터 다시 셈."""
        gap = float(self.cfg.get("vision_hit_gap_sec") or 0)
        hit = drop.get("vision_hit")
        if hit is None:
            if self.chain is not None and t - self.chain[1] > gap:
                self.chain = None
            return
        start = t - float(hit["sec"])
        if self.chain is None or start - self.chain[1] > gap:
            self.chain = [start, t]
        self.chain[1] = t
        hit["sec"] = t - self.chain[0]

    def _held_base(self, lane_id, t):
        """짐에 가려 head_memory_sec 넘게 못 본 선 샤시·컨테이너라도, 지금(0.5초 안) 보이는 그 차선 헤드가 그 앞 끝에 붙어 있으면
        (가로 겹침 헤드 폭 절반 이상, 앞 끝과 틈이 헤드 길이 이하) 차가 그대로 선 것이라 그 자리를 계속 씀. 차가 움직이면 헤드가 떨어져 끝남.
        12/11 3-2 헤드압착 시험: 15:58 짐이 헤드 위에 13초 떠 있는 사이 샤시 기억이 끝나 기준이 배운 착지 자리로 바뀌어 미탐,
        16:05는 기억이 끝나기 0.53초 전에 알람. 감시 유닛 chassis_box는 옛 자리가 남아 있어(16:05 유닛 438) 쓰지 않음."""
        seen, h = self.bases.get(lane_id), self.heads.get(lane_id)
        if seen is None or h is None or seen[1] - seen[0] < 2.0 or t - h[1] > 0.5:
            return None
        base, head = seen[2], h[2]
        a = 1 if base[3] - base[1] >= base[2] - base[0] else 0   # 차선 방향 축(세로 차선이면 y)
        o = 1 - a
        if min(base[o + 2], head[o + 2]) - max(base[o], head[o]) < 0.5 * (head[o + 2] - head[o]):
            return None
        gap = base[a] - head[a + 2] if _yt_center(head)[a] < _yt_center(base)[a] else head[a] - base[a + 2]
        return base if -0.5 * (head[a + 2] - head[a]) <= gap <= head[a + 2] - head[a] else None

    def _rear_head(self, head, base, a, lane_id):
        """작업 YT 뒤에 서서 기다리는 다른 YT의 헤드: 차선에 선 샤시·컨테이너(base, 못 보면 배운 40ft 착지 자리)와 차선 방향 틈이
        좁은 폭보다 넓고, 아는 진행 방향(dirs) 모두에서 base 뒤쪽. 운전자 하차 구역에만 안 씀(헤드압착은 그대로 봄).
        1호기 12/21 08:26:28·09:14:20(PAC-214): 작업 YT 헤드는 화면 위 밖인데 뒤에 선 YT 헤드로 하차 구역이 생겨 기다리던 지상 작업자가
        울림(틈 158·186px, 폭 69~96px). 같은 YT 헤드와 짐 틈은 폭의 0.4~0.9배(_yt_groups). 착지 순간 짐에 가려 선 상자 기억이 끊기면
        착지 자리로 봄(안 그러면 09:14:30에 다시 울림)."""
        dirs = self.dirs.get(lane_id) or set()
        if base is None or not dirs:
            return False
        o = 1 - a
        hc, bc = _yt_center(head)[a], _yt_center(base)[a]
        gap = head[a] - base[a + 2] if hc > bc else base[a] - head[a + 2]
        return gap > min(head[o + 2] - head[o], base[o + 2] - base[o]) and all((hc - bc) * d < 0 for d in dirs)

    def rear_unit(self, box):
        """box(헤드나 샤시)가 작업 YT 뒤에서 기다리는 다른 YT의 것인지(_rear_head, 이번 프레임 work_base 기준). 12/21 사용자: 뒤 YT는 앞길
        구역만, 하차 구역은 작업 YT에만."""
        return self.work_base is not None and self._rear_head(box, *self.work_base)

    def update(self, t, spreaders, containers, heads, frame_size, bases=()):
        cfg = self.cfg
        cands = [(o.score, self._clean(o.box), o.name) for o in spreaders]
        cands = [c for c in cands if c[1] is not None]
        if cands:
            score, box, name = max(cands, key=lambda c: c[0])
            self.kinds.append((t, name in TOPDOWN_GRAB, float(score)))
            while self.kinds and t - self.kinds[0][0] > float(cfg.get("grab_vote_sec") or 0):
                self.kinds.popleft()
            if name in TOPDOWN_GRAB:
                self.grab_model, self.grab_at, self.grab_size = True, t, TOPDOWN_GRAB[name]
            else:
                self.empty_at = t
            w, h = box[2] - box[0], box[3] - box[1]
            self.hist.append((t, *_yt_center(box), max(w, h), max(w, h) / max(min(w, h), 1e-6), box))
            self.view_at = t if self.last_sp is None or t - self.last_sp > 3.0 else self.view_at
            self.last_sp = t
        while self.hist and t - self.hist[0][0] > 3.0:
            self.hist.popleft()
        # 차선 띠(폭의 절반씩 넓힘) 안에 가운데가 든 헤드·샤시를 차선마다 기억(헤드는 넓히기 전 띠와도 겹쳐야 함. 같은 자리 IoU 0.5면 처음 본 시각 유지). 점수 vision_head_score 미만은
        # 안 씀(12/09 216 09:56: 컨테이너 앞 끝을 0.25~0.40 헤드로 잡아 정상 하역에 헤드압착, 실제 헤드는 0.8대).
        for store, objs in ((self.heads, [h for h in heads if h.score >= float(cfg["vision_head_score"])]),
                            (self.bases, [b for b in bases if b.score >= 0.4])):
            for o in objs:
                cx = _yt_center(o.box)[0]
                for ln in self.lanes:
                    x1, x2 = ln["x_band"]
                    # 헤드는 차선 띠(넓히기 전)와 겹쳐야 함: 1호기 216 12/20 21:18~21:36 차선 옆 바닥 노란 쉘터(작업자 대피소, x 772~846, 띠 866~)를
                    # 헤드로 잡아(0.49~0.84) 하차 구역이 생김. 12/18~21 탑 4대 헤드 검출 중 띠와 안 겹친 것은 서 있는 물체뿐(달린 헤드 0)
                    if x1 - 0.5 * (x2 - x1) <= cx <= x2 + 0.5 * (x2 - x1) and (store is self.bases or x1 < o.box[2] and o.box[0] < x2):
                        self._remember(store, ln["id"], t, o.box)
        for lid, h in self.heads.items():   # 차선 헤드 가운데의 최근 1.5초(_head_speed)
            if h[1] == t:
                q = self.head_hist.setdefault(lid, deque())
                q.append((t, *_yt_center(h[2])))
                while t - q[0][0] > 1.5:
                    q.popleft()
        if self.last_sp is None or t - self.last_sp > float(cfg["vision_lost_sec"]) or not self.hist:
            self.lane = self.size = self.s = None
            self._set(self.UNKNOWN, t, " 스프레더 안 보임")
            return self._drop(t, frame_size)
        now = [x for x in self.hist if t - x[0] <= 1.0] or [self.hist[-1]]
        cx, cy, L, asp = (float(np.median([x[i] for x in now])) for i in (1, 2, 3, 4))
        box = now[-1][5]
        if any(calculate_iou(box, p) >= 0.6 for p in self.parking):
            self.lane = self.size = self.s = None
            self._set(self.HIGH, t, " 세워 두는 자리")
            return self._drop(t, frame_size)
        best = None
        grab = self.grab_state(t)
        for ln in self.lanes:
            d = ln["descent"]
            for size, L0 in ln["L0"].items():
                if grab and self.grab_size in ln["L0"] and size != self.grab_size:
                    continue   # 짐 크기를 알면 그 크기 착지 자리만(상자 모양으로 20/40 짐작하지 않음)
                s = L / float(L0)
                if not 0.85 <= s <= float(d.get("s_max", 1.6)) + 0.1:
                    continue
                land, g = ln["landing"][size], ln["sp_to_ground"][size]
                ex = (land[0] + land[2]) / 2.0 - g["dx"] + d["bx"] * (s - 1)
                ey = (land[1] + land[3]) / 2.0 - g["dy"] + d["by"] * (s - 1)
                # 차선을 가로지르는 쪽은 좁게(내려오는 길 오차 p90 + 5%), 차선 따라는 착지 길이 절반까지: YT가 차선 어디에 서느냐로
                # 착지 자리가 차선 방향으로 달라지고, 그 비켜 온 값이 예상 착지 자리(헤드압착)에 들어감
                vertical = land[3] - land[1] >= land[2] - land[0]
                cross, along = (abs(cx - ex), abs(cy - ey)) if vertical else (abs(cy - ey), abs(cx - ex))
                tol = max(0.15 * L0, float(d.get("res_p90", 0.0)) + 0.05 * L0)
                a0 = float((ln.get("aspect") or {}).get(size) or asp)
                score = cross / L0 + 0.3 * along / L0 + abs(asp - a0) / a0
                ok = cross <= tol
                if not ok and ln.get("f_cross") is not None:
                    # (f_cross) 높이 밀림을 지도 bx가 덜 잡은 만큼: bx(가로 차선이면 by)가 미는 쪽으로만 허용을 넓힘
                    off, push = ((cx - ex), d["bx"]) if vertical else ((cy - ey), d["by"])
                    ok = off * push > 0 and cross <= tol + float(cfg.get("vision_cross_tol_per_s", 2.5)) * max(0.0, s - 1.0) * L0
                if ok and along <= 0.5 * L0 and (best is None or score < best[0]):
                    best = (score, ln, size, s, cx - ex, cy - ey)
        if any(_yt_point_in_box(_yt_center(c.box), box) for c in containers) or grab:
            self.loaded_at = t
        loaded = self.loaded_at is not None and t - self.loaded_at <= 3.0
        if best is None:
            self.lane = self.size = self.s = None
            self._set(self.CARRY_HIGH if loaded else self.HIGH, t)
            return self._drop(t, frame_size)
        _, ln, size, s, ox, oy = best
        self.lane, self.size, self.s = ln["id"], size, s
        land, L0 = ln["landing"][size], float(ln["L0"][size])
        self.cross_ratio = abs(ox if land[3] - land[1] >= land[2] - land[0] else oy) / max(
            0.15 * L0, float(ln["descent"].get("res_p90", 0.0)) + 0.05 * L0)   # 차선 잡기의 tol과 같은 식
        land = ln["landing"][size]
        self.f_box = [land[0] + ox, land[1] + oy, land[2] + ox, land[3] + oy]
        if ln.get("f_cross") is not None:
            # 차선 가로 방향은 그 차선 착지 자리에 고정(YT는 차선 안에 서고, 높은 스프레더는 원근 때문에 가로로 밀려 보임). 차선 따라는 위 그대로
            a = 0 if land[3] - land[1] >= land[2] - land[0] else 1
            dc = float(ln["f_cross"]) - (self.f_box[a] + self.f_box[a + 2]) / 2.0
            self.f_box[a] += dc
            self.f_box[a + 2] += dc
        old = [x for x in self.hist if 1.5 <= t - x[0] <= 2.5]
        rate = ((L - float(np.median([x[3] for x in old]))) / float(ln["L0"][size]) / 2.0) if old else 0.0
        if self.state == self.LANDED and rate > 0.02:
            if grab is not None:   # 짐 상태를 알면 그대로: 짐 집은 채 올라감 = 선적, 빈 스프레더 = 양하 뒤
                self._set(self.LOAD_LIFT if grab else self.AFTER_DISCHARGE, t, " 짐 상태로 가름")
            else:
                stays = any(calculate_iou(c.box, land) >= 0.5 for c in containers)
                self._set(self.AFTER_DISCHARGE if stays else self.LOAD_LIFT, t)
        elif self.state in (self.LOAD_LIFT, self.AFTER_DISCHARGE) and s <= 1.3:
            # 착지 자리에서 올라가는 중: 1.3 넘거나 차선을 벗어날 때까지 유지. 올라가기 시작한 순간 컨테이너가 스프레더에 가려
            # 선적으로 봤어도 3초 안에 착지 자리에 컨테이너가 보이면 하역 뒤로 고침(12/09 216 09:25). 짐 상태를 알면 그것을 따름
            if grab is not None:
                self._set(self.LOAD_LIFT if grab else self.AFTER_DISCHARGE, t, " 짐 상태로 가름")
            elif (self.state == self.LOAD_LIFT and t - (self.since or t) <= 3.0
                    and any(calculate_iou(c.box, land) >= 0.4 or calculate_iou(c.box, self.f_box) >= 0.4 for c in containers)):
                self._set(self.AFTER_DISCHARGE, t, " 착지 자리에 컨테이너가 남음")
        elif abs(s - 1.0) <= 0.08 and abs(rate) <= 0.015:
            self.land_since = self.land_since if self.land_since is not None else t
            if t - self.land_since >= 1.5:
                self._set(self.LANDED, t)
        elif rate < -0.02:
            self._set(self.DISCHARGE_DOWN if loaded else self.EMPTY_DOWN, t)
        elif s > 1.3:
            self._set(self.CARRY_HIGH if loaded else self.HIGH, t)
        elif self.state not in (self.DISCHARGE_DOWN, self.EMPTY_DOWN, self.LANDED):
            self._set(self.EMPTY_HOVER, t)
        if abs(s - 1.0) > 0.08:
            self.land_since = None
        return self._drop(t, frame_size)

    def grab_state(self, t):
        """짐 상태: True 짐 집은 스프레더, False 빈 스프레더, None 모름(9클래스 모델이거나 1초 안에 스프레더 종류를 못 봄).
        마지막에 본 것이 든 것이면 바로 True(grab_vote_rise_now), 빈 것이면 grab_vote_sec 동안 더 많이 잡힌 쪽(내려놓는 중 든/빈
        튐을 누름). grab_vote_sec 0이면 예전처럼 1초 안에 더 나중에 본 쪽."""
        if not (self.grab_model or TOPDOWN_HAS_GRAB):
            return None
        g = self.grab_at if self.grab_at is not None and t - self.grab_at <= 1.0 else None
        e = self.empty_at if self.empty_at is not None and t - self.empty_at <= 1.0 else None
        if g is None and e is None:
            return None
        if self.cfg.get("grab_vote_rise_now", True) and g is not None and (e is None or g >= e):
            return True   # 든 것은 보는 즉시(든 → 빈만 다수결)
        if float(self.cfg.get("grab_vote_sec") or 0) > 0 and self.kinds:
            w = (lambda k: k[2]) if self.cfg.get("grab_vote_score") else (lambda k: 1.0)
            d = sum(w(k) if k[1] else -w(k) for k in self.kinds if t - k[0] <= float(self.cfg["grab_vote_sec"]))
            if d:
                return d > 0
        return g is not None and (e is None or g >= e)

    def surely_empty(self, t):
        """빈 스프레더가 확실함: 3초 안에 빈 SPREADER를 봤고 YT_LANE_ACTIVE_SEC 동안 들기 상자가 한 번도 없음. 화면 밖에
        있던 시간은 근거가 아니라 5초 넘게 이어서 보였을 때만(236 12/13 21:34). 20ft 들기를 가끔 빈 SPREADER로
        잡아서 grab False 한 번으로는 못 믿음. 들기 종류를 못 내는 9클래스 모델은 늘 거짓."""
        return bool((self.grab_model or TOPDOWN_HAS_GRAB) and self.empty_at is not None and t - self.empty_at <= 3.0 and t - self.view_at >= 5.0
                    and (self.grab_at is None or t - self.grab_at > YT_LANE_ACTIVE_SEC))

    def no_crush_empty(self, t):
        """빈 스프레더라 헤드압착을 안 셈(vision_empty_no_crush, 12/22 사용자). 빈 = surely_empty. 지금 상태 이름(EMPTY_DOWN·EMPTY_HOVER)으로
        정하면 든 스프레더도 낮게 떠 있으면 EMPTY_HOVER라 현장 시험 알람을 지움(12/22 비교: 236 15:57 11건 모두 없어지고 16:05는 29초,
        216 14:26은 20초 늦음. surely_empty는 현장 시험 50건 중 0건 지움)"""
        return bool(self.cfg.get("vision_empty_no_crush")) and self.surely_empty(t)

    def _high_hold(self, t):
        """높이 매달려만 있어 헤드압착을 안 셈(vision_high_s·vision_high_fall, 12/22 사용자 FH 안): s가 vision_high_s 넘고 최근 30초 가장
        높던 s보다 vision_high_fall 넘게 낮아지지 않음. 이미 세는 중(hit_since)이면 끊길 때까지 다시 안 봄"""
        h = self.s_long
        if self.s is not None and (not h or h[-1][0] != t):
            h.append((t, self.s))
        while h and t - h[0][0] > 30.0:
            h.popleft()
        top, fall = self.cfg.get("vision_high_s"), self.cfg.get("vision_high_fall")
        if not top or not fall or self.hit_since is not None:   # 0·null이면 끔(0을 문턱으로 쓰면 모든 높이가 높음이 됨)
            return False
        if self.s is None:
            return True
        return self.s > float(top) and max(v for _, v in h) - self.s <= float(fall)

    def _edge_hold(self, t, width):
        """화면 좌우 끝에 걸린 채 안쪽으로 들어오지 않는 든 스프레더라 헤드압착을 안 셈(vision_edge_in_px, 12/24 사용자 "끝에 걸린 컨테이너는
        안쪽으로 들어올 때만"): 마지막으로 본 스프레더가 든 것이고 상자가 좌우 끝(4px)에 닿았는데, 안쪽 끝이 최근 1.5초 가장 바깥이던 자리보다
        이 px만큼 안으로 오지 않음. 236 12/11 멈춘 조각의 흔들림은 1.5초에 6.9px 이하, 들어오는 스프레더는 초당 11px 이상"""
        need = float(self.cfg.get("vision_edge_in_px") or 0)
        if need <= 0 or not self.hist or self.grab_at is None or (self.empty_at is not None and self.empty_at > self.grab_at):
            return False
        b = self.hist[-1][5]
        if b[2] >= width - 4:
            k, sg = 0, -1.0   # 오른쪽 끝: 안쪽 끝은 x1, 줄면 들어옴
        elif b[0] <= 4:
            k, sg = 2, 1.0
        else:
            return False
        past = [sg * x[5][k] for x in self.hist if t - x[0] <= 1.5] + [sg * b[k]]   # 마지막 상자가 창보다 오래됐으면 이동 0
        hold = sg * b[k] - min(past) < need
        if hold and not getattr(self, "edge_logged", False):   # 현장에서 규칙이 걸렸는지 보도록 처음 한 번만 남김
            self.edge_logged = True
            logger.info(f"[YT] vision {self.name} 화면 끝에 걸린 든 스프레더가 안으로 안 들어와 헤드압착을 안 셈"
                        f"(vision_edge_in_px {need:g}, 상자 x {b[0]:.0f}~{b[2]:.0f}). 이 로그는 처음 한 번만 남김")
        return hold

    def _descending(self, t, ln):
        """스프레더가 실제로 내려오는 중인지: 최근 4초 중 가장 높던 s보다 pass_chassis_desc_drop 넘게 낮고, 그때부터 차선 쪽 끝이
        차선 쪽으로 같이 움직였음(pass_chassis_desc_move). 지도 값이 없거나 원근 이동이 없는 차선은 s만 봅니다."""
        cfg = self.cfg
        while self.s_hist and t - self.s_hist[0][0] > 4.0:
            self.s_hist.popleft()
        if self.s is None or ln is None:
            return False
        land = next(iter(ln["landing"].values()))
        o, b = (0, "bx") if land[3] - land[1] >= land[2] - land[0] else (1, "by")   # 차선을 가로지르는 축
        boxes = [x[5] for x in self.hist if t - x[0] <= 1.0] or [self.hist[-1][5]]
        ends = [float(np.median([q[k] for q in boxes])) for k in (o, o + 2)]
        self.s_hist.append((t, self.s, ends))
        _, s0, ends0 = max(self.s_hist, key=lambda x: x[1])
        fall, need = s0 - self.s, float(cfg.get("pass_chassis_desc_move") or 0)
        if fall <= float(cfg.get("pass_chassis_desc_drop") or 0):
            return False
        slope, aspect = float(ln["descent"].get(b) or 0.0), (ln.get("aspect") or {}).get(self.size)
        per_s = abs(slope) - float(ln["L0"][self.size]) / float(aspect) / 2.0 if aspect else 0.0   # s 1당 차선 쪽 끝 이동
        if need <= 0 or per_s <= 0:
            return True
        # slope > 0: 높을수록 오른쪽(아래)으로 밀려 보임 → 내려오면 왼쪽(위) 끝이 왼쪽(위)으로
        moved = ends0[0] - ends[0] if slope > 0 else ends[1] - ends0[1]
        return moved >= need * per_s * min(fall, 0.4)

    def _drop(self, t, frame_size):
        cfg = self.cfg
        ln = next((x for x in self.lanes if x["id"] == self.lane), None)
        f = self.f_box if ln is not None else None
        hds_open = ln is not None and self.state in self.HDS_ZONE
        zone, hit, driver, chassis, axis = None, None, [], None, None
        self.work_base = None
        if ln is not None:
            chassis = ln["landing"].get("40") or next(iter(ln["landing"].values()))
            axis = "y" if chassis[3] - chassis[1] >= chassis[2] - chassis[0] else "x"
            length = max(chassis[2] - chassis[0], chassis[3] - chassis[1])
            zone = yt_danger_zone(chassis, axis, yt_vision_zone_ratio(cfg, ln.get("lane_px"), length), length, f,
                                  float(cfg.get("hds_landing_margin_l", 0.15)))
            # 헤드: 지금 보이거나 같은 자리에 2초 넘게 선(정차한 YT) 것만(12/09 216 09:56: 들어오며 지나간 헤드를 기억해 오알람).
            # 기준 자리 R: 그 차선에 선 샤시·컨테이너, 없으면 배운 착지 상자. 예상 착지 자리 F가 R보다 헤드 쪽으로 착지 길이 ×
            # vision_min_shift 넘게 나가고 헤드와 vision_min_ioa 넘게 겹칠 때만 셈. 겹침만 보면 원근으로 샤시 끝에 걸쳐 잡힌 헤드가
            # 정상 하역에서도 F 안에 들어감(12/09 236 09:03 샤시 위 끝 헤드 상자 겹침 0.98, 216 차선 아래 헤드 0.4).
            # 헤드를 못 보면(vision_nohead_chassis): 그 차선에 선 온 샤시(반 길이 물체 제외)의 헤드 쪽 끝(dirs, 모르면 lane_dir)으로 나간 거리만 봄.
            head = self._standing(self.heads, ln["id"], t)
            standing = self._standing(self.bases, ln["id"], t) or self._held_base(ln["id"], t)
            base = standing or (ln["landing"].get(self.size) or chassis)
            a = 1 if axis == "y" else 0
            self.work_base = (standing or chassis, a, ln["id"])
            driver = [head] if head is not None and not self.rear_unit(head) else []
            shift, ioa = 0.0, 0.0
            L0 = float(ln["L0"].get(self.size) or next(iter(ln["L0"].values())))
            hs = float(cfg.get("vision_head_stand_sec") or 0)
            if head is not None and hs > 0 and self.heads[ln["id"]][1] - self.heads[ln["id"]][0] < hs:
                head_ok = False   # 들어오며 지나가는 헤드(같은 자리에 아직 hs초 안 됨): 짐 아래로 달려 들어오는 YT는 YT 통과로 셈
            elif head is not None:
                shift = (base[a] - f[a]) if _yt_center(head)[a] < _yt_center(base)[a] else (f[a + 2] - base[a + 2])
                ioa = _yt_intersection(head, f) / max(_yt_box_area(head), 1e-6)
                head_ok = ioa >= float(cfg["vision_min_ioa"])
            else:
                side = self.dirs.get(ln["id"]) or {int(cfg.get("lane_dir") or 0)} - {0}   # 12/20: 설정은 위인데 1·3호기 YT는 대부분 아래로 들어옴
                head_ok = ((bool(cfg.get("vision_nohead_chassis")) or ln["id"] in self.nohead) and side and standing is not None and f is not None
                           and standing[a + 2] - standing[a] >= float(cfg["vision_nohead_full_ratio"]) * length)
                if head_ok:
                    shift = max((standing[a] - f[a]) if d < 0 else (f[a + 2] - standing[a + 2]) for d in side)
            counting = self.state in self.HIT_COUNT or (self.state == self.CARRY_HIGH and cfg.get("vision_hit_carry_high")
                                                           and (self.flow_on or not self.surely_empty(t)))   # 246 12/20 08:37. 양하작업 중이면 든 것을 빈 것으로 잘못 봐도 셈(vision_empty_no_crush가 켜져 있으면 surely_empty는 이 예외 없이 안 셈, 12/22)
            # 넓힌 가로 허용으로만 차선에 붙은 스프레더(cross_ratio > 1) 아래로 헤드가 차선 따라 움직이는 중이면 세지 않음: 옆에서 컨테이너를 든 채
            # 기다리는데 YT가 들어와 서는 중(236 12/20 19:44:57, 9.2px/s). 현장 시험·합성 알람은 0.8px/s 이하(12/22 사용자 안 A)
            vmove = float(cfg.get("vision_head_move_px_s") or 0)
            moving = (vmove > 0 and head is not None and self.cross_ratio > 1.0 and t - self.heads[ln["id"]][1] <= 0.5
                      and self._head_speed(ln["id"], t, a) > vmove)
            high = self._high_hold(t)   # 높이 매달려만 있음(12/22 FH)
            if (counting and head_ok and not self.no_crush_empty(t) and not moving and not high and not self._edge_hold(t, frame_size[0])
                    and shift >= float(cfg["vision_min_shift"]) * L0):
                self.hit_since = self.hit_since if self.hit_since is not None else t
                hit = {"sec": t - self.hit_since, "box": list(f), "head_box": head, "ioa": round(ioa, 3),
                       "shift_px": round(shift, 1), "base_box": [round(v, 1) for v in base],
                       "reason": "head_under_load" if head is not None else "head_unseen_chassis"}
            else:
                self.hit_since = None
        else:
            self.hit_since = None
        desc = self._descending(t, ln)
        return {"open": ln is not None and self.state in self.HEAD_CRUSH,
                "kind": "carry" if self.state in (self.DISCHARGE_DOWN, self.LOAD_LIFT, self.CARRY_HIGH) else "loading",
                "box": f, "hds_zone": zone, "hds_open": hds_open, "carry": self.carry,
                "size": f"{self.size}ft" if self.size else None, "hold_sec": float(cfg["deviation_hold_sec"]),
                "min_ioa": float(cfg["vision_min_ioa"]), "overhang_px": 0.0,
                "T": None, "H": None, "lock_H": None, "spreader_length": self.size, "twin": False, "approach": None,
                "lane_t": None, "t_drop": None, "lane": self.lane,
                # 사람 진입 판정기가 자기 폭(hds_side_lanes·lane_px, 없으면 danger_zone_width_ratio)으로 구역을 다시 그릴 때 쓰는 차선 값
                "lane_box": chassis, "lane_axis": axis, "lane_px": None if ln is None else ln.get("lane_px"),
                "lane_len": None if chassis is None else max(chassis[2] - chassis[0], chassis[3] - chassis[1]),
                "vision": {"state": self.state, "s": None if self.s is None else round(self.s, 3), "lane": self.lane,
                           "size": self.size, "since": self.since, "grab": self.grab_state(t), "desc": desc,
                           "cross_ratio": None if self.s is None else round(self.cross_ratio, 2),
                           "no_crush": ln is not None and self.no_crush_empty(t)},
                "vision_hit": hit, "driver_heads": driver}


# 차선에 YT가 있다고 보는 시간(grid_op_from_yt): 컨테이너 바로 아래 YT는 1.5~2초 안 잡혀서 넉넉히 둠
YT_LANE_ACTIVE_SEC = 10.0


class YTGridZones:
    """영상 크레인 상태(VisionCraneState)의 HDS·헤드압착 구역과 켜는 시점을 카메라별 20×20 격자 칸으로 정합니다
    (12/09 사용자 설계 "차선 구분선 기준 격자 맵, 10x20", 판독 반영. 12/10 사용자 "20×20"). 격자는 바닥 흰 점선 11줄(카메라별
    vision_grid) 사이 10칸을 grid_col_split(기본 2)개씩 나눈 20열(반 칸) × 화면 20행.
    - 켜는 시점(단계): idle → approach(스프레더가 작업 차선에 0.5초 넘게 잡힘, 상태 이름이 HIGH여도) → landed → rise → idle.
      HDS는 approach·landed 동안 켜고(작업 종류와 관계없이, 영상으로는 선적을 못 가림), 빈 샤시로 양하가 확인되지 않은 사이클은
      컨테이너를 들고 올라가는 동안(LOAD_LIFT)도 켭니다. 헤드압착은 approach 동안과 양하 착지 동안. 빈 스프레더가 올라가기 시작하면 끕니다.
    - 작업구역 W = 실제 작업 차선 2열(± grid_work_lane_pad_cols, 12/22 현장 요청으로 0) × 예상 착지 상자 F(1초 가운데값) 행, 옆 위험구역 D = W 열 ± grid_side_cols,
      행 ± grid_side_rows. 차 진행 차로 T = 최근 2초에 1행 넘게 차선 방향으로 달린 YT가 실제로 선 차선(점선 한 칸 = 2열, 상자가
      비스듬히 넓게 잡혀도) × 지금 차 앞쪽 끝(헤드)부터 진행 방향 화면 끝 행(사용자 "진행 방향 뒤쪽은 위험이 아님", 12/10 "헤드 앞부터,
      차선 2칸"). 운전자 하차 = 멈춘 채 실제로 본 헤드 자리(짐작 안 함, 화면 밖으로 달려 나간 헤드 안 씀)를
      옆 헤드 폭 × driver_zone_ratio, 앞뒤 헤드 길이 × driver_zone_len_ratio 키운 칸, HDS와 같은 때.
    - 카메라 밀림: grid_drift_check_sec마다 흰 점선 조각을 격자 열에 맞춰 재고, 3번 이어 grid_drift_min_px 넘게 밀리면 격자와 학습 지도를
      같은 값으로 옮깁니다(12/09 236 09:22:14 갠트리 이동 중 카메라가 17px 돌아감)."""

    RISE = ("AFTER_DISCHARGE", "LOAD_LIFT")
    DESC = ("EMPTY_HOVER", "EMPTY_DOWN", "DISCHARGE_DOWN")

    def __init__(self, grid, vision, cfg, name=""):
        # 실제 바닥 흰 점선 11줄(카메라 밀림 확인은 이 선으로). 열 경계는 점선 칸을 grid_col_split개씩 나눈 선(점선 + 가운데 선)
        self.dash_bounds = [{"x": float(b["x"]), "slope": float(b["slope"])} for b in grid["bounds"]]
        if len(self.dash_bounds) != 11:
            raise ValueError(f"vision_grid bounds {len(self.dash_bounds)}개(11개여야 함)")
        split = max(1, int(cfg.get("grid_col_split", 2) or 1))
        self.bounds = [{"x": a["x"] + (b["x"] - a["x"]) * k / split, "slope": a["slope"] + (b["slope"] - a["slope"]) * k / split}
                       for a, b in zip(self.dash_bounds, self.dash_bounds[1:]) for k in range(split)] + [self.dash_bounds[-1]]
        self.ncols = len(self.bounds) - 1
        self.split = split
        # 차선 목록(12/10 사용자 "PLC 방식도 그리드에 맞춰"): 차선마다 점선 번호 쌍 [시작, 끝](차선 = 점선 2칸). 226은 차선 사이에 빈 칸이
        # 있어 카메라마다 적음. PLC 방식 작업 칸(점선 한 칸)을 이 차선 열 안에서 고릅니다(없으면 F가 놓인 점선 한 칸).
        self.lanes = [(int(a), int(b)) for a, b in (grid.get("lanes") or []) if 0 <= int(a) < int(b) <= 10]
        self.ref_w, self.ref_h = float(grid.get("ref_w", 1280)), float(grid.get("ref_h", 720))
        self.rows, self.flip = int(grid.get("rows", 20)), bool(grid.get("flip", False))
        self.offset = float(grid.get("offset_px", 0.0))   # ref px, 카메라 밀림을 더함
        self.vision, self.cfg, self.name = vision, cfg, name
        # 높은 물체가 화면에서 밀리는 쪽(+1 오른쪽, -1 왼쪽, 0 모름): 착지 스프레더 → 컨테이너 dx(vision_map sp_to_ground)의 반대 부호.
        # 12/10 216·236 오른쪽, 226·246 왼쪽(236은 헤드가 빈 샤시보다 오른쪽 끝이 +29px로 같은 쪽)
        dxs = [float(g["dx"]) for ln in (getattr(vision, "lanes", None) or []) for g in (ln.get("sp_to_ground") or {}).values()
               if isinstance(g, dict) and g.get("dx") is not None]
        dx = float(np.median(dxs)) if dxs else 0.0
        self.lean = -1 if dx > 10 else (1 if dx < -10 else 0)
        self.W = self.H = None
        self.sx = self.sy = 1.0
        self.phase, self.op = "idle", None
        self.op_src = None                     # 작업 종류를 정한 근거: "grab"(짐 집은 스프레더, 작업별 켜는 시점) / "guess"(지금 규칙)
        self.lane_since = self.lost = self.approach_t = None
        self.empty_t, self.pres = {}, {}       # 차선 id → 빈 샤시를 마지막으로 본 시각 / (t, 착지 자리에 선 컨테이너 있음) 3초
        self.trk = defaultdict(deque)          # 추적 번호 → (t, cx, cy, 상자) 2초
        self.moving, self.seen = {}, {}        # 추적 번호 → (달린 시각, 1초 가운데 상자, 방향) / (본 시각, 상자, 클래스 이름)
        self.hpath = {}                        # 헤드 추적 번호 → [처음 y, 마지막 y, 마지막 상자, 마지막 시각, 마지막 속도 px/초]
        self.head_mem = None                   # (시각, 상자, 진행 방향): 이번 작업 YT의 멈춘 채 실제로 본 헤드
        self.head_gone = 0.0                   # 기억 자리에서 출발해 나간 헤드를 마지막으로 본 시각: 그보다 먼저 본 헤드로는 기억을 다시 안 세움
        self.votes = deque(maxlen=20)          # 작업 칸을 달린 YT 방향(+1 아래, -1 위)
        self.fh = deque()                      # (t, F) 1초
        self.view = None
        self.plc_logged = None                 # PLC 방식 위험구역 로그를 마지막으로 남긴 (켬, 구역 칸, 하차 칸)
        self.drift_t, self.drift_hits = None, []
        self.ytlog, self.yt_last = {}, {}      # (grid_op_from_yt) 차선 id → (t, 실은 것 "LOAD"/"DISCHARGE") 기록 / YT를 마지막으로 본 시각
        self.half_t = {}                       # (grid_op_from_yt) 차선 id → 반 샤시(YT_CHASSIS_HALF, 20ft 하나 더 실을 자리)를 마지막으로 본 시각
        self.flow = None                       # 양하작업 [차선 id, 시작 시각]
        self.sure_t = -1e9                     # 양하작업을 켠 스프레더가 진짜로 확인된 마지막 시각(아래 zones wait)
        self.fwd = {}                          # 추적 번호 → (상자, 방향): 앞으로 달리는 YT(양하작업 해제)
        # (grid_entry_state) 차선 id → 차량진입 상태 / 추적 번호 → 처음·마지막 상자·2초 기록 / (차선, 클래스 이름) → 가운데 기록(섬)
        self.entry, self.etrk, self.estill = {}, {}, {}
        self.t_start = self.wl = None          # 처음 판정 시각 / 마지막 작업 차선(스프레더가 고른 차선)
        self.flow_note = None                  # 마지막 양하작업 해제 (시각, 까닭) 화면 표시
        # (grid_entry_state) 이 차선 작업에서 들기 상자를 봄 / 착지를 봄 / 착지 뒤 빈 스프레더를 처음 본 시각 / 내려놓은 차선(떠날 때까지 구역 끔)
        self.grab_seen, self.flow_land, self.empty_since, self.put_lane, self.put_prev = False, False, None, None, None
        self.job_done = False                  # (grid_entry_state) 내려놓아 작업이 끝남: 다음 들기 상자·차량진입이 바뀔 때까지 선 YT 차로 안 그림
        self.grab_high, self.low_empty = None, None   # (flow_start_high_s) 지금 든 짐을 높은 곳·차선 밖·나타날 때부터 들고 있었음 / 빈 스프레더를 마지막으로 본 시각
        # (vision_release_on_empty) 이번 양하작업에 착지를 봄 / 그 뒤 빈 스프레더를 처음 본 시각 / 스프레더가 안 보이기 시작한 시각 / 그 해제 뒤 새 들기 상자를 기다리는 (차선, 차량진입 켠 시각)
        self.rel_land, self.rel_empty, self.rel_gone, self.rel_block = False, None, None, None
        self.plc_F = None                      # PLC 방식 이번 프레임 F(격자 차선 키의 _lane_land 높이)
        self.plc_wc = {}                       # PLC 방식 차선 키 → 마지막으로 정한 작업 칸 열(방식이 바뀔 때만 지움: YT가 가려져도, 다음 YT가 아직 안 보여도 그 열 유지)

    # ---------- 격자 ----------
    def _scale(self, frame_size):
        if frame_size and (float(frame_size[0]), float(frame_size[1])) != (self.W, self.H):
            self.W, self.H = float(frame_size[0]), float(frame_size[1])
            self.sx, self.sy = self.W / self.ref_w, self.H / self.ref_h

    def X(self, i, y):
        b = self.bounds[i]
        return self.sx * (b["x"] + self.offset + b["slope"] * (y / self.sy - self.ref_h / 2))

    def rh(self):
        return self.H / self.rows

    def cols_of(self, box):
        yc = (box[1] + box[3]) / 2.0
        hit = [i for i in range(self.ncols) if min(box[2], self.X(i + 1, yc)) - max(box[0], self.X(i, yc))
               >= (self.X(i + 1, yc) - self.X(i, yc)) / 3.0]
        return (min(hit), max(hit)) if hit else None

    def rows_of(self, box):
        rh = self.rh()
        hit = [r for r in range(self.rows) if min(box[3], (r + 1) * rh) - max(box[1], r * rh) >= rh / 3.0]
        return (min(hit), max(hit)) if hit else None

    def quad(self, c0, c1, r0, r1):
        y0, y1 = r0 * self.rh(), (r1 + 1) * self.rh()
        return [(self.X(c0, y0), y0), (self.X(c1 + 1, y0), y0), (self.X(c1 + 1, y1), y1), (self.X(c0, y1), y1)]

    def label(self, i):
        return self.ncols - 1 - i if self.flip else i

    def lane_dir(self):
        v = sum(self.votes)
        return (1 if v > 0 else -1) if abs(v) >= 2 else (int(self.cfg.get("lane_dir") or 0) or None)

    def work_dir(self, lid=None):
        """하차 구역이 쓸 진행 방향(+1 화면 아래가 앞, -1 위): 차선 lid(없으면 양하작업 차선, 그것도 없으면 마지막 작업 차선)에 차량진입이 켜져 방향이
        정해졌으면 그 방향(grid_entry_state, 그 YT가 들어온 화면 끝의 반대쪽이 앞), 아니면 lane_dir()(달린 YT 투표·설정값).
        투표·설정값만 쓰면 재시작 직후나 차선을 평소와 반대로 쓰는 작업에서 반대쪽 끝 헤드를 기억함(12/10 236 21:34, 12/16 사용자)."""
        if self.cfg.get("grid_op_from_yt") and self.cfg.get("grid_entry_state"):
            e = self.entry.get(lid if lid is not None else (self.flow[0] if self.flow is not None else self.wl)) or {}
            if e.get("on") and e.get("dir"):
                return e["dir"]
        return self.lane_dir()

    def _lane_land(self, lane_id=None):
        if isinstance(lane_id, str):
            # PLC 방식 차선 키 = 격자 차선 열 "c0-c1"(영상 지도 차선과 무관, 12/13 밤 사용자): 그 차선을 PLC F 행 높이로 덮는 상자
            (c0, c1), F = map(int, lane_id.split("-")), self.plc_F
            ym = (F[1] + F[3]) / 2.0
            return [self.X(c0, ym), F[1], self.X(c1 + 1, ym), F[3]]
        lanes = self.vision.lanes
        ln = next((x for x in lanes if x["id"] == lane_id), lanes[0] if lanes else None)
        return None if ln is None else (ln["landing"].get("40") or next(iter(ln["landing"].values())))

    def _band(self, box):
        """상자 가운데가 든 차선 id(x_band를 양쪽으로 폭 절반씩 넓힌 띠. VisionCraneState 샤시 기억과 같고, 헤드 기억은 넓히기 전 띠와 겹침도 따짐). 없으면 None."""
        cx = (box[0] + box[2]) / 2.0
        return next((ln["id"] for ln in self.vision.lanes if ln["x_band"][0] - 0.5 * (ln["x_band"][1] - ln["x_band"][0]) <= cx
                     <= ln["x_band"][1] + 0.5 * (ln["x_band"][1] - ln["x_band"][0])), None)

    def _foot(self, box):
        """바닥 발자국 점(가운데 x, 헤드 쪽 끝 y: plc_drop head_end가 top이면 위 끝, 아니면 아래 끝)."""
        return (box[0] + box[2]) / 2.0, box[1] if (self.cfg.get("plc_drop") or {}).get("head_end") == "top" else box[3]

    def _plc_work_cols(self, key):
        """PLC 방식 작업 칸 열(12/22 현장 요청: 작업 차선 2칸만. 12/13 밤~12/22는 "위험 차선은 좌우 2칸 더해 4칸"): 차선 key("c0-c1")의
        차량진입 YT(샤시, 없으면 헤드, 여럿이면 큰 상자)가 선 점선 한 칸(_lane_cell: 밀리지 않는 쪽 끝 기준, 그 차선 안으로 맞춤. YT를 못 봤을
        때의 _work_lane_cols와 같은 칸) ± grid_work_lane_pad_cols(기본 0. 1 이상이면 차선 밖이어도 더하고, 격자 끝이면 안쪽으로 밀어 폭 유지.
        설정 None은 여기서 0으로 본다(YT를 못 봤을 때 길은 차선 전체, 영상 길은 착지 상자가 걸친 열)). 12/22 전에는 상자 가운데 x(_foot)가 든 칸이라, 226 왼쪽 자리에서 왼쪽으로 기운 실린 컨테이너 상자가 옆 칸(0~1열)을 골라
        헤드만 보일 때(2~3열)와 오갔음. 그 YT가 지금 안 보이면 그 차선에서 마지막으로 정한 열(없으면 None)."""
        ks = [k for k in self.etrk.values() if k["lane"] == key]
        ks = [k for k in ks if k["kind"] == "chassis"] or ks
        if not ks:
            return self.plc_wc.get(key)
        c = self._lane_cell(max((k["box"] for k in ks), key=_yt_box_area), tuple(map(int, key.split("-"))))
        pad = int(self.cfg.get("grid_work_lane_pad_cols", 0) or 0)
        w = min(self.split + 2 * pad, self.ncols)
        c0 = min(max(0, c - pad), self.ncols - w)   # 옆 열이 격자 밖이면 안쪽으로 밀어 폭 유지(pad 0이면 늘 점선 한 칸)
        self.plc_wc[key] = (c0, c0 + w - 1)
        return self.plc_wc[key]

    def _band_plc(self, box):
        """PLC 방식의 _band(12/13 밤 사용자 "차선 그리드가 기울어져 있어 반듯한 상자로 하면 안 맞음"): 바닥 발자국 점(가운데 x, 헤드 쪽 끝 y,
        plc_drop head_end가 top이면 위 끝)이 그 y에서 기울어진 격자선 X(i, y)로 든 격자 차선(vision_grid lanes, 없으면 점선 한 칸)의
        열 "c0-c1" = PLC 방식 차선 키(영상 지도와 무관, _lane_land가 받음). 없으면 None. 영상 방식은 _band 그대로."""
        fx, fy = self._foot(box)
        spans = self.lanes or [(k, k + 1) for k in range(len(self.dash_bounds) - 1)]
        gl = next(((a * self.split, e * self.split - 1) for a, e in spans
                   if self.X(a * self.split, fy) <= fx <= self.X(e * self.split, fy)), None)
        return gl and f"{gl[0]}-{gl[1]}"

    def _yt_log(self, t, objects, hang, band=None):
        """(grid_op_from_yt) 차선 띠마다 YT(헤드·빈·반 샤시·매달리지 않은 컨테이너)를 본 시각과 실은 것을 기록: 띠 안(또는 띠 안 헤드와
        묶인, _yt_groups) 컨테이너가 있으면 LOAD, 아니면 빈·반 샤시가 있으면 DISCHARGE. 헤드만 보인 프레임은 본 시각만 남김."""
        cfg = self.cfg
        heads, empty, conts = set(cfg["head_classes"]), set(cfg["empty_chassis_classes"]), set(cfg["container_classes"])
        if TOPDOWN_HAS_GRAB or self.vision.grab_model:
            # 컨테이너 집은 스프레더 종류를 내는 모델이면 빈 SPREADER와 겹친 컨테이너는 IoU 0.4 넘게 포개질 때만 매달린 것(들기를 SPREADER로
            # 잘못 잡음), 아니면 YT에 실린 것(1-2 12/12 05:16 오탐: 떠 있는 빈 스프레더 아래 YT의 20ft 둘이 매달린 것으로 빠져 실은 것을
            # 몰라 지금 규칙으로 켬, 그때 IoU 0.27 이하). GRAB_* 상자와 겹친 컨테이너는 그대로 매달린 것
            sps = [(o.box, o.name in TOPDOWN_GRAB) for o in objects if o.name in yt_spreader_names(cfg)]
            hang = lambda b: any(_yt_intersection(b, sp) / max(_yt_box_area(b), 1e-6) >= 0.3 and (g or calculate_iou(b, sp) >= 0.4)
                                 for sp, g in sps)
        yts = {int(o.tid): o for o in objects if o.name in heads | empty or (o.name in conts and not hang(o.box))}
        lanes = {}
        groups = self._yt_groups({k: (o.name in heads, list(o.box)) for k, o in yts.items()})
        for k, o in yts.items():
            lanes.setdefault((band or self._band)(o.box), []).extend([o.name] + [yts[x].name for x in groups.get(k, [])])
        lanes.pop(None, None)
        for lid, names in lanes.items():
            self.yt_last[lid] = t
            if "YT_CHASSIS_HALF" in names:
                self.half_t[lid] = t
            kind = "LOAD" if conts & set(names) else ("DISCHARGE" if empty & set(names) else None)
            q = self.ytlog.setdefault(lid, deque())
            if kind:
                q.append((t, kind))
            while q and q[-1][0] - q[0][0] > 5.0:
                q.popleft()

    def _cargo(self, lane_id, t):
        """차선 YT가 실은 것: 마지막 관측 앞 5초 관측의 70% 넘는 쪽("LOAD"/"DISCHARGE"), 섞였거나 YT_LANE_ACTIVE_SEC 넘게 못 봤으면 None."""
        q = self.ytlog.get(lane_id)
        if not q or t - q[-1][0] > YT_LANE_ACTIVE_SEC:
            return None
        load = sum(k == "LOAD" for _, k in q) / len(q)
        return "LOAD" if load > 0.7 else ("DISCHARGE" if load < 0.3 else None)

    def _flow_end(self, t, why):
        """양하작업 해제: 그 차선 헤드·샤시 기억(격자 head_mem, VisionCraneState heads·bases)과 헤드압착 셈을 지움."""
        lid = self.flow[0]
        logger.info(f"[YT GRID] {self.name} 양하작업 해제: 차선 {lid}, 작업 구분 양하, 근거({why})")
        self.flow, self.fwd, self.head_mem, self.head_gone = None, {}, None, t
        self.vision.heads.pop(lid, None)
        self.vision.bases.pop(lid, None)
        self.vision.hit_since = None

    def _carried(self, t, lane, s, grab):
        """(flow_start_high_s) 지금 든 짐을 높은 곳(s가 기준 이상)·차선 밖에서부터, 또는 나타날 때부터 들고 있었는지."""
        if grab is False:
            self.low_empty = t
        if grab is not True:
            self.grab_high = None
        elif self.grab_high is None:
            self.grab_high = self.low_empty is None or t - self.low_empty > 2.0
        if grab is True and (lane is None or s is None or s >= float(self.cfg["flow_start_high_s"])):
            self.grab_high = True
        return bool(self.grab_high)

    def _put_down(self, t, lane, state, grab):
        """(grid_entry_state) 내려놓음: 작업 차선에서 들기 상자(grab True)를 보고 착지(LANDED)한 뒤 빈 스프레더(grab False)가
        flow_end_empty_sec 이어짐. 들기 상자를 다시 보거나 짐 상태를 모르면(9클래스) 처음부터 셈. 착지 전 SPREADER 깜빡임은 안 셈.
        스프레더가 차선을 벗어나면 기록을 지움."""
        if lane is None:
            self.grab_seen, self.flow_land, self.empty_since, self.put_prev = False, False, None, None
            return False
        sec = float(self.cfg.get("flow_end_empty_sec", 1.0) or 0)
        # 착지는 들기 상자를 본 뒤 내려앉은 때만(빈 스프레더로 내려와 착지한 뒤 집어 드는 선적은 안 셈)
        self.flow_land = self.flow_land or (state == "LANDED" and self.put_prev != "LANDED" and self.grab_seen)
        self.put_prev, self.grab_seen = state, self.grab_seen or grab is True
        if grab is not False or not self.flow_land or state not in ("LANDED", "AFTER_DISCHARGE", "EMPTY_HOVER"):
            self.empty_since = None
            return False
        self.empty_since = t if self.empty_since is None else self.empty_since
        if sec <= 0 or t - self.empty_since < sec:
            return False
        self.grab_seen = self.flow_land = False
        return True

    def _entry_set(self, lid, on, t, why, note=None, d=None, head_ok=True, boot=False):
        """(grid_entry_state) 차선 lid 차량진입을 켜거나 끔(켤 때 그 차량진입의 진행 방향 d). 끌 때 그 차선 양하작업도 해제."""
        e = self.entry[lid]
        logger.info(f"[YT GRID] {self.name} 차량진입 {'켜짐' if on else '꺼짐'}: 차선 {lid}, 근거({why})"
                    + (f", 진행 방향 {'아래' if d > 0 else '위'}" if on and d else ""))
        e.update(on=on, dir=d if on else None, head_ok=head_ok, exit={}, back={}, cargo=None, again=None, boot=boot)
        self.job_done = False   # 차량이 바뀜
        if on:
            e.update(t_on=t, stood=e["stopped"])
            # 앞 YT의 관측으로 새 차량진입의 작업 구분이 고정되지 않게 비움(216 12/19 23:42: 빈 샤시 YT가 나간 4초 뒤 실은 YT가 들어옴).
            # 앱 시작 직후 이미 선 YT(boot)는 안 비움: 스프레더에 가린 채 켜지면 작업 뒤 모습으로 고정됨(236 12/21 21:15). 이때 기록은 그 YT
            # 것만이 아니라 시작 뒤 그 차선 띠의 모든 관측. 설정을 다시 읽어 판정기를 새로 만든 뒤 30초(entry_lost_sec)도 이 길
            if not boot:
                self.ytlog.pop(lid, None)
        else:
            e.update(stopped=False, stood=False)
            if self.flow is not None and self.flow[0] == lid:
                self.flow_note = (t, note or "ENTRY OFF")
                self._flow_end(t, f"차량진입 꺼짐: {why}")

    def _forget(self, lid, t):
        """차선 lid의 헤드 기억(격자 head_mem, VisionCraneState heads·bases)을 지움(다음 YT·나감). head_mem은 하나뿐이라 옆 차선 것이면 남김."""
        if self.head_mem is None or (self._band_plc if isinstance(lid, str) else self._band)(self.head_mem[1]) in (lid, None):
            self.head_mem, self.head_gone = None, t
        self.vision.heads.pop(lid, None)
        self.vision.bases.pop(lid, None)

    def reset_job(self, t, why):
        """PLC↔영상 방식이 바뀜(12/13 사용자): 지난 방식의 양하작업·내려놓음·단계·헤드 기억과 영상 크레인 상태를 비움. 차량진입은
        두 방식에서 늘 갱신해 그대로 두고, 그 안의 양하작업 해제 뒤 기다림(again)만 지움. 차선 지도(카메라 밀림 반영)·짐 상태 모델·창 횟수는 남김."""
        logger.info(f"[YT GRID] {self.name} 판정 방식 바뀜({why}): 양하작업·내려놓음·단계·헤드 기억·영상 크레인 상태 비움")
        self.flow, self.fwd, self.head_mem, self.head_gone = None, {}, None, t
        self.grab_seen, self.flow_land, self.empty_since, self.put_lane, self.put_prev = False, False, None, None, None
        self.job_done = False
        self.grab_high, self.low_empty = None, None
        self.phase, self.op, self.op_src = "idle", None, None
        self.lane_since = self.lost = self.approach_t = self.wl = None
        self.fh.clear()
        self.plc_wc = {}
        for e in self.entry.values():
            e["again"] = None
        v = self.vision
        keep = (v.lanes, v.fixed, v.parking, v.grab_model, v.carry)
        v.__init__({}, v.cfg, v.name)
        v.lanes, v.fixed, v.parking, v.grab_model, v.carry = keep

    def _entry(self, t, objects, hang, foot=False):
        """(grid_entry_state, 12/13 사용자) 차선별 차량진입. 차선은 넓힌 띠(_band) 안이고 실제로 선 차선(_ground_lane)이 그 차선 착지 자리와
        같은 헤드·샤시·YT 위 컨테이너만 셈(옆 차선 YT 뺌). 진행 방향은 차량진입마다 정하고 그동안 고정(설정 lane_dir·투표 안 씀).
        켬: 헤드나 샤시(실은 컨테이너 포함)가 차선 위·아래 어느 쪽 화면 끝(한 행 안)에서 처음 잡혀 두 행 넘게 한 방향으로만 움직임. 들어온
        끝이 입구, 반대 끝이 출구. 헤드가 앞이면 전진이라 켜고, 샤시가 앞이고 헤드가 뒤면 후진으로 들어온 것이라 안 켬(단계 규칙). 헤드가
        안 보이면 일단 켜고 헤드가 뒤에 보이면 끔. 앱 시작 entry_lost_sec 안에 이미 선 YT도 켬(방향은 샤시 → 헤드 쪽, 모르면 처음 움직일 때).
        한 번 선 차량 뒤에 다른 헤드가 들어오면 다음 YT라 앞 차량(헤드 기억)을 정리하고 그 방향으로 다시 켬.
        끔: 헤드와 뒷부분(샤시·YT 위 컨테이너 한 덩어리, 마지막으로 보인 것)이 둘 다 출구 쪽 화면 끝(6px 안)으로 움직이다 사라짐, 또는 둘 다
        입구 쪽 끝으로 거꾸로 사라짐(후진 이탈). 차선 가운데서 사라진 것은 나감이 아님. 위치 맞추는 앞뒤는 방향을 안 바꿈. 그 밖에
        entry_max_sec 넘음, entry_lost_sec 넘게 차선에 아무것도 안 보임(가려진 끊김은 이 안에서 참음).
        섬(stopped, 양하작업을 켤 때만 봄): 헤드·샤시·컨테이너 클래스별 가운데가 entry_stop_sec 동안 entry_stop_px 안에서만 움직임(작은 앞뒤 허용)."""
        cfg, rh, H = self.cfg, self.rh(), self.H
        heads = set(cfg["head_classes"])
        names = heads | set(cfg["empty_chassis_classes"]) | set(cfg["container_classes"])
        stop_sec, lost = float(cfg.get("entry_stop_sec", 1.0)), float(cfg.get("entry_lost_sec", 30.0))
        stop_px = float(cfg.get("entry_stop_px", 30.0)) * self.sy
        self.t_start = t if self.t_start is None else self.t_start
        cy = lambda b: (b[1] + b[3]) / 2
        alive, now = set(), {}
        for o in objects:
            if o.name not in names or (o.name in cfg["container_classes"] and hang(o.box)):
                continue
            b, lid = list(o.box), self._band(o.box)
            if foot:
                lid = self._band_plc(b)
                if lid is None:
                    continue
            elif lid is None or self._ground_lane(b) != self._ground_lane(self._lane_land(lid)):
                continue
            tid, kind = int(o.tid), ("head" if o.name in heads else "chassis")
            alive.add(tid)
            k = self.etrk.setdefault(tid, {"q": deque(), "born": b, "in": False, "dirs": set()})
            k.update(box=b, lane=lid, kind=kind)
            k["q"].append((t, (b[0] + b[2]) / 2, cy(b), b))
            while t - k["q"][0][0] > 2.0:
                k["q"].popleft()
            d = self._rigid_dir(k["q"], rh)
            k["dirs"] |= {d} - {0}
            now.setdefault(lid, []).append((tid, k))
            e = self.entry.setdefault(lid, {"on": False, "t_on": None, "dir": None, "head_ok": True, "seen": t, "exit": {}, "back": {},
                                            "cargo": None, "stopped": False, "stood": False, "again": None})
            e["seen"] = t
            q = self.estill.setdefault((lid, o.name), deque())
            q.append((t, (b[0] + b[2]) / 2, cy(b)))
            while t - q[0][0] > stop_sec + 0.5:
                q.popleft()
        for lid, ks in now.items():
            e = self.entry[lid]
            hs = [cy(k["box"]) for _, k in ks if k["kind"] == "head"]
            cs = [cy(k["box"]) for _, k in ks if k["kind"] == "chassis"]
            # 헤드가 앞(진행 방향 d 쪽)이면 1, 샤시가 앞이면 -1, 둘 중 하나가 안 보이면 0
            front = lambda d: 0 if not (hs and cs) else (1 if (max(hs) if d > 0 else -min(hs)) > (max(cs) if d > 0 else -min(cs)) else -1)
            for tid, k in ks:
                b0, moved = k["born"], cy(k["box"]) - cy(k["born"])
                d = 1 if b0[1] <= rh else (-1 if b0[3] >= H - rh else 0)   # 위 끝에서 잡히면 아래로, 아래 끝이면 위로 들어옴
                if k["in"] or not d or k["dirs"] != {d} or moved * d < 2 * rh:
                    continue
                k["in"] = True
                f = front(d)
                if f < 0:
                    logger.info(f"[YT GRID] {self.name} 차선 {lid} {k['kind']} {tid}: 후진으로 들어옴(샤시가 앞) → 차량진입 안 켬")
                    continue
                if not e["on"]:
                    self._entry_set(lid, True, t, f"{k['kind']} {tid} {'위' if d > 0 else '아래'} 끝에서 들어옴", d=d, head_ok=f > 0 or bool(hs))
                elif k["kind"] == "head" and e["stood"]:
                    self._entry_set(lid, False, t, f"다음 YT 헤드 {tid}가 들어옴")
                    self._forget(lid, t)
                    self._entry_set(lid, True, t, f"다음 YT 헤드 {tid}가 {'위' if d > 0 else '아래'} 끝에서 들어옴", d=d)
            if e["on"] and e["dir"] and not e["head_ok"] and hs and cs:
                # 샤시만 보고 켠 차량진입에 헤드가 보임: 헤드가 뒤면 후진으로 들어온 것
                if front(e["dir"]) < 0:
                    self._entry_set(lid, False, t, "후진으로 들어옴(헤드가 뒤에 보임)")
                else:
                    e["head_ok"] = True
            if e["on"] and e["dir"] is None:
                # 시작 직후 선 YT: 샤시 → 헤드 쪽이 앞, 모르면 처음 두 행 넘게 한 방향으로 움직인 쪽
                if hs and cs:
                    e["dir"] = 1 if max(hs) > max(cs) else -1
                else:
                    e["dir"] = next((min(k["dirs"]) for _, k in ks if len(k["dirs"]) == 1 and
                                     abs(cy(k["box"]) - cy(k["born"])) >= 2 * rh), None)
        left = {(k["lane"], k["kind"]) for x, k in self.etrk.items() if x in alive}
        for tid in [x for x in self.etrk if x not in alive]:
            k = self.etrk.pop(tid)
            e, b = self.entry.get(k["lane"]), k["box"]
            if not (e and e["on"] and e["dir"]) or (k["lane"], k["kind"]) in left:
                continue   # 뒷부분(샤시·YT 위 컨테이너 한 덩어리)은 마지막으로 보인 것이 나가야 함: 양하 뒤 컨테이너가 샤시를 덮어 샤시는 중간에서 끊김
            q0 = next(x for x in k["q"] if k["q"][-1][0] - x[0] <= 1.0)
            for s, store, where in ((e["dir"], "exit", "출구 쪽 화면 끝으로 나감"), (-e["dir"], "back", "입구 쪽 화면 끝으로 후진해 나감")):
                # s 쪽 화면 끝에 닿아 사라졌고 사라지기 전 1초 동안 뒤 끝(화면 끝에 안 잘린 끝)이 반 행 넘게 s 쪽으로 움직임(서 있다 출발해 바로
                # 나가는 헤드는 2초 통째 달림(_rigid_dir)을 못 채움)
                end = 1 if s > 0 else 3
                if ((b[3] >= H - 6) if s > 0 else (b[1] <= 6)) and (b[end] - q0[3][end]) * s >= rh / 2:
                    e[store][k["kind"]] = t
                    if store == "exit" and k["kind"] == "head":
                        e["exit_head"] = b
                    logger.info(f"[YT GRID] {self.name} 차선 {k['lane']} {k['kind']} {tid} {where}")
                    if len(e["exit"]) == 2:
                        self._entry_set(k["lane"], False, t, "헤드·뒷부분(샤시·YT 위 컨테이너) 둘 다 출구 쪽 화면 끝으로 나감")
                        self._forget(k["lane"], t)
                    elif store == "exit" and k["kind"] == "chassis" and (k["lane"], "head") not in left:
                        # 뒷부분이 출구로 나갔고 헤드가 안 보임: 헤드는 서 있을 때부터 화면 밖이라 나감 기록이 없음(12/18, 216 12/16 13:18:15
                        # 짐 실은 YT가 떠난 뒤 30초(entry_lost_sec) 동안 빈 차선에 작업구역이 남아 울림)
                        self._entry_set(k["lane"], False, t, "뒷부분(샤시·YT 위 컨테이너)이 출구 쪽 화면 끝으로 나감(이번 프레임에 헤드 안 보임)")
                        self._forget(k["lane"], t)
                    elif len(e["back"]) == 2:
                        self._entry_set(k["lane"], False, t, "후진 이탈: 헤드·뒷부분 둘 다 입구 쪽 화면 끝으로 나감")
                        self._forget(k["lane"], t)
                    break
        for lid, e in self.entry.items():
            # 섬: 클래스별 기록이 entry_stop_sec를 채운 것 중 하나라도 가운데 움직임이 stop_px 안이면 섬, 채운 것이 다 벗어나면 안 섬,
            # 채운 것이 없으면(가려짐·새로 보임) 그대로
            full = [[x for x in q if q[-1][0] - x[0] <= stop_sec] for (l, _), q in self.estill.items()
                    if l == lid and q and t - q[-1][0] <= 0.5 and q[-1][0] - q[0][0] >= stop_sec - 1e-6]
            if full:
                e["stopped"] = any(max(x[1] for x in w) - min(x[1] for x in w) <= stop_px and
                                   max(x[2] for x in w) - min(x[2] for x in w) <= stop_px for w in full)
                e["stood"] = e["stood"] or e["stopped"]
            if not e["on"]:
                if e["t_on"] is None and e["stopped"] and t - self.t_start <= lost:
                    self._entry_set(lid, True, t, f"앱 시작 직후 이미 선 YT({stop_sec:g}초)", boot=True)
            elif t - e["t_on"] > float(cfg.get("entry_max_sec", 600.0)):
                self._entry_set(lid, False, t, f"최대 유지 {float(cfg.get('entry_max_sec', 600.0)):g}초 넘음")
            elif t - e["seen"] > lost:
                self._entry_set(lid, False, t, f"{lost:g}초 넘게 차선에 YT 안 보임")
        self.vision.nohead = {lid: e["dir"] for lid, e in self.entry.items() if e["on"] and e["dir"] and "head" in e["exit"]}
        # 들어온 방향을 모르면 최근 YT들의 방향과 설정값 양쪽 끝을 다 봄(그 방향들이 반대여도 216 12/09 14:25 시험을 안 놓치게)
        known = {lid: {e["dir"]} for lid, e in self.entry.items() if e["on"] and e["dir"]}
        self.vision.dirs = {ln["id"]: known.get(ln["id"]) or {self.lane_dir() or 0, int(cfg.get("lane_dir") or 0)} - {0} for ln in self.vision.lanes}

    # ---------- 판정 ----------
    def update(self, t, drop, objects, frame_size, plc_cargo=False):
        """영상 크레인 상태 drop을 받아 켜는 시점(drop open·hds_open)을 바꾸고 칸 구역(view)을 정합니다.
        plc_cargo가 False가 아니면 PLC 상태 흐름(YTDischargeMonitor._plc_state): 실은 것은 이 값("LOAD"/"DISCHARGE"/None)으로,
        차량진입은 바닥 발자국으로(_entry foot)."""
        self._scale(frame_size)
        if self.W is None:
            return
        cfg = self.cfg
        vs = drop.get("vision") or {}
        state, lane = vs.get("state") or "UNKNOWN", vs.get("lane")
        cont_names = set(cfg["container_classes"])
        sps = [o.box for o in objects if o.name in yt_spreader_names(cfg)]
        hang = lambda b: any(_yt_intersection(b, sp) / max(_yt_box_area(b), 1e-6) >= 0.3 for sp in sps)
        for ln in self.vision.lanes:
            land = ln["landing"].get("40") or next(iter(ln["landing"].values()))
            w, h = land[2] - land[0], land[3] - land[1]
            L = [land[0] - 0.2 * w, land[1] - 0.1 * h, land[2] + 0.2 * w, land[3] + 0.1 * h]
            has = False
            for o in objects:
                if _yt_intersection(o.box, L) / max(_yt_box_area(o.box), 1e-6) < 0.5:
                    continue
                if o.name in cont_names and not hang(o.box):
                    has = True
                elif o.name == "YT_CHASSIS_EMPTY":
                    self.empty_t[ln["id"]] = t
            q = self.pres.setdefault(ln["id"], deque())
            q.append((t, has))
            while q and t - q[0][0] > 3.0:
                q.popleft()
        on = bool(cfg.get("grid_op_from_yt"))
        ent = on and bool(cfg.get("grid_entry_state"))
        if on:
            self._yt_log(t, objects, hang, self._band_plc if plc_cargo is not False else None)
        if ent:
            self.wl = lane if lane is not None else self.wl
            self._entry(t, objects, hang, foot=plc_cargo is not False)
        # 단계
        if lane is None or state == "UNKNOWN":
            self.lane_since = None
            self.lost = self.lost if self.lost is not None else t
            if (self.phase in ("approach", "rise") and t - self.lost > 1.5) or (self.phase == "landed" and t - self.lost > 5.0):
                if self.phase == "rise":
                    # 작업이 끝남(짐 들고·놓고 올라가 떠남): 이번 작업 YT 헤드 기억도 끝내고 그 뒤에 다시 본 헤드로만 새로 기억.
                    # 떠나는 YT 헤드가 안 잡히면 지움 분기를 못 타 다음 작업 다가옴에 빈 차선 하차 구역(12/12 4-2 04:38·04:45)
                    if self.head_mem is not None:
                        logger.info(f"[YT GRID] {self.name} 하차 구역 헤드 기억 지움: 작업이 끝남")
                    self.head_mem, self.head_gone = None, t
                self._set_phase("idle", t, "스프레더가 작업 차선에서 안 잡힘")
        else:
            self.lost = None
            self.lane_since = self.lane_since if self.lane_since is not None else t
        if self.phase == "idle" and self.lane_since is not None and state not in ("LANDED",) + self.RISE \
                and t - self.lane_since >= 0.5 and vs.get("approach", True):
            # 선적은 증거가 셀 때만(앞 3초의 70% 넘게 착지 자리에 컨테이너가 서 있고 5초 안 빈 샤시 없음), 빈 샤시를 봤으면 양하, 아니면 모름
            q, et = self.pres.get(lane) or [], self.empty_t.get(lane)
            ratio = sum(h for _, h in q) / len(q) if q else 0.0
            self.approach_t = t
            self.op = "LOAD" if ratio >= 0.7 and (et is None or t - et > 5.0) else \
                ("DISCHARGE" if et is not None and t - et <= 30.0 else "UNKNOWN")
            self.op_src = "guess"
            self._grab_op(vs.get("grab"), ratio)
            self._set_phase("approach", t, f"스프레더가 작업 차선 {lane}에 잡힘(상태 {state}, 작업 {self.op}, 근거 {self.op_src})")
        elif self.phase == "approach":
            q = self.pres.get(lane) or []
            self._grab_op(vs.get("grab"), sum(h for _, h in q) / len(q) if q else 0.0)
        if self.phase in ("approach", "landed") and self.op == "LOAD" and (self.empty_t.get(lane) or 0) > (self.approach_t or 0):
            self.op = "DISCHARGE"   # 다가오는 중에 빈 샤시를 보면 양하
        if self.phase in ("approach", "rise", "idle") and state == "LANDED" and lane is not None:
            self.op = self.op or "UNKNOWN"
            self._set_phase("landed", t, "착지(s ≈ 1, 2초 정지)")
        elif self.phase == "landed" and (state in self.RISE or state in ("HIGH", "CARRY_HIGH")):
            if vs.get("grab") is not None and self.op_src != "grab" and state in self.RISE:
                self.op, self.op_src = ("LOAD" if state == "LOAD_LIFT" else "DISCHARGE"), "grab"   # 올라갈 때 짐 상태로 확정
            self._set_phase("rise", t, f"스프레더가 올라가기 시작({state}, 작업 {self.op})")
        elif self.phase == "rise" and state in self.DESC:
            self._set_phase("approach", t, "조금 들었다 다시 내림")
        eff = ("LOAD_LIFT" if self.op == "LOAD" else "AFTER_DISCHARGE") if state in self.RISE else state
        if self.op_src == "grab" and self.op == "DISCHARGE":
            # 작업별 켜는 시점(12/10 사용자 결정, 12/09 처음 결정): 양하는 다가옴·내려옴·착지 동안 HDS + 헤드압착, 빈 스프레더가 올라가면 끔
            head_on = hds_on = self.phase in ("approach", "landed")
        elif self.op_src == "grab" and self.op == "LOAD":
            # 선적은 빈 스프레더가 내려올 때 헤드압착, 착지 동안 끔, 짐을 들고 올라갈 때(LOAD_LIFT, s 1.3까지) HDS
            head_on = self.phase == "approach"
            hds_on = self.phase == "rise" and state == "LOAD_LIFT"
        else:
            # 짐 상태를 모름(9클래스 모델·스프레더 종류 못 봄): 양하·선적을 못 가려 HDS를 놓치지 않는 쪽으로 묶음(12/09 판독)
            unload = self.op != "LOAD"
            head_on = self.phase == "approach" or (self.phase == "landed" and unload)
            hds_on = self.phase in ("approach", "landed") or (self.phase == "rise" and state == "LOAD_LIFT" and self.op != "DISCHARGE")
        cargo = None
        if on:
            # YT 먼저 보기(12/13 사용자): 빈 샤시 YT 위로 컨테이너 든 스프레더가 내려오면(DISCHARGE_DOWN = 컨테이너 집은 스프레더이거나
            # 스프레더 상자 안 컨테이너, 9클래스도 됨) 양하작업(YT가 떠날 때까지, 실은 것 고정)
            cargo = plc_cargo if plc_cargo is not False else (self._cargo(lane, t) if lane is not None else None)
            e = self.entry.get(lane) if ent and lane is not None else None
            if e is not None and e["on"]:
                # 차량진입 동안은 처음 정해진 작업 구분을 고정: 몇 초 None이면 지금 규칙으로 돌아가 216 12/12 02:59·05:16 헤드압착이 다시 켜지고,
                # 매달린 컨테이너를 YT 위로 잘못 세면 LOAD↔DISCHARGE가 뒤집힘(20ft 들기를 빈 SPREADER로 잡으면 LOAD로 헤드압착 꺼짐, 실은
                # 컨테이너가 스프레더에 가려 빠지면 DISCHARGE로 양하작업 켜짐). 차량진입이 꺼지면 풂
                # 켤 때 기록을 비움(_entry_set). len(ytlog)는 켠 뒤 관측 수가 아니라 마지막 관측 앞 5초 창 안의 수(_yt_log): 넓힌 띠 안의 모든
                # YT를 세고(옆 차선·아직 안 나간 앞 YT 포함) 헤드만 보인 프레임은 안 셈. DISCHARGE(켜는 쪽)는 첫 판독에서 바로, LOAD(끄는 쪽)는
                # 관측 10번이 모인 뒤에만 고정하고 그 전에는 None(단계 규칙): 틀린 첫 관측 한 번으로 그 진입 내내 꺼지지 않게. 10은 재생으로 정한
                # 값이 아닌 잠정값(12/22). cargo == "DISCHARGE" or를 빼면 관측이 드문 진입에서 main보다 덜 켬. PLC 값은 바로 고정.
                # 앱 시작 직후 이미 선 YT(boot)는 예전대로 첫 판독에서 고정(246 12/20 13:29: 실림 관측 2번 뒤 들어 올려 빈 샤시만 남음)
                if e["cargo"] is None and (e.get("boot") or cargo == "DISCHARGE" or plc_cargo is not False or len(self.ytlog.get(lane) or ()) >= 10):
                    e["cargo"] = cargo
                cargo = e["cargo"]
            for lid, ee in self.entry.items():
                if ee["again"] == "wait" and lane != lid:
                    ee["again"] = "left"   # 빈 스프레더가 올라가 해제된 뒤 스프레더가 그 차선을 떠남: 새 컨테이너를 들고 오면 다시 켬
            if ent:
                if lane != self.put_lane or vs.get("grab") is True:
                    self.put_lane = None   # 내려놓은 차선을 스프레더가 떠났거나 들기 상자가 다시 옴
                put = self._put_down(t, lane, state, vs.get("grab"))
                # (vision_release_on_empty) _put_down은 차선을 못 고르면 기록을 지워, 착지 기록과 빈 스프레더 시각을 차선과 따로 셈
                if self.flow is None or plc_cargo is not False or not cfg.get("vision_release_on_empty"):
                    self.rel_land, self.rel_empty, self.rel_gone = False, None, None
                else:
                    self.rel_land = self.rel_land or (state == "LANDED" and lane == self.flow[0])
                    self.rel_empty = (t if self.rel_empty is None else self.rel_empty) if self.rel_land and vs.get("grab") is False else None
                    # 착지 뒤 스프레더가 안 보임(UNKNOWN, 들기 상자도 없음): 216은 화면을 떠난 뒤 빈 SPREADER를 1초 못 봐 위 조건을 못 탐(재생 15건).
                    # 짐 상태를 내는 모델만: 해제 뒤 다시 켜려면 새 들기 상자가 있어야 해서(9클래스는 못 냄)
                    self.rel_gone = (t if self.rel_gone is None else self.rel_gone) if self.rel_land and state == "UNKNOWN" \
                        and vs.get("grab") is not True and (self.vision.grab_model or TOPDOWN_HAS_GRAB) else None
                if vs.get("grab") is True or plc_cargo is not False:
                    self.rel_block = None   # 이 해제 뒤 새 들기 상자를 봄: 양하작업을 다시 켤 수 있음
                rel_sec, gone_sec = float(cfg.get("flow_end_empty_sec", 1.0) or 0), float(cfg.get("vision_release_gone_sec", 0.0) or 0)
                rel_e = self.rel_empty is not None and 0 < rel_sec <= t - self.rel_empty
                rel = rel_e or (self.rel_gone is not None and 0 < gone_sec <= t - self.rel_gone)
                if lane is not None and vs.get("grab") is True:
                    self.job_done = False   # 다음 컨테이너가 그 차선 위로 옴
                if put:
                    self.put_lane, self.job_done = lane, True
                    if self.flow is None:
                        logger.info(f"[YT GRID] {self.name} 내려놓음: 차선 {lane}, 양하작업 없이 켠 구역(단계 규칙)을 끔({state})")
                # 차량진입(12/13 사용자): 그 차선 차량진입 + YT 섬 + 빈 샤시(또는 빈 스프레더 해제 뒤 스프레더가 떠났다 옴) + 컨테이너 든
                # 스프레더가 그 차선 위(떠 있을 때부터, DISCHARGE_DOWN만 기다리면 시험 3장면·216 양하 HDS 6건을 놓침)
                # 컨테이너를 든 스프레더 = 상태 이름이 아니라 loaded(들기 상자이거나 3초 안 상자 안 컨테이너): 상태 머신은 s 1.08~1.3에 떠 있으면
                # 들고 있어도 EMPTY_HOVER라(든 채 떠 있는 상태 이름이 없음) 12/11 3-2 16:49 20ft 시험에서 양하작업이 한 번도 안 켜졌음
                carried = plc_cargo is not False or not float(cfg.get("flow_start_high_s") or 0) or self._carried(t, lane, vs.get("s"), vs.get("grab"))
                va = self.vision
                held = va.loaded_at is not None and t - va.loaded_at <= 3.0
                # 20ft 하나 실은 YT의 빈 반 샤시에 두 번째 20ft를 내림(16:49: TANK_20FT + YT_CHASSIS_HALF라 작업 구분이 LOAD로 고정돼 안 켜졌음).
                # 들기 상자(grab True)일 때만: 빈 스프레더도 YT 위 컨테이너가 상자 안에 들면 loaded로 보여(02:59·05:16 꼴) 그것으로는 못 가름.
                # 들어 올리고 있는(rise) 컨테이너는 빼냄(선적)이라 안 셈
                half = cargo == "LOAD" and vs.get("grab") is True and self.phase != "rise" \
                    and t - self.half_t.get(lane, -1e9) <= YT_LANE_ACTIVE_SEC
                # rel_block: 아래 vision_release_on_empty 해제 뒤 같은 차량에는 lane None("차선을 떠남")과 착지 때 남은 held로 다시 켜지 않음(재생 32/35번 바로 다시 옴)
                if self.flow is None and e is not None and e["on"] and e["stopped"] and held and self.rel_block != (lane, e["t_on"]) \
                        and state in ("CARRY_HIGH", "DISCHARGE_DOWN", "EMPTY_HOVER", "EMPTY_DOWN") and vs.get("approach", True) \
                        and (e["again"] == "left" and carried or (e["again"] is None and (cargo == "DISCHARGE" or half and carried))):
                    self.flow = [lane, t]
                    logger.info(f"[YT GRID] {self.name} 양하작업 시작: 차선 {lane}, 근거(차량진입 {t - e['t_on']:.1f}초, YT 섬, "
                                f"{'빈 스프레더 해제 뒤 다시 옴' if e['again'] else ('작업 구분 양하(빈 샤시)' if cargo == 'DISCHARGE' else '반 샤시에 20ft 더 내림')}, 컨테이너 든 스프레더 {state})")
                elif put and self.flow is not None and lane == self.flow[0]:
                    # 내려놓음: 빈 스프레더가 올라가기(AFTER_DISCHARGE) 전에 끝냄
                    self.flow_note = (t, "PUT DOWN")
                    self._flow_end(t, f"내려놓음: 착지 뒤 빈 스프레더로 {float(cfg.get('flow_end_empty_sec', 1.0)):g}초({state}, s {vs.get('s')})")
                    e["again"] = "wait"
                elif self.flow is not None and lane == self.flow[0] and state == "AFTER_DISCHARGE":
                    # 착지 뒤 빈 스프레더가 올라감(12/13 사용자 "박스 크기가 커지면 해제"). AFTER_DISCHARGE는 LANDED에서만 오므로 그 작업에
                    # 착지가 있었던 것. 같은 차량이 남아 있어도 스프레더가 차선을 떠났다 컨테이너를 들고 올 때까지 다시 안 켬
                    self.flow_note = (t, "EMPTY SPREADER UP")
                    self._flow_end(t, f"빈 스프레더 올라감({state}, s {vs.get('s')})")
                    e["again"], self.job_done = "wait", True
                elif rel:
                    # 착지 뒤 빈 스프레더가 이어지거나 스프레더가 안 보임, 차선을 못 골라도(1호기 탑 216: 화면 끝에 걸려 CARRY_HIGH) 위 AFTER_DISCHARGE 해제와 같게 풂
                    self.flow_note = (t, "EMPTY SPREADER" if rel_e else "SPREADER GONE")
                    ef = self.entry[self.flow[0]]
                    ef["again"], self.job_done, self.rel_block = "wait", True, (self.flow[0], ef["t_on"])
                    self._flow_end(t, (f"착지 뒤 빈 스프레더 {rel_sec:g}초" if rel_e else f"착지 뒤 스프레더 안 보임 {gone_sec:g}초")
                                   + f", 차선 못 골라도 해제(차선 {lane}, {state}, s {vs.get('s')})")
            elif self.flow is None and cargo == "DISCHARGE" and state == "DISCHARGE_DOWN":
                self.flow = [lane, t]
                q = self.ytlog[lane]
                logger.info(f"[YT GRID] {self.name} 양하작업 시작: 차선 {lane}, 작업 구분 양하, 근거(최근 YT 관측 {len(q)}번 중 빈 샤시 "
                            f"{sum(k == 'DISCHARGE' for _, k in q)}번, 컨테이너 든 스프레더 {state})")
            elif self.flow is not None and lane != self.flow[0] and \
                    t - self.yt_last.get(self.flow[0], -1e9) > YT_LANE_ACTIVE_SEC:
                self._flow_end(t, f"스프레더가 그 차선에 없고(차선 {lane}, {state}) {YT_LANE_ACTIVE_SEC:g}초 넘게 YT 안 보임")
            # 양하작업 동안 켬, 선적이면 끔, 빈 샤시 위에 컨테이너 집은 스프레더(grab True)가 떠 있으면 내려오기 전까지 끔(12/13 사용자). 그 밖
            # (실은 것 모름, 빈 SPREADER로 보임 = 20ft 들기를 SPREADER로 잡는 경우 포함, 9클래스)은 위 단계 규칙 그대로(놓치지 않는 쪽)
            if ent:
                # 차량진입: 양하작업 동안 켬. 선적이면 헤드압착 끄고 HDS는 컨테이너 들고 올라갈 때(rise, LOAD_LIFT = s 1.3까지)만(위 짐 상태로
                # 가른 선적과 같음, 12/13 사용자). 그 밖은 단계 규칙
                by_yt = self.flow is not None or cargo == "LOAD"
                if self.flow is not None:
                    head_on = hds_on = True
                elif self.put_lane is not None or any(x["again"] == "wait" for x in self.entry.values()):
                    head_on = hds_on = False   # 내려놓은(또는 빈 스프레더가 올라간) 뒤 스프레더가 그 차선을 떠나기 전: 같은 작업이라 단계 규칙으로 안 켬
                elif cargo == "LOAD":
                    head_on, hds_on = False, self.phase == "rise" and state == "LOAD_LIFT"
                elif plc_cargo is False and cargo is None and self.op == "UNKNOWN" and self.phase == "approach" and not held and va.surely_empty(t):
                    # 작업을 모르는데 확실히 빈 스프레더가 다가옴: 떨어질 컨테이너가 없어 양하처럼 켜지 않음(246·216 12/20 08:24~08:37).
                    # 빈 샤시를 봤거나(양하일 수 있음) 착지했거나 컨테이너를 들고 올라가면 단계 규칙대로 켬
                    hds_on = False
            else:
                by_yt = self.flow is not None or cargo == "LOAD" or (cargo == "DISCHARGE" and vs.get("grab") is True)
                if by_yt:
                    head_on = hds_on = self.flow is not None
        # PLC 상태 흐름: 양하면 예전 PLC 창(hds_lock = 잠김 + 낮음)이 켜진 동안 작업 구역 유지(착지·들고 올라감을 잠김이 풀릴 때까지, 12/13 밤
        # 사용자). 선적은 영상 규칙 그대로(착지·잠금 동안 끔, 컨테이너 들고 올라갈 때 LOAD_LIFT 동안만, 판독 226 12/12 13:31:24)
        hds_on = hds_on or (bool(vs.get("hold")) and cargo == "DISCHARGE")
        if plc_cargo is not False and ent and not (self.entry.get(lane) or {}).get("on"):
            # PLC 상태 흐름: 그 차선에 차량진입(YT)이 없으면 작업·하차 구역 안 켬(12/13 밤 사용자 판독: 226 12/12 13:17:29 YT 없는 곳 오알람)
            hds_on = False
        if plc_cargo is False and ent and cfg.get("vision_empty_no_entry_off") and lane is not None and self.flow is None \
                and not (self.entry.get(lane) or {}).get("on") and vs.get("grab") is not True and state in ("HIGH", "EMPTY_HOVER", "EMPTY_DOWN"):
            # 영상 방식: 그 차선에 차량진입 없이 빈 스프레더만 떠 있으면 단계 규칙(다가옴)으로 켠 구역을 끔(12/15 사용자 A안, 246 70초 넘게 떠 있음)
            head_on = hds_on = False
        if plc_cargo is False and ent and state == "CARRY_HIGH" and self.phase == "approach" and self.flow is None and self.yt_last \
                and not any(e["on"] for e in self.entry.values()) and t - max(self.yt_last.values()) > YT_LANE_ACTIVE_SEC:
            # 영상 방식: 어느 작업 차선에도 차량진입이 없고 YT가 한동안 안 보이면, 컨테이너를 든 스프레더가 높이 있어도 사람 구역을 안 켬(246 12/20
            # 19:48: 떠난 YT의 헤드 기억으로 빈 차선에 하차 구역이 생겨 울림). 새 YT가 보이면 차량진입이 켜지기 전이라도 켬. 높이 있을 때는 스프레더
            # 차선을 옆 차선으로 잘못 고를 수 있어(226) 차선을 안 가리고, 낮으면 아래 YT가 가려 안 보이는 것일 수 있어 그대로 둠
            hds_on = False
        drop["open"], drop["hds_open"] = head_on, hds_on
        if not head_on and drop.get("vision_hit") is not None:
            # 헤드압착은 화면에 켠 구간(HEAD CRUSH)에서만 셈: 상태 머신의 셈(HIT_COUNT)을 단계에 맞춤(12/10 발견한 어긋남)
            drop["vision_hit"] = None
            self.vision.hit_since = None
        # 작업구역
        F = drop.get("box")
        zl = self.flow[0] if self.flow is not None else lane   # 양하작업 동안은 그 차선(스프레더가 비켜도)
        if F is None and zl is not None and (self.phase in ("approach", "landed") or self.flow is not None):
            F = self._lane_land(zl)
        if F is not None:
            self.fh.append((t, list(F)))
        while self.fh and t - self.fh[0][0] > 1.0:
            self.fh.popleft()
        W_ = D_ = None
        if F is not None and zl is not None and self.fh:
            Fm = [float(np.median([f[k] for _, f in self.fh])) for k in range(4)]
            land = self._lane_land(zl)
            if isinstance(zl, str):
                # PLC 방식(차선 키가 격자 차선 열 문자열): 그 차선 YT를 아직 못 봤으면 F가 놓인 점선 한 칸(그 차선 안에서, 12/22)
                cc = self._plc_work_cols(zl) or self._work_lane_cols(Fm, tuple(map(int, zl.split("-"))))
            else:
                cc = self._work_lane_cols(land or Fm)
            W_, D_ = self._work_cells(cc, self.rows_of(Fm))
        self.vision.flow_on = self.flow is not None
        T_ = self._traffic(t, objects, hang)
        drv, src = [], None
        self._head_mem(t, [o.box for o in objects if o.name in cfg["head_classes"] and o.score >= float(cfg["vision_head_score"])]
                       if cfg.get("grid_head_mem_refresh") else ())
        if hds_on and D_:
            heads = drop.get("driver_heads") or []   # 상태 머신이 기억한 헤드(0.5점, 서 있음)
            if heads:
                src = "head"
            elif self.head_mem is not None and t - self.head_mem[0] <= 180.0:
                heads, src = [self.head_mem[1]], "head_seen"
            drv = self._drv_lane(self._driver_cells([h for h in heads if self._in_work_lane(h, D_)]), D_)
        work = self.cols_of(self._lane_land()) if self.vision.lanes else None
        self.view = {"phase": self.phase, "state": state, "eff": eff, "op": self.op, "op_src": self.op_src, "lane": lane,
                     "head_on": head_on,
                     "hds_on": hds_on, "W": W_, "D": D_, "T": T_, "DRV": drv, "DRV_SRC": src if drv else None,
                     "F": F, "work_cols": work, "lane_dir": self.lane_dir(), "offset_px": round(self.offset, 1)}
        if on:
            self.view.update(cargo=cargo, flow=("양하 진행중" if state == "DISCHARGE_DOWN" else "양하작업") if self.flow else None)
            if by_yt:
                self.view.update(op="DISCHARGE" if self.flow else cargo, op_src="yt")
        if ent:
            self.view.update(entry={lid: e["t_on"] if e["on"] else None for lid, e in self.entry.items()}, flow_end=self.flow_note)

    def update_plc(self, t, drop, heads, frame_size, objects=(), entry=True):
        """PLC 낙하 위치 방식(2-2 226, 12/10 사용자 "2번"): 켜는 시점은 PLC 창(open·hds_open) 그대로 두고 구역만 격자 칸으로 좁힙니다.
        작업 칸 = 그 차선 YT(못 봤으면 PLC F)가 선 점선 칸 기준(± grid_work_lane_pad_cols, 기본 0이면 한 칸) × F가 걸친 행(12/22), 옆 위험구역 = ± grid_side_cols·grid_side_rows(영상 방식과 같음), 하차 = heads(감시 중이고
        샤시가 F에 걸린, 헤드를 본 YT). 차 진행 차로(T)는 PLC 창이 닫혀도 구역이 생겨 범위가 넓어지므로 안 넣습니다.
        (12/13 사용자, grid_entry_state) 차선은 PLC 트롤리(plc_lane), 없으면 F(lane_cols). 차량진입은 바닥 발자국으로 갱신만 함(entry가
        거짓이면 이미 상태 흐름에서 돌림). 영상 지도 차선이 있는 PLC 차선은 이 함수 대신 상태 흐름(update + _plc_state)으로 구역을 정함."""
        self._scale(frame_size)
        cfg = self.cfg
        ent = bool(cfg.get("grid_op_from_yt")) and bool(cfg.get("grid_entry_state"))
        if ent and entry:
            # 양하작업·내려놓음은 안 돌림(PLC 창이 그 역할)
            sps = [o.box for o in objects if o.name in yt_spreader_names(cfg)]
            self._entry(t, objects, lambda b: any(_yt_intersection(b, sp) / max(_yt_box_area(b), 1e-6) >= 0.3 for sp in sps), foot=True)
        F = drop.get("box")
        lane = (self.plc_lane(drop.get("T"), F) if ent else None) or (self.lane_cols(F) if F is not None else None)
        cc = self._plc_work_cols(f"{lane[0][0]}-{lane[0][1]}") if ent and lane else None
        # 그 차선 YT를 아직 못 봤으면(cc 없음) F가 놓인 점선 한 칸(12/22 전에는 차선 전체 lane[0], 차선을 모르면 F가 걸친 열 전부)
        W_, D_ = self._work_cells(cc or self._work_lane_cols(F, lane[0] if lane else None), self.rows_of(F)) if F is not None else (None, None)
        if ent and not (lane and (self.entry.get(f"{lane[0][0]}-{lane[0][1]}") or {}).get("on")):
            # 그 격자 차선에 차량진입(YT)이 없으면 작업·하차 구역 안 켬(12/13 밤 사용자 판독: 226 12/13 08:35:25 차량 없는 곳 오알람)
            W_ = D_ = None
        drv = self._drv_lane(self._driver_cells([h for h in heads if self._in_work_lane(h, D_)]), D_) if drop["hds_open"] and D_ else []
        self._log_plc_zone(drop, F, W_, D_, drv, lane)
        self.view = {"phase": "plc", "state": "PLC", "eff": None, "op": None, "op_src": "plc", "lane": drop.get("lane"),
                     "head_on": drop["open"], "hds_on": drop["hds_open"], "W": W_, "D": D_, "T": {}, "DRV": drv,
                     "DRV_SRC": "head" if drv else None, "F": F, "work_cols": W_[:2] if W_ else None,
                     "lane_dir": self.lane_dir(), "offset_px": round(self.offset, 1)}

    def plc_lane(self, T, F):
        """(12/13 밤 사용자 "진입 차선은 PLC로") 트롤리 T가 든 plc_lanes 차선을, 그 screen(정규화 x 구간) 가운데에 가장 가까운 격자 차선
        (self.lanes)으로. lane_cols와 같은 꼴 + PLC 차선 번호. T가 어느 구간에도 없거나 차선 목록·screen이 없으면 None(lane_cols(F)로)."""
        rows = self.cfg.get("plc_lanes") or []
        row = next((r for r in rows if T is not None and r["trolley_mm"][0] <= T < r["trolley_mm"][1]), None)
        if row is None and T is not None and rows:
            # 구간 밖이면 _plc_drop처럼 snap_t 안 가장 가까운 차선 가운데(226 구간 폭 100mm라 운반 중 트롤리가 자주 벗어남)
            near = min(rows, key=lambda r: abs(T - sum(r["trolley_mm"]) / 2.0))
            snap = float((self.cfg.get("plc_drop") or {}).get("snap_t", 335))
            row = near if abs(T - sum(near["trolley_mm"]) / 2.0) <= snap else None
        if row is None or not row.get("screen") or not self.lanes:
            return None
        sc = (row["screen"][0] + row["screen"][1]) / 2.0 * self.W
        mid = lambda ab, y: (self.X(ab[0] * self.split, y) + self.X(ab[1] * self.split, y)) / 2.0
        a, b = min(self.lanes, key=lambda ab: abs(mid(ab, self.H / 2.0) - sc))
        d = (F[0] + F[2]) / 2.0 - mid((a, b), (F[1] + F[3]) / 2.0) if F is not None else 0.0
        return (a * self.split, b * self.split - 1), (a, b), round(d, 1), row["lane"]

    def lane_cols(self, F):
        """F 가운데에서 가장 가까운 차선(self.lanes)의 열 범위와 (차선 점선 쌍, F 가운데 − 차선 가운데 px). 한 차선 폭 넘게 멀면 None.
        F는 PLC 보정식 자리라 바닥 차선보다 수십 px 비켜 있을 수 있어(12/10 226 착지 스프레더 대비 +57px, 바닥 차선 대비 약 +27px)
        띠 안인지가 아니라 가장 가까운 차선으로 고릅니다(226 차선 사이는 2칸 넘게 떨어져 있음)."""
        if not self.lanes:
            return None
        y = (F[1] + F[3]) / 2.0
        cx = (F[0] + F[2]) / 2.0
        best = None
        for a, b in self.lanes:
            xa, xb = self.X(a * self.split, y), self.X(b * self.split, y)
            d = cx - (xa + xb) / 2.0
            if abs(d) <= (xb - xa) and (best is None or abs(d) < abs(best[2])):
                best = ((a * self.split, b * self.split - 1), (a, b), d)
        return None if best is None else (best[0], best[1], round(best[2], 1))

    def _log_plc_zone(self, drop, F, W_, D_, drv, lane=None):
        """PLC 방식 격자 위험구역이 켜질 때·칸이 바뀔 때·꺼질 때만 한 줄(현장 로그로 실제 구역을 확인하게, 12/10 사용자 "로그 개선")."""
        on = bool(drop["hds_open"])
        key = (on, D_, tuple(drv))
        if key == self.plc_logged:
            return
        was_on = bool(self.plc_logged and self.plc_logged[0] and self.plc_logged[1])   # 구역이 실제로 그려져 있었음
        self.plc_logged = key
        if on and D_:
            q = self.quad(*D_)
            cells = lambda c: f"열 {c[0]}~{c[1]} 행 {c[2]}~{c[3]}"
            fit = (f"차선 점선 {lane[1][0]}~{lane[1][1]}에 맞춤({f'PLC 차선 {lane[3]}, ' if len(lane) > 3 else ''}F 가운데가 차선 가운데보다 {lane[2]:+g}px)" if lane
                   else ("차선 목록에 없는 자리라 F가 놓인 점선 칸 기준(± grid_work_lane_pad_cols)" if self.lanes
                         else "F가 놓인 점선 칸 기준(± grid_work_lane_pad_cols, 차선 목록 없음)"))
            logger.info(f"[YT GRID] {self.name} PLC 위험구역 {'바뀜' if was_on else '켬'}: 작업 칸 {cells(W_)}({fit}), 구역 {cells(D_)}"
                        f"(x {round(min(p[0] for p in q))}~{round(max(p[0] for p in q))}, y {round(q[0][1])}~{round(q[2][1])}), "
                        f"하차 {', '.join(cells(c) for c in drv) or '없음(본 헤드 없음)'}, F={[round(v) for v in F]}")
        elif on:
            logger.info(f"[YT GRID] {self.name} PLC 위험구역을 켜야 하는데 F가 격자 칸에 안 걸려 구역 없음: F={F and [round(v) for v in F]}")
        elif was_on:
            logger.info(f"[YT GRID] {self.name} PLC 위험구역 끔")

    def _work_lane_cols(self, box, within=None):
        """HDS 작업 칸 열(영상 방식, PLC 방식에서 그 차선 YT를 못 봤을 때): 착지 상자·F(box)가 선 점선 한 칸(_ground_lane cells, 2열)
        ± grid_work_lane_pad_cols(기본 0: 12/22 현장 요청 "작업차선만". 12/10~12/22는 1, "작업 차선 좌우로 1칸씩").
        vision_grid lanes(226, 차선 = 점선 2칸)는 안 씀: 쓰면 차선 전체 4열이 됨(12/22, lanes가 없는 216·236·246은 영상 길에서 결과가 같음).
        within(PLC 격자 차선 열)을 주면 그 차선 안의 칸으로 맞춤(226 F 폭 138px이 칸 폭 약 75px보다 넓어, 밀리지 않는 쪽 끝이 차선 밖
        칸에 5~9px 차이로 걸림). 설정이 None이면 예전처럼 within, 없으면 상자가 걸친 열."""
        pad = self.cfg.get("grid_work_lane_pad_cols", 0)
        if pad is None:
            return within or self.cols_of(box)
        c0 = self._lane_cell(box, within)
        return max(0, c0 - int(pad)), min(self.ncols - 1, c0 + self.split - 1 + int(pad))

    def _lane_cell(self, box, within=None):
        """상자가 선 점선 칸의 첫 열(_ground_lane cells: 밀리지 않는 쪽 상자 끝 기준, lean 0이면 가장 많이 겹친 칸). within(차선 열)을 주면 그 차선 안의 칸으로 맞춤."""
        c0 = self._ground_lane(box, cells=True)[0]
        return min(max(c0, within[0]), max(within[0], within[1] + 1 - self.split)) if within else c0

    def _work_cells(self, cc, rr):
        """작업 칸 W(열 cc × 행 rr)와 옆 위험구역 D(± grid_side_cols 열, ± grid_side_rows 행). 칸을 못 정하면 (None, None)."""
        if not (cc and rr):
            return None, None
        sc, sr = int(self.cfg.get("grid_side_cols", 1)), int(self.cfg.get("grid_side_rows", 2))
        return ((cc[0], cc[1], rr[0], rr[1]),
                (max(0, cc[0] - sc), min(self.ncols - 1, cc[1] + sc), max(0, rr[0] - sr), min(self.rows - 1, rr[1] + sr)))

    def _driver_cells(self, heads, clip=True):
        """운전자 하차 칸: grid_driver_cells [열, 행]이 있으면 헤드 가운데 칸을 가운데로 한 그 크기 칸(격자 밖으로 나간 칸은 버림, clip=False면 안으로 밀어 크기 유지).
        없으면 헤드 상자를 옆으로 헤드 폭 × driver_zone_ratio, 앞뒤로 헤드 길이 × driver_zone_len_ratio 키워 칸으로 하고
        양옆에서 grid_driver_trim_cols열씩 덜어냄(헤드가 걸친 열보다 좁아지지는 않음)."""
        out = []
        trim = int(self.cfg.get("grid_driver_trim_cols", 0) or 0)
        size = self.cfg.get("grid_driver_cells") or None
        for hb in heads:
            if size:
                yc, xc = (hb[1] + hb[3]) / 2.0, (hb[0] + hb[2]) / 2.0
                ci = next((i for i in range(self.ncols) if self.X(i, yc) <= xc < self.X(i + 1, yc)), None)
                if ci is None or not 0 <= yc < self.H:
                    continue   # 헤드 가운데가 격자 밖
                ri = min(self.rows - 1, int(yc // self.rh()))
                nc, nr = min(int(size[0]), self.ncols), min(int(size[1]), self.rows)
                # 격자 밖으로 나간 칸은 안으로 옮기지 않고 버림(12/21 사용자: 226 헤드가 화면 위 끝이면 헤드 뒤 컨테이너 앞까지 밀렸음)
                c0, r0 = ci - (nc - 1) // 2, ri - (nr - 1) // 2
                if not clip:   # 화면 밖으로 나간 헤드 자리 칸(exit)은 12/16 결정대로 화면 끝에서 크기 유지
                    c0, r0 = min(max(0, c0), self.ncols - nc), min(max(0, r0), self.rows - nr)
                out.append((max(0, c0), min(self.ncols - 1, c0 + nc - 1), max(0, r0), min(self.rows - 1, r0 + nr - 1)))
                continue
            hw, hl = hb[2] - hb[0], hb[3] - hb[1]
            gw, gl = hw * float(self.cfg["driver_zone_ratio"]), hl * float(self.cfg["driver_zone_len_ratio"])
            rect = [hb[0] - gw, hb[1] - gl, hb[2] + gw, hb[3] + gl]
            cc, rr = self.cols_of(rect), self.rows_of(rect)
            if cc and rr:
                # 헤드가 걸친 열(작아서 1/3씩 못 걸치면 헤드 가운데가 있는 열)보다는 좁히지 않음
                yc, xc = (hb[1] + hb[3]) / 2.0, (hb[0] + hb[2]) / 2.0
                mid = next(((i, i) for i in range(self.ncols) if self.X(i, yc) <= xc < self.X(i + 1, yc)), None)
                hc = self.cols_of(hb) or mid or cc
                cc = (min(cc[0] + trim, hc[0]), max(cc[1] - trim, hc[1]))
                out.append((cc[0], cc[1], rr[0], rr[1]))
        return out

    def _drv_lane(self, cells, D):
        """(grid_driver_lane_cols, 12/22 현장 요청) 운전자 하차 칸의 열을 작업 칸 D의 열로 바꾸고 행은 그대로 둡니다. 바꾼 뒤 같아진
        칸은 하나만 남깁니다. 하차 칸을 만드는 다섯 곳(update, update_plc, use_unit_heads, keep_exit_head, add_edge_drivers)이
        view["DRV"]에 넣기 전에 불러 판정·화면·로그가 같은 칸을 씁니다. 작업 차선 것인지는 칸을 만들기 전에 _in_work_lane이 가립니다."""
        if not self.cfg.get("grid_driver_lane_cols", True) or not D:
            return cells
        return list(dict.fromkeys((D[0], D[1], r0, r1) for _, _, r0, r1 in cells))

    def _in_work_lane(self, box, D):
        """(grid_driver_lane_cols) 하차 칸을 만들 상자(헤드, 화면 끝 칸은 샤시)가 작업 차선에 섰는지: 상자가 선 점선 칸(_ground_lane
        cells, 밀리지 않는 쪽 끝 기준)이 작업 칸 D의 열 안이어야 함. vision_grid lanes(226)가 D를 품는 차선을 적었으면 그 차선의 다른
        점선 칸도 같은 차선. 키운 칸(5열)이 D와 겹치는지로 보면 바로 옆 차선 헤드의 행에 작업 차선 열로 칸이 생김(12/22 총괄 리뷰).
        _ground_lane(box)을 lanes째로 쓰지 않는 까닭: 차선 밖 상자를 가장 가까운 차선으로 붙여 차선 사이 빈 칸의 헤드가 남음.
        설정을 끄면 늘 참(예전 그대로)."""
        if not self.cfg.get("grid_driver_lane_cols", True) or not D:
            return True
        c0, c1 = next(((a * self.split, b * self.split - 1) for a, b in self.lanes
                       if a * self.split <= D[0] and D[1] <= b * self.split - 1), (D[0], D[1]))
        g0, g1 = self._ground_lane(box, cells=True)
        return c0 <= g0 and g1 <= c1

    def _work_box(self):
        """작업 칸(D)을 덮는 상자(차선이 기울면 네 점의 바깥)."""
        q = self.quad(*self.view["D"])
        return [min(x for x, _ in q), min(y for _, y in q), max(x for x, _ in q), max(y for _, y in q)]

    def use_unit_heads(self, units):
        """영상 방식, HDS 켬 동안 지금 보이는 헤드(driver_heads)가 없으면: 샤시가 작업 칸(D)에 걸린 감시 중 YT가 마지막으로 검출한 헤드를
        3분 기억 헤드보다 먼저 씀. 그 헤드를 본 지 driver_unit_head_sec 안일 때만(유닛은 스프레더·짐만 보여도 남음, 12/10 사용자)."""
        sec = float(self.cfg.get("driver_unit_head_sec") or 0)
        v = self.view
        if not v or sec <= 0 or not (v.get("hds_on") and v.get("D")) or v.get("DRV_SRC") == "head":
            return
        work = self._work_box()
        heads = [yt_unit_head(u) for u in units if u["armed"] and u["chassis_source"] != "chassis_only"
                 and u.get("head_seen_ago") is not None and u["head_seen_ago"] <= sec
                 and _yt_intersection(u["chassis_box"], work) > 0 and not (self.vision is not None and self.vision.rear_unit(u["chassis_box"]))]
        heads = [h for h in heads if self._in_work_lane(h, v["D"])]   # 모두 옆 차선 헤드면 앞서 정한 칸(기억 헤드)을 그대로 둠
        if heads:
            v["DRV"], v["DRV_SRC"] = self._drv_lane(self._driver_cells(heads), v["D"]), "unit"

    def keep_exit_head(self):
        """(grid_driver_keep_exit) HDS 켬 동안: 작업 차선 차량진입의 헤드가 출구로 나갔고 그 YT가 선 적 있으면 나간 쪽 화면 끝에 하차 칸.
        차량진입이 꺼지거나 다음 YT로 바뀌면 exit가 비어 같이 꺼짐. 다른 하차 칸이 있으면 그대로 두되, grid_driver_exit_cells를 적었으면
        기억한 헤드 칸(unit·head_seen)을 이 칸으로 바꿈(나갔다 다시 들어와 보이는 헤드는 그대로)."""
        v = self.view
        if not (self.cfg.get("grid_driver_keep_exit") and v and v.get("hds_on") and v.get("D")):
            return
        size = self.cfg.get("grid_driver_exit_cells") or None
        if v["DRV"] and not (size and v.get("DRV_SRC") in ("unit", "head_seen")):
            return
        lid = self.flow[0] if self.flow is not None else self.wl
        e = self.entry.get(lid) or {}
        if not (e.get("on") and e["stood"] and "head" in e["exit"]):
            return
        if v["DRV"] and any(k["lane"] == lid and k["kind"] == "head" for k in self.etrk.values()):
            return   # 지금 그 차선에 헤드가 보임: 기억한 헤드 칸을 안 바꿈
        # 작업 칸 열 ±1 밖이면 다른 차선(마지막 작업 차선이 낡음)
        hb = e["exit_head"]
        cc = self.cols_of(hb)
        if not cc or cc[1] < v["D"][0] - 1 or cc[0] > v["D"][1] + 1:
            return
        if size:
            nc, nr = min(int(size[0]), self.ncols), min(int(size[1]), self.rows)
            c0 = min(max(0, (v["D"][0] + v["D"][1] + 1 - nc) // 2), self.ncols - nc)
            r0 = 0 if e["dir"] < 0 else self.rows - nr
            v["DRV"] = self._drv_lane([(c0, c0 + nc - 1, r0, r0 + nr - 1)], v["D"])
        else:
            v["DRV"] = self._drv_lane(self._driver_cells([hb], clip=False), v["D"])
        v["DRV_SRC"] = "exit"

    def add_edge_drivers(self, units):
        """헤드가 화면 밖에 있는 정차 YT(12/10 사용자 "안 보일 때는 폭 5 길이 3으로 헤드가 화면 밖으로 나간 위치로"): 감시 중이고 헤드를
        본 적 없으며(chassis_only) 샤시 한쪽 끝이 화면 위·아래 끝에서 헤드 길이 안이면, 그 화면 끝에 grid_driver_edge_cells [열, 행] 칸.
        열은 샤시 가운데 칸 기준(격자 안으로 밀어 크기 유지), 행은 그 끝에서부터. 두 끝이 다 닿으면 진행 방향 앞쪽 끝, 방향을 모르면 안 만듦.
        다른 하차 칸처럼 HDS 위험구역이 켜진 동안, 샤시가 작업 칸(D)에 걸린 YT만(12/10 21시 사용자 "HDS 위험구역 감지 때 켜지는 걸로")."""
        size = self.cfg.get("grid_driver_edge_cells") or None
        if not self.view or not size or self.W is None or not (self.view.get("hds_on") and self.view.get("D")):
            return
        if self.view.get("DRV_SRC") == "exit":
            return   # 같은 YT의 나간 헤드 자리 칸이 이미 있음
        work = self._work_box()
        nc, nr = min(int(size[0]), self.ncols), min(int(size[1]), self.rows)
        hl = float(self.cfg.get("head_len_px", 75.0)) * self.sy
        # 지금(3초 안) 보이는 헤드만: 들어올 때 입구 쪽에서 본 옛 헤드로 막으면 화면 밖에 선 진짜 헤드 쪽 칸이 없어짐(12/19 리뷰, 사람 놓침 재현)
        headed = [u["chassis_box"] for u in units if u["chassis_source"] != "chassis_only"
                  and u.get("head_seen_ago") is not None and u["head_seen_ago"] <= 3.0]
        add = []
        for u in units:
            if not u["armed"] or u["chassis_source"] != "chassis_only":
                continue
            cb = u["chassis_box"]
            if any(_yt_intersection(cb, b) >= 0.5 * min(_yt_box_area(cb), _yt_box_area(b)) and self._ground_lane(cb) == self._ground_lane(b)
                   for b in headed):
                continue   # 헤드를 본 YT에 실린 컨테이너가 따로 잡힌 것(216 12/19 14:19:41: 헤드는 아래인데 화면 위 끝에 하차 칸)
            if _yt_intersection(cb, work) <= 0 or not self._in_work_lane(cb, self.view["D"]):
                continue   # 작업 칸에 안 걸린 YT(옆 차선에 선 것)
            vs = getattr(self, "vision", None)
            if vs is not None and vs.rear_unit(cb):
                continue   # 작업 YT 뒤에서 기다리는 YT(12/21 사용자: 하차 구역은 작업 YT에만)
            top, bottom = cb[1] <= hl, cb[3] >= self.H - hl
            if top and bottom:
                d = self.work_dir()
                if d is None:
                    continue
                top, bottom = d < 0, d > 0
            if not (top or bottom):
                continue
            r0 = 0 if top else self.rows - nr
            yc = (r0 + nr / 2.0) * self.rh()
            xc = (cb[0] + cb[2]) / 2.0
            ci = next((i for i in range(self.ncols) if self.X(i, yc) <= xc < self.X(i + 1, yc)), None)
            if ci is None:
                continue
            c0 = min(max(0, ci - (nc - 1) // 2), self.ncols - nc)
            add.append((c0, c0 + nc - 1, r0, r0 + nr - 1))
        add = self._drv_lane(add, self.view["D"])
        if add:
            self.view["DRV"] = list(dict.fromkeys(list(self.view["DRV"]) + add))
            self.view["DRV_SRC"] = self.view.get("DRV_SRC") or "edge"

    def _grab_op(self, grab, ratio):
        """짐 상태로 작업 종류를 정함: 짐 집은 스프레더가 다가오면 양하, 빈 스프레더가 오고 착지 자리에 컨테이너가 서 있으면(앞 3초의
        70% 넘게) 선적. 모르면 그대로 둠. 양하로 정한 사이클은 짐 상태가 잠깐 빈 스프레더로 보여도 낮추지 않습니다(HDS를 덜 켜지 않게)."""
        if grab is True:
            self.op, self.op_src = "DISCHARGE", "grab"
        elif grab is False and ratio >= 0.7 and not (self.op_src == "grab" and self.op == "DISCHARGE"):
            self.op, self.op_src = "LOAD", "grab"

    def _set_phase(self, phase, t, why):
        if phase != self.phase:
            logger.info(f"[YT GRID] {self.name} 단계 {self.phase} → {phase}: {why}")
            self.phase = phase

    def _traffic(self, t, objects, hang):
        """차 진행 차로: 달리는 YT(헤드·샤시·스프레더 밑이 아닌 컨테이너) 열 × 차 앞쪽 끝부터 진행 방향 화면 끝 행. 작업 칸을 달린 방향을
        모으고 작업 열 ±1칸 헤드 경로(하차 구역)를 기록합니다.
        달림은 상자가 통째로(앞뒤 끝이 같은 쪽으로) 2초에 한 행 넘게 움직일 때만 봅니다(_rigid_dir). 헤드가 보이는 YT는 헤드와 붙은 샤시·짐을
        한 대로 묶어 헤드가 달릴 때만 달린다고 보고, 헤드 쪽이 달리는 쪽이면 전진, 반대면 후진입니다. 어느 쪽이든 실제로 달리는 쪽 끝부터
        구역을 그립니다(12/10 4-2 19:11 서 있는 YT의 짐 상자가 20ft 둘에서 40ft 하나로 바뀌며 가운데만 내려가 뒤쪽에 구역이 생김.
        사용자 "1이랑 2로, 후진이어도 헤드랑 샤시가 같이 잡히니 판별")."""
        cfg = self.cfg
        head_names = set(cfg["head_classes"])
        names = head_names | set(cfg["empty_chassis_classes"]) | set(cfg["container_classes"])
        work = self.cols_of(self._lane_land()) if self.vision.lanes else None
        rh, alive, cur, raw, young = self.rh(), set(), {}, {}, set()
        for o in objects:
            if o.name not in names or (o.name in cfg["container_classes"] and hang(o.box)):
                continue
            tid = int(o.tid)
            alive.add(tid)
            q = self.trk[tid]
            q.append((t, (o.box[0] + o.box[2]) / 2, (o.box[1] + o.box[3]) / 2, list(o.box)))
            while q and t - q[0][0] > 2.0:
                q.popleft()
            last = [x for x in q if t - x[0] <= 1.0]
            bm = [float(np.median([x[3][k] for x in last])) for k in range(4)]
            self.seen[tid] = (t, bm, o.name)
            cur[tid] = (o.name in head_names, bm, self._rigid_dir(q, rh))
            raw[tid] = list(o.box)
            if q[-1][0] - q[0][0] < 1.0:
                young.add(tid)
            if o.name in head_names and work:
                cc = self.cols_of(bm)
                if cc and cc[1] >= work[0] - 1 and cc[0] <= work[1] + 1:
                    hp = self.hpath.setdefault(tid, [(bm[1] + bm[3]) / 2, 0.0, None, 0.0, 0.0, t])   # 끝: 처음 잡힌 시각
                    hp[1], hp[2], hp[3] = (bm[1] + bm[3]) / 2, bm, t
            if tid in self.hpath:   # 마지막으로 잡힐 때의 속도(최근 0.5초)
                old = next(x for x in q if t - x[0] <= 0.6)
                self.hpath[tid][4] = abs(q[-1][2] - old[2]) / max(0.1, t - old[0])
        groups = self._yt_groups(cur)
        members = {m for ms in groups.values() for m in ms}
        keep, still = bool(cfg.get("grid_op_from_yt")), {}   # 작업 차선 띠에 선 YT도 보이는 동안 차 진행 차로 유지(12/13 사용자)
        ent = keep and bool(cfg.get("grid_entry_state"))
        # 차량진입이면 선 YT 유지는 실제로 작업 차선(스프레더가 고른 차선의 점선 칸)에 선 것만: 넓힌 띠는 옆 차선까지 걸쳐 246 2→19건
        wl = self._ground_lane(self._lane_land(self.flow[0] if self.flow is not None else self.wl)) if ent and self.vision.lanes else None
        inwork = (lambda b: self._ground_lane(b) == wl) if ent else (lambda b: self._band(b) is not None)
        if ent and self.job_done:
            # 내려놓은(또는 빈 스프레더가 올라간) 뒤 그 작업이 끝남: 선 YT 앞 차 진행 차로를 남기지 않음(12/13 사용자, 216 08:48·09:01:
            # 스프레더가 떠난 뒤 YT 위에 놓인 컨테이너로 구역이 다시 생겨 울림). 달리는 YT는 그대로
            keep = False
        for tid, (is_head, bm, d) in cur.items():
            if tid in members:
                self.moving.pop(tid, None)   # 헤드가 보이는 YT의 샤시·짐은 헤드로 판단(상자가 바뀌어도 안 달림)
                continue
            box, rev, rbox = bm, None, raw[tid]
            if is_head:
                parts = [bm] + [cur[x][1] for x in groups.get(tid, [])]
                box = [min(p[0] for p in parts), min(p[1] for p in parts), max(p[2] for p in parts), max(p[3] for p in parts)]
                rparts = [rbox] + [raw[x] for x in groups.get(tid, [])]
                rbox = [min(p[0] for p in rparts), min(p[1] for p in rparts), max(p[2] for p in rparts), max(p[3] for p in rparts)]
                if not d and tid in young:
                    # 헤드 추적 번호가 1초 안에 새로 붙으면(달리는 헤드는 번호가 자주 바뀜, 236 20:14:47~49 194→199→200) 헤드만으로
                    # 달림을 못 보니, 묶인 짐·샤시가 모두 같은 쪽으로 통째로 달리면 그 방향을 씀
                    ds = {cur[x][2] for x in groups.get(tid, [])} - {0}
                    d = ds.pop() if len(ds) == 1 else 0
                rev = bool(d) and ((bm[1] + bm[3]) / 2 - (box[1] + box[3]) / 2) * d < 0
            if d:
                if tid not in self.moving and work and not rev:   # 후진은 차선 방향 표에 안 넣음
                    cc = self.cols_of(box)
                    if cc and cc[1] >= work[0] and cc[0] <= work[1]:
                        self.votes.append(d)
                if rev and (tid not in self.moving or self.moving[tid][2] != d):
                    logger.info(f"[YT GRID] {self.name} 후진하는 YT(헤드 {tid}, {'아래' if d > 0 else '위'}로): "
                                f"샤시 끝부터 차 진행 차로를 그림")
                self.moving[tid] = (t, box, d, rbox)
            elif tid in self.moving:
                self.moving[tid] = (self.moving[tid][0], box, self.moving[tid][2], rbox)
            elif keep and inwork(box):
                still[tid] = (box, rbox)   # 이 번호로 달린 적 없는 선 YT(번호가 자주 바뀜): 차선 방향으로 그림
            if self.flow is not None and not ent:   # 차량진입이면 해제는 차량진입 꺼짐(_entry)
                # 양하작업 해제 (a): 그 차선(실제 차선 2열) YT가 앞으로(후진 아님) 달려 뒤 끝이 착지 자리 앞 끝을 지남. 헤드만 보이면 안 셈
                # (샤시가 매달린 컨테이너에 가려 헤드 상자만 조금 움직여도 지난 것으로 보임). 헤드 없는 상자는 차선 방향과 같을 때만 앞
                land = self._lane_land(self.flow[0])
                if d and (not is_head or groups.get(tid)) and ((not rev) if is_head else d == self.lane_dir()) \
                        and self._ground_lane(rbox) == self._ground_lane(land):
                    self.fwd[tid] = (rbox, d)
                    if (rbox[1] > land[3]) if d > 0 else (rbox[3] < land[1]):
                        self._flow_end(t, f"YT {tid} 앞으로 달려 뒤 끝이 착지 자리 앞 끝을 지남")
                else:
                    self.fwd.pop(tid, None)
        for tid, (b, d) in list(self.fwd.items()):
            if tid not in alive:
                self.fwd.pop(tid, None)   # 해제(_flow_end)가 fwd를 비웠을 수 있음
                if self.flow is not None and ((b[3] >= self.H - 6) if d > 0 else (b[1] <= 6)):
                    self._flow_end(t, f"YT {tid} 앞으로 달리다 화면 끝으로 나감")
        for tid in list(self.moving):
            if tid not in alive or (t - self.moving[tid][0] > 3.0 and not (keep and inwork(self.moving[tid][1]))):
                del self.moving[tid]
        for tid in list(self.seen):
            if t - self.seen[tid][0] > 5.0:
                del self.seen[tid]
                self.trk.pop(tid, None)
        out, ends, d0 = {}, {}, self.lane_dir()
        for tid, (_, b, dirn, rb) in [*self.moving.items(), *((k, (None, b, d0, rb)) for k, (b, rb) in still.items() if d0)]:
            if tid not in groups:
                # 헤드가 안 보이는 YT: 앞에 붙은 샤시·컨테이너까지 한 대로 봄(216 12/19 05:50: 컨테이너 앞 자기 샤시 위에 구역이 생겨 울림).
                # 지금 달리는 중이면 같은 쪽으로 지금(0.3초 안) 같이 달리는 것만, 앞에 멈춘 다른 YT는 뺌(236 12/20 08:43: 20ft 둘 실은 YT의 앞 20ft 위에 뒤 20ft의 구역이 생겨 울림)
                run = tid not in still and self.moving[tid][0] >= t
                rb = self._join_parts(rb, [r for k, r in raw.items() if k != tid and k not in groups and k not in members
                                           and (not run or k in self.moving and t - self.moving[k][0] <= 0.3 and self.moving[k][2] == dirn)])
            # 열은 차가 실제로 선 차선(점선 한 칸, 1초 가운데 상자로), 행은 지금 상자 앞 끝부터(1초 가운데값은 달리는 만큼 뒤처짐)
            cc, rr = self.cols_of(b) and self._ground_lane(b, cells=True), self.rows_of(rb)
            if cc and rr:
                out[tid] = (cc[0], cc[1], rr[1], self.rows - 1) if dirn > 0 else (cc[0], cc[1], 0, rr[0])
                ends[tid] = (cc, dirn, rb)
        # 같은 차선·같은 방향 구역을 가진 앞 YT가 있으면 그 YT 뒤 끝이 든 행까지만(1호기 12/21 01:38:13·01:56:50: 뒤에 들어온 YT의 구역이
        # 앞에 선 YT 컨테이너 옆까지 뻗어 그 앞 끝 작업자가 울림). 두 차 사이는 남김(12/19 사용자), 겹쳐 붙은 앞 YT는 안 자름
        rh = self.rh()
        for tid, (cc, dirn, rb) in ends.items():
            ahead = [e[2] for k, e in ends.items() if k != tid and e[0] == cc and e[1] == dirn
                     and ((e[2][1] >= rb[3]) if dirn > 0 else (e[2][3] <= rb[1]))]
            if ahead:
                c0, c1, r0, r1 = out[tid]
                if dirn > 0:
                    r1 = max(r0, min(self.rows - 1, int(min(e[1] for e in ahead) // rh)))
                else:
                    r0 = min(r1, max(0, int(max(e[3] for e in ahead) // rh)))
                out[tid] = (c0, c1, r0, r1)
        return out

    def _ground_lane(self, box, cells=False):
        """달리는 차가 실제로 선 차선의 열 (c0, c1): 점선 한 칸이 차선 하나(vision_grid lanes가 있으면 그 차선). cells면 lanes를 안 쓰고
        늘 점선 한 칸(2열): 차 진행 차로 구역(12/13 사용자 "차가 지나다니는 차선은 그리드상 2칸", 226 lanes [[0,2],[3,5]]면 4열이 됐음).
        위에서 비스듬히 봐서 차 상자는 높이만큼 한쪽으로 넓게 잡혀(236 차선 하나 = 2열인데 상자가 4열에 걸침, 12/10 사용자 "실제 차선
        차폭 2칸인데 4칸으로 잡음"), 밀리지 않는 쪽 상자 끝(땅에 닿은 차 옆면)에서 점선 칸 폭 0.3만큼 들어간 점이 든 차선을 고릅니다.
        밀리는 쪽을 모르면(self.lean 0) 상자와 가장 많이 겹친 차선."""
        y = (box[1] + box[3]) / 2.0
        spans = (None if cells else self.lanes) or [(k, k + 1) for k in range(len(self.dash_bounds) - 1)]
        xs = [(self.X(a * self.split, y), self.X(b * self.split, y), a, b) for a, b in spans]
        if self.lean:
            g = float(np.median([(xb - xa) / (b - a) for xa, xb, a, b in xs]))
            p = box[0] + 0.3 * g if self.lean > 0 else box[2] - 0.3 * g
            best = min(xs, key=lambda s: 0.0 if s[0] <= p <= s[1] else min(abs(p - s[0]), abs(p - s[1])))
        else:
            best = max(xs, key=lambda s: min(box[2], s[1]) - max(box[0], s[0]))
        return best[2] * self.split, best[3] * self.split - 1

    def _rigid_dir(self, q, rh):
        """2초 기록 q(t, cx, cy, 상자)의 상자가 통째로 세로로 한 행(rh) 넘게 움직였으면 방향(+1 아래, -1 위), 아니면 0.
        앞뒤 끝이 둘 다 같은 쪽으로 rh 넘게 움직여야 하고, 화면 끝(6px 안)에 걸린 끝은 잘린 것이라 반대쪽 끝만 봅니다.
        한쪽 끝만 늘거나 줄면(짐 상자 20ft 둘 ↔ 40ft 하나, 가려짐) 달림이 아닙니다. 2초 창의 앞 절반·뒤 절반 모두 같은 쪽으로
        rh/4 넘게 움직여야 해서, 한 번에 뛴 상자(추적 번호가 옆 상자로 옮겨 감, 화면 끝에 걸친 상자의 크기 바뀜)도 달림이 아닙니다."""
        if len(q) < 3:
            return 0
        (t0, x0, _, b0), (t1, x1, _, b1) = q[0], q[-1]
        top_ok = b0[1] > 6 and b1[1] > 6
        bot_ok = b0[3] < self.H - 6 and b1[3] < self.H - 6
        dt, db = b1[1] - b0[1], b1[3] - b0[3]
        if top_ok and bot_ok:
            if dt * db <= 0 or min(abs(dt), abs(db)) < rh:
                return 0
            pos = lambda b: (b[1] + b[3]) / 2
        elif top_ok:
            pos = lambda b: b[1]   # 아래 끝이 화면 끝에 걸림
        elif bot_ok:
            pos = lambda b: b[3]   # 위 끝이 화면 끝에 걸림
        else:
            return 0
        mid = min(q, key=lambda x: abs(x[0] - (t0 + t1) / 2))[3]
        d1, d2 = pos(mid) - pos(b0), pos(b1) - pos(mid)
        dy = d1 + d2
        if abs(dy) < rh or abs(dy) < 2 * abs(x1 - x0) or d1 * d2 <= 0 or min(abs(d1), abs(d2)) < rh / 4:
            return 0
        return 1 if dy > 0 else -1

    @staticmethod
    def _yt_groups(cur):
        """헤드 추적 번호 → 같은 YT로 묶은 샤시·컨테이너 번호들. 헤드와 가로로 (좁은 폭의) 절반 넘게 겹치고, 헤드나 이미 묶인 상자와
        세로 틈이 좁은 폭 안이면 붙입니다(가까운 것부터, 한 상자는 헤드 하나에만, 헤드끼리는 안 묶음). 12/10 탑 3대 기록에서 헤드와
        바로 뒤 짐·샤시 틈은 좁은 폭의 0.4~0.9배(236 20ft 둘 실은 YT 71px = 0.6배), 다른 차는 1.1배 넘어서 폭 하나로 자릅니다
        (절반이던 때는 짐이 따로 달려 구역이 차 가운데부터 생김)."""
        heads = {tid: v[1] for tid, v in cur.items() if v[0]}
        rest = {tid: v[1] for tid, v in cur.items() if not v[0]}
        groups = {h: [] for h in heads}
        while rest:
            best = None
            for tid, b in rest.items():
                for h, hb in heads.items():
                    w = min(hb[2] - hb[0], b[2] - b[0])
                    if min(hb[2], b[2]) - max(hb[0], b[0]) < 0.5 * w:
                        continue
                    gap = min(max(0.0, max(p[1], b[1]) - min(p[3], b[3])) for p in [hb] + [cur[x][1] for x in groups[h]])
                    if gap <= w and (best is None or gap < best[0]):
                        best = (gap, tid, h)
            if best is None:
                break
            groups[best[2]].append(best[1])
            del rest[best[1]]
        return groups

    def _join_parts(self, box, rest):
        """헤드가 안 보이는 선 YT의 box에 같은 YT의 샤시·컨테이너를 이어 붙인 상자(열은 box 그대로). 땅에 닿은 쪽 옆선(_ground_lane과 같은 쪽)
        차이가 좁은 폭의 절반(과 점선 한 칸 폭의 절반) 안이고 세로 틈이 좁은 폭의 0.3 안일 때만 붙임. 216 12/19 실측은 옆선 19px·틈 23px(0.2배)까지이고,
        _yt_groups처럼 틈을 폭 하나까지 두면 기울어 겹쳐 보이는 옆 차선 YT나 줄 선 앞 YT가 붙어 그 사이 사람을 놓침."""
        box, rest = list(box), list(rest)
        g = float(np.median([self.X(i + self.split, box[1]) - self.X(i, box[1]) for i in range(0, self.ncols, self.split)]))
        while True:
            for b in rest:
                w = min(box[2] - box[0], b[2] - b[0])
                dl, dr = abs(b[0] - box[0]), abs(b[2] - box[2])
                side = dl if self.lean > 0 else dr if self.lean < 0 else max(dl, dr)
                if side <= 0.5 * min(w, g) and max(box[1], b[1]) - min(box[3], b[3]) <= 0.3 * w:
                    break
            else:
                return box
            rest.remove(b)
            box = [box[0], min(box[1], b[1]), box[2], max(box[3], b[3])]

    def _head_mem(self, t, heads=()):
        """운전자 하차 구역 헤드: 작업 열 ±1칸, 착지 자리 앞쪽 끝 근처(뒤로 1.5헤드 ~ 앞으로 2.5헤드)에서 멈춘 채(사라지기 전 0.5초 속도
        20px/초 이하) 마지막으로 잡힌 헤드를 3분 기억(화면 끝에 걸려 선 것 포함, 그 뒤 가려져도). 20px/초 넘게 움직이던 채 앞쪽 화면 끝에서
        사라진 헤드는 화면 밖으로 나간 것이라 안 씀(사용자 12/09), 기억한 자리에서 출발해 나갔으면 기억도 지움(작업 YT가 떠남)."""
        d, land = self.work_dir(), (self._lane_land() if self.vision.lanes else None)
        if d is None or land is None:
            return
        if self.head_mem is not None and self.head_mem[2] != d:
            # 진행 방향(앞쪽 끝)이 바뀌면 그 전 방향으로 고른 헤드는 반대쪽 끝 자리일 수 있음(12/10 236: 재시작 직후 설정값 -1로 화면 위 헤드를
            # 기억 → 실제 방향 +1인 YT의 하차 구역이 화면 맨 위에 그려짐)
            logger.info(f"[YT GRID] {self.name} 하차 구역 헤드 기억 지움: 진행 방향이 바뀜({self.head_mem[2]:+d} → {d:+d})")
            self.head_mem = None
        if heads and self.head_mem is not None:
            # (grid_head_mem_refresh) 작업 열 ±1칸에 보이는 헤드(heads, 점수 vision_head_score 이상)가 다 기억 자리와 다르면(IoU 0.5 미만)
            # 기억을 지움. 기억 때까지의 예전 추적 번호로는 다시 안 세우고, 지금 헤드가 멈춘 채 착지 앞 끝 근처면 아래에서 새로 기억
            work, cols = self.cols_of(land), [self.cols_of(b) for b in heads]
            inlane = [b for b, cc in zip(heads, cols) if cc and work and cc[1] >= work[0] - 1 and cc[0] <= work[1] + 1]
            if inlane and all(calculate_iou(b, self.head_mem[1]) < 0.5 for b in inlane):
                logger.info(f"[YT GRID] {self.name} 하차 구역 헤드 기억 지움: 같은 차선에 다른 자리 헤드가 보임")
                self.head_mem, self.head_gone = None, max(self.head_gone, self.head_mem[0])
        hl = float(self.cfg.get("head_len_px", 75.0)) * self.sy
        front = land[3] if d > 0 else land[1]
        near = lambda b: -1.5 * hl <= ((b[1] + b[3]) / 2 - front) * d <= 2.5 * hl
        edge = lambda b: b[3] >= self.H - 6 if d > 0 else b[1] <= 6
        for tid, (fy, ly, lb, lt, vel, t0) in list(self.hpath.items()):
            if t - lt > 300.0:
                del self.hpath[tid]
                continue
            if lb is None:
                continue
            moving = vel > 20.0 * self.sy
            if t - lt > 1.5 and moving and edge(lb):
                if self.head_mem is not None and lt >= self.head_mem[0] and \
                        abs(fy - (self.head_mem[1][1] + self.head_mem[1][3]) / 2) < hl:
                    self.head_mem, self.head_gone = None, lt
                    logger.info(f"[YT GRID] {self.name} 하차 구역 헤드 기억 지움: 그 자리에서 출발해 화면 밖으로 나감")
                del self.hpath[tid]
                continue
            if moving or not near(lb) or lt - t0 < 0.5:
                continue   # 0.5초 안 된 헤드는 속도를 몰라 0으로 보이므로 멈춘 헤드로 안 봄(들어오며 처음 잡힌 헤드)
            if lt <= self.head_gone:
                continue   # 떠난 YT가 멈춰 있을 때의 예전 추적 번호(12/11 4-2 23:35: 지운 기억이 다음 프레임에 되살아나 빈 차선에 하차 구역)
            if self.head_mem is None or lt >= self.head_mem[0]:
                self.head_mem = (lt, lb, d)
        if self.head_mem is not None and t - self.head_mem[0] > 180.0:
            self.head_mem = None

    def zones(self, drop):
        """사람 진입 판정·화면에 쓰는 구역 [(YT 상태, 네 점)]: 작업+옆 위험구역(HDS 켬 동안), 운전자 하차(hds_kind driver), 차 진행 차로."""
        v, out = self.view, []
        if not v:
            return out
        box = drop.get("box") or v.get("F")
        if v["hds_on"] and v["D"]:
            work = self.quad(*v["D"])
            wait = self.flow is not None and self.sure_t < self.flow[1]   # 이 양하작업을 켠 뒤 확인된 스프레더가 아직 없음: 알람만 미룸
            first = bool(self.cfg.get("grid_driver_hds_first"))
            out.append(({"uid": None, "cycle": drop.get("carry", 0), "chassis_box": box, "plc": None, "grid": "work", "first": first, "wait": wait}, work))
            for rng in v["DRV"]:   # 운전자 하차 칸도 HDS 켬 동안만(12/10 21시 사용자, 19:59 "정차하면 바로"를 되돌림)
                out.append(({"uid": None, "cycle": drop.get("carry", 0), "chassis_box": box, "plc": None, "hds_kind": "driver",
                             "grid": "driver", "cut": work if first else None, "wait": wait}, self.quad(*rng)))
        for tid, rng in v["T"].items():
            q = self.quad(*rng)
            out.append(({"uid": f"T{tid}", "cycle": 0, "chassis_box": [q[0][0], q[0][1], q[2][0], q[2][1]], "plc": None,
                         "grid": "traffic", "lean": self.lean}, q))
        return out

    # ---------- 카메라 밀림 ----------
    def check_drift(self, t, frame):
        """grid_drift_check_sec마다 한 장으로 흰 점선 열 이동을 재고, 3번 이어 grid_drift_min_px 넘으면 격자와 학습 지도를 같이 옮깁니다."""
        period = float(self.cfg.get("grid_drift_check_sec") or 0)
        if period <= 0 or frame is None or (self.drift_t is not None and t - self.drift_t < period):
            return
        self.drift_t = t
        self._scale((frame.shape[1], frame.shape[0]))
        try:
            small = frame if (self.sx, self.sy) == (1.0, 1.0) else cv2.resize(frame, (int(self.ref_w), int(self.ref_h)))
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            th = cv2.morphologyEx(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), cv2.MORPH_TOPHAT,
                                  cv2.getStructuringElement(cv2.MORPH_RECT, (31, 31)))
            n, _, st, cen = cv2.connectedComponentsWithStats(((th > 40) & (hsv[..., 1] < 70)).astype(np.uint8), 8)
        except cv2.error:
            return
        dxs = []
        for i in range(1, n):
            if 25 <= st[i][3] <= 220 and 3 <= st[i][2] <= 22 and st[i][3] >= 3 * st[i][2]:
                x, y = cen[i]
                dd = [x - (b["x"] + self.offset + b["slope"] * (y - self.ref_h / 2)) for b in self.dash_bounds[1:10]]
                j = int(np.argmin(np.abs(dd)))
                if abs(dd[j]) <= 25:
                    dxs.append(dd[j])
        if len(dxs) < 8:
            return
        dx = float(np.median(dxs))
        if abs(dx) < float(self.cfg.get("grid_drift_min_px", 6.0)):
            self.drift_hits = []
            return
        self.drift_hits.append(dx)
        if len(self.drift_hits) < 3:
            return
        dx, self.drift_hits = float(np.median(self.drift_hits)), []
        if abs(dx) > float(self.cfg.get("grid_drift_max_px", 40.0)):
            logger.warning(f"[YT GRID] {self.name} 카메라가 {dx:+.0f}px 밀린 것 같아 격자를 옮기지 않음(기준 "
                           f"{self.cfg.get('grid_drift_max_px')}px 넘음, 격자·학습 지도를 다시 배워야 함)")
            return
        self.shift(dx)
        logger.info(f"[YT GRID] {self.name} 카메라 밀림 {dx:+.1f}px: 격자·착지 자리·고정물을 같이 옮김(지금 격자 이동 {self.offset:+.1f}px)")

    def shift(self, dx):
        """격자와 학습 지도(착지 자리·차선 띠·고정물·세우는 자리)를 ref px dx만큼 같이 옮깁니다."""
        self.offset += dx
        fx = dx * self.sx
        sh = lambda b: [b[0] + fx, b[1], b[2] + fx, b[3]]
        for ln in self.vision.lanes:
            ln["x_band"] = [ln["x_band"][0] + fx, ln["x_band"][1] + fx]
            ln["landing"] = {k: sh(v) for k, v in ln["landing"].items()}
        self.vision.fixed = [sh(b) for b in self.vision.fixed]
        self.vision.parking = [sh(b) for b in self.vision.parking]


def _selfcheck_hds_work_lane():
    """자체 검사(앱은 안 부름. 손으로, 사본 폴더에서 그 폴더를 현재 폴더로 두고(불러오면 모듈 옆 system_config.json을 다시 쓰고 현재 폴더에
    로그 폴더가 생김): python3 -c "import multi_event_port as m; m._selfcheck_hds_work_lane()"):
    기본 설정(grid_work_lane_pad_cols 0)이면 영상 방식(_work_lane_cols)·PLC 방식(_plc_work_cols) 모두 작업 칸 W = 위험구역 D = 작업 차선
    2열이고 격자 양 끝 차선에서도 2열(12/22 현장 요청). 1을 주면 4열(끝 차선은 영상 3열·PLC 4열)로 돌아와 이 값이 폭을 정함도 봅니다.
    lanes를 적은 격자(226)에서 그 차선 YT를 못 봤을 때의 길도 2열인지, lanes가 없는 격자는 고르는 칸이 전과 같은지도 봅니다."""
    class _V:
        lanes = []

    def cols(pad, k, plc):
        cfg = dict(YT_DEFAULT_CONFIG) if pad is None else dict(YT_DEFAULT_CONFIG, grid_work_lane_pad_cols=pad)
        g = YTGridZones({"bounds": [{"x": 100 + 100 * i, "slope": 0.0} for i in range(11)]}, _V(), cfg, "selfcheck")
        g._scale((1280, 720))
        box = [105 + 100 * k, 200, 195 + 100 * k, 500]   # 점선 k번째 칸(열 2k~2k+1)에 선 YT·착지 상자
        if plc:
            g.etrk = {1: {"lane": f"{2 * k}-{2 * k + 1}", "kind": "chassis", "box": box}}
        W, D = g._work_cells(g._plc_work_cols(f"{2 * k}-{2 * k + 1}") if plc else g._work_lane_cols(box), g.rows_of(box))
        assert W == D, (pad, k, plc, W, D)
        return W[:2]

    for plc in (False, True):
        for k in (0, 4, 9):
            assert cols(None, k, plc) == (2 * k, 2 * k + 1), (k, plc, cols(None, k, plc))
        assert cols(1, 4, plc) == (7, 10), (plc, cols(1, 4, plc))
    assert cols(1, 0, False) == (0, 2) and cols(1, 9, False) == (17, 19) and cols(1, 0, True) == (0, 3) and cols(1, 9, True) == (16, 19)

    # lanes 격자(226 꼴, 차선 = 점선 2칸): 그 차선 YT를 못 봤을 때(_plc_work_cols None)의 영상·update·update_plc 길도 2열
    def lgrid(lean):
        g = YTGridZones({"bounds": [{"x": 100 + 100 * i, "slope": 0.0} for i in range(11)], "lanes": [[0, 2], [3, 5]]},
                        _V(), dict(YT_DEFAULT_CONFIG, grid_op_from_yt=True, grid_entry_state=True), "selfcheck")
        g._scale((1280, 720))
        g.lean = lean
        return g

    F = [410, 200, 590, 500]   # 차선 점선 3~5(열 6~9) 가운데, 폭 1.8칸(226 F 꼴)
    for lean, want in ((0, (6, 7)), (1, (6, 7)), (-1, (8, 9))):
        g = lgrid(lean)
        assert g._plc_work_cols("6-9") is None
        assert g._work_lane_cols(F) == want, (lean, g._work_lane_cols(F))                    # 영상 방식
        assert g._work_lane_cols(F, (6, 9)) == want, (lean, g._work_lane_cols(F, (6, 9)))    # update의 PLC 길
        drop = {"box": F, "T": None, "hds_open": True, "open": False, "lane": None}
        g.update_plc(0.0, drop, [], (1280, 720), entry=False)
        assert g.view["W"] is None                                                           # 차량진입 없으면 구역 없음(그대로)
        g.entry["6-9"] = {"on": True}
        g.update_plc(0.1, drop, [], (1280, 720), entry=False)
        assert g.view["W"][:2] == g.view["D"][:2] == want, (lean, g.view["W"])
        g.cfg = dict(g.cfg, grid_op_from_yt=False)                                           # 차량진입을 안 쓰는 카메라
        g.update_plc(0.2, drop, [], (1280, 720))
        assert g.view["W"][:2] == want, (lean, g.view["W"])
    # PLC 방식에서 YT가 보일 때(_plc_work_cols)도 같은 칸: 왼쪽으로 기울어 왼쪽 점선 칸까지 덮은 실린 컨테이너 상자(가운데는 6~7열),
    # 샤시만 잡힌 상자, 헤드 모두 밀리지 않는 쪽(lean -1이면 오른쪽) 칸. lean 0·+1에서도 차선(6~9열) 밖으로 안 나감. pad 1이면 예전 폭
    wide, chas, head = [400, 200, 580, 500], [510, 200, 590, 500], [520, 100, 580, 160]
    for lean in (-1, 0, 1):
        for kind, box in (("chassis", wide), ("chassis", chas), ("head", head)):
            g = lgrid(lean)
            g.etrk = {1: {"lane": "6-9", "kind": kind, "box": box}}
            c = g._plc_work_cols("6-9")
            assert c in ((6, 7), (8, 9)) and (lean != -1 or c == (8, 9)), (lean, kind, box, c)
            assert c == g._work_lane_cols(box, (6, 9)), (lean, kind, c)          # YT를 못 봤을 때의 길과 같은 규칙
            g.etrk = {}
            assert g._plc_work_cols("6-9") == c                                 # 안 보이면 마지막으로 정한 칸(그대로)
            g.cfg = dict(g.cfg, grid_work_lane_pad_cols=1)
            g.etrk = {1: {"lane": "6-9", "kind": kind, "box": box}}
            assert g._plc_work_cols("6-9") == (c[0] - 1, c[1] + 1), (lean, kind)
    # update_plc 길도 YT가 선 칸(F는 왼쪽 칸 6~7열, 샤시는 8~9열): 그 길에서 _plc_work_cols를 빼면 F 칸이 나와 잡힘(12/22 리뷰)
    g = lgrid(-1)
    g.etrk = {1: {"lane": "6-9", "kind": "chassis", "box": [510, 200, 590, 500]}}
    g.entry["6-9"] = {"on": True}
    g.update_plc(0.0, {"box": [410, 200, 520, 500], "T": None, "hds_open": True, "open": False, "lane": None}, [], (1280, 720), entry=False)
    assert g.view["W"][:2] == g.view["D"][:2] == (8, 9), g.view
    # 실제 길에서도 차선 안으로 맞춤: YT를 봤을 때(_plc_work_cols)와 update_plc에서 못 봤을 때, 상자가 차선 밖 칸에 걸려도 차선 6~9열 안
    for lean, box, want in ((-1, [540, 200, 720, 500], (8, 9)), (1, [280, 200, 460, 500], (6, 7))):
        g = lgrid(lean)
        g.etrk = {1: {"lane": "6-9", "kind": "chassis", "box": box}}
        assert g._plc_work_cols("6-9") == want, (lean, g._plc_work_cols("6-9"))
    g = lgrid(-1)
    g.entry["6-9"] = {"on": True}
    g.update_plc(0.0, {"box": [540, 200, 720, 500], "T": None, "hds_open": True, "open": False, "lane": None}, [], (1280, 720), entry=False)
    assert g.view["W"][:2] == (8, 9), g.view
    # 밀리지 않는 쪽 끝이 차선 밖 칸에 걸려도 그 차선 안 칸(226 차선 사이 빈 칸으로 안 나감), 차선을 모르면 F가 놓인 칸
    g = lgrid(1)
    assert g._work_lane_cols([280, 200, 460, 500], (6, 9)) == (6, 7) and g._work_lane_cols([280, 200, 460, 500]) == (4, 5)
    g = lgrid(-1)
    assert g._work_lane_cols([540, 200, 720, 500], (6, 9)) == (8, 9) and g._work_lane_cols([540, 200, 720, 500]) == (10, 11)
    # lanes가 없는 격자(216·236·246)는 고르는 칸이 전과 같음: _ground_lane의 cells 여부가 결과를 안 바꿈
    for lean in (-1, 0, 1):
        g = lgrid(lean)
        g.lanes = []
        for x in range(60, 1100, 7):
            for w in (60, 90, 135, 180):
                b = [x, 200, x + w, 500]
                assert g._ground_lane(b) == g._ground_lane(b, cells=True), (lean, b)

    # 운전자 하차 칸(grid_driver_lane_cols): 켜면 다섯 가지 모두 열 = 작업 칸 열·행 그대로·다른 차선 헤드 칸 없음, 끄면 예전 칸
    class _V2(_V):
        rear_unit = staticmethod(lambda box: False)

    def drv(on, lanes, kind):
        grid = dict({"bounds": [{"x": 100 + 100 * i, "slope": 0.0} for i in range(11)]}, **({"lanes": lanes} if lanes else {}))
        g = YTGridZones(grid, _V2(), dict(YT_DEFAULT_CONFIG, grid_driver_lane_cols=on), "selfcheck")
        g._scale((1280, 720))
        g.lean = 0
        D, F = (8, 9, 6, 12), [505, 200, 595, 500]
        head, far = [520, 100, 580, 160], [820, 300, 880, 360]   # 작업 차선(열 8~9) 헤드 / 세 칸 옆 차선 헤드(행도 다름: 열만 옮기면 칸이 둘)
        g.view = {"hds_on": True, "W": D, "D": D, "T": {}, "DRV": [], "DRV_SRC": None}
        unit = {"armed": True, "chassis_source": "detected", "head_seen_ago": 1.0, "chassis_box": F}
        if kind == "head":     # update의 head·head_seen과 같은 호출(update 전체는 아래 upd·upd226)
            return g._drv_lane(g._driver_cells([h for h in (head, far) if g._in_work_lane(h, D)]), D)
        if kind == "plc":
            g.update_plc(0.0, {"box": F, "T": None, "hds_open": True, "open": False, "lane": None}, [head, far], (1280, 720))
            assert g.view["D"][:2] == (8, 9), g.view["D"]
        elif kind == "unit":
            g.use_unit_heads([dict(unit, head_box=head), dict(unit, head_box=far)])
        elif kind == "exit":
            g.wl, g.entry = 0, {0: {"on": True, "stood": True, "exit": {"head"}, "exit_head": [520, 0, 580, 40], "dir": -1}}
            g.keep_exit_head()
        elif kind == "edge":
            g.add_edge_drivers([dict(unit, chassis_source="chassis_only", head_seen_ago=None, chassis_box=[505, 0, 595, 400])])
        return list(g.view["DRV"])

    old = {"head": [(7, 11, 1, 5), (13, 17, 7, 11)], "exit": [(7, 10, 0, 1)], "edge": [(7, 11, 0, 2)]}
    for lanes in (None, [[0, 2], [3, 5]]):
        for kind in ("head", "plc", "unit", "exit", "edge"):
            off, on = drv(False, lanes, kind), drv(True, lanes, kind)
            assert off == old.get(kind, old["head"]), (lanes, kind, off)                # 끄면 예전 칸
            assert on == [(8, 9) + off[0][2:]], (lanes, kind, on)                       # 켜면 열 8~9, 행 그대로, 옆 차선 헤드 칸 없음

    # 작업 차선(열 8~9, x 500~600)에 선 헤드에만 칸: 키운 칸(5열)이 겹쳐도 바로 옆 차선 헤드는 옮겨 그리지 않음
    def kept(lean, lanes, box, edge=False):
        grid = dict({"bounds": [{"x": 100 + 100 * i, "slope": 0.0} for i in range(11)]}, **({"lanes": lanes} if lanes else {}))
        g = YTGridZones(grid, _V2(), dict(YT_DEFAULT_CONFIG), "selfcheck")
        g._scale((1280, 720))
        g.lean = lean
        g.update_plc(0.0, {"box": [505, 200, 595, 500], "T": None, "hds_open": True, "open": False, "lane": None},
                     [] if edge else [box], (1280, 720))
        assert g.view["D"][:2] == (8, 9), (lean, lanes, g.view["D"])
        if edge:
            g.add_edge_drivers([{"armed": True, "chassis_source": "chassis_only", "head_seen_ago": None, "chassis_box": box}])
        assert all(c[:2] == (8, 9) for c in g.view["DRV"]), g.view["DRV"]
        return bool(g.view["DRV"])

    hb = lambda cx: [cx - 30, 100, cx + 30, 160]
    over = {0: [525, 100, 615, 160], 1: [520, 100, 620, 160], -1: [480, 100, 580, 160]}   # 기운 쪽으로 한 열 넘어간 작업 차선 헤드
    for lean in (0, 1, -1):
        for lanes in (None, [[0, 2], [3, 5]]):
            assert kept(lean, lanes, hb(550)) and kept(lean, lanes, over[lean]), (lean, lanes)
            for cx in (625, 675):   # 오른쪽 옆 차선(가운데 10·11열): lanes 격자에서는 차선 밖
                assert not kept(lean, lanes, hb(cx)), (lean, lanes, cx)
            # 가운데 6·7열: lanes 없는 격자는 왼쪽 옆 차선, lanes 격자는 같은 차선(점선 3~5)의 다른 점선 칸
            assert [kept(lean, lanes, hb(cx)) for cx in (425, 475)] == [bool(lanes)] * 2, (lean, lanes)
        assert not kept(lean, [[0, 2], [3, 5]], hb(350)) and not kept(lean, [[0, 2], [3, 5]], hb(250))   # 차선 사이 빈 칸 / 다른 차선
    assert kept(0, None, [505, 0, 595, 400], edge=True) and not kept(0, None, [590, 0, 690, 400], edge=True)   # 화면 끝 칸은 샤시로

    # update()를 실제로 지나는 장면(12/22 리뷰: 위 검사는 update를 안 불러, 그 안의 고친 줄을 main 꼴로 되돌려도 통과했음)
    class _V3(_V2):
        loaded_at = grab_model = hit_since = None
        flow_on = False
        surely_empty = staticmethod(lambda t: False)

    B11 = [{"x": 100 + 100 * i, "slope": 0.0} for i in range(11)]

    def upd(seen, mem, on=True):
        """영상 방식(숫자 차선). 착지 자리(x 505~640)가 기운 쪽(오른쪽)으로 한 열 넘어가도 작업 칸은 8~9열."""
        v = _V3()
        v.lanes = [{"id": 0, "landing": {"40": [505, 200, 640, 500]}, "x_band": [450, 650], "L0": {"40": 300.0}}]
        g = YTGridZones({"bounds": B11}, v, dict(YT_DEFAULT_CONFIG, grid_driver_lane_cols=on), "selfcheck")
        g._scale((1280, 720))
        g.lean = 1
        for t in (0.0, 1.0):   # 스프레더가 차선에 0.5초 넘게 잡혀야 다가옴 단계로 켜짐
            g.head_mem = mem and (t, mem, 1)
            g.update(t, {"vision": {"state": "DISCHARGE_DOWN", "lane": 0, "s": 1.5}, "box": [505, 200, 640, 500],
                         "driver_heads": seen}, [], (1280, 720))
        assert g.view["hds_on"] and g.view["D"][:2] == (8, 9), g.view
        return list(g.view["DRV"]), g.view["DRV_SRC"]

    own, side, memb = [520, 100, 580, 160], [595, 300, 655, 360], [520, 520, 580, 580]   # side: 바로 옆 차선(가운데 10열), 다른 행
    assert upd([own, side], None) == ([(8, 9, 1, 5)], "head")                  # 옆 차선 헤드는 옮겨 그리지 않음
    assert upd([side], memb) == ([], None)   # 옆 차선 헤드만 보이면 기억이 있어도 칸 없음(기억으로 넘기는 고침은 12/22 재생에서 효과 없어 뺌)
    assert upd([], memb) == ([(8, 9, 13, 17)], "head_seen")                    # 헤드가 안 보이면 기억 헤드(전과 같음)
    assert upd([side], None) == ([], None)                                     # 옆 차선 헤드만 보임, 기억 없음
    assert upd([own, side], memb, on=False) == ([(7, 11, 1, 5), (8, 12, 7, 11)], "head")    # 끄면 예전 칸

    def upd226(F, etrk):
        """226 꼴(lanes 격자, PLC 상태 흐름: 차선 키가 문자열 "6-9"). 차량진입은 손으로 켬(_entry는 이번에 안 바뀜)."""
        g = YTGridZones({"bounds": B11, "lanes": [[0, 2], [3, 5]]}, _V3(),
                        dict(YT_DEFAULT_CONFIG, grid_op_from_yt=True, grid_entry_state=True), "selfcheck")
        g._scale((1280, 720))
        g.lean = -1
        g._entry = lambda *a, **k: None
        for t in (0.0, 1.0, 2.0):
            g.plc_F = F
            g.update(t, {"vision": {"state": "DISCHARGE_DOWN", "lane": "6-9", "s": 1.5, "hold": True}, "box": F, "kind": "carry",
                         "driver_heads": [[420, 100, 480, 160], [520, 300, 580, 360], [620, 500, 680, 560]]},
                     [], (1280, 720), plc_cargo="DISCHARGE")
            g.entry["6-9"] = dict(g.entry.get("6-9") or {}, on=True, t_on=0.0, stopped=True, stood=True, again=None,
                                  cargo="DISCHARGE", exit=set(), dir=1)
            g.etrk = etrk
        assert g.view["hds_on"], g.view
        return g.view["D"][:2], list(g.view["DRV"])

    # YT를 못 봤으면 F가 놓인 칸(차선 6~9열 안), 봤으면 그 샤시가 선 칸. 하차 칸은 같은 차선 헤드 둘(다른 점선 칸 포함)만, 차선 밖 헤드는 없음
    assert upd226([400, 200, 490, 500], {}) == ((6, 7), [(6, 7, 1, 5), (6, 7, 7, 11)])
    assert upd226([480, 200, 640, 500], {}) == ((8, 9), [(8, 9, 1, 5), (8, 9, 7, 11)])   # F가 차선 밖 칸으로 넘어가도 차선 안
    assert upd226([400, 200, 490, 500], {1: {"lane": "6-9", "kind": "chassis", "box": [505, 150, 595, 600]}})[0] == (8, 9)

    # 사람 판정(grid_person_center, 기본 끔): 판정기 process를 실제로 돌려 구역 안으로 센 사람 번호를 봄. 구역 x 500~600, y 200~500
    def inside(kind, lean=None, **cfg):
        det = YTZonePersonDetector(dict(cfg, use_roi=False))
        unit = dict({"uid": None, "cycle": 0, "chassis_box": [500, 200, 600, 500], "plc": None},
                    **({"grid": kind} if kind else {}), **({"lean": lean} if lean is not None else {}))
        det.zone_shapes = lambda snapshot: [(unit, [(500, 200), (600, 200), (600, 500), (500, 500)])]
        pc = TOPDOWN_CLASS_NAMES.index("PERSON")
        rows = [[540, 300, 560, 330, 1, 0.9, pc],    # 1: 다 안
                [570, 300, 610, 330, 2, 0.9, pc],    # 2: 오른쪽 경계에 걸침, 가운데 점(590)은 안
                [585, 300, 625, 330, 3, 0.9, pc],    # 3: 오른쪽 경계에 걸침, 가운데 점(605)은 밖
                [540, 185, 560, 225, 4, 0.9, pc],    # 4: 위 끝선에 걸침, 가운데 점(y 205)은 안
                [700, 300, 720, 330, 5, 0.9, pc]]    # 5: 다 밖
        det.process(None, None, None, 0, yt_snapshot={"timestamp": 1.0}, topdown_tracks=rows)
        return sorted(det.inside_since)

    for kind in ("work", "driver"):
        assert inside(kind) == [1], kind                                             # 기본(끔): 상자 전체가 안이어야
        assert inside(kind, grid_person_center=True) == [1, 2, 4], kind              # 켬: 가운데 점. 위 끝선에 걸친 사람도 새로 걸림
        assert inside(kind, grid_person_center=True, grid_person_full_inside=False) == [1, 2, 4], kind   # 작업·하차 칸은 이 설정이 먼저
    for on in (False, True):   # 차로(밀리는 쪽 −1이면 오른쪽 절반 네 모서리)와 격자가 아닌 구역(조금만 겹쳐도 안)은 켜도 그대로
        assert inside("traffic", lean=-1, grid_person_center=on) == [1], on
        assert inside("traffic", lean=1, grid_person_center=on) == [1, 2], on
        assert inside(None, grid_person_center=on) == [1, 2, 3, 4], on
    return True


def _selfcheck_entry_cargo():
    """자체 검사(앱은 안 부름. 손으로, _selfcheck_hds_work_lane처럼 사본 폴더에서: python3 -c "import multi_event_port as m; m._selfcheck_entry_cargo()"):
    차량진입을 켤 때 YT 관측 기록 비우기와 작업 구분 처음 값 고정(_entry_set, update)을 실제로 지나는 세 장면(12/22).
    빈 스프레더가 차선 위에 떠 있고 20ft 실은 YT가 옴. 10Hz."""
    class _V:
        lanes = [{"id": 0, "landing": {"40": [505, 200, 595, 500]}, "x_band": [450, 650], "L0": {"40": 300.0}}]
        loaded_at = grab_model = hit_since = None
        flow_on = False
        surely_empty = staticmethod(lambda t: False)
        rear_unit = staticmethod(lambda box: False)

    def run(scene):
        v = _V()
        v.heads, v.bases = {}, {}
        g = YTGridZones({"bounds": [{"x": 100 + 100 * i, "slope": 0.0} for i in range(11)]}, v,
                        dict(YT_DEFAULT_CONFIG, grid_op_from_yt=True, grid_entry_state=True), "selfcheck")
        obj = lambda box, tid, name: _YTObj(box, tid, 0.9, name, TOPDOWN_CLASS_NAMES.index(name))
        seen = []   # 켠 뒤 프레임마다 (boot, 고정 값, 창 안 관측 수)
        for i in range(60):
            t, objs = i / 10, []
            if scene == "boot":       # 이미 선 YT. 실림 관측 3번 뒤 컨테이너가 가려져 헤드만 보임
                objs = [obj([520, 520, 580, 580], 1, "YT_HEADER")] + ([obj([505, 200, 595, 500], 2, "CONTAINER_20FT")] if i < 3 else [])
            else:
                if scene == "prev" and i < 20:   # 앞 YT의 빈 샤시 관측 20번(움직이는 중이라 시작 직후 길로는 안 켜짐)
                    objs = [obj([505, 200 + 10 * i, 595, 500 + 10 * i], 9, "YT_CHASSIS_EMPTY")]
                y = min(30 * (i - 20), 520)     # 2초부터 위 끝에서 들어와 섬
                if i >= 20:
                    objs += [obj([520, y, 580, y + 60], 1, "YT_HEADER"), obj([505, y - 320, 595, y - 20], 2, "CONTAINER_20FT")]
            g.update(t, {"vision": {"state": "EMPTY_HOVER", "lane": 0, "s": 1.5, "grab": False}, "box": None, "driver_heads": []},
                     objs, (1280, 720))
            e = g.entry.get(0)
            if e and e["on"]:
                seen.append((bool(e.get("boot")), e["cargo"], len(g.ytlog.get(0) or ())))
        return seen

    # 앱 시작 직후 이미 선 YT: 기록을 안 비우고 관측 3번뿐이어도 켠 프레임에 바로 고정(main과 같음)
    assert run("boot")[0] == (True, "LOAD", 3), run("boot")[0]
    for scene in ("enter", "prev"):
        s = run(scene)
        assert s[0] == (False, None, 0), (scene, s[0])                                      # 들어와서 켬: 켠 프레임에 기록을 비움
        assert all(c is None for _, c, n in s if n < 10), (scene, s)   # 관측 10번 전에는 고정 안 함(안 비우면 prev는 켠 프레임에 DISCHARGE)
        assert [c for _, c, n in s if n >= 10] and all(c == "LOAD" for _, c, n in s if n >= 10), (scene, s)   # 10번 뒤 LOAD


class YTDischargeMonitor:
    """카메라 한 대의 YT 양하 감시 상태(Camera.yt_monitor). 같은 프레임은 한 번만 계산합니다."""

    def __init__(self, config=None, name=""):
        self.lock = threading.RLock()
        self.name = name   # 로그의 카메라 이름
        self.config = deep_merge_dict(YT_DEFAULT_CONFIG, config)
        self.units = []
        self.next_uid = 1
        self.frame_key = None
        self.snapshot = {"timestamp": None, "units": []}
        self._plc_note = None   # PLC·CPS 매칭 결과 로그(바뀔 때만)
        self._stats = None      # 10초 동안 topdown에서 본 컨테이너·탱크 수([YT] stats 로그)
        # 가상 샤시 값(virtual_chassis). 헤드+샤시 짝을 볼 때마다 그 짝으로 바꿉니다(_learn_chassis).
        self.hint = dict(self.config["virtual_chassis"])
        self.spreader_seen = None   # 화면에 스프레더가 마지막으로 보인 시각(영상 방식 위험구역)
        self.ground_len = None   # 땅 높이 40ft 길이(픽셀): 감시를 켠 컨테이너·빈 샤시 YT에서 배움(spreader_units 땅 자리 계산)
        self.gantry_at = None   # PLC gantry_cmd가 마지막으로 true였던 시각
        self.pass_q, self.pass_first, self.pass_stood = {}, {}, set()   # 빈 샤시 통과: 샤시 추적 번호별 1초 기록·F 아래 처음 본 시각·섰음
        self.pass_since = self.pass_last = self.pass_F = None   # pass_F: (시각, 마지막 착지 자리 F)
        self.pass_spots = {}   # 착지 자리 아래 섰던 샤시·컨테이너 추적 번호 → (마지막으로 본 시각, 상자): 새 번호가 그 자리에서 나오면 섰던 것
        self.pass_coast = {}   # 짐에 가려 안 보이는 지나가는 YT: 추적 번호 → (F 아래 처음 본 시각, 마지막으로 본 시각, 상자, 차선 방향 속도, 물체)
        # PLC 낙하 위치 방식(카메라 설정 yt_head_crush.plc_drop, 226 보정값이라 코드 기본값 없음, _plc_drop). 값이 빠지면 안 씀.
        drop_cfg = self.config.get("plc_drop")
        missing = [k for k in ("ref_w", "ref_h", "land_t0", "land_x0", "land_q", "land_y", "width_px", "len_px",
                               "lock_lift", "t_still", "t_still_sec", "hold_sec", "min_ioa", "hds_margin_w", "hds_margin_l")
                   if k not in (drop_cfg or {})]
        self.drop_cfg = drop_cfg if drop_cfg and not missing else None
        if drop_cfg and missing:
            logger.warning(f"[YT] {name} plc_drop에 {', '.join(missing)} 값이 없어 PLC 낙하 위치 판정을 안 씀(컨테이너 추적으로 판정)")
        if self.config.get("spreader_proxy"):
            logger.info(f"[YT] {name} 스프레더 방식 켬(PLC를 못 쓸 때): {self.config['spreader_proxy']}")
        vmap = self.config.get("vision_map")
        self.vision = VisionCraneState(vmap, self.config, name) if self.config.get("yt_vision_state") and vmap else None
        self.grid = None
        if self.vision is not None and self.config.get("vision_grid"):
            try:
                self.grid = YTGridZones(self.config["vision_grid"], self.vision, self.config, name)
            except (KeyError, TypeError, ValueError) as e:
                logger.warning(f"[YT] {name} vision_grid를 못 읽어 격자 구역을 안 씀: {e}")
        if self.config.get("yt_vision_state"):
            logger.info(f"[YT] {name} 영상 크레인 상태 {'켬' if self.vision else '못 켬(vision_map 없음)'}: "
                        f"차선 {len(self.vision.lanes) if self.vision else 0}개")
        self._proxy_off_logged = False   # 스프레더 방식 설정이 화면 방향과 안 맞아 끈 것을 한 번만 남김(_usable_proxy)
        self._lock_prev, self._lock_h, self._lifted = None, None, False
        self._came_down = False    # 마지막 잠김 뒤 안 잠긴 빈 스프레더가 내려온 적 있음(적하 창 조건)
        self._plc_hist = deque()   # (시각, trolley_pos, hoist_pos), t_still_sec 동안
        self._pstate = None        # PLC 상태 흐름의 지난 영상 상태 이름(_plc_state)
        self._t_last = self._t_prev = None   # 마지막 T와 그 전에 다른 값이었던 T(다가옴 판단)
        self._drop_held = None     # 열려 있는 창의 종류·F·위험구역·T(닫힐 때 close_grace_sec 동안 이어 씀)
        self._grace_since = None   # 열린 창이 닫힐 조건이 된 시각
        self._hds_open = False     # 사람 진입 위험구역이 켜져 있는지(바뀔 때 로그)
        self.carry = 0             # 낙하 위치 창이 열린 횟수
        # 화면 속 차선 방향(단위 벡터, 앞뒤 구별 없음): 헤드가 헤드 길이 이상 실제로 달린 이동(_YTUnit.travel)을 모아 정합니다
        # (11/30). 위험구역(노랑)을 차선과 평행한 사변형으로 그리는 데 씁니다(yt_lane_polygon). 켠 뒤 YT가 한 대 달리기 전에는 None.
        self.lane_dir = None
        self._mode = None          # 지난 프레임 판정 방식("plc"/"vision", 격자 있을 때): 바뀌면 격자·영상 상태를 비움(reset_job, grid_entry_state 켤 때만)

    def _learn_lane(self, vec):
        n = math.hypot(*vec)
        if n <= 0:
            return
        u = (vec[0] / n, vec[1] / n)
        if self.lane_dir is None:
            axis = 1 if abs(u[1]) >= abs(u[0]) else 0
            self.lane_dir = u if u[axis] > 0 else (-u[0], -u[1])
            logger.info(f"[YT] {self.name} 차선 방향을 YT 진행으로 잡음: ({self.lane_dir[0]:.3f}, {self.lane_dir[1]:.3f})")
            return
        if u[0] * self.lane_dir[0] + u[1] * self.lane_dir[1] < 0:
            u = (-u[0], -u[1])   # 반대로 달린 YT도 같은 차선 방향
        # shortcut: 최근 이동에 0.2씩 따라감. 차선이 화면 곳곳에서 많이 다르게 기울면 자리별로 나눠 기억합니다.
        x, y = 0.8 * self.lane_dir[0] + 0.2 * u[0], 0.8 * self.lane_dir[1] + 0.2 * u[1]
        n = math.hypot(x, y)
        self.lane_dir = (x / n, y / n)

    def update(self, fid, t, tracks, roi_poly=None, frame_size=None, plc=None, lane=None):
        """프레임 하나를 반영합니다. tracks는 topdown 트랙 [x1, y1, x2, y2, 추적 번호, 점수, 클래스] 배열(t_topdown),
        roi_poly는 카메라 작업 차선 ROI(초록, 픽셀), frame_size는 (가로, 세로) 픽셀,
        plc·lane은 plc_cps_now()의 값입니다(None이면 영상만으로 판정)."""
        with self.lock:
            key = (fid, float(t))
            if key == self.frame_key:
                return self.snapshot
            self.frame_key = key
            t = float(t)
            cfg = self.config
            objects = _yt_parse_tracks(tracks)
            heads = [o for o in objects if o.name in cfg["head_classes"]]
            chassis = [o for o in objects if o.name in cfg["empty_chassis_classes"]]
            containers = [o for o in objects if o.name in cfg["container_classes"]]
            self._log_stats(t, containers)
            spreaders = [o for o in objects if o.name in yt_spreader_names(cfg)]
            if spreaders:
                self.spreader_seen = t
            vehicles = [o for o in objects if o.name in cfg["vehicle_classes"]]
            roi = polygon_contour(roi_poly if roi_poly is not None else []) if cfg["use_roi"] else None
            if roi is not None:
                roi = roi.tolist()
                heads = [o for o in heads if point_in_polygon(roi, *_yt_center(o.box))]
                chassis = [o for o in chassis if point_in_polygon(roi, *_yt_center(o.box))]

            matched = set()
            half_classes = cfg["half_chassis_classes"]
            if plc is not None and plc["gantry_cmd"] is True:
                self.gantry_at = t
            # gantry_cmd는 이동 중 1~2초마다 깜빡여서 마지막 true에서 5초까지 이동 중으로 봅니다(PLC 없으면 안 봄).
            gantry = plc is not None and self.gantry_at is not None and t - self.gantry_at <= 5.0
            pairs = _yt_pair_heads(heads, chassis, half_classes)
            for head, ch in pairs:
                if ch is not None:
                    self._learn_chassis(head, ch, half_classes)
                unit = self._match_unit(head.box, matched) or self._match_chassis_only(head, ch, matched, half_classes)
                if unit is None:
                    # 샤시와 짝이 안 된 헤드도 감시합니다(헤드 뒤에 가상 샤시, 11/28).
                    unit = _YTUnit(self.next_uid, head, ch, t, ch is not None and ch.name in half_classes, self.name,
                                   self.hint)
                    self.next_uid += 1
                    self.units.append(unit)
                matched.add(unit.uid)
                travel = unit.travel
                unit.observe(head, ch, t, cfg, self.hint, gantry)
                if unit.travel is not travel:
                    self._learn_lane(unit.travel)
            for ch in chassis:
                if any(ch is paired for _, paired in pairs):
                    continue
                # 헤드와 짝이 안 된 빈·반 샤시: 그 자리(샤시 박스 안)에 YT가 있으면 그 YT가 본 것으로, 없으면 샤시만 보인 YT로 감시합니다.
                unit = next((u for u in self.units if not u.from_container and _yt_point_in_box(_yt_center(ch.box), u.chassis_box)), None)
                if (unit is not None and unit.armed and cfg["container_units"]
                        and calculate_iou(ch.box, unit.chassis_box) < 0.5):
                    continue   # 감시 중인 자리를 지나가는 다른 차 샤시: 그 YT를 옮기거나 끝내지 않음(12/09 4-2 11:29:48)
                if unit is None:
                    unit = _YTUnit(self.next_uid, None, ch, t, ch.name in half_classes, self.name)
                    self.next_uid += 1
                    self.units.append(unit)
                elif unit.uid in matched:
                    continue
                matched.add(unit.uid)
                unit.observe(None, ch, t, cfg, self.hint)
            if cfg["container_units"]:
                for c in containers:
                    # 컨테이너로 만든 YT끼리만 짝지음. 감시 중이면 겹침 0.5 이상만(옆 차선으로 지나가는 짐이 갱신 못 하게).
                    unit = next((u for u in self.units if u.from_container and not u.from_spreader and u.uid not in matched and (
                        calculate_iou(c.box, u.chassis_box) >= 0.5 if u.armed
                        else _yt_point_in_box(_yt_center(c.box), u.chassis_box))), None)
                    if unit is None:
                        if any(u.from_container and not u.from_spreader and u.armed and _yt_point_in_box(_yt_center(c.box), u.chassis_box)
                               for u in self.units):
                            continue   # 감시 중인 자리 위를 지나가는 짐: 새 YT도 만들지 않음
                        unit = _YTUnit(self.next_uid, None, c, t, False, self.name)
                        unit.from_container = True
                        self.next_uid += 1
                        self.units.append(unit)
                    matched.add(unit.uid)
                    unit.observe(None, c, t, cfg, self.hint)
                    unit.cover_seen = t
            if cfg["spreader_units"] and frame_size:
                self._spreader_units(spreaders, t, frame_size, matched, cfg)
            target = yt_plc_target(plc, lane, cfg) if frame_size else None
            drop = self._plc_drop(t, plc, frame_size)
            if drop is not None and self.grid is not None:
                # 헤드가 붙는 샤시 끝 = 그 차선 YT의 실제 진행 방향 쪽. 설정값(plc_drop head_end)은 방향을 모를 때만(226 12/19: 설정은 "bottom"인데
                # 10시부터 YT가 위로 들어와 샤시 뒤에 내리는 20ft를 헤드 위로 보고 22:04~23:43에 20건 울림)
                self.grid._scale(frame_size)
                gl = self.grid.plc_lane(drop["T"], drop["box"])
                d = self.grid.work_dir(f"{gl[0][0]}-{gl[0][1]}") if gl else None   # 트롤리가 어느 차선인지 모르면 다른 차선 방향을 빌리지 않음
                if d:
                    drop["head_end"] = "bottom" if d > 0 else "top"
            if self.grid is not None and frame_size:
                mode = "vision" if drop is None and target is None else "plc"
                if self._mode not in (None, mode) and cfg.get("grid_entry_state"):
                    self.grid.reset_job(t, f"{self._mode} → {mode}")
                self._mode = mode
            if self.grid is not None and not (drop is None and target is None):
                self.grid.sure_t = t   # PLC 방식은 잠김 신호로 켜므로 늘 확인됨
            if drop is None and target is None and self.vision is not None and frame_size:
                # 영상 크레인 상태: 이 카메라는 늘 이 상태로 판정(UNKNOWN이면 구역·헤드압착 없음)
                # 배에 놓인 컨테이너를 '컨테이너를 든 스프레더'로 잘못 봄(216 12/19 14:19:40, 점수 0.27~0.45): 상자 전체가 ROI 좌우 선 밖(far)이고
                # 0.9 미만이면 확인 안 된 것. 구역은 그대로 켜고 사람 알람만 확인될 때까지 미룸(늘 거르면 구역이 0.2~0.3초 늦고 진짜 알람도 잃음).
                # 내려놓은 YT가 그 차선에 아직 있을 때(again)만 아예 안 씀
                seen, far = spreaders, []
                if roi is not None:
                    for o in spreaders:
                        L, R = yt_roi_sides(roi, (o.box[1] + o.box[3]) / 2)
                        if o.box[2] < L or o.box[0] > R:
                            far.append(o)
                if self.grid is not None:
                    if any(o not in far or o.name in TOPDOWN_GRAB and o.score >= 0.9 for o in spreaders):
                        self.grid.sure_t = t
                    if any(e.get("on") and e.get("again") for e in self.grid.entry.values()):
                        seen = [o for o in spreaders if o not in far or o.name not in TOPDOWN_GRAB or o.score >= 0.9]
                drop = self.vision.update(t, seen, containers, heads, frame_size, bases=chassis + containers)
                if self.grid is not None:
                    self.grid.update(t, drop, objects, frame_size)   # 켜는 시점(open·hds_open)과 칸 구역
                self.vision.chain_hit(t, drop)
            proxy = self._usable_proxy(frame_size) if drop is None and target is None and frame_size else None
            locked = cfg["keep_while_locked"] and plc is not None and plc["spreader_twistLock"] is True
            for unit in self.units:
                # 샤시 위 컨테이너(선적 건너뛰기): 가운데가 이 YT 구역(container_search_zone) 안이고 스프레더와 안 겹침(매달린 짐 아님).
                # 윗면이 원근으로 샤시 상자보다 크고 비켜 보여(226 04:55 컨테이너 [295,110,440,519] 대 샤시 [387,282,468,548])
                # 상자 겹침 비율로는 못 셈. 옆 차선(약 116px) 짐은 구역 밖.
                zone = unit.container_search_zone(cfg)
                loaded = [list(c.box) for c in containers if _yt_point_in_box(_yt_center(c.box), zone)
                          and not any(_yt_intersection(c.box, sp.box) >= 0.3 * min(_yt_box_area(c.box), _yt_box_area(sp.box))
                                      for sp in spreaders)]
                if loaded:
                    unit.loaded_seen = t
                    unit.loaded_boxes = loaded
                # 헤드를 들어오며 화면 끝에서만 보고 밖에 세운 YT도 같습니다(12/09 4-2: 헤드를 본 적 있는 유닛이라 처음 조건에서 빠짐).
                if (cfg["arm_on_cover"] and not unit.armed and not unit.from_spreader
                        and any(_yt_point_in_box(_yt_center(o.box), zone) for o in containers + spreaders + vehicles)):
                    unit.cover_seen = unit.last_seen = t
                waited = unit.waited
                was_armed = unit.armed
                unit.update_arming(t, cfg)
                if unit.armed and not was_armed and not unit.from_spreader and not unit.half and unit.length > 1.0:
                    self.ground_len = unit.length   # 감시를 켠 YT 길이(반 샤시는 이미 2배) = 땅 높이 40ft
                if unit.from_spreader and unit.armed and t - unit.armed_at > cfg["spreader_max_sec"]:
                    logger.info(f"[YT] {self.name} YT{unit.uid} 감시 끝(스프레더 {cfg['spreader_max_sec']:g}초 넘게 멈춤): 세워 둔 스프레더로 봄")
                    unit.disarm()
                    unit.sp_moved = False
                if cfg["arm_on_cover"] and unit.waited and not waited:
                    # 시험용(12/09 4-2): 짐·스프레더로도 못 켰으면 그때 구역과 물체 가운데를 남깁니다.
                    logger.info(f"[YT] {self.name} YT{unit.uid} 짐·스프레더 확인: 헤드 {unit.head is not None}, 구역 "
                                f"{[round(v) for v in zone]}, 물체 가운데 "
                                f"{[(o.name, [round(v) for v in _yt_center(o.box)]) for o in containers + spreaders + vehicles][:6]}")
                unit.plc = None if target is None else {
                    "over": yt_plc_over(target, unit.chassis_box, unit.axis, frame_size), "size": target["size"],
                    "cps_lane": target["cps_lane"], "trolley_lane": target["trolley_lane"]}
                unit.spreader_over = unit.proxy = None
                if unit.from_container:
                    # 짐을 집거나 내릴 때 스프레더에 가려도 감시 유지. 다른 물체로는 유지하지 않음(지나가는 차).
                    if unit.armed and any(_yt_point_in_box(_yt_center(sp.box), unit.chassis_box) for sp in spreaders):
                        unit.last_seen = t
                elif unit.armed and drop is not None:
                    if drop.get("vision") is None:   # 영상 크레인 상태는 헤드압착을 상태가 직접 셈(vision_hit)
                        unit.check_drop(drop, t, cfg, self._head_owner(unit, t, cfg), heads)
                elif unit.armed and proxy:
                    unit.check_drop(self._spreader_drop(unit, spreaders, t, proxy, frame_size, cfg), t, cfg)
                elif unit.armed:
                    unit.track_container(containers, spreaders, t, cfg)
                if unit.armed and unit.plc is None and drop is None and unit.spreader_over is None:
                    # 영상 방식(PLC·스프레더 방식 없음): 화면에 스프레더가 보일 때만 위험구역을 켭니다(12/09 사용자: 스프레더 없이 서 있는
                    # YT·컨테이너에도 구역이 생겼음). 검출 깜빡임은 lost_grace_sec까지 이어 봅니다.
                    unit.spreader_over = (self.spreader_seen is not None
                                          and t - self.spreader_seen <= cfg["lost_grace_sec"])
                    if unit.spreader_over != unit.sp_zone:
                        unit.sp_zone = unit.spreader_over
                        logger.info(f"[YT] {self.name} YT{unit.uid} 위험구역 {'켬(스프레더 보임)' if unit.spreader_over else '끔(스프레더 안 보임)'}")
                if unit.armed and not unit.from_container:
                    unit.keep_alive(heads + chassis + containers + spreaders + vehicles, t, cfg)
                    if locked and t - unit.last_seen > cfg["release_sec"]:
                        if unit.kept_cycle != unit.cycle:
                            unit.kept_cycle = unit.cycle
                            logger.info(f"[YT] {self.name} YT{unit.uid} {t - unit.last_seen:.1f}초 동안 안 보이지만 스프레더가 "
                                        f"잠겨 있어 감시 유지(마지막으로 본 자리로 판정)")
                        unit.kept_until = t
            for unit in self.units:
                if unit.kept_until == t:
                    continue   # 잠김 동안 유지(keep_while_locked)
                gone = t - unit.last_seen
                if gone > cfg["release_sec"]:
                    what = "그 자리에 헤드·빈 샤시·컨테이너·스프레더·차량이" if unit.armed else "헤드·빈 샤시가"
                    unit.log_restart(t, cfg, f"{what} {gone:.1f}초 동안 안 보임(기준 {cfg['release_sec']:g}초)")
            self.units = [unit for unit in self.units if unit.kept_until == t or t - unit.last_seen <= cfg["release_sec"]]
            self._log_plc(target)
            if drop is not None:
                drop["pass_hit"] = self._pass_chassis(t, heads + chassis, drop, frame_size, containers)
            else:
                self._pass_chassis(t, heads + chassis, None, frame_size, containers)
            self.snapshot = {"timestamp": t, "units": [unit.view(t, cfg) for unit in self.units], "drop": drop,
                             "lane_dir": self.lane_dir}
            if self.grid is not None and drop is not None and frame_size:
                if drop.get("vision") is None:
                    if self.vision is not None:
                        self.vision.work_base = None   # PLC 창 프레임: 영상 작업 자리가 낡았으니 뒤 YT 가리기 안 씀
                    # PLC 낙하 위치 방식(2-2 226): 켜는 시점은 PLC, 위험구역은 격자 칸(12/10 사용자 "2번"). 하차 헤드는 driver_zones와
                    # 같은 기준(감시 중, 샤시가 F에 걸림, 헤드를 본 YT)
                    F = drop.get("box")
                    sec = float(cfg.get("plc_driver_head_sec") or 0)
                    heads = [yt_unit_head(u) for u in self.snapshot["units"] if F is not None and u["armed"]
                             and u["chassis_source"] != "chassis_only" and _yt_intersection(u["chassis_box"], F) > 0
                             and (sec <= 0 or (u.get("head_seen_ago") is not None and u["head_seen_ago"] <= sec))]
                    if cfg.get("grid_op_from_yt") and cfg.get("grid_entry_state"):
                        # (12/13 밤 사용자 "지금 로직의 state 조건을 PLC로") 영상 방식과 같은 격자 상태 흐름에 PLC 값을 넣음. 헤드압착 창(open)은 PLC 그대로
                        g = self.grid
                        g._scale(frame_size)
                        gl = g.plc_lane(drop.get("T"), F) if F is not None else None
                        lid = f"{gl[0][0]}-{gl[0][1]}" if gl else None   # 차선 키 = 격자 차선 열(영상 지도 차선 있든 없든 같게)
                        g.plc_F = F
                        d2 = dict(drop, vision=dict(self._plc_state(t, plc, lid), hold=drop["hds_open"]), driver_heads=heads)
                        g.update(t, d2, objects, frame_size,
                                 plc_cargo={"carry": "DISCHARGE", "loading": "LOAD"}.get(drop["kind"], "LOAD" if getattr(self, "_pickup", False) else None))
                        if lid is not None:
                            drop["hds_open"] = d2["hds_open"]
                        else:
                            # PLC 차선을 모름(트롤리가 어느 차선 구간·snap_t 안에도 없음): 예전 PLC 창 구역
                            g.update_plc(t, drop, heads, frame_size, objects, entry=False)
                    else:
                        self.grid.update_plc(t, drop, heads, frame_size, objects)
                else:
                    self.grid.use_unit_heads(self.snapshot["units"])
                self.grid.keep_exit_head()
                self.grid.add_edge_drivers(self.snapshot["units"])
                self.snapshot["grid"] = dict(self.grid.view or {}, lines=self._grid_lines())
                self.snapshot["grid_zones"] = self.grid.zones(drop)
            elif self.grid is not None and frame_size:
                # 낙하 창 정보가 없는 프레임(PLC·영상 상태 없음)도 격자 선은 그림(12/10 사용자)
                self.grid._scale(frame_size)
                self.snapshot["grid"] = {"lines": self._grid_lines()}
            return self.snapshot

    def _plc_state(self, t, plc, lane):
        """PLC 값으로 영상 크레인 상태 이름(VisionCraneState)을 정해 격자 상태 흐름에 넣을 vision 꼴 dict(12/13 밤 사용자).
        착지(landPin) = LANDED. 잠김(= 들기 상자): 내려옴 DISCHARGE_DOWN, 착지 뒤 낮은 동안(hds_lock_h 이상) LOAD_LIFT, 그 밖 CARRY_HIGH.
        안 잠김: 내려옴 EMPTY_DOWN, 착지 뒤(잠김 풀림 = 내려놓음) 낮은 동안 AFTER_DISCHARGE, 낮게 떠 있음 EMPTY_HOVER, 그 밖 HIGH.
        오르내림은 _plc_drop의 t_still_sec 기록에서 descend_min 넘게 바뀜. lane = PLC 차선에 대응하는 영상 지도 차선 id.
        approach = H ≥ approach_h(격자 단계 idle → approach 조건에 더함)."""
        pd, hist, prev = self.drop_cfg, self._plc_hist, self._pstate
        H, locked = plc["hoist_pos"], plc["spreader_twistLock"] is True
        dh = H - hist[0][2] if hist and hist[0][0] <= t - float(pd["t_still_sec"]) else 0
        mn, low = pd.get("descend_min", 50), H >= pd.get("hds_lock_h", pd.get("approach_h", 2000))
        if plc["spreader_landPin"] is True:
            st = "LANDED"
        elif locked:
            st = "DISCHARGE_DOWN" if dh >= mn else (
                "LOAD_LIFT" if low and prev in ("LANDED", "LOAD_LIFT") else "CARRY_HIGH")
        else:
            st = "EMPTY_DOWN" if dh >= mn else (
                "AFTER_DISCHARGE" if low and prev in ("LANDED", "AFTER_DISCHARGE") else
                ("EMPTY_HOVER" if low else "HIGH"))
        self._pstate = st
        if locked:
            self.vision.loaded_at = t   # 컨테이너 든 스프레더(양하작업 켜는 조건 held)
        # 접근 단계는 호이스트가 approach_h 아래로 내려왔을 때만(12/13 밤 사용자: 영상처럼 높이 떠 있어도 켜면 구역 시간이 47% 늘었음)
        return {"state": st, "lane": lane, "grab": locked, "s": None, "approach": H >= pd.get("approach_h", pd.get("hds_lock_h", 2000))}

    def _grid_lines(self):
        """화면에 그릴 격자 선(진한 초록): 열 경계 ncols + 1줄(점선 + 가운데 선), 행 경계 rows − 1줄."""
        g = self.grid
        if g.W is None:
            return []
        lines = [((g.X(i, 0), 0.0), (g.X(i, g.H), g.H)) for i in range(g.ncols + 1)]
        lines += [((g.X(0, r * g.rh()), r * g.rh()), (g.X(g.ncols, r * g.rh()), r * g.rh())) for r in range(1, g.rows)]
        return lines

    def check_grid(self, t, frame):
        """카메라 밀림 확인(격자 구역을 쓰는 카메라만, 메인 루프에서 프레임마다 불러도 grid_drift_check_sec마다 한 번)."""
        if self.grid is not None:
            with self.lock:
                self.grid.check_drift(t, frame)

    def _usable_proxy(self, frame_size):
        """스프레더 방식 설정(spreader_proxy)을 쓸 수 있으면 그 값, 아니면 None. 설정 기준 화면(ref_w × ref_h)과 지금 화면(가로, 세로)의
        방향이 다르면 offset_px·높이 값이 맞지 않아 끄고 한 번만 남깁니다(컨테이너 추적으로 판정). 12/07 3호기 236: 12/01 세로 화면
        (414x736) 보정값이 가로 화면(1280x720)에 남아 offset이 142px로 늘고, 화면 높이만큼 잡힌 스프레더 상자로 낙하 자리가 차선 전체를
        덮어 화면 위 끝 헤드를 짐 밑으로 보고 헤드압착 오탐 5건(21:37~22:04)을 냈습니다."""
        proxy = self.config.get("spreader_proxy")
        if not proxy:
            return None
        if (float(proxy["ref_w"]) < float(proxy["ref_h"])) != (frame_size[0] < frame_size[1]):
            if not self._proxy_off_logged:
                self._proxy_off_logged = True
                logger.warning(f"[YT] {self.name} 스프레더 방식 끔: 설정 기준 화면 {proxy['ref_w']}x{proxy['ref_h']}와 지금 화면 "
                               f"{frame_size[0]}x{frame_size[1]}의 방향(가로·세로)이 달라 낙하 자리가 맞지 않음. 컨테이너 추적으로 판정하고, "
                               f"지금 화면으로 다시 보정해야 함")
            return None
        return proxy

    @staticmethod
    def _spreader_drop(unit, spreaders, t, proxy, frame_size, cfg):
        """스프레더 방식(spreader_proxy, 12/01): 이 YT 자리(container_search_zone)에 닿은 스프레더 상자를 offset_px만큼 옮긴
        바닥면 F로 check_drop이 받는 값을 만듭니다. 스프레더가 lost_grace_sec 안에 안 보이면 마지막 F로 이어 봅니다."""
        # offset_px: 높이 보정(height)을 쓸 때도 줄인 뒤 더합니다(12/08: 226 세로 맞춤에서 PLC F와 남는 쏠림 (−16, 6)px,
        # 빼면 가운데 오차 중앙 23 → 13px). 높이 보정에 offset_px가 없으면 전과 같습니다.
        offset = proxy.get("offset_px") or (0.0, 0.0)
        dx = offset[0] * frame_size[0] / proxy["ref_w"]
        dy = offset[1] * frame_size[1] / proxy["ref_h"]
        zone, centre = unit.container_search_zone(cfg), _yt_center(unit.chassis_box)
        hcfg = proxy.get("height")
        if hcfg:
            # 높이 보정: 상자 길이로 구한 배율이 max_scale 이하(충분히 내려옴)인 스프레더만 낙하 자리로 씁니다.
            feet = (yt_height_footprint(s.box, hcfg, proxy, frame_size) for s in spreaders)
            boxes = [f[1] for f in feet if f is not None and f[0] <= float(hcfg.get("max_scale", 1.25))]
        else:
            boxes = [s.box for s in spreaders]
        boxes = [[b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy] for b in boxes]
        boxes = [b for b in boxes if _yt_boxes_touch(b, zone)]
        if boxes:
            unit.spreader_seen = t
            # 짐(F)이 이 YT 위에 있는 동안은 헤드·샤시가 가려져 안 보여도 YT가 있는 것으로 봅니다(12/08 YT 추적 완화:
            # PLC 없이는 헤드가 가려지고 release_sec 3초 뒤 감시가 끝나 12/01 15:17 실제 압착을 놓침. PLC 방식은 잠김 동안 유지).
            unit.last_seen = t
            box = min(boxes, key=lambda b: math.dist(_yt_center(b), centre))
        else:
            box = (unit.drop_box if unit.spreader_seen is not None and t - unit.spreader_seen <= cfg["lost_grace_sec"]
                   else None)
        if (box is not None) != (unit.drop_box is not None):
            logger.info(f"[YT] {unit.name} YT{unit.uid} 스프레더 바닥면이 YT 자리에 {'닿음' if box is not None else '안 닿음'}"
                        f"(위험구역 {'켬' if box is not None else '끔'}): F={[round(v) for v in box or unit.drop_box]}")
        unit.drop_box = box
        unit.spreader_over = box is not None
        length = 0.0 if box is None else box[unit.axis + 2] - box[unit.axis]
        unit.proxy = {"box": box, "hold_sec": float((hcfg or {}).get("hold_sec", cfg["deviation_hold_sec"])),
                      "min_ioa": float(proxy.get("min_ioa", 0.3)),
                      "overhang_px": float(proxy["overhang_px"]) * frame_size[1] / proxy["ref_h"] if "overhang_px" in proxy
                      else 0.1 * length, "offset_px": [round(dx, 1), round(dy, 1)]}
        # 헤드를 못 본 YT(샤시만)는 overhang_px를 적은 카메라만 판정합니다: 높이 있는 스프레더는 상자가 길게 보이고, 짐에 가려 짧게 잡힌
        # 샤시만 남은 YT에서 F가 샤시 끝 밖으로 나간 것으로 보입니다(12/01 236 재생, 정상 양하에서 4.4초).
        judged = "overhang_px" in proxy or (unit.head is not None and unit.head_seen is not None
                                            and unit.head_seen >= unit.stop_since)
        return dict(unit.proxy, open=box is not None and judged, head_end=proxy.get("head_end"), carry=unit.cycle)

    def _plc_drop(self, t, plc, frame_size):
        """PLC 낙하 위치 방식(plc_drop, 226 11/28): 짐(스프레더)이 내려앉을 바닥면 F를 트롤리 위치·스프레더 길이로 정합니다.
        226 모델은 매달린 컨테이너를 못 잡아서 컨테이너 상자 대신 이것으로 헤드압착·위험구역을 봅니다.
        F는 컨테이너 위·운전석 지붕 높이(보정한 높이)에서 가운데 x = land_x0 + land_q × (T − land_t0), y = land_y,
        차선 방향 길이 len_px[스프레더 길이](트윈·400이면 "400"), 폭 width_px입니다(ref_w × ref_h 화면 기준 → 실제 화면으로 늘림).
        창(open)은 트롤리가 t_still_sec 동안 t_still 안에서 서 있고 F 가운데가 화면 안이며 다음 중 하나일 때 열립니다.
          carry: 잠근 뒤 hoist_pos가 lock_lift 넘게 줄었음(들어 올림, 풀 때까지 유지). 위치값만 씁니다(*_cmd 안 씀).
            approach_h가 있고 plc_lanes가 있으면(11/28: H 2000을 지날 때 51/53번 트롤리가 아직 움직임) 차선으로 판단합니다.
              다가옴(approach) = H ≥ approach_h, 호이스트가 내려오는 중(descending), 가장 가까운 차선 가운데(plc_lanes
              트롤리 범위의 가운데)가 snap_t 안, 직전에 다른 값이었던 T보다 그 가운데에 멀어지지 않음.
              T가 차선 범위 안: 서 있거나 다가오면 열고 실제 T로 그림. 범위 밖이지만 snap_t 안: 다가오거나
              (서 있고 H ≥ approach_h이고 내려오는 중)이면 열고 그 차선 가운데로 그림. 어느 차선 가운데와도 snap_t 넘게
              멀면(보정 안 된 차선, lane "unknown") 서 있고 (H ≥ approach_h이고 내려오는 중이거나 land_h에서
              near_landing 안)일 때만 실제 T로 엶.
            approach_h나 plc_lanes가 없으면 서 있을 때만 실제 T로 엽니다(a5b7fe9와 같음).
          loading: 안 잠김·착지 안 함이고 빈 스프레더가 내려옴(hoist_pos가 t_still_sec 동안 descend_min 넘게 늘었거나
            land_h에서 near_landing 안이면서 올라가는 중이 아님). 서 있는 스프레더(226 대기 T 2385, H 1500)는 안 엽니다.
            마지막 잠김 뒤 안 잠긴 채 내려온 적이 있어야 엽니다(양하에서 풀고 올라가는 스프레더가 착지 높이 근처에서
            잠깐 서면 적하 창이 3~7초 열려 HDS가 났음, 11/29 02:38·03:19).
        방식을 못 쓰면(plc_drop 없음·PLC 없음) None이고, 그때는 컨테이너 추적 방식으로 판정합니다(4호기)."""
        pd = self.drop_cfg
        if pd is None or plc is None or frame_size is None:
            self._lock_prev, self._lock_h, self._lifted, self._came_down = None, None, False, False
            self._drop_held = self._grace_since = None   # PLC가 끊기면 바로 닫음
            self._plc_hist.clear()
            self._t_last = self._t_prev = None
            return None
        T, H = plc["trolley_pos"], plc["hoist_pos"]
        if T != self._t_last:   # 직전에 다른 값이었던 T(PLC는 1초쯤마다 바뀌고 프레임마다 같은 값이 옴)
            self._t_prev, self._t_last = self._t_last, T
        locked = plc["spreader_twistLock"] is True
        if not locked:
            self._lock_h, self._lifted, self._pickup = None, False, False
        elif self._lock_prev is False:
            # 잠긴 순간의 높이. 앱을 켠 뒤·PLC가 끊겼다 돌아왔을 때 이미 잠겨 있으면 이번 운반은 안 봅니다.
            self._lock_h = H
            margin = float(self.config.get("pickup_lane_margin_mm", 150))
            low = float(self.config.get("pickup_lock_h") or 0)
            self._pickup = bool(low) and H >= low and any(
                row["trolley_mm"][0] - margin <= T <= row["trolley_mm"][1] + margin for row in self.config.get("plc_lanes") or [])
            self._pickup_at = (T, H)
            if self._pickup:
                logger.info(f"[YT] {self.name} 차선 샤시 높이에서 잠김(H={H}, T={T}): YT에서 짐을 집어 올리는 선적으로 보고 "
                            f"트롤리가 움직이거나 다시 내려올 때까지 운반 창 안 엶")
        if locked and getattr(self, "_pickup", False):
            t0, top = self._pickup_at[0], min(self._pickup_at[1], H)
            self._pickup_at = (t0, top)
            if abs(T - t0) > float(self.config.get("pickup_move_mm", 300)) or H - top > float(self.config.get("pickup_descend_mm", 100)):
                self._pickup = False
                logger.info(f"[YT] {self.name} 선적 들어 올림 끝(트롤리 {T - t0:+d}mm, 가장 높이 {top}에서 {H - top:+d}): 운반으로 봄")
        if self._lock_h is not None and self._lock_h - H >= pd["lock_lift"] and not getattr(self, "_pickup", False):
            self._lifted = True
        self._lock_prev = locked
        hist, span = self._plc_hist, float(pd["t_still_sec"])
        hist.append((t, T, H))
        while len(hist) > 1 and hist[1][0] <= t - span:
            hist.popleft()
        full = hist[0][0] <= t - span
        still = full and max(s[1] for s in hist) - min(s[1] for s in hist) <= pd["t_still"]
        descending = full and H - hist[0][2] >= pd.get("descend_min", 50)
        # 풀고 올라가는 빈 스프레더(H가 줄어듦)는 land_h 근처를 지나가도 적하로 안 봅니다(11/28).
        rising = full and hist[0][2] - H >= pd.get("descend_min", 50)
        land_band = "land_h" in pd and abs(H - pd["land_h"]) <= pd.get("near_landing", 400)
        near = land_band and not rising
        if locked:
            self._came_down = False
        elif descending and plc["spreader_landPin"] is not True:
            self._came_down = True
        if self._lifted:
            kind = "carry"
        elif not locked and plc["spreader_landPin"] is not True and self._came_down and (descending or near):
            kind = "loading"
        else:
            kind = None
        approach, centre, t_drop, gate, lane = False, None, T, still, None
        # 차선은 PLC 차선 판정(yt_plc_target)과 같은 plc_lanes에서 읽습니다. approach_h가 없으면 안 씁니다(기본 plc_lanes는 더미).
        lanes = self.config["plc_lanes"] if "approach_h" in pd else []
        if self._lifted and lanes:
            # 속도로 설 자리를 예측하지 않고(PLC 1초 간격이라 위치값보다 나쁨) 가장 가까운 차선 가운데로 붙입니다.
            row = min(lanes, key=lambda r: abs(T - (r["trolley_mm"][0] + r["trolley_mm"][1]) / 2.0))
            centre = (row["trolley_mm"][0] + row["trolley_mm"][1]) / 2.0
            band = next((r for r in lanes if r["trolley_mm"][0] <= T < r["trolley_mm"][1]), None)
            high, snap = H >= pd["approach_h"], abs(T - centre) <= pd.get("snap_t", 335)
            lane = band["lane"] if band else row["lane"] if snap else "unknown"
            # 호이스트가 내려오는 중(descending)이어야 합니다: 운반 높이(226 H 2000)로 차선을 지나가면 안 엶(11/28 12:58 20ft).
            approach = (high and descending and snap and self._t_prev is not None
                        and abs(T - centre) <= abs(self._t_prev - centre))
            if band is not None:
                gate = still or approach   # 차선 범위 안: 실제 T로 그림
            elif snap:
                # 차선 범위 밖·가까운 차선 가운데가 snap_t 안: 서 있어도 그 가운데로 그림
                # (차선 사이에서 잠깐 멈춘 트롤리의 실제 T로 그리면 옆 차선 헤드가 걸림, 11/28 K1 T 3492)
                t_drop, gate = centre, approach or (still and high and descending)
            else:
                # 보정 안 된 차선(어느 차선 가운데와도 snap_t 넘게 멂): 서 있고 짐이 내려오거나(H ≥ approach_h)
                # 착지 높이 근처면 실제 T로 엶. 운반 높이로 멈춘 것(안 내려옴·착지 높이 아님)은 안 엶(11/28)
                gate = still and ((high and descending) or land_band)
        key = "400" if plc["spreader_twinMode"] or plc["spreader_length"] == 400 else str(plc["spreader_length"])
        length = pd["len_px"].get(key)
        sx, sy = frame_size[0] / pd["ref_w"], frame_size[1] / pd["ref_h"]
        # 차선마다 원근으로 길이·세로 자리가 다름(226 12/07~08: 차선 B 40ft 컨테이너 윗면이 차선 A보다 약 8% 짧고 가운데가 9px
        # 헤드 쪽): len_q(트롤리 1mm당 길이 비율)·land_yq(1mm당 세로 px). 없으면 0 = 모든 차선 같은 길이·land_y(예전과 같음).
        if length is not None and pd.get("len_q"):
            length = length * (1.0 + float(pd["len_q"]) * (t_drop - pd["land_t0"]))
        cx = (pd["land_x0"] + pd["land_q"] * (t_drop - pd["land_t0"])) * sx
        cy = (pd["land_y"] + float(pd.get("land_yq") or 0.0) * (t_drop - pd["land_t0"])) * sy
        box = zone = None
        if length is not None:
            # shortcut: 세로 차선(226, 트롤리가 x로 움직임)만 됩니다. 가로 차선 카메라는 가운데 식부터 y로 바꿔야 합니다.
            half_l, half_w = length * sy / 2.0, pd["width_px"] * sx / 2.0
            box = [cx - half_w, cy - half_l, cx + half_w, cy + half_l]
            zone = _yt_expand(box, pd["hds_margin_w"] * pd["width_px"] * sx, pd["hds_margin_l"] * length * sy)
            if all(k in pd for k in ("ground_x0", "ground_q", "ground_y")):
                # 위험구역은 짐 높이(F)가 아니라 작업자 발이 있는 바닥 높이 자리로 옮깁니다(크기는 그대로, 바닥 자리보다 조금 큼).
                # 226: 바닥 x = 216 + 0.187 × (T − 3195)(차선 페인트), y 400(소실점·위아래 배율). 11/28
                dx = (pd["ground_x0"] + pd["ground_q"] * (t_drop - pd["land_t0"])) * sx - cx
                dy = pd["ground_y"] * sy - cy
                zone = [zone[0] + dx, zone[1] + dy, zone[2] + dx, zone[3] + dy]
        open_ = kind is not None and (gate if kind == "carry" else still) and box is not None and 0 <= cx < frame_size[0]
        # 사람 진입 위험구역만 따로 켜는 기준(hds_lock_h, 12/01 현장 요청): 스프레더가 잠겨 있고 hoist_pos가 이 값 이상(절반쯤
        # 내려옴)이면 트롤리 정지·다가옴·들어 올림과 관계없이 켜고, 풀리면 끕니다. 구역은 차선 가운데로 붙이지 않고 실제 T를
        # 따라 움직입니다. 적하(빈 스프레더가 내려옴)는 안 잠긴 상태라 지금까지처럼 적하 창이 열린 동안 켭니다.
        # 값이 없으면 낙하 위치 창(open)만 따릅니다. 헤드압착 판정은 이 값과 관계없이 창을 따릅니다.
        hds_lock = None
        if "hds_lock_h" in pd and zone is not None:
            shift = (pd["ground_q"] if "ground_q" in pd else pd["land_q"]) * (T - t_drop) * sx
            lock_zone = [zone[0] + shift, zone[1], zone[2] + shift, zone[3]]
            lock_cx = cx + pd["land_q"] * (T - t_drop) * sx
            hds_lock = locked and H >= pd["hds_lock_h"] and 0 <= lock_cx < frame_size[0]

        # 격자(vision_grid)가 있으면 실제 위험구역은 격자 칸([YT GRID] 줄)이라, 이 사각형은 안 쓰는 값으로 표시(12/10 로그가 헷갈림)
        rect_name = "HDS" if self.grid is None else "HDS 사각형(안 씀, 격자 칸 사용)"

        def note(opened):
            self.carry += 1 if opened else 0
            what = {"carry": "잠근 짐 운반", "loading": "빈 스프레더 내려옴(적하)", None: "운반·내려옴 아님"}[kind]
            logger.info(f"[YT] plc {self.name} 낙하 위치 {'열림' if opened else '닫힘'}({what}): T={T} H={H} "
                        f"lock_H={self._lock_h} 잠김 {locked} 착지 {plc['spreader_landPin']} 트롤리 정지 {still} "
                        f"다가옴 {approach} 차선 {f'미등록 T={T}' if lane == 'unknown' else lane} 차선 가운데 {centre} "
                        f"F의 T={t_drop} 길이 {key} "
                        f"F={[round(v) for v in box] if box else None} {rect_name}={[round(v) for v in zone] if zone else None}")

        held = self._drop_held
        if held is not None and (kind not in (None, held["kind"]) or (held["kind"] == "carry" and not locked)
                                 or (held["kind"] == "loading" and (locked or plc["spreader_landPin"] is True))):
            # 바로 닫음: 창 종류가 바뀜, 운반은 풀림, 적하는 잠김·착지
            note(False)
            held = self._drop_held = self._grace_since = None
        if open_:
            if held is None:
                note(True)
            self._drop_held, self._grace_since = {"kind": kind, "box": box, "zone": zone, "t_drop": t_drop}, None
        elif held is not None:
            # 닫힐 조건이어도 close_grace_sec(기본 0) 안에는 같은 창으로 보고 마지막 F·위험구역·T로 이어 셉니다
            # (운반 중 트롤리·호이스트가 같이 잠깐 멈추면 다가옴이 끊겨 헤드압착·사람 진입 시간이 처음부터 다시 세짐, 11/28 K1)
            self._grace_since = t if self._grace_since is None else self._grace_since
            if t - self._grace_since < float(pd.get("close_grace_sec", 0.0)):
                kind, box, zone, t_drop, open_ = held["kind"], held["box"], held["zone"], held["t_drop"], True
            else:
                note(False)
                self._drop_held = self._grace_since = None
        # 잠김 기준이 켜졌으면 실제 T 자리, 아니면 창(운반·적하)이 열린 동안 그 창의 구역
        # 적하 창(빈 스프레더가 YT 짐을 집으러 내려옴)은 hds_on_loading일 때만(12/08 사용자: 선적은 들어 올려 떠날 때 일정 높이까지)
        hds_open, hds_zone = (True, lock_zone) if hds_lock else             (open_ and (hds_lock is None or (kind == "loading" and bool(self.config.get("hds_on_loading", False)))), zone)
        if hds_open != self._hds_open:
            self._hds_open = hds_open
            if "hds_lock_h" in pd:
                logger.info(f"[YT] plc {self.name} 위험구역 {'켬' if hds_open else '끔'}(잠김 {locked}, H={H}, "
                            f"기준 H {pd['hds_lock_h']} 이상): T={T} {rect_name}={[round(v) for v in hds_zone] if hds_zone else None}")
        return {"open": open_, "kind": kind, "box": box, "hds_zone": hds_zone, "hds_open": hds_open, "carry": self.carry,
                "size": "40ft twin" if key == "400" else f"{key}ft",
                "hold_sec": float(pd["hold_sec"]), "min_ioa": float(pd["min_ioa"]),
                # 헤드를 못 본 YT: F가 샤시 끝 밖으로 이만큼 넘게 나가면 알람(기본 스프레더 길이 F의 10%)
                "overhang_px": float(pd["overhang_px"]) * sy if "overhang_px" in pd else 0.1 * (length or 0.0) * sy,
                "head_end": pd.get("head_end"),
                "T": T, "H": H, "lock_H": self._lock_h, "spreader_length": plc["spreader_length"],
                "twin": plc["spreader_twinMode"], "approach": approach, "lane_t": centre, "t_drop": t_drop,
                # 차선 번호(plc_lanes), "unknown" = 보정 안 된 차선, None = 차선 판단 안 씀(approach_h·plc_lanes 없음)
                "lane": lane}

    def _log_stats(self, t, containers):
        """topdown에서 본 컨테이너·탱크를 10초씩 모아, 하나라도 봤으면 한 줄 남깁니다(11/27).
        4호기 녹화기(/home/hudaters/record.py)가 이 줄로 YT 카메라 녹화를 켜고 끕니다. 문구를 바꾸면 녹화기도 같이 고쳐야 합니다."""
        s = self._stats
        if s is None or t - s["t0"] >= 10.0:
            if s is not None and s["seen"]:
                logger.info(f"[YT] stats {self.name} frames={s['frames']} seen={s['seen']} "
                            f"containers={s['container']} tanks={s['tank']}")
            s = self._stats = {"t0": t, "frames": 0, "seen": 0, "container": 0, "tank": 0}
        s["frames"] += 1
        if containers:
            s["seen"] += 1
        for o in containers:
            s["tank" if o.name.startswith("TANK") else "container"] += 1

    def _pass_chassis(self, t, chassis, drop, frame_size, others=()):
        """YT 통과(12/10 사용자 "예상 착지 지점이 생성된 시점에 그 아래를 지나가는 빈 샤시 YT가 2초간 감지되면 헤드압착",
        "지나가는 샤시만"): chassis = 셀 물체(YT 헤드·빈·반 샤시), others = 섰는지만 볼 물체(컨테이너). 짐 아래를 지나가는 YT는 샤시가
        짐에 가려 잘 안 잡히고 헤드가 잘 잡혀 헤드도 셉니다(12/10 합성 샘플: 짐이 낮을 때 샤시 0번, 헤드 4초 0.8~0.9).
        헤드압착 창이 열려(drop open) F가 있을 때, F와 pass_chassis_min_ioa 넘게 겹친 헤드·샤시가 통째로
        (앞뒤 끝이 같은 쪽으로, 화면 끝에 닿은 끝은 빼고) 최근 1초에 F 길이 × pass_chassis_min_speed 넘게 움직이면 지나가는 샤시로 보고,
        열린 F 아래 처음 들어온 때부터 pass_chassis_hold_sec 넘으면 hit.
        뺄 것(섰던 것): 착지 자리(F, 창이 닫혀도 30초 기억) 아래 앞뒤 끝이 다 1초 가까이 멈춘 샤시·컨테이너(others). 창과 상관없이
        기억하고, 그 자리(60초)에서 새 번호로 나온 빈 샤시도 섰던 것으로 봅니다. PLC carry 창은 선적에서 짐을 들어 올린 뒤에도 열려,
        컨테이너 실은 채 서 있던 YT가 짐을 들자 새 번호 빈 샤시로 바로 떠날 수 있어서입니다. 한쪽 끝만 움직이면(짐에 가림) 셈도 빼기도
        안 합니다. 추적 번호가 바뀐 샤시(1초 안에 사라진 번호 자리와 겹침)는 F 아래 처음 들어온 시각을 이어받습니다.
        F 아래이거나 F 바로 앞에서 F 쪽으로 달리던 YT가 짐에 가려 안 보이게 되면(위에서 보면 매달린 컨테이너 바로 아래 YT는 거의 안 잡힘)
        마지막 속도로 옮긴 자리가 열린 F와 겹치는 동안 최대 3초까지 F 아래 있는 것으로 셉니다. 다시 보였는데 서 있으면 그만 셉니다.
        12/09 새 모델 검출 4.5시간(탑 4대): 창이 열린 동안 F 아래 빈 샤시 97건은 짐 받으려고 서 있던 샤시였고 통째 이동은 2초에
        F 길이의 3% 안이었습니다(짐이 내려오며 상자 한쪽 끝만 바뀌는 것은 통째 이동이 아님)."""
        cfg = self.config
        hold = float(cfg.get("pass_chassis_hold_sec") or 0)
        if hold <= 0 or not frame_size:
            self.pass_q, self.pass_first, self.pass_stood, self.pass_spots, self.pass_coast = {}, {}, set(), {}, {}
            self.pass_since = self.pass_last = self.pass_F = None
            return None
        box = drop.get("box") if drop is not None else None
        if box is not None:
            self.pass_F = (t, list(box))
        Fs = self.pass_F[1] if self.pass_F is not None and t - self.pass_F[0] <= 30.0 else None   # 섰는지 보는 착지 자리
        # 지나감을 세는 자리(창 열림). 영상 방식에서 빈 스프레더가 높이 떠(HIGH) 기다리는 동안은 안 셈: 격자 approach는 HIGH에도 창을 열어
        # 선적 자리로 들어오는 실은 YT의 헤드가 F를 지나가며 울렸음(12/10 22:12:10 246)
        vis = drop.get("vision") if drop is not None else None
        high = (vis or {}).get("state") == VisionCraneState.HIGH
        # 영상 방식은 스프레더가 실제로 내려오는 중일 때만(pass_chassis_desc_drop, 12/12 3-2: 떠 있는 동안 지나가는 YT마다 울림)
        hover = vis is not None and float(cfg.get("pass_chassis_desc_drop") or 0) > 0 and not vis.get("desc")
        if vis is None and drop is not None and drop.get("H") is not None and cfg.get("grid_op_from_yt") and cfg.get("grid_entry_state"):
            # PLC 방식도 같게(12/13 밤 사용자 판독 226 12/12 02:13:18: 안 잠긴 빈 스프레더가 멈춰 떠 있는데 지나간 YT로 울림): 잠김(컨테이너
            # 듦)이거나 호이스트가 실제로 내려오는 중(t_still_sec 기록에서 descend_min 넘게 H 증가)일 때만 셈
            hist, mn = self._plc_hist, (self.drop_cfg or {}).get("descend_min", 50)
            hover = hover or not (self._lock_prev is True or (hist and drop["H"] - hist[0][2] >= mn))
        k = float(cfg.get("pass_chassis_cross_tol") or 0)
        if vis is not None and k > 0 and (vis.get("cross_ratio") is None or vis["cross_ratio"] > k):
            hover = True   # 컨테이너가 아직 차선 옆(가로로 오는 중)
        if vis is not None and vis.get("no_crush"):
            hover = True   # 빈 스프레더면 YT 통과도 안 셈(vision_empty_no_crush, 12/22 사용자)
        Fo = box if box is not None and drop.get("open") and not high and not hover else None
        min_ioa = float(cfg["pass_chassis_min_ioa"])

        def ioa(b, F):
            return _yt_intersection(b, F) / max(_yt_box_area(b), 1e-6) if F is not None else 0.0

        def near(b, c):
            return calculate_iou(b, c) >= 0.3 or _yt_point_in_box(_yt_center(b), c)

        ref = Fs or [0.0, 0.0, 0.0, 0.6 * float(frame_size[1])]   # 착지 자리를 아직 모르면 세로 차선·화면 높이 60%
        a = 1 if ref[3] - ref[1] >= ref[2] - ref[0] else 0       # 차선 방향 축(F의 긴 쪽)
        edge = float(frame_size[a])
        v_min = float(cfg["pass_chassis_min_speed"]) * (ref[a + 2] - ref[a])
        objs = [(o, True) for o in chassis] + [(o, False) for o in others]
        head_names = set(cfg["head_classes"])
        heads = [o.box for o in chassis if o.name in head_names and o.score >= float(cfg["vision_head_score"])]

        def attached(c, h):
            # 같은 YT의 헤드: 차선 가로로 헤드 폭 절반 넘게 겹치고 샤시 앞 끝과 틈이 헤드 길이 안(_held_base와 같은 기준)
            if min(c[1 - a + 2], h[1 - a + 2]) - max(c[1 - a], h[1 - a]) < 0.5 * (h[1 - a + 2] - h[1 - a]):
                return False
            gap = c[a] - h[a + 2] if _yt_center(h)[a] < _yt_center(c)[a] else h[a] - c[a + 2]
            return -0.5 * (h[a + 2] - h[a]) <= gap <= h[a + 2] - h[a]
        seen = {o.tid for o, _ in objs}
        gone = [(k, q[-1][1]) for k, q in self.pass_q.items() if k not in seen and t - q[-1][0] <= 1.0]
        self.pass_spots = {k: v for k, v in self.pass_spots.items() if t - v[0] <= 60.0}
        best = None
        for o, is_chassis in objs:
            if o.tid not in self.pass_q:
                if any(near(o.box, sb) for _, sb in self.pass_spots.values()):
                    self.pass_stood.add(o.tid)   # 섰던 자리에서 나온 새 번호(짐 들린 뒤 보이는 빈 샤시, 번호 바뀜)
                for k, last in gone:
                    if k in self.pass_first and near(o.box, last):
                        self.pass_first.setdefault(o.tid, self.pass_first[k])
            q = self.pass_q.setdefault(o.tid, deque())
            q.append((t, list(o.box)))
            while len(q) > 2 and t - q[1][0] >= 1.0:
                q.popleft()
            span, moving = t - q[0][0], False
            if span >= 0.8 - 1e-6:   # 1초 가까이 봐야 셈(감시 없을 때 추론 초당 3장)
                b0, b1 = q[0][1], q[-1][1]
                free = [b1[k] - b0[k] for k in (a, a + 2) if 2.0 < min(b0[k], b1[k]) and max(b0[k], b1[k]) < edge - 2.0]
                lim = v_min * span
                if free and all(abs(d) < lim for d in free):
                    if ioa(o.box, Fs) >= min_ioa:
                        self.pass_stood.add(o.tid)
                moving = bool(free) and (len(free) == 1 or free[0] * free[1] > 0) and min(abs(d) for d in free) >= lim
            if o.tid in self.pass_stood:
                self.pass_spots[o.tid] = (t, list(o.box))
            if not is_chassis or Fo is None:
                continue
            if vis is not None and o.name not in head_names and any(attached(o.box, h) for h in heads):
                # 영상 방식은 헤드가 보이면 샤시로 안 셈(12/21 사용자 "샤시면 컨테이너가 안착할 곳"): 샤시는 헤드가 가렸을 때 대신 세는 용.
                # PLC 방식은 그대로(226 12/20 15:38: 헤드가 착지 자리 아래 1.9초 있다가 샤시로 이어 2초를 채움)
                self.pass_coast.pop(o.tid, None)   # 가려진 것으로 옮겨 세지도 않음
                continue
            r = ioa(o.box, Fo)
            run = moving and o.tid not in self.pass_stood
            if run:
                v = sum(free) / len(free) / span   # 차선 방향 속도(px/초, 부호 있음)
                FL = Fo[a + 2] - Fo[a]
                Fx = list(Fo)
                Fx[a], Fx[a + 2] = Fo[a] - 0.3 * FL, Fo[a + 2] + 0.3 * FL
                toward = v * ((Fo[a] + Fo[a + 2]) - (o.box[a] + o.box[a + 2])) > 0
                if r >= min_ioa or (toward and ioa(o.box, Fx) >= min_ioa):
                    # F 아래이거나 F 바로 앞(F 길이 30% 안)에서 F 쪽으로 달림: 짐에 가려 안 보이게 되면 이 속도로 옮겨 셈
                    self.pass_coast[o.tid] = (self.pass_first.setdefault(o.tid, t) if r >= min_ioa else self.pass_first.get(o.tid),
                                              t, list(o.box), v, o)
            elif o.tid in self.pass_coast and span >= 0.8 - 1e-6 and (
                    o.tid in self.pass_stood or (free and all(abs(d) < v_min * span for d in free))):
                self.pass_coast.pop(o.tid)   # 보이는데 섰음: 지나가는 것 아님
            if r < min_ioa:
                continue
            self.pass_first.setdefault(o.tid, t)
            if run and (best is None or self.pass_first[o.tid] < best[0]):
                best = (self.pass_first[o.tid], o, r, v)
        # 짐에 가려 안 보이게 된 지나가는 YT(12/10 합성 샘플: 헤드가 F 끝에 닿자마자 매달린 컨테이너에 가려 1.5~2초 검출 없음): 이번 장면에서
        # 달리는 것으로 안 잡혔으면 마지막 속도로 옮긴 자리가 열린 F와 겹치는 동안(마지막으로 본 뒤 3초까지) F 아래 있는 것으로 셈.
        # 서 있던 것은 여기 들어오지 않음.
        for k, (first, tl, cb, v, o) in list(self.pass_coast.items()):
            if tl == t:
                continue
            pb = list(cb)
            pb[a] += v * (t - tl)
            pb[a + 2] += v * (t - tl)
            r = ioa(pb, Fo)
            if Fo is None or t - tl > 3.0 or (r < min_ioa and first is not None):
                self.pass_coast.pop(k)   # 창 닫힘·3초 넘음·옮긴 자리가 F를 벗어남
                continue
            if r < min_ioa:
                continue   # 가려진 채 아직 F 앞
            if first is None:
                first = self.pass_first.setdefault(k, t)
                self.pass_coast[k] = (first, tl, cb, v, o)
            if best is None or first < best[0]:
                best = (first, _YTObj(pb, o.tid, o.score, o.name, o.cls), r, v)
        for k in [k for k, q in self.pass_q.items() if t - q[-1][0] > 1.0]:   # 1초 넘게 안 보임
            self.pass_q.pop(k)
            if k not in self.pass_coast:
                self.pass_first.pop(k, None)
            self.pass_stood.discard(k)
        if best is None:
            if self.pass_last is None or t - self.pass_last > 1.0:
                self.pass_since = self.pass_last = None
            return None
        gap_ok = self.pass_last is not None and t - self.pass_last <= 1.0
        self.pass_since = min(self.pass_since, best[0]) if gap_ok and self.pass_since is not None else best[0]
        self.pass_last = t
        first, o, r, speed = best
        return {"sec": round(t - self.pass_since, 2), "hold_sec": hold, "box": list(o.box), "tid": o.tid, "label": o.name,
                "score": o.score, "class_id": o.cls, "ioa": round(r, 3), "speed_px": round(abs(speed), 1),
                "min_ioa": min_ioa, "reason": "yt_passing_under_load"}

    def _log_plc(self, target):
        """PLC로 고른 YT가 바뀔 때 한 줄 남깁니다(plc_lanes 보정·오탐 분석용: 양하 때 CPS 차선 = 트롤리 차선이어야 맞음)."""
        note = None if target is None else (
            target["cps_lane"], target["trolley_lane"], target["locked"],
            tuple(unit.uid for unit in self.units if unit.plc["over"]))
        if note == self._plc_note:
            return
        self._plc_note = note
        if target is None:
            logger.info(f"[YT] {self.name} PLC 안 씀(영상만으로 판정)")
            return
        cps_lane, trolley_lane, locked, uids = note
        logger.info(f"[YT] {self.name} PLC·CPS: CPS 차선 {cps_lane if cps_lane is not None else '없음'}, "
                    f"트롤리 차선 {trolley_lane if trolley_lane is not None else '없음'}, "
                    f"스프레더 {'잠김' if locked else '열림'} → 컨테이너가 매달린 YT "
                    f"{', '.join(f'YT{uid}' for uid in uids) or '없음'}")

    def _head_owner(self, unit, t, cfg):
        """이번 정차에서 헤드를 못 본 유닛의 샤시를 절반 넘게 덮는, 헤드가 보이는(head_memory_sec 안) 다른 감시 유닛 번호.
        같은 YT가 앞으로 더 나가며 옛 자리에 남은 유닛이나, 샤시 일부만 따로 잡힌 유닛을 가립니다. 앞뒤로 선 다른 YT는 샤시가 거의 안 겹칩니다.
        주인은 샤시를 실제로 검출한 유닛만. 헤드 앞쪽에 놓인 가상 샤시는 앞 YT 자리를 덮어 앞 YT 헤드압착을 놓치게 함(12/21 리뷰).
        PLC 운반 경로에만 씁니다(스프레더 대리 경로는 재생 근거가 없어 그대로)."""
        if unit.head is not None and unit.head_seen >= unit.stop_since:
            return None
        area = _yt_box_area(unit.chassis_box)
        return next((o.uid for o in self.units if o is not unit and o.armed and not o.from_container and o.chassis_source == "detected"
                     and o.head is not None
                     and o.head_seen >= o.stop_since and t - o.head_seen <= cfg["head_memory_sec"]
                     and _yt_intersection(o.chassis_box, unit.chassis_box) >= 0.5 * area), None)

    def _spreader_units(self, spreaders, t, frame_size, matched, cfg):
        """멈춘 스프레더로 YT를 만들고 켭니다(spreader_units). 자리 = (가운데 - 화면 가운데) ÷ 상자 길이."""
        W, H = frame_size
        for sp in spreaders:
            w, h = sp.box[2] - sp.box[0], sp.box[3] - sp.box[1]
            length = max(w, h, 1.0)
            cx, cy = _yt_center(sp.box)
            key = ((cx - W / 2.0) / length, (cy - H / 2.0) / length)
            unit = min((u for u in self.units if u.from_spreader and u.uid not in matched
                        and math.dist(key, u.sp_key) <= (0.5 if u.armed else 0.5)),
                       key=lambda u: math.dist(key, u.sp_key), default=None)
            if unit is None:
                unit = _YTUnit(self.next_uid, None, sp, t, False, self.name)
                unit.from_container = unit.from_spreader = True
                unit.sp_anchor = key
                self.next_uid += 1
                self.units.append(unit)
            matched.add(unit.uid)
            if math.dist(key, unit.sp_anchor) > cfg["spreader_depart_ratio" if unit.armed else "spreader_stop_ratio"]:
                if unit.armed:
                    logger.info(f"[YT] {self.name} YT{unit.uid} 감시 끝(감시 {t - unit.armed_at:.1f}초): 스프레더가 움직임")
                    unit.disarm()
                unit.sp_anchor, unit.stop_since, unit.waited, unit.sp_moved = key, t, False, True
            unit.sp_key = key
            unit.last_seen = t
            if unit.sp_moved:
                unit.cover_seen = t   # 움직였다가 선 스프레더만 감시를 켬(늘 같은 자리에 잡히는 고정물 막기)
            if not unit.armed:
                # 땅 높이 자리: 화면 가운데를 중심으로 (땅 40ft 길이 ÷ 지금 길이)만큼 줄임. 20ft 스프레더는 땅 길이도 절반.
                ground = self.ground_len or self.hint.get("length_px")
                if ground and length / max(min(w, h), 1.0) < 3.5:
                    ground = ground / 2.0
                k = min(1.0, ground / length) if ground else 1.0
                box = [W / 2.0 + (sp.box[0] - W / 2.0) * k, H / 2.0 + (sp.box[1] - H / 2.0) * k,
                       W / 2.0 + (sp.box[2] - W / 2.0) * k, H / 2.0 + (sp.box[3] - H / 2.0) * k]
                unit.set_geometry(box, box)

    def _match_unit(self, head_box, exclude):
        best, best_dist = None, None
        center = _yt_center(head_box)
        limit = 0.5 * math.hypot(head_box[2] - head_box[0], head_box[3] - head_box[1])
        for unit in self.units:
            if unit.uid in exclude or unit.head is None:
                continue
            if unit.armed and self.config["container_units"] and calculate_iou(head_box, unit.head.box) < 0.3:
                continue   # 감시 중에는 옆으로 지나가는 다른 YT 헤드로 자리를 옮기지 않음(12/09)
            # 감시 중 고정한 박스가 아니라 마지막으로 본 헤드 위치와 비교해야 출발하는 YT를 따라갑니다.
            dist = math.dist(center, _yt_center(unit.head.box))
            if dist <= max(limit, unit.width) and (best_dist is None or dist < best_dist):
                best, best_dist = unit, dist
        return best

    def _match_chassis_only(self, head, ch, exclude, half_classes):
        """헤드가 붙을 샤시만 보던 YT: 헤드와 짝지은 샤시가 그 YT 샤시 박스 안에 있거나, 이번에 샤시가 안 보였으면
        그 YT가 마지막으로 본 샤시와 헤드가 짝지어지면(_yt_pair_heads 간격) 그 YT입니다."""
        for unit in self.units:
            if unit.head is not None or unit.uid in exclude or unit.from_container:
                continue
            if unit.armed and self.config["container_units"]:
                continue   # 감시 중에는 지나가는 다른 YT 헤드를 붙이지 않음(12/09)
            if (_yt_point_in_box(_yt_center(ch.box), unit.chassis_box) if ch is not None
                    else _yt_pair_heads([head], [unit.chassis], half_classes)[0][1] is not None):
                return unit
        return None

    def _learn_chassis(self, head, ch, half_classes):
        """헤드+샤시 짝의 차선 방향·샤시 길이(반 샤시는 상자 2배)·폭·헤드와의 간격을 가상 샤시 값(hint)으로 둡니다."""
        w, h = ch.box[2] - ch.box[0], ch.box[3] - ch.box[1]
        axis, half = (1 if h >= w else 0), ch.name in half_classes
        self.hint.update(axis="y" if axis else "x", length_px=max(w, h) * (2.0 if half else 1.0), width_px=min(w, h))
        if not half:   # 반 샤시는 헤드와의 사이에 실린 20ft가 있을 수 있어 간격은 배우지 않습니다.
            self.hint["gap_px"] = max(0.0, max(head.box[axis], ch.box[axis]) - min(head.box[axis + 2], ch.box[axis + 2]))

    def armed(self):
        """양하 감시 중인 YT가 있는지. 있으면 topdown을 매 프레임 추론합니다(Camera.backreach_inference_due)."""
        vision = (self.snapshot.get("drop") or {}).get("vision") or {}
        return (any(unit["armed"] for unit in self.snapshot["units"])
                or vision.get("state") in VisionCraneState.ACTIVE)


class _YTDetectorBase(TopdownDetector):
    """YT 이벤트 공통. 카메라의 양하 감시 상태(kwargs['yt_snapshot'])를 받아 판단만 합니다."""
    gui_name = "YT"
    # topdown(1280 입력)을 쓰므로 가로 1280으로 받습니다.
    stream_max_width = 1280
    reported = ()   # 작업자 신고로 쌓인 번호(report_yt_event → _yt_reported_events)

    def __init__(self, config, roi_poly=None, roi_lines=None):
        super().__init__(deep_merge_dict(YT_DEFAULT_CONFIG, config), roi_poly, roi_lines)
        self.report_seen = {}   # 신고 상자용: 종류별 마지막으로 본 topdown 상자(_yt_reported_events)

    def frame_inputs(self, cam, ctx):
        # 이번 프레임의 양하 감시 상태(카메라의 YTDischargeMonitor가 프레임마다 한 번 갱신)를 YT 두 이벤트가 같이 받습니다.
        return {**super().frame_inputs(cam, ctx), 'yt_snapshot': ctx.yt_snapshot}


class YTHeadCrushDetector(_YTDetectorBase):
    """하락 예측 지점이 적재영역을 벗어난 상태가 deviation_hold_sec 이상이면 알람합니다."""
    gui_name = "YT HEAD CRUSH"
    alarm_once_per_object = False   # 목숨과 연결: 같은 컨테이너라도 위험이 이어지면 쿨다운(5초)마다 다시 알람

    def process(self, tracks, track_map, frame, fid, **kwargs):
        snapshot = kwargs.get('yt_snapshot') or {}
        hold = float(self.config["deviation_hold_sec"])
        triggered = _yt_reported_events(self, YT_HEAD_CRUSH_EVENT, frame, fid, kwargs)
        drop = snapshot.get("drop")
        vhit = (drop or {}).get("vision_hit")
        if vhit is not None and vhit["sec"] >= drop["hold_sec"]:
            # 영상 크레인 상태(VisionCraneState): 내려오는 짐의 예상 착지 자리에 그 차선 헤드가 hold_sec 넘게 들어감
            # 헤드를 못 보고 샤시로 센 경우(head_unseen_chassis)는 그 샤시가 알람 물체
            label, obj = ("YT_HEADER", vhit["head_box"]) if vhit["head_box"] is not None else ("YT_CHASSIS_EMPTY", vhit["base_box"])
            alarm = _yt_event_object(label, obj, 1.0, 0, TOPDOWN_CLASS_NAMES.index(label))
            vs = drop["vision"]
            triggered.append({
                'tid': alarm['tid'], 'bbox': [float(v) for v in vhit["box"]],
                'frame': frame.copy() if frame is not None else None, 'fid': fid,
                'privacy_tracks': kwargs.get('privacy_tracks', []), 'privacy_fid': fid, 'objects': [alarm],
                'decision_trace': {
                    'detector': 'YTHeadCrushDetector', 'reason': vhit["reason"], 'direction': vhit["reason"],
                    'unit': None, 'cycle': drop["carry"], 'window': 'vision', 'hit': vhit, 'hold_sec': drop["hold_sec"],
                    'min_ioa': drop["min_ioa"], 'footprint': vhit["box"], 'head_box': vhit["head_box"],
                    'vision_state': vs["state"], 'lane': vs["lane"], 'size': vs["size"], 's': vs["s"], 'plc': None,
                },
            })
        phit = (drop or {}).get("pass_hit")
        if phit is not None and phit["sec"] >= phit["hold_sec"]:
            # YT 통과(12/10 사용자): 헤드압착 창이 열린 동안 예상 착지 자리 F 아래를 지나가는 YT(헤드·빈·반 샤시)
            alarm = _yt_event_object(phit["label"], phit["box"], phit["score"], phit["tid"], phit["class_id"])
            triggered.append({
                'tid': alarm['tid'], 'bbox': [float(v) for v in phit["box"]],
                'frame': frame.copy() if frame is not None else None, 'fid': fid,
                'privacy_tracks': kwargs.get('privacy_tracks', []), 'privacy_fid': fid, 'objects': [alarm],
                'decision_trace': {
                    'detector': 'YTHeadCrushDetector', 'reason': phit["reason"], 'direction': phit["reason"],
                    'unit': None, 'cycle': drop.get("carry"), 'window': 'pass', 'hit': phit, 'hold_sec': phit["hold_sec"],
                    'min_ioa': phit["min_ioa"], 'footprint': drop.get("box"), 'chassis_box': phit["box"], 'head_box': None,
                    'vision_state': (drop.get("vision") or {}).get("state"), 'lane': drop.get("lane"), 'plc': None,
                },
            })
        for unit in snapshot.get("units", []):
            hit = unit["drop"]
            proxy = unit.get("proxy") if drop is None else None
            if proxy and hit is not None and unit["armed"] and hit["sec"] >= proxy["hold_sec"]:
                # 스프레더 방식(spreader_proxy, 12/01): PLC 없이 스프레더 상자를 옮긴 바닥면으로 같은 기준을 봅니다.
                alarm = _yt_event_object(unit["head_label"], hit["box"], unit["head_score"], unit["head_tid"],
                                         unit["head_class_id"])
                triggered.append({
                    'tid': alarm['tid'], 'bbox': [float(v) for v in hit["box"]],
                    'frame': frame.copy() if frame is not None else None, 'fid': fid,
                    'privacy_tracks': kwargs.get('privacy_tracks', []), 'privacy_fid': fid, 'objects': [alarm],
                    'decision_trace': {
                        'detector': 'YTHeadCrushDetector', 'reason': hit["reason"], 'direction': hit["reason"],
                        'unit': unit["uid"], 'cycle': unit["cycle"], 'window': 'spreader', 'hit': hit,
                        'hold_sec': proxy["hold_sec"], 'min_ioa': proxy["min_ioa"], 'overhang_px': proxy["overhang_px"],
                        'footprint': proxy["box"], 'offset_px': proxy["offset_px"],
                        'chassis_box': unit["chassis_box"], 'head_box': unit["head_box"], 'plc': None,
                    },
                })
                continue
            if drop is not None and hit is not None and unit["armed"] and hit["sec"] >= drop["hold_sec"]:
                # PLC 낙하 위치 방식(plc_drop, 11/28): 내려앉을 바닥면에 헤드가 들어감 / 헤드를 못 봤는데 짐이 샤시 끝 밖으로 나감
                alarm = _yt_event_object(unit["head_label"], hit["box"], unit["head_score"], unit["head_tid"],
                                         unit["head_class_id"])
                triggered.append({
                    'tid': alarm['tid'],
                    'bbox': [float(v) for v in hit["box"]],
                    'frame': frame.copy() if frame is not None else None,
                    'fid': fid,
                    'privacy_tracks': kwargs.get('privacy_tracks', []),
                    'privacy_fid': fid,
                    'objects': [alarm],
                    'decision_trace': {
                        'detector': 'YTHeadCrushDetector', 'reason': hit["reason"], 'direction': hit["reason"],
                        'unit': unit["uid"], 'cycle': unit["cycle"], 'window': drop["kind"], 'hit': hit,
                        'hold_sec': drop["hold_sec"], 'min_ioa': drop["min_ioa"], 'overhang_px': drop["overhang_px"],
                        'footprint': drop["box"], 'trolley_pos': drop["T"], 'hoist_pos': drop["H"],
                        'lock_hoist_pos': drop["lock_H"], 'spreader_length': drop["spreader_length"],
                        'spreader_twin': drop["twin"], 'approach': drop["approach"], 'lane_centre_t': drop["lane_t"],
                        'lane': drop["lane"],
                        'chassis_box': unit["chassis_box"], 'plc': unit["plc"],
                    },
                })
                continue
            container, evaluation = unit["container"], unit["evaluation"]
            if not unit["armed"] or container is None or not evaluation or not evaluation["deviated"]:
                continue
            if unit["deviation_sec"] < hold:
                continue
            if evaluation["direction"] not in self.config.get("crush_directions", ("head", "end", "tail", "cross")):
                continue
            alarm = _yt_event_object(container["label"], container["box"], container["score"], container["tid"],
                                     container["class_id"])
            head = _yt_event_object(unit["head_label"], unit["head_box"], unit["head_score"], unit["head_tid"],
                                    unit["head_class_id"])
            triggered.append({
                'tid': alarm['tid'],
                'bbox': [float(v) for v in container["box"]],
                'frame': frame.copy() if frame is not None else None,
                'fid': fid,
                'privacy_tracks': kwargs.get('privacy_tracks', []),
                'privacy_fid': fid,
                'objects': [alarm, head],
                'decision_trace': {
                    'detector': 'YTHeadCrushDetector',
                    'reason': f"drop_point_outside_load_area_{evaluation['direction']}",
                    'unit': unit["uid"], 'cycle': unit["cycle"],
                    'container_size': container["size"],
                    'deviation_sec': unit["deviation_sec"], 'deviation_hold_sec': hold,
                    'evaluation': evaluation, 'load_area': unit["load_area"],
                    'chassis_box': unit["chassis_box"], 'head_box': unit["head_box"],
                    'spreader_box': container["spreader_box"],
                    'plc': unit["plc"],
                },
            })
        return triggered


class _StaticSpots:
    """제자리에서 안 움직이는 "사람" 검출 자리(바닥에 쌓인 콘 더미 등)를 찾습니다(사람 진입이 씀, 11/29).
    BUCKET초마다 자리(가운데가 NEAR px 안)에 잡힌 상자의 중앙값 상자를 내고, 기준 상자에서 움직인 거리(_shift)가
    still_px 안인 채로 static_sec 넘게 머물면 물체로 봅니다. 움직임이 still_px를 넘거나 GAP초 넘게 안 보이면 그 자리에서 다시
    셉니다. 물체로 본 자리는 FORGET초 동안 안 보여도(짐·YT에 가려짐) 기억하고, match와 같은 허용(still_px × 2) 안에서 밀린 것은
    다시 세지 않습니다. 12/07 4호기 246 바닥 표시가 10분 넘게 가려졌다가(옛 FORGET 600초) 또는 3px 밀려 180초를 다시 세는 사이
    위험구역 3초로 HDS 오탐 2건을 냈습니다."""
    BUCKET, NEAR, GAP, FORGET = 10.0, 12.0, 60.0, 1800.0

    def __init__(self, static_sec, still_px):
        self.static_sec, self.still_px = float(static_sec), float(still_px)
        self.spots = []

    def update(self, t, boxes):
        b = int(t // self.BUCKET)
        for box in boxes:
            c = _yt_center(box)
            near = [s for s in self.spots if math.dist(c, s["ref"]) <= self.NEAR]
            spot = min(near, key=lambda s: math.dist(c, s["ref"])) if near else None
            if spot is None:
                spot = {"ref": c, "anchor": None, "since": None, "last_b": None, "b": b, "pts": [], "static": False}
                self.spots.append(spot)
            if spot["b"] != b:
                self._close(spot)
                spot["b"], spot["pts"] = b, []
            spot["pts"].append(box)
            spot["seen"] = t
        self.spots = [s for s in self.spots if t - s["seen"] <= (self.FORGET if s["static"] else self.GAP)]

    def _close(self, spot):
        """끝난 BUCKET 하나의 중앙값으로 기준점을 이어 가거나 다시 셉니다. 3장 안 되면(깜빡임) 건너뜁니다."""
        pts, b = spot["pts"], spot["b"]
        if len(pts) < 3:
            return
        m = [float(v) for v in np.median(np.asarray(pts, dtype=float)[:, :4], axis=0)]
        tol = 2 * self.still_px if spot["static"] else self.still_px
        moved = spot["anchor"] is None or self._shift(m, spot["anchor"]) > tol
        # 물체로 보기 전에는 중앙값이 GAP초 넘게 끊기면 다시 셈(다른 사람이 같은 자리에 섰다가 또 선 것을 잇지 않게)
        lapsed = not spot["static"] and spot["last_b"] is not None and (b - spot["last_b"]) * self.BUCKET > self.GAP
        if moved or lapsed:
            spot["anchor"], spot["ref"], spot["since"] = m, _yt_center(m), b * self.BUCKET
        spot["last_b"] = b
        spot["static"] = (b + 1) * self.BUCKET - spot["since"] >= self.static_sec

    @staticmethod
    def _shift(a, b):
        """두 상자가 움직인 거리(px): 가로·세로마다 양쪽 변 중 덜 움직인 변의 값, 그중 큰 쪽.
        한쪽 변만 늘었다 줄었다 하는 상자(콘 더미 그림자, 11/29 10:04)는 그대로로, 통째로 옮겨 간 상자는 옮긴 만큼으로 봅니다."""
        d = np.abs(np.subtract(a[:4], b[:4]))
        return float(max(min(d[0], d[2]), min(d[1], d[3])))

    def match(self, box):
        """상자가 물체로 본 자리의 기준 상자에서 still_px × 2 안(_shift)이면 그 자리, 아니면 None."""
        return next((s for s in self.spots if s["static"] and self._shift(box, s["anchor"]) <= 2 * self.still_px), None)


class YTZonePersonDetector(_YTDetectorBase):
    """YT 양하 감시 중(YT 헤드나 빈·반 샤시가 5초 정지)에 위험구역(노랑) 안에 작업자가 있으면 알람합니다.
    위험구역은 감시 중인 YT마다 빈 샤시 박스로 만듭니다(yt_danger_zone, 가로 비율 danger_zone_width_ratio). PLC 낙하 위치
    방식이면 F로 만듭니다. 차선 방향을 잡았으면 차선과 나란하게 기울입니다(zone_shapes). 운전자 하차 구역(주황)도 같이 봅니다.
    작업 차선 ROI가 있으면 그 안의 사람만 봅니다.
    사람 박스가 구역에 조금이라도 겹치면 안으로 봅니다. 안으로 안 잡힌 프레임이 연속 person_miss_frames
    이하면 머문 시간을 이어 셉니다(검출 깜빡임). static_person_sec가 0보다 크면 그 시간 넘게 제자리(static_person_px 안)인
    "사람"은 물체(콘 더미 등)로 보고 뺍니다(_StaticSpots, 감시 창과 관계없이 늘 셈)."""
    gui_name = "YT ZONE PERSON"
    # 같은 사람이 구역에 계속 있으면 쿨다운(기본 60초, 12/16 사용자 30 → 60, 12/10 600 → 30)마다 다시 알람합니다. 쿨다운은 사람(추적 번호)마다입니다(12/10 사용자, 위험구역·운전자 하차
    # 같이). 12/01~12/07에 번호만으로 셌더니 작은 상자가 몇 초마다 새 번호를 받아 4호기 246이 하루 679건을 냈습니다(카메라 하나면 40건).
    # 그래서 알람 낸 사람 자리를 기억해(remember), 그 번호가 사라진 뒤 same_spot_sec 안에 그 자리에 나타난 새 번호는 쿨다운이 끝날
    # 때까지 같은 사람으로 봅니다(_same_as_fired).
    alarm_once_per_object = False
    cooldown_per_object = True

    def __init__(self, config, roi_poly=None, roi_lines=None):
        super().__init__(config, roi_poly, roi_lines)
        sec = float(self.config.get("static_person_sec", 0))
        self.static = _StaticSpots(sec, self.config.get("static_person_px", 1.5)) if sec > 0 else None
        self.inside_since = {}   # 추적 번호 -> 구역 안으로 처음 잡힌 시각
        self.missed = {}         # 추적 번호 -> 구역 안으로 안 잡힌 연속 프레임 수
        self.last_inside = {}    # 추적 번호 -> 구역 안으로 마지막으로 잡힌 시각(기준 전에 나간 사람 로그용)
        self.fired = {}          # 알람 낸 사람 추적 번호 -> {"box": 마지막 상자, "t": 알람 시각, "seen": 마지막으로 본 시각}
        self._t = None           # 마지막 판정 시각(remember가 씀)

    def on_fired(self, ev):
        self.remember(ev['tid'], ev['bbox'])   # 번호가 바뀐 같은 사람을 쿨다운 동안 거름(_same_as_fired)

    def remember(self, tid, box):
        """Camera가 이 판정기의 이벤트를 실제로 낸 뒤 부릅니다(쿨다운에 막힌 판정은 기억하지 않음).
        tid는 이벤트 번호(TOPDOWN_TID_BASE + 추적 번호, _yt_event_object)라 추적 번호로 바꿔 기억합니다."""
        if self._t is not None:
            self.fired[int(tid) - TOPDOWN_TID_BASE] = {"box": [float(v) for v in box[:4]], "t": self._t, "seen": self._t}

    def _same_as_fired(self, person, t, visible, camera_key):
        """쿨다운 안에 알람 낸 사람이 사라지고 same_spot_sec 안에 그 자리(상자를 사방 same_spot_grow배 넓힘)에 나타난 새 번호면
        그 사람으로 보고 기억을 이 번호로 옮깁니다(옮겼으면 True). 기억에 있는 번호의 판정은 same_person으로 표시돼 Camera가 안 냅니다."""
        gap, grow = float(self.config.get("same_spot_sec", 5.0)), float(self.config.get("same_spot_grow", 0.5))
        for tid, spot in list(self.fired.items()):
            if tid == person.tid or tid in visible or t - spot["seen"] > gap:
                continue
            x1, y1, x2, y2 = spot["box"]
            g = max(x2 - x1, y2 - y1) * grow
            if _yt_intersection(person.box, [x1 - g, y1 - g, x2 + g, y2 + g]) > 0:
                self.fired[person.tid] = dict(spot, box=[float(v) for v in person.box[:4]], seen=t)
                del self.fired[tid]
                logger.info(f"[YT ZONE] cam={camera_key} 사람 tid={person.tid}는 {t - spot['seen']:.1f}초 전 사라진 tid={tid}"
                            f"(알람 {t - spot['t']:.0f}초 전) 자리라 같은 사람으로 보고 쿨다운까지 알람 안 함")
                return True
        return False

    def danger_zones(self, snapshot):
        """감시 중인 YT마다 (YT 상태, 위험구역 [x1, y1, x2, y2]). 화면(Camera.draw)도 이 구역을 그립니다.
        PLC·CPS를 쓸 수 있으면 잠근 컨테이너가 그 YT 위에 매달려 있는 동안(unit["plc"]["over"])만 구역을 켭니다."""
        drop = snapshot.get("drop")
        if drop is not None:
            # PLC 낙하 위치 방식(plc_drop, 11/28): YT와 관계없이 낙하 바닥면 F를 hds_margin만큼 넓힌 구역(ground_* 키가 있으면
            # 바닥 높이 자리로 옮김, _plc_drop), 창이 열린 동안만
            where = {"uid": None, "cycle": drop["carry"], "chassis_box": drop["box"],
                     "plc": {k: drop[k] for k in ("kind", "T", "H", "lock_H", "spreader_length", "twin", "box",
                                                  "approach", "lane_t", "t_drop", "lane")}}
            zone = drop["hds_zone"]
            if drop.get("vision") is not None and drop.get("lane_box") is not None and drop["box"] is not None:
                # 영상 크레인 상태: 폭은 사람 진입 설정(hds_side_lanes·lane_px, 없으면 danger_zone_width_ratio)으로 다시 그림.
                # 감시는 헤드압착 설정을 읽어 216·226·236 카메라 설정 0.42로 좁게 나왔음(12/09 오버레이)
                zone = yt_danger_zone(drop["lane_box"], drop["lane_axis"],
                                      yt_vision_zone_ratio(self.config, drop.get("lane_px"), drop["lane_len"]),
                                      drop["lane_len"], drop["box"], float(self.config.get("hds_landing_margin_l", 0.15)))
            return [(where, zone)] if drop["hds_open"] else []
        ratio = float(self.config["danger_zone_width_ratio"])
        at_landing = bool(self.config.get("hds_at_landing", True))
        margin_l = float(self.config.get("hds_landing_margin_l", 0.15))
        return [(unit, yt_danger_zone(unit["chassis_box"], unit["axis"], ratio, unit.get("chassis_length"),
                                      ((unit.get("proxy") or {}).get("box") if at_landing else None), margin_l))
                for unit in snapshot.get("units", [])
                # 스프레더 방식이면 스프레더 바닥면이 그 YT 자리에 닿아 있는 동안만(spreader_over, 방식을 안 쓰면 None)
                if unit["armed"] and (unit["plc"] is None or unit["plc"]["over"]) and unit.get("spreader_over") is not False]

    def driver_zones(self, snapshot, zones):
        """운전자 하차 구역(driver_zone_ratio): 위험구역(zones = danger_zones)이 켜진 동안, 헤드를 본 감시 중 YT마다
        헤드 상자를 x축 양쪽으로 헤드 폭 × driver_zone_ratio씩, y축 앞뒤로 헤드 길이 × driver_zone_len_ratio씩 키운 구역
        (YT 상태 + hds_kind "driver", [x1, y1, x2, y2]). 앞뒤 1.5배(12/02 사용자 결정): 감시 중인 YT의 헤드 자리는 고정이라
        다시 세는 기준(샤시 길이의 depart_move_ratio) 미만으로 움직이면 어긋나는데, 좌우 띠만으로는 실제 헤드 옆이 비어
        운전자 하차를 놓쳤습니다(12/02 11:00:32, 52px 전진).
        PLC 낙하 위치 방식이면 낙하 바닥면 F가 샤시에 걸린 YT만(옆 차선에 세워 둔 YT 빼기), 아니면 위험구역이 켜진 YT만 봅니다.
        shortcut: 진행 방향을 따지지 않아 조수석 쪽 사람도 하차로 봅니다(11/30 사용자 결정). x축이라 세로 차선 카메라용입니다."""
        ratio = float(self.config["driver_zone_ratio"])
        if ratio <= 0 or not zones:
            return []
        drop = snapshot.get("drop")
        if drop is not None and drop.get("vision") is not None:
            # 영상 크레인 상태: 감시 켠 YT 대신 상태가 기억한 그 차선 헤드
            units = [{"uid": None, "cycle": drop["carry"], "chassis_box": drop["box"], "head_box": hb,
                      "chassis_source": "detected", "plc": None} for hb in drop.get("driver_heads") or []]
        else:
            units = [u for u in snapshot.get("units", []) if u["armed"] and _yt_intersection(u["chassis_box"], drop["box"]) > 0] \
                if drop is not None else [u for u, _ in zones]
        out = []
        for unit in units:
            if unit["chassis_source"] == "chassis_only":
                continue   # 헤드를 못 본 YT(헤드 상자 = 샤시 상자)
            x1, y1, x2, y2 = unit["head_box"]
            grow, grow_len = (x2 - x1) * ratio, (y2 - y1) * float(self.config["driver_zone_len_ratio"])
            out.append((dict(unit, hds_kind="driver"), [x1 - grow, y1 - grow_len, x2 + grow, y2 + grow_len]))
        return out

    def zone_shapes(self, snapshot):
        """판정·화면에 쓰는 구역 [(YT 상태, 네 점)]: 위험구역은 차선 방향(snapshot lane_dir)으로 기울인 평행사변형
        (yt_lane_polygon, 방향을 아직 못 잡았으면 직사각형), 운전자 하차 구역은 직사각형입니다."""
        if snapshot.get("grid_zones") is not None:
            return snapshot["grid_zones"]   # 격자 칸 구역(YTGridZones): 켜는 시점·하차·차 진행 차로까지 정해 둠
        zones = self.danger_zones(snapshot)
        lane = snapshot.get("lane_dir")
        return ([(where, yt_lane_polygon(zone, lane)) for where, zone in zones]
                + [(where, yt_lane_polygon(zone, None)) for where, zone in self.driver_zones(snapshot, zones)])

    def process(self, tracks, track_map, frame, fid, **kwargs):
        snapshot = kwargs.get('yt_snapshot') or {}
        t = snapshot.get("timestamp")
        zones = self.zone_shapes(snapshot)
        persons = [obj for obj in _yt_parse_tracks(kwargs.get('topdown_tracks'))
                   if obj.name in self.config["person_classes"]]
        if self.config["use_roi"] and len(self.roi_poly) >= 3:
            # 관제(또는 마법사)가 준 작업 차선 ROI가 있으면 그 안에 가운데가 있는 사람만 봅니다(YT와 같은 기준). 없으면 화면 전체.
            roi = self.roi_poly.tolist()
            persons = [person for person in persons if point_in_polygon(roi, *_yt_center(person.box))]
        if self.static is not None and t is not None:
            self.static.update(t, [person.box for person in persons])
        visible = {person.tid for person in persons}
        if t is not None:
            self._t = t
            cool = float(self.config.get("cooldown_sec", 600))
            self.fired = {tid: s for tid, s in self.fired.items() if t - s["t"] < cool}   # 쿨다운 지난 기억은 버림
            for person in persons:
                if person.tid in self.fired:
                    self.fired[person.tid].update(box=[float(v) for v in person.box[:4]], seen=t)
                else:   # 구역·머무름과 관계없이 바로 옮김(번호가 짧게 여러 번 바뀌어도 자리가 이어지게)
                    self._same_as_fired(person, t, visible, kwargs.get('camera_key'))
        if t is None or not zones:
            self._log_left(kwargs.get('camera_key'), list(self.inside_since), "감시가 끝남")
            self.inside_since, self.missed, self.last_inside = {}, {}, {}
            return _yt_reported_events(self, YT_ZONE_PERSON_EVENT, frame, fid, kwargs)
        hold = float(self.config["person_hold_sec"])
        triggered, inside = _yt_reported_events(self, YT_ZONE_PERSON_EVENT, frame, fid, kwargs), set()
        frame_copy = None
        full = bool(self.config.get("grid_person_full_inside", True))
        center = bool(self.config.get("grid_person_center", False))
        for person in persons:
            x1, y1, x2, y2 = person.box[:4]
            # 격자 구역(작업·하차·차로)은 사람 상자 네 모서리가 모두 안이어야(12/10 사용자), 격자가 아닌 구역은 조금만 겹쳐도 안.
            # 차 진행 차로(차선 2열)는 비스듬히 봐서 사람 상자도 머리 쪽이 lean 쪽으로 밀리니, 발이 있는 반대쪽 절반만 봄(12/10 236
            # 20:30:02·246 04:03:57: 차 앞 같은 차선에 선 사람 상자가 기우는 쪽 차선 경계를 2~6px 넘어 빠지던 것)
            def corners(unit):
                lean = unit.get("lean") or 0
                a = (x1 + x2) / 2 if lean < 0 else x1
                b = (x1 + x2) / 2 if lean > 0 else x2
                return ((a, y1), (b, y1), (b, y2), (a, y2))
            # (grid_person_center, 기본 끔) 작업·하차 칸은 사람 상자 가운데 점 하나가 안이면 안. 차로와 격자가 아닌 구역은 아래 규칙 그대로
            hits = [(unit, zone) for unit, zone in zones
                    if (point_in_polygon(zone, (x1 + x2) / 2, (y1 + y2) / 2) if center and unit.get("grid") in ("work", "driver")
                        else all(point_in_polygon(zone, x, y) for x, y in corners(unit)) if full and unit.get("grid")
                        else _yt_box_touches_polygon(person.box, zone))]
            if not hits:
                continue
            spot = self.static.match(person.box) if self.static is not None else None
            if spot is not None:
                if spot.get("logged") != hits[0][0]["cycle"]:
                    spot["logged"] = hits[0][0]["cycle"]
                    logger.info(f"[YT ZONE] cam={kwargs.get('camera_key')} 사람 tid={person.tid} 점수 {person.score:.2f} "
                                f"자리 ({spot['ref'][0]:.0f},{spot['ref'][1]:.0f})가 {t - spot['since']:.0f}초 넘게 안 움직여 "
                                f"물체(콘 더미 등)로 보고 위험구역 판정에서 뺌")
                continue
            # 구역이 겹친 YT가 여럿이면 사람과 가장 가까운 YT로 기록합니다. 위험구역과 운전자 하차 구역에 함께 걸리면 하차 구역입니다
            # (226은 위험구역이 옆 차선까지 넓어 헤드 옆 대부분이 위험구역 안이라, 위험구역을 먼저 보면 하차가 거의 안 남음).
            # grid_driver_hds_first면 작업 구역(first)이 하차보다 먼저. 알람을 미루는 구역(wait)은 맨 뒤: 앞길 구역에도 있으면 그것으로 울림
            unit, zone = min(hits, key=lambda hit: (bool(hit[0].get("wait")), not hit[0].get("first"), hit[0].get("hds_kind") != "driver",
                                                    math.dist(_yt_center(person.box), _yt_center(hit[0]["chassis_box"]))))
            inside.add(person.tid)
            since = self.inside_since.setdefault(person.tid, t)
            self.last_inside[person.tid] = t
            if t - since < hold or unit.get("wait"):
                continue
            if frame_copy is None and frame is not None:
                frame_copy = frame.copy()
            obj = _yt_event_object(person.name, person.box, person.score, person.tid, person.cls)
            triggered.append({
                'tid': obj['tid'],
                'bbox': [float(v) for v in person.box],
                'frame': frame_copy,
                'fid': fid,
                'privacy_tracks': kwargs.get('privacy_tracks', []),
                'privacy_fid': fid,
                'objects': [obj],
                'same_person': person.tid in self.fired,   # 쿨다운 안에 알람 낸 사람(번호가 바뀐 경우 포함): Camera가 안 냄, 화면 표시는 함
                'decision_trace': {
                    'detector': 'YTZonePersonDetector',
                    'reason': 'driver_alighting_zone' if unit.get("hds_kind") == "driver" else 'person_in_discharge_danger_zone',
                    'unit': unit["uid"], 'cycle': unit["cycle"],
                    'danger_zone': [[float(x), float(y)] for x, y in zone],
                    'lane_dir': snapshot.get("lane_dir"),
                    'danger_zone_width_ratio': float(self.config["danger_zone_width_ratio"]),
                    'inside_sec': round(t - since, 2), 'person_hold_sec': hold,
                    'grid': unit.get("grid"), 'full_inside': bool(full and unit.get("grid")),
                    'plc': unit["plc"],
                },
            })
        # 이번 프레임에 구역 안으로 안 잡힌 사람은 끊긴 프레임을 세고, person_miss_frames를 넘으면 지웁니다(다시 0초).
        limit = int(self.config["person_miss_frames"])
        missed = {tid: 0 if tid in inside else self.missed.get(tid, 0) + 1 for tid in self.inside_since}
        self.missed = {tid: n for tid, n in missed.items() if n <= limit}
        self._log_left(kwargs.get('camera_key'), [tid for tid in self.inside_since if tid not in self.missed], "나감")
        self.inside_since = {tid: since for tid, since in self.inside_since.items() if tid in self.missed}
        self.last_inside = {tid: last for tid, last in self.last_inside.items() if tid in self.inside_since}
        return triggered

    def _log_left(self, camera_key, tids, reason):
        """위험구역에 알람 기준(person_hold_sec)의 절반 넘게 머물다 기준 전에 사라진 사람을 한 줄 남깁니다(정탐·오탐 분석용)."""
        hold = float(self.config["person_hold_sec"])
        for tid in tids:
            since = self.inside_since[tid]
            stayed = self.last_inside.get(tid, since) - since
            if hold / 2 <= stayed < hold:
                logger.info(f"[YT ZONE] cam={camera_key} 사람 tid={tid} 위험구역에 {stayed:.1f}초 머물다 {reason}"
                            f"(기준 {hold:g}초)")
                request_raw_clip("near", YT_ZONE_PERSON_EVENT, [camera_key], since + stayed,
                                 {"reason": "left_before_hold", "tid": tid, "inside_sec": round(stayed, 2), "person_hold_sec": hold})


def yt_draw_zones(image, snapshot, shapes, scale=(1.0, 1.0), ui=1.0):
    """격자(진한 초록 선, 작업 칸 빨강 반투명)와 위험구역(노랑, WORK)·운전자 하차 구역(주황, DRIVER)·차 진행 차로(하늘, LANE)·
    낙하 예상 구역(자홍)을 반투명으로 칠하고, 구역마다 왼쪽 위 안쪽에 그 색 바탕 검은 글자 이름표를 답니다(12/15 사용자: 노랑 둘이 안 갈림).
    shapes는 YTZonePersonDetector.zone_shapes 결과(없으면 빈 목록). GUI 화면(Camera.draw)과 관제 사진(12/10 사용자)이 같이 씁니다."""
    sx, sy = float(scale[0]), float(scale[1])

    def pt(x, y):
        return int(round(x * sx)), int(round(y * sy))

    grid = snapshot.get("grid")
    if grid:
        lines = grid.get("lines", [])
        for (x1, y1), (x2, y2) in lines:
            cv2.line(image, pt(x1, y1), pt(x2, y2), (40, 140, 20), max(1, int(round(ui))))
        # 작업 칸 빨강은 위험구역(노랑 D)과 다를 때만 따로 칠함. 같으면(12/10 하나로 합침) 노랑 하나만 보이게(겹쳐 칠하면 노랑이 묻혀 안 보였음)
        if grid.get("hds_on") and grid.get("W") and grid.get("W") != grid.get("D") and len(lines) >= 11:
            c0, c1, r0, r1 = grid["W"]
            hh = lines[0][1][1]
            y0, y1 = r0 * hh / 20.0, (r1 + 1) * hh / 20.0

            def xl(i, y):
                (ax, ay), (bx, by) = lines[i]
                return ax + (bx - ax) * (y - ay) / max(1.0, by - ay)
            poly = np.array([pt(xl(c0, y0), y0), pt(xl(c1 + 1, y0), y0), pt(xl(c1 + 1, y1), y1), pt(xl(c0, y1), y1)], np.int32)
            layer = image.copy()
            cv2.fillPoly(layer, [poly], (40, 40, 235))
            image[:] = cv2.addWeighted(image, 0.6, layer, 0.4, 0)
            cv2.polylines(image, [poly], True, (40, 40, 235), max(1, int(round(2 * ui))))
    kinds = {"driver": ((0, 140, 255), "DRIVER"), "traffic": ((255, 200, 0), "LANE")}
    polys = [(*kinds.get("driver" if where.get("hds_kind") == "driver" else where.get("grid"), ((0, 255, 255), "WORK")),
              np.array([pt(x, y) for x, y in zone], np.int32)) for where, zone in shapes]
    drop = snapshot.get("drop")
    if drop and drop.get("open") and drop.get("box") is not None:
        # 낙하 예상 구역(F, 자홍): 창이 열린 동안 반투명으로(12/10 사용자, 테두리 선만으로는 잘 안 보임)
        x1, y1, x2, y2 = drop["box"]
        polys.append(((255, 0, 255), None, np.array([pt(x1, y1), pt(x2, y1), pt(x2, y2), pt(x1, y2)], np.int32)))
    if polys:
        # grid_driver_hds_first: 하차 칸에서 작업 구역과 겹친 곳은 안 칠함
        cuts = [np.array([pt(x, y) for x, y in where["cut"]], np.int32) if where.get("cut") else None for where, _ in shapes]
        cuts += [None] * (len(polys) - len(cuts))

        def paint(img, poly, cut, draw):
            keep = img.copy() if cut is not None else None
            draw(img, [poly])
            if cut is not None:
                mask = cv2.fillPoly(np.zeros(img.shape[:2], np.uint8), [cut], 1) > 0
                img[mask] = keep[mask]

        layer = image.copy()
        for (color, _, poly), cut in zip(polys, cuts):
            paint(layer, poly, cut, lambda im, p: cv2.fillPoly(im, p, color))
        image[:] = cv2.addWeighted(image, 0.7, layer, 0.3, 0)
        for (color, _, poly), cut in zip(polys, cuts):
            paint(image, poly, cut, lambda im, p: cv2.polylines(im, p, True, color, max(1, int(round(2 * ui)))))
        fs, tk, h, w = 0.4 * ui, max(1, int(round(ui))), image.shape[0], image.shape[1]
        for color, tag, poly in polys:
            if tag:
                (tw, tht), base = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, fs, tk)
                bw, bh = tw + 4 * tk, tht + base + 2 * tk
                x0 = min(max(0, int(poly[:, 0].min()) + 2 * tk), w - bw)
                y0 = min(max(0, int(poly[:, 1].min()) + 2 * tk), h - bh)
                cv2.rectangle(image, (x0, y0), (x0 + bw, y0 + bh), color, -1)
                cv2.putText(image, tag, (x0 + 2 * tk, y0 + tk + tht), cv2.FONT_HERSHEY_SIMPLEX, fs, (0, 0, 0), tk, cv2.LINE_AA)
    return image


def yt_event_overlay(image, snapshot, event_name, trace, ui=1.0):
    """관제 이벤트 사진용 칠하기(12/10 사용자 "드로우에 필요한 것 외에 상자가 너무 많다"): 격자 선과 알람을 낸 구역만.
    사람 진입은 그 사람이 들어간 구역(decision_trace danger_zone, 하차 구역이면 주황, 차 진행 차로면 하늘) 하나, 헤드압착은 낙하 예상 구역(자홍)만.
    다른 YT의 구역·작업 칸 빨강은 단말 화면(yt_draw_zones)에만 그립니다."""
    snap = dict(snapshot or {})
    if snap.get("grid"):
        snap["grid"] = {**snap["grid"], "hds_on": False}
    shapes = []
    if event_name == YT_ZONE_PERSON_EVENT:
        snap.pop("drop", None)
        zone = (trace or {}).get("danger_zone")
        if zone:
            shapes = [({"hds_kind": "driver"} if trace.get("reason") == "driver_alighting_zone" else {"grid": trace.get("grid")}, zone)]
    return yt_draw_zones(image, snap, shapes, ui=ui)


def yt_overlay_units(snapshot, topdown_tracks, min_cover=0.2):
    """화면에 그릴 YT 감시 표시만 남긴 스냅샷(12/10 사용자): 감시 중(armed)이고 지금 프레임에 그 자리(샤시·헤드 상자)를
    사람이 아닌 topdown 물체가 상자 넓이의 min_cover 넘게 덮은 YT만. 대기 YT("YT n WAIT" 글자)는 그리지 않습니다.
    4-2 12/10 클립 6개: 감시 중 표시의 9.5%, 대기 표시의 41%가 물체 없이 남았음(스프레더로 만든 YT는 길게 24초). 감시·판정은 그대로."""
    snapshot = snapshot or {}
    person = TOPDOWN_CLASS_NAMES.index("PERSON")
    boxes = [t[:4] for t in (topdown_tracks if topdown_tracks is not None else []) if int(t[6]) != person]

    def seen(box):
        if not box:
            return False
        area = max(1.0, _yt_box_area(box))
        return any(_yt_intersection(box, b) >= min_cover * area for b in boxes)

    units = [u for u in snapshot.get("units", []) if u.get("armed") and (seen(u.get("chassis_box")) or seen(u.get("head_box")))]
    return dict(snapshot, units=units)


def yt_draw_overlay(image, snapshot, scale=(1.0, 1.0), ui=1.0):
    """감시 중인 YT의 적재영역(빨강), 하락 예측 바닥면(초록/자홍), 이탈 시간을 BGR 이미지에 그립니다.
    작업 차선 ROI(초록)는 사용자가 그린 ROI라 Camera.draw가 항상 그리고, 격자·위험구역(노랑)은 Camera.draw가
    yt_draw_zones로 칠합니다(YTZonePersonDetector.zone_shapes).
    scale은 추론 좌표 → 그리는 화면 배율, ui는 글자·선 굵기 배율입니다(Camera.draw와 같음)."""
    sx, sy = float(scale[0]), float(scale[1])

    def pt(x, y):
        return int(round(x * sx)), int(round(y * sy))

    def th(v):
        return max(1, int(round(v * ui)))

    def rect(box, color, thickness):
        cv2.rectangle(image, pt(box[0], box[1]), pt(box[2], box[3]), color, th(thickness))

    def label(text, box, color, size):
        x, y = pt(box[0], box[1])
        cv2.putText(image, text, (max(0, x), max(th(12), y - th(6))), cv2.FONT_HERSHEY_SIMPLEX, size * ui, color, th(1))

    for unit in snapshot.get("units", []):
        # 가상 샤시(헤드만 보임)·샤시만 보인 YT 표시(글꼴이 한글을 못 그려 영어로)
        source = {"virtual": " VIRTUAL", "chassis_only": " NO HEAD"}.get(unit["chassis_source"], "")
        if not unit["armed"]:
            label(f"YT {unit['uid']}{source} WAIT {unit['stopped_sec']:.0f}s", unit["chassis_box"], (200, 200, 200), 0.4)
            continue
        rect(unit["load_area"], (0, 0, 255), 2)
        evaluation = unit["evaluation"]
        status = f"YT {unit['uid']}{source} DISCHARGE"
        if evaluation:
            deviated = evaluation["deviated"]
            # 빨간 적재영역과 구분되도록 예측 바닥면은 이탈 시 자홍, 정상 시 초록으로 그립니다.
            rect(evaluation["predicted_footprint"], (255, 0, 255) if deviated else (0, 255, 0), 2)
            if deviated:
                status += f" | OFF {evaluation['direction']} {unit['deviation_sec']:.1f}/{unit['deviation_hold_sec']:.0f}s"
            else:
                status += " | ALIGNED"
        proxy = unit.get("proxy")
        if proxy and proxy["box"]:
            # 스프레더 방식 바닥면(자홍)과 헤드가 그 안에 든 시간
            rect(proxy["box"], (255, 0, 255), 2)
            status += f" | SPREADER {unit['drop']['sec']:.1f}/{proxy['hold_sec']:.0f}s" if unit["drop"] else " | SPREADER"
        label(status, unit["load_area"], (0, 0, 255), 0.45)
    drop = snapshot.get("drop")
    if drop is not None and drop["open"] and drop.get("box") is not None:
        # PLC 낙하 바닥면(plc_drop, 자홍). 위험구역(노랑)은 Camera.draw가 danger_zones로 그립니다.
        # 격자 구역(YTGridZones)은 스프레더가 높아 예상 착지 상자가 없어도 켬(12/10 1-2 GUI가 이 None 상자에 멈춤)
        rect(drop["box"], (255, 0, 255), 2)
        label(f"DROP {drop['size']}", drop["box"], (255, 0, 255), 0.45)
    vision = (drop or {}).get("vision")
    if vision is not None:
        # 영상 크레인 상태(글꼴이 한글을 못 그려 영어로): 상태·차선·s, 화면 왼쪽 위
        s = "-" if vision["s"] is None else f"{vision['s']:.2f}"
        flow = " DISCHARGE IN PROGRESS" if (snapshot.get("grid") or {}).get("flow") == "양하 진행중" else ""   # 양하작업(grid_op_from_yt)
        cv2.putText(image, f"CRANE {vision['state']} lane {vision['lane']} s {s}{flow}", (th(10), th(24)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6 * ui, (255, 0, 255), th(2))
    grid = snapshot.get("grid") or {}
    if grid.get("entry") is not None:
        # 차선별 차량진입(grid_entry_state)과 마지막 양하작업 해제 까닭, 그 아래 줄
        hms = lambda x: time.strftime("%H:%M:%S", time.localtime(x))
        txt = " | ".join(f"L{k} ON {hms(v)}" if v is not None else f"L{k} OFF" for k, v in grid["entry"].items()) or "-"
        end = grid.get("flow_end")
        cv2.putText(image, f"ENTRY {txt}" + (f" | FLOW END {end[1]} {hms(end[0])}" if end else ""), (th(10), th(48)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6 * ui, (255, 0, 255), th(2))
    return image


# ============================================================================
# § [14/20] seaside — 해측 추락(seaside_person)  (나중 파일: port_cctv/events/seaside.py)
# § 담은 것: 해측 묶음(SeaSideGroup)·4분할 영상, SeaSidePersonDetector
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader, events_base, cone_ng, early_depart, yt)만
# ============================================================================
@functools.lru_cache(maxsize=None)
def seaside_model_ready(path):
    """해측 전용 모델 파일이 있는지. 처음 본 결과를 앱이 꺼질 때까지 씁니다(실행 중에 파일이 생기거나 없어져도 올린 모델과 어긋나지 않게)."""
    if path and os.path.exists(resolve_model_path(path)):
        return True
    logger.warning(f"[MODEL] person_model이 SEASIDE인데 모델 파일({path})이 없어 해측 사람은 {HANJIN_MODEL}로 찾습니다")
    return False


def seaside_person_model():
    """해측 사람 검출 모델 키(event_config.seaside_person.person_model): HANJIN_V2(기본), TOPDOWN, SEASIDE(파일이 있을 때)."""
    key = str(SYS_CFG["event_config"].get(SEASIDE_PERSON_EVENT, {}).get("person_model") or HANJIN_MODEL).upper()
    if key == SEASIDE_MODEL and seaside_model_ready(SYS_CFG["models"].get(SEASIDE_MODEL)):
        return SEASIDE_MODEL
    return TOPDOWN_MODEL if key == TOPDOWN_MODEL else HANJIN_MODEL


# [해측 추락 방지 모듈 시작] seaside_person (관제 14 SEASIDE_DETECT)
# ----------------------------------------------------------------------------
# 크레인에 단 카메라 묶음(PCTC 2호기: 224·225 빔 위에서 안벽을 따라, 227 돔으로 바로 위에서)으로 안벽 끝 위험 구역에
# 사람이 person_hold_sec 이상 머물면 알람합니다.
# 위험 구역은 설치 때(마법사) 카메라마다 그린 다각형을 그대로 씁니다(화면 좌표, 거리 보정 없음).
#   카메라를 크레인 다리·빔에 달고 크레인은 안벽과 나란히만 움직여 화면 속 안벽 끝선이 제자리입니다.
#   끝선을 색으로 찾아 구역을 옮기던 가변 ROI는 11/25에 뺐습니다: 배가 붙으면 끝선 너머가 물이 아니라 선체라 끝선을
#   못 찾아 판정이 멈췄습니다(2호기 마법사 실행에서 세 카메라 모두 "끝선을 찾지 못해 해측 판정 중지").
# 판정: 사람 위치(foot "bottom" 박스 아래 가운데 = 비스듬히 볼 때, "center" 박스 가운데 = 바로 위에서 내려다볼 때)가
#   위험 구역 안이고 크레인 구조물 제외 구역 밖이면 머무름을 셉니다.
# 묶음: 한 카메라에서 이벤트가 나면 그 카메라 이벤트 1건으로 내고, 묶인 나머지 카메라의 그 순간 사진과 4분할 영상을
#   같은 이벤트로 남깁니다(콘 NG 묶음과 같은 방식, 카메라 간 같은 사람인지는 따지지 않음). 묶음 쿨다운
#   group_cooldown_sec 동안 묶음 안에서 새 이벤트를 내지 않습니다(겹치는 화면의 같은 사람이 2~3건으로 나가지 않게).
# TODO(현장): 머무름·쿨다운 기준값은 실제 이벤트로 다시 정합니다.
# shortcut: 카메라가 틀어져도(누가 돌림·진동) 구역은 그대로라 알아채지 못합니다. 설치 사진과 크레인 구조물을 영상끼리
#   맞춰 보는 틀어짐 점검을 넣을 때까지는 사람이 화면을 보고 확인합니다.
SEASIDE_DEFAULT_CONFIG = {
    "person_classes": ["PERSON"],     # topdown PERSON(person_model HANJIN_V2·SEASIDE면 그 모델의 사람을 이 번호로 바꿔 넣음)
    "person_hold_sec": 1.0,           # 위험 구역 안에 이만큼 머물면 알람 TODO(현장)
    "gap_tolerance_sec": 0.5,         # 검출이 잠깐 끊겨도 머무름을 이어 셈
    "group_cooldown_sec": 60.0,       # 묶음 쿨다운(12/17 사용자 확인 60초, 카메라별 cooldown_sec도 60초)
    "idle_infer_fps": 3.0,            # 구역 근처에 사람이 없을 때 사람 검출 추론 횟수(초당, 0 = 줄이지 않음)
    "near_ratio": 0.15,               # 위험 구역에서 화면 높이의 이 비율 안에 사람이 보이면 그 카메라는 매 프레임 추론
    "near_hold_sec": 3.0,             # 근처 사람이 사라진 뒤에도 이만큼 매 프레임 추론
    "foot": "bottom",                 # 사람 위치: "bottom" 박스 아래 가운데(비스듬히), "center" 박스 가운데(바로 위에서)
    # 같은 자리 다시 알람 안 함(12/07): 알람을 낸 상자와 repeat_iou 이상 겹치는 사람은 그 자리에 아무것도 안 보인 채
    # repeat_forget_sec이 지날 때까지 다시 알람하지 않음. 볼라드가 쿨다운마다 울리던 것(4호기 247 12/04 23번)을 막음.
    # 볼라드 옆에 오래 서 있는 작업자도 한 번만 울림. repeat_forget_sec 0이면 끔. 4호기 기록 재생: 0.7이면 볼라드는
    # 0.4와 똑같이 막고(21→2) 245 실제 작업자 알람은 덜 줄어듦(142→137, 0.4는 130).
    "repeat_iou": 0.7,
    "repeat_forget_sec": 600.0,
    # 카메라별(마법사, cameras.json): zone_norm 위험 구역, exclude_polys_norm 크레인 구조물 제외 구역(정규화 좌표)
    "zone_norm": None,
    "exclude_polys_norm": [],
    "group_video": True               # 묶음 4분할 영상(단말 저장)
}

# 가변 ROI 때 마법사가 적던 값. 지금은 읽지 않고, 마법사가 기존 설정을 그대로 쓸 때 지웁니다.
SEASIDE_OLD_KEYS = ("edge", "edge_norm", "sea_norm", "land_ref", "water_ref")


SEASIDE_GROUP_RECORDERS = {}   # 해측 카메라 키 -> (VideoRecorder, cam_id): 묶음 4분할 영상·함께 저장 사진


class SeaSideGroupVideo(ConeGroupVideo):
    """해측 묶음 4분할 영상(이벤트 순간 앞뒤, 단말 저장 events/seaside_group/<묶음>/videos). 이벤트 카메라는 빨간 테두리."""
    KIND = "seaside_group"
    RECORDERS = SEASIDE_GROUP_RECORDERS
    HIT_TAG = "PERSON"
    LOG = "[SEASIDE_GROUP_VIDEO]"


class SeaSideGroup(EventGroup):
    """같은 크레인 해측 카메라 묶음: 묶음 쿨다운·함께 저장. 같은 사람인지는 따지지 않습니다.
    묶이지 않은 카메라는 자기 키 이름의 1대 묶음입니다."""
    KIND = "seaside_group"
    RECORDERS = SEASIDE_GROUP_RECORDERS
    START_LOG = "[SEASIDE] 묶음 '{name}' 시작 (카메라 {members})"

    def __init__(self, name, cfg):
        super().__init__(name, cfg)
        self.last_event_t = None
        self.seq = 0

    def claim(self, camera_key, now):
        """이 카메라가 이벤트를 내도 되는지(묶음 쿨다운). 되면 지금 시각을 묶음 마지막 이벤트로 잡습니다."""
        cooldown = float(self.cfg["group_cooldown_sec"])
        with self.lock:
            if self.last_event_t is not None and now - self.last_event_t < cooldown:
                logger.debug(f"[SEASIDE] group={self.name} 묶음 쿨다운 중({now - self.last_event_t:.0f}/{cooldown:.0f}초) "
                             f"{camera_key} 조건 충족 → 새 이벤트 없음")
                return False
            self.last_event_t = now
            self.seq += 1
            return True

    def on_event(self, camera_key, event_id):
        """이벤트를 낸 뒤: 묶인 카메라가 2대 이상이면 4분할 영상을 시작하고 나머지 카메라 그 순간 사진을 남깁니다."""
        if len(self.members) < 2:
            return {}
        if self.cfg.get("group_video", True):
            self.video = SeaSideGroupVideo(self.name, self.seq, self.members, [camera_key], None)
            self.video.start()
        return save_group_companions(self, camera_key, event_id)


class SeaSidePersonDetector(TopdownDetector):
    """해측 위험 구역(설치 때 그린 그대로) 안에 사람 위치가 person_hold_sec 이상 머물면 알람합니다(카메라마다 판정).
    이벤트를 낼지는 Camera가 묶음 쿨다운(SeaSideGroup.claim)으로 한 번 더 봅니다."""
    gui_name = "SEASIDE PERSON"
    # 사람 검출 모델(한진 640·topdown 1280 입력) 중 큰 쪽에 맞춰 가로 1280으로 받습니다.
    stream_max_width = 1280

    def __init__(self, config, roi_poly=None, roi_lines=None):
        super().__init__(deep_merge_dict(SEASIDE_DEFAULT_CONFIG, config), roi_poly, roi_lines)
        c = self.config
        zone = c.get("zone_norm") or []
        self.zone = np.asarray(zone, np.float64).reshape(-1, 2) if len(zone) >= 3 else None
        self.ready = self.zone is not None
        self.foot_center = str(c.get("foot", "bottom")).lower() == "center"
        self.exclude = [p for p in (c.get("exclude_polys_norm") or []) if len(p) >= 3]
        self.group = None
        self.inside = {}          # 추적 번호 -> {"since", "last"}
        self.fired = []           # 이미 알람한 자리 [{"box", "last"}](remember, 같은 자리 다시 알람 안 함)
        self.near_until = 0.0     # 이 시각(monotonic)까지 매 프레임 추론(Camera.backreach_inference_due)
        self.overlay = None       # 화면 그리기(Camera.draw, 정규화 좌표)
        self._last_warn = 0.0

    def near(self, now):
        return now < self.near_until

    def claim(self, camera_key, now, cooldown):
        # 묶음 쿨다운: 같은 크레인의 다른 카메라가 방금 이벤트를 냈으면 안 냄(겹치는 화면의 같은 사람일 수 있음).
        return self.group.claim(camera_key, now)

    def on_fired(self, ev):
        self.remember(ev['bbox'])   # 이 자리는 비워질 때까지 다시 알람 안 함

    def companions(self, camera_key, event_id, trace):
        # 해측 묶음: 나머지 카메라 그 순간 사진과 4분할 영상(묶음이 2대 이상일 때)
        return self.group.on_event(camera_key, event_id) or None

    def remember(self, box):
        """Camera가 이 판정기의 이벤트를 실제로 낸 뒤 부릅니다(쿨다운에 막힌 판정은 기억하지 않음).
        그 상자 자리는 비어 있은 지 repeat_forget_sec이 지날 때까지 다시 알람하지 않습니다."""
        self.fired.append({"box": [float(b) for b in box[:4]], "last": time.monotonic(), "logged": False})

    def _warn(self, t, text):
        if t - self._last_warn >= 30.0:
            self._last_warn = t
            logger.warning(text)

    def process(self, tracks, track_map, frame, fid, **kwargs):
        cam_key = kwargs.get('camera_key')
        t = time.monotonic()
        if self.group is None:
            self.group = SeaSideGroup.for_camera(cam_key, self.config)
        if frame is None or not self.ready:
            self.overlay = None
            if not self.ready:
                self._warn(t, f"[SEASIDE] cam={cam_key} 위험 구역(zone_norm)이 없어 판정하지 않습니다. 마법사에서 그리세요.")
            return []
        h, w = frame.shape[:2]
        zone = self.zone
        self.overlay = {"group": self.group.name, "zone": [tuple(p) for p in zone], "persons": []}
        contour = zone.astype(np.float32).reshape(-1, 1, 2)
        hold, gap = float(self.config["person_hold_sec"]), float(self.config["gap_tolerance_sec"])
        near_d = float(self.config["near_ratio"])
        rep_iou, forget = float(self.config["repeat_iou"]), float(self.config["repeat_forget_sec"])
        self.fired = [s for s in self.fired if t - s["last"] <= forget]
        triggered, frame_copy = [], None
        for person in _yt_parse_tracks(kwargs.get('topdown_tracks')):
            if person.name not in self.config["person_classes"]:
                continue
            # 알람한 자리에 뭔가 계속 보이면(깜빡여 추적 번호가 바뀌어도) 기억을 이어 갑니다. 자리 상자는 옮기지 않습니다(걷는 사람을 따라가지 않게).
            spot = next((s for s in self.fired if calculate_iou(person.box, s["box"]) >= rep_iou), None)
            if spot is not None:
                spot["last"] = t
            # 발 위치: 비스듬히 보면 박스 아래 가운데, 바로 위에서 내려다보면(foot "center") 박스 가운데
            u = (person.box[0] + person.box[2]) / 2.0 / w
            v = ((person.box[1] + person.box[3]) / 2.0 if self.foot_center else person.box[3]) / h
            dist = cv2.pointPolygonTest(contour, (float(u), float(v)), True)   # 안 +, 밖 -(정규화 단위)
            inside = dist >= 0
            self.overlay["persons"].append((u, v, inside))
            if dist >= -near_d:
                self.near_until = t + float(self.config["near_hold_sec"])
            if not inside or any(point_in_polygon(p, u, v) for p in self.exclude):
                continue
            s = self.inside.get(person.tid)
            if s is None or t - s["last"] > gap:
                s = self.inside[person.tid] = {"since": t, "last": t}
            s["last"] = t
            if t - s["since"] < hold:
                continue
            if spot is not None:
                if not spot["logged"]:
                    spot["logged"] = True
                    logger.info(f"[SEASIDE] cam={cam_key} 사람 tid={person.tid} {[round(b) for b in person.box]}: 이미 알람한 자리 "
                                f"{[round(b) for b in spot['box']]}라 다시 알람 안 함(비어 있은 지 {forget:g}초 뒤 풀림)")
                continue
            if frame_copy is None:
                frame_copy = frame.copy()
            obj = _yt_event_object(person.name, person.box, person.score, person.tid, person.cls)
            triggered.append({
                'tid': obj['tid'],
                'bbox': [float(b) for b in person.box],
                'frame': frame_copy,
                'fid': fid,
                'privacy_tracks': kwargs.get('privacy_tracks', []),
                'privacy_fid': fid,
                'objects': [obj],
                'decision_trace': {
                    'detector': 'SeaSidePersonDetector',
                    'reason': 'person_in_seaside_zone',
                    'group': self.group.name,
                    'foot_norm': [round(u, 4), round(v, 4)],
                    'zone_norm': [[round(float(x), 4), round(float(y), 4)] for x, y in zone],
                    'foot': "center" if self.foot_center else "bottom",
                    'inside_sec': round(t - s["since"], 2), 'person_hold_sec': hold,
                },
            })
        for tid, s in self.inside.items():
            # 위험 구역에 기준(person_hold_sec)의 절반 넘게 머물다 기준 전에 나간 사람을 한 줄 남깁니다(정탐·오탐 분석용).
            stayed = s["last"] - s["since"]
            if t - s["last"] > gap and hold / 2 <= stayed < hold:
                logger.info(f"[SEASIDE] cam={cam_key} 사람 tid={tid} 위험 구역에 {stayed:.1f}초 머물다 나감(기준 {hold:g}초)")
                request_raw_clip("near", SEASIDE_PERSON_EVENT, getattr(self.group, "members", None) or [cam_key], s["last"],
                                 {"reason": "left_before_hold", "cam": cam_key, "tid": tid, "inside_sec": round(stayed, 2),
                                  "person_hold_sec": hold}, monotonic=True)
        self.inside = {tid: s for tid, s in self.inside.items() if t - s["last"] <= gap}
        return triggered


# ============================================================================
# § [15/20] ppe — 안전모·조끼 미착용(no_helmet, no_vest)  (나중 파일: port_cctv/events/ppe.py)
# § 담은 것: PPE 공용 쿨다운·묶음(PpeGroup), 조끼 이웃 카메라 나누기, PPE 크롭 도우미, NoHelmetDetector, NoVestDetector
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader, events_base, cone_ng, early_depart, yt, seaside)만
# ============================================================================
def ppe_vehicle_boxes(hanjin_vehicles, cone_obs, fid, frame_shape, max_age_frames=10):
    """안전모·조끼 운전석 빼기용 차량 상자(추론 화면 [x1, y1, x2, y2, 점수]): 한진 모델 차량 + 같은 카메라 콘 NG의 side
    YT_HEADER(트럭 머리, 12/08). 트럭이 화면을 크게 가리면 한진 모델이 차량을 못 잡는데, 4호기 22·23시 녹화 판독에서
    운전석 13장 중 한진 차량 0.3은 5장, YT_HEADER(콘 NG 기준 0.25)를 더하면 8장을 뺐고 판정이 필요한 사람 169명은 0명이 빠졌다.
    shortcut: 콘 NG가 쉬는 동안 초당 3번만 보므로 max_age_frames(10장, 약 1초) 안 검출을 씀, 프레임 수가 아닌 시각으로 바꿀 일이 생기면 고침"""
    rows = [[float(v) for v in b[:5]] for b in (hanjin_vehicles if hanjin_vehicles is not None else [])]
    return rows + ppe_side_boxes(cone_obs, SIDE_YT_HEADER_CLASS, fid, frame_shape, max_age_frames)


def ppe_side_boxes(cone_obs, cls, fid, frame_shape, max_age_frames=10):
    """같은 카메라 콘 NG side 관측(cone_obs)의 cls 상자를 추론 화면 [x1, y1, x2, y2, 점수]로. 관측이 없거나
    max_age_frames보다 오래됐으면 [](거르지 않음, 12/14 ppe_vehicle_boxes에서 뗌)."""
    if not (cone_obs and frame_shape is not None and 0 <= fid - cone_obs.get("fid", -10 ** 9) <= max_age_frames):
        return []
    iw, ih = cone_obs["wh"]
    sx, sy = frame_shape[1] / float(iw), frame_shape[0] / float(ih)
    return [[float(o["xyxy"][0]) * sx, float(o["xyxy"][1]) * sy, float(o["xyxy"][2]) * sx, float(o["xyxy"][3]) * sy,
             float(o["conf"])] for o in (cone_obs.get("others") or []) if int(o["cls"]) == cls]


def ppe_side_skip(box, shelters, chassis, shelter_min_ioa, chassis_min_ioa):
    """side 7클래스로 이 프레임만 안전모·조끼 판정을 뺄 사람이면 _log_stats 키("shelter_skip"·"chassis_skip"), 아니면 None(12/14).
    사람 상자 넓이 대비 겹침(IoA)이 대피소 상자와 shelter_min_ioa 이상이면 대피소 안 사람, 샤시 상자와 chassis_min_ioa 이상이면
    샤시에 가린 사람(둘 다 사용자 결정, 0이면 끔). 둘 다 걸리면 대피소로 셈."""
    px1, py1, px2, py2 = box
    area = max(1.0, (px2 - px1) * (py2 - py1))

    def covered(boxes, min_ioa):
        return min_ioa > 0 and any(
            max(0.0, min(px2, x2) - max(px1, x1)) * max(0.0, min(py2, y2) - max(py1, y1)) / area >= min_ioa
            for x1, y1, x2, y2, *_ in boxes)
    if covered(shelters, shelter_min_ioa):
        return "shelter_skip"
    return "chassis_skip" if covered(chassis, chassis_min_ioa) else None


def person_pass_model(events):
    """카메라의 topdown 자리(검출·추적기 trk_topdown)에서 돌릴 모델 키. YT가 있으면 topdown,
    안전모가 있으면 한진 모델, 해측만 있으면 seaside_person_model(), 모두 없으면 None."""
    if any(name in events for name in PERSON_TOPDOWN_EVENTS if name not in HANJIN_PERSON_EVENTS):
        return TOPDOWN_MODEL   # shortcut: 해측·안전모를 YT와 한 카메라에 켜면 topdown PERSON을 씀. 그런 카메라가 생기면 모델을 따로 돌림
    if NO_HELMET_EVENT in events or NO_VEST_EVENT in events:
        return HANJIN_MODEL
    return seaside_person_model() if SEASIDE_PERSON_EVENT in events else None


def hanjin_persons_as_topdown(rows, person_ids=HANJIN_PERSON_IDS):
    """hanjin_cctv_v2 검출 중 사람 2종(person·signalman, 해측 전용 모델이면 person_ids)만 topdown PERSON 번호로 바꿉니다(lowerbody는 11/26 결정으로 뺌).
    단말 system_config.json에 lowerbody 점수 기준이 남아 있어도 여기서 걸러집니다. topdown 추적기·해측 판정·화면 표시를 그대로 씁니다."""
    det = detection_array(rows)
    det = det[np.isin(det[:, 5].astype(int), person_ids)].copy()
    det[:, 5] = TOPDOWN_CLASS_NAMES.index("PERSON")
    return det


def helmet_on_person_crops(model, fr, src, persons, side=640, max_crops=3, center_frac=0.15, windows=None):
    """안전모 모델을 사람 머리 둘레의 원본 해상도 side×side 크롭에서 돌리고 fr 좌표 검출 [x1, y1, x2, y2, 점수, 클래스]로 돌려줍니다(11/28).
    전체 프레임(640)에서는 측면 카메라 머리가 약 9px라 못 찾고, 원본 1:1 크롭이면 약 26px로 찾습니다(PL64 시험: 46 사람-프레임 중
    전체 0, 크롭 25). persons: fr 좌표 사람 검출. 사람이 없으면 돌리지 않고, 앞 크롭 가운데 가까이 있는 사람은 그 크롭으로 봅니다.
    src(원본)가 없으면 fr에서 자릅니다."""
    if persons is None or len(persons) == 0:
        return np.empty((0, 6))
    src = fr if src is None else src
    k = src.shape[1] / fr.shape[1]
    out, done = [], []
    for p in sorted(persons, key=lambda p: -p[4])[:max_crops]:
        cx, cy = (p[0] + p[2]) / 2 * k, (p[1] + center_frac * (p[3] - p[1])) * k   # 머리 쪽(사람 위 15%), 조끼는 몸(40%)
        if any(abs(cx - x) < side * 0.35 and abs(cy - y) < side * 0.35 for x, y in done):
            continue
        x0 = int(np.clip(cx - side / 2, 0, max(0, src.shape[1] - side)))
        y0 = int(np.clip(cy - side / 2, 0, max(0, src.shape[0] - side)))
        d = detection_array(model.infer(src[y0:y0 + side, x0:x0 + side]))
        if windows is not None:   # 이 크롭이 덮은 자리(fr 좌표): 크롭 안 사람만 "못 찾음"으로 판정하려고(조끼)
            windows.append([x0 / k, y0 / k, (x0 + side) / k, (y0 + side) / k])
        if len(d):
            d = d.copy()
            d[:, [0, 2]] = (d[:, [0, 2]] + x0) / k
            d[:, [1, 3]] = (d[:, [1, 3]] + y0) / k
            out.append(d)
        done.append((cx, cy))
    return np.vstack(out) if out else np.empty((0, 6))


def ppe_crop_detections(model, fr, src, persons, max_persons=4):
    """사람 크롭 PPE 모델(PPE_CROP, 0 안전모·1 맨머리·2 조끼)을 사람마다 원본 크롭(좌우 15%·위 10%·아래 5% 여유)에서 돌려
    옛 두 모델과 같은 꼴로 돌려줍니다: (안전모 검출 [x1, y1, x2, y2, 점수, HELMET 클래스(0 helmet·1 no_helmet)],
    조끼 검출 [..., VEST 클래스(vest)], 크롭 자리 목록). 모두 fr 좌표. 한 사람 크롭에서 안전모와 맨머리가 겹쳐 같이 나오면
    점수가 높은 쪽만 남깁니다(후드 위 안전모처럼 둘 다 잡히는 머리). persons: fr 좌표 사람(topdown 꼴), 점수 높은 max_persons명만."""
    if persons is None or len(persons) == 0:
        return np.empty((0, 6)), np.empty((0, 6)), []
    src = fr if src is None else src
    k = src.shape[1] / fr.shape[1]
    helm, vest, wins = [], [], []
    vest_id = VEST_CLASS_NAMES.index("vest")
    for p in sorted(persons, key=lambda p: -p[5] if len(p) > 6 else -p[4])[:max_persons]:
        x1, y1, x2, y2 = (float(v) * k for v in p[:4])
        pw, ph = x2 - x1, y2 - y1
        X1, Y1 = int(max(0, x1 - 0.15 * pw)), int(max(0, y1 - 0.10 * ph))
        X2, Y2 = int(min(src.shape[1], x2 + 0.15 * pw)), int(min(src.shape[0], y1 + 1.05 * ph))
        if X2 - X1 < 4 or Y2 - Y1 < 4:
            continue
        d = detection_array(model.infer(src[Y1:Y2, X1:X2]))
        wins.append([X1 / k, Y1 / k, X2 / k, Y2 / k])
        if not len(d):
            continue
        d = d.copy()
        d[:, [0, 2]] = (d[:, [0, 2]] + X1) / k
        d[:, [1, 3]] = (d[:, [1, 3]] + Y1) / k
        heads = [r for r in d if int(r[5]) in (0, 1)]
        for r in heads:
            if any(o is not r and o[4] > r[4] and calculate_iou(r[:4], o[:4]) > 0.3 for o in heads):
                continue   # 같은 머리에 점수 높은 다른 쪽(안전모↔맨머리)이 있음
            helm.append([*r[:5], 0 if int(r[5]) == 0 else 1])
        vest += [[*r[:5], vest_id] for r in d if int(r[5]) == 2]
    as_arr = lambda rows: np.array(rows, dtype=float).reshape(-1, 6)
    return as_arr(helm), as_arr(vest), wins


PPE_GROUP_RECORDERS = {}   # 안전모·조끼 카메라 키 -> (VideoRecorder, cam_id): 묶음 함께 저장 사진


_PPE_SHARED = {"last": None}

_PPE_SHARED_LOCK = threading.Lock()


def ppe_shared_claim(now, cooldown_sec):
    """안전모·조끼 공용 쿨다운(12/03 사용자 결정): 두 이벤트가 쿨다운 하나를 같이 쓰고 이 앱의 모든 카메라가 함께 셉니다.
    한 카메라가 안전모(또는 조끼) 이벤트를 내면 cooldown_sec 동안 어떤 카메라도 안전모·조끼 이벤트를 내지 않습니다."""
    with _PPE_SHARED_LOCK:
        last = _PPE_SHARED["last"]
        if last is not None and now - last < cooldown_sec:
            return False
        _PPE_SHARED["last"] = now
        return True


# 카메라끼리 조끼 입음 나누기(12/08): 카메라 키 -> 최근 [(시각, 발 x, 발 y)](추론 화면 640x360). 조끼 모델이 사람 몸에서 조끼를
# 점수 cross_cam_min_vest_conf 이상으로 찾은 순간만 남깁니다. 몸통 색으로 본 입음은 남기지 않습니다(들고 있는 주황 물건·옆 사람
# 조끼로 틀리는 일이 있어 4호기 22·23시 녹화 시험에서 진짜 비옷 미착용 39장 중 15장을 덮었음, 모델 0.5 이상만이면 1장).
_PPE_VEST_SEEN = {}

_PPE_VEST_SEEN_LOCK = threading.Lock()


def ppe_vest_seen_add(camera_key, now, foot, keep_sec=3.0):
    with _PPE_VEST_SEEN_LOCK:
        rows = [r for r in _PPE_VEST_SEEN.get(camera_key, []) if now - r[0] <= keep_sec]
        rows.append((now, float(foot[0]), float(foot[1])))
        _PPE_VEST_SEEN[camera_key] = rows[-50:]


def ppe_vest_seen_near(maps, now, foot, radius_px, max_age_sec):
    """maps {이웃 카메라 키: 3x3 변환(이웃 발 -> 이 화면)}: 이웃이 max_age_sec 안에 조끼를 본 발을 이 화면으로 옮겨
    foot와 radius_px 안에 있으면 True(같은 사람을 마주 보는 카메라가 조끼 입은 것으로 봄)."""
    with _PPE_VEST_SEEN_LOCK:
        recent = {k: [r for r in _PPE_VEST_SEEN.get(k, []) if 0 <= now - r[0] <= max_age_sec] for k in maps}
    for k, rows in recent.items():
        for _, x, y in rows:
            q = maps[k] @ np.array([x, y, 1.0])
            if abs(q[2]) > 1e-9 and math.hypot(q[0] / q[2] - foot[0], q[1] / q[2] - foot[1]) <= radius_px:
                return True
    return False


class PpeGroup(SeaSideGroup):
    """안전모·조끼 묶음(12/02 사용자: 콘 이벤트는 콘 묶음, PPE 이벤트는 콘 + PPE 카메라 묶음). 해측 묶음처럼 묶음 쿨다운
    (group_cooldown_sec)과 나머지 카메라 그 순간 사진만 남기고, 4분할 영상은 만들지 않습니다(NPU·CPU 부하).
    안전모와 조끼가 서로 막지 않도록 이벤트마다 묶음을 따로 둡니다. 같은 사람인지는 따지지 않습니다."""
    KIND = "ppe_group"
    RECORDERS = PPE_GROUP_RECORDERS

    @classmethod
    def for_event(cls, event_name, camera_key, cfg):
        return cls.for_camera(camera_key, cfg, scope=event_name)

    @classmethod
    def start_log(cls, name, members, scope, cfg):
        return f"[PPE] {scope} 묶음 '{name}' 시작 (카메라 {members}, 묶음 쿨다운 {float(cfg.get('group_cooldown_sec', 30.0)):g}초)"

    # 4분할 영상은 만들지 않으므로 이벤트 뒤에는 기반 클래스처럼 사진만 남깁니다(해측의 영상 on_event를 쓰지 않음).
    on_event = EventGroup.on_event


BOTTOM_EDGE_FRAC = 357.5 / 360   # 사람 상자 y2가 화면 높이의 이 비율 이상이면 아래 끝에 닿음(640x360에서 y2 >= 358, 12/21)
EDGE_PX = 3   # 사람 상자가 화면 좌우 끝에서 이 픽셀 안이면 잘린 사람으로 봄(안전모·조끼 색 판정 안 함, 12/01)


class NoHelmetDetector(TopdownDetector):
    """안전모 미착용(no_helmet). hai multi_event.py HelmetDetector의 판정을 그대로 옮겼습니다(11/28).
    사람은 한진 모델 사람(topdown_tracks, topdown PERSON 번호), 머리는 안전모 모델의 no_helmet(helmet_tracks)입니다.
    사람 위 40% 안·좌우 15% 여유 안의 미착용 머리 중 머리 면적 대비 겹침(IoA)이 0.5 이상인 것을 그 사람 머리로 봅니다.
    사람마다 세션(같은 추적 번호 또는 IoU 0.3)을 두고, min_streak_sec 넘게 이어진 구간을 window_sec 안에서 합쳐
    trigger_total_sec가 되면 한 번 냅니다. 그때 머리 크롭 색이 주황·노랑 안전모 색이면 내지 않고 그 사람을 더 보지 않습니다
    (hai 현장에서 그런 안전모를 미착용으로 잘못 봄). ROI가 있으면 발이 ROI 위쪽 선 아래일 때만 봅니다(_foot_on_road)."""
    gui_name = "NO-HELMET"
    event_name = NO_HELMET_EVENT   # PPE 묶음은 이벤트마다 따로(PpeGroup.for_event)
    # 크레인 측면 카메라는 사람이 멀어 640 추론 프레임에서 머리가 약 9px라 안전모 모델이 못 찾습니다(11/28 시험).
    # 원본(1920)을 받아 사람 머리 둘레를 원본 해상도로 잘라 봅니다(helmet_on_person_crops). 추론 프레임 크기는 그대로입니다.
    stream_max_width = 1920
    PERSON_ID = TOPDOWN_CLASS_NAMES.index("PERSON")
    NO_HELMET_ID = HELMET_CLASS_NAMES.index("no_helmet")
    CHASSIS_MIN_IOA = 0.0   # 안전모는 샤시로 거르지 않음(12/14 사용자 결정, 조끼만 0.5)

    def _ppe_inputs(self, cam, ctx):
        """안전모·조끼 공통 입력: topdown 자리의 한진 사람 추적, 차량 상자(운전석 안 사람 빼기), side 대피소·샤시 상자
        (그 프레임 판정 빼기, 12/14), 색 판정용 원본."""
        cone = cam.handlers.get(CONE_NG_EVENT)
        shape = ctx.fr.shape if ctx.fr is not None else None
        # 카메라 시각: 콘 NG와 같은 기준(SourceFrameDetector.frame_inputs), 없으면 PC monotonic
        meta = cam.current_frame_meta or {}
        camera_time_of = getattr(cam.reader, 'camera_time_of', None)
        t = (camera_time_of(meta.get("pts")) if callable(camera_time_of) and meta.get("pts") is not None
             else meta.get("recv_monotonic"))
        t = time.monotonic() if t is None else float(t)
        image = cam.logic_source_frame if cam.logic_source_frame is not None else ctx.fr
        has_person = ctx.t_topdown is not None and len(ctx.t_topdown) > 0
        cone_obs = cone.ppe_side_obs(image, ctx.fid, t, has_person) if cone is not None else None
        # 콘 NG가 갠트리 이동으로 쉬는 동안(overlay None, CONE_NG process)은 대피소 붙잡기를 비움
        shelters, chassis = self._side_hold(cone_obs, ctx.fid, shape, t, cone is not None and cone.overlay is None)
        return {**super().frame_inputs(cam, ctx),
                'vehicle_boxes': ppe_vehicle_boxes(cam.last_vehicle_res, cone_obs, ctx.fid, shape),
                'shelter_boxes': shelters,
                'chassis_boxes': chassis,
                'source_frame': cam.logic_source_frame}

    def _side_hold(self, cone_obs, fid, shape, t, gantry_moving):
        """side 대피소·샤시 상자(추론 화면): 지금 관측(10프레임 안) + 최근 shelter_hold_sec·chassis_hold_sec(카메라 시각) 안에
        본 관측의 상자(12/15). 관측마다 상자가 들락날락해 걸러지지 않던 오탐. 대피소는 갠트리가 움직이면 비움(카메라가 크레인과
        같이 움직여 부스 자리가 바뀜), 샤시는 시각만 봄. 판독 114건 시뮬레이션(오탐점검_20261215 replay_remote.py)과 같은 규칙."""
        shelters = ppe_side_boxes(cone_obs, SIDE_SHELTER_CLASS, fid, shape)
        chassis = ppe_side_boxes(cone_obs, SIDE_CHASSIS_CLASS, fid, shape)
        if cone_obs is not None and cone_obs.get("fid") != self._side_fid:   # 새 관측만 한 번 담음(image는 담지 않음)
            self._side_fid = cone_obs.get("fid")
            self._held_sh.append((t, shelters))
            self._held_ch.append((t, chassis))
        if gantry_moving:
            self._held_sh = []
        self._held_sh = [(ts, b) for ts, b in self._held_sh if 0 <= t - ts <= self.shelter_hold_sec]
        self._held_ch = [(ts, b) for ts, b in self._held_ch if 0 <= t - ts <= self.chassis_hold_sec]
        return (shelters + [x for _, b in self._held_sh for x in b], chassis + [x for _, b in self._held_ch for x in b])

    def frame_inputs(self, cam, ctx):
        # 안전모 모델 머리 추적(trk_helmet)은 프레임마다 한 번 갱신합니다.
        helmet = cam.last_helmet_res if cam.last_helmet_res is not None else np.empty((0, 6))
        t_helmet = cam.trk_helmet.update(helmet)
        return {**self._ppe_inputs(cam, ctx), 'helmet_tracks': t_helmet if len(t_helmet) else np.empty((0, 7))}

    def claim(self, camera_key, now, cooldown):
        # 안전모·조끼 공용 쿨다운: 이 앱의 다른 카메라(또는 다른 PPE 이벤트)가 cooldown_sec 안에 냈으면 안 냄.
        if not ppe_shared_claim(now, cooldown):
            return False
        # PPE 묶음 쿨다운: 묶음의 다른 카메라(콘·PPE)가 방금 같은 이벤트를 냈으면 안 냄(같은 사람일 수 있음).
        return PpeGroup.for_event(self.event_name, camera_key, self.config).claim(camera_key, now)

    def companions(self, camera_key, event_id, trace):
        # PPE 묶음: 나머지 카메라 그 순간 사진(묶음이 2대 이상일 때)
        return PpeGroup.for_event(self.event_name, camera_key, self.config).on_event(camera_key, event_id) or None

    def __init__(self, config, roi_poly=None, roi_lines=None):
        super().__init__(config, roi_poly, roi_lines)
        self.sessions = []
        self.min_streak_sec = float(config.get("min_streak_sec", 2.0))
        self.trigger_total_sec = float(config.get("trigger_total_sec", 4.0))
        self.max_gap_sec = float(config.get("max_gap_sec", 1.5))
        self.window_sec = float(config.get("window_sec", 30.0))
        self.ignore_top_ratio = float(config.get("ignore_top_ratio", 0.2))
        self.in_vehicle_foot_ratio = float(config.get("in_vehicle_foot_ratio", 0.55))
        # 사람 상자 높이/폭이 이보다 작으면 판정 안 함: 창문 너머 상반신(1.0~1.3)·다리만 잡힌 상자(중앙 1.1)를 뺌.
        # 허리 숙인 작업자도 빠짐(12/01 2호기 조끼 입은 사람 68명 중 9명이 1.4 미만). 0이면 끔
        self.min_box_hw_ratio = float(config.get("min_box_hw_ratio", 0.0))
        # 상자가 화면 아래 끝(높이의 BOTTOM_EDGE_FRAC 이상)에 닿으면 다리가 잘려 비율이 작으므로 이 값을 씀(12/21, 조끼만 1.4)
        self.min_box_hw_ratio_bottom = min(self.min_box_hw_ratio, float(config.get("min_box_hw_ratio_bottom", self.min_box_hw_ratio)))
        # 사람 상자 높이가 판정 화면 높이의 이 비율보다 작으면 판정 안 함(12/15 사용자 결정, 640x360에서 55px). 0이면 끔
        self.min_person_h_ratio = float(config.get("min_person_h_ratio", 0.152))
        # side 7클래스 대피소·샤시 가림(12/14, ppe_side_skip): 그 프레임만 판정 안 함(걸어 나오면 다시 봄), side 관측이 없으면 거르지 않음
        self.shelter_min_ioa = float(config.get("shelter_min_ioa", 0.8))
        self.chassis_min_ioa = float(config.get("chassis_min_ioa", self.CHASSIS_MIN_IOA))
        # 12/15 붙잡기(_side_hold, 0이면 지금 관측만): 최근 이 초 안에 본 대피소·샤시 상자도 씀
        self.shelter_hold_sec = float(config.get("shelter_hold_sec", 60.0))
        self.chassis_hold_sec = float(config.get("chassis_hold_sec", 10.0))
        self._side_fid, self._held_sh, self._held_ch = None, [], []   # 마지막으로 담은 관측 fid, [(시각, 상자들)]
        if self.shelter_min_ioa > 0 or self.chassis_min_ioa > 0:
            logger.info(f"[{self.STATS_TAG}] side 대피소·샤시 거르기: 대피소 겹침 {self.shelter_min_ioa:g} 이상"
                        f"({self.shelter_hold_sec:g}초 붙잡기, 갠트리 이동 때 비움), 샤시 겹침 "
                        f"{f'{self.chassis_min_ioa:g} 이상({self.chassis_hold_sec:g}초 붙잡기)' if self.chassis_min_ioa > 0 else '끔'}")
        self.red_helmet_tids = set()
        self.in_vehicle_tids = set()   # 차량 안에서 본 사람 추적 번호(차량 검출이 깜빡여도 계속 뺌)
        self._stats = None
        self.hcolor_min_h = float(config.get("helmet_color_min_height_ratio", 0.0))
        self.hcolor_min_ratio = float(config.get("helmet_color_min_ratio", 0.25))
        self.hcolor_hsv = [[float(v) for v in r] for r in config.get("helmet_color_hsv", [])]
        self.color_on_source = bool(config.get("color_on_source", False))
        self._frame = self._src = None
        self._color_worn = self._color_none = 0

    def _color_view(self, box):
        """색을 볼 그림과 그 그림 좌표의 상자: color_on_source이고 원본이 있으면 원본(상자를 폭 비율로 키움), 아니면 추론 프레임."""
        if self._src is None:
            return self._frame, box
        k = self._src.shape[1] / self._frame.shape[1]
        return self._src, [v * k for v in box[:4]]

    @staticmethod
    def helmet_color_ratio(img, box, hsv_ranges):
        """상자 안에서 안전모 색([H 최소, H 최대, S 최소, S 최대, V 최소]) 화소 비율(0~1). 자를 자리가 없으면 None."""
        h_img, w_img = img.shape[:2]
        x1, y1, x2, y2 = max(0, int(box[0])), max(0, int(box[1])), min(w_img, int(box[2] + 0.5)), min(h_img, int(box[3] + 0.5))
        if x2 <= x1 or y2 <= y1:
            return None
        hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
        hit = np.zeros(hsv.shape[:2], bool)
        for h_lo, h_hi, s_lo, s_hi, v_min in hsv_ranges:
            hit |= ((hsv[..., 0] >= h_lo) & (hsv[..., 0] <= h_hi) & (hsv[..., 1] >= s_lo) & (hsv[..., 1] <= s_hi)
                    & (hsv[..., 2] >= v_min))
        return float(hit.mean())

    def _log_stats(self, now, cam, counts):
        """10초 동안 본 사람·머리 수(프레임마다 더함)를 하나라도 봤으면 한 줄 남깁니다. 현장에서 모델·판정이 도는지 보는 용도(11/28)."""
        s = self._stats
        if s is None or now - s["t0"] >= 10.0:
            if s is not None and any(s[k] for k in counts):
                logger.info(f"[{self.STATS_TAG}] stats cam={cam} frames={s['frames']} " + " ".join(f"{k}={s[k]}" for k in counts))
            s = self._stats = dict({k: 0 for k in counts}, t0=now, frames=0)
        s["frames"] += 1
        for k, v in counts.items():
            s[k] += v

    def _foot_on_road(self, x, y):
        """발(사람 상자 아래 가운데)이 카메라 ROI(도로) 위쪽 선보다 아래인지. 배 위 사람을 빼려는 것이라 위쪽 선만 봅니다(12/17 사용자 결정).
        ROI 아래·옆 변은 화면 끝까지로 칩니다: 아래 변이 화면 끝보다 몇 px 위라 카메라 가까이 있는 사람의 발이 그 틈에 떨어졌습니다
        (알람 1,005건에서 작업자 129건이 빠짐, 위쪽 선만 보면 3건). ROI가 없으면 화면 전체."""
        if self.roi_poly.size == 0:
            return True
        pts = self.roi_poly.astype(float)
        upper = pts[pts[:, 1] <= (pts[:, 1].min() + pts[:, 1].max()) / 2]
        x = min(max(x, upper[:, 0].min()), upper[:, 0].max())   # 기운 옆 변을 위쪽 선으로 보지 않게
        tops = [y1 if x1 == x2 else y1 + (y2 - y1) * (x - x1) / (x2 - x1)
                for (x1, y1), (x2, y2) in zip(pts, np.roll(pts, -1, axis=0)) if min(x1, x2) <= x <= max(x1, x2)]
        return y >= min(tops)

    @staticmethod
    def _head_crop(frame, box):
        """머리 박스 위쪽 절반(안전모 색 확인용)."""
        if frame is None:
            return None
        h_img, w_img = frame.shape[:2]
        x1, y1, x2, y2 = (int(v) for v in box[:4])
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w_img, x2), min(h_img, y2)
        if y2 <= y1 or x2 <= x1:
            return None
        roi = frame[y1:y1 + int((y2 - y1) * 0.5), x1:x2]
        return roi.copy() if roi.size else None

    @staticmethod
    def _is_color_helmet(crops):
        """머리 크롭 평균 색의 중앙값이 안전모 색이면 True: 주황·노랑(H 10~40(OpenCV)·S 60 이상·R 100 이상, hai 기준 그대로)
        또는 파랑(H 95~130·S 80 이상·B 100 이상, 12/07 사용자 "파란 안전모도"). 파랑은 밝기(B)·채도를 같이 봐 남색 모자·후드·
        검은 머리는 넘기지 않습니다."""
        h_means, s_means, r_means, b_means = [], [], [], []
        for roi in crops:
            if roi is None or roi.size == 0:
                continue
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            r_means.append(float(np.mean(roi[:, :, 2])))
            b_means.append(float(np.mean(roi[:, :, 0])))
            h_means.append(float(np.mean(hsv[:, :, 0])))
            s_means.append(float(np.mean(hsv[:, :, 1])))
        if not h_means:
            return False
        h, s = np.median(h_means), np.median(s_means)
        return bool((10 <= h <= 40 and s >= 60 and np.median(r_means) >= 100)
                    or (95 <= h <= 130 and s >= 80 and np.median(b_means) >= 100))

    STATS_TAG, REASON = "HELMET", "no_helmet_duration_exceeded"

    def _frame_inputs(self, kwargs):
        """이번 프레임 안전모 모델 머리(추적)."""
        self._all_heads = kwargs.get('helmet_tracks', [])
        self._heads = [t for t in self._all_heads if int(t[6]) == self.NO_HELMET_ID]
        self._helmets = [t for t in self._all_heads if int(t[6]) != self.NO_HELMET_ID]
        self._color_worn = self._color_none = 0

    @staticmethod
    def _head_on_person(heads, box):
        """사람 위 40% 안·좌우 15% 여유 안의 머리 중 머리 면적 대비 겹침이 가장 큰 것과 그 겹침."""
        px1, py1, px2, py2 = box
        ph, pw = max(1.0, py2 - py1), max(1.0, px2 - px1)
        best, best_ioa = None, 0.0
        for head in heads:
            hx1, hy1, hx2, hy2 = (float(v) for v in head[:4])
            hcx, hcy = (hx1 + hx2) / 2, (hy1 + hy2) / 2
            if hcy > py1 + ph * 0.4 or not px1 - pw * 0.15 <= hcx <= px2 + pw * 0.15:
                continue
            inter = max(0.0, min(hx2, px2) - max(hx1, px1)) * max(0.0, min(hy2, py2) - max(hy1, py1))
            ioa = inter / max(1.0, (hx2 - hx1) * (hy2 - hy1))
            if ioa > best_ioa:
                best, best_ioa = head, ioa
        return best, best_ioa

    def _match_color(self, p_tid, box):
        """모델이 이 사람 머리를 못 찾았을 때(맨머리 없음): 안전모 상자도 없고 맨 위 안전모 색도 모자라면 미착용. 판정 못 하면 None."""
        px1, py1, px2, py2 = box
        ph, pw = py2 - py1, px2 - px1
        if self.hcolor_min_h <= 0 or self._frame is None or ph < self.hcolor_min_h * self._frame.shape[0]:
            return None
        if self.color_on_source and self._src is None:
            return None   # 원본이 아직 없으면 판정하지 않음(작은 추론 프레임에서 머리 색은 못 믿음)
        if self._head_on_person(self._helmets, box)[1] >= 0.5:
            return None   # 안전모 모델이 안전모를 찾음: 씀
        if px1 <= EDGE_PX or px2 >= self._frame.shape[1] - EDGE_PX:
            return None   # 화면 좌우 끝에 잘린 사람: 상자 맨 위 가운데가 머리가 아닐 수 있음(12/01 PTZ 색 알람 25건 중 13건)
        head = [px1 + 0.3 * pw, py1, px2 - 0.3 * pw, py1 + 0.12 * ph]
        ratio = self.helmet_color_ratio(*self._color_view(head), self.hcolor_hsv)
        if ratio is None:
            return None
        if ratio >= self.hcolor_min_ratio:
            self._color_worn += 1
            return None   # 맨 위가 안전모 색: 씀
        self._color_none += 1
        return {
            'tid': p_tid, 'bbox': head, 'person_bbox': [px1, py1, px2, py2],
            'objects': [{'label': 'no_helmet', 'box': [int(v) for v in head], 'score': 1.0,
                         'tid': p_tid, 'class_id': self.NO_HELMET_ID}],
            'context': {'person_tid': p_tid, 'source': 'color', 'helmet_color_ratio': round(ratio, 3),
                        'helmet_color_min_ratio': self.hcolor_min_ratio, 'helmets_in_frame': len(self._helmets),
                        'roi_checked': bool(self.roi_poly.size)},
        }

    def _match(self, p_tid, box):
        """이 사람에 겹침 0.5 이상인 미착용 머리가 있으면 그것, 없으면 색 판정(_match_color, 12/03부터 기본 켬). 없으면 None."""
        px1, py1, px2, py2 = box
        best, best_ioa = self._head_on_person(self._heads, box)
        if best is None or best_ioa < 0.5:
            return self._match_color(p_tid, box)
        return {
            'tid': p_tid, 'bbox': [float(v) for v in best[:4]], 'person_bbox': [px1, py1, px2, py2],
            'objects': [{'label': 'no_helmet', 'box': [int(v) for v in best[:4]], 'score': float(best[5]),
                         'tid': int(best[4]), 'class_id': self.NO_HELMET_ID}],
            'context': {'person_tid': p_tid, 'no_helmet_tid': int(best[4]), 'no_helmet_score': float(best[5]),
                        'ioa_with_person': round(best_ioa, 3), 'min_ioa': 0.5,
                        'roi_checked': bool(self.roi_poly.size)},
        }

    def _counts(self, persons, found):
        return {"persons": len(persons), "helmet": len(self._all_heads) - len(self._heads),
                "no_helmet": len(self._heads), "matched": len(found),
                "color_worn": self._color_worn, "color_none": self._color_none}

    def _veto(self, session):
        """주황·노랑·파랑 안전모 색이면 내지 않고 그 사람을 더 보지 않음(hai, 파랑은 12/07)."""
        return self._is_color_helmet(session['crops'])

    def process(self, tracks, track_map, frame, fid, **kwargs):
        """tracks·track_map(메인 모델)은 쓰지 않습니다. topdown_tracks·helmet_tracks는 [x1, y1, x2, y2, 추적 번호, 점수, 클래스]."""
        now = time.time()
        persons = kwargs.get('topdown_tracks')
        persons = [p for p in (persons if persons is not None else []) if int(p[6]) == self.PERSON_ID]
        self._frame = frame   # 색 판정용(_match)
        self._src = kwargs.get('source_frame') if self.color_on_source and frame is not None else None
        self._frame_inputs(kwargs)
        ignore_y = frame.shape[0] * self.ignore_top_ratio if frame is not None else 0
        min_h = frame.shape[0] * self.min_person_h_ratio if frame is not None else 0
        h_img, w_img = frame.shape[:2] if frame is not None else (None, None)
        vehicles = kwargs.get('vehicle_boxes')
        vehicles = [[float(v) for v in b[:4]] for b in (vehicles if vehicles is not None else [])]
        shelters, chassis = kwargs.get('shelter_boxes') or [], kwargs.get('chassis_boxes') or []
        side_skips = {"shelter_skip": 0, "chassis_skip": 0, "small_skip": 0, "roi_skip": 0}

        found = []
        for p in persons:
            p_tid = int(p[4])
            px1, py1, px2, py2 = (float(v) for v in p[:4])
            # 운전석 안: 가운데가 차량 폭 안, 머리가 차량 위 끝 아래, 발이 차량 위에서 in_vehicle_foot_ratio 안
            # (땅에 선 사람은 발이 차량 아래쪽·밖. 11/29 220 YT 운전자 발은 차량 위에서 39%). shortcut: 측면 카메라 한 장면으로 정한 비율, 샤시 위 작업자가 빠지면 낮춤
            if any(vx1 <= (px1 + px2) / 2 <= vx2 and py1 >= vy1 and py2 <= vy1 + self.in_vehicle_foot_ratio * (vy2 - vy1)
                   for vx1, vy1, vx2, vy2 in vehicles):
                self.in_vehicle_tids.add(p_tid)
            # 화면 좌우 끝(EDGE_PX 안)에 잘린 사람은 안전모·조끼 모두 판정하지 않음(12/07). 색 판정만 빼던 것을 모델 판정까지:
            # 1호기 213 왼쪽 끝 x 0~1·폭 14~47px 사람이 잘려서 높이/폭이 2.3~12.5로 오히려 커져 비율 필터를 지나 한 사람이 12건을 냄
            if (p_tid in self.red_helmet_tids or p_tid in self.in_vehicle_tids or py1 <= ignore_y
                    or (w_img is not None and (px1 <= EDGE_PX or px2 >= w_img - EDGE_PX))
                    or py2 - py1 < (self.min_box_hw_ratio_bottom if h_img is not None and py2 >= h_img * BOTTOM_EDGE_FRAC
                                    else self.min_box_hw_ratio) * (px2 - px1)):
                continue
            if py2 - py1 < min_h:   # 작은(먼) 사람은 판정 안 함(12/15 사용자 결정, min_person_h_ratio)
                side_skips["small_skip"] += 1
                continue
            if not self._foot_on_road((px1 + px2) / 2, py2):
                side_skips["roi_skip"] += 1
                continue
            skip = ppe_side_skip((px1, py1, px2, py2), shelters, chassis, self.shelter_min_ioa, self.chassis_min_ioa)
            if skip is not None:
                side_skips[skip] += 1
                continue
            hit = self._match(p_tid, (px1, py1, px2, py2))
            if hit is not None:
                found.append(hit)
        self._log_stats(now, kwargs.get('camera_key', '-'), {**self._counts(persons, found), **side_skips})

        for nh in found:
            session = next((s for s in self.sessions if s['last_tid'] == nh['tid']
                            or calculate_iou(nh['person_bbox'], s['last_person_bbox']) > 0.3), None)
            crop = self._head_crop(frame, nh['bbox'])
            if session is None:
                session = {'start_time': now, 'last_seen_time': now, 'streaks': [[now, now]], 'triggered': False,
                           'crops': deque(maxlen=5)}
                self.sessions.append(session)
            elif now - session['last_seen_time'] <= self.max_gap_sec:
                session['streaks'][-1][1] = now
            else:
                session['streaks'].append([now, now])
            session.update(last_seen_time=now, last_tid=nh['tid'], last_person_bbox=nh['person_bbox'],
                           bbox=nh['bbox'], fid=fid, objects=nh['objects'], context=nh['context'])
            if crop is not None:
                session['crops'].append(crop)

        triggered, active = [], []
        for session in self.sessions:
            if (session['last_tid'] in self.red_helmet_tids or session['last_tid'] in self.in_vehicle_tids
                    or now - session['start_time'] > self.window_sec):
                streaks = [round(b - a, 2) for a, b in session['streaks'] if b - a >= self.min_streak_sec]
                if (streaks and not session['triggered'] and session['last_tid'] not in self.red_helmet_tids
                        and session['last_tid'] not in self.in_vehicle_tids):   # 세던 시간이 모자란 채 끝남
                    request_raw_clip("near", self.event_name, [kwargs.get('camera_key')], session['last_seen_time'],
                                     {"reason": "total_valid_sec_short", "tid": session['last_tid'], "valid_streaks": streaks,
                                      "trigger_total_sec": self.trigger_total_sec})
                continue
            valid = [end - start for start, end in session['streaks'] if end - start >= self.min_streak_sec]
            if not session['triggered'] and sum(valid) >= self.trigger_total_sec:
                session['triggered'] = True
                if self._veto(session):
                    self.red_helmet_tids.add(session['last_tid'])
                else:
                    triggered.append({
                        # 번호는 YT·해측과 같은 규칙(TOPDOWN_TID_BASE + 사람 추적 번호)이라 화면에서 그 사람이 빨갛게 됩니다.
                        'tid': TOPDOWN_TID_BASE + session['last_tid'], 'bbox': session['bbox'],
                        'frame': frame.copy() if frame is not None else None, 'fid': session['fid'],
                        'privacy_tracks': kwargs.get('privacy_tracks'), 'privacy_fid': fid,
                        'objects': session['objects'],
                        'decision_trace': {
                            'detector': type(self).__name__, 'reason': self.REASON,
                            'session_age_sec': round(now - session['start_time'], 3),
                            'total_valid_sec': round(sum(valid), 3), 'trigger_total_sec': self.trigger_total_sec,
                            'min_streak_sec': self.min_streak_sec, 'max_gap_sec': self.max_gap_sec,
                            'valid_streaks': [round(v, 3) for v in valid], 'red_helmet_veto': False,
                            'roi_buffer_size': len(session['crops']), **session['context']},
                    })
            active.append(session)
        self.sessions = active
        return triggered


class NoVestDetector(NoHelmetDetector):
    """안전조끼 미착용(no_vest, 11/29). 사람은 한진 모델 사람(안전모와 같음), 조끼는 조끼 모델의 vest 상자(vest_boxes,
    사람 몸 가운데 원본 크롭에서 vest_infer_interval_sec마다). 조끼 모델 크롭이 사람을 다 덮은 경우에만 보고(vest_windows,
    크롭은 한 번에 max_crops명이라 안 덮인 사람을 "조끼 없음"으로 보면 오알람), 사람 몸(위 10~80%, 좌우 안)에 조끼 상자가
    조끼 면적의 vest_min_ioa 넘게 들어가면 입은 것입니다. 못 찾은 상태가 안전모와 같은 시간 규칙(min_streak_sec·
    trigger_total_sec·window_sec)을 채우면 한 번 냅니다. 색 거부(주황 안전모)는 없습니다. 관제 번호가 없어 단말에만 저장합니다.
    몸이 보이는 사람(상자 높이가 화면 높이의 vest_color_min_height_ratio 이상)은 몸통 형광색 비율로도 보고(vest_color_ratio,
    11/30), 크롭이 덮지 않았어도 판정합니다. 형광색이 vest_color_min_ratio 이상이거나 조끼 상자가 맞으면 입은 것입니다."""
    gui_name = "NO-VEST"
    event_name = NO_VEST_EVENT
    STATS_TAG, REASON = "VEST", "no_vest_duration_exceeded"
    VEST_ID = VEST_CLASS_NAMES.index("vest")
    CHASSIS_MIN_IOA = 0.5   # 사람 상자의 0.5 이상이 샤시와 겹치면 몸통이 가려 조끼를 못 믿음(12/14 사용자 결정, 샤시 앞 사람도 빠짐)

    def frame_inputs(self, cam, ctx):
        # 조끼 모델 검출(추적 안 함)과 그 크롭 자리. 안전모 머리 추적은 하지 않습니다(안전모 판정기 몫).
        return {**self._ppe_inputs(cam, ctx),
                'vest_boxes': cam.last_vest_res if cam.last_vest_res is not None else np.empty((0, 6)),
                'vest_windows': cam.last_vest_windows,
                'vest_fresh': cam.last_vest_fresh,   # 이번 프레임에 조끼 모델을 돌렸는지(안 돌린 프레임은 미착용을 세지 않음)
                # 안전모 모델 검출(머리가 보인 사람만 조끼 판정). 이 카메라에 안전모 이벤트가 없으면 None
                'head_boxes': cam.last_helmet_res if NO_HELMET_EVENT in cam.events else None}

    def __init__(self, config, roi_poly=None, roi_lines=None):
        super().__init__(config, roi_poly, roi_lines)
        self.vest_min_ioa = float(config.get("vest_min_ioa", 0.5))
        self.occluded_head_ratio = float(config.get("occluded_head_ratio", 0.35))   # 머리·어깨만 보인 사람 빼기(12/15, 0이면 끔)
        self.color_min_h = float(config.get("vest_color_min_height_ratio", 0.0))
        self.color_min_ratio = float(config.get("vest_color_min_ratio", 0.15))
        self.color_hsv = [[float(v) for v in r] for r in config.get("vest_color_hsv", [])]
        # 밤 색 범위(12/07): 밤에는 투광등 아래 형광색이 덜 진해 낮 범위로는 입은 사람 상당수를 못 봅니다. night_hours [시작, 끝](시,
        # 소수 = 분, 끝이 시작보다 작으면 자정을 넘김) 동안 vest_color_hsv_night를 씁니다(비우면 밤에도 낮 범위). 화면 밝기·채도로는
        # 낮밤이 갈리지 않아(투광등·카메라 자동 노출, 12/07 알람 사진 90장) 시각으로 바꿉니다.
        self.color_hsv_night = [[float(v) for v in r] for r in (config.get("vest_color_hsv_night") or [])]
        self.night_hours = [float(v) for v in (config.get("night_hours") or [17.5, 7.5])]
        # 착용 기억(12/01): 같은 추적 번호가 worn_confirm_sec 넘게 이어서 입은 것으로 보이면 그 뒤 worn_memory_sec 동안
        # 입은 것으로 둡니다(옆모습·숙인 자세로 조끼가 잠깐 안 보여도 알람 안 냄. 2호기 12-01 밤 오알람 42명 재생: 제안 색 범위만 7명,
        # 기억 1초를 더하면 2명 남음). 다른 사람과 상자가 겹치면 두 번호의 기억을 지웁니다(SimpleTracker가 겹칠 때 번호를
        # 바꿔 붙일 수 있어 조끼 안 입은 사람이 기억을 넘겨받지 않게. 둘 다 기억 중이면 그대로 둠). worn_memory_sec 0이면 끔.
        self.worn_confirm_sec = float(config.get("worn_confirm_sec", 1.0))
        self.worn_memory_sec = float(config.get("worn_memory_sec", 0.0))
        self._worn_since, self._worn_until = {}, {}
        # 카메라끼리 조끼 입음 나누기(12/08, 사용자 "마주 보는 카메라를 이용하는 방향으로 구현"): cross_cam_maps {이웃 카메라 키: 3x3
        # 변환(이웃 발 -> 이 화면)}가 있으면, 이웃이 cross_cam_max_age_sec 안에 조끼를 본 사람의 발을 이 화면으로 옮겨 미착용으로 셀
        # 사람 발과 cross_cam_radius_px 안이면 그 프레임은 세지 않습니다. 변환은 녹화에서 두 카메라에 사람이 한 명씩 보인 순간으로
        # 구함(docs cross_cam_map.py, 마주 보거나 비스듬한 짝만. 나란히 붙은 240·241, 위에서 보는 246은 안 맞음). 비어 있으면 끔.
        self.cross_maps = {str(k): np.asarray(v, float).reshape(3, 3) for k, v in (config.get("cross_cam_maps") or {}).items()}
        self.cross_radius = float(config.get("cross_cam_radius_px", 10.0))
        self.cross_max_age = float(config.get("cross_cam_max_age_sec", 1.0))
        self.cross_min_conf = float(config.get("cross_cam_min_vest_conf", 0.5))
        self._camera_key, self._cross_skips = None, 0
        if self.cross_maps:
            logger.info(f"[VEST] 카메라끼리 조끼 나누기: 이웃 {len(self.cross_maps)}대({', '.join(self.cross_maps)}), "
                        f"반경 {self.cross_radius:g}px·{self.cross_max_age:g}초·조끼 점수 {self.cross_min_conf:g} 이상")

    def color_ranges(self, now=None):
        """지금 쓸 몸통 색 범위: night_hours 안이고 밤 범위가 있으면 밤 범위, 아니면 낮 범위(vest_color_hsv)."""
        if not self.color_hsv_night:
            return self.color_hsv
        t = now or datetime.datetime.now()
        h = t.hour + t.minute / 60.0
        start, end = self.night_hours
        night = (start <= h or h < end) if start > end else (start <= h < end)
        return self.color_hsv_night if night else self.color_hsv

    @staticmethod
    def vest_color_ratio(frame, box, hsv_ranges):
        """사람 상자 몸통(위 20~60%, 가운데 60%)에서 형광 조끼 색 화소 비율(0~1). 자를 자리가 없으면 None."""
        h_img, w_img = frame.shape[:2]
        x1, y1, x2, y2 = (float(v) for v in box[:4])
        w, h = x2 - x1, y2 - y1
        cx1, cx2 = int(max(0, x1 + 0.2 * w)), int(min(w_img, x2 - 0.2 * w))
        cy1, cy2 = int(max(0, y1 + 0.2 * h)), int(min(h_img, y1 + 0.6 * h))
        if cx2 <= cx1 or cy2 <= cy1:
            return None
        hsv = cv2.cvtColor(frame[cy1:cy2, cx1:cx2], cv2.COLOR_BGR2HSV)
        hit = np.zeros(hsv.shape[:2], bool)
        for h_lo, h_hi, s_min, v_min in hsv_ranges:
            hit |= (hsv[..., 0] >= h_lo) & (hsv[..., 0] <= h_hi) & (hsv[..., 1] >= s_min) & (hsv[..., 2] >= v_min)
        return float(hit.mean())

    def _frame_inputs(self, kwargs):
        boxes = kwargs.get('vest_boxes')
        self._vests = [[float(v) for v in b[:5]] for b in (boxes if boxes is not None else []) if int(b[5]) == self.VEST_ID]
        self._windows = [[float(v) for v in w] for w in (kwargs.get('vest_windows') or [])]
        self._vest_fresh = bool(kwargs.get('vest_fresh', True))
        self._camera_key, self._cross_skips, self._occluded_skips = kwargs.get('camera_key'), 0, 0
        # 안전모 모델이 이번 프레임에 찾은 머리(안전모·맨머리 모두). 이 카메라에 안전모 이벤트가 없으면 None(머리 확인 안 함).
        heads = kwargs.get('head_boxes')
        self._head_boxes = None if heads is None else [[float(v) for v in b[:4]] for b in heads]
        if self.worn_memory_sec > 0:
            tracks = kwargs.get('topdown_tracks')
            ps = [p for p in (tracks if tracks is not None else []) if int(p[6]) == self.PERSON_ID]
            now = time.time()
            for i, a in enumerate(ps):
                for b in ps[i + 1:]:
                    if calculate_iou(a[:4], b[:4]) > 0.1:
                        if all(self._worn_until.get(int(p[4]), 0.0) > now for p in (a, b)):
                            continue   # 둘 다 입은 것을 기억 중이면 번호가 바뀌어도 결과가 같아 지우지 않음(12/02, 나란히 걷는 두 사람)
                        for tid in (int(a[4]), int(b[4])):
                            self._worn_since.pop(tid, None)
                            self._worn_until.pop(tid, None)
            alive = {int(p[4]) for p in ps}
            self._worn_since = {t: s for t, s in self._worn_since.items() if t in alive}
            self._worn_until = {t: u for t, u in self._worn_until.items() if u > now}

    def _seen_worn(self, p_tid):
        """입은 것으로 본 프레임: 이어서 worn_confirm_sec 넘게 보이면 착용 기억을 worn_memory_sec 동안 둡니다. 늘 None."""
        if self.worn_memory_sec > 0:
            now = time.time()
            if now - self._worn_since.setdefault(p_tid, now) >= self.worn_confirm_sec:
                self._worn_until[p_tid] = now + self.worn_memory_sec
        return None

    def _remembered_worn(self, p_tid):
        """조끼를 못 본 프레임: 이어진 착용 구간은 끊고, 착용 기억이 남아 있으면 True."""
        self._worn_since.pop(p_tid, None)
        return self._worn_until.get(p_tid, 0.0) > time.time()

    def _vest_conf_on(self, box):
        """사람 몸(위 10~80%, 좌우 안)에 조끼 면적의 vest_min_ioa 넘게 들어간 조끼 상자 중 가장 높은 점수(없으면 0)."""
        px1, py1, px2, py2 = box
        ph = max(1.0, py2 - py1)
        best = 0.0
        for vx1, vy1, vx2, vy2, vconf in self._vests:
            vcx, vcy = (vx1 + vx2) / 2, (vy1 + vy2) / 2
            if not (px1 <= vcx <= px2 and py1 + 0.1 * ph <= vcy <= py1 + 0.8 * ph):
                continue
            inter = max(0.0, min(vx2, px2) - max(vx1, px1)) * max(0.0, min(vy2, py2) - max(vy1, py1))
            if inter / max(1.0, (vx2 - vx1) * (vy2 - vy1)) >= self.vest_min_ioa:
                best = max(best, vconf)
        return best

    def _match(self, p_tid, box):
        px1, py1, px2, py2 = box
        ph = max(1.0, py2 - py1)
        color = None
        if self._frame is not None and (px1 <= EDGE_PX or px2 >= self._frame.shape[1] - EDGE_PX):
            return None   # 화면 좌우 끝에 잘린 사람: 몸통 자리도 조끼 상자도 믿을 수 없어 판정 안 함(12/01)
        vconf = self._vest_conf_on(box) if self._vest_fresh else 0.0
        if self._camera_key is not None and vconf >= self.cross_min_conf:
            ppe_vest_seen_add(self._camera_key, time.time(), ((px1 + px2) / 2, py2))   # 이웃 카메라가 쓸 조끼 본 자리(색은 안 씀)
        if self.color_min_h > 0 and self._frame is not None and ph >= self.color_min_h * self._frame.shape[0]:
            color = self.vest_color_ratio(*self._color_view(box), self.color_ranges())
        if color is not None and color >= self.color_min_ratio:
            return self._seen_worn(p_tid)   # 몸통이 형광 조끼 색: 입음
        if not self._vest_fresh:
            # 조끼 모델을 안 돌린 프레임: 조끼 상자가 최대 vest_infer_interval_sec 전 것이라 걷는 사람은 상자 밖에 남음. 판정 안 함
            # (12/04 2호기 09:40 카메라 3, 09:41 카메라 5: 조끼를 찾고도 초당 61~65픽셀로 걷는 사람과 못 맞춰 미착용으로 나감)
            return None
        # 조끼 모델 크롭이 이 사람 몸통(위 10~80%)을 덮지 않았으면 판정 안 함. 색이 모자란 것만으로는 미착용으로 보지 않습니다
        # (12/04: 밤에는 조끼 채도가 낮아 색 기준에 못 미침. 2호기 12/03~04 조끼 알람 160건의 몸통 색 비율 중앙 0.01).
        if not any(wx1 <= px1 and wy1 <= py1 + 0.1 * ph and px2 <= wx2 and py1 + 0.8 * ph <= wy2
                   for wx1, wy1, wx2, wy2 in self._windows):
            return None
        if vconf > 0:
            return self._seen_worn(p_tid)   # 조끼 입음
        head, head_ioa = self._head_on_person(self._head_boxes, box) if self._head_boxes is not None else (None, 1.0)
        if head_ioa < 0.5:
            # 안전모 모델이 이 사람 머리를 못 봄: 하반신만 잡힌 상자·머리가 가려진 사람은 판정 안 함
            # (12/04: 샤시 아래 다리만 잡힌 상자가 조끼 미착용으로 나감. 높이/폭이 1.0~2.7이라 min_box_hw_ratio로는 못 거름)
            return None
        # 머리 높이가 사람 상자 높이의 occluded_head_ratio 이상이면 머리·어깨만 보이고 몸이 가려진 사람: 그 프레임 판정 안 함
        # (12/15 3-233 서 있는 트레일러 뒤 사람 오탐, 사용자 결정). 상자가 화면 아래 끝에 닿으면 다리가 잘려 비율이 커지므로 그대로 판정
        if (head is not None and self.occluded_head_ratio > 0 and head[3] - head[1] >= self.occluded_head_ratio * ph
                and (self._frame is None or py2 < self._frame.shape[0] - EDGE_PX)):
            self._occluded_skips += 1
            return None
        if self._remembered_worn(p_tid):
            return None   # 조끼는 못 봤지만 이 번호는 조금 전 입은 것을 봄
        if self.cross_maps and ppe_vest_seen_near(self.cross_maps, time.time(), ((px1 + px2) / 2, py2),
                                                  self.cross_radius, self.cross_max_age):
            self._cross_skips += 1
            return None   # 마주 보는 카메라가 같은 자리 사람의 조끼를 방금 봄
        return {
            'tid': p_tid, 'bbox': [px1, py1, px2, py2], 'person_bbox': [px1, py1, px2, py2],
            'objects': [{'label': 'no_vest', 'box': [int(px1), int(py1), int(px2), int(py2)], 'score': 1.0,
                         'tid': p_tid, 'class_id': self.PERSON_ID}],
            'context': {'person_tid': p_tid, 'vests_in_frame': len(self._vests), 'vest_min_ioa': self.vest_min_ioa,
                        'vest_color_ratio': None if color is None else round(color, 3),
                        'vest_color_min_ratio': self.color_min_ratio, 'roi_checked': bool(self.roi_poly.size)},
        }

    def _counts(self, persons, found):
        return {"persons": len(persons), "vests": len(self._vests), "crops": len(self._windows), "no_vest": len(found),
                "cross": self._cross_skips, "occluded_skip": self._occluded_skips}

    def _veto(self, session):
        return False


# ============================================================================
# § [16/20] registry — 이벤트 목록  (나중 파일: port_cctv/events/registry.py)
# § 담은 것: EVENT_REGISTRY(이벤트 이름 → 판정기 클래스), 이벤트별 모델 고르기, 옛 이벤트 빼기
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader, events_base, cone_ng, early_depart, yt, seaside, ppe)만
# § 나눌 때: 새 이벤트는 판정기 클래스를 만들고 여기 한 줄 더함
# ============================================================================
def event_model_keys(events):
    """설정된 이벤트가 쓰는 메인·topdown 모델 키입니다(NPU에 올릴 모델).
    YT: topdown(같은 엔진을 같이 씀).
    콘 NG의 side·cone 모델은 ConeObserver가 올립니다(NG 사진 블러용 사람도 side). 매 프레임 돌리는 것은
    main의 run_camera_inference입니다."""
    keys = []
    if any(name in events for name in PERSON_TOPDOWN_EVENTS if name not in HANJIN_PERSON_EVENTS):
        keys.append(TOPDOWN_MODEL)
    if SEASIDE_PERSON_EVENT in events and seaside_person_model() not in keys:
        keys.append(seaside_person_model())
    if (NO_HELMET_EVENT in events or NO_VEST_EVENT in events) and SYS_CFG["models"].get(PPE_CROP_MODEL):
        # 사람 크롭 PPE 모델 하나가 안전모·조끼를 같이 봅니다(ppe_crop_detections).
        keys += [key for key in (HANJIN_MODEL, PPE_CROP_MODEL) if key not in keys]
        return keys
    if NO_HELMET_EVENT in events:
        # 시작할 때 모든 카메라 이벤트를 합쳐 부르므로(load_event_models), 다른 카메라에 YT가 있어도 한진 모델을 올립니다.
        keys += [key for key in (HANJIN_MODEL, HELMET_MODEL) if key not in keys]
    if NO_VEST_EVENT in events:
        keys += [key for key in (HANJIN_MODEL, VEST_MODEL) if key not in keys]
    return keys


EVENT_REGISTRY = {
    CONE_NG_EVENT: ConeNgDetector,
    YT_HEAD_CRUSH_EVENT: YTHeadCrushDetector,
    YT_ZONE_PERSON_EVENT: YTZonePersonDetector,
    SEASIDE_PERSON_EVENT: SeaSidePersonDetector,
    NO_HELMET_EVENT: NoHelmetDetector,
    NO_VEST_EVENT: NoVestDetector,
    EARLY_DEPART_EVENT: EarlyDepartDetector,
}


def drop_unknown_events(conf, label):
    """cameras.json 카메라 설정의 events에서 이 앱에 없는 이벤트를 빼고 경고합니다(conf를 그 자리에서 고침).
    단말의 옛 설정에 남은 speeding·backreach(12/03 HJIT 저장소로 옮김)가 남아 있으면 지금까지는 조용히 건너뛰어,
    과속만 적힌 카메라가 판정 없이 영상만 받았습니다. 뺀 이름 목록을 돌려줍니다."""
    if not isinstance(conf, dict):
        return []
    events = conf.get("events") or []
    unknown = [name for name in events if name not in EVENT_REGISTRY]
    if unknown:
        conf["events"] = [name for name in events if name in EVENT_REGISTRY]
        logger.warning(f"[CONFIG] {label}: 이 앱에 없는 이벤트 {unknown}를 뺍니다(과속·Backreach는 HJIT 저장소). "
                       f"남은 이벤트: {', '.join(conf['events']) or '없음(이 카메라는 돌리지 않음)'}")
    return unknown


def receiver_url_warning(url):
    """관제 주소가 PCTC 관제 주소 형태(/pctc/)가 아니면 경고 문장, 맞으면 None. 옛 설정에 HJIT 주소가 남아 있으면
    이벤트가 HJIT 관제로 가므로 시작할 때 알립니다(12/03)."""
    if "/pctc/" in str(url or ""):
        return None
    return (f"[RECEIVER] 관제 주소가 PCTC 주소 형태(/pctc/)가 아닙니다: {url or '(비어 있음)'}. 예전 HJIT 설정이 남았으면 "
            f"마법사나 system_config.json receiver.base_url을 고치세요(기본값 {RECEIVER_DEFAULT_URL}).")


# ============================================================================
# § [17/20] camera — 카메라  (나중 파일: port_cctv/camera.py)
# § 담은 것: Camera: 프레임 → 추론 결과 → 판정기 → 이벤트 후처리(가리기·알람·저장·녹화), 화면 그리기
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader, events_base, cone_ng, early_depart, yt, seaside, ppe, registry)만
# ============================================================================
def format_ai_fps_log(cam):
    """카메라 AI FPS 로그 한 줄. 메인 루프가 CURRENT_FPS_LOG_INTERVAL_SEC(기본 60초)마다 카메라별로 남깁니다.
    ai_fps는 초당 추론·이벤트 판정 횟수(Camera.current_fps, 화면의 AI FPS와 같음)입니다."""
    receive_max = cam.reader.max_fps
    target = SYS_CFG["system_performance"]["target_fps"]
    line = (f"[AI FPS] CAM:{cam.cam_id}({cam.ip}) events={','.join(cam.events) or '-'} "
            f"ai_fps={cam.current_fps:.1f} target={target:g}"
            + (f" receive_max={receive_max:g}" if receive_max else ""))
    if any(name in cam.events for name in PERSON_TOPDOWN_EVENTS):
        # topdown 실제 추론 횟수입니다. 감시 대기 중(YT는 양하 감시 전)에는 덜 돌리므로 따로 적습니다.
        line += f" infer_fps={cam.backreach_infer_fps():.1f}(topdown)"
    return line


class Camera:
    # 알람 낸 객체 기록(alerted)은 이 시간(초) 동안 이벤트 후보가 되지 않은 객체만 지웁니다. 추적기 ID는 새 번호로만 주므로
    # 지운 ID가 다시 오지 않고, 화면에 남아 계속 후보인 객체는 지우지 않아 같은 객체에 알람이 두 번 나지 않습니다.
    ALERTED_KEEP_SEC = 600.0

    def __init__(self, ip, conf, det_main_v2, det_face, det_plate, cam_id,
                 det_topdown=None, det_helmet=None):
        self.ip = ip
        self.camera_key = ip
        self.conf = conf
        self.cam_id = cam_id
        self.events = conf.get('events', [])
        # 설정 반영(cameras.json 다시 읽기, 헬스체크 ROI)이 처리 중인 프레임과 겹치지 않게 잠급니다.
        self.lock = threading.RLock()
        self.receiver_event_status = dict(conf.get('receiver_event_status') or {})
        RECEIVER_EVENT_STATUS_BY_CAM[str(self.cam_id)] = self.receiver_event_status
        RECEIVER_OFF_HOURS_BY_CAM[str(self.cam_id)] = parse_receiver_off_hours(conf, f"CAM:{cam_id}({ip})")
        SITE_SOUND_BY_CAM[str(self.cam_id)] = site_sound_conf(conf)
        SITE_SOUND_EVENT_BY_CAM[str(self.cam_id)] = site_sound_event_conf(conf)
        # YT·해측은 topdown(또는 한진 사람 모델), 콘 NG는 side.dxnn(ConeObserver)을 씁니다. det_main_v2는 예전 과속 모델 자리라 늘 None입니다.
        # 추론은 메인 루프(run_camera_inference)에서 하고, 여기서는 수신기 크기를 정하는 데만 씁니다.
        self.det_main_v2 = det_main_v2
        self.det_face = det_face
        self.det_plate = det_plate

        # 추적기는 이벤트가 아니라 카메라 한 대 × 모델(검출 묶음)마다 하나입니다. 같은 모델을 쓰는 이벤트는 추적기를 같이 써서
        # 같은 물체가 이벤트마다 다른 번호를 받지 않습니다. trk_main은 예전 과속 모델 자리라 지금은 늘 비어 있습니다.
        self.trk_main = SimpleTracker()
        # topdown 추적기. topdown을 쓰는 이벤트(YT)가 같이 씁니다.
        self.trk_topdown = SimpleTracker()
        # 안전모 전용 모델(helmet·no_helmet) 추적기와 그 모델의 마지막 검출(run_camera_inference가 채움).
        self.trk_helmet = SimpleTracker()
        self.last_helmet_res = None
        self.last_vehicle_res = None   # 안전모 카메라: 한진 모델 차량 [x1, y1, x2, y2, 점수, 클래스](운전석 안 사람 빼기)
        self.last_vest_res = None      # 조끼 카메라: 조끼 모델 검출(fr 좌표)과 그 크롭 자리, 마지막으로 돌린 시각
        self.last_vest_windows = []
        self._vest_infer_t = None
        self.last_vest_fresh = False     # 이번 프레임에 조끼 모델을 돌렸는지
        self.logic_source_frame = None   # 지금 판정하는 프레임과 짝인 원본 화면(색 판정용)

        # 영상 수신기는 이벤트들의 수신 이름표(stream_spec)를 모아 카메라마다 하나 만듭니다(_reader_spec).
        # 추론용 프레임은 이 카메라 모델 중 가장 큰 입력 크기 안으로 줄이고, 원본 프레임도 함께 받습니다.
        self._reader_inference_size = None
        input_sizes = [(int(d.input_width), int(d.input_height))
                       for d in (det_main_v2, det_topdown, det_helmet)
                       if d is not None and getattr(d, 'input_width', None) and getattr(d, 'input_height', None)]
        if CONE_NG_EVENT in self.events or EARLY_DEPART_EVENT in self.events:
            # 콘 판정은 원본 프레임(side·cone 모델)으로 하고, 추론용 프레임(화면·녹화·NG 사진)은 640 안으로
            # 줄입니다(원본 1920 그대로면 화면·녹화 CPU가 늘어납니다).
            input_sizes.append((640, 640))
        if input_sizes:
            # 여러 모델 중 가장 큰 입력에 맞춰 축소합니다(작은 모델은 letter_box에서 한 번 더 줄입니다).
            self._reader_inference_size = (max(w for w, _ in input_sizes), max(h for _, h in input_sizes))
        self.reader = self._make_reader()
        self.recorder = VideoRecorder(ip)
        if CONE_NG_EVENT in self.events:
            CONE_GROUP_RECORDERS[self.camera_key] = (self.recorder, cam_id)
        if EARLY_DEPART_EVENT in self.events:
            EARLY_DEPART_RECORDERS[self.camera_key] = (self.recorder, cam_id)
        if SEASIDE_PERSON_EVENT in self.events:
            SEASIDE_GROUP_RECORDERS[self.camera_key] = (self.recorder, cam_id)
        if NO_HELMET_EVENT in self.events or NO_VEST_EVENT in self.events:
            PPE_GROUP_RECORDERS[self.camera_key] = (self.recorder, cam_id)
        self.current_frame_meta = None
        self._last_logic_seq = None

        self.alerted = {}           # tid -> 이 객체로 이미 알람을 낸 이벤트(같은 객체에 같은 이벤트를 다시 내지 않음,
                                    # alarm_once_per_object가 False인 이벤트는 쿨다운마다 다시 냄)
        self._alerted_seen = {}     # tid -> 마지막으로 이벤트 후보가 된 시각. ALERTED_KEEP_SEC 지나면 alerted에서 지웁니다.
        self._alerted_pruned_t = 0.0
        self.last_evt_t = {}
        self.visual_alarms = {}
        self._suppress_logged = {}  # (이벤트, tid) -> 마지막으로 남긴 억제 이유. EVENT SUPPRESSED를 객체마다 한 번만 남깁니다.
        # topdown 추론 줄이기(감시할 것이 없는 동안, backreach_inference_due): 마지막 추론 시각과 그 결과, 최근 추론 시각들
        self._last_backreach_infer = None
        self.last_topdown_res = None
        self._backreach_infer_times = deque(maxlen=30)

        self.fps_queue = deque(maxlen=30)
        self.current_fps = 0.0

        self._load_roi_conf(conf)
        self._rebuild_handlers()

    def _rebuild_handlers(self):
        self.handlers = {}

        # 작업중 트럭출발은 같은 카메라 콘 NG가 이번 프레임에 찾은 side 검출을 쓰므로 콘 NG 다음에 돌립니다(그 밖 순서 그대로).
        for ename in sorted(self.events, key=lambda e: e == EARLY_DEPART_EVENT):
            if ename in EVENT_REGISTRY:
                # 카메라별 event_config가 있으면 공통 설정 위에 덮어씁니다(예: 카메라별 cooldown).
                config = deep_merge_dict(
                    SYS_CFG["event_config"].get(ename, {}),
                    (self.conf.get("event_config") or {}).get(ename, {}),
                )
                self.handlers[ename] = EVENT_REGISTRY[ename](config, self.roi_poly, self.roi_lines)
        # YT 두 이벤트는 카메라의 양하 감시 상태 하나를 같이 봅니다. 둘 중 하나만 켜도 감시 상태는 돌고,
        # 판단 설정은 헤드압착(yt_head_crush) 설정을 우선합니다(사람 진입만 켜면 그 설정).
        yt_handlers = [self.handlers[name] for name in YT_EVENTS if name in self.handlers]
        self.yt_monitor = YTDischargeMonitor(yt_handlers[0].config, f"CAM:{self.cam_id}({self.ip})") \
            if yt_handlers else None

    def update_config(self, new_conf):
        with self.lock:
            send_keys = ("receiver_event_status", "receiver_event_off_hours", "speaker_enable", "ip_speaker", "sound", "sound_by_event")
            old_base = {k: v for k, v in (self.conf or {}).items() if k not in send_keys}
            new_base = {k: v for k, v in (new_conf or {}).items() if k not in send_keys}
            self.receiver_event_status = dict(new_conf.get("receiver_event_status") or {})
            RECEIVER_EVENT_STATUS_BY_CAM[str(self.cam_id)] = self.receiver_event_status
            RECEIVER_OFF_HOURS_BY_CAM[str(self.cam_id)] = parse_receiver_off_hours(new_conf, f"CAM:{self.cam_id}({self.ip})")
            SITE_SOUND_BY_CAM[str(self.cam_id)] = site_sound_conf(new_conf)
            SITE_SOUND_EVENT_BY_CAM[str(self.cam_id)] = site_sound_event_conf(new_conf)
            if old_base == new_base:
                # 관제 전송 켜짐·꺼짐과 꺼짐 시간대(receiver_event_status, receiver_event_off_hours), 현장 스피커 방송
                # (speaker_enable, ip_speaker, sound)만 바뀌었으면 추적 ID, 처리한 객체, 쿨다운을 그대로 둡니다.
                self.conf = new_conf
                return

            old_events = list(self.events)
            self.conf = new_conf
            self.events = new_conf.get('events', [])
            reader_cls, max_fps, max_width = self._reader_spec()
            if (type(self.reader) is not reader_cls or self.reader.max_fps != max_fps
                    or self.reader.source_max_width != max_width):
                # 이벤트가 바뀌어 수신 방식(수신기 종류, 초당 장수, 원본 폭)이 달라지면 수신기를 다시 만듭니다.
                # 예: 해측만 있던 카메라에 YT가 더해지면 topdown용 가로 1280으로 받습니다.
                self.reader.running = False
                self.reader = self._make_reader()
                logger.info(f"[CAM:{self.ip}] 수신기 교체 → {type(self.reader).__name__} "
                            f"max_fps={self.reader.max_fps or '-'} width={self.reader.source_max_width}")
            self._load_roi_conf(new_conf)
            self._rebuild_handlers()

            logger.info(
                f" [CAM:{self.ip}] 무중단 설정 리로드 완료: "
                f"{old_events} -> {self.events}"
            )

    def _load_roi_conf(self, conf):
        """설정의 정규화 ROI를 읽고, 픽셀 ROI는 비워 두어 다음 프레임 크기로 다시 계산하게 합니다(_ensure_roi)."""
        self.roi_poly_norm = conf.get('roi_poly_norm', [])
        self.roi_lines_norm = conf.get('roi_lines_norm', [])
        self.roi_poly = []
        self.roi_lines = []
        self.roi_frame_shape = None

    def _ensure_roi(self, frame):
        """프레임 크기에 맞춰 정규화 ROI를 픽셀 좌표로 바꾸고 이벤트에 넣습니다."""
        if frame is None or self.roi_frame_shape == frame.shape[:2]:
            return
        h, w = frame.shape[:2]
        self.roi_poly = denormalize_roi_points(self.roi_poly_norm, w, h) if self.roi_poly_norm else []
        self.roi_lines = denormalize_roi_points(self.roi_lines_norm, w, h) if self.roi_lines_norm else []
        self.roi_frame_shape = frame.shape[:2]
        self._inject_roi_to_handlers(self.roi_poly, self.roi_lines)

    def _inject_roi_to_handlers(self, roi_poly, roi_lines):
        for handler in self.handlers.values():
            if roi_poly and len(roi_poly) >= 3:
                handler.roi_poly = np.array(roi_poly, dtype=np.int32)
            else:
                handler.roi_poly = np.empty((0, 2), dtype=np.int32)
            handler.roi_lines = roi_lines or []


    def _reader_spec(self):
        """이 카메라 이벤트들의 수신 이름표(BaseEventDetector.stream_spec)를 합쳐 수신기 하나를 정합니다.
        반환 (수신기 클래스, 초당 장수 상한(None = 전부), 원본 가로 상한).
        - 수신기: 자기 수신기를 적은 이벤트가 있으면 그것, 없으면 공통 수신기 FrameReader
        - 초당 장수: 하나라도 전부(None)를 원하면 전부, 아니면 가장 큰 값
        - 원본 가로: 가장 큰 값(콘 1920, topdown 1280, 그 밖 720)"""
        specs = [EVENT_REGISTRY[e].stream_spec() for e in self.events if e in EVENT_REGISTRY] or [BaseEventDetector.stream_spec()]
        own = [name for name, _, _ in specs if name != "FrameReader"]
        if len(set(own)) > 1:
            logger.warning(f"[CAM:{self.ip}] 이벤트마다 다른 전용 수신기를 원합니다({sorted(set(own))}) → {own[0]}을 씁니다.")
        rates = [fps for _, fps, _ in specs]
        max_fps = None if any(fps is None for fps in rates) else max(rates)
        return READER_CLASSES[own[0] if own else "FrameReader"], max_fps, max(width for _, _, width in specs)

    def backreach_inference_due(self, now=None):
        """topdown을 이번 프레임에 추론할지. YT 양하 감시 중이면 매 프레임, 아니면(이벤트를 낼 수 없는 동안)
        idle_infer_fps(해측 설정, 없으면 3, 0 = 줄이지 않음)장만 추론하고 그 사이는 직전 검출을 다시 씁니다
        (화면·추적은 계속). 이름은 예전 Backreach 때 붙인 그대로입니다. YT가 멈춰 5초를 기다리는 동안은 초당 3장으로
        YT를 충분히 찾고, 감시가 시작되면 객체·5초 이탈·사람 진입을 놓치지 않게 매 프레임 추론합니다.
        1280 모델이 NPU를 많이 써서, 감시할 것이 없는 동안 아낀 NPU를 콘 카메라가 씁니다.
        해측 추락 방지는 위험 구역 근처(near_zone_m)에 사람이 보이는 동안 매 프레임 추론합니다.
        안전모 카메라는 늘 매 프레임 추론합니다(머리는 작고 몇 초 이어져야 판정이라 줄이면 놓침)."""
        now = time.monotonic() if now is None else now
        handler = self.handlers.get(SEASIDE_PERSON_EVENT)
        idle_fps = float((handler.config if handler is not None else {}).get("idle_infer_fps", 3.0) or 0.0)
        yt_armed = self.yt_monitor is not None and self.yt_monitor.armed()
        seaside = self.handlers.get(SEASIDE_PERSON_EVENT)
        seaside_near = seaside is not None and seaside.near(now)
        due = (yt_armed or seaside_near or idle_fps <= 0
               or NO_HELMET_EVENT in self.handlers or NO_VEST_EVENT in self.handlers
               or self._last_backreach_infer is None or now - self._last_backreach_infer >= 1.0 / idle_fps)
        if due:
            self._last_backreach_infer = now
            self._backreach_infer_times.append(now)
        return due

    def backreach_infer_fps(self):
        """최근 topdown 모델 실제 추론 횟수(초당, topdown 공용). AI FPS 로그에 infer_fps=값(돌린 모델)로 남깁니다."""
        times = self._backreach_infer_times
        if len(times) < 2 or times[-1] <= times[0]:
            return 0.0
        return (len(times) - 1) / (times[-1] - times[0])

    def _make_reader(self):
        url = self.conf.get('url', '')
        reader_cls, max_fps, max_width = self._reader_spec()
        reader = reader_cls(url, self.ip, max_fps=max_fps, source_max_width=max_width,
                            inference_size=self._reader_inference_size)
        if CONE_NG_EVENT in self.events or EARLY_DEPART_EVENT in self.events:
            # 1080p→640 INTER_AREA는 CPU를 많이 씁니다(4대 38ms). 콘 판정은 원본을 쓰므로 빠른 보간으로 충분합니다.
            reader.inference_interp = cv2.INTER_LINEAR
        return reader

    def process_frame(self, include_source=False):
        # 모든 수신기가 (추론용 프레임, fid, 연결 여부[, 원본 프레임])을 돌려줍니다(FrameReader.read).
        return self.reader.read(include_source=include_source)

    def apply_face_blur(self, frame, person_boxes):
        if frame is None or self.det_face is None:
            return frame, []

        blur_img = frame.copy()
        blurred_faces = []

        try:
            f_dets = self.det_face.infer(blur_img)  # 점수 기준 model_confidences.FACE

            for f in f_dets:
                fx1, fy1, fx2, fy2 = map(int, f[:4])
                fw, fh = fx2 - fx1, fy2 - fy1

                if fw > blur_img.shape[1] * 0.4:
                    continue

                fcx = fx1 + (fw / 2.0)
                fcy = fy1 + (fh / 2.0)
                # 사람 상자가 없으면(콘 NG·트럭출발만 켠 카메라의 ROI 사진, 사람을 넘기지 않은 이벤트 사진) 찾은 얼굴을
                # 모두 가립니다. 전에는 하나도 안 가렸습니다(12/03). 사람 상자가 있으면 그 둘레 얼굴만 가립니다(오검출 줄이기).
                is_valid_face = not person_boxes

                matched_person_tid = -1
                for p in person_boxes:
                    px1, py1, px2, py2 = map(int, p[:4])
                    pw, ph = px2 - px1, py2 - py1

                    pad_x = pw * 0.15
                    pad_y_top = ph * 0.25
                    pad_y_bottom = ph * 0.05

                    if (px1 - pad_x) <= fcx <= (px2 + pad_x) and (py1 - pad_y_top) <= fcy <= (py2 + pad_y_bottom):
                        is_valid_face = True
                        matched_person_tid = int(p[4])
                        break

                if is_valid_face:
                    roi = blur_img[fy1:fy2, fx1:fx2]
                    if roi.size > 0:
                        small = cv2.resize(roi, (max(1, fw//15), max(1, fh//15)), interpolation=cv2.INTER_LINEAR)
                        blur_img[fy1:fy2, fx1:fx2] = cv2.resize(small, (fw, fh), interpolation=cv2.INTER_NEAREST)
                        blurred_faces.append({
                            "box": [fx1, fy1, fx2, fy2],
                            "score": round(float(f[4]), 4),
                            "class_id": int(f[5]),
                            "matched_person_tid": matched_person_tid
                        })

        except Exception as e:
            logger.error(f"모자이크 처리 실패: {e}")

        return blur_img, blurred_faces

    def apply_plate_blur(self, frame, vehicle_boxes):
        if frame is None or self.det_plate is None:
            return frame, []

        blur_img = frame.copy()
        blurred_plates = []

        try:
            p_dets = self.det_plate.infer(blur_img)  # 점수 기준 model_confidences.PLATE
            h_img, w_img = blur_img.shape[:2]

            for p in p_dets:
                px1, py1, px2, py2 = map(int, p[:4])
                px1 = max(0, min(px1, w_img - 1))
                py1 = max(0, min(py1, h_img - 1))
                px2 = max(0, min(px2, w_img))
                py2 = max(0, min(py2, h_img))
                pw = px2 - px1
                ph = py2 - py1

                if pw <= 0 or ph <= 0:
                    continue
                if pw > w_img * 0.6 or ph > h_img * 0.3:
                    continue

                pcx = px1 + pw / 2.0
                pcy = py1 + ph / 2.0

                matched_vehicle_tid = -1
                for v in vehicle_boxes:
                    vx1, vy1, vx2, vy2 = map(int, v[:4])
                    vw = vx2 - vx1
                    vh = vy2 - vy1
                    pad_x = vw * 0.10
                    pad_y = vh * 0.10
                    if (vx1 - pad_x) <= pcx <= (vx2 + pad_x) and (vy1 - pad_y) <= pcy <= (vy2 + pad_y):
                        matched_vehicle_tid = int(v[4])
                        break

                roi = blur_img[py1:py2, px1:px2]
                if roi.size > 0:
                    small_w = max(1, pw // 12)
                    small_h = max(1, ph // 12)
                    small = cv2.resize(roi, (small_w, small_h), interpolation=cv2.INTER_LINEAR)
                    blur_img[py1:py2, px1:px2] = cv2.resize(small, (pw, ph), interpolation=cv2.INTER_NEAREST)
                    blurred_plates.append({
                        "box": [px1, py1, px2, py2],
                        "score": round(float(p[4]), 4),
                        "class_id": int(p[5]),
                        "matched_vehicle_tid": matched_vehicle_tid
                    })

        except Exception as e:
            logger.error(f"번호판 모자이크 처리 실패: {e}")

        return blur_img, blurred_plates

    def apply_privacy_blur(self, frame, t_main, blur_face=True, blur_plate=True):
        privacy_meta = {
            "blur_face": bool(blur_face),
            "blur_plate": bool(blur_plate),
            "face": [],
            "plate": []
        }

        if frame is None:
            return frame, privacy_meta

        blurred_img = frame.copy()
        person_boxes = [t for t in t_main if int(t[6]) in [ID_G_PERSON, ID_PERSON_LOW]]
        vehicle_boxes = [t for t in t_main if int(t[6]) in TARGET_VEHICLES]

        if blur_face:
            blurred_img, face_blurs = self.apply_face_blur(blurred_img, person_boxes)
            privacy_meta["face"] = face_blurs

        if blur_plate:
            blurred_img, plate_blurs = self.apply_plate_blur(blurred_img, vehicle_boxes)
            privacy_meta["plate"] = plate_blurs

        privacy_meta["applied"] = bool(privacy_meta["face"] or privacy_meta["plate"])
        return blurred_img, privacy_meta

    def _serialize_detection(self, det):
        return {
            "box": [int(round(float(v))) for v in det[:4]],
            "score": round(float(det[4]), 4),
            "class_id": int(det[5])
        }

    def _serialize_track(self, track):
        return {
            "box": [int(round(float(v))) for v in track[:4]],
            "tid": int(track[4]),
            "score": round(float(track[5]), 4),
            "class_id": int(track[6])
        }

    def _serialize_event_objects(self, objects):
        safe_objects = []
        for obj in objects or []:
            safe_objects.append({
                "label": str(obj.get("label", "")),
                "box": [int(round(float(v))) for v in obj.get("box", [])],
                "score": round(float(obj.get("score", 0.0)), 4),
                "tid": int(obj.get("tid", -1)),
                "class_id": int(obj.get("class_id", -1))
            })
        return safe_objects

    def build_inference_log(self, fid, frame, d_main_res, d_topdown, t_main, t_topdown, alarms, new_events):
        h, w = frame.shape[:2] if frame is not None else (0, 0)
        cone_overlay = getattr(self.handlers.get(CONE_NG_EVENT), "overlay", None)
        return {
            "ts": now_kst().isoformat(),
            "fid": int(fid),
            "cam_id": int(self.cam_id),
            "ip": str(self.ip),
            "frame_shape": [int(h), int(w)],
            "events": list(self.events),
            "roi_poly": [[int(p[0]), int(p[1])] for p in (self.roi_poly or [])],
            "roi_lines": [[int(p[0]), int(p[1])] for p in (self.roi_lines or [])],
            "detections": {
                "main": [self._serialize_detection(d) for d in d_main_res],
                **({TOPDOWN_MODEL: [self._serialize_detection(d) for d in d_topdown]} if d_topdown is not None else {}),
            },
            "tracks": {
                "main": [self._serialize_track(t) for t in t_main],
                **({TOPDOWN_MODEL: [self._serialize_track(t) for t in t_topdown]} if t_topdown is not None else {}),
            },
            "alarms": {str(int(tid)): evt for tid, evt in (alarms or {}).items()},
            "new_events": [
                {
                    "event_id": str(ev.get("event_id", "")),
                    "ts": str(ev.get("ts", "")),
                    "event_name": str(ev.get("event_name", "")),
                    "objects": self._serialize_event_objects(ev.get("objects", [])),
                    "privacy_blur": to_json_safe(ev.get("privacy_blur", {})),
                    "decision_trace": to_json_safe(ev.get("decision_trace", {}))
                }
                for ev in (new_events or [])
            ],
            # YT 양하 감시 상태(정차 초·감시 여부·적재영역·하락 예측·이탈 시간)와 콘 카메라 관측(side·콘, 원본 좌표,
            # t = 관측 시각)을 프레임마다 남겨 이벤트 앞뒤 1분을 숫자로 다시 볼 수 있게 합니다(그 이벤트가 없는 카메라는 없음).
            **({"yt": to_json_safe(self.yt_monitor.snapshot)} if self.yt_monitor is not None else {}),
            **({"cone": to_json_safe(cone_overlay)} if cone_overlay is not None else {}),
            # 크레인 상태(12/03 그림자 단계): 상태가 실제와 맞는지, 3단계에서 판정에 쓸 때 이벤트 앞뒤로 다시 보려고 남깁니다
            **({"crane": dict(PLC_CPS_LATEST["crane"])} if PLC_CPS_LATEST["crane"] is not None else {}),
        }


    def _frame_meta_for_logic(self, fid):
        """수신 프레임 메타(받은 시각 등)와 직전 처리 프레임 이후 건너뛴 프레임 수를 돌려줍니다."""
        meta = self.reader.get_frame_meta(fid)
        if meta is None:
            return None
        seq = meta.get("seq")
        last_seq = self._last_logic_seq
        skipped = seq - last_seq - 1 if last_seq is not None and seq > last_seq else 0
        self._last_logic_seq = seq
        meta["skipped_since_prev"] = max(0, skipped)
        return meta

    def run_logic(self, fr, fid, d_main_res, d_topdown=None):
        # 설정 반영(헬스체크 ROI 포함)이 프레임 처리와 겹치지 않게 잠급니다.
        with self.lock:
            return self._run_logic(fr, fid, d_main_res, d_topdown)

    def _run_logic(self, fr, fid, d_main_res, d_topdown):
        """d_topdown: topdown 검출(topdown 이벤트가 없는 카메라는 None)."""
        if fr is None:
            return [], None, {}, []

        now_t = time.time()
        self.fps_queue.append(now_t)
        if len(self.fps_queue) > 1:
            time_diff = self.fps_queue[-1] - self.fps_queue[0]
            self.current_fps = len(self.fps_queue) / time_diff if time_diff > 0 else 0.0
        self.current_frame_meta = self._frame_meta_for_logic(fid)

        self._ensure_roi(fr)

        d_main_res = d_main_res if d_main_res is not None and len(d_main_res) else np.empty((0, 6))
        t_main = self.trk_main.update(d_main_res)
        t_main = t_main if len(t_main) else np.empty((0, 7))
        # topdown 추적은 프레임마다 한 번만 하고, topdown을 쓰는 이벤트가 이 결과(t_topdown)를 같이 받습니다.
        t_topdown = None
        if d_topdown is not None:
            tracks = self.trk_topdown.update(d_topdown)
            t_topdown = tracks if len(tracks) else np.empty((0, 7))
        # YT 양하 감시 상태는 프레임마다 한 번 갱신하고, YT 두 이벤트가 그 결과(yt_snapshot)를 같이 받습니다.
        # 관제에서 YT 이벤트를 꺼도 화면 표시와 추론 빈도 판단을 위해 상태는 계속 갱신합니다.
        # 감시 시작은 영상으로만 하고, PLC·CPS 값을 쓸 수 있으면 컨테이너가 매달린 YT를 그 값으로 고릅니다(plc_lanes).
        yt_snapshot = None
        if self.yt_monitor is not None:
            plc_now = plc_cps_now()
            yt_snapshot = self.yt_monitor.update(fid, now_t, t_topdown, self.roi_poly,
                                                 self.roi_frame_shape[::-1] if self.roi_frame_shape else None,
                                                 plc_now["plc"], plc_now["lane"])
            self.yt_monitor.check_grid(now_t, fr)   # 격자 구역 카메라 밀림 확인(설정 주기마다)

        now = time.time()
        current_alarms = {}
        track_map_main = {int(t[4]): int(t[6]) for t in t_main}
        newly_triggered_events = []
        ctx = FrameContext(fr, fid, t_main, t_topdown, yt_snapshot)

        for ename, handler in self.handlers.items():
            # 설정에서 관제 전송을 끈 이벤트(receiver_event_status false)도 판정·녹화는 그대로 합니다.
            # 관제 전송(사진·영상)만 _send_receiver_file이 막습니다.
            # 1. 판정기 입력: 판정기가 정합니다(frame_inputs. 콘·트럭출발은 원본 프레임·카메라 시각, YT·해측·PPE는 topdown 추적).
            handler_tracks, handler_track_map = t_main, track_map_main
            kwargs = handler.frame_inputs(self, ctx)

            try:
                # 핸들러 실행 (내부에서 과거 시점의 privacy_tracks를 저장하고 ev에 담아 반환해야 함)
                triggered = handler.process(handler_tracks, handler_track_map, fr, fid, **kwargs)
            except Exception as e:
                logger.error(f"🚨 [CAM:{self.ip}] {ename} 핸들러 처리 중 예외 발생: {e}\n{traceback.format_exc()}")
                continue

            for ev in triggered:
                tid = ev['tid']
                bbox = ev['bbox']
                ev_frame = ev.get('frame') if ev.get('frame') is not None else fr
                cooldown = handler.config.get("cooldown_sec", 600)
                objects_meta = ev['objects']

                # ---------------------------------------------------------
                # 과거 프레임의 모든 객체(privacy_tracks) 복원
                # ---------------------------------------------------------
                event_frame_privacy_tracks = ev['privacy_tracks']
                privacy_reference_fid = ev['privacy_fid']

                # 타임캡슐(privacy_tracks)이 온전히 반환되었다면 그것을 사용 (과거의 전체 객체)
                if event_frame_privacy_tracks is not None and len(event_frame_privacy_tracks) > 0:
                    privacy_reference_tracks = event_frame_privacy_tracks
                    privacy_reference_tracks_label = "event_frame_tracks"
                else:
                    # 타임캡슐이 없을 경우 위반 객체로 축소하지 않고 현재 프레임의 전체 객체(t_main)를 마스킹 대상으로 삼음
                    privacy_reference_tracks = t_main
                    privacy_reference_tracks_label = "current_tracks"

                decision_trace = to_json_safe(ev['decision_trace'])

                if tid in self.alerted:
                    self._alerted_seen[tid] = now
                already = handler.alarm_once_per_object and ename in self.alerted.get(tid, ())
                cool_key = (ename, tid) if handler.cooldown_per_object else ename
                if not already and not ev.get('same_person') and (now - self.last_evt_t.get(cool_key, 0) >= cooldown):
                    if not handler.claim(self.camera_key, now, cooldown):
                        # 묶음·공용 쿨다운(해측 묶음, 안전모·조끼 공용·묶음): 다른 카메라가 방금 같은 사람일 수 있는 이벤트를 냈습니다.
                        continue
                    handler.on_fired(ev)   # 해측: 이 자리는 비워질 때까지 다시 알람 안 함. YT 사람 진입: 알람 낸 사람 기억
                    event_ts_dt = now_kst()
                    event_ts = event_ts_dt.isoformat()
                    event_fid = int(ev.get('fid', fid))
                    event_id = make_event_id(self.cam_id, self.ip, ename, tid, event_fid, event_ts_dt)

                    objs_log_str = " | ".join([f"{o['label']}({o['score']:.2f}): {o['box']}" for o in objects_meta])
                    log_msg = (
                        f"🔥 [EVENT TRIGGERED] event_id={event_id} CAM:{self.cam_id}({self.ip}) | Event:{ename} | "
                        f"CraneID:{SYS_CFG['crane_id']} | TID:{tid} | FID:{event_fid} | FPS:{self.current_fps:.1f} | "
                        f"Reason:{decision_trace.get('reason', '-')} | "
                        f"Objects -> {objs_log_str}"
                    )
                    logger.warning(log_msg)

                    blur_face_option = handler.config.get("blur_face", True)
                    blur_plate_option = handler.config.get("blur_plate", True)

                    # 완벽하게 동기화된 트랙(privacy_reference_tracks)으로 다단계 블러 적용
                    saved_img, privacy_blur_meta = self.apply_privacy_blur(
                        ev_frame,
                        privacy_reference_tracks,
                        blur_face=blur_face_option,
                        blur_plate=blur_plate_option
                    )
                    api_event_type = receiver_event_type(ename, handler.config.get("api_event_type"))
                    if receiver_alarm_off(api_event_type):
                        logger.info(f"[ALARM OFF] 관제 activeSettings false라 현장 알람(스피커·캐빈)은 안 냄(관제 전송은 함). "
                                    f"event_id={event_id} event={ename}")
                        append_event_audit_record({"event_id": event_id, "cctv_id": self.cam_id, "event_name": ename},
                                                  stage="alarm", status="skipped", extra={"reason": "control_alarm_off"})
                    else:
                        send_cps_alarm(ename, event_id)   # PCTC 캐빈실 경고음(cps_alarm). 사진 저장·관제 전송을 기다리지 않음
                        if ename in SITE_SOUND_DETECT_EVENTS:
                            play_site_sound(self.cam_id, event_id, ename, api_event_type)   # 현장 스피커(카메라별 speaker_enable·ip_speaker·sound), 판정 순간

                    # 블러 처리 메타데이터 로깅 (추적용)
                    privacy_blur_meta["scope"] = "event_snapshot"
                    privacy_blur_meta["reference_tracks"] = privacy_reference_tracks_label
                    privacy_blur_meta["reference_fid"] = int(privacy_reference_fid)

                    logger.info(
                        f"[PRIVACY BLUR] event_id={event_id} cam={self.cam_id} event={ename} "
                        f"face_enabled={blur_face_option} plate_enabled={blur_plate_option} "
                        f"face_count={len(privacy_blur_meta['face'])} "
                        f"plate_count={len(privacy_blur_meta['plate'])} "
                        f"reference_tracks={privacy_blur_meta['reference_tracks']}"
                    )

                    event_trajectories = {}
                    for obj in objects_meta:
                        obj_tid = obj.get('tid')
                        if obj.get('raw_tid') in self.trk_topdown.tracks:  # topdown 객체(YT·해측)
                            event_trajectories[obj_tid] = list(self.trk_topdown.tracks[obj['raw_tid']]['history'])
                        elif obj_tid in self.trk_main.tracks:
                            event_trajectories[obj_tid] = list(self.trk_main.tracks[obj_tid]['history'])

                    event_meta = {
                        'event_id': event_id,
                        'ts': event_ts,
                        'event_name': ename,
                        # 새 receiver API 필드. 녹화 영상도 사진과 같은 collectedAt으로 보냅니다.
                        'crane_id': str(SYS_CFG["crane_id"]),
                        'cctv_server_id': str(SYS_CFG["cctv_server_id"]),
                        'collected_at': receiver_collected_at(event_ts),
                        'api_event_type': api_event_type,
                        'cctv_id': int(self.cam_id),
                        'ip': str(self.ip),
                        'tid': int(tid),
                        'bbox': int_box(bbox),
                        'fid': event_fid,
                        'objects': self._serialize_event_objects(objects_meta),
                        'trajectories': to_json_safe(event_trajectories),
                        'privacy_blur': to_json_safe(privacy_blur_meta),
                        'decision_trace': decision_trace
                    }

                    # 사진 저장 전에 예약할 일(콘 NG: 컨테이너 번호 OCR, 관제 사진의 detectedObjects에 번호를 넣어 보냄)
                    ocr_dir, ocr_future = handler.before_save(self, ev, event_id, ename)
                    if ocr_dir:
                        event_meta['container_ocr_dir'] = ocr_dir

                    evidence_paths = save_event_image_with_mark(
                        saved_img, self.ip, ename, bbox, tid,
                        crane_id=SYS_CFG["crane_id"], cctv_id=self.cam_id,
                        objects_meta=objects_meta,
                        event_id=event_id, event_ts=event_ts, api_event_type=api_event_type,
                        ocr_future=ocr_future,
                        # 보정(cameras.json rectify): 증거를 보정본으로 한 벌 더 남깁니다(판정·검출은 원본 그대로).
                        rectify=self.conf.get("rectify"),
                        # YT 관제 사진: 그 순간 격자와 알람을 낸 구역만 반투명으로(12/10 사용자, yt_event_overlay)
                        api_overlay=(lambda im, snap=self.yt_monitor.snapshot, en=ename, trace=decision_trace:
                                     yt_event_overlay(im, snap, en, trace, ui=max(1.0, im.shape[1] / 720.0)))
                        if ename in YT_EVENTS and self.yt_monitor is not None else None,
                    )
                    if evidence_paths:
                        event_meta.update(evidence_paths)
                    # 묶인 다른 카메라도 같은 이벤트로 그 순간 사진을 함께 남깁니다(콘·트럭출발·해측·PPE 묶음, 판정기가 정함).
                    companions = handler.companions(self.camera_key, event_id, decision_trace)
                    if companions is not None:
                        event_meta['group_companions'] = companions

                    self.recorder.trigger(ename, event_meta=event_meta)
                    self.alerted.setdefault(tid, set()).add(ename)
                    self._alerted_seen[tid] = now
                    self.last_evt_t[cool_key] = now
                    request_raw_clip("alarm", ename,   # 콘·해측은 묶음 전체, 나머지는 이 카메라
                                     (handler.group.members if ename in (CONE_NG_EVENT, SEASIDE_PERSON_EVENT) else None)
                                     or [self.camera_key], now,
                                     {"event_id": event_id, "cam": self.camera_key, "reason": decision_trace.get("reason"),
                                      "score": max((o["score"] for o in objects_meta), default=None)})

                    newly_triggered_events.append({
                        'event_id': event_id,
                        'ts': event_ts,
                        'event_name': ename,
                        'objects': objects_meta,
                        'privacy_blur': privacy_blur_meta,
                        'decision_trace': decision_trace
                    })

                else:
                    cooldown_remaining = max(0.0, cooldown - (now - self.last_evt_t.get(cool_key, 0)))
                    reason = "alerted" if already else "same_person" if ev.get('same_person') else "cooldown"
                    # 같은 객체가 ROI에 머무는 동안 프레임마다 같은 줄이 반복되므로, 객체마다 이유가 바뀔 때만 남깁니다.
                    if self._suppress_logged.get((ename, tid)) != reason:
                        if len(self._suppress_logged) > 2000:
                            self._suppress_logged.clear()
                        self._suppress_logged[(ename, tid)] = reason
                        logger.debug(
                            f"[EVENT SUPPRESSED] cam={self.cam_id} ip={self.ip} event={ename} tid={tid} "
                            f"fid={int(ev.get('fid', fid))} reason={reason} alerted={ename in self.alerted.get(tid, ())} "
                            f"cooldown_remaining={cooldown_remaining:.1f}s"
                        )

                current_alarms[tid] = ename

        alarm_duration = SYS_CFG["VISUAL_ALARM_DURATION"]
        for tid, ename in current_alarms.items():
            self.visual_alarms[tid] = {'evt': ename, 'expire': now + alarm_duration}

        for tid in list(self.visual_alarms.keys()):
            if now > self.visual_alarms[tid]['expire']:
                del self.visual_alarms[tid]

        if now - self._alerted_pruned_t >= 60.0:
            # 1분마다: ALERTED_KEEP_SEC 동안 이벤트 후보가 되지 않은 객체를 알람 기록에서 지웁니다(오래 켜 둬도 쌓이지 않게).
            self._alerted_pruned_t = now
            for tid in [t for t, seen in self._alerted_seen.items() if now - seen > self.ALERTED_KEEP_SEC]:
                self.alerted.pop(tid, None)
                del self._alerted_seen[tid]
                for key in [k for k in self.last_evt_t if isinstance(k, tuple) and k[1] == tid]:
                    del self.last_evt_t[key]   # 객체별 쿨다운 기록도 같이 지움

        return t_main, t_topdown, {t: info['evt'] for t, info in self.visual_alarms.items()}, newly_triggered_events

    def yt_zone_shapes(self):
        """지금 YT 위험구역·운전자 하차 구역 [(YT 상태, 네 점)]. 사람 진입(5번)을 안 켠 카메라는 빈 목록."""
        zone_handler = self.handlers.get(YT_ZONE_PERSON_EVENT)
        return zone_handler.zone_shapes(self.yt_monitor.snapshot) if zone_handler is not None else []

    def draw(self, fr, t_main, t_topdown, alarms, connected=True, inference_shape=None, for_record=False, fresh=None):
        """카메라 한 대의 화면(박스·ROI·상태 글자)을 그립니다.
        fresh: {"topdown": 이번 프레임에 새로 추론, "cone": 이번 프레임에 콘 관측}. False면 직전 검출을 다시 쓴 것이라 그 상자는
        얕게(어둡게, 글자 없이) 그립니다(12/10 사용자: 추론을 건너뛴 프레임에 지난 자리 상자가 남아 지저분함). 알람 상자는 그대로.

        콘 카메라는 원본(화면용) 프레임에 추론 좌표를 변환해 그립니다(inference_shape). 그 외 카메라는 추론 프레임에
        그대로 그립니다(inference_shape 없음 = 배율 1).
        for_record=True는 관제 영상용 녹화 그림입니다. 관제 요청으로 AI FPS와 객체 점수(conf)를 적지 않습니다."""
        if fr is None or not connected:
            blank = np.zeros((360, 640, 3), dtype=np.uint8)
            cv2.putText(blank, f"CAM {self.cam_id} NO SIGNAL", (50, 180), cv2.FONT_HERSHEY_SIMPLEX, 1, (0,0,255), 1)
            cv2.putText(blank, self.ip, (50, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255,255,255), 1)
            return blank

        h_frame, w_frame = fr.shape[:2]
        infer_h, infer_w = inference_shape[:2] if inference_shape is not None else (h_frame, w_frame)
        td_stale = bool(fresh) and fresh.get("topdown") is False
        cone_stale = bool(fresh) and fresh.get("cone") is False

        def dim(color):
            return tuple(int(v * 0.45) for v in color)
        scale = np.array([w_frame / infer_w, h_frame / infer_h])

        def display_point(x, y):
            return int(x * scale[0]), int(y * scale[1])

        # 글자·선 크기는 그리는 화면 폭에 비례합니다(가로 720 = 1배). 모자이크가 화면마다 다른 비율로 줄여도
        # 칸 안에서 같은 크기로 보이게 합니다(콘 카메라는 1280에 그려 절반으로 줄어듦).
        ui = max(1.0, w_frame / 720.0)

        def fs(v):
            return v * ui

        def th(v):
            return max(1, int(round(v * ui)))

        def px(v):
            return int(round(v * ui))

        def hud_text(text, org, color, size, align_right=False):
            """검은 바탕 위에 상태 글자를 씁니다(영상 밝기와 상관없이 읽히게)."""
            (tw, tht), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, fs(size), th(1))
            x, y = (org[0] - tw, org[1]) if align_right else org
            cv2.rectangle(fr, (x - px(4), y - tht - px(4)), (x + tw + px(4), y + base + px(2)), (0, 0, 0), -1)
            cv2.putText(fr, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, fs(size), color, th(1), cv2.LINE_AA)

        if len(alarms) > 0:
            cv2.rectangle(fr, (0, 0), (w_frame, h_frame), (0, 0, 255), th(20))

        # 해측만 켠 카메라는 일반 ROI를 쓰지 않습니다(위험 구역 zone_norm으로 판정하고 관제와도 그것을 주고받음).
        # 예전 관제 ROI가 roi_poly_norm에 남아 있어도 노란 선으로 따로 그리지 않고 위험 구역(빨강)만 보입니다(11/27).
        if len(self.roi_poly) > 2 and set(self.handlers) != {SEASIDE_PERSON_EVENT}:
            # YT 작업 차선 ROI(4번)는 초록입니다(노랑은 5번 위험구역).
            roi_color = (0, 255, 0) if self.yt_monitor is not None else (0, 255, 255)
            cv2.polylines(fr, [(np.asarray(self.roi_poly) * scale).astype(np.int32)], True, roi_color, th(2))
        if self.yt_monitor is not None:
            # 격자와 YT 위험구역(5번, 노랑, 차선과 나란한 사변형)·운전자 하차 구역(주황): 반투명으로 칠하고 테두리를 그립니다.
            yt_draw_zones(fr, self.yt_monitor.snapshot, self.yt_zone_shapes(), scale=scale, ui=ui)
        for p1, p2 in zip(self.roi_lines[0::2], self.roi_lines[1::2]):
            cv2.line(fr, display_point(*p1), display_point(*p2), (0, 0, 255), th(2))

        # topdown의 모든 객체를 같은 형식(클래스 [ID] 점수)으로 표시합니다. 경고 객체는 빨간색.
        for t in (t_topdown if t_topdown is not None else []):
            tid, cls_id = int(t[4]), int(t[6])
            is_alarmed = (TOPDOWN_TID_BASE + tid) in alarms
            name = TOPDOWN_CLASS_NAMES[cls_id] if 0 <= cls_id < len(TOPDOWN_CLASS_NAMES) else "OBJ"
            if name == "PERSON": label, color = f"Person [{tid}]", (0, 255, 0)
            elif name == "VEHICLE": label, color = f"Car [{tid}]", (255, 100, 0)
            else: label, color = f"{name} [{tid}]", (0, 255, 0)
            if not for_record:
                label = f"{label} {float(t[5]):.2f}"
            if is_alarmed:
                color = (0, 0, 255)
                label = f"ALARM: {label}"
            faded = td_stale and not is_alarmed   # 직전 검출을 다시 쓴 상자: 얕게, 글자 없이
            if faded:
                color = dim(color)
            if tid in self.trk_topdown.tracks:
                hist = list(self.trk_topdown.tracks[tid]['history'])
                if len(hist) > 1:
                    cv2.polylines(fr, [(np.asarray(hist) * scale).astype(np.int32)], False, color, th(1), cv2.LINE_AA)
            p1, p2 = display_point(t[0], t[1]), display_point(t[2], t[3])
            cv2.rectangle(fr, p1, p2, color, th(1))
            if not faded:
                cv2.putText(fr, label, (p1[0], p1[1] - px(5)), cv2.FONT_HERSHEY_SIMPLEX, fs(0.6), color, th(1))

        seaside_handler = self.handlers.get(SEASIDE_PERSON_EVENT)
        seaside_overlay = getattr(seaside_handler, "overlay", None)
        if seaside_overlay:
            # 해측(정규화 좌표): 위험 구역(반투명 빨강), 사람 위치(구역 안 빨강 IN, 밖 초록 OUT)
            def norm_pts(pts):
                return np.array([[int(u * w_frame), int(v * h_frame)] for u, v in pts], np.int32)
            if len(seaside_overlay["zone"]) >= 3:
                poly = norm_pts(seaside_overlay["zone"])
                layer = fr.copy()
                cv2.fillPoly(layer, [poly], (0, 0, 255))
                fr[:] = cv2.addWeighted(fr, 0.75, layer, 0.25, 0)
                cv2.polylines(fr, [poly], True, (0, 0, 255), th(1))
            for u, v, inside in seaside_overlay["persons"]:
                pt = (int(u * w_frame), int(v * h_frame))
                c_pt = (0, 0, 255) if inside else (0, 255, 0)
                if td_stale:   # 직전 검출을 다시 쓴 사람 자리: 작고 어둡게, 글자 없이
                    cv2.circle(fr, pt, px(3), dim(c_pt), -1)
                    continue
                cv2.circle(fr, pt, px(4), c_pt, -1)
                cv2.putText(fr, "IN" if inside else "OUT", (pt[0] + px(6), pt[1]), cv2.FONT_HERSHEY_SIMPLEX, fs(0.45),
                            c_pt, th(1))
            hud_text(f"SEASIDE {seaside_overlay['group']}", (px(10), h_frame - px(12)), (0, 255, 0), 0.55)

        if self.yt_monitor is not None:
            # YT 양하 감시: 적재영역(빨강)·하락 예측 바닥면(정상 초록, 이탈 자홍)(위험구역 노랑은 위에서 그림). 화면에는 지금 그 자리에
            # 물체가 보이는 감시 중 YT만 그립니다(대기 YT 글자 빼고, 떠난 YT 표시 숨김, 12/10 사용자). 감시·판정은 그대로
            yt_draw_overlay(fr, yt_overlay_units(self.yt_monitor.snapshot, t_topdown), scale=scale, ui=ui)

        cone_handler = self.handlers.get(CONE_NG_EVENT)
        cone_overlay = getattr(cone_handler, "overlay", None)
        if cone_overlay:
            # 콘 판정 관측(원본 좌표): 컨테이너·탱크(판정 대상 초록, 그 외 회색)·모서리 크롭(노랑)·콘(강 빨강, 약 주황,
            # 모서리 밖 회색), side의 나머지 클래스(스프레더 파랑, 사람 분홍, YT_HEADER 하늘색)
            ow, oh = cone_overlay["wh"]
            sx, sy = w_frame / float(ow), h_frame / float(oh)

            def cone_pt(x, y):
                return int(x * sx), int(y * sy)

            picked = cone_overlay["picked"]
            # 대기 중 관측을 건너뛴 프레임(직전 관측을 다시 그림): 얕게, 글자 없이
            cc = dim if cone_stale else (lambda color: color)
            for c in cone_overlay["containers"]:
                is_picked = picked is not None and calculate_iou(c["xyxy"], picked) > 0.5
                color = cc((0, 255, 0) if is_picked else (160, 160, 160))
                p1, p2 = cone_pt(*c["xyxy"][:2]), cone_pt(*c["xyxy"][2:])
                cv2.rectangle(fr, p1, p2, color, th(2) if is_picked and not cone_stale else th(1))
                name = "TANK" if c.get("cls") == 1 else "CONT"
                cont_label = name if for_record else f"{name} {c['conf']:.2f}"
                if not cone_stale:
                    cv2.putText(fr, cont_label, (p1[0] + px(4), p1[1] + px(16)), cv2.FONT_HERSHEY_SIMPLEX, fs(0.5), color, th(1))
            for o in cone_overlay.get("others", ()):
                name, color = SIDE_OTHER_DRAW.get(o["cls"], (str(o["cls"]), (200, 200, 200)))
                color = cc(color)
                p1, p2 = cone_pt(*o["xyxy"][:2]), cone_pt(*o["xyxy"][2:])
                cv2.rectangle(fr, p1, p2, color, th(1) if cone_stale else th(2))
                label = name if for_record else f"{name} {o['conf']:.2f}"
                if not cone_stale:
                    cv2.putText(fr, label, (p1[0] + px(4), p1[1] + px(16)), cv2.FONT_HERSHEY_SIMPLEX, fs(0.5), color, th(1))
            for roi in cone_overlay["rois"]:
                cv2.rectangle(fr, cone_pt(*roi[:2]), cone_pt(*roi[2:]), cc((0, 255, 255)), th(1))
            for k in cone_overlay["cones"]:
                if not k["corner"]:
                    color = (160, 160, 160)
                elif k["conf"] >= cone_overlay["strong"]:
                    color = (0, 0, 255)
                else:
                    color = (0, 165, 255)
                color = cc(color)
                p1, p2 = cone_pt(*k["xyxy"][:2]), cone_pt(*k["xyxy"][2:])
                cv2.rectangle(fr, p1, p2, color, th(1) if cone_stale else th(2))
                if not for_record and not cone_stale:
                    cv2.putText(fr, f"{k['conf']:.2f}", (p1[0], max(px(12), p1[1] - px(4))), cv2.FONT_HERSHEY_SIMPLEX, fs(0.5), color, th(1))
            banner_color = {"NG": (0, 0, 255), "ARMED": (0, 165, 255), "DEPARTING": (255, 0, 255)}.get(
                cone_overlay["state"], (0, 255, 0))
            hud_text(f"CONE_NG #{cone_overlay['session']} {cone_overlay['state']} ({cone_overlay['stage']})",
                     (px(10), h_frame - px(12)), banner_color, 0.6)

        early_handler = self.handlers.get(EARLY_DEPART_EVENT)
        if early_handler is not None:
            # 작업중 트럭출발: 감시(PLC) 상태와 기준 YT_HEADER·컨테이너·샤시 띠, 지금 이동
            early_depart_draw(fr, early_handler.overlay, w_frame, h_frame, px, th, fs, hud_text, for_record)

        hud_y = px(20)
        hud_text(f"CAM {self.cam_id}", (px(10), hud_y), (0, 255, 255), 0.55)
        hud_y += px(24)
        if not for_record:
            # AI FPS가 목표(10) 이상이면 초록, 미만이면 빨강
            fps_color = (0, 255, 0) if self.current_fps >= 10.0 else (0, 0, 255)
            hud_text(f"AI FPS: {self.current_fps:.1f}", (px(10), hud_y), fps_color, 0.55)
            hud_y += px(24)


        if self.yt_monitor is not None:
            # 화면에 그린 감시 중 YT 수(물체가 보이는 것만, 위 yt_overlay_units와 같은 기준, 12/10)
            armed = len(yt_overlay_units(self.yt_monitor.snapshot, t_topdown)["units"])
            hud_text(f"YT DISCHARGE: {armed}", (px(10), hud_y),
                     (0, 255, 0) if armed else (0, 200, 255), 0.5)
            hud_y += px(24)

        crane = PLC_CPS_LATEST["crane"]
        if for_record and crane is not None and any(evt in PLC_HUD_EVENTS for evt in self.events):
            # 크레인 상태와 PLC 값(12/03 사용자 요청: 녹화 영상에만, 화면에는 안 그림). 글꼴이 한글을 못 그려 영어로 씁니다.
            # 주황 = HDS·헤드압착을 켜는 상태(3단계에서 판정에 씀), 회색 = 모름
            text = f"CRANE {crane['state']}"
            text += f" lane {crane['lane']}" if crane["lane"] else ""
            text += f" #{crane['lock_id']} {LOCK_KIND_EN.get(crane['lock_kind'], '')}" if crane["lock_kind"] else ""
            text += " GANTRY" if crane["gantry_moving"] else ""
            state = crane["state"]
            hud_text(text, (px(10), hud_y), (160, 160, 160) if state == CraneState.UNKNOWN else (0, 165, 255)
                     if state in CraneState.HDS_ZONE | CraneState.HEAD_CRUSH else (0, 255, 0), 0.5)
            hud_y += px(22)
            now_plc = plc_cps_now()
            plc = now_plc["plc"]
            if plc is not None:
                size = "TWIN" if plc["spreader_twinMode"] or plc["spreader_length"] == 400 else f"{plc['spreader_length']}ft"
                text = (f"PLC T={plc['trolley_pos']} H={plc['hoist_pos']} LOCK {'Y' if plc['spreader_twistLock'] else 'N'}"
                        f" PIN {'Y' if plc['spreader_landPin'] else 'N'} {size}")
            else:
                why = now_plc["why"].get("plc", "")
                text = "PLC -- " + next((en for key, en in (("use_for_events", "OFF"), ("새 값", "NO DATA"),
                                                             ("안 바뀜", "STALE"), ("값 이상", "BAD")) if key in why), "N/A")
            hud_text(text, (px(10), hud_y), (255, 255, 255) if plc is not None else (160, 160, 160), 0.45)
            hud_y += px(22)

        if not for_record:
            # 이 카메라의 스피커(SIP)·캐빈실(CPS, 이 카메라 이벤트) 알람 상태: 요청(노랑) → 성공(초록)/실패(빨강), SPEAKER_HUD_SEC 동안
            site = SITE_SOUND_BY_CAM.get(str(self.cam_id))
            now = time.monotonic()
            for key in ([("sip", site[0])] if site else []) + [("cps", evt) for evt in self.events]:
                text, state, at = SPEAKER_HUD.get(key, (None, None, 0.0))
                if text and now - at <= SPEAKER_HUD_SEC:
                    hud_text(text, (px(10), hud_y), {"wait": (0, 255, 255), "ok": (0, 255, 0)}.get(state, (0, 0, 255)), 0.45)
                    hud_y += px(20)

        active_alarms = set(alarms.values())

        y_pos = px(20)
        for evt in self.events:
            display_name = EVENT_REGISTRY[evt].gui_name if evt in EVENT_REGISTRY else evt.upper()
            color = (0, 0, 255) if evt in active_alarms else (0, 255, 0)
            prefix = "[!] " if evt in active_alarms else " -  "
            api_type = receiver_event_type(evt, ((self.conf.get("event_config") or {}).get(evt) or {}).get("api_event_type"))
            if (self.receiver_event_status.get(evt, True) is False or not receiver_send_enabled(self.cam_id)
                    or receiver_event_off_hours(self.cam_id, evt, datetime.datetime.now(pytz.timezone("Asia/Seoul")))):
                # 설정에서 관제 전송을 끈 이벤트(cameras.json receiver_event_status false·지금이 receiver_event_off_hours
                # 시간대, system_config.json receiver.enabled false·cctv_ids에 없는 카메라): 관제 전송만 꺼짐(판정은 계속).
                color, prefix = (160, 160, 160), "[API OFF] "
            elif receiver_alarm_off(api_type):
                # 관제 activeSettings false: 현장 알람(스피커·캐빈)만 꺼짐(판정·관제 전송은 계속).
                color, prefix = (0, 165, 255), "[ALARM OFF] "
            hud_text(f"{prefix}{display_name}", (w_frame - px(10), y_pos), color, 0.5, align_right=True)
            y_pos += px(24)

        return fr


# ============================================================================
# § [18/20] wizard — 설정 마법사  (나중 파일: port_cctv/wizard.py)
# § 담은 것: 터미널 입력 보호, ROI 그리기, 카메라·묶음·관제 주소 마법사
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader, events_base, cone_ng, early_depart, yt, seaside, ppe, registry, camera)만
# ============================================================================
def _flush_terminal_input():
    """원격 터미널에서 다음 질문으로 넘어온 잔여 키 입력을 비웁니다."""
    try:
        if not sys.stdin or not sys.stdin.isatty():
            return
        import termios
        termios.tcflush(sys.stdin, termios.TCIFLUSH)
    except Exception as e:
        logger.debug(f"터미널 입력 버퍼 정리 실패: {e}")

def _flush_cv2_key_buffer(duration_sec=0.10):
    """OpenCV 창에 남은 Enter/ESC 키 이벤트가 다음 단계로 넘어가지 않게 비웁니다."""
    end_time = time.time() + max(0.0, float(duration_sec))
    while time.time() < end_time:
        try:
            cv2.waitKey(1)
        except Exception:
            break
        time.sleep(0.01)

def guard_interactive_input():
    # RDP/VNC/SSH 환경에서는 키 입력이 늦게 도착해 다음 input/ROI 창에 들어가는 경우가 있습니다.
    # 짧게 기다린 뒤 OpenCV 키 큐와 터미널 입력 큐를 비워 연속 Enter 오입력을 줄입니다.
    guard_sec = max(0.0, float(SYS_CFG["INTERACTIVE_INPUT_GUARD_SEC"]))
    if guard_sec > 0:
        time.sleep(guard_sec)
    _flush_cv2_key_buffer(min(0.15, guard_sec if guard_sec > 0 else 0.10))
    _flush_terminal_input()

def guarded_input(prompt):
    guard_interactive_input()
    return input(prompt)

def capture_snapshot(url):
    """설정 마법사용 스냅샷 캡처"""
    try:
        cap = cv2.VideoCapture(sanitize_camera_url(url), cv2.CAP_FFMPEG)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if not cap.isOpened():
            return None
        ret, frame = cap.read()
        cap.release()
        return frame if ret else None
    except Exception as e:
        logger.error(f"스냅샷 캡처 실패: {e}")
        return None

def get_roi_points_scaled(frame, title, required=False):
    """마우스 클릭으로 다각형 ROI(관심 영역)를 받습니다."""
    pts = []
    orig_h, orig_w = frame.shape[:2]
    scale = 960 / orig_w
    disp_h = int(orig_h * scale)
    disp_frame = cv2.resize(frame, (960, disp_h))

    guard_interactive_input()

    cv2.namedWindow(title)
    def mouse_cb(e, x, y, f, p):
        if e == cv2.EVENT_LBUTTONDOWN:
            pts.append([int(x / scale), int(y / scale)])

    cv2.setMouseCallback(title, mouse_cb)

    if required:
        logger.info(f"'{title}' 설정 - 경계를 따라 3개 이상의 점을 클릭하십시오. (Enter: 완료, ESC: 이 카메라 설정 취소)")
    else:
        logger.info(f"'{title}' 설정 - 화면을 클릭하여 점을 찍으십시오. (전체 화면 적용 시 그냥 Enter 또는 ESC)")

    while True:
        temp = disp_frame.copy()
        dp = [[int(p[0] * scale), int(p[1] * scale)] for p in pts]

        if len(dp) > 0:
            cv2.polylines(temp, [np.array(dp, np.int32)], True, (0, 255, 0), 2)

        cv2.imshow(title, temp)
        k = cv2.waitKey(1)
        if k == 13: # Enter
            if required and polygon_contour(pts) is None:
                logger.warning("면적이 있는 다각형이 필요합니다. 점을 추가하거나 ESC로 취소하십시오.")
                continue
            break
        if k == 27: # ESC
            pts = []
            break

    cv2.destroyWindow(title)
    guard_interactive_input()
    return normalize_roi_points(pts, orig_w, orig_h)

def get_numbered_points(frame, title, count):
    """번호를 붙여 보여 주며 점 count개를 클릭받습니다(Backspace 마지막 점 지우기, Enter 완료, ESC 취소).
    반환 정규화 점 목록(취소하면 None)."""
    pts = []
    orig_h, orig_w = frame.shape[:2]
    scale = 960 / orig_w
    disp_frame = cv2.resize(frame, (960, int(orig_h * scale)))
    guard_interactive_input()
    cv2.namedWindow(title)

    def mouse_cb(e, x, y, f, p):
        if e == cv2.EVENT_LBUTTONDOWN and len(pts) < count:
            pts.append([int(x / scale), int(y / scale)])

    cv2.setMouseCallback(title, mouse_cb)
    while True:
        temp = disp_frame.copy()
        for i, (x, y) in enumerate(pts):
            pt = (int(x * scale), int(y * scale))
            cv2.circle(temp, pt, 5, (0, 0, 255), -1)
            cv2.putText(temp, str(i + 1), (pt[0] + 7, pt[1] - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 3)
            cv2.putText(temp, str(i + 1), (pt[0] + 7, pt[1] - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 1)
        if len(pts) >= 2:
            cv2.line(temp, (int(pts[0][0] * scale), int(pts[0][1] * scale)),
                     (int(pts[1][0] * scale), int(pts[1][1] * scale)), (255, 0, 0), 2)
        cv2.imshow(title, temp)
        k = cv2.waitKey(1)
        if k == 13:
            if len(pts) < count:
                logger.warning(f"점 {count}개가 필요합니다(지금 {len(pts)}개).")
                continue
            break
        if k == 8 and pts:
            pts.pop()
        if k == 27:
            pts = None
            break
    cv2.destroyWindow(title)
    guard_interactive_input()
    return None if pts is None else normalize_roi_points(pts, orig_w, orig_h)


def run_wizard_seaside_setup(frame, ip, old_cfg=None):
    """해측 추락 방지 카메라 설정(거리 측정 없음): 사람 위치 기준을 고르고 위험 구역과 크레인 구조물 제외 구역을 그립니다.
    반환 cameras.json event_config.seaside_person 값(취소하면 None). 사람 위치는 비스듬히 보면 박스 아래(b),
    바로 위에서 내려다보면 박스 가운데(c)로 잽니다."""
    old_cfg = {k: v for k, v in (old_cfg or {}).items() if k not in SEASIDE_OLD_KEYS}
    if old_cfg.get("zone_norm") and guarded_input(
            f"[{ip}] 기존 해측 설정(위험 구역)을 그대로 쓸까요? [Y/n]: ").strip().lower() != 'n':
        return old_cfg
    foot = "center" if guarded_input(f"[{ip}] 사람 위치: 박스 아래 b(비스듬히 볼 때, 기본) / 박스 가운데 c(바로 위에서 볼 때): "
                                     ).strip().lower() == 'c' else "bottom"
    zone = get_roi_points_scaled(frame, f"Seaside danger zone - CAM: {ip}", required=True)
    if polygon_contour(zone) is None:
        return None
    excludes = [p for p in (old_cfg.get("exclude_polys_norm") or []) if len(p) >= 3]
    ans = guarded_input(f"[{ip}] 크레인 구조물 제외 구역 (기존 {len(excludes)}개) 그대로 엔터 / 새로 그리기 y / 모두 지우기 0: ").strip().lower()
    if ans == '0':
        excludes = []
    elif ans == 'y':
        excludes = []
        while True:
            poly = get_roi_points_scaled(frame, f"Seaside exclude {len(excludes) + 1} - CAM: {ip}")
            if polygon_contour(poly) is not None:
                excludes.append(poly)
            if guarded_input("   제외 구역을 더 그릴까요? [y/N]: ").strip().lower() != 'y':
                break
    return {"foot": foot, "zone_norm": zone, "exclude_polys_norm": excludes}


def run_wizard_batch_mode(rtsp_list, existing_configs=None):
    logger.info("=== 설정 마법사 시작 ===")
    # 기존 설정을 복사해 둡니다. 마법사에서 고르지 않은 카메라는 그대로 두고, 다시 정한 카메라만 새로 씁니다.
    configs = existing_configs.copy() if existing_configs else {}

    for i in range(0, len(rtsp_list), BATCH_SIZE):
        batch = rtsp_list[i : i + BATCH_SIZE]

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            frames = list(executor.map(capture_snapshot, batch))

        display = []
        for frm in frames:
            if frm is None:
                blk = np.zeros((360, 640, 3), dtype=np.uint8)
                cv2.putText(blk, "Conn Fail", (50, 180), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 1)
                display.append(blk)
            else:
                display.append(frm)

        mosaic = create_mosaic_image(display)
        cols = max(1, math.ceil(math.sqrt(len(display))))
        rows = max(1, math.ceil(len(display) / cols))
        cw = SCREEN_WIDTH // cols
        ch = SCREEN_HEIGHT // rows

        for idx in range(len(display)):
            r, c = divmod(idx, cols)
            cx, cy = c * cw, r * ch
            cv2.rectangle(mosaic, (cx, cy), (cx + 50, cy + 50), (255, 255, 255), -1)

            # 배치 안 번호가 아니라 CSV 전체 기준 번호
            abs_cam_id = i + idx + 1
            cv2.putText(mosaic, str(abs_cam_id), (cx + 10, cy + 40), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 1)

        cv2.imshow("Select Cameras", mosaic)
        cv2.waitKey(1)

        # 입력 안내도 CSV 전체 기준 번호
        example_ids = f"{i+1},{i+2}" if len(batch) > 1 else f"{i+1}"
        sel = guarded_input(f">> [Batch {i//BATCH_SIZE + 1}] 설정할 카메라 번호 (예: {example_ids} / 건너뛰기: 엔터): ").strip()
        if not sel:
            continue

        try:
            nums = [int(s.strip()) for s in sel.split(',')]
            for n in nums:
                # 입력한 CSV 기준 번호를 이 배치 안 위치로 바꿉니다.
                local_idx = n - i - 1
                if 0 <= local_idx < len(batch) and frames[local_idx] is not None:
                    url = batch[local_idx]
                    ip = extract_ip(url)

                    menu = list(WIZARD_EVENT_MENU.items())
                    print(f"[{ip}] " + " ".join(f"{n}.{label}" for n, (_, label) in enumerate(menu, 1)))
                    evts = guarded_input(f"[{ip}] 이벤트 선택 (예: 1,2): ")
                    selected_events = {s.strip() for s in evts.split(',') if s.strip()}
                    events = [name for n, (name, _) in enumerate(menu, 1) if str(n) in selected_events]

                    roi_p = []

                    if YT_HEAD_CRUSH_EVENT in events:
                        # YT 작업 차선 ROI(초록, 선택): 있으면 그 안의 YT만 감시하고, 없으면 화면 전체를 감시합니다.
                        if guarded_input("YT 작업 차선 ROI(초록)를 설정하시겠습니까? (없으면 화면 전체 감시) [y/N]: ").strip().lower() == 'y':
                            roi_p = get_roi_points_scaled(frames[local_idx], f"YT Work Lane (green) - CAM: {ip}")
                    elif not events or NO_HELMET_EVENT in events or NO_VEST_EVENT in events:
                        # 안전모·조끼: ROI가 있으면 발과 머리가 그 안인 사람만 봄(없으면 화면 전체). 이벤트 없는 카메라(언더 실빔 등)는
                        # 화면(노랑)·관제 ROI 사진에만 씀(12/12 사용자)
                        what = "안전모·조끼는 이 안의 사람만 판정, 없으면 화면 전체" if events else "화면 표시용, 판정 없음"
                        if guarded_input(f"ROI(노랑)를 설정하시겠습니까? ({what}) [y/N]: ").strip().lower() == 'y':
                            roi_p = get_roi_points_scaled(frames[local_idx], f"ROI (yellow) - CAM: {ip}")
                    # 콘 미제거 출차는 ROI 없이 화면 전체에서 컨테이너·콘을 찾습니다.
                    # YT 위험구역(5번, 노랑)은 그리지 않습니다. 감시가 시작되면 빈 샤시로 자동으로 만듭니다.
                    old_conf = configs.get(ip) or {}
                    seaside_cfg = None
                    if SEASIDE_PERSON_EVENT in events:
                        # 해측: 안벽 끝선·바다 쪽 점·위험 구역을 그립니다(거리 측정 없음). 취소하면 기존 설정 유지.
                        old_seaside = ((configs.get(ip) or {}).get("event_config") or {}).get(SEASIDE_PERSON_EVENT)
                        seaside_cfg = run_wizard_seaside_setup(frames[local_idx], ip, old_seaside)
                        if seaside_cfg is None:
                            logger.info(f"[CAM:{ip}] 해측 설정을 취소했습니다. 기존 설정을 유지합니다.")
                            continue

                    # 다시 정한 카메라는 예전 설정 위에 덧쓰지 않고 새로 씁니다.
                    # 관제 전송 켜짐·꺼짐(receiver_event_status, 사람이 적는 값)은 새로 고른 이벤트 것만 남깁니다.
                    old_status = (configs.get(ip) or {}).get("receiver_event_status")
                    configs[ip] = {
                        "url": url,
                        "events": events,
                        "roi_poly_norm": roi_p,
                        "roi_lines_norm": []
                    }
                    event_cfg = {}
                    if seaside_cfg is not None:
                        event_cfg[SEASIDE_PERSON_EVENT] = seaside_cfg
                    old_early = (old_conf.get("event_config") or {}).get(EARLY_DEPART_EVENT)
                    if EARLY_DEPART_EVENT in events and old_early:
                        # 작업중 트럭출발 카메라별 설정(사람이 적은 값)은 다시 정해도 그대로 둡니다.
                        event_cfg[EARLY_DEPART_EVENT] = old_early
                    for name in (NO_HELMET_EVENT, NO_VEST_EVENT):
                        # 안전모·조끼 카메라별 설정(조끼 cross_cam_maps·vest_infer_interval_sec 등 사람이 적은 값)도 그대로 둡니다.
                        old_ppe = (old_conf.get("event_config") or {}).get(name)
                        if name in events and old_ppe:
                            event_cfg[name] = old_ppe
                    if event_cfg:
                        configs[ip]["event_config"] = event_cfg
                    if isinstance(old_status, dict):
                        kept_status = {name: on for name, on in old_status.items() if name in events}
                        if kept_status:
                            configs[ip]["receiver_event_status"] = kept_status
                    # 관제 전송 꺼짐 시간대(receiver_event_off_hours): 기본값이 있는 이벤트를 고르면 그 값을 적고, 전에 적어 둔
                    # 값은 그대로 둡니다.
                    off_hours = wizard_receiver_off_hours(events, old_conf.get("receiver_event_off_hours"))
                    # 현장 스피커 방송(speaker_enable·ip_speaker·sound): 방송하는 이벤트 카메라에 묻지 않고
                    # false·"none"·"none"으로 적어 둡니다(사람이 나중에 채움).
                    configs[ip].update(wizard_site_sound(events, old_conf))
                    if off_hours:
                        configs[ip]["receiver_event_off_hours"] = off_hours
                        print(f"[{ip}] 관제 전송 꺼짐 시간대: "
                              + ", ".join(f"{name} {'~'.join(map(str, hours))}" for name, hours in off_hours.items())
                              + " (이 시간대에는 판정만 하고 관제로 보내지 않습니다. cameras.json receiver_event_off_hours에서 고칩니다)")
        except Exception as e:
            logger.error(f"마법사 설정 중 오류 발생: {e}")

    cv2.destroyWindow("Select Cameras")
    return configs


# 마법사 이벤트 메뉴(번호 = 순서): {이벤트: 표시 이름}. 안전모·조끼 카메라 묶음은 system_config.json
# event_config.no_helmet.groups와 no_vest.groups(PpeGroup, 이벤트마다 따로 읽음)에 같은 묶음을 손으로 적습니다.
WIZARD_EVENT_MENU = {CONE_NG_EVENT: "콘 미제거 출차", YT_HEAD_CRUSH_EVENT: "YT 헤드압착", YT_ZONE_PERSON_EVENT: "YT 위험구역 사람 진입",
                     SEASIDE_PERSON_EVENT: "해측 추락 방지", EARLY_DEPART_EVENT: "작업중 트럭출발 감지",
                     NO_HELMET_EVENT: "안전모 미착용", NO_VEST_EVENT: "안전조끼 미착용"}

# 카메라 여러 대를 한 묶음(크레인 하나)으로 판정하는 이벤트: {이벤트: (마법사 표시 이름, 묶음 영상 칸 수)}.
# 묶음은 event_config.<이벤트>.groups {"묶음 이름": [카메라 키(IP), ...]}에 저장합니다. 다른 이벤트는 카메라마다 판정합니다.
GROUP_EVENTS = {CONE_NG_EVENT: ("콘 미제거 출차", 4), SEASIDE_PERSON_EVENT: ("해측 추락 방지", 4),
                EARLY_DEPART_EVENT: ("작업중 트럭출발 감지", 4)}


def save_event_groups(event_name, groups):
    """event_config.<이벤트>.groups를 실행 중 설정(SYS_CFG)과 system_config.json에 함께 씁니다."""
    SYS_CFG["event_config"][event_name]["groups"] = groups
    try:
        with open(CONFIG_COMMON_FILE, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        cfg.setdefault("event_config", {}).setdefault(event_name, {})["groups"] = groups
        with open(CONFIG_COMMON_FILE, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, indent=4, ensure_ascii=False)
    except Exception as e:
        logger.error(f"system_config.json에 묶음 저장 실패({event_name}): {e}")


def wizard_receiver_url():
    """마법사 첫 단계: PCTC 관제 receiver 주소를 정해 실행 중 설정(SYS_CFG)과 system_config.json에 씁니다.
    기본값은 지금 주소(현장에서 바꾼 주소를 지키려고)이고, 예전 설정에 남은 현장 고르기 값(receiver.site)은 지웁니다."""
    default_url = str(SYS_CFG["receiver"]["base_url"] or "").strip() or RECEIVER_DEFAULT_URL
    while True:
        url = guarded_input(f">> PCTC 관제 주소 [엔터={default_url}]: ").strip() or default_url
        if url.startswith(("http://", "https://")):
            break
        print("   http:// 또는 https://로 시작하는 주소를 넣으세요.")
    SYS_CFG["receiver"]["base_url"] = url
    SYS_CFG["receiver"].pop("site", None)
    try:
        with open(CONFIG_COMMON_FILE, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        receiver = cfg.setdefault("receiver", {})
        receiver["base_url"] = url
        receiver.pop("site", None)
        with open(CONFIG_COMMON_FILE, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, indent=4, ensure_ascii=False)
    except Exception as e:
        logger.error(f"system_config.json에 관제 주소 저장 실패: {e}")
    logger.info(f"[RECEIVER] base_url={url}")


def run_wizard_groups(rtsp_list, configs):
    """마법사 마지막 단계: 묶음 이벤트(GROUP_EVENTS)를 고른 카메라가 2대 이상이면 묶음을 정합니다.
    번호는 마법사·관제(cctvId)와 같은 cameras.csv 순서 번호입니다. 기본값은 지금 묶음, 없으면 전부를 크레인 하나로."""
    crane = str(SYS_CFG.get("crane_id") or "").strip() or "crane1"
    for event_name, (label, tiles) in GROUP_EVENTS.items():
        cams = {i + 1: extract_ip(url) for i, url in enumerate(rtsp_list)
                if event_name in ((configs.get(extract_ip(url)) or {}).get("events") or [])}
        if len(cams) < 2:
            continue
        num_of = {ip: n for n, ip in cams.items()}
        current = [[num_of[k] for k in members if k in num_of]
                   for members in (SYS_CFG["event_config"][event_name].get("groups") or {}).values()]
        current = [g for g in current if len(g) >= 2] or [sorted(cams)]
        show = lambda gs: "; ".join(",".join(map(str, g)) for g in gs)
        print(f"\n[{label}] 카메라 " + ", ".join(f"{n}({ip})" for n, ip in sorted(cams.items())))
        print(f"   한 묶음 = 크레인 하나(같은 작업을 함께 판정). 묶음 영상은 앞 {tiles}대를 적은 순서대로 칸에 넣습니다.")
        while True:
            ans = guarded_input(f">> 묶음 [{show(current)}] 그대로면 엔터 / 다시 정하려면 번호 "
                                f"(예: 1,2,3,4  여러 묶음 1,2;3,4  묶지 않음 0): ").strip()
            if not ans:
                chosen = current
            elif ans == "0":
                chosen = []
            else:
                try:
                    chosen = [[int(s) for s in part.split(',') if s.strip()] for part in ans.split(';') if part.strip()]
                except ValueError:
                    print("   숫자와 , ; 만 적어 주세요.")
                    continue
                flat = [n for g in chosen for n in g]
                if any(n not in cams for n in flat) or len(flat) != len(set(flat)) or any(len(g) < 2 for g in chosen):
                    print(f"   {sorted(cams)} 중에서, 한 번씩만, 묶음마다 2대 이상 적어 주세요.")
                    continue
            break
        names = [crane] if len(chosen) == 1 else [f"{crane}_{k + 1}" for k in range(len(chosen))]
        groups = {name: [cams[n] for n in g] for name, g in zip(names, chosen)}
        save_event_groups(event_name, groups)
        logger.info(f"[WIZARD] {label} 묶음: " + (", ".join(f"{name}={g}" for name, g in zip(names, chosen)) or "없음"))
        for g in chosen:
            if len(g) > tiles:
                logger.warning(f"[WIZARD] {label} 묶음 {g}: 판정은 모두 함께 하지만 묶음 영상에는 앞 {tiles}대만 들어갑니다.")


# ============================================================================
# § [19/20] health — 관제 헬스체크  (나중 파일: port_cctv/health.py)
# § 담은 것: 온도·NPU 사용률, ROI 사진 전송, HealthCheckDaemon(헬스 보내기·관제 설정 받아 반영)
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader, events_base, cone_ng, early_depart, yt, seaside, ppe, registry, camera, wizard)만
# ============================================================================
def create_roi_snapshot(cam, frame):
    """현재 카메라 프레임에 ROI와 설정된 이벤트 명만 그립니다(줄인 사진에도 맞게 정규화 좌표로 그림)."""
    # 보정(rectify)을 켠 카메라도 ROI 사진(/roi/img)과 관제가 주는 roiSettings는 원본 화면 좌표로 둡니다(1·2단계 모두).
    # 관제가 보정 화면 좌표로 ROI를 그리게 되면 여기와 roiSettings 받는 곳에서 H_f(rectify_matrix)로 바꿔야 합니다.
    img = frame.copy()

    # 1. ROI Polygon 그리기(해측 카메라는 위험 구역)
    poly = denormalize_roi_points(control_roi_poly_norm(cam.conf), img.shape[1], img.shape[0])
    if len(poly) > 2:
        cv2.polylines(img, [np.array(poly, np.int32)], True, (0, 255, 255), 2)

    # 2. ROI Line 그리기(두 점이 선 하나)
    lines = denormalize_roi_points(cam.roi_lines_norm, img.shape[1], img.shape[0])
    for p1, p2 in zip(lines[0::2], lines[1::2]):
        cv2.line(img, tuple(p1), tuple(p2), (0, 0, 255), 2)

    # 3. 설정된 이벤트 명 좌측 상단에 표시
    y_pos = 30
    for evt in cam.events:
        display_name = EVENT_REGISTRY[evt].gui_name if evt in EVENT_REGISTRY else evt.upper()
        cv2.putText(img, f"Event: {display_name}", (20, y_pos), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 1)
        y_pos += 30

    return img

def _send_roi_snapshot_task(cam_id, crane_id, img, roi_info_str, w, h, send_type="hourly"):
    """관제 서버로 ROI 스냅샷을 백그라운드에서 전송합니다."""
    if not receiver_send_enabled(cam_id):
        return False
    url = receiver_url("roi_snapshot")
    if not url:
        return False
    send_label = {
        "roi_refresh": "ROI 설정반영 스냅샷",
        "startup": "시작 ROI 스냅샷",
        "hourly": "1시간 정기 ROI 스냅샷",
    }.get(str(send_type), f"ROI 스냅샷({send_type})")
    try:
        # 이미지를 메모리 상에서 JPEG 바이너리로 인코딩
        ok, img_encoded = cv2.imencode('.jpg', img)
        if not ok:
            raise ValueError('ROI JPEG encoding failed')

        data = {
            "craneId": str(crane_id),
            "cctvId": int(cam_id),
            "imageWidth": int(w),
            "imageHeight": int(h),
            "cctvServerId": str(SYS_CFG["cctv_server_id"]),
            "isReqRoiSetup": False,
            "roiInfo": roi_info_str
        }

        files = {
            "image": (f"snapshot_cam{cam_id}.jpg", img_encoded.tobytes(), "image/jpeg")
        }

        resp = requests.post(url, data=data, files=files, verify=SYS_CFG["roi_snapshot"]["verify_tls"],
                             timeout=SYS_CFG["roi_snapshot"]["timeout_sec"])

        if receiver_response_ok(resp):
            logger.info(f" [ROI Snapshot][{send_label}] CAM:{cam_id} 전송 성공")
            return True
        else:
            logger.error(
                f" [ROI Snapshot][{send_label}] CAM:{cam_id} API 에러 "
                f"({resp.status_code}): {resp.text}"
            )
    except Exception as e:
        logger.error(f" [ROI Snapshot][{send_label}] CAM:{cam_id} 전송 실패: {e}")
    return False

def get_system_temperature():
    """OS 환경(Linux, Edge Device 등)에 맞게 시스템 온도를 안전하게 수집합니다."""
    try:
        # 1차 시도: psutil 센서. CPU 센서(coretemp 등)를 먼저 읽습니다. 메인보드 ACPI 센서(acpitz)는 값이 고정인
        # 장비가 있어(단말기 .54는 늘 27.8°C, 실제 CPU는 약 58°C) CPU 센서가 없을 때만 씁니다.
        if hasattr(psutil, "sensors_temperatures"):
            temps = psutil.sensors_temperatures() or {}
            for name in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "cpu-thermal", "soc_thermal"):
                entries = temps.get(name) or []
                package = [e for e in entries if str(e.label or "").lower().startswith(("package", "tctl", "tdie"))]
                if package or entries:
                    return float((package or entries)[0].current)
            for name, entries in temps.items():
                for entry in entries:
                    return float(entry.current)

        # 2차 시도: 리눅스/엣지 단말(Jetson, Raspberry Pi 등)의 하드웨어 파일 직접 참조
        temp_path = "/sys/class/thermal/thermal_zone0/temp"
        if os.path.exists(temp_path):
            with open(temp_path, "r") as f:
                return float(f.read().strip()) / 1000.0
    except Exception as e:
        logger.debug(f"온도 센서 읽기 실패 (해당 OS 미지원): {e}")

    return 0.0 # 센서가 없는 PC 환경 등의 폴백(Fallback)

def get_npu_temperature():
    """dxrt-cli 명령어를 통해 DeepX NPU의 최대 온도를 파싱하여 반환합니다."""
    if not HAS_DX_ENGINE:
        return 0.0
    try:
        # 터미널 명령어 실행 (응답 지연 방지를 위해 2초 타임아웃)
        output = subprocess.check_output(["dxrt-cli", "-s"], stderr=subprocess.DEVNULL, text=True, timeout=2)
        # 정규식으로 "temperature XX'C" 패턴을 모두 검색
        temps = re.findall(r"temperature\s+(\d+)'C", output)
        if temps:
            return float(max(int(t) for t in temps))
    except Exception:
        pass
    return 0.0

def get_npu_usage():
    """NPU 코어별 사용률(%) 목록과 NPU 메모리(사용 GiB, 전체 GiB, 사용 %)를 돌려줍니다. 못 읽으면 ([], None).
    dxrt-cli와 파이썬 API에는 이 값이 없어서, dxtop을 가상 터미널(script)로 2초 띄워 받은 화면에서 읽습니다(약 4초)."""
    if not HAS_DX_ENGINE or shutil.which("dxtop") is None or shutil.which("script") is None:
        return [], None
    path = f"/tmp/dxtop_status_{os.getpid()}.txt"
    try:
        subprocess.run(["timeout", "2", "script", "-qfc", "dxtop", path], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       env=dict(os.environ, TERM="xterm"), timeout=10)
        with open(path, "rb") as f:
            text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|\x1b[=>]", "", f.read().decode("utf-8", "ignore"))
    except Exception:
        return [], None
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    util = [float(v) for v in re.findall(r"Util:\s*([0-9.]+)%", text)[-3:]]  # 마지막 화면의 코어 3개
    mem = re.findall(r"([0-9.]+) ([KMG]iB) / ([0-9.]+) GiB \(([0-9.]+)%\)", text)
    if not mem:
        return util, None
    used, unit, total, pct = mem[-1]
    used_gib = float(used) * {"KiB": 1 / 1048576, "MiB": 1 / 1024, "GiB": 1.0}[unit]
    return util, (used_gib, float(total), float(pct))


class HealthCheckDaemon(PeriodicWorker):
    def __init__(self, crane_id, version, interval_sec, cams, config_file=CONFIG_CAMERAS_FILE):
        self.crane_id = crane_id
        self.version = version
        self.interval = max(1, int(interval_sec))
        self.url = receiver_url("health_check")
        self.cams = list(cams)
        self.config_file = config_file
        self._config_lock = threading.Lock()
        self._roi_snapshot_refresh_cctv_ids = set()
        self._roi_snapshot_refresh_lock = threading.Lock()
        self._consecutive_failures = 0
        self.start()

    @staticmethod
    def _clean_cctv_ids(cctv_ids):
        return {str(cctv_id).strip() for cctv_id in (cctv_ids or []) if str(cctv_id or "").strip()}

    def request_roi_snapshot_refresh(self, cctv_ids=None, reason=""):
        ids = self._clean_cctv_ids(cctv_ids)
        if not ids:
            return False

        with self._roi_snapshot_refresh_lock:
            before = set(self._roi_snapshot_refresh_cctv_ids)
            self._roi_snapshot_refresh_cctv_ids.update(ids)
            pending = set(self._roi_snapshot_refresh_cctv_ids)

        logger.info(
            f"[Health Check] ROI snapshot refresh requested | "
            f"craneId={self.crane_id} cctvIds={','.join(sorted(ids))} "
            f"pending={','.join(sorted(pending))} reason={reason or 'unspecified'}"
        )
        return pending != before

    def get_roi_snapshot_refresh_cctv_ids(self):
        with self._roi_snapshot_refresh_lock:
            return set(self._roi_snapshot_refresh_cctv_ids)

    def clear_roi_snapshot_refresh(self, cctv_ids=None, reason=""):
        ids = self._clean_cctv_ids(cctv_ids)
        if not ids:
            return False

        with self._roi_snapshot_refresh_lock:
            before = set(self._roi_snapshot_refresh_cctv_ids)
            self._roi_snapshot_refresh_cctv_ids.difference_update(ids)
            cleared = before - set(self._roi_snapshot_refresh_cctv_ids)
            pending = set(self._roi_snapshot_refresh_cctv_ids)

        if cleared:
            logger.info(
                f"[Health Check] ROI snapshot refresh cleared | "
                f"craneId={self.crane_id} cctvIds={','.join(sorted(cleared))} "
                f"pending={','.join(sorted(pending)) or '-'} reason={reason or 'unspecified'}"
            )
            return True
        return False

    @staticmethod
    def _decode_jsonish(value):
        if isinstance(value, dict):
            return value
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return {}
            return json.loads(text)
        return value

    @staticmethod
    def _coerce_roi_norm_points(value):
        value = HealthCheckDaemon._decode_jsonish(value)
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError(f"ROI norm value must be a list, got {type(value).__name__}")

        points = []
        for point in value:
            if isinstance(point, dict):
                x = point.get("x")
                y = point.get("y")
            elif isinstance(point, (list, tuple)) and len(point) >= 2:
                x, y = point[0], point[1]
            else:
                raise ValueError(f"Invalid ROI point: {point!r}")
            points.append([round(float(x), 6), round(float(y), 6)])
        return points

    @classmethod
    def _extract_roi_norm_updates(cls, roi_json):
        payload = cls._decode_jsonish(roi_json)
        if not isinstance(payload, dict):
            return None

        candidates = [payload]
        for nested_key in ("roiInfo", "roi_info"):
            if nested_key not in payload:
                continue
            nested = cls._decode_jsonish(payload.get(nested_key))
            if isinstance(nested, dict):
                candidates.append(nested)

        for candidate in candidates:
            updates = {}
            if "roi_poly_norm" in candidate:
                updates["roi_poly_norm"] = cls._coerce_roi_norm_points(candidate.get("roi_poly_norm"))
            if "roi_lines_norm" in candidate:
                updates["roi_lines_norm"] = cls._coerce_roi_norm_points(candidate.get("roi_lines_norm"))
            if updates:
                return updates
        return None

    def _find_camera_by_cctv_id(self, cctv_id):
        cctv_text = str(cctv_id or "").strip()
        if not cctv_text:
            return None

        for cam in self.cams:
            if cctv_text in (str(cam.cam_id), str(cam.ip)):
                return cam
        return None

    def _apply_roi_settings_from_response(self, response_payload):
        if not isinstance(response_payload, dict):
            return []

        data = response_payload.get("data")
        if not isinstance(data, dict):
            return []

        # 보정(rectify)을 켠 카메라도 roiSettings는 원본 화면 좌표로 받습니다(create_roi_snapshot 주석).
        roi_settings = data.get("roiSettings")
        if not roi_settings:
            return []
        if not isinstance(roi_settings, list):
            logger.warning(f"[Health Check] roiSettings ignored because it is not a list: {type(roi_settings).__name__}")
            return []

        handled_cctv_ids = []
        changed = False
        runtime_updates = []

        with self._config_lock:
            try:
                if os.path.exists(self.config_file):
                    with open(self.config_file, "r", encoding="utf-8") as f:
                        camera_configs = json.load(f)
                else:
                    camera_configs = {}
            except Exception as e:
                logger.error(f"[Health Check] failed to load cameras config for ROI update: {e}")
                return []

            if not isinstance(camera_configs, dict):
                logger.error("[Health Check] cameras config is not an object; ROI update skipped")
                return []

            for item in roi_settings:
                if not isinstance(item, dict):
                    logger.warning(f"[Health Check] invalid roiSettings item ignored: {item!r}")
                    continue

                cam = self._find_camera_by_cctv_id(item.get("cctvId"))
                if cam is None or not receiver_camera_allowed(cam.cam_id):
                    logger.warning(f"[Health Check] ROI settings camera not found or excluded: cctvId={item.get('cctvId')!r}")
                    continue

                try:
                    roi_updates = self._extract_roi_norm_updates(item.get("roiJson"))
                except Exception as e:
                    logger.warning(
                        f"[Health Check] ROI settings parse failed: "
                        f"cctvId={item.get('cctvId')!r} error={e}"
                    )
                    continue

                if not roi_updates:
                    logger.info(
                        f"[Health Check] ROI settings has no norm keys; treated as initial setup: "
                        f"cctvId={item.get('cctvId')!r}"
                    )
                    continue

                disk_conf = camera_configs.get(cam.ip)
                new_conf = dict(cam.conf)
                if isinstance(disk_conf, dict):
                    new_conf.update(disk_conf)

                item_changed = False
                seaside = SEASIDE_PERSON_EVENT in (new_conf.get("events") or [])
                for key, value in roi_updates.items():
                    if seaside and key == "roi_poly_norm":
                        # 해측 카메라의 관제 ROI는 위험 구역(zone_norm)입니다. 3점이 안 되면 위험 구역이 없어져 판정이
                        # 멈추므로 받지 않고 단말 값을 둡니다.
                        if len(value) < 3:
                            logger.warning(f"[Health Check] 해측 위험 구역은 3점 이상이어야 해 받지 않습니다: "
                                           f"cctvId={item.get('cctvId')!r} points={len(value)}")
                            continue
                        event_cfg = dict(new_conf.get("event_config") or {})
                        seaside_cfg = dict(event_cfg.get(SEASIDE_PERSON_EVENT) or {})
                        if self._coerce_roi_norm_points(seaside_cfg.get("zone_norm")) != value:
                            seaside_cfg["zone_norm"] = value
                            event_cfg[SEASIDE_PERSON_EVENT] = seaside_cfg
                            new_conf["event_config"] = event_cfg
                            item_changed = True
                        continue
                    key_was_present = key in new_conf
                    old_value = new_conf.get(key)
                    try:
                        old_norm = self._coerce_roi_norm_points(old_value) if key_was_present else None
                    except Exception:
                        old_norm = old_value

                    if (not key_was_present) or old_norm != value:
                        new_conf[key] = value
                        item_changed = True

                if item_changed:
                    camera_configs[cam.ip] = new_conf
                    runtime_updates.append((cam, new_conf, roi_updates))
                    handled_cctv_ids.append(str(cam.cam_id))
                    changed = True
                else:
                    logger.info(
                        f"[Health Check] ROI settings unchanged; pending kept: "
                        f"cctvId={item.get('cctvId')!r} keys={','.join(sorted(roi_updates.keys()))}"
                    )

            if changed:
                try:
                    temp_path = f"{self.config_file}.tmp"
                    with open(temp_path, "w", encoding="utf-8") as f:
                        json.dump(camera_configs, f, indent=4, ensure_ascii=False)
                    os.replace(temp_path, self.config_file)
                except Exception as e:
                    logger.error(f"[Health Check] failed to write cameras config for ROI update: {e}")
                    return []

        for cam, new_conf, roi_updates in runtime_updates:
            try:
                cam.update_config(new_conf)
                logger.info(
                    f"[Health Check] ROI settings applied: "
                    f"cctvId={cam.cam_id} camera={cam.ip} keys={','.join(sorted(roi_updates.keys()))} "
                    f"poly={len(control_roi_poly_norm(new_conf))} "
                    f"lines={len(new_conf.get('roi_lines_norm', []) or [])}"
                )
            except Exception as e:
                logger.error(f"[Health Check] runtime ROI update failed: cctvId={cam.cam_id} error={e}")

        return handled_cctv_ids

    def build_event_status(self):
        statuses = {}
        for cam in self.cams:
            if not receiver_camera_allowed(cam.cam_id):
                continue
            with cam.lock:
                for name in cam.events:
                    config = deep_merge_dict(SYS_CFG["event_config"].get(name, {}),
                                             cam.conf.get("event_config", {}).get(name, {}))
                    try:
                        event_type = receiver_event_type(name, config.get("api_event_type"))
                    except (TypeError, ValueError):
                        continue
                    remote_name = RECEIVER_EVENT_NAMES.get(event_type)
                    if remote_name:
                        # 이벤트 설정 상태입니다. 현재 검출 유무와는 별개입니다.
                        enabled = name in cam.handlers and cam.receiver_event_status.get(name, True) is not False
                        statuses[remote_name] = statuses.get(remote_name, False) or enabled
        return [{"event_type": name, "event_status": enabled} for name, enabled in sorted(statuses.items())]

    @staticmethod
    def _apply_active_settings(payload):
        """응답의 activeSettings(이벤트별 관제 전송 켜짐)와 activeStreaming(이벤트 영상 전송)을 기억합니다.
        없거나 형식이 틀린 값은 건너뛰고 전 값을 둡니다. 바뀔 때만 로그를 남깁니다."""
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            return
        active = {item["eventType"]: item["eventStatus"] for item in (data.get("activeSettings") or [])
                  if isinstance(item, dict) and isinstance(item.get("eventType"), str)
                  and isinstance(item.get("eventStatus"), bool)}
        if any(RECEIVER_ACTIVE_SETTINGS.get(name) is not value for name, value in active.items()):
            RECEIVER_ACTIVE_SETTINGS.update(active)
            logger.info(f"[Health Check] 관제 이벤트 설정(activeSettings, false면 현장 알람만 끄고 관제 전송은 함): {active}")
        # 이벤트별 현장 방송 횟수 soundNum(0 이상 정수, 0 = 방송 안 함(12/11 사용자), 99 = 무한). 음수·숫자 아닌 값은 버리고 전 값(없으면 SITE_SOUND_REPEAT)
        sound_num = {item["eventType"]: item["soundNum"] for item in (data.get("activeSettings") or [])
                     if isinstance(item, dict) and isinstance(item.get("eventType"), str)
                     and isinstance(item.get("soundNum"), int) and not isinstance(item.get("soundNum"), bool) and item["soundNum"] >= 0}
        if any(RECEIVER_SOUND_NUM.get(name) != value for name, value in sound_num.items()):
            RECEIVER_SOUND_NUM.update(sound_num)
            logger.info(f"[Health Check] 관제 현장 방송 횟수(soundNum, 0 = 방송 안 함, 99 = {SITE_SOUND_MAX_SEC:g}초까지 반복): {sound_num}")
        # 이벤트별 현장 방송 크기 volume(1~100 정수, 12/23). 0·100 초과·숫자 아닌 값은 버리고 전 값(없으면 단말 site_sound_volume):
        # 틀린 값으로 안전 알람이 조용해지면 안 되고, 방송을 끄는 일은 soundNum 0과 eventStatus false가 맡습니다.
        volume = {item["eventType"]: item["volume"] for item in (data.get("activeSettings") or [])
                  if isinstance(item, dict) and isinstance(item.get("eventType"), str)
                  and isinstance(item.get("volume"), int) and not isinstance(item.get("volume"), bool) and 1 <= item["volume"] <= 100}
        if any(RECEIVER_SOUND_VOLUME.get(name) != value for name, value in volume.items()):
            RECEIVER_SOUND_VOLUME.update(volume)
            logger.info(f"[Health Check] 관제 현장 방송 크기(volume, 원래 음성의 %, 단말 site_sound_volume 대신 씀): {volume}")
        streaming = data.get("activeStreaming")
        if isinstance(streaming, bool) and streaming is not RECEIVER_ACTIVE_STREAMING["on"]:
            RECEIVER_ACTIVE_STREAMING["on"] = streaming
            logger.info(f"[Health Check] 관제 이벤트 영상 전송(activeStreaming): {streaming}")

    def post_health(self, data):
        if not self.url or not receiver_send_enabled():
            return None
        return requests.post(self.url, headers={"accept": "application/json"}, data=data, timeout=10,
                             verify=SYS_CFG["health_check"]["verify_tls"])

    def tick(self):
        # 1. 시스템 자원 및 하드웨어 정보 수집
        cpu = psutil.cpu_percent(interval=1.0)
        mem = psutil.virtual_memory().percent
        sys_temp = get_system_temperature()
        npu_temp = get_npu_temperature()
        npu_util, npu_mem = get_npu_usage()

        # 디스크 용량 수집
        disk_usage = shutil.disk_usage(PROJECT_ROOT)
        disk_free_gb = disk_usage.free / (1024 ** 3)
        disk_total_gb = disk_usage.total / (1024 ** 3)

        # 카메라 연결 상태 확인
        total_cams = len(self.cams)
        active_cams = 0
        zombie_cams = 0
        current_time_for_check = time.time()

        for cam in self.cams:
            if cam.reader.connected:
                last_t = cam.reader.last_t
                # 마지막 프레임 수신 시간이 WATCHDOG_TIMEOUT(기본 30초)을 초과했다면 데드락(좀비)으로 간주
                if current_time_for_check - last_t > WATCHDOG_TIMEOUT:
                    zombie_cams += 1
                else:
                    active_cams += 1

        # ISO 8601 포맷 타임스탬프
        reported_at = now_kst().strftime('%Y-%m-%dT%H:%M:%S')

        # API 데이터 (API 서버가 NPU 온도를 모를 수 있으므로, 둘 중 가장 높은 위험 온도를 대표로 보냅니다)
        data = {
            "craneId": str(self.crane_id),
            "reportedAt": reported_at,
            # 한 크레인의 언더(1)·탑(2) 단말 헬스를 관제가 가르는 값(12/07 관제 OpenAPI에 /health에도 추가됨)
            "cctvServerId": str(SYS_CFG["cctv_server_id"]),
            "cpuUsage": round(cpu, 1),
            "memoryUsage": round(mem, 1),
            "temperature": round(max(sys_temp, npu_temp), 1),
            "softwareVersion": self.version,
            "isRoiSetupRequired": False,
            "eventStatus": json.dumps(self.build_event_status(), ensure_ascii=False),
        }

        response = self.post_health(data)
        api_status = "DISABLED"

        # 2. 결과 종합 및 로깅
        if response is not None:
            comm_stat("health", "ok" if receiver_response_ok(response) else "failed")
        if response is not None and receiver_response_ok(response):
            api_status = "OK"
            if self._consecutive_failures > 0:
                api_status = f"RECOVERED({self._consecutive_failures})"
            self._consecutive_failures = 0

            try:
                payload = response.json()
                logger.debug("[Health Check] response=%s", json.dumps(to_json_safe(payload), ensure_ascii=False)[:2000])
                self._apply_active_settings(payload)
                updated_ids = self._apply_roi_settings_from_response(payload)
                if updated_ids:
                    self.request_roi_snapshot_refresh(updated_ids, reason="roi_settings_applied_from_health_response")
            except Exception:
                logger.exception("[Health Check] response settings could not be applied")
            send_queue_kick()   # 관제가 받으니 대기열에 남은 건을 다시 보냄(activeStreaming을 받은 뒤)
        elif response is not None:
            self._consecutive_failures += 1
            api_status = f"FAIL({response.status_code})"
            logger.error("[Health Check] HTTP=%s response=%s", response.status_code, response.text[:1000])

        # 좀비 스레드(Deadlock) 상태를 명시적으로 모니터링 로그에 추가
        # NPU: 코어 3개 사용률, NPU_MEM: NPU 메모리 사용/전체(못 읽으면 -)
        npu_util_text = "/".join(f"{u:.0f}%" for u in npu_util) or "-"
        npu_mem_text = f"{npu_mem[0]:.2f}/{npu_mem[1]:.2f}GiB({npu_mem[2]:.0f}%)" if npu_mem else "-"
        logger.info(
            f"📊 [SYSTEM STATUS] API:{api_status} | CAM:{active_cams}/{total_cams} (Zombie:{zombie_cams}) | "
            f"CPU:{cpu:.1f}% | MEM:{mem:.1f}% | DISK:{disk_free_gb:.1f}/{disk_total_gb:.1f}GB | "
            f"TEMP(Sys/NPU):{sys_temp:.1f}'C/{npu_temp:.1f}'C | NPU:{npu_util_text} | NPU_MEM:{npu_mem_text}"
        )

    def on_error(self, e):
        comm_stat("health", "failed")
        self._consecutive_failures += 1
        logger.error(f"🚨 [Health Check] 네트워크/데이터 수집 실패 (누적:{self._consecutive_failures}): {e}")

    def wait_after(self, started):
        # interval(기본 60초) 대기하되, 프로세스 종료 신호(running)를 1초마다 감시
        for _ in range(self.interval):
            if not self.running:
                break
            time.sleep(1)

    def stop(self):
        super().stop()
        if self.thread.is_alive():
            self.thread.join(timeout=2.0)


# ============================================================================
# § [20/20] app — 앱 시작  (나중 파일: port_cctv/app.py)
# § 담은 것: 종료 정리(graceful_shutdown, atexit: 스피커 통화 끊기·실행기·로그 닫기), GUI 모드 고르기, 중복 실행 잠금, main(카메라 워커·워치독·화면)
# § 쓰는 섹션: 이 섹션보다 위(config, log, util, infer, plc, container_ocr, receiver_io, media, reader, events_base, cone_ng, early_depart, yt, seaside, ppe, registry, camera, wizard, health)만
# § 나눌 때: multi_event_port.py는 진입 파일로 남아 이름을 다시 내보냄
# ============================================================================
# 종료 정리는 현장 스피커(receiver_io)·실행기(config)·로그(log)를 모두 닫으므로 앱 섹션에 둡니다.
def graceful_shutdown():
    """시스템 종료 시 스레드 풀과 로거를 안전하게 정리합니다."""
    # 방송 중인 스피커 통화부터 끊습니다(BYE). 방송 스레드는 앱과 함께 사라져, 안 끊으면 스피커가 통화를 붙잡고
    # 다음 방송을 486 Busy로 거절합니다(3호기 12/08, 방송 중에 GUI 앱을 껐을 때). SIGTERM은 main의 on_sigterm이 Ctrl-C처럼
    # 이리로 보냅니다. SIGKILL·전원 끊김은 다음 실행이 남은 통화를 끊고(site_sound_hangup_leftovers), 그 전에도 스피커가
    # 세션 타이머로 약 88초 뒤 스스로 끊습니다(SITE_SOUND_SESSION_EXPIRES).
    site_sound_hang_up_all("앱을 끄며")
    logger.info("[SYSTEM] Waiting for background I/O tasks to finish.")
    # 영상 마무리·사진 저장이 전송을 예약하므로, 전송 풀은 마지막에 닫습니다.
    for pool in (VIDEO_FINISH_POOL, IMAGE_SAVER_POOL, EVENT_SEND_POOL):
        try:
            pool.shutdown(wait=True)
        except Exception:
            pass
    try:
        LOG_LISTENER.stop()
    except Exception:
        pass

atexit.register(graceful_shutdown)


def resolve_gui_mode(cli_gui):
    """--gui이거나 system_config.json gui.display(예 ":0") 화면에 붙을 수 있으면 GUI 모드(11/29).
    붙을 수 있을 때만 DISPLAY·XAUTHORITY를 넣고, 못 붙으면 경고하고 화면 없이 돕니다(로그아웃 등으로 판정이 멈추지 않게)."""
    if cli_gui:
        return True
    cfg = SYS_CFG.get("gui") or {}
    disp = str(cfg.get("display") or "").strip()
    if not disp:
        return False
    env = dict(os.environ, DISPLAY=disp, XAUTHORITY=str(cfg.get("xauthority") or os.path.expanduser("~/.Xauthority")))
    try:
        ok = subprocess.run(["xset", "-q"], env=env, capture_output=True, timeout=5).returncode == 0
    except Exception:   # xset이 없으면 X 소켓이 있는지만 봅니다
        ok = os.path.exists(f"/tmp/.X11-unix/X{disp.lstrip(':').split('.')[0]}")
    if ok:
        os.environ.update(DISPLAY=env["DISPLAY"], XAUTHORITY=env["XAUTHORITY"])
    else:
        logger.warning(f"[시스템 모드] system_config.json gui.display {disp} 화면에 못 붙어 화면 없이 켭니다")
    return ok


INSTANCE_LOCK_FILE = os.path.join(PROJECT_ROOT, ".multi_event_port.lock")

_instance_lock = None   # 잠근 파일을 앱이 끝날 때까지 열어 둡니다(닫히면 잠금이 풀림)


def acquire_single_instance_lock():
    """이 폴더의 앱이 이미 돌고 있으면 그 앱의 PID(글자)를, 아니면 잠근 뒤 None을 돌려줍니다(12/07).
    같은 앱이 두 개 돌면 NPU 메모리가 넘치고 같은 알람이 두 번 나갑니다(서비스 + 손으로 켠 앱 등).
    잠금은 폴더마다라 2호기처럼 다른 폴더(~/pctc_ppe)의 두 번째 앱은 막지 않습니다.
    flock이라 프로세스가 어떻게 끝나든(SIGKILL 포함) OS가 풀어 줍니다. Windows(개발 PC)에는 fcntl이 없어 막지 않습니다."""
    global _instance_lock
    try:
        import fcntl
    except ImportError:
        return None
    f = open(INSTANCE_LOCK_FILE, "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.seek(0)
        other = f.read().strip() or "?"
        f.close()
        return other
    f.truncate(0)
    f.write(str(os.getpid()))
    f.flush()
    _instance_lock = f
    return None


class AppContext:
    """main()이 한 번 만들고 모델 올리기·카메라 만들기·추론·카메라 워커가 같이 쓰는 앱 상태(예전에는 main 안 클로저가 잡던 값)."""

    def __init__(self, models_cfg):
        self.models_cfg = models_cfg     # SYS_CFG["models"](모델 키 -> 파일)
        self.event_models = {}           # 모델 키 -> NpuModel. 설정된 이벤트가 쓰는 모델만, 실행 중 이벤트가 더해지면 더 올림
        self.d_face = None               # 얼굴 가리기 모델(face.dxnn)
        self.d_plate = None              # 번호판 가리기 모델(plate.dxnn)
        self.runtime = {"target_fps": None}   # 메인 스레드와 카메라 워커가 같이 보는 목표 FPS


def load_event_models(app, events):
    for key in event_model_keys(events):
        if key in app.event_models:
            continue
        topdown = key == TOPDOWN_MODEL
        app.event_models[key] = NpuModel(
            resolve_model_path(app.models_cfg[key]),
            output_format=get_model_output_format(key),
            pool_size=get_model_engine_pool_size(key),
            use_ort=SYS_CFG["model_use_ort"].get(key) if topdown else None,
            match_input_shape=topdown,
            max_det=1000 if topdown else None,
        )
        if key == TOPDOWN_MODEL:
            # 올린 topdown이 9·13·14클래스인지 봅니다. 다르면 클래스 번호가 어긋나 경고합니다.
            count = app.event_models[key].raw_num_classes()
            check_topdown_class_count(count)
        if key == SEASIDE_MODEL:
            count = app.event_models[key].raw_num_classes()
            if count != len(SEASIDE_CLASS_NAMES):   # 다른 모델이면 0번이 사람이 아니라 엉뚱한 물체로 알람함
                logger.warning(f"[MODEL] SEASIDE 모델 클래스 수({count})가 {len(SEASIDE_CLASS_NAMES)}(사람·볼라드)이 아닙니다. "
                               f"models.SEASIDE 파일을 확인하세요.")
        apply_class_confidences(app.event_models[key], key)
        if topdown and count == len(TOPDOWN_CLASS_NAMES) + 1:
            # 14클래스의 13번 EXTRA: 설정에 번호 "13"으로 기준이 적혀 있어도 빼서, infer가 풀자마자 버리게 합니다(적지 않은 클래스는 버림).
            if app.event_models[key].class_conf.pop(len(TOPDOWN_CLASS_NAMES), None) is not None:
                logger.info(f"[MODEL] model_confidences.TOPDOWN의 {len(TOPDOWN_CLASS_NAMES)}번 기준은 14클래스 모델에서 쓰지 않습니다")
        # 단말 system_config.json의 점수 기준은 적힌 클래스만 써서, 11/29 전 파일이면 차량이 안 나옵니다.
        if key == HANJIN_MODEL and (NO_HELMET_EVENT in events or NO_VEST_EVENT in events) and not any(
                name in (SYS_CFG["model_confidences"].get(key) or {}) for name in ("normalvehicle", "trunklinetruck")):
            logger.warning("[HELMET] model_confidences.HANJIN_V2에 normalvehicle·trunklinetruck이 없어 "
                           "운전석 안 사람을 안전모 판정에서 빼지 못함(예: \"normalvehicle\": 0.3, \"trunklinetruck\": 0.3)")


def make_camera(app, ip, conf, cam_id):
    events = conf.get('events', [])
    return Camera(
        ip, conf,
        None,
        app.d_face, app.d_plate, cam_id=cam_id,
        det_topdown=app.event_models.get(person_pass_model(events)) if person_pass_model(events) else None,
        det_helmet=app.event_models.get(HELMET_MODEL) if NO_HELMET_EVENT in events else None,
    )


def run_camera_inference(app, cam, fr, source_fr=None):
    """카메라에 설정된 이벤트가 쓰는 모델만 추론합니다. YT: topdown, 안전모·조끼: 한진 사람 모델, 해측: seaside_person_model().
    topdown 검출은 topdown 이벤트가 없는 카메라(또는 모델을 못 올렸을 때) None입니다."""
    d_main_res = np.empty((0, 6))
    d_topdown = None
    h, w = fr.shape[:2]
    # 안전모·조끼 판정이 쓸 값: 이 프레임과 짝인 원본 화면, 이번 프레임에 조끼 모델을 돌렸는지(아래에서 돌리면 True)
    cam.logic_source_frame, cam.last_vest_fresh = source_fr, False
    if any(name in cam.events for name in PERSON_TOPDOWN_EVENTS):
        # YT 양하 감시 중이 아닌 동안은 초당 idle_infer_fps장만 추론하고,
        # 그 사이 프레임은 직전 검출을 다시 씁니다(Camera.backreach_inference_due).
        # 화면용: 이번 프레임에 새로 추론했는지(아니면 직전 검출을 다시 씀, Camera.draw가 얕게 그림)
        cam.topdown_fresh = cam.backreach_inference_due()
        if cam.topdown_fresh:
            key = person_pass_model(cam.events)
            model = app.event_models.get(key)
            if model is None:
                cam.last_topdown_res = cam.last_vehicle_res = None
            elif key == HANJIN_MODEL:   # 해측·안전모 카메라: 한진 모델의 사람만 topdown PERSON으로
                rows = model.infer(fr)
                cam.last_topdown_res = hanjin_persons_as_topdown(rows)
                det = detection_array(rows)
                cam.last_vehicle_res = det[np.isin(det[:, 5].astype(int), HANJIN_VEHICLE_IDS)]
            elif key == SEASIDE_MODEL:   # 해측 전용 모델: 사람만 topdown PERSON으로(볼라드는 버림)
                cam.last_topdown_res = hanjin_persons_as_topdown(model.infer(fr), SEASIDE_PERSON_IDS)
            else:
                cam.last_topdown_res = detection_array(model.infer(fr))
            # 안전모 머리는 사람과 같은 프레임(같은 프레임의 원본 source_fr)에서 사람 머리 둘레만 잘라 찾습니다.
            # 같은 워커 스레드에서 바로 run_logic이 읽습니다(last_topdown_res와 같음).
            crop = app.event_models.get(PPE_CROP_MODEL)
            if crop is not None and (NO_HELMET_EVENT in cam.events or NO_VEST_EVENT in cam.events):
                # 사람 크롭 PPE 모델(12/07): 한 번 돌려 안전모·조끼를 같이 봅니다(매 프레임, 옛 조끼 0.5초 간격 없음).
                hres, vres, wins = ppe_crop_detections(crop, fr, source_fr, cam.last_topdown_res)
                cam.last_helmet_res = hres if NO_HELMET_EVENT in cam.events else None
                if NO_VEST_EVENT in cam.events:
                    cam.last_vest_res, cam.last_vest_windows, cam.last_vest_fresh = vres, wins, True
            elif NO_HELMET_EVENT in cam.events:
                helmet = app.event_models.get(HELMET_MODEL)
                cam.last_helmet_res = helmet_on_person_crops(helmet, fr, source_fr, cam.last_topdown_res) \
                    if helmet is not None else None
            if NO_VEST_EVENT in cam.events and crop is None:
                # 조끼는 천천히 바뀌어 vest_infer_interval_sec마다만 돌리고 그 사이 프레임은 미착용을 세지 않습니다(사람 몸 가운데 크롭).
                vest, h = app.event_models.get(VEST_MODEL), cam.handlers.get(NO_VEST_EVENT)
                interval = float(h.config.get("vest_infer_interval_sec", 0.5)) if h is not None else 0.5
                now_m = time.monotonic()
                if vest is None:
                    cam.last_vest_res, cam.last_vest_windows = None, []
                elif cam._vest_infer_t is None or now_m - cam._vest_infer_t >= interval:
                    wins = []
                    cam.last_vest_res = helmet_on_person_crops(vest, fr, source_fr, cam.last_topdown_res,
                                                               center_frac=0.4, windows=wins)
                    cam.last_vest_windows, cam._vest_infer_t = wins, now_m
                    cam.last_vest_fresh = True
        d_topdown = cam.last_topdown_res
    return d_main_res, d_topdown


class LatestItemBuffer:
    """마지막 하나만 들고 있는 칸(메인 → 카메라 워커 프레임, 워커 → 메인 결과). 새 것이 오면 덮어씁니다."""
    def __init__(self):
        self.item = None
        self.has_new = False
        self.lock = threading.Lock()

    def put(self, item):
        with self.lock:
            self.item = item
            self.has_new = True

    def get(self):
        with self.lock:
            if not self.has_new:
                return None
            self.has_new = False
            return self.item


class CameraWorker(threading.Thread):
    """카메라 한 대의 추론과 판정(run_camera_inference → Camera.run_logic)을 맡는 스레드."""
    def __init__(self, cam, app):
        super().__init__(daemon=True)
        self.cam = cam
        self.app = app
        self.frame_buffer = LatestItemBuffer()
        self.result_buffer = LatestItemBuffer()
        self.running = True
        self.pacer = FramePacer()  # AI 처리 간격 맞추기(일찍 온 프레임은 버리지 않고 기다림)

    def run(self):
        while self.running:
            item = self.frame_buffer.get()

            # 새로운 프레임이 없다면 즉시 GIL을 해제(Release)하여 다른 스레드에 양보
            if item is None:
                time.sleep(0.005)
                continue

            # 초당 target_fps번 이하로 처리합니다. 일찍 온 프레임은 버리지 않고 처리 시각까지 기다렸다가,
            # 그 사이 더 새 프레임이 왔으면 그것을 처리합니다(FramePacer).
            interval = 1.0 / max(1.0, self.app.runtime.get("target_fps", 10.0))
            wait = self.pacer.delay(time.monotonic())
            if wait > 0:
                time.sleep(wait)
                item = self.frame_buffer.get() or item
            self.pacer.processed(time.monotonic(), interval)
            fr, fid, connected, source_fr = item

            if not connected or fr is None or not self.cam.events:
                self.result_buffer.put((fr, fid, connected, [], None, {}, [], None, source_fr))
                continue

            try:
                # 추론과 로직을 한 워커에서 순차 처리하여 스레드 통신 오버헤드 제거
                d_main_res, d_topdown = run_camera_inference(self.app, self.cam, fr, source_fr)
                t_main, t_topdown, alarms, new_events = self.cam.run_logic(fr, fid, d_main_res, d_topdown)
                infer_meta = self.cam.build_inference_log(fid, fr, d_main_res, d_topdown, t_main, t_topdown, alarms, new_events)
                # 수신기의 프레임 메타(받은 시각)를 덧붙입니다.
                infer_meta["frame_timing"] = to_json_safe(self.cam.current_frame_meta)
                # 화면용: 이번 프레임 상자를 새로 추론했는지(False면 직전 검출을 다시 쓴 것, Camera.draw가 얕게 그림)
                infer_meta["draw_fresh"] = {
                    "topdown": bool(getattr(self.cam, "topdown_fresh", True)),
                    "cone": bool(getattr(self.cam.handlers.get(CONE_NG_EVENT), "overlay_fresh", True))}

                self.result_buffer.put((fr, fid, connected, t_main, t_topdown, alarms, new_events, infer_meta, source_fr))
            except Exception as e:
                logger.error(f"[Worker Error] CAM {self.cam.cam_id}: {e}\n{traceback.format_exc()}")
                self.result_buffer.put((fr, fid, connected, [], None, {}, [], None, source_fr))


def ask_startup(prompt):
    """시작할 때 묻는 [y/N] 질문. 입력이 터미널이 아니면(서비스·파이프·nohup) 묻지 않고 기본값(아니오)을 씁니다.
    예전에는 서비스가 yes ""로 엔터를 넣어 넘겼고, 입력이 /dev/null이면 input()이 EOFError로 앱을 멈췄습니다."""
    if not sys.stdin or not sys.stdin.isatty():
        logger.info(f"[STARTUP] 입력이 터미널이 아니라 묻지 않고 기본값(아니오): {prompt.strip()}")
        return ""
    return guarded_input(prompt)


def main():
    parser = argparse.ArgumentParser(description="Edge AI CCTV Event Detection (DeepX NPU)")
    parser.add_argument('--gui', action='store_true', help="GUI 모드를 활성화하여 모니터에 영상을 렌더링합니다.")
    args = parser.parse_args()

    other_pid = acquire_single_instance_lock()
    if other_pid:
        logger.error(f"[SYSTEM STARTUP] 이 폴더({PROJECT_ROOT})의 앱이 이미 돌고 있습니다(PID {other_pid}). 같은 앱이 두 개 돌면 "
                     f"NPU 메모리가 넘치고 알람이 두 번 나가므로 이번 실행은 끝냅니다. 서비스로 돌고 있으면 "
                     f"'sudo systemctl stop cctv_port' 뒤 다시 실행하세요.")
        sys.exit(1)
    site_sound_hangup_leftovers()
    signal.signal(signal.SIGTERM, site_sound_on_sigterm)

    is_gui_mode = resolve_gui_mode(args.gui)

    if not is_gui_mode:
        logger.info("[시스템 모드] CLI (Headless) 모드로 동작합니다. (렌더링 생략으로 CPU 부하 최소화)")
    else:
        logger.info(f"[시스템 모드] GUI 모드로 동작합니다. ({'--gui 플래그' if args.gui else 'system_config.json gui.display ' + os.environ.get('DISPLAY', '')})")

    rtsp_list = load_rtsp_list_from_csv(CAMERA_LIST_FILE)
    if not rtsp_list:
        logger.error(f"카메라 목록 파일({CAMERA_LIST_FILE})을 확인하십시오.")
        return

    config_file = CONFIG_CAMERAS_FILE
    camera_configs = {}

    # 파일 로그는 늘 DEBUG까지 남기고, 콘솔 출력만 사용자 선택에 따릅니다.
    if ask_startup(">> CLI 디버그 출력을 활성화하시겠습니까? (파일 로그는 항상 상세히 기록됩니다) [y/N]: ").strip().lower() == 'y':
        stream_handler.setLevel(logging.DEBUG)
        logger.debug("디버그 모드가 활성화되었습니다. 콘솔 상세 로깅이 시작됩니다.")

    run_wizard = not os.path.exists(config_file)
    if run_wizard:
        logger.warning("설정 파일(cameras.json)이 없어 터미널 마법사를 실행합니다.")
    else:
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                camera_configs = json.load(f)
        except Exception as e:
            logger.error(f"cameras.json 로드 실패: {e}")
        if ask_startup(">> 기존 설정(cameras.json)을 무시하고 ROI 및 이벤트를 재설정하시겠습니까? [y/N]: ").strip().lower() == 'y':
            logger.info("기존 설정을 무시하고 터미널 마법사를 실행합니다.")
            run_wizard = True
    if run_wizard:
        wizard_receiver_url()
        camera_configs = run_wizard_batch_mode(rtsp_list, camera_configs)
        try:
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(camera_configs, f, indent=4)
        except Exception as e:
            logger.error(f"cameras.json 저장 실패: {e}")
        run_wizard_groups(rtsp_list, camera_configs)

    models_cfg = SYS_CFG["models"]
    # 설정된 이벤트가 쓰는 모델만 올립니다(event_model_keys). YT: topdown(같은 엔진을 같이 씀), 안전모·조끼: 한진 사람 모델, 해측: seaside_person_model(). 콘 NG의 side·cone은 첫 콘 프레임에서 ConeObserver가 올립니다.
    # 실행 중 cameras.json에 이벤트가 추가되면 load_event_models가 그때 모델을 올립니다.
    app = AppContext(models_cfg)
    event_models = app.event_models   # 같은 dict(load_event_models가 채움)


    configured_events = {evt for conf in camera_configs.values() if isinstance(conf, dict) for evt in conf.get('events', [])}
    try:
        logger.info(f"DeepX 모델을 NPU 메모리로 할당 중... (설정된 이벤트: {sorted(configured_events)})")
        load_event_models(app, configured_events)

        # 얼굴(face.dxnn, PPU)과 번호판(plate.dxnn, raw 출력: 앞 4칸이 중심 x·y·폭·높이) 모델.
        d_face = NpuModel(
            resolve_model_path(models_cfg["FACE"]),
            output_format=get_model_output_format("FACE"),
            pool_size=get_model_engine_pool_size("FACE")
        )
        d_plate = NpuModel(
            resolve_model_path(models_cfg["PLATE"]),
            output_format=get_model_output_format("PLATE"),
            pool_size=get_model_engine_pool_size("PLATE")
        )
        apply_class_confidences(d_face, "FACE")
        apply_class_confidences(d_plate, "PLATE")
        app.d_face, app.d_plate = d_face, d_plate
    except Exception as e:
        logger.error(f"모델 로드 실패. 경로를 확인하십시오: {e}")
        return


    cams = []
    for i, rtsp in enumerate(rtsp_list):
        ip = extract_ip(rtsp)
        conf = camera_configs.get(ip)
        drop_unknown_events(conf, f"cameras.json {ip}")

        # 이벤트 없는 카메라(events [], 언더 실빔 카메라 등)도 켭니다: 판정 없이 GUI 화면과 관제 ROI 사진만(12/08).
        if not conf:
            continue
        conf['url'] = rtsp
        cams.append(make_camera(app, ip, conf, i + 1))
        # 카메라 이름(변수 ip)은 IP가 아니라 RTSP 주소로 만든 이름(예: 173_cam1)입니다.
        logger.info(
            f"[CAMERA LOADED] cam={i+1} name={ip} events={','.join(conf.get('events', [])) or '-'} "
            f"roi_poly_points={len(conf.get('roi_poly_norm', []) or [])} "
            f"roi_line_points={len(conf.get('roi_lines_norm', []) or [])}"
        )

    if not cams:
        logger.error("[SYSTEM STARTUP] no active cameras loaded; check cameras.csv and cameras.json.")
        return

    perf_cfg = SYS_CFG["system_performance"]
    sys_target_fps = float(perf_cfg["target_fps"])
    dynamic_cpu_adjust = bool(perf_cfg["dynamic_cpu_adjust_enabled"])

    loop_count = 0
    fps_calc_interval = 30

    current_fps_log_interval_sec = max(1.0, float(SYS_CFG["CURRENT_FPS_LOG_INTERVAL_SEC"]))
    current_fps_last_print = {}

    crane_id = str(SYS_CFG["crane_id"])
    software_version = "v1.1.0"

    log_disk_health([("event_root", EVENT_ROOT_DIR), ("log_dir", LOG_DIR)])
    logger.info(f"[RECEIVER] enabled={receiver_send_enabled()} craneId={crane_id} "
                f"cctvIds={SYS_CFG['receiver']['cctv_ids']}")
    url_warning = receiver_url_warning(SYS_CFG["receiver"]["base_url"])
    if url_warning:
        logger.warning(url_warning)
    plc_cps = PlcCpsPoller(SYS_CFG["plc_cps"])
    send_queue_recover(SYS_CFG.get("OUTPUT_RETENTION_DAYS", 14))
    health_daemon = HealthCheckDaemon(
        crane_id,
        version=software_version,
        interval_sec=SYS_CFG["health_check"]["interval_sec"],
        cams=cams,
        config_file=config_file
    )

    last_config_mtime = 0
    if os.path.exists(config_file):
        last_config_mtime = os.path.getmtime(config_file)

    RAM_DISK_DIR = "/dev/shm/cctv_frames"
    if not os.path.exists(RAM_DISK_DIR):
        try: os.makedirs(RAM_DISK_DIR, exist_ok=True)
        except OSError: RAM_DISK_DIR = "./web_frames"

    output_retention_days = float(SYS_CFG["OUTPUT_RETENTION_DAYS"])
    output_cleanup_interval_sec = float(SYS_CFG["OUTPUT_CLEANUP_INTERVAL_SEC"])
    if float(SYS_CFG["event_max_gb"]) > 0:   # 단말 설정 파일에는 86400이 적혀 있어 여기서 1시간으로 줄임
        output_cleanup_interval_sec = min(output_cleanup_interval_sec, 3600.0)
    last_output_cleanup_time = time.time()
    run_output_retention_cleanup(output_retention_days)


    # 메인 스레드와 워커 스레드 간 목표 FPS를 안전하게 공유하기 위한 상태 객체
    system_runtime_state = {"target_fps": sys_target_fps}
    app.runtime = system_runtime_state   # 카메라 워커가 읽음(같은 dict)


    camera_workers = []
    last_rendered_frames = {}

    for c in cams:
        worker = CameraWorker(c, app)
        worker.start()
        camera_workers.append(worker)

        blank = np.zeros((360, 640, 3), dtype=np.uint8)
        cv2.putText(blank, "WAITING...", (50, 180), cv2.FONT_HERSHEY_SIMPLEX, 1, (150, 150, 150), 2)
        last_rendered_frames[c.ip] = blank

    # 카메라마다 마지막 ROI 사진 시각(roi_snapshot.interval_sec마다 보냄. 처음은 켠 뒤 약 10초)
    roi_snapshot_interval = float(SYS_CFG["roi_snapshot"]["interval_sec"])
    last_roi_snapshot_times = {c.ip: time.time() - roi_snapshot_interval + 10.0 for c in cams}
    # 켠 뒤 아직 ROI 사진을 한 번도 안 보낸 카메라(첫 사진은 로그에 '시작 ROI 스냅샷'으로 적음).
    startup_roi_snapshot_pending = {c.ip for c in cams}
    last_worker_active_times = {c.ip: time.time() for c in cams}

    target_fps = sys_target_fps
    last_processed_fids = {}
    trigger_checked = 0.0   # 납작콘 신고 파일(flatcone)을 마지막으로 확인한 시각

    try:
        psutil.cpu_percent(interval=None)

        while True:
            start_time = time.time()

            if output_cleanup_interval_sec > 0 and (start_time - last_output_cleanup_time) >= output_cleanup_interval_sec:
                # 메인 루프가 카메라 화면을 넘기므로, 폴더를 훑는 동안 감지가 멈추지 않게 따로 돌립니다.
                threading.Thread(target=run_output_retention_cleanup, args=(output_retention_days,), daemon=True).start()
                last_output_cleanup_time = start_time

            if loop_count > 0 and loop_count % 45 == 0 and os.path.exists(config_file):
                current_mtime = os.path.getmtime(config_file)
                if current_mtime > last_config_mtime:
                    try:
                        with open(config_file, 'r', encoding='utf-8') as f:
                            new_configs = json.load(f)
                        for ip_key, new_conf in new_configs.items():
                            drop_unknown_events(new_conf, f"cameras.json {ip_key}")
                        # 새로 추가된 이벤트(콘 NG·YT·해측·안전모·조끼)가 쓰는 모델을 먼저 올립니다.
                        load_event_models(app, {evt for conf in new_configs.values() if isinstance(conf, dict)
                                           for evt in conf.get('events', [])})
                        for c in cams:
                            if c.ip in new_configs:
                                c.update_config(new_configs[c.ip])
                        last_config_mtime = current_mtime
                    except Exception as e:
                        logger.error(f"cameras.json 다시 읽기 실패: {e}")

            loop_count += 1
            if start_time - trigger_checked >= 1.0:
                trigger_checked = start_time
                if os.path.exists(FLAT_CONE_REPORT_FILE):
                    report_flat_cone(cams)   # 작업자 납작콘 신고(flatcone 파일)
                report_yt_event(cams)        # YT 신고(ythead·ythds 파일)

            if loop_count % fps_calc_interval == 0:
                cpu_usage = psutil.cpu_percent(interval=None)

                if dynamic_cpu_adjust:
                    if cpu_usage < 75:
                        target_fps = min(sys_target_fps, target_fps + 1.0)
                    elif cpu_usage > 90:
                        target_fps = max(8.0, target_fps - 1.0)
                else:
                    target_fps = sys_target_fps

                # 계산된 타겟 FPS를 상태 객체에 담아 워커 스레드들과 동기화
                system_runtime_state["target_fps"] = target_fps

            if loop_count % 300 == 0:
                gc.collect()
                log_disk_health([("event_root", EVENT_ROOT_DIR), ("log_dir", LOG_DIR)])

            # ---------------------------------------------------------
            # Stage 1 (Producer): 프레임 캡처 및 버퍼 공급
            # ---------------------------------------------------------
            for worker in camera_workers:
                fr, fid, connected, source_fr = worker.cam.process_frame(include_source=True)
                last_fid = last_processed_fids.get(worker.cam.ip, -1)
                if fid != last_fid:
                    # 원본은 GUI 화면용이고, 안전모 카메라는 머리 크롭에도 씁니다(helmet_on_person_crops).
                    worker.frame_buffer.put((fr, fid, connected,
                                             source_fr if is_gui_mode or NO_HELMET_EVENT in worker.cam.events
                                             or NO_VEST_EVENT in worker.cam.events else None))
                    last_processed_fids[worker.cam.ip] = fid

            # ---------------------------------------------------------
            # Stage 2 (Consumer): 최신 결과 회수, 마스킹 스냅샷, 및 최적화 렌더링
            # ---------------------------------------------------------
            final_imgs = []
            now_time = time.time()

            roi_snapshot_refresh_cctv_ids = health_daemon.get_roi_snapshot_refresh_cctv_ids()
            refreshed_cctv_ids = set()

            for idx, worker in enumerate(camera_workers):
                c = worker.cam
                res = worker.result_buffer.get()

                if res is None:
                    # 좀비 스레드(Deadlock) 감지 및 핫스왑 복구
                    if (now_time - last_worker_active_times.get(c.ip, now_time)) > WATCHDOG_TIMEOUT:
                        logger.error(f"🚨 [WATCHDOG] CAM:{c.cam_id}({c.ip}) 스레드 데드락(Zombie) 감지! 핫스왑(Hot-Swap) 복구를 진행합니다.")

                        worker.running = False
                        c.reader.running = False
                        c.recorder.running = False
                        worker.join(timeout=1.0)

                        conf = camera_configs.get(c.ip, c.conf)
                        new_cam = make_camera(app, c.ip, conf, c.cam_id)
                        new_worker = CameraWorker(new_cam, app)
                        new_worker.start()

                        camera_workers[idx] = new_worker
                        for i_cam, old_cam in enumerate(cams):
                            if old_cam.ip == c.ip:
                                cams[i_cam] = new_cam
                                break

                        health_daemon.cams = cams

                        last_worker_active_times[c.ip] = time.time()
                        last_processed_fids[c.ip] = -1
                        logger.info(f"✅ [WATCHDOG] CAM:{c.cam_id}({c.ip}) 핫스왑 복구 완료. 모니터링을 재개합니다.")

                    if is_gui_mode: final_imgs.append(last_rendered_frames[c.ip])
                    continue

                # 정상 수신 시 활성 시간 갱신
                last_worker_active_times[c.ip] = now_time
                fr, fid, connected, t_main, t_topdown, alarms, new_events, infer_meta, source_fr = res

                # 개별 카메라 1시간 타이머 검사
                cctv_id_text = str(c.cam_id)
                force_camera_snapshot = cctv_id_text in roi_snapshot_refresh_cctv_ids
                periodic_roi_snapshot_due = (now_time - last_roi_snapshot_times.get(c.ip, 0.0)) >= roi_snapshot_interval

                if connected and fr is not None and (periodic_roi_snapshot_due or force_camera_snapshot):
                    # YT 카메라는 topdown 트랙(사람·차량 포함)으로 얼굴·번호판을 가립니다.
                    snapshot_tracks = np.concatenate([np.asarray(t_main, dtype=float).reshape(-1, 7),
                                                      topdown_privacy_tracks(t_topdown)])
                    blurred_snap, _ = c.apply_privacy_blur(fr.copy(), snapshot_tracks, blur_face=True, blur_plate=True)
                    c._ensure_roi(blurred_snap)
                    # 이벤트 사진과 같이 가로 image_max_width로 줄여 보냄(ROI는 정규화 좌표라 관제 쪽은 그대로 맞음)
                    snap_img = create_roi_snapshot(c, shrink_to_receiver_width(blurred_snap)[0])
                    h, w = snap_img.shape[:2]
                    roi_info = {"roi_poly_norm": control_roi_poly_norm(c.conf), "roi_lines_norm": c.roi_lines_norm}

                    # 켠 뒤 카메라마다 처음 보내는 사진은 1시간 정기 전송이 아니라 시작 사진입니다(로그 이름만 다름).
                    snapshot_send_type = ("roi_refresh" if force_camera_snapshot
                                          else "startup" if c.ip in startup_roi_snapshot_pending else "hourly")
                    submit_event_send(_send_roi_snapshot_task, c.cam_id, crane_id, snap_img,
                                      json.dumps(roi_info), w, h, snapshot_send_type)

                    # 큐에 넣은 즉시 이 카메라 타이머만 갱신
                    last_roi_snapshot_times[c.ip] = now_time
                    startup_roi_snapshot_pending.discard(c.ip)

                    if force_camera_snapshot: refreshed_cctv_ids.add(cctv_id_text)

                if connected and fr is not None and loop_count % 100 == 0:
                    try:
                        small_fr = cv2.resize(fr, (640, 360))
                        save_path = os.path.join(RAM_DISK_DIR, f"{c.ip}.jpg")
                        cv2.imwrite(save_path, small_fr, [cv2.IMWRITE_JPEG_QUALITY, 70])
                    except Exception: pass

                if not connected or fr is None or not c.events:
                    if is_gui_mode:
                        # 끊긴 카메라는 NO SIGNAL, 이벤트 없는 카메라는 받은 화면을 그대로 보여 줍니다.
                        live = connected and fr is not None
                        if live:
                            c._ensure_roi(fr)
                        display_fr = c.draw(fr.copy() if live else None, [], None, {}, live)
                        last_rendered_frames[c.ip] = display_fr
                        final_imgs.append(display_fr)
                    continue

                # 켜자마자는 화면 1~2장으로 계산한 값(수천 또는 0)이라, 카메라마다 첫 로그는 한 간격 뒤에 남깁니다.
                current_fps_last_print.setdefault(c.ip, now_time)
                if now_time - current_fps_last_print[c.ip] >= current_fps_log_interval_sec:
                    current_fps_last_print[c.ip] = now_time
                    # 카메라마다 AI FPS(초당 추론·이벤트 판정 횟수)를 CURRENT_FPS_LOG_INTERVAL_SEC(기본 60초)마다 남깁니다.
                    logger.info(format_ai_fps_log(c))

                # 녹화 영상은 GUI 화면과 같은 그림입니다(상자·이름, 알람 빨간 테두리, ROI·YT 구역, 상태 글자).
                # 관제 요청으로 녹화에는 AI FPS·객체 점수(conf)를 빼고 따로 그립니다(GUI 화면은 그대로).
                # GUI를 켜지 않고 돌려도 녹화할 화면(infer_meta 있음)은 같은 방법으로 그립니다.
                if is_gui_mode or infer_meta:
                    inference_shape = None
                    if CONE_NG_EVENT in c.events and source_fr is not None:
                        # 콘 카메라: 원본을 가로 1280으로 줄여 그림(콘이 추론 프레임 640폭에서는 너무 작음)
                        sh, sw = source_fr.shape[:2]
                        dw = min(1280, sw)
                        display_source = cv2.resize(source_fr, (dw, int(round(sh * dw / float(sw)))), interpolation=cv2.INTER_AREA)
                        inference_shape = fr.shape
                    else:
                        display_source = fr
                    fresh = (infer_meta or {}).get("draw_fresh")
                    if is_gui_mode:
                        display_fr = c.draw(display_source.copy(), t_main, t_topdown, alarms, True, inference_shape=inference_shape,
                                            fresh=fresh)
                    if infer_meta:
                        record_fr = c.draw(display_source.copy(), t_main, t_topdown, alarms, True,
                                           inference_shape=inference_shape, for_record=True, fresh=fresh)
                        c.recorder.update(record_frame_from_display(record_fr, (fr.shape[1], fr.shape[0])),
                                          infer_meta, timestamp=now_time,
                                          orig=record_frame_from_display(display_source, (fr.shape[1], fr.shape[0])))

                if is_gui_mode:
                    last_rendered_frames[c.ip] = display_fr
                    final_imgs.append(display_fr)

            if refreshed_cctv_ids:
                health_daemon.clear_roi_snapshot_refresh(cctv_ids=refreshed_cctv_ids, reason="roi_snapshot_sent")

            if is_gui_mode:
                if final_imgs: cv2.imshow("Monitor", create_mosaic_image(final_imgs))
                if cv2.waitKey(1) == ord('q'): break

            time.sleep(0.001)

    except KeyboardInterrupt:
        logger.info("[종료] 사용자에 의해 시스템이 중단되었습니다.")
    except Exception as e:
        logger.error(f"[치명적 오류] {e}\n{traceback.format_exc()}")
    finally:
        health_daemon.stop()
        if plc_cps is not None:
            plc_cps.stop()

        for c in cams:
            c.reader.running = False
            c.recorder.running = False

        for w in camera_workers:
            w.running = False

        for model in [*event_models.values(), d_face, d_plate]:
            try:
                model.release()
            except Exception:
                pass

        if is_gui_mode:
            cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
