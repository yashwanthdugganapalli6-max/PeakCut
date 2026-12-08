"""Account-wide auto-publishing queues new completed clips without per-creator setup."""
import os, sys, tempfile, time
os.environ["PEAKCUT_DATA"] = tempfile.mkdtemp(prefix="pc-global-ap-"); os.environ["DATABASE_URL"] = ""
sys.path.insert(0, ".")
from pathlib import Path
from studio import accounts, auth, ctx, db, jobs, posting, creators

db.init()
fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  {detail}" if detail and not ok else ""))
    if not ok: fails.append(name)

u, _ = auth._create("global-ap@example.com", "Global AP", password_hash="x")
with ctx.as_user(u.id):
    accounts._put({"id":"yt_one","platform":"youtube","name":"YT channel","added":time.time()})
    accounts._put({"id":"ig_one","platform":"instagram","name":"@reels","added":time.time()})
    accounts._put({"id":"tt_one","platform":"tiktok","name":"TikTok","added":time.time()})
    try:
        accounts.save_settings({"global_autopost":{"on":True,"accounts":["yt_one","ig_one"],"min_score":80,"gap_min":120,"cap":4}})
        saved = accounts.public_settings()["global_autopost"]
        check("global settings are persisted", saved == {"on":True,"accounts":["yt_one","ig_one"],"min_score":80,"gap_min":120,"cap":4})
    except Exception as e:
        check("global settings are persisted", False, str(e))
    try:
        accounts.save_settings({"global_autopost":{"on":True,"accounts":["tt_one"]}})
        check("TikTok is rejected for this YouTube and Instagram feature", False)
    except ValueError:
        check("TikTok is rejected for this YouTube and Instagram feature", True)
    try:
        accounts.save_settings({"global_autopost":{"on":True,"accounts":["missing"]}})
        check("disconnected account IDs are rejected", False)
    except ValueError:
        check("disconnected account IDs are rejected", True)

    creator = creators.create({"name":"No per-creator auto-post"})
    job = jobs.create({"type":"file","path":"","name":"test.mp4"},{"campaign":""},enqueue=False,creator=creator["id"])
    (Path(job["dir"])/"clips").mkdir(parents=True,exist_ok=True)
    clips = []
    for n, score in enumerate((90, 70), 1):
        clip = {"id":f"clip{n}","status":"done","file":f"clip{n}.mp4","title":f"Clip {n}","score":score,"start":0,"end":10}
        job["clips"].append(clip); clips.append(clip)
    job["status"]="done"; jobs.save(job)
    before=time.time()
    for clip in clips: posting.on_clip_ready(job,clip)
    queued=[p for p in posting._mine() if p["job"]==job["id"]]
    check("every creator inherits global publishing without enabling its own toggle",len(queued)==2)
    check("only selected YouTube and Instagram accounts receive jobs",len(queued)==2 and {p["account"] for p in queued}=={"yt_one","ig_one"})
    check("minimum score is respected",len(queued)==2 and all(p["score"]==90 for p in queued))
    check("global gap is applied",len(queued)==2 and all(p["due_at"]>=before for p in queued))
    for clip in clips: posting.on_clip_ready(job,clip)
    check("reprocessing a ready clip does not duplicate queue entries",len([p for p in posting._mine() if p["job"]==job["id"]])==2)

print("ALL PASSED" if not fails else f"{len(fails)} FAILED")
sys.exit(1 if fails else 0)
