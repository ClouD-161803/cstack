---
name: youtube
description: Use whenever a task involves a YouTube video, e.g. summarizing a talk or a lecture, quoting what was said at a given time, or checking what a link points to. Use on "get the transcript", "what does this video say", "summarize this video", "at what time does he say", and on any youtube.com or youtu.be link.
---

# YouTube transcripts and video information

## Transcripts

A command-line tool is shipped with the library youtube-transcript-api, and `uvx` runs it from PyPI without installing it. The tool takes video IDs, not URLs. The ID is the 11-character `v=` value of a watch URL, or the path segment after `youtu.be/`, `/shorts/`, `/embed/`, or `/live/`, and `video_info.py` below prints it as `id`.

```bash
uvx --from youtube-transcript-api youtube_transcript_api dQw4w9WgXcQ --languages en --format text
```

The tool exits with status 0 even when it fails. It then prints `Could not retrieve a transcript for the video ...` and the likely cause, e.g. captions turned off, no transcript in the languages asked for, an unavailable video, or a request that YouTube blocked. Read the first line before treating the output as a transcript.

A lecture transcript runs to tens of kB, and the tool does not page its output. Redirect it to a file in a scratch directory and read the file by range. When the tool fails on a video that has captions, run it once with `--from youtube-transcript-api@latest`, which fetches the newest release, since the library changes whenever YouTube does.

## Video information

```bash
python3 <this skill>/scripts/video_info.py "https://youtu.be/dQw4w9WgXcQ"
```

## Harness notes

Codex runs both commands inside its sandbox, where the network is off. In plain Codex, ask to run them outside the sandbox. In a sandbox whose network stays off for shell commands, a transcript cannot be fetched.

## Tests

```bash
python3 <this skill>/tests/video-info.test.py
```
