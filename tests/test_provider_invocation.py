import threading
import time

import pytest

from runtime.provider_connections import ProviderConnectionOwner
from runtime.provider_consent import (
    ConsentExpiredError, ConsentRequiredError, ConsentRevokedError, ProviderConsentOwner,
)
from runtime.provider_invocation import (
    CredentialUnavailableError, FakeEchoTransport, NullProviderTransport,
    ProviderCancelledError, ProviderInvocationOwner, ProviderInvocationValidationError,
    ProviderTimeoutError, ProviderUnavailableError,
)
from runtime.secret_store import SecretStore

PROFILE_ID = "profile_invoke_test"
PROFILE_GENERATION = 1


class FakeKeyring:
    priority = 1

    def __init__(self):
        self.values = {}

    def get_password(self, service, username):
        return self.values.get((service, username))

    def set_password(self, service, username, password):
        self.values[(service, username)] = password

    def delete_password(self, service, username):
        self.values.pop((service, username), None)


class SpyTransport:
    def __init__(self, result=("spy response", "spy-model/1")):
        self.calls = []
        self.result = result

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        return self.result


def make_stack(tmp_path, transport=None, *, with_credential=True):
    profile_root = tmp_path / "state" / "profiles" / PROFILE_ID / str(PROFILE_GENERATION)
    profile_root.mkdir(parents=True, mode=0o700)
    store = SecretStore(backend=FakeKeyring())
    connections = ProviderConnectionOwner(tmp_path / "state", PROFILE_ID, PROFILE_GENERATION, store)
    if with_credential:
        connections.set_credential("openai", "test-secret-value-not-real")
    consent = ProviderConsentOwner(tmp_path / "state", PROFILE_ID, PROFILE_GENERATION)
    invoker = ProviderInvocationOwner(
        consent_owner=consent,
        connections_owner=connections,
        secret_store=store,
        profile_id=PROFILE_ID,
        profile_generation=PROFILE_GENERATION,
        transport=transport,
    )
    return invoker, consent, connections, store


def grant_read(consent):
    return consent.grant("openai", "summarize", ["workspace.read"], 3600)


def test_fake_success_with_context_and_no_secret_leak(tmp_path):
    invoker, consent, _c, _s = make_stack(tmp_path, FakeEchoTransport())
    receipt = grant_read(consent)
    result = invoker.invoke(
        provider_id="openai", purpose="summarize", prompt="Summarize this",
        required_scopes={"workspace.read"},
        consent_receipt_id=receipt["receipt_id"],
        context_blocks=((("docs", "note.txt"), "context body"),),
    )
    assert result.model == "fake-echo/1"
    assert "fake provider:openai" in result.text
    assert result.consent_receipt_id == receipt["receipt_id"]
    assert result.context_refs == ("docs/note.txt",)
    assert "test-secret-value-not-real" not in repr(result)
    assert "test-secret-value-not-real" not in result.text


def test_no_consent_denied_before_transport(tmp_path):
    spy = SpyTransport()
    invoker, _consent, _c, _s = make_stack(tmp_path, spy)
    with pytest.raises(ConsentRequiredError):
        invoker.invoke(provider_id="openai", purpose="summarize", prompt="hi")
    assert spy.calls == []


def test_revoked_and_expired_consent_denied_before_transport(tmp_path):
    spy = SpyTransport()
    invoker, consent, _c, _s = make_stack(tmp_path, spy)
    receipt = grant_read(consent)
    consent.revoke(receipt["receipt_id"])
    with pytest.raises(ConsentRevokedError):
        invoker.invoke(
            provider_id="openai", purpose="summarize", prompt="hi",
            consent_receipt_id=receipt["receipt_id"],
        )
    assert spy.calls == []


def test_missing_credential_denied_before_transport(tmp_path):
    spy = SpyTransport()
    invoker, consent, _c, _s = make_stack(tmp_path, spy, with_credential=False)
    grant_read(consent)
    with pytest.raises(CredentialUnavailableError):
        invoker.invoke(provider_id="openai", purpose="summarize", prompt="hi")
    assert spy.calls == []


def test_context_requires_read_scope(tmp_path):
    spy = SpyTransport()
    invoker, consent, _c, _s = make_stack(tmp_path, spy)
    consent.grant("openai", "summarize", ["workspace.write"], 3600)
    with pytest.raises(ConsentRequiredError):
        invoker.invoke(
            provider_id="openai", purpose="summarize", prompt="hi",
            required_scopes={"workspace.read"},
            context_blocks=((("a.txt",), "data"),),
        )
    assert spy.calls == []


