from pathlib import Path

from runtime.sensors import SensorReader, smoke_sensors


def _make_sysfs_fixture(root: Path) -> SensorReader:
    hwmon = root / "hwmon" / "hwmon0"
    hwmon.mkdir(parents=True)
    (hwmon / "name").write_text("fixture_cpu\n", encoding="utf-8")
    (hwmon / "temp1_input").write_text("72000\n", encoding="utf-8")
    (hwmon / "fan1_input").write_text("1200\n", encoding="utf-8")
    (hwmon / "in0_input").write_text("1250\n", encoding="utf-8")

    mc = root / "edac" / "mc0"
    mc.mkdir(parents=True)
    (mc / "ce_count").write_text("101\n", encoding="utf-8")
    (mc / "ue_count").write_text("1\n", encoding="utf-8")

    nvme = root / "nvme" / "nvme0"
    nvme.mkdir(parents=True)
    (nvme / "state").write_text("live\n", encoding="utf-8")

    return SensorReader(
        hwmon_root=str(root / "hwmon"),
        edac_root=str(root / "edac"),
        nvme_root=str(root / "nvme"),
    )


def test_sensor_reader_hwmon_uses_fixture(tmp_path):
    sr = _make_sysfs_fixture(tmp_path)
    readings = sr.read_hwmon()

    assert len(readings) == 3
    by_label = {reading.label: reading for reading in readings}
    assert by_label["temp1"].device == "fixture_cpu"
    assert by_label["temp1"].value == 72.0
    assert by_label["temp1"].unit == "celsius"
    assert by_label["fan1"].value == 1200.0
    assert by_label["in0"].value == 1.25
    assert all(str(tmp_path) in reading.path for reading in readings)


def test_sensor_reader_read_all_uses_only_fixture_roots(tmp_path):
    sr = _make_sysfs_fixture(tmp_path)
    readings = sr.read_all()

    assert len(readings) == 6
    assert {reading.source for reading in readings} == {"hwmon", "edac", "nvme"}
    assert all(str(tmp_path) in reading.path for reading in readings)


def test_sensor_reader_to_health_signals_uses_fixture_values(tmp_path):
    sr = _make_sysfs_fixture(tmp_path)
    signals = sr.to_health_signals(sr.read_all())

    assert signals["temp.fixture_cpu.temp1"] == 1
    assert signals["edac.mc0.correctable_ecc"] == 1
    assert signals["edac.mc0.uncorrectable_ecc"] == 2


def test_smoke_sensors_accepts_injected_fixture_reader(tmp_path):
    sr = _make_sysfs_fixture(tmp_path)
    result = smoke_sensors(reader=sr)

    assert result["ok"] is True
    assert result["hwmon_readings"] == 3
    assert result["edac_readings"] == 2
    assert result["nvme_readings"] == 1
    assert result["total_readings"] == 6
    assert all(str(tmp_path) in row["path"] for row in result["sample"])


def test_sensor_reader_feed_health_uses_fixture(tmp_path):
    from runtime.health import HealthMonitor

    sr = _make_sysfs_fixture(tmp_path)
    monitor = HealthMonitor(debounce_s=0.0)
    result = sr.feed_health(monitor)

    assert result["count"] == 6
    status = monitor.evaluate()
    assert "lamp" in status


def test_sensor_reader_missing_roots_are_empty(tmp_path):
    sr = SensorReader(
        hwmon_root=str(tmp_path / "missing-hwmon"),
        edac_root=str(tmp_path / "missing-edac"),
        nvme_root=str(tmp_path / "missing-nvme"),
    )
    assert sr.read_all() == []
    assert sr.to_health_signals([]) == {}


def test_sensor_reader_skips_malformed_values(tmp_path):
    hwmon = tmp_path / "hwmon" / "hwmon0"
    hwmon.mkdir(parents=True)
    (hwmon / "name").write_text("fixture\n", encoding="utf-8")
    (hwmon / "temp1_input").write_text("not-an-integer\n", encoding="utf-8")
    (hwmon / "fan1_input").write_text("900\n", encoding="utf-8")

    sr = SensorReader(
        hwmon_root=str(tmp_path / "hwmon"),
        edac_root=str(tmp_path / "missing-edac"),
        nvme_root=str(tmp_path / "missing-nvme"),
    )
    readings = sr.read_all()
    assert len(readings) == 1
    assert readings[0].label == "fan1"
    assert readings[0].value == 900.0
