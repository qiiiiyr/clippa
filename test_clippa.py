"""Self-check for the offline parts of clippa: python test_clippa.py (needs ffmpeg; no keys, no network)."""
import contextlib
import io
import json
import re
import subprocess
import tempfile
from pathlib import Path

import clippa
import dashboard

# every setting the bot reads is passed on by the workflow (a variable set on GitHub was silently ignored)
workflow = (Path(__file__).resolve().parent / ".github/workflows/clip.yml").read_text()
for name in set(re.findall(r'env\("([A-Z_]+)"', Path(clippa.__file__).read_text())):
    assert f"          {name}: " in workflow, f"{name} is read by clippa.py but not passed in clip.yml"

# peaks: highest first, never two inside one moment
heat = [{"start_time": t, "end_time": t + 10, "value": v} for t, v in [(0, .1), (100, 1), (110, .9), (500, .8)]]
assert [round(p) for p, _ in clippa.peaks(heat)] == [105, 505]

# rank: hottest niche first, by Twitch category or by name in the YouTube title; unknown niche last
niches = [{"id": "1", "name": "Minecraft"}, {"id": "2", "name": "Chess"}]
moments = [{"title": "random", "views": 9e9}, {"title": "x", "game_id": "2", "views": 5},
           {"title": "MINECRAFT hardcore", "views": 1}]
# no game (YouTube, or a game outside the top 20) goes first, however few views; then the hottest niche first
assert [m.get("niche") for m in clippa.rank(moments, niches)] == [None, "1", "2"]
assert [m["views"] for m in clippa.rank([{"title": "a", "views": 5}, {"title": "b", "views": 9e6}], niches)] == [9e6, 5]
# whole words only, tags count too: "Start" is not the niche "Art", a "chess" tag is the niche "Chess"
art = [{"id": "3", "name": "Art"}, {"id": "2", "name": "Chess"}]
assert [m["niche"] for m in clippa.rank([{"title": "Start of the week", "views": 1},
                                         {"title": "Day 3", "tags": ["chess"], "views": 1}], art)] == [None, "2"]

# seen_before: same stream within 90 s counts as the same moment
seen = [{"url": "a", "start": 100}]
assert clippa.seen_before({"url": "a", "start": 150}, seen)
assert not clippa.seen_before({"url": "a", "start": 300}, seen)
assert not clippa.seen_before({"url": "b", "start": 100}, seen)

# blocklist: whole words in any case; normal words that contain them are fine
for bad in ["nude", "NUDES lol", "ohne says GTA 6 beats porn", "Sexy dance", "what the fuck", "BIKINI STREAM",
            "gooner arc", "twerking in vc", "Topless?!"]:
    assert clippa.blocked({"title": bad}), bad
for fine in ["MANDY WALKED IN", "Essex trip", "Dickens novel", "Scunthorpe", "shitake? no, shiitake", "The Goonies", "Bikinibottom speedrun"]:
    assert not clippa.blocked({"title": fine}), fine

# clean_title: chat commands go, normal "!" stays, never empty
assert clippa.clean_title("GTA6 (95%) BIKINI STREAM !cam2 !s !gooner", "x") == "GTA6 (95%) BIKINI STREAM"
assert clippa.clean_title("!clip !s", "Kai") == "Kai clip"
assert clippa.clean_title("NO WAY!!! wow! it works", "x") == "NO WAY!!! wow! it works"

# usable: skipped categories drop out of the niche list that channels are picked from
assert [n["name"] for n in clippa.usable([{"name": "Just Chatting"}, {"name": "Chess"}])] == ["Chess"]

# channels: the listed streamers plus the best channel of each usable niche, no repeats, none from a skipped niche
asked, listed = [], []


def fake_tw(path, **p):
    asked.append(p)
    return {"data": [{"id": i} for i in (listed if "login" in p else p["id"])]}


