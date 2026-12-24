"""The local writer: only checked text is shown, and nothing it does can break an upload or leave this machine."""

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.offline_check import no_internet, run
from api.settings import WriterCfg
from api.writer import Writer
from ooty_data.explain import EXAMPLES, check, facts, names_of
from tests.conftest import make_settings, wait_job, wait_ready
from tests.jobs.test_live import wav_bytes

SPECIES = ["Common Tree Frog", "Polypedates maculatus", "Bronzed Frog", "Leopard"]
KNOWN = {"outcome": "known species", "species": "Common Tree Frog", "chance": "91%", "confidence": "high",
         "sound_evidence": "1.2 to 3.4 seconds, 2.1 to 4.3 kHz"}  # fmt: skip
STRANGE = {"outcome": "unfamiliar biological", "closest_known": "Bronzed Frog", "similarity": "0.41"}
UNSURE = {"outcome": "ambiguous", "candidates": ["Common Tree Frog", "Bronzed Frog"], "would_help": ["a photo"]}
NOISE = {"outcome": "noise or false trigger", "noise_chance": "88%", "sounds_like": ["rain"]}


@pytest.mark.parametrize(
    ("text", "fact"),
    [
        (
            "This is a Common Tree Frog, with a 91% chance and high confidence. The call is at 1.2 to 3.4 seconds.",
            KNOWN,
        ),
        (
            "An unfamiliar animal. The closest known is the Bronzed Frog, similarity 0.41, which is not a match.",
            STRANGE,
        ),
        ("This one is ambiguous: Common Tree Frog or Bronzed Frog. It would help to have a photo.", UNSURE),
        ("This is noise or a false trigger, with a chance of 88%. It sounds like rain.", NOISE),
    ],
)
def test_true_text_passes(text, fact):
    assert check(text, fact, SPECIES) == []


@pytest.mark.parametrize(
    ("text", "fact", "why"),
    [
        ("This is a Common Tree Frog, with a 97% chance and high confidence.", KNOWN, "numbers"),
        ("This is a Common Tree Frog, 91% chance, high confidence, heard near a Leopard.", KNOWN, "species"),
        ("This is a Common Tree Frog, 91% chance, high confidence, not a gecko.", KNOWN, "animals"),
        ("This is a Common Tree Frog, 91% chance, high confidence, recorded at Mukurthi.", KNOWN, "names"),
        ("This is a Common Tree Frog, 91% chance, high confidence. The call is typical of it.", KNOWN, "beyond"),
        ("This is ambiguous: Common Tree Frog or Bronzed Frog. The photo suggests the first.", UNSURE, "beyond"),
        ("This is ambiguous: a Common Tree Frog from the photo or a Bronzed Frog.", UNSURE, "alone points to"),
        ("This is a Common Tree Frog, with a 91% chance, and nothing else to report.", KNOWN, "confidence band"),
        ("This is a Common Tree Frog, 91% chance, high confidence, heard with three others.", KNOWN, "count"),
        ("This unfamiliar call is a Bronzed Frog with a similarity of 0.41 to the reference.", STRANGE, "not a match"),
        ("This unfamiliar call is probably a new species that nobody has recorded before.", STRANGE, "overstated"),
        ("The recording belongs to a Bronzed Frog and that is not a match at 0.41.", STRANGE, "unfamiliar"),
        ("This is ambiguous, but it is most likely the Bronzed Frog in this recording.", UNSURE, "candidates"),
        ("The recording was started by rain, with a chance of 88% in this case.", NOISE, "noise"),
        ("**Noise** or a false trigger, with a chance of 88%, and it sounds like rain.", NOISE, "formatting"),
    ],
)
def test_wrong_text_is_caught(text, fact, why):
    assert any(why in p for p in check(text, fact, SPECIES)), check(text, fact, SPECIES)


def test_the_examples_pass_their_own_check():
    for fact, text in EXAMPLES.values():
        assert check(text, fact, SPECIES) == []


# ---------------------------------------------------------------- a stand-in for Ollama
class Fake:
    """Answers like Ollama. `say(facts)` gives the text; `tags` are the installed models."""

    def __init__(self):
        self.say, self.tags, self.delay, self.asked = honest, [{"name": "m:1"}], 0.0, []
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, body):
                raw = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                self._send({"models": fake.tags})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.asked.append(body)
                time.sleep(fake.delay)
                if "messages" not in body:
                    return self._send({"done": True})
                asked = body["messages"][3 if len(body["messages"]) > 2 else 0]["content"].split("Facts:\n")[1]
                text = fake.say(json.JSONDecoder().raw_decode(asked)[0])
                content = text if isinstance(text, bytes) else json.dumps({"text": text})
                try:
                    self._send({"message": {"content": content if isinstance(content, str) else content.decode()}})
                except OSError:
                    pass  # the writer stopped waiting

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.cfg = WriterCfg(url=f"http://127.0.0.1:{self.srv.server_port}", model="m:1", timeout_s=5)


