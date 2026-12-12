-- A synthetic T3 Code store (statev2.sqlite), cut down to the columns the reader selects. thr_main
-- runs on Antigravity and delegates thr_child, whose lineage names thr_main as its parent. thr_codex
-- runs on another provider and must not be read for provider antigravity.
CREATE TABLE orchestration_v2_projection_threads (thread_id TEXT PRIMARY KEY, default_provider TEXT, created_at TEXT, deleted_at TEXT, payload_json TEXT);
CREATE TABLE orchestration_v2_projection_turn_items (turn_item_id TEXT PRIMARY KEY, thread_id TEXT, ordinal INTEGER, type TEXT, status TEXT, updated_at TEXT, payload_json TEXT);

INSERT INTO orchestration_v2_projection_threads VALUES ('thr_main', 'antigravity', '2026-10-20T14:00:00.000Z', NULL, '{"modelSelection":{"instanceId":"antigravity","model":"gemini-fixture"},"lineage":{"parentThreadId":null,"rootThreadId":"thr_main"}}');
INSERT INTO orchestration_v2_projection_threads VALUES ('thr_child', 'antigravity', '2026-10-20T14:00:10.000Z', NULL, '{"modelSelection":{"instanceId":"antigravity","model":"gemini-fixture"},"lineage":{"parentThreadId":"thr_main","rootThreadId":"thr_main"}}');
INSERT INTO orchestration_v2_projection_threads VALUES ('thr_codex', 'codex', '2026-10-20T14:00:20.000Z', NULL, '{"modelSelection":{"model":"gpt-fixture"},"lineage":{"parentThreadId":null}}');

INSERT INTO orchestration_v2_projection_turn_items VALUES ('it_1', 'thr_main', 1, 'user_message', 'completed', '', '{"type":"user_message","createdBy":"user","startedAt":"2026-10-20T14:00:01.000Z","completedAt":"2026-10-20T14:00:01.000Z","text":"Count the files."}');
INSERT INTO orchestration_v2_projection_turn_items VALUES ('it_2', 'thr_main', 2, 'command_execution', 'completed', '', '{"type":"command_execution","startedAt":"2026-10-20T14:00:02.000Z","completedAt":"2026-10-20T14:00:03.000Z","input":"ls","output":"a.txt\nb.txt","exitCode":0}');
INSERT INTO orchestration_v2_projection_turn_items VALUES ('it_3', 'thr_main', 3, 'checkpoint', 'completed', '', '{"type":"checkpoint","startedAt":"2026-10-20T14:00:03.500Z","completedAt":"2026-10-20T14:00:03.500Z","files":[]}');
INSERT INTO orchestration_v2_projection_turn_items VALUES ('it_4', 'thr_main', 4, 'dynamic_tool', 'completed', '', '{"type":"dynamic_tool","toolName":"Read","startedAt":"2026-10-20T14:00:04.000Z","completedAt":"2026-10-20T14:00:05.000Z","input":{"path":"a.txt"},"output":"alpha"}');
INSERT INTO orchestration_v2_projection_turn_items VALUES ('it_5', 'thr_main', 5, 'assistant_message', 'completed', '', '{"type":"assistant_message","startedAt":"2026-10-20T14:00:06.000Z","completedAt":"2026-10-20T14:00:06.500Z","text":"Two files.","streaming":false}');
INSERT INTO orchestration_v2_projection_turn_items VALUES ('it_6', 'thr_child', 1, 'user_message', 'completed', '', '{"type":"user_message","createdBy":"agent","startedAt":"2026-10-20T14:00:11.000Z","completedAt":"2026-10-20T14:00:11.000Z","text":"Child brief."}');
INSERT INTO orchestration_v2_projection_turn_items VALUES ('it_7', 'thr_child', 2, 'assistant_message', 'completed', '', '{"type":"assistant_message","startedAt":"2026-10-20T14:00:12.000Z","completedAt":"2026-10-20T14:00:12.000Z","text":"Child answer."}');
INSERT INTO orchestration_v2_projection_turn_items VALUES ('it_8', 'thr_codex', 1, 'assistant_message', 'completed', '', '{"type":"assistant_message","startedAt":"2026-10-20T14:00:21.000Z","completedAt":"2026-10-20T14:00:21.000Z","text":"Codex answer."}');