two = [{"name": "Just Chatting", "top": [{"channel_id": "chat", "views": 9}]},
       {"name": "Chess", "top": [{"channel_id": "knight", "views": 1}]}]
listed[:] = ["big"]
assert [u["id"] for u in clippa.channels(fake_tw, ["a"], two)] == ["big", "knight"]
assert asked == [{"login": ["a"]}, {"id": ["knight"]}], asked
asked.clear()
listed[:] = ["knight"]  # the listed streamer is already the niche's best: no second lookup, no repeat
assert [u["id"] for u in clippa.channels(fake_tw, ["a"], two)] == ["knight"] and asked == [{"login": ["a"]}], asked
asked.clear()
assert [u["id"] for u in clippa.channels(fake_tw, [], two)] == ["knight"] and asked == [{"id": ["knight"]}], asked

# produce: one clip per game first, then more per game if still short of the target; a failed moment does not count
real_make, real_run, real_per = clippa.make_clip, clippa.CLIPS_PER_RUN, clippa.CLIPS_PER_NICHE
mom = lambda game, n: {"niche": game, "url": f"{game}{n}", "start": 0, "end": 20, "title": "a fine title", "channel": "c"}
games = {g: {"name": g} for g in "abc"}


def run(ms, target, failing=()):
    def fake_make(m, niche, token):
        if m["url"] in failing:
            raise RuntimeError("download failed")
        return {"url": m["url"], "start": m["start"], "keep": True}
    clippa.make_clip, clippa.CLIPS_PER_RUN, clippa.CLIPS_PER_NICHE = fake_make, target, 1
    done = []
    with contextlib.redirect_stdout(io.StringIO()):
        made, skipped = clippa.produce(ms, games, done, None)
    return made, [r["url"] for r in done], skipped


assert run([mom("a", 1), mom("a", 2), mom("b", 1), mom("b", 2), mom("c", 1), mom("c", 2)], 3) == (3, ["a1", "b1", "c1"], {})
assert run([mom("a", i) for i in range(1, 6)], 3) == (3, ["a1", "a2", "a3"], {}), "one game only: filled up to the target"
assert run([mom("a", 1), mom("b", 1), mom("b", 2), mom("b", 3)], 3) == (3, ["a1", "b1", "b2"], {})
assert run([mom("a", 1), mom("a", 2), mom("b", 1), mom("c", 1)], 2) == (2, ["a1", "b1"], {}), "target 2 stops at 2"
assert run([mom("a", 1), mom("a", 2), mom("b", 1), mom("c", 1)], 3, failing={"a1"}) == (3, ["a2", "b1", "c1"], {})
assert run([mom("a", 1)], 3) == (1, ["a1"], {}), "fewer moments than the target: fewer clips, no error"
clippa.make_clip, clippa.CLIPS_PER_RUN, clippa.CLIPS_PER_NICHE = real_make, real_run, real_per

# clamp: model boundaries forced into the file and into 15-60 s
assert clippa.clamp(-5, 200, 120) == (0, 60)
assert clippa.clamp(110, 112, 120) == (105, 120)
assert clippa.clamp(10, 12, 120) == (10, 25)

# captions: words inside the clip only, timed from the clip start, braces escaped
words = [{"word": w, "start": s, "end": s + .4} for w, s in [("skip", 1), ("no", 5), ("{way}", 5.5), ("bro", 6)]]
ass = clippa.captions(words, 4, 10)
assert "SKIP" not in ass and "Dialogue: 0,0:00:01.00,0:00:02.90,Default,,0,0,0,,NO (WAY) BRO" in ass

# render: a real 9:16 file comes out of a 16:9 source
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30",
                    "-f", "lavfi", "-i", "sine", "-t", "12", work / "src.mp4"], check=True)
    clippa.render(work / "src.mp4", 4, 10, words, work, work / "out.mp4")
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", work / "out.mp4"], capture_output=True, text=True).stdout.strip()
    assert probe == "1080,1920", probe
    assert 5.9 < clippa.duration(work / "out.mp4") < 6.2
    # the free caption tool can read the audio (PyAV 19 broke this: every clip failed after downloading)
    from faster_whisper.audio import decode_audio
    assert len(decode_audio(str(work / "out.mp4"))) > 16000 * 5

