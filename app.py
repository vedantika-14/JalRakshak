import os, sqlite3, secrets
from flask import Flask, request, redirect, session, render_template_string, g, abort, flash
from werkzeug.security import generate_password_hash as gh, check_password_hash as ch
app=Flask(__name__); app.secret_key=os.environ.get("SECRET_KEY") or secrets.token_hex(16)
DB="jalrakshak.db"; TYPES=["Contaminated water","Pipe leakage","No supply","Open drain near source"]; SEV=["Low","Medium","High"]; ST=["Pending","In Progress","Resolved"]
def q(s,a=()):
    if "db" not in g: g.db=sqlite3.connect(DB); g.db.row_factory=sqlite3.Row
    r=g.db.execute(s,a).fetchall(); g.db.commit(); return r
@app.teardown_appcontext
def close(e):
    if "db" in g: g.db.close()
def init():
    c=sqlite3.connect(DB); c.executescript("""create table if not exists users(id integer primary key,name text,email text unique,password text,role text default 'citizen');
create table if not exists reports(id integer primary key,user_id integer references users(id),location text,type text,severity text,description text,status text default 'Pending',created text default current_timestamp);""")
    pw=os.environ.get("ADMIN_PASSWORD")
    if pw: c.execute("insert or ignore into users(name,email,password,role) values('Admin','admin@jal.local',?,'admin')",(gh(pw),))
    c.commit(); c.close()
BASE="""<!doctype html><meta name=viewport content="width=device-width"><title>JalRakshak</title><style>
body{font-family:system-ui;margin:0;background:#f2f8fb;color:#123}nav{background:#075985;padding:14px 24px}nav a{color:#fff;margin-right:18px;text-decoration:none}
main{max-width:900px;margin:24px auto;padding:0 16px}.c{background:#fff;border-radius:10px;padding:18px;margin-bottom:14px;box-shadow:0 1px 4px #0002}
input,select,textarea{padding:9px;margin:5px 0;width:100%;box-sizing:border-box}button{background:#0284c7;color:#fff;border:0;border-radius:6px;padding:9px 18px}
table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}.g{display:flex;gap:12px}.g>*{flex:1}b.n{font-size:32px;display:block}</style>
<nav><a href=/><b>JalRakshak</b></a>{% if session.uid %}<a href=/dashboard>Dashboard</a><a href=/report>Report Issue</a><a href=/reports>All Reports</a><a href=/logout>Logout</a>{% else %}<a href=/login>Login</a><a href=/register>Register</a>{% endif %}</nav>
<main>{% for m in get_flashed_messages() %}<div class=c>{{m}}</div>{% endfor %}"""
def page(t,**k): return render_template_string(BASE+t+"</main>",**k)
@app.before_request
def guard():
    session.setdefault("csrf",secrets.token_hex(16))
    if request.method=="POST" and request.form.get("csrf")!=session["csrf"]: abort(400)
    if request.path in("/dashboard","/report","/reports") and not session.get("uid"): return redirect("/login")
C="<input type=hidden name=csrf value='{{session.csrf}}'>"
@app.route("/")
def home(): return page("<div class=c><h1>Report water problems. Track the fix.</h1><p>A community platform supporting SDG 6: Clean Water and Sanitation.</p><p><a href=/register>Create an account</a></p></div><div class=g><div class=c><h3>1. Report</h3>Describe the issue and place.</div><div class=c><h3>2. Review</h3>An admin updates its status.</div><div class=c><h3>3. Track</h3>Everyone can follow progress.</div></div>")
@app.route("/register",methods=["GET","POST"])
def register():
    if request.method=="POST":
        f=request.form
        if len(f["password"])<8 or not f["name"].strip(): flash("Enter a name and a password of 8+ characters.")
        else:
            try: q("insert into users(name,email,password) values(?,?,?)",(f["name"],f["email"].lower(),gh(f["password"]))); flash("Registered. Please log in."); return redirect("/login")
            except sqlite3.IntegrityError: flash("Email already registered.")
    return page("<form method=post class=c><h2>Register</h2>"+C+"<input name=name placeholder=Name required><input name=email type=email placeholder=Email required><input name=password type=password placeholder='Password (8+ characters)' required><button>Register</button></form>")