def honest(f: dict) -> str:
    if f["outcome"] == "known species":
        return f"This is a {f['species']}, with a chance of {f['chance']} and {f['confidence']} confidence."
    if f["outcome"] == "unfamiliar biological":
        return "This is an unfamiliar signal. It does not match any species the models were trained on."
    if f["outcome"] == "ambiguous":
        return f"This one is ambiguous, because {f['reason']}. Someone should look again."
    return f"This is noise or a false trigger, with a chance of {f['noise_chance']}."


@pytest.fixture
def ollama():
    f = Fake()
    yield f
    f.srv.shutdown()


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    from api.main import make_store

    return make_store(make_settings(tmp_path_factory.mktemp("w"), n_obs=80))


def one_of(store, bucket):
    return next(o for o in store.d["observations"].values() if o["fusion"]["bucket"] == bucket)


@pytest.mark.parametrize("bucket", ["known", "unfamiliar", "ambiguous", "noise"])
def test_honest_model_is_shown(ollama, store, bucket):
    obs = one_of(store, bucket)
    ex, note = Writer(ollama.cfg, names_of(store.species_raw())).explain(obs)
    assert ex["source"] == "local", note
    assert ex["en"] == honest(facts(obs)) and ex["evidence"] == obs["explanation"]["evidence"]
    sent = ollama.asked[-1]
    assert sent["think"] is False and sent["options"]["temperature"] == 0 and sent["format"]["required"] == ["text"]


def test_bad_answers_keep_the_template(ollama, store):
    obs, w = one_of(store, "known"), Writer(ollama.cfg, names_of(store.species_raw()))
    for say in (lambda f: honest(f) + " Seen 7 times.", lambda f: b"not json", lambda f: ""):
        ollama.say, ollama.asked = say, []
        ex, note = w.explain(obs)
        assert ex == obs["explanation"] and note.startswith("template:")
        assert len(ollama.asked) <= 2


def test_second_try_gets_the_problems(ollama, store):
    obs, tries = one_of(store, "known"), []

    def say(f):
        tries.append(1)
        return honest(f) + (" Seen 7 times." if len(tries) == 1 else "")

    ollama.say = say
    ex, _ = Writer(ollama.cfg, names_of(store.species_raw())).explain(obs)
    assert ex["source"] == "local" and len(tries) == 2
    assert "numbers not in the facts" in ollama.asked[-1]["messages"][-1]["content"]


def test_only_a_model_on_this_machine(ollama, store):
    obs = one_of(store, "known")
    away = Writer(ollama.cfg.model_copy(update={"url": "http://example.com:11434"}))
    assert not away.status()[0] and away.explain(obs)[0] == obs["explanation"]
    ollama.tags = [{"name": "m:1", "remote_host": "https://ollama.com"}]
    assert "cloud" in Writer(ollama.cfg).status()[1]
    ollama.tags = []
    assert "ollama pull" in Writer(ollama.cfg).status()[1]
    closed = Writer(ollama.cfg.model_copy(update={"url": "http://127.0.0.1:9"}))
    assert "not running" in closed.status()[1]


def test_label_of_the_adaption_model(ollama, store):
    w = Writer(ollama.cfg.model_copy(update={"trained_with_adaption": True}), names_of(store.species_raw()))
    assert w.explain(one_of(store, "noise"))[0]["source"] == "adaption_local"


# ---------------------------------------------------------------- in the app
def _upload(c):
    r = c.post("/api/analyze", files={"file": ("frog_call.wav", wav_bytes(), "audio/wav")})
    j = wait_job(c, r.json()["job"])
    assert j["status"] == "done", j
    return c.get(f"/api/observations/{j['result_ref']}").json(), j["result_ref"]


def test_upload_is_explained_on_this_machine(tmp_path, ollama):
    with TestClient(create_app(make_settings(tmp_path, n_obs=20, writer=ollama.cfg.model_dump()))) as c:
        wait_ready(c)
        assert c.get("/api/health").json()["writer"] == {"ready": True, "model": "m:1", "detail": "m:1"}
        obs, oid = _upload(c)
        assert obs["explanation"]["source"] == "local"
        assert "Written offline on this laptop" in c.get(f"/api/dossier/observation/{oid}").text