# dashboard: titles are escaped, only https links become buttons, empty data still renders
page = dashboard.build({"date": "d", "niches": [{"name": "A<b>", "views": 5, "top": [{"title": "t", "views": 5}]}]},
                       [{"keep": True, "title": "<script>x</script>", "date": "d", "youtube": 'javascript:"'}])
assert "<script>x" not in page and "A&lt;b&gt;" in page and "javascript" not in page.split("<tr>", 2)[-1].split("href")[0]
assert "No scan yet" in dashboard.build({}, [])

# pick: no key, the free pick; a key, Claude's; a key but Claude fails, the free pick (never zero clips because of Claude)
real_env, real_ask = clippa.env, clippa.ask_claude
asked = {"start": 100, "end": 120, "title": "that was crazy", "channel": "Clix"}
clippa.env = lambda k, d=None: None
assert clippa.pick(asked, None, [], 30, 90)["title"] == "that was crazy"
clippa.env = lambda k, d=None: "key" if k == "ANTHROPIC_API_KEY" else None
clippa.ask_claude = lambda *a: {"title": "from claude"}
assert clippa.pick(asked, None, [], 30, 90)["title"] == "from claude"


def broken_claude(*a):
    raise RuntimeError("400 bad request")


clippa.ask_claude = broken_claude
assert clippa.pick(asked, None, [], 30, 90)["title"] == "that was crazy"
clippa.env, clippa.ask_claude = real_env, real_ask

# youtube_moments with a fake yt-dlp: streams and videos both read; live, upcoming, unreadable and non-English
# ones skipped; the log says what was listed and read, so a blocked channel is visible
infos = {"s1": "was_live", "v1": "not_live", "l1": "is_live", "u1": "is_upcoming", "es": "not_live"}


class FakeYdl:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def extract_info(self, url, download):
        if url.endswith("/streams"):
            return {"entries": [{"url": "s1"}, {"url": "l1"}, None]}
        if url.endswith("/videos"):
            return {"entries": [{"url": "v1"}, {"url": "u1"}, {"url": "es"}, {"url": "gone"}]}
        if url.endswith("/gone-channel/streams"):
            return None
        if url == "gone":
            return None
        return {"live_status": infos[url], "heatmap": [{"start_time": 100, "end_time": 110, "value": 1}],
                "webpage_url": url, "view_count": 10, "channel": "C", "title": "t", "language": "es" if url == "es" else None}


real_ydl = clippa.ydl
clippa.ydl = lambda **o: FakeYdl()
log = io.StringIO()
with contextlib.redirect_stdout(log):
    found = clippa.youtube_moments(["@c"])
assert [m["url"] for m in found] == ["s1", "v1"], found
assert "YouTube @c/streams: 2 listed, 2 readable, 1 moments" in log.getvalue(), log.getvalue()
assert "YouTube @c/videos: 4 listed, 3 readable, 1 moments" in log.getvalue(), log.getvalue()
assert "empty" not in log.getvalue()
clippa.ydl = lambda **o: type("Blocked", (FakeYdl,), {"extract_info": lambda self, url, download: None})()
log = io.StringIO()
with contextlib.redirect_stdout(log):
    assert clippa.youtube_moments(["@c"]) == []
assert "YouTube @c/streams: 0 listed, 0 readable, 0 moments (empty, or YouTube blocked it" in log.getvalue(), log.getvalue()
clippa.ydl = real_ydl

