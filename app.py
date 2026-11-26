"""Car Sales CRM - tells the sales team WHO to call, WHICH car to offer and WHICH channel to use.

Runs locally with Streamlit (http://127.0.0.1:8501). All data lives in car_sales_data.xlsx next to
this file; photos and fonts are in ./static, so nothing is loaded from the internet.

Board modules -> pages:
    Analysis  -> Analysis (purchase cycle of each customer)
    Comm.     -> Communication (home visit / phone call / gift, and the feedback from customers)
    Content   -> Cars (car info and stock that we recommend)
    Lead/Media-> Lead / Media (where customers come from)
    Marketing -> Marketing (AI) (video ads + social posts from a request, see marketing.py)
"""
from datetime import date, datetime
from html import escape
from io import BytesIO
from pathlib import Path
import os
import shutil

import pandas as pd
import streamlit as st

import marketing as mk

BASE = Path(__file__).resolve().parent
DATA_FILE = BASE / "car_sales_data.xlsx"
SHEETS = {
    "Customers": ["customer_id", "name", "phone", "address", "lead_source"],
    "Sales": ["sale_id", "customer_id", "date", "car", "segment", "price"],
    "Cars": ["brand", "model", "year", "segment", "price", "fuel", "stock", "description"],
    "Contacts": ["date", "customer_id", "method", "result", "note"],
}
SEGMENTS = ["Economy", "Mid-size", "SUV", "Premium", "Electric"]
SOURCES = ["Instagram", "Google Ads", "Referral", "Car fair", "Walk-in", "Website"]
METHODS = ["Phone call", "Home visit", "Gift delivery", "Showroom invitation", "SMS", "Email"]
RESULTS = ["Reached - interested", "Reached - not interested", "Not reached", "Appointment booked", "Sale made"]
POSITIVE = {"Reached - interested", "Appointment booked", "Sale made"}
STATUS_RANK = {"CALL NOW": 0, "Soon": 1, "Contacted": 2, "Wait": 3}
TIER_RANK = {"VIP": 0, "Loyal": 1, "Standard": 2}
TODAY = pd.Timestamp(date.today())
DAYS_PER_YEAR = 365.25
DAYS_PER_MONTH = 30.44

st.set_page_config(page_title="Car Sales CRM", page_icon=str(BASE / "static" / "img" / "showroom.jpg"), layout="wide")