def test_a_name_withdrawn_by_the_place_check_keeps_its_reason(tmp_path, ollama, monkeypatch):
    from ooty_models_stub import ObservationResult, StubModels

    run = StubModels.analyze

    def far(self, path, meta):
        for ev in run(self, path, meta):
            if isinstance(ev, ObservationResult):
                ev.row.update(bucket="ambiguous", reason="conflict", place_flag="range_anomaly", place_km=13970)
            yield ev

    monkeypatch.setattr(StubModels, "analyze", far)
    with TestClient(create_app(make_settings(tmp_path, n_obs=20, writer=ollama.cfg.model_dump()))) as c:
        wait_ready(c)
        ex = _upload(c)[0]["explanation"]
        assert ex["source"] == "template" and "13970 km" in ex["en"]


def test_the_answer_does_not_wait_for_its_text(tmp_path, ollama):
    ollama.delay = 2
    with TestClient(create_app(make_settings(tmp_path, n_obs=20, writer=ollama.cfg.model_dump()))) as c:
        wait_ready(c)
        job = c.post("/api/analyze", files={"file": ("frog_call.wav", wav_bytes(), "audio/wav")}).json()["job"]
        early = None
        for _ in range(200):
            if (r := c.get("/api/observations/obs_live_1")).status_code == 200:
                early = r.json()["explanation"]["source"]
                break
            time.sleep(0.02)
        assert early == "template" and wait_job(c, job)["status"] == "done"
        assert c.get("/api/observations/obs_live_1").json()["explanation"]["source"] == "local"


def test_a_chainsaw_is_never_lost(tmp_path, ollama, monkeypatch):
    from ooty_models_stub import ObservationResult, StubModels

    run = StubModels.analyze

    def saw(self, path, meta):
        for ev in run(self, path, meta):
            if isinstance(ev, ObservationResult):
                ev.row.update(bucket="noise", noise_class="chainsaw")
            yield ev

    monkeypatch.setattr(StubModels, "analyze", saw)
    with TestClient(create_app(make_settings(tmp_path, n_obs=20, writer=ollama.cfg.model_dump()))) as c:
        wait_ready(c)
        ex = _upload(c)[0]["explanation"]
        assert ex["source"] == "local" and ex["en"].endswith("It is possibly a chainsaw.")


def test_upload_works_when_the_writer_is_slow(tmp_path, ollama):
    ollama.delay = 3
    cfg = ollama.cfg.model_dump() | {"timeout_s": 1.2}
    with TestClient(create_app(make_settings(tmp_path, n_obs=20, writer=cfg))) as c:
        wait_ready(c)
        assert _upload(c)[0]["explanation"]["source"] == "template"


# ---------------------------------------------------------------- the offline check
def test_guard_refuses_and_records():
    with no_internet() as refused:
        for call in (
            lambda: socket.create_connection(("192.0.2.1", 80), timeout=1),
            lambda: socket.getaddrinfo("example.com", 443),
        ):
            with pytest.raises(OSError, match="refused"):
                call()
        socket.getaddrinfo("localhost", 80)
    assert set(refused) == {"192.0.2.1", "example.com"}


def test_offline_check_passes_and_fails(tmp_path, ollama):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text('<script src="/assets/a.js"></script>')
    (dist / "assets" / "a.js").write_text("1")
    s = make_settings(tmp_path, n_obs=20, render=True, writer=ollama.cfg.model_dump(), chromium="no-such-browser")
    got = {c["check"].strip(): c for c in run(s)}
    assert not [c for c in got.values() if c["status"] == "fail"], got
    assert got["its explanation"]["status"] == "ok" and got["outside connections"]["detail"] == "none attempted"

    (dist / "index.html").write_text('<script src="https://cdn.example/a.js"></script>')
    from ooty_models_stub import load_models

    class Phones(type(load_models("stub"))):
        def analyze(self, path, meta):
            try:
                socket.create_connection(("192.0.2.1", 80), timeout=1)
            except OSError:
                pass
            yield from super().analyze(path, meta)

    got = {c["check"].strip(): c for c in run(s, models_factory=Phones)}
    assert got["outside connections"]["status"] == "fail" and "192.0.2.1" in got["outside connections"]["detail"]
    assert got["dashboard files"]["status"] == "fail"
