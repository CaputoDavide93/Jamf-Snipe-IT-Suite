"""WakeUp: a redeploy is never re-sent after an error, ids are quoted, targets are de-duplicated.

No network: the Jamf client is a stub or a fake session.
"""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import requests

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from clients.jamf import JamfClient
from modules.maintenance.wakeup import WakeUpModule


class FakeSession:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.urls = []

    def request(self, method, url, **kwargs):
        self.urls.append((method, url))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _client(session):
    client = JamfClient.__new__(JamfClient)
    client.base_url = "https://jamf.example.test"
    client.session = session
    client.max_retries = 3
    client.retry_delay = 0
    client.timeout = 1
    client._get_headers = lambda content_type="application/json": {"Authorization": "Bearer t"}
    return client


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("clients.jamf.time.sleep", lambda s: None)


def test_redeploy_post_is_not_resent_after_a_timeout():
    session = FakeSession(requests.exceptions.ReadTimeout("lost reply"), SimpleNamespace(status_code=200))
    assert _client(session).redeploy_management_framework(5) is None
    assert len(session.urls) == 1


def test_redeploy_post_is_not_resent_after_a_server_error():
    resp = MagicMock(status_code=500)
    resp.raise_for_status.side_effect = requests.exceptions.HTTPError("500")
    session = FakeSession(resp, SimpleNamespace(status_code=200))
    assert _client(session).redeploy_management_framework(5) is None
    assert len(session.urls) == 1


def test_redeploy_post_still_retries_when_throttled():
    ok = MagicMock(status_code=200)
    ok.json.return_value = {"commandUuid": "u"}
    session = FakeSession(SimpleNamespace(status_code=429, headers={}), ok)
    assert _client(session).redeploy_management_framework(5) == {"commandUuid": "u"}
    assert len(session.urls) == 2


def test_get_still_retries_after_a_timeout():
    ok = MagicMock(status_code=200)
    session = FakeSession(requests.exceptions.ReadTimeout("x"), ok)
    assert _client(session)._request("GET", "/x") is ok
    assert len(session.urls) == 2


def test_serial_and_group_are_quoted_in_the_path():
    session = FakeSession(SimpleNamespace(status_code=404), SimpleNamespace(status_code=404))
    client = _client(session)
    client.get_computer_by_serial("A/../B 1")
    client.get_dynamic_group_by_id("4/../2")
    assert session.urls[0][1].endswith("/serialnumber/A%2F..%2FB%201")
    assert session.urls[1][1].endswith("/computergroups/id/4%2F..%2F2")


def _module(jamf):
    module = WakeUpModule.__new__(WakeUpModule)
    module.jamf = jamf
    module.default_group_id = ""
    return module


def test_repeated_serials_are_woken_once():
    jamf = MagicMock()
    jamf.get_computer_by_serial.return_value = {"general": {"id": 7}}
    jamf.redeploy_management_framework.return_value = {"commandUuid": "u"}
    results = _module(jamf).wake_serials(["ABC", "abc", " ABC ", "# skip", ""], dry_run=False)
    assert results["total"] == 1
    jamf.get_computer_by_serial.assert_called_once()
    jamf.redeploy_management_framework.assert_called_once_with(7)


def test_repeated_group_members_are_woken_once():
    jamf = MagicMock()
    jamf.get_dynamic_group_by_id.return_value = [{"id": 3}, {"id": "3"}, {"id": 4}]
    jamf.redeploy_management_framework.return_value = {"commandUuid": "u"}
    results = _module(jamf).wake_group("9", dry_run=False)
    assert results["total"] == 2


def test_dry_run_sends_nothing():
    jamf = MagicMock()
    jamf.get_computer_by_serial.return_value = {"general": {"id": 7}}
    results = _module(jamf).wake_serial("ABC", dry_run=True)
    assert results["details"][0]["status"] == "dry-run"
    jamf.redeploy_management_framework.assert_not_called()