@app.route("/login",methods=["GET","POST"])
def login():
    if request.method=="POST":
        u=q("select * from users where email=?",(request.form["email"].lower(),))
        if u and ch(u[0]["password"],request.form["password"]):
            session.update(uid=u[0]["id"],role=u[0]["role"]); return redirect("/dashboard")
        flash("Wrong email or password.")
    return page("<form method=post class=c><h2>Login</h2>"+C+"<input name=email type=email placeholder=Email required><input name=password type=password placeholder=Password required><button>Login</button></form>")
@app.route("/logout")
def logout(): session.clear(); return redirect("/")
@app.route("/dashboard")
def dash():
    n={s:q("select count(*) c from reports where status=?",(s,))[0]["c"] for s in ST}
    mine=q("select * from reports where user_id=? order by id desc",(session["uid"],))
    return page("<h2>Dashboard</h2><div class=g>{% for s,c in n.items() %}<div class=c><b class=n>{{c}}</b>{{s}}</div>{% endfor %}</div><div class=c><h3>My reports</h3><table><tr><th>Location<th>Issue<th>Status</tr>{% for r in mine %}<tr><td>{{r.location}}<td>{{r.type}}<td>{{r.status}}</tr>{% else %}<tr><td>No reports yet.</tr>{% endfor %}</table></div>",n=n,mine=mine)
@app.route("/report",methods=["GET","POST"])
def report():
    if request.method=="POST":
        f=request.form
        if f["type"] not in TYPES or f["severity"] not in SEV or not f["location"].strip(): abort(400)
        q("insert into reports(user_id,location,type,severity,description) values(?,?,?,?,?)",(session["uid"],f["location"],f["type"],f["severity"],f["description"])); flash("Report submitted."); return redirect("/dashboard")
    return page("<form method=post class=c><h2>Report a water issue</h2>"+C+"<input name=location placeholder='Location / landmark' required><select name=type>{% for t in T %}<option>{{t}}</option>{% endfor %}</select><select name=severity>{% for t in S %}<option>{{t}}</option>{% endfor %}</select><textarea name=description placeholder=Description rows=4 required></textarea><button>Submit report</button></form>",T=TYPES,S=SEV)
@app.route("/reports",methods=["GET","POST"])
def reports():
    if request.method=="POST":
        if session.get("role")!="admin" or request.form["status"] not in ST: abort(403)
        q("update reports set status=? where id=?",(request.form["status"],request.form["id"])); flash("Status updated."); return redirect("/reports")
    s=request.args.get("s",""); st=request.args.get("status","")
    rows=q("select * from reports where (location like ? or type like ?) and (?='' or status=?) order by id desc",(f"%{s}%",f"%{s}%",st,st))
    return page("<h2>All reports</h2><form class='c g'><input name=s value='{{s}}' placeholder='Search location or issue'><select name=status><option value=''>All statuses</option>{% for x in S %}<option {{'selected' if x==st}}>{{x}}</option>{% endfor %}</select><button>Filter</button></form><div class=c><table><tr><th>Location<th>Issue<th>Severity<th>Status</tr>{% for r in rows %}<tr><td>{{r.location}}<td>{{r.type}}<br><small>{{r.description}}</small><td>{{r.severity}}<td>{% if session.role=='admin' %}<form method=post>"+C+"<input type=hidden name=id value={{r.id}}><select name=status>{% for x in S %}<option {{'selected' if x==r.status}}>{{x}}</option>{% endfor %}</select><button>Save</button></form>{% else %}{{r.status}}{% endif %}</tr>{% endfor %}</table></div>",rows=rows,s=s,st=st,S=ST)
init()
if __name__=="__main__": app.run()
