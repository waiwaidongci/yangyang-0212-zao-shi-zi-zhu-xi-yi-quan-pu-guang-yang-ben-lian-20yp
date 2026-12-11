"""Pin online exposures to the offer revision actually seen by a visitor."""
import re

from domain.campaigns import get_offer, get_site, pause_clock, terms_at
from domain.fields import integer, label, lookup, text
from runtime.errors import BusinessError

VISITOR = re.compile(r"vis-[a-z0-9]{3,24}$")


def diagnostic(conn, offer, clock, reason):
    conn.execute("INSERT INTO exposure_diagnostics(offer,received_at,code) VALUES(?,?,?)",(offer,clock,reason))
    return {"state":"excluded","reason":reason,"offer":offer}


def row(conn, key):
    return lookup(conn,"SELECT * FROM coupon_impressions WHERE impression=?",(key,),missing="Exposure is missing")


def ingest(conn, body, role=None):
    impression = text(body,"impression",limit=40)
    offer = get_offer(conn,text(body,"offer"))
    clock = integer(body,"happened",minimum=1)
    observed = integer(body,"observed",minimum=clock)
    minute = integer(body,"minute",maximum=1439)
    visitor = body.get("visitor")
    channel = label(body,"channel",("kiosk","receipt","app"))
    known = conn.execute("SELECT * FROM coupon_impressions WHERE impression=?",(impression,)).fetchone()
    if known:
        saved = tuple(known[key] for key in ("offer","visitor","channel","happened_at","observed_at","minute_of_day"))
        if saved != (offer["offer"],visitor,channel,clock,observed,minute):
            raise BusinessError("Exposure identifier was used for a different impression")
        return {"state":"unchanged","impression":impression,"revision":known["revision"]}
    if not isinstance(visitor,str) or not VISITOR.fullmatch(visitor):
        return diagnostic(conn,offer["offer"],observed,"dirty_visitor")
    retired=pause_clock(conn,offer["offer"])
    if retired is not None and clock>=retired:
        return diagnostic(conn,offer["offer"],observed,"offer_inactive")
    terms=terms_at(conn,offer["offer"],clock)
    if terms is None:
        return diagnostic(conn,offer["offer"],observed,"missing_terms")
    site=get_site(conn,offer["site"])
    if not site["open_minute"]<=minute<site["close_minute"]:
        return diagnostic(conn,offer["offer"],observed,"clock_outside_site")
    conn.execute("INSERT INTO coupon_impressions VALUES(?,?,?,?,?,?,?,?,'serve')",
                 (impression,offer["offer"],terms["revision"],visitor,channel,clock,observed,minute))
    return {"state":"seen","impression":impression,"revision":terms["revision"],"window":terms["window_seconds"]}


def inspect(conn, body, role=None):
    event=row(conn,text(body,"impression"))
    keys=("impression","offer","revision","channel","happened_at","observed_at","status")
    return {key:event[key] for key in keys}


def gap_report(conn, body, role=None):
    offer=get_offer(conn,text(body,"offer"))["offer"]
    start=integer(body,"start",minimum=1)
    stop=integer(body,"stop",minimum=start)
    blockers=conn.execute(
        "SELECT code,count(*) number FROM exposure_diagnostics "
        "WHERE offer=? AND received_at BETWEEN ? AND ? GROUP BY code ORDER BY code",
        (offer,start,stop),
    )
    seen=conn.execute(
        "SELECT channel,count(*) number FROM coupon_impressions "
        "WHERE offer=? AND observed_at BETWEEN ? AND ? GROUP BY channel ORDER BY channel",
        (offer,start,stop),
    )
    blocked={item["code"]:item["number"] for item in blockers}
    channels={item["channel"]:item["number"] for item in seen}
    return {
        "offer":offer,"window":[start,stop],
        "accepted":sum(channels.values()),"rejected":sum(blocked.values()),
        "channels":channels,"reasons":blocked,
    }


def seen_for_visitor(conn, visitor, after, until):
    return conn.execute(
        "SELECT * FROM coupon_impressions WHERE visitor=? AND happened_at BETWEEN ? AND ? "
        "ORDER BY happened_at DESC, impression",
        (visitor,after,until),
    ).fetchall()


def latency(conn, body, role=None):
    offer=get_offer(conn,text(body,"offer"))["offer"]
    asof=integer(body,"asof",minimum=1)
    min_lag=integer(body,"minimum_latency",default=0)
    limit=integer(body,"limit",minimum=1,maximum=50,default=12)
    sql=(
        "SELECT impression, revision, channel, happened_at, observed_at, "
        "observed_at-happened_at AS delivery_latency "
        "FROM coupon_impressions WHERE offer=? AND observed_at<=? AND observed_at-happened_at>=? "
        "ORDER BY delivery_latency DESC,happened_at,impression LIMIT ?"
    )
    items=conn.execute(sql,(offer,asof,min_lag,limit)).fetchall()
    high=max((item["delivery_latency"] for item in items),default=0)
    return {
        "offer":offer, "asof":asof, "threshold":min_lag,
        "nonempty":bool(items), "peak_delay":high,
        "slow_exposures":[dict(item) for item in items],
    }


def candidate_count(conn, body, role=None):
    visitor=text(body,"visitor",limit=28)
    from_time=integer(body,"from",minimum=1)
    until=integer(body,"until",minimum=from_time)
    items=seen_for_visitor(conn,visitor,from_time,until)
    by_offer={}
    for item in items:
        by_offer[item["offer"]]=by_offer.get(item["offer"],0)+1
    return {"touches":len(items),"offers":by_offer}
