from runtime.sensors import SensorReader, smoke_sensors


def test_sensor_reader_hwmon():
    sr = SensorReader()
    readings = sr.read_hwmon()
    # At least one hwmon device should exist on this machine
    assert len(readings) > 0, "expected hwmon readings"
    temps = [r for r in readings if r.unit == "celsius"]
    assert len(temps) > 0, "expected temperature readings"


def test_sensor_reader_read_all():
    sr = SensorReader()
    readings = sr.read_all()
    assert isinstance(readings, list)
    assert len(readings) > 0


def test_sensor_reader_to_health_signals():
    sr = SensorReader()
    readings = sr.read_all()
    signals = sr.to_health_signals(readings)
    assert isinstance(signals, dict)
    # every signal value should be 0/1/2
    for v in signals.values():
        assert v in (0, 1, 2)


def test_smoke_sensors():
    res = smoke_sensors()
    assert res["ok"] is True
    assert res["total_readings"] > 0
    assert res["hwmon_readings"] > 0


def test_sensor_reader_feed_health():
    from runtime.health import HealthMonitor
    sr = SensorReader()
    hm = HealthMonitor(debounce_s=0.0)
    result = sr.feed_health(hm)
    assert result["count"] > 0
    status = hm.evaluate()
    assert "lamp" in status


def test_sensor_reader_missing_paths():
    sr = SensorReader(hwmon_root="/nonexistent", edac_root="/nonexistent", nvme_root="/nonexistent")
    readings = sr.read_all()
    assert readings == []
    signals = sr.to_health_signals(readings)
    assert signals == {}
