"""Represent washer observations with separate event and availability clocks."""
from domain.campaigns import get_offer, get_site
from domain.exposures import row
from domain.fields import integer, text
from runtime.errors import BusinessError

FRESH_SECONDS = 30
DEFAULT_DEVICE = "bank-main"


def measured(body):
    queue=body.get("queue")
    wait=body.get("minutes")
    if type(queue) is not int or type(wait) is not int or not (0<=queue<=100 and 0<=wait<=180):
        return None,None,"invalid"
    return queue,wait,"ok"


def collect(conn, body, role=None):
    site=get_site(conn,text(body,"site"))["site"]
    device=text(body,"device",default=DEFAULT_DEVICE)
    at=integer(body,"sampled",minimum=1)
    available=integer(body,"available",minimum=at)
    queue,minutes,quality=measured(body)
    args=(site,device,at,available,queue,minutes,quality,1)
    conn.execute("INSERT INTO washer_telemetry VALUES(?,?,?,?,?,?,?,?)",args)
    return {"site":site,"sampled":at,"available":available,"quality":quality,"revision":1}


def adjust(conn, body, role=None):
    site=get_site(conn,text(body,"site"))["site"]
    device=text(body,"device",default=DEFAULT_DEVICE)
    sampled=integer(body,"sampled",minimum=1)
    observation=conn.execute(
        "SELECT * FROM washer_telemetry WHERE site=? AND device=? AND sampled_at=?",(site,device,sampled),
    ).fetchone()
    if observation is None:
        raise BusinessError("No matching telemetry to revise",404,code="not_found")
    known=conn.execute(
        "SELECT * FROM washer_adjustments WHERE site=? AND device=? AND sampled_at=? ORDER BY revision DESC LIMIT 1",
        (site,device,sampled),
    ).fetchone()
    prior_clock=known["corrected_at"] if known else observation["available_at"]
    prior_revision=known["revision"] if known else 1
    new_clock=integer(body,"corrected",minimum=1)
    expected=integer(body,"expected",minimum=1)
    if new_clock<=prior_clock or expected!=prior_revision:
        raise BusinessError("Correction requires a fresh revision and later evidence")
    queue,minutes,quality=measured(body)
    conn.execute("INSERT INTO washer_adjustments VALUES(?,?,?,?,?,?,?,?)",
                 (site,device,sampled,prior_revision+1,new_clock,queue,minutes,quality))
    return {"site":site,"sampled":sampled,"corrected":new_clock,"quality":quality,"revision":prior_revision+1}


def features_at(conn, site, clock, device=DEFAULT_DEVICE):
    lower=max(0,clock-FRESH_SECONDS)
    obs=conn.execute(
        "SELECT * FROM washer_telemetry WHERE site=? AND device=? AND sampled_at BETWEEN ? AND ? "
        "AND available_at<=? ORDER BY sampled_at DESC LIMIT 1",(site,device,lower,clock,clock),
    ).fetchone()
    if obs is None:
        return {"state":"missing_or_stale","queued":None,"wait_minutes":None,"revision":None,"sampled":None}
    correction=conn.execute(
        "SELECT * FROM washer_adjustments WHERE site=? AND device=? AND sampled_at=? AND corrected_at<=? "
        "ORDER BY revision DESC LIMIT 1",(site,device,obs["sampled_at"],clock),
    ).fetchone()
    visible=correction or obs
    return {
        "state":visible["quality"],
        "queued":visible["queue_size"],"wait_minutes":visible["remaining_minutes"],
        "revision":visible["revision"],"sampled":obs["sampled_at"],
    }


def impression_features(conn, body, role=None):
    exposure=row(conn,text(body,"impression"))
    offer=get_offer(conn,exposure["offer"])
    return {
        "offer":exposure["offer"],"offer_revision":exposure["revision"],
        "impression":exposure["impression"],
        "features":features_at(conn,offer["site"],exposure["happened_at"]),
    }


def diagnose(conn, body, role=None):
    site=get_site(conn,text(body,"site"))["site"]
    device=text(body,"device",default=DEFAULT_DEVICE)
    start=integer(body,"start",minimum=1)
    until=integer(body,"until",minimum=start)
    samples=conn.execute(
        "SELECT sampled_at,available_at,quality FROM washer_telemetry "
        "WHERE site=? AND device=? AND sampled_at BETWEEN ? AND ? ORDER BY sampled_at",
        (site,device,start,until),
    ).fetchall()
    corrections=conn.execute(
        "SELECT sampled_at,corrected_at,revision,quality FROM washer_adjustments "
        "WHERE site=? AND device=? AND sampled_at BETWEEN ? AND ? AND corrected_at<=? "
        "ORDER BY sampled_at,revision",(site,device,start,until,until),
    ).fetchall()
    return {
        "site":site,"device":device,
        "recorded":[dict(sample) for sample in samples],
        "available_in_interval":sum(sample["available_at"]<=until for sample in samples),
        "corrections":[dict(item) for item in corrections],
    }


def live_machine_state(conn, body, role=None):
    site=get_site(conn,text(body,"site"))["site"]
    device=text(body,"device",default=DEFAULT_DEVICE)
    at=integer(body,"at",minimum=1)
    return {"site":site,"device":device,"at":at,"features":features_at(conn,site,at,device)}
