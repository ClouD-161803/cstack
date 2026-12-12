-- A synthetic OpenCode store, cut down to the columns the reader selects. 1792504800000 ms is
-- 2026-10-20T14:00:00.000Z. ses_root and its child ses_child are in the older session/message/part
-- layout only. ses_both is in both layouts, and the reader must take it from session_v2.
CREATE TABLE session (id TEXT PRIMARY KEY, parent_id TEXT, directory TEXT, title TEXT, time_created INTEGER);
CREATE TABLE message (id TEXT PRIMARY KEY, session_id TEXT, time_created INTEGER, data TEXT);
CREATE TABLE part (id TEXT PRIMARY KEY, message_id TEXT, session_id TEXT, time_created INTEGER, data TEXT);
CREATE TABLE session_v2 (id TEXT PRIMARY KEY, parent_id TEXT, directory TEXT, title TEXT, time_created INTEGER);
CREATE TABLE session_message (id TEXT PRIMARY KEY, session_id TEXT, type TEXT, seq INTEGER, time_created INTEGER, data TEXT);

INSERT INTO session VALUES ('ses_root', NULL, '/tmp/fixture', 'root', 1792504800000);
INSERT INTO session VALUES ('ses_child', 'ses_root', '/tmp/fixture', 'child', 1792504806000);
INSERT INTO session VALUES ('ses_both', NULL, '/tmp/fixture', 'both', 1792504820000);

INSERT INTO message VALUES ('msg_01', 'ses_root', 1792504801000, '{"role":"user","time":{"created":1792504801000}}');
INSERT INTO part VALUES ('prt_01', 'msg_01', 'ses_root', 1792504801000, '{"type":"text","text":"Count the files."}');
INSERT INTO part VALUES ('prt_02', 'msg_01', 'ses_root', 1792504801000, '{"type":"text","text":"Called the Read tool on AGENTS.md","synthetic":true}');
INSERT INTO message VALUES ('msg_02', 'ses_root', 1792504802000, '{"role":"assistant","modelID":"model-v1","providerID":"fixture","time":{"created":1792504802000},"tokens":{"input":100,"output":10,"reasoning":2,"cache":{"read":50,"write":5}}}');
INSERT INTO part VALUES ('prt_03', 'msg_02', 'ses_root', 1792504802000, '{"type":"step-start"}');
INSERT INTO part VALUES ('prt_04', 'msg_02', 'ses_root', 1792504802000, '{"type":"reasoning","text":"thinking about files"}');
INSERT INTO part VALUES ('prt_05', 'msg_02', 'ses_root', 1792504803000, '{"type":"tool","tool":"bash","callID":"call_1","state":{"status":"completed","input":{"command":"ls"},"output":"a.txt\nb.txt","time":{"start":1792504803000,"end":1792504804000}}}');
INSERT INTO part VALUES ('prt_06', 'msg_02', 'ses_root', 1792504805000, '{"type":"text","text":"Two files.","time":{"start":1792504805000,"end":1792504805500}}');
INSERT INTO part VALUES ('prt_07', 'msg_02', 'ses_root', 1792504805500, '{"type":"step-finish","reason":"stop"}');
INSERT INTO message VALUES ('msg_03', 'ses_child', 1792504806000, '{"role":"user","time":{"created":1792504806000}}');
INSERT INTO part VALUES ('prt_08', 'msg_03', 'ses_child', 1792504806000, '{"type":"text","text":"Child prompt."}');
INSERT INTO message VALUES ('msg_04', 'ses_child', 1792504807000, '{"role":"assistant","modelID":"model-v1","time":{"created":1792504807000},"tokens":{"input":20,"output":4,"reasoning":0,"cache":{"read":0,"write":0}}}');
INSERT INTO part VALUES ('prt_09', 'msg_04', 'ses_child', 1792504807000, '{"type":"tool","tool":"read","callID":"call_err","state":{"status":"error","input":{"filePath":"missing.txt"},"error":"File not found","time":{"start":1792504807000,"end":1792504807500}}}');
INSERT INTO part VALUES ('prt_10', 'msg_04', 'ses_child', 1792504808000, '{"type":"text","text":"Child answer."}');
INSERT INTO message VALUES ('msg_05', 'ses_both', 1792504821000, '{"role":"user","time":{"created":1792504821000}}');
INSERT INTO part VALUES ('prt_11', 'msg_05', 'ses_both', 1792504821000, '{"type":"text","text":"stale v1 copy"}');

INSERT INTO session_v2 VALUES ('ses_both', NULL, '/tmp/fixture', 'both', 1792504820000);
INSERT INTO session_message VALUES ('sm_1', 'ses_both', 'system', 1, 1792504820000, '{"text":"You are a sandboxed assistant.","time":{"created":1792504820000}}');
INSERT INTO session_message VALUES ('sm_2', 'ses_both', 'synthetic', 2, 1792504820500, '{"text":"Loaded AGENTS.md","description":"Loaded AGENTS.md","time":{"created":1792504820500}}');
INSERT INTO session_message VALUES ('sm_3', 'ses_both', 'user', 3, 1792504821000, '{"text":"What does a.txt say?","time":{"created":1792504821000}}');
INSERT INTO session_message VALUES ('sm_4', 'ses_both', 'assistant', 4, 1792504822000, '{"agent":"build","model":{"id":"model-v2","providerID":"fixture"},"time":{"created":1792504822000,"completed":1792504825000},"tokens":{"input":200,"output":30,"reasoning":6,"cache":{"read":150,"write":0}},"content":[{"type":"reasoning","text":"thinking about a.txt","time":{"created":1792504822000,"completed":1792504822100}},{"type":"tool","id":"call_2","name":"read","state":{"status":"completed","input":{"filePath":"a.txt"},"content":[{"type":"text","text":"alpha"}]},"time":{"created":1792504823000,"completed":1792504824000}},{"type":"text","text":"It says alpha.","time":{"created":1792504825000,"completed":1792504825000}}]}');
INSERT INTO session_message VALUES ('sm_5', 'ses_both', 'assistant', 5, 1792504825500, '{"model":{"id":"model-v2","providerID":"fixture"},"time":{"created":1792504825500},"tokens":{"input":210,"output":0,"reasoning":0,"cache":{"read":0,"write":0}},"content":[]}');
INSERT INTO session_message VALUES ('sm_6', 'ses_both', 'idle', 6, 1792504826000, '{"outcome":"done","time":{"created":1792504826000}}');
