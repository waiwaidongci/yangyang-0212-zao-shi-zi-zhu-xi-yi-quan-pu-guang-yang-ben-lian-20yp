"""Freeze point-in-time features and mature conversion labels without rewriting old samples."""
from hashlib import sha256

from domain.campaigns import get_offer, revision
from domain.fields import integer, lookup, text
from domain.redemptions import attribution_at
from domain.signals import features_at
from runtime.dispatch import canonical
from runtime.errors import BusinessError

ROW_FIELDS=(
    "impression","terms_revision","exposure_at","channel","state","feature_sampled","feature_revision",
    "queue_size","wait_minutes","observed_conversion","receipt",
)


def materialize(conn,offer,asof,end):
    output=[]
    pending=[]
    impressions=conn.execute(
        "SELECT * FROM coupon_impressions WHERE offer=? AND happened_at<=? AND observed_at<=? ORDER BY impression",
        (offer["offer"],end,asof),
    )
    for impression in impressions:
        terms=revision(conn,offer["offer"],impression["revision"])
        deadline=impression["happened_at"]+terms["window_seconds"]+terms["late_seconds"]
        if deadline>asof:
            pending.append(impression["impression"])
            continue
        receipts=attribution_at(conn,impression["impression"],asof)
        feature=features_at(conn,offer["site"],impression["happened_at"])
        saved=(impression["impression"],impression["revision"],impression["happened_at"],impression["channel"],
               feature["state"],feature["sampled"],feature["revision"],feature["queued"],feature["wait_minutes"],
               int(bool(receipts)),receipts[0]["receipt"] if receipts else None)
        output.append(dict(zip(ROW_FIELDS,saved,strict=True)))
    return output,pending


def coordinates(conn,body):
    offer=get_offer(conn,text(body,"offer"))
    cutoff=integer(body,"asof",minimum=1)
    end=integer(body,"exposures_through",minimum=1,maximum=cutoff,default=cutoff)
    return offer,cutoff,end


def preview(conn, body, role=None):
    offer,cutoff,end=coordinates(conn,body)
    rows,pending=materialize(conn,offer,cutoff,end)
    return {"offer":offer["offer"],"asof":cutoff,"rows":rows,"pending":pending}


def freeze(conn, body, role=None):
    offer,cutoff,end=coordinates(conn,body)
    key=text(body,"snapshot",limit=40)
    existing=conn.execute("SELECT * FROM wash_freezes WHERE snapshot=?",(key,)).fetchone()
    if existing:
        if (existing["offer"],existing["asof"],existing["observed_end"])!=(offer["offer"],cutoff,end):
            raise BusinessError("Snapshot identifier cannot be repurposed")
        return {"snapshot":key,"state":"unchanged","digest":existing["digest"],"entries":existing["entries"]}
    rows,pending=materialize(conn,offer,cutoff,end)
    if not rows:
        raise BusinessError("No mature exposures can be frozen at this time")
    digest=sha256(canonical(rows).encode()).hexdigest()
    conn.execute("INSERT INTO wash_freezes VALUES(?,?,?,?,?,?)",(key,offer["offer"],cutoff,end,digest,len(rows)))
    conn.executemany("INSERT INTO wash_sample_rows VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                     ((key,*(row[field] for field in ROW_FIELDS)) for row in rows))
    return {"snapshot":key,"state":"frozen","entries":len(rows),"pending":len(pending),"digest":digest}


def export(conn, body, role=None):
    key=text(body,"snapshot",limit=40)
    receipt=lookup(conn,"SELECT * FROM wash_freezes WHERE snapshot=?",(key,),missing="Snapshot does not exist")
    metrics=conn.execute("SELECT * FROM wash_sample_rows WHERE snapshot=? ORDER BY impression",(key,))
    rows=[{field:row[field] for field in ROW_FIELDS} for row in metrics]
    return {
        "snapshot":key,"asof":receipt["asof"],"offer":receipt["offer"],"digest":receipt["digest"],
        "entries":receipt["entries"],"rows":rows,
    }


def compare(conn, body, role=None):
    old=export(conn,{"snapshot":text(body,"baseline")})
    new=export(conn,{"snapshot":text(body,"candidate")})
    if old["offer"]!=new["offer"] or old["asof"]>=new["asof"]:
        raise BusinessError("Compare successive freezes from the same offer")
    previous={row["impression"]:row for row in old["rows"]}
    added=[]
    flipped=[]
    for row in new["rows"]:
        key=row["impression"]
        if key not in previous:
            added.append(key)
        elif row["observed_conversion"]!=previous[key]["observed_conversion"]:
            flipped.append({field:row[field] for field in ("impression","receipt","observed_conversion")})
    return {"baseline":old["snapshot"],"candidate":new["snapshot"],"additions":added,"label_changes":flipped}


def coverage(conn, body, role=None):
    frozen=export(conn,body)
    bins={}
    for row in frozen["rows"]:
        bucket=bins.setdefault(row["channel"],{
            "samples":0,"without_signal":0,"converted":0,"revisions":set(),
        })
        bucket["samples"]+=1
        bucket["without_signal"]+=int(row["state"]!="ok")
        bucket["converted"]+=row["observed_conversion"]
        bucket["revisions"].add(row["terms_revision"])
    for bucket in bins.values():
        bucket["revisions"]=sorted(bucket["revisions"])
        bucket["usable_signal"]=bucket["samples"]-bucket["without_signal"]
        bucket["conversion_rate"]=round(bucket["converted"]/bucket["samples"],4)
    return {"snapshot":frozen["snapshot"],"signals":bins,"entries":frozen["entries"]}
