from d2.api.app import _build_alert_payload, _message_from_alert, _severity_from_alert


def test_message_from_alert_defaults():
    assert _message_from_alert({}) == "Unknown anomaly detected"


def test_severity_critical_on_fall():
    alert = {"is_falling": True}
    assert _severity_from_alert(alert) == "critical"


def test_severity_warning_on_status():
    alert = {"hr_status": "warning"}
    assert _severity_from_alert(alert) == "warning"


def test_build_alert_payload_defaults_patient():
    alert = {"reason": "hr=130 (critical)", "hr_status": "critical"}
    payload = _build_alert_payload(alert, None, "Unknown patient")
    assert payload.patientId == "PAT-0000"
    assert payload.severity == "critical"
    assert payload.message == "Hr=130 (critical)"
