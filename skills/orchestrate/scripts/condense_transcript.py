#!/usr/bin/env python3
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import transcripts  # noqa: E402


def turns(path, result_chars):
    for record in transcripts.records(path):
        if record["meta"]:
            continue
        if record["kind"] == "text":
            yield record["role"] == "user", f"\n{record['role'].upper()}: {record['text']}\n"
        elif record["kind"] == "tool_use":
            yield False, f"  [call] {record['name']} {json.dumps(record['input'])[:200]}\n"
        elif record["kind"] == "tool_result":
            yield False, f"  [result] {record['text'][:result_chars]}\n"


def main():
    parser = argparse.ArgumentParser(description="Condense a Claude Code transcript or a Codex rollout.")
    parser.add_argument("transcript")
    parser.add_argument("--result-chars", type=int, default=600)
    parser.add_argument("--parts", type=int, default=1)
    parser.add_argument("--out")
    args = parser.parse_args()
    chunks = list(turns(args.transcript, args.result_chars))
    if args.parts <= 1:
        print("".join(chunk_text for _, chunk_text in chunks), end="")
        return
    if not args.out:
        parser.error("--parts needs --out")
    os.makedirs(args.out, exist_ok=True)
    target = sum(len(chunk_text) for _, chunk_text in chunks) / args.parts
    part, size, buffer = 1, 0, []
    for is_user, chunk_text in chunks:
        if is_user and size >= target and part < args.parts:
            open(os.path.join(args.out, f"part-{part}.txt"), "w", encoding="utf-8").write("".join(buffer))
            part, size, buffer = part + 1, 0, []
        buffer.append(chunk_text)
        size += len(chunk_text)
    open(os.path.join(args.out, f"part-{part}.txt"), "w", encoding="utf-8").write("".join(buffer))
    print(f"{part} parts in {args.out}")


if __name__ == "__main__":
    main()
