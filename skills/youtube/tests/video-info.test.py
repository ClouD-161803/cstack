#!/usr/bin/env python3
import contextlib
import importlib.util
import io
import json
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures"
spec = importlib.util.spec_from_file_location("video_info", HERE.parent / "scripts/video_info.py")
video_info = importlib.util.module_from_spec(spec)
spec.loader.exec_module(video_info)
VID = "dQw4w9WgXcQ"


class VideoIds(unittest.TestCase):
    def test_every_accepted_form(self):
        for given in (VID, "https://www.youtube.com/watch?v=%s&t=42s" % VID, "youtube.com/watch?feature=x&v=%s" % VID,
                      "https://youtu.be/%s?si=abc" % VID, "https://m.youtube.com/shorts/%s" % VID,
                      "https://www.youtube.com/embed/%s" % VID, "https://www.youtube.com/live/%s" % VID):
            self.assertEqual(video_info.video_id(given), VID, given)

    def test_anything_else_is_refused(self):
        for bad in ("", "short", "https://example.com/watch?v=%s" % VID, "https://www.youtube.com/@channel",
                    "https://www.youtube.com/watch?v=%s;ls" % VID):
            with self.assertRaises(video_info.Failure, msg=bad):
                video_info.video_id(bad)


class Commands(unittest.TestCase):
    def run_main(self, answers):
        def fake_fetch(url):
            for prefix, name in answers:
                if url.startswith(prefix):
                    return (FIX / name).read_bytes()
            raise video_info.Failure("HTTP 404 from %s" % url)

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(video_info, "fetch", fake_fetch), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = video_info.main(["https://youtu.be/" + VID])
        return code, out.getvalue(), err.getvalue()

    def test_oembed_and_watch_page_together(self):
        code, out, err = self.run_main([(video_info.OEMBED, "oembed.json"), (video_info.WATCH, "watch.html")])
        self.assertEqual(code, 0, err)
        record = json.loads(out)
        self.assertEqual((record["title"], record["channel"], record["channel_url"]),
                         ("Rick Astley - Never Gonna Give You Up (Official Video) (4K Remaster)", "Rick Astley",
                          "https://www.youtube.com/@RickAstleyYT"))
        self.assertEqual((record["published"], record["duration"], record["duration_seconds"], record["category"], record["watch_page"]),
                         ("2009-10-24", "3:33", 213, "Music", True))
        self.assertGreater(record["views"], 10 ** 9)
        self.assertTrue(record["description"].startswith("The official video for"))

    def test_oembed_alone_when_the_watch_page_fails(self):
        code, out, _ = self.run_main([(video_info.OEMBED, "oembed.json")])
        record = json.loads(out)
        self.assertEqual((code, record["title"][:11], record["duration"], record["watch_page"]), (0, "Rick Astley", None, False))

    def test_nothing_found_exits_1_on_stderr(self):
        code, out, err = self.run_main([])
        self.assertEqual((code, out), (1, ""))
        self.assertIn("video_info: no information on " + VID, err)

    def test_clock(self):
        self.assertEqual([video_info.clock(seconds) for seconds in (0, 213, 3600, 3725)], ["0:00", "3:33", "1:00:00", "1:02:05"])


if __name__ == "__main__":
    unittest.main()
