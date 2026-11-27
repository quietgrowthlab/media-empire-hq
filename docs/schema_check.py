# Reference checks for docs/schema.sql: loads the DDL into in-memory SQLite and proves the isolation and
# append-only guarantees described in ARCHITECTURE.md. Run: python3 docs/schema_check.py
import sqlite3, sys
db = sqlite3.connect(":memory:")
db.executescript(open(__import__("pathlib").Path(__file__).with_name("schema.sql")).read())
db.execute("PRAGMA foreign_keys=ON")
results = []
def check(name, fn, expect_fail):
    try:
        fn(); ok = not expect_fail
        msg = "succeeded" if ok else "UNEXPECTEDLY succeeded"
    except sqlite3.Error as e:
        ok = expect_fail; msg = f"rejected: {e}" if ok else f"UNEXPECTED error: {e}"
    results.append(ok); print(("PASS " if ok else "FAIL ")+name+" -> "+msg)

x = db.execute
x("insert into accounts(id,slug,display_name) values('A','a','Acct A'),('B','b','Acct B')")
x("insert into series(id,account_id,slug,title) values('SA','A','s','Series A'),('SB','B','s','Series B')")
x("insert into worlds(id,account_id,series_id,name) values('WA','A','SA','World A'),('WB','B','SB','World B')")
x("insert into world_entities(id,account_id,world_id,kind,slug,canonical_name) values('ROBOT','A','WA','character','robot','Robot')")
x("insert into episodes(id,account_id,series_id,number) values('E4','A','SA',4),('E5','A','SA',5)")
x("insert into world_events(id,account_id,world_id,seq,episode_id,entity_id,event_type,payload,actor) values('EV1','A','WA',1,'E4','ROBOT','entity_introduced','{\"name\":\"Robot\"}','pipeline')")
x("insert into entity_versions(id,account_id,entity_id,version_no,visual_description,prompt_fragment,introduced_by_event) values('V1','A','ROBOT',1,'Red tin robot, one antenna','red tin robot with one antenna','EV1')")
x("insert into scenes(id,account_id,episode_id,idx,description) values('S5','A','E5',1,'Robot returns')")
check("legit: episode 5 scene pins robot version 1", lambda: x("insert into scene_entity_refs values('A','S5','ROBOT','V1')"), False)
x("insert into series(id,account_id,slug,title) values('SA2','A','s2','Series A2')")
check("cross-account: account B world pointing at account A series (no unique clash)", lambda: x("insert into worlds(id,account_id,series_id,name) values('WX','B','SA2','bad')"), True)
check("cross-account: account B event referencing account A entity", lambda: x("insert into world_events(id,account_id,world_id,seq,entity_id,event_type,payload,actor) values('EVX','B','WB',1,'ROBOT','entity_moved','{}','x')"), True)
x("insert into episodes(id,account_id,series_id,number) values('EB','B','SB',1)")
x("insert into scenes(id,account_id,episode_id,idx,description) values('SB1','B','EB',1,'x')")
check("cross-account: account B scene pinning account A entity+version", lambda: x("insert into scene_entity_refs values('B','SB1','ROBOT','V1')"), True)
check("cross-account: account B job pointing at account A render run", lambda: (x("insert into render_runs(id,account_id,episode_id,engine) values('RR','A','E4','native')"), x("insert into jobs(id,account_id,run_id,type) values('JX','B','RR','render.final')")), True)
check("append-only: UPDATE world_events", lambda: x("update world_events set payload='{}' where id='EV1'"), True)
check("append-only: DELETE world_events", lambda: x("delete from world_events where id='EV1'"), True)
check("immutable: UPDATE entity_versions", lambda: x("update entity_versions set visual_description='blue' where id='V1'"), True)
check("duplicate seq in one world", lambda: x("insert into world_events(id,account_id,world_id,seq,event_type,payload,actor) values('EV2','A','WA',1,'fact_established','{}','x')"), True)
check("retcon is a new event referencing the old one", lambda: x("insert into world_events(id,account_id,world_id,seq,event_type,payload,supersedes_event_id,reason,actor) values('EV3','A','WA',2,'retcon','{}','EV1','continuity fix','u1')"), False)
check("non-retcon may not set supersedes", lambda: x("insert into world_events(id,account_id,world_id,seq,event_type,payload,supersedes_event_id,actor) values('EV4','A','WA',3,'fact_established','{}','EV1','x')"), True)
check("invalid JSON payload", lambda: x("insert into world_events(id,account_id,world_id,seq,event_type,payload,actor) values('EV5','A','WA',3,'fact_established','not json','x')"), True)
check("job idempotency key unique per account", lambda: (x("insert into jobs(id,account_id,type,idempotency_key) values('J1','A','script.write','k1')"), x("insert into jobs(id,account_id,type,idempotency_key) values('J2','A','script.write','k1')")), True)
tables = [r[0] for r in db.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'")]
print(f"\n{len(tables)} tables created; {sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