# ---------- Look & feel ----------
# Colours: ink #141B2B, copper #C8562E, sand #F5F1EA. Photos are local files in static/img.
CSS = """
<style>
:root{--ink:#141B2B;--copper:#C8562E;--sand:#F5F1EA;--card:#FFFDF9;--line:#E5DCCD;--muted:#736B5E;
      --red:#C8412E;--amber:#D98A1E;--green:#2F7D6D;--blue:#2F5D8C}
.stApp{background:
  radial-gradient(1100px 520px at 105% -12%, #F1DCCB 0%, transparent 62%),
  radial-gradient(900px 520px at -12% 112%, #E1E5EC 0%, transparent 58%), var(--sand);}
[data-testid="stMainBlockContainer"]{padding-top:2.2rem;max-width:1380px}
[data-testid="stHeader"]{background:transparent}

@keyframes rise{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:none}}
@keyframes drift{from{transform:scale(1.1)}to{transform:scale(1)}}
@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}

/* Photo header on every page */
.hero{position:relative;overflow:hidden;border-radius:24px;min-height:230px;padding:34px 40px;margin-bottom:24px;
      display:flex;flex-direction:column;justify-content:flex-end;animation:rise .7s cubic-bezier(.2,.7,.2,1) both;
      box-shadow:0 24px 48px -28px rgba(20,27,43,.7)}
.hero .bg{position:absolute;inset:0;background-size:cover;background-position:center 60%;animation:drift 12s ease-out both}
.hero:after{content:"";position:absolute;inset:0;
      background:linear-gradient(100deg,rgba(13,18,29,.94) 0%,rgba(13,18,29,.72) 42%,rgba(13,18,29,.08) 100%)}
.hero>*:not(.bg){position:relative;z-index:1}
.hero .kicker{font-size:.72rem;letter-spacing:.22em;text-transform:uppercase;color:#F0A27E;font-weight:700}
.hero .kicker:before{content:"";display:inline-block;width:26px;height:2px;background:#F0A27E;vertical-align:middle;
      margin-right:10px;transform-origin:left;animation:grow .8s .3s ease both}
.hero h1{font-size:2.5rem;line-height:1.1;margin:.35rem 0 .5rem;color:#FFF8EF;font-weight:800;letter-spacing:-.02em;padding:0}
.hero p{max-width:620px;color:#DCD5C8;margin:0;font-size:1rem;line-height:1.55}
.hero p b{color:#fff}

/* Number cards */
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:0 0 22px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px 20px 18px;position:relative;
      overflow:hidden;animation:rise .6s ease both;transition:transform .2s ease,box-shadow .2s ease}
.stat:hover{transform:translateY(-3px);box-shadow:0 16px 30px -22px rgba(20,27,43,.55)}
.stat:nth-child(2){animation-delay:.07s}.stat:nth-child(3){animation-delay:.14s}
.stat:nth-child(4){animation-delay:.21s}.stat:nth-child(5){animation-delay:.28s}
.stat:before{content:"";position:absolute;left:0;top:0;right:0;height:3px;background:var(--tone,var(--ink));
      transform-origin:left;animation:grow .9s .25s ease both}
.stat .label{color:var(--muted);font-size:.72rem;text-transform:uppercase;letter-spacing:.12em;font-weight:700}
.stat .value{font-size:2.1rem;font-weight:800;color:var(--tone,var(--ink));line-height:1.05;margin-top:8px;letter-spacing:-.02em}
.stat .hint{color:var(--muted);font-size:.8rem;margin-top:2px}

/* Text cards and section titles */
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px 22px;margin:4px 0 18px;
      animation:rise .6s .1s ease both;line-height:1.6}
.card .row{display:grid;grid-template-columns:150px 1fr;gap:10px;padding:6px 0;border-bottom:1px dashed var(--line)}
.card .row:last-child{border-bottom:0}
.card .k{color:var(--muted);font-size:.78rem;text-transform:uppercase;letter-spacing:.1em;font-weight:700;padding-top:2px}
.section{font-weight:800;font-size:1.12rem;color:var(--ink);margin:22px 0 10px;display:flex;align-items:center;gap:10px}
.section:before{content:"";width:22px;height:3px;border-radius:2px;background:var(--copper)}
.person{display:flex;align-items:center;gap:16px;margin:4px 0 16px;animation:rise .5s ease both}
.avatar{width:54px;height:54px;border-radius:16px;background:linear-gradient(135deg,#C8562E,#8E3A20);color:#fff;
      display:grid;place-items:center;font-weight:800;font-size:1.15rem;letter-spacing:.02em}
.person h3{margin:0;padding:0;font-size:1.45rem;font-weight:800}
.person span{color:var(--muted)}
.pill{display:inline-block;padding:3px 12px;border-radius:99px;font-size:.75rem;font-weight:700;letter-spacing:.04em}

/* Streamlit widgets */
[data-testid="stDataFrame"]{animation:rise .6s .12s ease both;border-radius:14px;
      box-shadow:0 18px 36px -30px rgba(20,27,43,.55)}
[data-testid="stForm"]{background:var(--card);border:1px solid var(--line);border-radius:18px;animation:rise .6s .18s ease both}
[data-testid="stExpander"] details{background:var(--card);border-radius:16px}
[data-testid="stVegaLiteChart"],[data-testid="stArrowVegaLiteChart"]{background:var(--card);border:1px solid var(--line);
      border-radius:18px;padding:14px;animation:rise .6s .2s ease both}
.stButton button,.stDownloadButton button,[data-testid="stFormSubmitButton"] button{font-weight:700;
      transition:transform .15s ease,box-shadow .15s ease}
.stButton button:hover,.stDownloadButton button:hover,[data-testid="stFormSubmitButton"] button:hover{
      transform:translateY(-1px);box-shadow:0 10px 20px -12px rgba(200,86,46,.8)}

/* Sidebar: photo fading into ink, radio list as navigation */
[data-testid="stSidebar"]>div:first-child{background:
      linear-gradient(180deg,rgba(20,27,43,.55) 0%,rgba(20,27,43,.92) 170px,#141B2B 300px),
      url("app/static/img/road.jpg") center top/auto 320px no-repeat,#141B2B}
.brand{display:flex;align-items:center;gap:12px;margin:6px 0 26px}
.brand .mark{width:42px;height:42px;border-radius:12px;background:#C8562E;color:#fff;display:grid;place-items:center;
      font-weight:800;letter-spacing:.04em;box-shadow:0 8px 20px -8px rgba(200,86,46,.9)}
.brand b{display:block;color:#FFF8EF;font-size:1.1rem;font-weight:800;letter-spacing:-.01em}
.brand span{color:#B9B1A3;font-size:.78rem;letter-spacing:.06em}
.navlabel{color:#8F8879;font-size:.7rem;letter-spacing:.2em;text-transform:uppercase;font-weight:700;margin:0 0 6px 4px}
[data-testid="stSidebar"] [role="radiogroup"]{gap:2px}
[data-testid="stSidebar"] [role="radiogroup"] label{padding:9px 12px;border-radius:12px;margin:0;width:100%;
      transition:background .2s ease,padding-left .2s ease}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:rgba(255,255,255,.06);padding-left:16px}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:rgba(224,122,76,.18);
      box-shadow:inset 3px 0 0 #E07A4C}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p{color:#FFF8EF;font-weight:700}
[data-testid="stSidebar"] [data-testid="stRadioOption"] div:has(>[data-testid="stMarkdownContainer"])>div:first-child{display:none}
[data-testid="stSidebar"] [role="radiogroup"]>*{width:100%}
</style>
"""

STATUS_STYLE = {
    "CALL NOW": "background-color:#F7DED4;color:#A3331E;font-weight:700",
    "Soon": "background-color:#F8EACB;color:#8A5A0B;font-weight:700",
    "Contacted": "background-color:#E9E5DD;color:#5B5649",
    "Wait": "background-color:#DCEBE5;color:#23634F",
}
TIER_STYLE = {"VIP": "color:#C8562E;font-weight:700", "Loyal": "color:#2F5D8C;font-weight:600", "Standard": "color:#736B5E"}
PILL = {"CALL NOW": ("#F7DED4", "#A3331E"), "Soon": ("#F8EACB", "#8A5A0B"), "Contacted": ("#E9E5DD", "#5B5649"),
        "Wait": ("#DCEBE5", "#23634F"), "VIP": ("#F3DDD2", "#C8562E"), "Loyal": ("#DDE6F0", "#2F5D8C"),
        "Standard": ("#ECE6DA", "#736B5E")}


def hero(kicker: str, title: str, text: str, image: str):
    st.html(f'<div class="hero"><div class="bg" style="background-image:url(\'app/static/img/{image}\')"></div>'
            f'<div class="kicker">{kicker}</div><h1>{title}</h1><p>{text}</p></div>')


def stats(items):
    """items: (label, value, hint, colour) tuples shown as animated cards."""
    cards = "".join(f'<div class="stat" style="--tone:{escape(str(tone))}"><div class="label">{escape(str(label))}</div>'
                    f'<div class="value">{escape(str(value))}</div><div class="hint">{escape(str(hint))}</div></div>'
                    for label, value, hint, tone in items)
    st.html(f'<div class="stats">{cards}</div>')