# publish: only the bot's own clips, only private ones, settings sent back unchanged except visibility
import publish
assert publish.video_ids([{"youtube": "https://youtube.com/shorts/AAA"}, {"keep": False}, {"youtube": "failed: boom"},
                          {"youtube": "https://youtube.com/shorts/BBB"}]) == ["AAA", "BBB"]
assert publish.public_status({"privacyStatus": "private", "uploadStatus": "processed", "madeForKids": False,
                              "selfDeclaredMadeForKids": False, "embeddable": True, "license": "youtube",
                              "publicStatsViewable": True, "publishAt": "2027-01-01T00:00:00Z"}) == {
    "privacyStatus": "public", "selfDeclaredMadeForKids": False, "embeddable": True, "license": "youtube",
    "publicStatsViewable": True}


class FakeYouTube:
    def __init__(self, statuses, denied=False):
        self.statuses, self.denied, self.puts = statuses, denied, []

    def _reply(self, payload, ok=True):
        r = type("R", (), {})()
        r.ok, r.status_code, r.url, r.text, r.json = ok, 200 if ok else 403, "https://x/videos?id=1", "insufficient", lambda: payload
        return r

    def get(self, url, params, headers, timeout):
        return self._reply({"items": [{"id": i, "status": {"privacyStatus": self.statuses[i], "embeddable": True}}
                                      for i in params["id"].split(",") if i in self.statuses]})

    def put(self, url, params, headers, timeout, json):
        if self.denied:
            return self._reply({}, ok=False)
        self.puts.append(json)
        return self._reply({})


real_requests, real_token, real_load = publish.requests, clippa.youtube_token, clippa.load
clippa.youtube_token = lambda: "tok"
clippa.load = lambda path, default: [{"youtube": "https://youtube.com/shorts/" + i} for i in ("P1", "P2", "PUB", "GONE")]
fake = publish.requests = FakeYouTube({"P1": "private", "P2": "private", "PUB": "public"})
with contextlib.redirect_stdout(io.StringIO()) as shown:
    publish.main()
assert [p["id"] for p in fake.puts] == ["P1", "P2"] and all(p["status"]["privacyStatus"] == "public" for p in fake.puts), fake.puts
assert "left as it is (public)" in shown.getvalue() and "3 of 4 posted clips found" in shown.getvalue(), shown.getvalue()
publish.requests = FakeYouTube({"P1": "private"}, denied=True)
try:
    publish.main()
    raise AssertionError("a 403 should stop with the explanation")
except SystemExit as e:
    assert "may upload but not change videos" in str(e)
publish.requests, clippa.youtube_token, clippa.load = real_requests, real_token, real_load

# spoken_language: only when Whisper is fairly sure
info = lambda lang, prob: type("Info", (), {"language": lang, "language_probability": prob})()
assert clippa.spoken_language(info("pt", 0.93)) == "pt" and clippa.spoken_language(info("en", 0.7)) == "en"
assert clippa.spoken_language(info("pt", 0.69)) is None, "not sure: keep the clip"

# make_clip: a clip spoken in another language is skipped and remembered; an unsure language goes on to the pick
real_steps = clippa.download, clippa.duration, clippa.transcribe, clippa.pick


class Reached(Exception):
    pass


def reached_pick(*a):
    raise Reached()


clippa.download, clippa.duration, clippa.pick = lambda m, work: (work / "src.mp4", 30), lambda p: 60.0, reached_pick
spoken_moment = {"url": "u", "start": 5, "end": 25, "title": "Q ISSO ELISA", "channel": "totaamc"}
clippa.transcribe = lambda src, work: ([], "pt")
skipped_clip = clippa.make_clip(spoken_moment, {"name": "IRL"}, None)
assert skipped_clip["keep"] is False and skipped_clip["url"] == "u" and skipped_clip["niche"] == "IRL", skipped_clip
for heard in ("en", None):
    clippa.transcribe = lambda src, work, heard=heard: ([], heard)
    try:
        clippa.make_clip(spoken_moment, None, None)
        raise AssertionError(f"language {heard}: should have gone on to the pick")
    except Reached:
        pass
