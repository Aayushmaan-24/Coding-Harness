from backend.db import database as db

db.init_db()
db.create_run("test1", "say hi")
db.add_event("test1", {"type": "start"})
db.add_event("test1", {"type": "done", "summary": "Hi!"})
db.finish_run("test1", "done", patch="diff --git ...")

print(db.get_run("test1"))
print(db.get_events("test1"))
print(db.get_events("test1", from_seq=1))