def section(title: str):
    st.html(f'<div class="section">{escape(str(title))}</div>')


def pill(text: str) -> str:
    bg, fg = PILL.get(text, ("#ECE6DA", "#736B5E"))
    return f'<span class="pill" style="background:{bg};color:{fg}">{escape(text)}</span>'


def styled(df: pd.DataFrame):
    """Colour the status and tier columns of a table."""
    s = df.style
    if "status" in df:
        s = s.map(lambda v: STATUS_STYLE.get(v, ""), subset=["status"])
    if "tier" in df:
        s = s.map(lambda v: TIER_STYLE.get(v, ""), subset=["tier"])
    return s


# ---------- Data: the Excel file is the database ----------
def clean(data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Give every sheet the expected columns and types."""
    out = {}
    for sheet, cols in SHEETS.items():
        out[sheet] = data.get(sheet, pd.DataFrame(columns=cols)).reindex(columns=cols).copy()
    for sheet in ("Sales", "Contacts"):
        out[sheet]["date"] = pd.to_datetime(out[sheet]["date"], errors="coerce", format="mixed", dayfirst=True)
    for sheet in ("Customers", "Sales", "Contacts"):
        out[sheet]["customer_id"] = pd.to_numeric(out[sheet]["customer_id"], errors="coerce").astype("Int64")
    for sheet, col in (("Sales", "price"), ("Cars", "price"), ("Cars", "stock"), ("Cars", "year")):
        out[sheet][col] = pd.to_numeric(out[sheet][col], errors="coerce").fillna(0).astype(int)
    for sheet, col in (("Customers", "phone"), ("Customers", "address"), ("Contacts", "note"), ("Cars", "description")):
        out[sheet][col] = out[sheet][col].fillna("").astype(str)
    return out


@st.cache_data
def load_data(mtime: float) -> dict[str, pd.DataFrame]:
    return clean(pd.read_excel(DATA_FILE, sheet_name=None))


def save_data(data: dict[str, pd.DataFrame]) -> bool:
    try:
        with pd.ExcelWriter(DATA_FILE, engine="openpyxl") as writer:
            for sheet, cols in SHEETS.items():
                df = data[sheet][cols].copy()
                if "date" in df:
                    df["date"] = df["date"].dt.date
                df.to_excel(writer, sheet_name=sheet, index=False)
    except PermissionError:
        st.error("Could not save. Close car_sales_data.xlsx in Excel and try again.")
        return False
    load_data.clear()
    return True


def to_excel_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name, index=False)
    return buf.getvalue()


# ---------- Analysis: who, when, how, which car ----------
def analyze(data, default_cycle: float, vip_count: int, vip_spend: int) -> pd.DataFrame:
    customers, sales, cars, contacts = (data[k] for k in SHEETS)
    in_stock = cars[cars["stock"] > 0].sort_values(["year", "price"], ascending=[False, True])
    rows = []
    for c in customers.itertuples(index=False):
        s = sales[sales["customer_id"] == c.customer_id].dropna(subset=["date"]).sort_values("date")
        if s.empty:
            continue
        k = contacts[contacts["customer_id"] == c.customer_id].dropna(subset=["date"]).sort_values("date")
        n = len(s)
        first, last = s["date"].iloc[0], s["date"].iloc[-1]
        last_sale = s.iloc[-1]

        # Average replacement cycle; a single purchase uses the default cycle
        cycle = (last - first).days / DAYS_PER_YEAR / (n - 1) if n >= 2 else default_cycle
        if cycle <= 0:
            cycle = default_cycle
        expected = last + pd.Timedelta(days=cycle * DAYS_PER_YEAR)
        months_left = (expected - TODAY).days / DAYS_PER_MONTH
        years_since = (TODAY - last).days / DAYS_PER_YEAR
        total = int(s["price"].sum())

        if months_left <= 0:
            status = "CALL NOW"
        elif months_left <= 6:
            status = "Soon"
        else:
            status = "Wait"
        last_contact = k.iloc[-1] if not k.empty else None
        if last_contact is not None and (TODAY - last_contact["date"]).days < 30 and status != "Wait":
            status = "Contacted"

        # Comm. module: the more valuable the customer, the more personal the contact
        if n >= vip_count or total >= vip_spend:
            tier, channel = "VIP", "Home visit + gift"
            comm = "Sales manager visits the customer at home and brings a gift (e.g. free service package)"
        elif n >= 2:
            tier, channel = "Loyal", "Phone call + test drive invite"
            comm = "Call the customer and invite them to the showroom for a test drive"
        else:
            tier, channel = "Standard", "SMS/Email, then phone call"
            comm = "Send a campaign SMS/email; call if they show interest"
        if last_contact is not None and last_contact["result"] == "Reached - not interested":
            comm += " (not interested last time - warm up with a gift or campaign first)"

        # Content module: newest in-stock cars in the same segment (VIPs also see Premium)
        mask = in_stock["segment"] == last_sale["segment"]
        if tier == "VIP":
            mask |= in_stock["segment"] == "Premium"
        recs = in_stock[mask].head(3)
        if recs.empty:
            recs = in_stock.head(2)
        rec_names = [f"{r.brand} {r.model} ({r.year})" for r in recs.itertuples()]

        why = (f"Bought {n} times, changes car every ~{cycle:.1f} years, last purchase {years_since:.1f} years ago"
               if n >= 2 else
               f"Single purchase {years_since:.1f} years ago ({last_sale['car']}), default {default_cycle:g}-year cycle")
        rows.append({
            "customer_id": c.customer_id, "name": c.name, "phone": c.phone, "address": c.address,
            "lead_source": c.lead_source, "status": status, "tier": tier, "purchases": n,
            "last_car": last_sale["car"], "last_purchase": last.date(), "years_since": round(years_since, 1),
            "cycle_years": round(cycle, 1), "expected_next": expected.date(), "months_left": round(months_left),
            "total_spent": total, "why": why,
            "recommended_car": rec_names[0] if rec_names else "No suitable car in stock",
            "car_price": int(recs["price"].iloc[0]) if rec_names else 0,
            "alternatives": ", ".join(rec_names[1:]),
            "channel": channel, "comm": comm,
            "content": f"{rec_names[0].rsplit(' (', 1)[0]} brochure + price offer" if rec_names else "General campaign",
            "media": f"Targeted ad on {c.lead_source}",
        })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["_s"] = df["status"].map(STATUS_RANK)
    df["_t"] = df["tier"].map(TIER_RANK)
    return df.sort_values(["_s", "_t", "months_left"]).drop(columns=["_s", "_t"]).reset_index(drop=True)


# ---------- Shared widgets ----------
def contact_form(data, customer_ids, key: str, suggested: dict | None = None):
    """Log a call/visit/gift and its result (the feedback arrow from the customer)."""
    names = data["Customers"].set_index("customer_id")["name"]
    with st.form(key, clear_on_submit=True):
        cols = st.columns([2, 1, 1.5, 1.5])
        cid = cols[0].selectbox("Customer", customer_ids, format_func=lambda i: names.get(i, str(i)))
        when = cols[1].date_input("Date", value=date.today())
        method = cols[2].selectbox("Method", METHODS)
        result = cols[3].selectbox("Result", RESULTS)
        note = st.text_input("Note")
        if suggested:
            st.caption("Suggested channel: " + " · ".join(f"{names.get(i, i)}: {ch}" for i, ch in list(suggested.items())[:3]) + " …")
        if st.form_submit_button("Save contact", type="primary"):
            row = pd.DataFrame([{"date": pd.Timestamp(when), "customer_id": cid, "method": method, "result": result, "note": note}])
            data["Contacts"] = pd.concat([data["Contacts"], row], ignore_index=True)
            if save_data(data):
                st.success(f"Saved: {method} with {names.get(cid, cid)} - {result}")
                st.rerun()


GBP = st.column_config.NumberColumn(format="£%d")


# ---------- Pages ----------
def page_call_list(data, an):
    hero("Today", "Call list",
         "Who to call, <b>which car to offer</b> and <b>which channel to use</b>. "
         "Customers who are due come first, then VIP, Loyal and Standard.", "showroom.jpg")
    calls = an[an["status"].isin(["CALL NOW", "Soon"])] if not an.empty else an
    stats([
        ("Call now", int((an["status"] == "CALL NOW").sum()) if not an.empty else 0, "next purchase is due", "#C8412E"),
        ("Due soon", int((an["status"] == "Soon").sum()) if not an.empty else 0, "within 6 months", "#D98A1E"),
        ("Customers", len(data["Customers"]), "in the database", "#141B2B"),
        ("Cars in stock", int(data["Cars"]["stock"].sum()), "ready to offer", "#2F7D6D"),
    ])
    if calls.empty:
        st.info("Nobody needs to be called right now.")
        return
    show = calls.copy()
    show.insert(0, "#", range(1, len(show) + 1))
    cols = ["#", "status", "tier", "name", "phone", "address", "why", "recommended_car", "car_price", "alternatives",
            "channel", "content", "media"]
    st.dataframe(styled(show[cols]), hide_index=True, width="stretch", height=min(600, 38 + 35 * len(show)),
                 column_config={"car_price": GBP, "why": st.column_config.TextColumn("why now?", width="large"),
                                "channel": st.column_config.TextColumn("Comm. (channel)"),
                                "content": "Content", "media": "Media"})
    st.download_button("Download call list (Excel)", to_excel_bytes({"Call list": show[cols + ["comm"]]}),
                       file_name=f"call_list_{date.today()}.xlsx")
    section("Log a contact")
    contact_form(data, calls["customer_id"].tolist(), "call_list_form", dict(zip(calls["customer_id"], calls["channel"])))


def page_analysis(data, an):
    hero("Analysis", "Purchase cycles",
         "Each customer's replacement cycle is calculated from their purchase history. "
         "When the next purchase is due, the status becomes <b>CALL NOW</b>.", "road.jpg")
    if an.empty:
        st.info("No sales data yet.")
        return
    c1, c2 = st.columns(2)
    status = c1.multiselect("Status", list(STATUS_RANK), default=list(STATUS_RANK))
    tier = c2.multiselect("Tier", list(TIER_RANK), default=list(TIER_RANK))
    view = an[an["status"].isin(status) & an["tier"].isin(tier)]
    st.dataframe(styled(view[
        ["status", "tier", "name", "purchases", "last_car", "last_purchase", "years_since", "cycle_years",
         "expected_next", "months_left", "total_spent", "recommended_car", "comm"]]),
        hide_index=True, width="stretch", column_config={"total_spent": GBP})
    section("Customers by status")
    st.bar_chart(an["status"].value_counts().reindex(list(STATUS_RANK), fill_value=0), color="#C8562E")


def page_customers(data, an):
    hero("Customers", "Customer history",
         "Every purchase and every conversation with a customer in one place.", "driver.jpg")
    cust = data["Customers"]
    q = st.text_input("Search (name, phone, address)")
    if q:
        hay = (cust["name"].astype(str) + " " + cust["phone"] + " " + cust["address"]).str.lower()
        cust = cust[hay.str.contains(q.lower(), regex=False)]
    if cust.empty:
        st.info("No customers found.")
    else:
        cid = st.selectbox("Select customer", cust["customer_id"].tolist(),
                           format_func=lambda i: cust.set_index("customer_id").at[i, "name"])
        show_customer(data, an, cid)

    with st.expander("Add new customer"):
        with st.form("new_customer", clear_on_submit=True):
            a, b = st.columns(2)
            name = a.text_input("Full name")
            phone = b.text_input("Phone")
            address = a.text_input("Address (for home visits)")
            source = b.selectbox("Where did they find us? (lead source)", SOURCES)
            if st.form_submit_button("Add customer", type="primary") and name:
                new_id = int(data["Customers"]["customer_id"].max() or 0) + 1
                row = pd.DataFrame([{"customer_id": new_id, "name": name, "phone": phone, "address": address, "lead_source": source}])
                data["Customers"] = pd.concat([data["Customers"], row], ignore_index=True)
                if save_data(data):
                    st.rerun()


def show_customer(data, an, cid):
    c = data["Customers"].set_index("customer_id").loc[cid]
    initials = "".join(p[0] for p in str(c["name"]).split()[:2]).upper()
    row = an[an["customer_id"] == cid]
    badges = f"{pill(row.iloc[0]['status'])} {pill(row.iloc[0]['tier'])}" if not row.empty else ""
    st.html(f'<div class="person"><div class="avatar">{escape(initials)}</div><div>'
            f'<h3>{escape(str(c["name"]))} {badges}</h3>'
            f'<span>{escape(c["phone"])} · {escape(c["address"])} · Lead source: {escape(str(c["lead_source"]))}</span></div></div>')
    if not row.empty:
        r = row.iloc[0]
        stats([
            ("Purchases", r["purchases"], f"total £{r['total_spent']:,}", "#141B2B"),
            ("Cycle", f"{r['cycle_years']} yrs", "between purchases", "#2F5D8C"),
            ("Last purchase", f"{r['years_since']} yrs", "ago", "#D98A1E"),
            ("Next purchase", r["expected_next"].strftime("%b %Y"), "expected", "#C8412E" if r["status"] == "CALL NOW" else "#2F7D6D"),
        ])
        alt = f'<div class="row"><div class="k">Alternatives</div><div>{escape(r["alternatives"])}</div></div>' if r["alternatives"] else ""
        st.html(f'<div class="card">'
                f'<div class="row"><div class="k">Why</div><div>{escape(r["why"])}</div></div>'
                f'<div class="row"><div class="k">How (Comm.)</div><div>{escape(r["comm"])}</div></div>'
                f'<div class="row"><div class="k">Which car</div><div><b>{escape(r["recommended_car"])}</b> · £{r["car_price"]:,}</div></div>'
                f'{alt}</div>')
    a, b = st.columns(2)
    sales = data["Sales"][data["Sales"]["customer_id"] == cid].sort_values("date", ascending=False)
    with a:
        section("Purchase history")
        st.dataframe(sales[["date", "car", "segment", "price"]], hide_index=True, width="stretch",
                     column_config={"price": GBP, "date": st.column_config.DateColumn()})
    contacts = data["Contacts"][data["Contacts"]["customer_id"] == cid].sort_values("date", ascending=False)
    with b:
        section("Contact history")
        st.dataframe(contacts[["date", "method", "result", "note"]], hide_index=True, width="stretch",
                     column_config={"date": st.column_config.DateColumn()})

    t1, t2 = st.tabs(["Log a contact", "Add a sale"])
    with t1:
        contact_form(data, [cid], f"contact_{cid}")
    with t2:
        cars = data["Cars"]
        labels = [f"{r.brand} {r.model} ({r.year})" for r in cars.itertuples()] + ["Other (not in stock)"]
        with st.form(f"sale_{cid}", clear_on_submit=True):
            x, y, z = st.columns(3)
            when = x.date_input("Date", value=date.today())
            pick = y.selectbox("Car", labels)
            price = z.number_input("Price (£, 0 = list price)", min_value=0, step=500)
            other = x.text_input("If other: car name")
            seg = y.selectbox("Segment (if other)", SEGMENTS)
            if st.form_submit_button("Save sale", type="primary"):
                idx = labels.index(pick)
                if idx < len(cars):
                    car = cars.iloc[idx]
                    name, seg, price = f"{car['brand']} {car['model']}", car["segment"], price or int(car["price"])
                    data["Cars"].loc[cars.index[idx], "stock"] = max(0, int(car["stock"]) - 1)
                else:
                    name = other or "Unknown car"
                new_id = int(data["Sales"]["sale_id"].max() or 0) + 1
                row = pd.DataFrame([{"sale_id": new_id, "customer_id": cid, "date": pd.Timestamp(when), "car": name, "segment": seg, "price": price}])
                data["Sales"] = pd.concat([data["Sales"], row], ignore_index=True)
                if save_data(data):
                    st.rerun()


def page_cars(data, an):
    hero("Content", "Cars and stock",
         "The cars we recommend to customers come from this list. Edit the table and press <b>Save cars</b>.",
         "dealership.jpg")
    cars = data["Cars"]
    stats([
        ("Models", len(cars), "in the catalogue", "#141B2B"),
        ("Units in stock", int(cars["stock"].sum()), "ready to deliver", "#2F7D6D"),
        ("Out of stock", int((cars["stock"] <= 0).sum()), "models", "#C8412E"),
        ("Average price", f"£{int(cars['price'].mean()) if len(cars) else 0:,}", "list price", "#D98A1E"),
    ])
    edited = st.data_editor(cars, num_rows="dynamic", hide_index=True, width="stretch",
                            column_config={"price": GBP, "segment": st.column_config.SelectboxColumn(options=SEGMENTS),
                                           "fuel": st.column_config.SelectboxColumn(options=["Petrol", "Diesel", "Hybrid", "Electric", "LPG"])})
    if st.button("Save cars", type="primary"):
        data["Cars"] = clean({"Cars": edited.dropna(subset=["brand", "model"])})["Cars"]
        if save_data(data):
            st.success("Cars saved.")
            st.rerun()


def page_communication(data, an):
    hero("Comm.", "Communication",
         "Every call, visit and gift - and which method actually works, based on the customers' answers.", "street.jpg")
    k = data["Contacts"].merge(data["Customers"][["customer_id", "name"]], on="customer_id", how="left")
    if k.empty:
        st.info("No contacts logged yet.")
        return
    stats_df = k.groupby("method").agg(contacts=("result", "size"),
                                       positive=("result", lambda r: r.isin(POSITIVE).sum())).reset_index()
    stats_df["success_rate_%"] = (stats_df["positive"] / stats_df["contacts"] * 100).round()
    best = stats_df.sort_values("success_rate_%", ascending=False).iloc[0]
    stats([
        ("Contacts logged", len(k), "all time", "#141B2B"),
        ("Positive answers", int(k["result"].isin(POSITIVE).sum()), "interested, booked or sold", "#2F7D6D"),
        ("Best method", best["method"], f"{best['success_rate_%']:.0f}% success", "#C8562E"),
    ])
    a, b = st.columns([1, 1])
    with a:
        section("Success by method")
        st.dataframe(stats_df.sort_values("success_rate_%", ascending=False), hide_index=True, width="stretch",
                     column_config={"success_rate_%": st.column_config.ProgressColumn("success rate", format="%d%%",
                                                                                      min_value=0, max_value=100)})
    with b:
        section("Success rate (%)")
        st.bar_chart(stats_df.set_index("method")["success_rate_%"], color="#2F5D8C", height=260)
    section("All contacts")
    st.dataframe(k.sort_values("date", ascending=False)[["date", "name", "method", "result", "note"]],
                 hide_index=True, width="stretch", column_config={"date": st.column_config.DateColumn()})


def page_media(data, an):
    hero("Lead / Media", "Where customers come from",
         "Which channel brings the most customers and revenue? Spend the ad budget accordingly.", "coast.jpg")
    s = data["Sales"].merge(data["Customers"][["customer_id", "lead_source"]], on="customer_id", how="left")
    by = pd.DataFrame({
        "customers": data["Customers"].groupby("lead_source").size(),
        "sales": s.groupby("lead_source").size(),
        "revenue": s.groupby("lead_source")["price"].sum(),
    }).fillna(0).astype(int).sort_values("revenue", ascending=False)
    by["revenue_per_customer"] = (by["revenue"] / by["customers"].where(by["customers"] > 0)).fillna(0).astype(int)
    if not by.empty:
        stats([
            ("Top channel", by.index[0], f"£{by['revenue'].iloc[0]:,} revenue", "#C8562E"),
            ("Channels", len(by), "lead sources", "#141B2B"),
            ("Total revenue", f"£{int(by['revenue'].sum()):,}", "all sales", "#2F7D6D"),
        ])
    a, b = st.columns([1.1, 1])
    with a:
        section("By channel")
        st.dataframe(by, width="stretch", column_config={"revenue": GBP, "revenue_per_customer": GBP})
    with b:
        section("Revenue by channel")
        st.bar_chart(by["revenue"], color="#C8562E", height=260)


def _api_key() -> str | None:
    """Anthropic key: typed on the page this session, else .streamlit/secrets.toml, else the environment."""
    if st.session_state.get("mk_key"):
        return st.session_state["mk_key"]
    try:
        return st.secrets.get("ANTHROPIC_API_KEY")
    except Exception:  # no secrets.toml
        return None


def show_campaign(meta: dict, key: str):
    folder = meta["folder"]
    video, post = folder / "ad.mp4", folder / "post.png"
    a, b = st.columns([1, 1])
    with a:
        if video.exists():
            st.video(str(video))
            st.download_button("Download video (MP4)", video.read_bytes(), file_name=f"{folder.name}.mp4",
                               key=f"{key}_v", type="primary")
    with b:
        if post.exists():
            st.image(str(post))
            st.download_button("Download post (PNG)", post.read_bytes(), file_name=f"{folder.name}.png", key=f"{key}_p")
    section("Caption")
    st.code(meta["caption"] + "\n\n" + " ".join("#" + t for t in meta["hashtags"]), language=None, wrap_lines=True)
    with st.expander("Scenes and prompt for a realistic AI video (Sora, Veo, Kling…)"):
        st.dataframe(pd.DataFrame(meta["scenes"]), hide_index=True, width="stretch")
        st.code(meta["video_prompt"], language=None, wrap_lines=True)
    st.caption(f"{meta['created']} · request: “{meta['request']}” · {meta['note']} · saved in {folder.relative_to(BASE)}")


def page_marketing(data, an):
    hero("Marketing", "AI Marketing Studio",
         "Type what you need - e.g. <b>make a car advertisement for the Togg T10X</b> - and get a ready-to-post "
         "animated video ad, a social post and the caption.", "front.jpg")
    cars = data["Cars"]
    if cars.empty:
        st.info("Add cars on the Cars page first.")
        return
    labels = [mk.car_label(r) for _, r in cars.iterrows()]
    with_photo = sum(mk.car_photo(r["brand"], r["model"]) is not None for _, r in cars.iterrows())
    campaigns = mk.list_campaigns(50)
    stats([
        ("Campaigns", len(campaigns), "created so far", "#C8562E"),
        ("Cars with real photos", f"{with_photo}/{len(cars)}", "upload below for accurate ads", "#2F5D8C"),
        ("AI copywriter", "On" if (_api_key() or os.environ.get("ANTHROPIC_API_KEY")) else "Template",
         "Claude API key set" if (_api_key() or os.environ.get("ANTHROPIC_API_KEY")) else "add a key for AI copy", "#2F7D6D"),
    ])

    with st.expander("Settings - dealer name, language, formats, API key"):
        a, b, c = st.columns(3)
        a.text_input("Dealer name (shown in the ads)", value="Car Sales CRM", key="mk_dealer")
        b.text_input("Phone on the final card", key="mk_phone")
        c.selectbox("Ad language", mk.LANGUAGES, key="mk_lang")
        a.selectbox("Video format", list(mk.VIDEO_FORMATS), key="mk_vfmt")
        b.selectbox("Post format", list(mk.POST_FORMATS), key="mk_pfmt")
        c.toggle("Music and sound effects", value=True, key="mk_music")
        st.text_input("Anthropic API key (optional - for AI-written ads)", type="password", key="mk_key",
                      help="Kept only for this browser session. You can also set ANTHROPIC_API_KEY in the environment "
                           "or in .streamlit/secrets.toml. Without a key the studio uses built-in ad templates.")
        st.caption("With a key, only your request and the car list are sent to the Claude API. "
                   "Photos and finished videos never leave this computer.")

    with st.form("mk_form"):
        request = st.text_area("What should we make?", placeholder="make a car advertisement for our new electric SUV",
                               height=90)
        x, y, z = st.columns([2, 1, 1])
        pick = x.selectbox("Featured car", ["Auto (from the request)"] + labels)
        want_video = y.checkbox("Video ad", value=True)
        want_post = z.checkbox("Social post", value=True)
        go = st.form_submit_button("Create ad", type="primary")
    st.caption("Ideas: “make a car advertisement” · “Instagram reel for the Dacia Duster, family weekend vibe” · "
               "“lüks sedan için reklam videosu hazırla” · “promote our cheapest car to students”")

    if go:
        if not (want_video or want_post):
            st.warning("Tick Video ad and/or Social post.")
        else:
            brand = mk.Brand(st.session_state.get("mk_dealer") or "Car Sales CRM", st.session_state.get("mk_phone", ""),
                             st.session_state.get("mk_lang", "English"))
            text = request.strip() or "make a car advertisement"
            with st.status("Creating your ad…", expanded=True) as status:
                st.write("Writing the script…")
                plan, car, photos, note = mk.make_plan(text, cars, brand, _api_key(),
                                                       None if pick.startswith("Auto") else pick)
                folder = mk.new_campaign_dir(plan)
                mk.save_plan(folder, plan, text, note)
                st.write(f"Featured car: **{plan.car}** · {note}")
                if want_post:
                    st.write("Designing the social post…")
                    mk.render_post(plan, car, brand, mk.POST_FORMATS[st.session_state.get("mk_pfmt", "Instagram portrait (4:5)")]).save(folder / "post.png")
                if want_video:
                    st.write("Rendering the video…")
                    bar = st.progress(0.0)
                    mk.render_video(plan, car, brand, folder / "ad.mp4",
                                    mk.VIDEO_FORMATS[st.session_state.get("mk_vfmt", "Reels / TikTok (9:16)")],
                                    music=st.session_state.get("mk_music", True), progress=bar.progress)
                status.update(label=f"Ad ready: {plan.title}", state="complete", expanded=False)
            st.session_state["mk_last"] = str(folder)
            st.session_state["mk_demo"] = mk.car_photo(car["brand"], car["model"]) is None
            st.rerun()  # refresh the counters and show the result below

    last = next((c for c in campaigns if str(c["folder"]) == st.session_state.get("mk_last")), None)
    if last:
        section(f"Your ad - {last['title']}")
        if st.session_state.get("mk_demo"):
            st.info(f"This ad uses demo photos. Upload a real photo of the {last['car']} under "
                    "“Real car photos” so the ad shows the actual car.")
        sold = an[an["status"].isin(["CALL NOW", "Soon"]) & an["recommended_car"].str.startswith(last["car"])] if not an.empty else an
        if len(sold):
            st.success(f"{len(sold)} customers who are due to change their car are recommended the {last['car']}: "
                       + ", ".join(sold["name"].head(6)) + ("…" if len(sold) > 6 else "") + ". Send them this ad.")
        show_campaign(last, "last")

    with st.expander("Real car photos - upload one per model"):
        a, b = st.columns([1, 2])
        car_pick = a.selectbox("Car", labels, key="mk_photo_car")
        row = cars.iloc[labels.index(car_pick)]
        current = mk.car_photo(row["brand"], row["model"])
        if current:
            a.image(str(current), caption="Current photo")
        up = b.file_uploader("Photo (JPG or PNG, landscape works best)", type=["jpg", "jpeg", "png"], key=f"mk_up_{car_pick}")
        if up is not None and b.button("Save photo", type="primary"):
            try:
                mk.save_car_photo(row["brand"], row["model"], up)
            except Exception as e:  # not an image, corrupt, or too large
                st.error(f"Could not use this file as a photo: {e}")
                return
            st.success(f"Saved. New ads for the {car_pick} will use this photo.")
            st.rerun()

    older = [c for c in campaigns if c is not last]
    if older:
        section("Earlier campaigns")
        for i, meta in enumerate(older[:10]):
            with st.expander(f"{meta['created']} · {meta['title']}"):
                show_campaign(meta, f"old{i}")


# Column names the company's Excel may use -> our names
ALIASES = {
    "name": ["name", "customer", "customer name", "full name", "ad", "ad soyad", "isim", "müşteri", "musteri"],
    "phone": ["phone", "telephone", "tel", "telefon"],
    "address": ["address", "adres"],
    "lead_source": ["lead_source", "lead source", "source", "lead", "kaynak"],
    "date": ["date", "purchase date", "sale date", "tarih", "alış tarihi"],
    "car": ["car", "vehicle", "model", "araç", "arac"],
    "segment": ["segment", "class"],
    "price": ["price", "amount", "fiyat", "tutar"],
}


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    lookup = {alias: key for key, aliases in ALIASES.items() for alias in aliases}
    return df.rename(columns=lambda col: lookup.get(str(col).strip().lower(), str(col).strip().lower()))


def import_workbook(file, current) -> tuple[dict, str]:
    raw = pd.read_excel(file, sheet_name=None)
    if {"Customers", "Sales"} <= raw.keys():
        data = {k: raw.get(k, current[k]) for k in SHEETS}
        return clean(data), f"Imported {len(raw['Customers'])} customers and {len(raw['Sales'])} sales."
    # Flat list: one row per purchase. Same name + phone = same customer.
    first = next(iter(raw.values()))
    flat = normalize_columns(first)
    if "name" not in flat or "date" not in flat:
        raise ValueError("The first sheet needs at least a 'name' and a 'date' column.")
    for col in ("phone", "address", "lead_source", "car", "segment", "price"):
        if col not in flat:
            flat[col] = None
    flat["phone"] = flat["phone"].fillna("").astype(str)
    flat = flat.dropna(subset=["name", "date"])
    keys = flat[["name", "phone"]].drop_duplicates().reset_index(drop=True)
    keys["customer_id"] = keys.index + 1
    flat = flat.merge(keys, on=["name", "phone"])
    customers = flat.drop_duplicates(["customer_id"])[SHEETS["Customers"]].copy()
    customers["lead_source"] = customers["lead_source"].fillna("Unknown")
    sales = flat.assign(sale_id=range(1, len(flat) + 1))[SHEETS["Sales"]].copy()
    sales["segment"] = sales["segment"].fillna("Mid-size")
    sales["car"] = sales["car"].fillna("Unknown car")
    cars_sheet = next((v for k, v in raw.items() if k.strip().lower() in ("cars", "stock", "inventory")), None)
    data = {"Customers": customers, "Sales": sales,
            "Cars": cars_sheet if cars_sheet is not None else current["Cars"],
            "Contacts": pd.DataFrame(columns=SHEETS["Contacts"])}
    return clean(data), f"Imported {len(customers)} customers and {len(sales)} sales from a flat purchase list."


def page_data(data, an):
    hero("Data", "Import and export",
         f"All data is stored only on this computer, in <b>{DATA_FILE.name}</b>. You can also edit it in Excel - "
         "close it there before saving from the app.", "front.jpg")
    section("Import the company's Excel file")
    st.markdown("""Two formats are accepted:
1. **Same format as this app** - sheets `Customers`, `Sales`, `Cars`, `Contacts`.
2. **A simple purchase list** - one row per purchase on the first sheet with columns
   `name, phone, address, lead_source, date, car, segment, price` (Turkish names like *ad, telefon, tarih, fiyat* also work).
   An optional `Cars` sheet replaces the car stock.""")
    template = to_excel_bytes({
        "Purchases": pd.DataFrame([
            {"name": "Ali Veli", "phone": "0533 000 00 00", "address": "Gönyeli, Lefkoşa", "lead_source": "Referral",
             "date": "15.06.2020", "car": "Toyota Corolla", "segment": "Mid-size", "price": 21500},
            {"name": "Ali Veli", "phone": "0533 000 00 00", "address": "Gönyeli, Lefkoşa", "lead_source": "Referral",
             "date": "20.05.2023", "car": "Hyundai Tucson", "segment": "SUV", "price": 27800}]),
        "Cars": data["Cars"].head(3),
    })
    st.download_button("Download import template", template, file_name="import_template.xlsx")
    up = st.file_uploader("Company Excel file", type=["xlsx"])
    if up is not None:
        try:
            new, msg = import_workbook(up, data)
        except Exception as e:  # show any problem with the file to the user
            st.error(f"Could not read the file: {e}")
            return
        st.write(msg)
        if st.button("Replace current data with this file", type="primary"):
            backup = BASE / f"car_sales_data_backup_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
            shutil.copy(DATA_FILE, backup)
            if save_data(new):
                st.success(f"Imported. Old data backed up to {backup.name}.")
                st.rerun()
    section("Export")
    st.download_button("Download all data (Excel)", DATA_FILE.read_bytes(), file_name=DATA_FILE.name)


PAGES = {
    "Call List": page_call_list,
    "Analysis": page_analysis,
    "Customers": page_customers,
    "Cars (Content)": page_cars,
    "Communication": page_communication,
    "Lead / Media": page_media,
    "Marketing (AI)": page_marketing,
    "Data": page_data,
}


def main():
    st.html(CSS)
    st.sidebar.html('<div class="brand"><div class="mark">CS</div><div><b>Car Sales CRM</b>'
                    '<span>Customer intelligence</span></div></div><div class="navlabel">Modules</div>')
    if not DATA_FILE.exists():  # first start: create the demo data (the real data file is never committed)
        import runpy
        runpy.run_path(str(BASE / "make_sample_data.py"))
    page = st.sidebar.radio("Module", list(PAGES), label_visibility="collapsed")
    st.sidebar.divider()
    st.sidebar.html('<div class="navlabel">Analysis settings</div>')
    default_cycle = st.sidebar.slider("Default cycle for single-purchase customers (years)", 1, 10, 5)
    vip_count = st.sidebar.number_input("VIP: minimum purchases", 1, 20, 3)
    vip_spend = st.sidebar.number_input("VIP: minimum total spend (£)", 0, 2_000_000, 80_000, step=5_000)
    data = load_data(DATA_FILE.stat().st_mtime)
    data = {k: v.copy() for k, v in data.items()}
    an = analyze(data, default_cycle, vip_count, vip_spend)
    PAGES[page](data, an)


main()