clippa.download, clippa.duration, clippa.transcribe, clippa.pick = real_steps

# top_channels: the best channel of each niche in niche order, no repeats, so picks cover different games
scanned = [{"top": [{"channel_id": "a", "views": 5}, {"channel_id": "b", "views": 7}]},
           {"top": [{"channel_id": "b", "views": 9}, {"channel_id": "a", "views": 4}, {"channel_id": "c", "views": 1}]},
           {"top": [{"channel_id": "d", "views": 2}]}]
assert clippa.top_channels(scanned, n=3) == ["b", "a", "d"]
assert clippa.top_channels(scanned, n=1) == ["b"]

# free_pick: no Claude key keeps the marked moment, source title and a niche hashtag
fp = clippa.free_pick({"start": 100, "end": 120, "title": "THE DUMBEST WAY TO DIE", "channel": "Tmin"},
                      {"name": "Grand Theft Auto V"}, 30)
assert fp == {"keep": True, "start": 30, "end": 50, "title": "THE DUMBEST WAY TO DIE", "description": "",
              "hashtags": ["GrandTheftAutoV", "shorts"]}
# junk titles ("111", "lol", emoji only) become a plain one; a niche is optional
for junk in ["111", "lol", "🤣🤣", "GG"]:
    assert clippa.free_pick({"start": 1, "end": 2, "title": junk, "channel": "Clix"}, {"name": "Fortnite"}, 0)["title"] \
        == "Clix Fortnite moment", junk
assert clippa.free_pick({"start": 1, "end": 2, "title": "111", "channel": "Clix"}, None, 0)["title"] == "Clix stream moment"
assert clippa.good_title("the state of warrior") and not clippa.good_title("no way")

# sources.json: a typo here would crash the daily run, so it is checked
sources = json.loads((Path(clippa.__file__).resolve().parent / "sources.json").read_text())
assert all(isinstance(sources[k], list) and all(isinstance(x, str) for x in sources[k]) for k in ("twitch", "youtube"))
assert all(h.startswith("@") for h in sources["youtube"]), "YouTube sources are @handles"

# whole run with every service faked: hottest niche first, a re-clipped moment skipped, each post recorded once
import json, shutil, tempfile
tmp = Path(tempfile.mkdtemp())
(tmp / "sources.json").write_text('{"twitch": ["a"], "youtube": ["@b"]}')
clippa.ROOT, clippa.DATA, clippa.OUT, clippa.DRY_RUN = tmp, tmp / "data", tmp / "out", False


def tw(path, **p):
    if path == "games/top":
        return {"data": [{"id": "1", "name": "Minecraft"}, {"id": "2", "name": "Chess"},
                         {"id": "3", "name": "Just Chatting"}, {"id": "4", "name": "Fortnite"}]}
    if path == "users":
        return {"data": [{"id": "u1", "display_name": "B"}]}
    if "game_id" in p:  # the Spanish clip has more views but must not count towards the niche
        return {"data": [{"title": "g", "view_count": 100 * int(p["game_id"]), "broadcaster_name": "B",
                          "broadcaster_id": "u1", "language": "en"},
                         {"title": "hola", "view_count": 10 ** 6, "broadcaster_name": "Z", "broadcaster_id": "u9",
                          "language": "es"}]}
    clip = {"video_id": "v1", "duration": 20, "game_id": "1", "broadcaster_name": "Strm er", "url": "c",
            "language": "en"}
    return {"data": [{**clip, "vod_offset": 100, "view_count": 50000, "title": "huge play !cam2"},
                     {**clip, "vod_offset": 130, "view_count": 40000, "title": "same moment"},
                     {**clip, "vod_offset": 900, "view_count": 70000, "title": "nude", "game_id": "2"},
                     {**clip, "vod_offset": 1200, "view_count": 100, "title": "tiny clip"},
                     {**clip, "vod_offset": 2000, "view_count": 20000, "title": "second minecraft clip"},
                     {**clip, "vod_offset": 2500, "view_count": 99000, "title": "chat clip", "game_id": "3"},
                     {**clip, "video_id": "v2", "vod_offset": 3500, "view_count": 40000, "title": "clutch", "game_id": "4"},
                     {**clip, "vod_offset": 1500, "view_count": 90000, "title": "hola amigos", "language": "es"}]}


