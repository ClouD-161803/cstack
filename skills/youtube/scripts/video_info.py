#!/usr/bin/python3
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

USAGE = """Print the title, channel, date, duration, views, and description of a YouTube video as JSON.

The script runs on the system python3 (3.9) with the standard library only. It reads YouTube's
oEmbed endpoint and the player response embedded in the video's watch page. When the watch page
cannot be read, only the oEmbed fields are printed and watch_page is false. An error goes to stderr
with exit status 1.

  video_info.py URL_OR_ID"""

UA = "cstack-youtube/1.0"
OEMBED = "https://www.youtube.com/oembed"
WATCH = "https://www.youtube.com/watch?v="
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
PLAYER = "var ytInitialPlayerResponse = "


class Failure(Exception):
    pass


def video_id(text):
    cleaned = text.strip()
    if VIDEO_ID.fullmatch(cleaned):
        return cleaned
    parsed = urllib.parse.urlsplit(cleaned if "://" in cleaned else "https://" + cleaned)
    host, parts, found = parsed.netloc.lower(), parsed.path.strip("/").split("/"), ""
    if host in ("youtu.be", "www.youtu.be"):
        found = parts[0]
    elif host == "youtube.com" or host.endswith(".youtube.com"):
        values = urllib.parse.parse_qs(parsed.query).get("v")
        if values:
            found = values[0]
        elif len(parts) > 1 and parts[0] in ("shorts", "embed", "live", "v"):
            found = parts[1]
    if VIDEO_ID.fullmatch(found):
        return found
    raise Failure("not a YouTube video: %s" % text)


def fetch(url):
    http_request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    try:
        with urllib.request.urlopen(http_request, timeout=30) as response:
            return response.read()
    except urllib.error.HTTPError as e:
        raise Failure("HTTP %d from %s" % (e.code, url))
    except urllib.error.URLError as e:
        raise Failure("cannot reach %s: %s" % (url, e.reason))


def player_response(page):
    start = page.find(PLAYER)
    if start < 0:
        return None
    try:
        return json.JSONDecoder().raw_decode(page, start + len(PLAYER))[0]
    except ValueError:
        return None


def clock(seconds):
    hours, rest = divmod(seconds, 3600)
    return ("%d:%02d:%02d" % (hours, rest // 60, rest % 60)) if hours else "%d:%02d" % (rest // 60, rest % 60)


def info(video_key, oembed, player):
    oembed_data = oembed or {}
    player_data = player or {}
    video_details = player_data.get("videoDetails") or {}
    microformat_renderer = (player_data.get("microformat") or {}).get("playerMicroformatRenderer") or {}
    seconds = int(video_details["lengthSeconds"]) if str(video_details.get("lengthSeconds", "")).isdigit() else None
    views = int(video_details["viewCount"]) if str(video_details.get("viewCount", "")).isdigit() else None
    return {
        "id": video_key,
        "url": WATCH + video_key,
        "title": video_details.get("title") or oembed_data.get("title"),
        "channel": video_details.get("author") or oembed_data.get("author_name"),
        "channel_url": oembed_data.get("author_url") or microformat_renderer.get("ownerProfileUrl"),
        "published": (microformat_renderer.get("publishDate") or microformat_renderer.get("uploadDate") or "")[:10] or None,
        "duration": clock(seconds) if seconds is not None else None,
        "duration_seconds": seconds,
        "views": views,
        "category": microformat_renderer.get("category"),
        "live": video_details.get("isLiveContent"),
        "playable": (player_data.get("playabilityStatus") or {}).get("status"),
        "description": video_details.get("shortDescription"),
        "thumbnail_url": oembed_data.get("thumbnail_url"),
        "watch_page": bool(video_details),
    }


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] in ("-h", "--help"):
        print(USAGE, file=sys.stderr)
        return 2
    try:
        video_key = video_id(args[0])
        oembed = player = None
        errors = []
        try:
            query = urllib.parse.urlencode({"url": WATCH + video_key, "format": "json"})
            oembed = json.loads(fetch(OEMBED + "?" + query))
        except (Failure, ValueError) as e:
            errors.append(str(e))
        try:
            player = player_response(fetch(WATCH + video_key).decode("utf-8", errors="replace"))
        except Failure as e:
            errors.append(str(e))
        if not oembed and not (player or {}).get("videoDetails"):
            raise Failure("no information on %s (%s)" % (video_key, "; ".join(errors) or "the watch page has no player"))
    except Failure as e:
        print("video_info: %s" % e, file=sys.stderr)
        return 1
    json.dump(info(video_key, oembed, player), sys.stdout, indent=1, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
