"""Разбор данных источников на сохранённых образцах."""

from __future__ import annotations

import struct

from pcdoctor.sources.gpu_power import d_state_from_power_data, vendor_from_instance_id
from pcdoctor.sources.lhm import parse_lhm
from pcdoctor.sources.pdh import gpu_load_by_luid, memory_by_luid, tenths_kelvin_to_celsius
from pcdoctor.sources.storage import parse_disk_health


def test_power_data_to_d_state():
    assert d_state_from_power_data(struct.pack("<II", 56, 1)) == 0  # D0
    assert d_state_from_power_data(struct.pack("<II", 56, 4)) == 3  # D3
    assert d_state_from_power_data(struct.pack("<II", 56, 0)) is None
    assert d_state_from_power_data(b"\x00") is None


def test_vendor_from_instance_id():
    assert vendor_from_instance_id(r"PCI\VEN_10DE&DEV_25A2&SUBSYS_0B2A1028\4&1") == 0x10DE
    assert vendor_from_instance_id(r"ROOT\BasicDisplay\0000") is None


def test_kelvin():
    # 314,2 K − 273,15 = 41,05 °C, округление до десятых
    assert abs(tenths_kelvin_to_celsius(3142) - 41.05) <= 0.051


ENGINE = {
    "pid_100_luid_0x00000000_0x000156DB_phys_0_eng_0_engtype_3D": 30.0,
    "pid_200_luid_0x00000000_0x000156DB_phys_0_eng_0_engtype_3D": 25.0,
    "pid_100_luid_0x00000000_0x000156DB_phys_0_eng_3_engtype_VideoDecode": 70.0,
    "pid_300_luid_0x00000000_0x0000AAAA_phys_0_eng_0_engtype_3D": 90.0,
    "pid_300_luid_0x00000000_0x0000AAAA_phys_0_eng_0_engtype_Copy": 80.0,
    "какой-то мусор": 50.0,
}


def test_gpu_load_like_task_manager():
    load = gpu_load_by_luid(ENGINE)
    assert load["00000000_000156db"] == 70.0  # 3D: 30+25=55, видео 70 → максимум 70
    assert load["00000000_0000aaaa"] == 90.0


def test_gpu_load_is_capped():
    load = gpu_load_by_luid(
        {
            "pid_1_luid_0x0_0x1_phys_0_eng_0_engtype_3D": 80.0,
            "pid_2_luid_0x0_0x1_phys_0_eng_0_engtype_3D": 60.0,
        }
    )
    assert load["00000000_00000001"] == 100.0


def test_memory_by_luid():
    mem = memory_by_luid({"luid_0x00000000_0x000156db_phys_0": 1024.0})
    assert mem == {"00000000_000156db": 1024.0}


LHM_SAMPLE = {
    "Text": "Sensor",
    "Children": [
        {
            "Text": "LAPTOP",
            "Children": [
                {
                    "Text": "12th Gen Intel Core i7-12650H",
                    "Children": [
                        {
                            "Text": "Temperatures",
                            "Children": [
                                {
                                    "Text": "Core Max",
                                    "Value": "70,0 °C",
                                    "SensorId": "/intelcpu/0/temperature/10",
                                },
                                {
                                    "Text": "CPU Package",
                                    "Value": "68,5 °C",
                                    "SensorId": "/intelcpu/0/temperature/9",
                                },
                            ],
                        }
                    ],
                },
                {
                    "Text": "NVIDIA GeForce RTX 3050 Laptop GPU",
                    "Children": [
                        {
                            "Text": "Temperatures",
                            "Children": [
                                {
                                    "Text": "GPU Core",
                                    "Value": "52.0 °C",
                                    "SensorId": "/gpu-nvidia/0/temperature/0",
                                }
                            ],
                        }
                    ],
                },
            ],
        }
    ],
}


def test_lhm_prefers_package_and_reads_comma():
    r = parse_lhm(LHM_SAMPLE)
    assert r.cpu_temp_c == 68.5
    assert r.gpu_temps_c == {"NVIDIA GeForce RTX 3050 Laptop GPU": 52.0}


def test_lhm_tjmax_from_distance():
    temps = {
        "Text": "Temperatures",
        "Children": [
            {"Text": "Core #1", "Value": "60,0 °C", "SensorId": "/intelcpu/0/temperature/0"},
            {
                "Text": "Core #1 Distance to TjMax",
                "Value": "40,0 °C",
                "SensorId": "/intelcpu/0/temperature/1",
            },
            {"Text": "Core #2", "Value": "55 °C", "SensorId": "/intelcpu/0/temperature/2"},
            {
                "Text": "Core #2 Distance to TjMax",
                "Value": "45 °C",
                "SensorId": "/intelcpu/0/temperature/3",
            },
        ],
    }
    assert parse_lhm({"Text": "CPU", "Children": [temps]}).tjmax_c == 100.0
    assert parse_lhm(LHM_SAMPLE).tjmax_c is None


def test_lhm_empty_tree():
    r = parse_lhm({"Text": "Sensor", "Children": []})
    assert r.cpu_temp_c is None and r.gpu_temps_c == {}


def test_disk_health_without_admin():
    items = [
        {
            "Name": "PC SN5000S ",
            "MediaType": "SSD",
            "HealthStatus": "Healthy",
            "Temperature": None,
            "Wear": None,
            "PowerOnHours": None,
            "ReadErrorsUncorrected": None,
            "ReliabilityDenied": True,
        }
    ]
    [d] = parse_disk_health(items)
    assert d.name == "PC SN5000S" and d.health == "Healthy"
    assert d.temperature_c is None and "администратора" in d.note


def test_disk_health_with_admin():
    items = [
        {
            "Name": "HDD",
            "MediaType": "HDD",
            "HealthStatus": "Warning",
            "Temperature": 0,  # «не сообщает»
            "Wear": 0,
            "PowerOnHours": 15000,
            "ReadErrorsUncorrected": 12,
            "ReliabilityDenied": False,
        }
    ]
    [d] = parse_disk_health(items)
    assert d.temperature_c is None
    assert (d.wear_percent, d.power_on_hours, d.read_errors, d.note) == (0.0, 15000, 12, None)


def test_disk_health_bad_input():
    assert parse_disk_health(None) == []
