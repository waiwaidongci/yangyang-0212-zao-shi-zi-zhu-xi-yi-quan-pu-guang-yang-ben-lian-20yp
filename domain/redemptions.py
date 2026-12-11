"""Associate coupon receipts to their exposure and resolve labels as of an ingestion cutoff."""
from domain.campaigns import revision
from domain.exposures import row, seen_for_visitor
from domain.fields import integer, lookup, text
from runtime.errors import BusinessError


def validate_payment(exposure, visitor, clock, terms):
    start=exposure["happened_at"]
    if visitor != exposure["visitor"]:
        raise BusinessError("Receipt visitor differs from the exposure visitor")
    if not start <= clock <= start+terms["window_seconds"]:
        raise BusinessError("Receipt is outside the exposure conversion window")


def eligible(conn, visitor, at, offer):
    matches=[]
    for candidate in seen_for_visitor(conn,visitor,max(0,at-86400),at):
        if candidate["offer"]!=offer:
            continue
        terms=revision(conn,candidate["offer"],candidate["revision"])
        if at<=candidate["happened_at"]+terms["window_seconds"]:
            matches.append(candidate)
    return matches


def redeem(conn, body, role=None):
    receipt=text(body,"receipt",limit=40)
    visitor=text(body,"visitor",limit=28)
    clock=integer(body,"redeemed",minimum=1)
    received=integer(body,"received",minimum=clock)
    cents=integer(body,"cents",minimum=1,maximum=10000)
    explicit=body.get("impression")
    if explicit:
        exposure=row(conn,text(body,"impression"))
    else:
        candidates=eligible(conn,visitor,clock,text(body,"offer"))
        if not candidates:
            raise BusinessError("No eligible attribution candidate")
        exposure=candidates[0]
    terms=revision(conn,exposure["offer"],exposure["revision"])
    validate_payment(exposure,visitor,clock,terms)
    if cents != terms["cents"]:
        raise BusinessError("Voucher credits differ from the pinned offer terms")
    existing=conn.execute("SELECT * FROM wash_redemptions WHERE receipt=?",(receipt,)).fetchone()
    values=(receipt,exposure["impression"],visitor,clock,received,cents)
    if existing and tuple(existing)!=values:
        raise BusinessError("Receipt already attributed to different evidence")
    if existing is None:
        conn.execute("INSERT INTO wash_redemptions VALUES(?,?,?,?,?,?)",values)
    return {
        "receipt":receipt,"attributed_to":exposure["impression"],
        "offer_revision":exposure["revision"],"state":"attributed" if existing is None else "unchanged",
    }


def void(conn, body, role=None):
    receipt=text(body,"receipt")
    origin=lookup(conn,"SELECT * FROM wash_redemptions WHERE receipt=?",(receipt,),missing="Receipt was not recorded")
    revoked=integer(body,"revoked",minimum=origin["redeemed_at"])
    received=integer(body,"received",minimum=max(revoked,origin["received_at"]))
    reason=text(body,"reason",limit=140)
    known=conn.execute("SELECT * FROM wash_refunds WHERE receipt=?",(receipt,)).fetchone()
    if known:
        raise BusinessError("This receipt is already void")
    conn.execute("INSERT INTO wash_refunds VALUES(?,?,?,?)",(receipt,revoked,received,reason))
    return {"receipt":receipt,"state":"void","visible_at":received,"impression":origin["impression"]}


def attribution_at(conn, impression, asof):
    candidates=conn.execute(
        "SELECT receipt,redeemed_at,received_at,cents FROM wash_receipt_status "
        "WHERE impression=? AND received_at<=? AND (refunded_at IS NULL OR refunded_at>?) "
        "ORDER BY redeemed_at,receipt",(impression,asof,asof),
    ).fetchall()
    return [dict(candidate) for candidate in candidates]


def inspect(conn, body, role=None):
    impression=row(conn,text(body,"impression"))
    cutoff=integer(body,"asof",minimum=1)
    receipts=attribution_at(conn,impression["impression"],cutoff)
    return {"impression":impression["impression"],"asof":cutoff,"receipts":receipts}


def audit(conn, body, role=None):
    key=text(body,"receipt")
    receipt=lookup(conn,"SELECT * FROM wash_receipt_status WHERE receipt=?",(key,),missing="No receipt was recorded")
    asof=integer(body,"asof",minimum=1)
    exposure=row(conn,receipt["impression"])
    terms=revision(conn,exposure["offer"],exposure["revision"])
    last=exposure["happened_at"]+terms["window_seconds"]
    settle=last+terms["late_seconds"]
    flags=[]
    if asof<receipt["received_at"]:
        flags.append("not_yet_ingested")
    else:
        if receipt["received_at"]>settle:
            flags.append("offline_reconciliation")
        refunded=receipt["refunded_at"]
        if refunded is not None and refunded<=asof:
            flags.append("void_visible")
    return {
        "receipt":key,"impression":receipt["impression"],"cents":receipt["cents"],
        "exposure_clock":exposure["happened_at"],
        "conversion_deadline":last,"settlement_deadline":settle,
        "received_at":receipt["received_at"],"flags":flags,
    }


def preview_attribution(conn, body, role=None):
    visitor=text(body,"visitor",limit=28)
    at=integer(body,"at",minimum=1)
    offer=text(body,"offer")
    offer_row=conn.execute("SELECT 1 FROM wash_offers WHERE offer=?",(offer,)).fetchone()
    if offer_row is None:
        raise BusinessError("Offer is unknown",404,code="not_found")
    candidates=eligible(conn,visitor,at,offer)
    response=[row["impression"] for row in candidates]
    return {"offer":offer,"at":at,"eligible":response,"proposed":response[0] if response else None}