def fake_download(m, work):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30",
                    "-f", "lavfi", "-i", "sine", "-t", "60", work / "src.mp4"], check=True)
    return work / "src.mp4", 30


uploads = []
clippa.twitch, clippa.youtube_token, clippa.download = lambda: tw, lambda: "tok", fake_download
clippa.youtube_moments = lambda h: [{"url": "y", "start": 10, "end": 100, "views": 60000, "channel": "Y",
                                     "title": "Day 3", "tags": ["chess"]},
                                    {"url": "y2", "start": 10, "end": 100, "views": 7, "channel": "Y",
                                     "title": "Day 4", "tags": []}]  # no niche: only the views floor stops it
clippa.transcribe = lambda src, work: ([{"word": "hey", "start": 31, "end": 31.4}], "en")
clippa.pick = lambda m, n, w, at, l: {"keep": True, "start": 28, "end": 50, "description": "d",
                                      "title": "BIKINI clutch" if m["title"] == "clutch" else m["title"],
                                      "hashtags": ["#mc", "fun times"]}
clippa.upload_youtube = lambda *a: uploads.append(a) or "https://youtube.com/shorts/x"
clippa.env = lambda k, d=None: {"YT_REFRESH_TOKEN": "r"}.get(k, d)
log = io.StringIO()
with contextlib.redirect_stdout(log):
    clippa.main()
log = log.getvalue()
seen = json.loads((tmp / "data/seen.json").read_text())
# one clip per game first, then filled up to 3; the right moments: not the Spanish clip (90k views), not the low-view ones
kept = [s for s in seen if s["keep"]]
v1 = "https://www.twitch.tv/videos/v1"
assert [(s["url"], s["start"]) for s in kept] == [("y", 10), (v1, 100), (v1, 2000)], seen
# the title Claude wrote had a blocked word: not uploaded, and remembered so it is not tried again
assert [s["title"] for s in seen if not s["keep"]] == ["BIKINI clutch"], seen
assert [n["views"] for n in json.loads((tmp / "data/scan.json").read_text())["niches"]] == [400, 300, 200, 100], "English only"
assert all(s["youtube"].startswith("https") for s in kept) and len(uploads) == 3  # "nude" was never downloaded
assert uploads[0][2] == "Day 3" and uploads[1][2] == "huge play" and "Credit: Strm er" in uploads[1][3] and uploads[0][4] == ["mc", "funtimes"]
assert uploads[2][2] == "second minecraft clip", "the third clip fills the target: a second Minecraft clip"
assert "Day 3" in (tmp / "docs/index.html").read_text()
# the log explains the run: what was found, by game, and why moments were skipped
assert "Moments found: 7 on Twitch (English), 2 on YouTube; 7 have at least 5,000 views" in log, log
assert "Minecraft 3" in log and "Just Chatting 1 (skipped)" in log and "Chess 2" in log, log
skipped_line = next(l for l in log.splitlines() if l.startswith("Skipped:"))
assert "1 blocked title" in skipped_line and "1 already clipped" in skipped_line and "game limit" not in skipped_line, skipped_line

# posting on without a YouTube login stops instead of marking moments done
clippa.env = lambda k, d=None: d
try:
    clippa.main()
    raise AssertionError("main() should refuse to post without YT_REFRESH_TOKEN")
except SystemExit:
    pass
shutil.rmtree(tmp)

print("ok")