def test_cancel_before_and_during_transport(tmp_path):
    spy = SpyTransport()
    invoker, consent, _c, _s = make_stack(tmp_path, spy)
    grant_read(consent)
    preset = threading.Event()
    preset.set()
    with pytest.raises(ProviderCancelledError):
        invoker.invoke(
            provider_id="openai", purpose="summarize", prompt="hi", cancel_event=preset,
        )
    assert spy.calls == []

    class CancellingTransport:
        def complete(self, *, cancel_event, **kwargs):
            cancel_event.set()
            return "late response", "spy-model/1"

    invoker2, consent2, _c2, _s2 = make_stack(tmp_path / "second", CancellingTransport())
    grant_read(consent2)
    with pytest.raises(ProviderCancelledError):
        invoker2.invoke(
            provider_id="openai", purpose="summarize", prompt="hi",
            cancel_event=threading.Event(),
        )


def test_timeout_after_transport_returns(tmp_path):
    class SlowTransport:
        def complete(self, **kwargs):
            time.sleep(0.2)
            return "slow", "spy-model/1"

    invoker, consent, _c, _s = make_stack(tmp_path, SlowTransport())
    grant_read(consent)
    with pytest.raises(ProviderTimeoutError):
        invoker.invoke(
            provider_id="openai", purpose="summarize", prompt="hi", timeout_seconds=0.05,
        )


def test_default_transport_unavailable_and_errors_sanitized(tmp_path):
    invoker, consent, _c, _s = make_stack(tmp_path, None)
    grant_read(consent)
    with pytest.raises(ProviderUnavailableError):
        invoker.invoke(provider_id="openai", purpose="summarize", prompt="hi")

    class ExplodingTransport:
        def complete(self, **kwargs):
            raise RuntimeError("boom with test-secret-value-not-real inside")

    invoker2, consent2, _c2, _s2 = make_stack(tmp_path / "second", ExplodingTransport())
    grant_read(consent2)
    with pytest.raises(ProviderUnavailableError) as excinfo:
        invoker2.invoke(provider_id="openai", purpose="summarize", prompt="hi")
    assert "boom" not in str(excinfo.value)
    assert "test-secret" not in str(excinfo.value)


def test_validation_bounds(tmp_path):
    invoker, consent, _c, _s = make_stack(tmp_path, SpyTransport())
    grant_read(consent)
    with pytest.raises(ProviderInvocationValidationError):
        invoker.invoke(provider_id="unknown", purpose="summarize", prompt="hi")
    with pytest.raises(ProviderInvocationValidationError):
        invoker.invoke(provider_id="openai", purpose="summarize", prompt="")
    with pytest.raises(ProviderInvocationValidationError):
        invoker.invoke(provider_id="openai", purpose="summarize", prompt="x" * 16385)
    with pytest.raises(ProviderInvocationValidationError):
        invoker.invoke(provider_id="openai", purpose="summarize", prompt="hi", timeout_seconds=0)
    with pytest.raises(ProviderInvocationValidationError):
        invoker.invoke(provider_id="openai", purpose="summarize", prompt="hi", timeout_seconds=121)
    with pytest.raises(ProviderInvocationValidationError):
        invoker.invoke(
            provider_id="openai", purpose="summarize", prompt="hi",
            required_scopes={"workspace.read"},
            context_blocks=tuple((("a.txt",), "x") for _ in range(17)),
        )
    with pytest.raises(ProviderInvocationValidationError):
        invoker.invoke(
            provider_id="openai", purpose="summarize", prompt="hi",
            required_scopes={"workspace.read"},
            context_blocks=((("a.txt",), "x" * 262145),),
        )
    with pytest.raises(ProviderInvocationValidationError):
        invoker.invoke(
            provider_id="openai", purpose="summarize", prompt="hi",
            required_scopes={"workspace.read"},
            context_blocks=((("..", "a.txt"), "x"),),
        )


def test_profile_mismatch_between_owners_rejected(tmp_path):
    _invoker, consent, connections, store = make_stack(tmp_path, SpyTransport())
    with pytest.raises(ProviderInvocationValidationError):
        ProviderInvocationOwner(
            consent_owner=consent,
            connections_owner=connections,
            secret_store=store,
            profile_id=PROFILE_ID,
            profile_generation=PROFILE_GENERATION + 1,
            transport=SpyTransport(),
        )


