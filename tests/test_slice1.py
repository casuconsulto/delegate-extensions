import importlib.util
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "contract"))
from envelope import make_envelope, spec_hash, check_envelope  # noqa: E402


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


yt = load("yt_worker", os.path.join(ROOT, "extensions/youtube-upload/worker.py"))
kr = load("kr_worker", os.path.join(ROOT, "extensions/kinesys-render/worker.py"))


def yt_spec(tmp):
    video = os.path.join(tmp, "v.mp4")
    with open(video, "wb") as f:
        f.write(b"\0" * 1024)
    return {"file": video, "title": "re% - ozmos", "description": "desc",
            "playlist": "PL123", "synthetic": True,
            "idempotency_key": "re-hal-dll-v2"}


def approval(spec, by="oz", at=None):
    return {"spec_hash": spec_hash(spec), "approved_by": by,
            "approved_at": int(time.time()) if at is None else at,
            "proposal_id": "p1"}


class TestContract(unittest.TestCase):
    def test_hash_stable_and_field_sensitive(self):
        a = {"x": 1, "y": 2}
        self.assertEqual(spec_hash(a), spec_hash({"y": 2, "x": 1}))
        self.assertNotEqual(spec_hash(a), spec_hash({"x": 1, "y": 3}))

    def test_approval_binding(self):
        spec = {"a": 1}
        env = make_envelope("youtube-upload", "upload", spec,
                            approval=approval(spec))
        self.assertTrue(check_envelope(env)[0])
        env["spec"] = {"a": 2}
        self.assertFalse(check_envelope(env)[0])

    def test_stale_approval_refused(self):
        spec = {"a": 1}
        env = make_envelope("youtube-upload", "upload", spec,
                            approval=approval(spec, at=int(time.time()) - 90000))
        self.assertFalse(check_envelope(env)[0])


class TestYoutubeWorker(unittest.TestCase):
    def test_dry_run_validates_no_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = yt_spec(tmp)
            env = make_envelope("youtube-upload", "upload", spec, dry_run=True)
            result = yt.handle(env, os.path.join(tmp, "ledger.jsonl"))
            self.assertEqual(result["status"], "validated")
            self.assertIn("--synthetic", result["argv"])
            self.assertEqual(result["file_bytes"], 1024)

    def test_upload_without_approval_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = yt_spec(tmp)
            env = make_envelope("youtube-upload", "upload", spec)
            result = yt.handle(env, os.path.join(tmp, "ledger.jsonl"))
            self.assertEqual(result["status"], "refused")

    def test_unknown_field_and_missing_file_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = yt_spec(tmp)
            spec["shell"] = "rm -rf"
            env = make_envelope("youtube-upload", "validate", spec, dry_run=True)
            self.assertEqual(
                yt.handle(env, os.path.join(tmp, "l.jsonl"))["status"], "refused")
            spec = yt_spec(tmp)
            spec["file"] = os.path.join(tmp, "nope.mp4")
            env = make_envelope("youtube-upload", "validate", spec, dry_run=True)
            self.assertEqual(
                yt.handle(env, os.path.join(tmp, "l.jsonl"))["status"], "refused")

    def test_idempotent_duplicate_not_reexecuted(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = yt_spec(tmp)
            ledger = os.path.join(tmp, "ledger.jsonl")
            calls = []

            class Proc:
                returncode = 0
                stdout = 'noise {"id": "abc", "url": "https://youtu.be/abc", "privacyStatus": "public"}'
                stderr = ""

            def runner(argv, **kw):
                calls.append(argv)
                return Proc()

            env = make_envelope("youtube-upload", "upload", spec,
                                approval=approval(spec))
            first = yt.handle(env, ledger, runner=runner)
            second = yt.handle(env, ledger, runner=runner)
            self.assertEqual(first["status"], "uploaded")
            self.assertEqual(first["video_id"], "abc")
            self.assertEqual(second["status"], "duplicate")
            self.assertEqual(len(calls), 1)


class TestKinesysWorker(unittest.TestCase):
    def test_validate_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            play = os.path.join(tmp, "a.play")
            audio = os.path.join(tmp, "a.mp3")
            open(play, "w").close()
            open(audio, "w").close()
            spec = {"playbook": play, "audio": audio,
                    "out": os.path.join(tmp, "o.mp4"),
                    "idempotency_key": "k1"}
            env = make_envelope("kinesys-render", "validate", spec, dry_run=True)
            self.assertEqual(kr.handle(env)["status"], "validated")
            env = make_envelope("kinesys-render", "render", spec)
            self.assertEqual(kr.handle(env)["status"], "refused")


class TestManifests(unittest.TestCase):
    def test_manifests_parse_and_panes_registered(self):
        for name in ("youtube-upload", "kinesys-render"):
            with open(os.path.join(ROOT, "extensions", name, "manifest.json")) as f:
                manifest = json.load(f)
            self.assertEqual(manifest["name"], name)
            self.assertIn("control_surface", manifest)
        with open(os.path.join(ROOT, "infra", "registration.json")) as f:
            reg = json.load(f)
        self.assertEqual(len(reg["panes"]), 2)


if __name__ == "__main__":
    unittest.main()
