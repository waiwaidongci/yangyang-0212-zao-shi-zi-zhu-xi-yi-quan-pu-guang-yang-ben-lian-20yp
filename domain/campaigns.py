"""Register outlets and publish time-ordered voucher terms."""
from domain.fields import integer, lookup, text
from runtime.errors import BusinessError


def get_site(conn, key):
    return lookup(conn,"SELECT * FROM laundromats WHERE site=?",(key,),missing="Laundry site not found")


def get_offer(conn, key):
    return lookup(conn,"SELECT * FROM wash_offers WHERE offer=?",(key,),missing="Offer is unknown")


def site(conn, body, role=None):
    key = text(body,"site",limit=30)
    district = text(body,"neighborhood",limit=60)
    opening = integer(body,"opens",maximum=1439)
    closing = integer(body,"closes",minimum=1,maximum=1440)
    if opening>=closing:
        raise BusinessError("Closing must follow opening")
    conn.execute("INSERT INTO laundromats VALUES(?,?,?,?)",(key,district,opening,closing))
    return {"site":key,"opens":opening,"closes":closing}


def terms_at(conn, offer, at):
    return conn.execute(
        "SELECT * FROM wash_offer_terms WHERE offer=? AND effective_at<=? ORDER BY effective_at DESC LIMIT 1",
        (offer,at),
    ).fetchone()


def revision(conn, offer, revision):
    return lookup(conn,"SELECT * FROM wash_offer_terms WHERE offer=? AND revision=?",
                  (offer,revision),missing="Offer revision is missing")


def offer(conn, body, role=None):
    key = text(body,"offer",limit=30)
    site = get_site(conn,text(body,"site"))
    conn.execute("INSERT INTO wash_offers(offer,site) VALUES(?,?)",(key,site["site"]))
    return {"offer":key,"site":site["site"],"current_revision":0}


def publish(conn, body, role=None):
    offer = get_offer(conn,text(body,"offer"))
    expected = integer(body,"expected")
    if not offer["active"] or expected!=offer["live_revision"]:
        raise BusinessError("Retired offer or stale terms revision")
    at = integer(body,"at",minimum=1)
    row = terms_at(conn,offer["offer"],2147483647)
    if row and at<=row["effective_at"]:
        raise BusinessError("Offer terms must advance the activation clock")
    window = integer(body,"window",minimum=30,maximum=86400)
    lateness = integer(body,"late",maximum=7200)
    cents = integer(body,"cents",minimum=1,maximum=10000)
    number = expected+1
    conn.execute("INSERT INTO wash_offer_terms VALUES(?,?,?,?,?,?)",
                 (offer["offer"],number,at,window,lateness,cents))
    conn.execute("UPDATE wash_offers SET live_revision=? WHERE offer=?",(number,offer["offer"]))
    return {"offer":offer["offer"],"revision":number,"window":window,"effective_at":at,"late":lateness}


def stop(conn, body, role=None):
    offer = get_offer(conn,text(body,"offer"))
    clock = integer(body,"at",minimum=1)
    reason = text(body,"reason",limit=100)
    if not offer["active"]:
        raise BusinessError("An offer has already been retired")
    current = terms_at(conn,offer["offer"],clock)
    if current is None:
        raise BusinessError("Retirement must follow first activation")
    conn.execute("INSERT INTO wash_stops VALUES(?,?,?)",(offer["offer"],clock,reason))
    conn.execute("UPDATE wash_offers SET active=0 WHERE offer=?",(offer["offer"],))
    return {"offer":offer["offer"],"status":"retired","stopped_at":clock}


def pause_clock(conn, key):
    row=conn.execute("SELECT stopped_at FROM wash_stops WHERE offer=?",(key,)).fetchone()
    return row["stopped_at"] if row else None


def inspect(conn, body, role=None):
    offer=get_offer(conn,text(body,"offer"))
    at=integer(body,"at",minimum=1)
    terms=terms_at(conn,offer["offer"],at)
    retired=pause_clock(conn,offer["offer"])
    return {
        "offer":offer["offer"], "site":offer["site"],
        "revision":terms["revision"] if terms else None,
        "current_revision":offer["live_revision"],
        "status":"retired" if retired is not None and at>=retired else ("active" if terms else "scheduled"),
        "sunset":retired,
    }


def terms_history(conn, body, role=None):
    offer=get_offer(conn,text(body,"offer"))
    start=integer(body,"start",minimum=1)
    stop=integer(body,"stop",minimum=start)
    expiry=pause_clock(conn,offer["offer"])
    terms=conn.execute(
        "SELECT * FROM wash_offer_terms WHERE offer=? ORDER BY revision",(offer["offer"],),
    ).fetchall()
    periods=[]
    for index,current in enumerate(terms):
        following=terms[index+1]["effective_at"] if index<len(terms)-1 else stop+1
        when=current["effective_at"]
        first=max(start,when)
        end=min(stop+1,following,expiry if expiry is not None else stop+1)
        if first>=end:
            continue
        periods.append({
            "revision": current["revision"],
            "from":first,
            "until_exclusive":end,
            "conversion_window":current["window_seconds"],
            "lateness_allowance":current["late_seconds"],
            "cents":current["cents"],
        })
    return {"offer":offer["offer"],"intervals":periods}