def test_proposal_confirm_write_success_and_single_use(tmp_path):
    invoker, consent, _c, _s = make_stack(tmp_path, SpyTransport(result=("proposal text", "spy-model/1")))
    receipt = consent.grant("openai", "summarize", ["workspace.read", "workspace.write"], 3600)
    result = invoker.invoke(
        provider_id="openai", purpose="summarize", prompt="Draft",
        required_scopes={"workspace.read"}, consent_receipt_id=receipt["receipt_id"],
    )
    assert result.proposal_id.startswith("proposal-")
    writes = []
    outcome = invoker.confirm_write(
        result.proposal_id, ("proposals", "reply.txt"),
        lambda components, data: writes.append((components, data)),
    )
    assert writes == [(("proposals", "reply.txt"), b"proposal text")]
    assert outcome["written"] is True
    assert outcome["bytes_written"] == len(b"proposal text")
    assert outcome["destination_relative_path"] == "proposals/reply.txt"
    with pytest.raises(ProviderInvocationValidationError):
        invoker.confirm_write(
            result.proposal_id, ("again.txt",),
            lambda components, data: writes.append((components, data)),
        )
    assert len(writes) == 1


def test_proposal_write_requires_write_scope_and_surviving_consent(tmp_path):
    invoker, consent, _c, _s = make_stack(tmp_path, SpyTransport())
    read_receipt = grant_read(consent)
    result = invoker.invoke(
        provider_id="openai", purpose="summarize", prompt="hi",
        consent_receipt_id=read_receipt["receipt_id"],
    )
    writes = []
    with pytest.raises(ConsentRequiredError):
        invoker.confirm_write(result.proposal_id, ("a.txt",), lambda c, d: writes.append((c, d)))
    assert writes == []

    invoker2, consent2, _c2, _s2 = make_stack(tmp_path / "second", SpyTransport())
    both = consent2.grant("openai", "summarize", ["workspace.read", "workspace.write"], 3600)
    result2 = invoker2.invoke(
        provider_id="openai", purpose="summarize", prompt="hi",
        consent_receipt_id=both["receipt_id"],
    )
    consent2.revoke(both["receipt_id"])
    with pytest.raises(ConsentRevokedError):
        invoker2.confirm_write(result2.proposal_id, ("a.txt",), lambda c, d: writes.append((c, d)))
    assert writes == []


def test_proposal_expiry_and_write_failure_retry(tmp_path):
    invoker, consent, _c, _s = make_stack(tmp_path, SpyTransport(result=("draft", "spy-model/1")))
    receipt = consent.grant("openai", "summarize", ["workspace.read", "workspace.write"], 3600)
    fake_now = [time.monotonic()]
    invoker._monotonic = lambda: fake_now[0]
    result = invoker.invoke(
        provider_id="openai", purpose="summarize", prompt="hi",
        consent_receipt_id=receipt["receipt_id"],
    )

    def failing_write(components, data):
        raise RuntimeError("injected write failure")

    with pytest.raises(RuntimeError):
        invoker.confirm_write(result.proposal_id, ("a.txt",), failing_write)
    writes = []
    outcome = invoker.confirm_write(
        result.proposal_id, ("a.txt",), lambda c, d: writes.append((c, d))
    )
    assert outcome["written"] is True and writes == [(("a.txt",), b"draft")]

    second = invoker.invoke(
        provider_id="openai", purpose="summarize", prompt="hi again",
        consent_receipt_id=receipt["receipt_id"],
    )
    fake_now[0] += 601
    with pytest.raises(ProviderInvocationValidationError):
        invoker.confirm_write(second.proposal_id, ("b.txt",), lambda c, d: writes.append((c, d)))


def test_proposal_component_validation(tmp_path):
    invoker, consent, _c, _s = make_stack(tmp_path, SpyTransport())
    receipt = consent.grant("openai", "summarize", ["workspace.write"], 3600)
    result = invoker.invoke(
        provider_id="openai", purpose="summarize", prompt="hi",
        consent_receipt_id=receipt["receipt_id"],
    )
    writes = []
    for bad in [(), ("..", "x"), ("a/b",), ("",), ("a\\b",)]:
        with pytest.raises(ProviderInvocationValidationError):
            invoker.confirm_write(result.proposal_id, bad, lambda c, d: writes.append((c, d)))
    assert writes == []
