
import base64, hmac, json, re, time
from urllib.parse import quote
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Harsh Jewelery", page_icon="💍")

def secret(k, d=""):
    try:
        return st.secrets[k]
    except Exception:
        return d

PHONE = "918328396017"

@st.cache_resource
def engine():
    e = create_engine(secret("DB_URL", "sqlite:///shop.db"), pool_pre_ping=True)
    with e.begin() as c:
        c.execute(text("CREATE TABLE IF NOT EXISTS shop (id INTEGER PRIMARY KEY, data TEXT)"))
        c.execute(text("CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, data TEXT)"))
    return e

def item(c, g, n, w):
    return dict(category=c, group=g, name=n, weights=w, making=100.0, hallmarked=False, photo="")

DEFAULT = dict(rate=350.0, items=[
    item("Bracelets", "Boys", "Boys bracelet", "20, 25"),
    item("Bracelets", "Girls", "Girls bracelet", "10, 15"),
    item("Bracelets", "Children", "Children bracelet", "5, 8"),
    item("Kada", "", "Plain kada", "20, 30, 40"),
    item("Rings", "", "Band ring", "3, 5"),
    item("Toe rings", "", "Silver toe rings", "3, 5, 8"),
    item("Anklets", "", "Light anklets", "5, 7, 9"),
    item("Chains", "", "Rope chain", "10, 20"),
    item("Lockets", "", "Round locket", "3, 5")
] + [
    item("Antique idols", x, f"Antique {x} idol", "50, 100")
    for x in ["Ganesha", "Lakshmi", "Krishna", "Shiva", "Hanuman", "Venkateswara"]
])

def load():
    with engine().connect() as c:
        r = c.execute(text("SELECT data FROM shop WHERE id=1")).scalar()
    return json.loads(r) if r else json.loads(json.dumps(DEFAULT))

def save(d):
    with engine().begin() as c:
        c.execute(text("DELETE FROM shop WHERE id=1"))
        c.execute(text("INSERT INTO shop VALUES (1, :d)"), {"d": json.dumps(d)})

def weights(s):
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(s))]

def total(rate, g, m):
    return round((rate*g + m) * 1.03)


# WEBSITE DESIGN AND CATEGORY VISIBILITY FIX
st.markdown("""
<style>

/* Original cream background */
.stApp {
    background: #faf6ec;
    color: #16261f;
}

/* Original green and gold silver rate banner */
.hero {
    background: linear-gradient(135deg, #1f8270, #04201c);
    color: #fff;
    border: 3px solid #d8bd72;
    border-radius: 24px;
    padding: 24px;
    text-align: center;
}

.hero b {
    font-size: 2.4rem;
    display: block;
}

/* Make Category heading visible */
div[data-testid="stWidgetLabel"] p {
    color: #16261f !important;
    opacity: 1 !important;
}

/* Make all category names dark and readable */
div[data-testid="stRadio"] label {
    opacity: 1 !important;
}

div[data-testid="stRadio"] label p,
div[data-testid="stRadio"] label span,
div[data-testid="stRadio"] label div {
    color: #16261f !important;
    opacity: 1 !important;
}

/* Preserve product text visibility */
.stApp h1,
.stApp h2,
.stApp h3,
.stApp p {
    color: #16261f;
}

</style>
""", unsafe_allow_html=True)


def admin():
    st.title("Harsh Jewelery admin")

    user, pw = str(secret("ADMIN_USER")), str(secret("ADMIN_PASSWORD"))

    if not user or not pw:
        st.error("Add ADMIN_USER and ADMIN_PASSWORD in the app's Secrets.")
        return

    if not st.session_state.get("ok"):
        with st.form("login"):
            u = st.text_input("User ID")
            p = st.text_input("Password", type="password")

            if st.form_submit_button("Log in"):
                if hmac.compare_digest(u.encode(), user.encode()) & hmac.compare_digest(p.encode(), pw.encode()):
                    st.session_state.ok = True
                    st.rerun()

                time.sleep(2)
                st.error("Wrong user ID or password.")

        return

    if st.button("Log out"):
        st.session_state.ok = False
        st.rerun()

    d = load()

    t1, t2, t3 = st.tabs(["Rate and items", "Photos", "Orders"])

    with t1:
        rate = st.number_input("Today's rate (₹ per gram)", 1.0, value=float(d["rate"]))

        rows = st.data_editor(
            d["items"],
            num_rows="dynamic",
            column_order=["category", "group", "name", "weights", "making", "hallmarked"],
            column_config={
                "making": st.column_config.NumberColumn(default=100.0),
                "hallmarked": st.column_config.CheckboxColumn("BIS hallmarked", default=False)
            }
        )

        if st.button("Save changes"):
            d["rate"] = rate
            d["items"] = [
                r for r in rows
                if r.get("name") and r.get("category") and weights(r.get("weights"))
            ]
            save(d)
            st.success("Saved.")

    with t2:
        i = st.selectbox(
            "Design",
            range(len(d["items"])),
            format_func=lambda i: d["items"][i]["name"]
        )

        f = st.file_uploader("Photo (under 1 MB)", type=["jpg", "jpeg", "png"])

        if f and st.button("Save photo"):
            if f.size > 1_000_000:
                st.error("Choose a photo under 1 MB.")
            else:
                d["items"][i]["photo"] = base64.b64encode(f.getvalue()).decode()
                save(d)
                st.success("Photo saved.")

    with t3:
        with engine().connect() as c:
            orders = [
                json.loads(r[0])
                for r in c.execute(text("SELECT data FROM orders ORDER BY id DESC"))
            ]

        if orders:
            st.dataframe(orders)
            st.download_button("Download backup", json.dumps(orders, indent=1), "orders.json")
        else:
            st.info("No orders yet.")


@st.fragment(run_every="30s")
def catalogue():
    d = load()
    rate = d["rate"]

    st.markdown(
        f'<div class="hero">Today’s 92.5 silver rate<b>₹{rate:,.0f} per gram</b></div>',
        unsafe_allow_html=True
    )

    st.caption(
        "Our rate follows the market price of silver, which includes import duty. "
        "Making charge and 3% GST are shown separately."
    )

    cat = st.radio(
        "Category",
        list(dict.fromkeys(x["category"] for x in d["items"])),
        horizontal=True,
        key="cat"
    )

    cols = st.columns(2)

    for n, x in enumerate([x for x in d["items"] if x["category"] == cat]):
        with cols[n % 2].container(border=True):

            if x.get("photo"):
                st.image(base64.b64decode(x["photo"]))
            else:
                st.markdown("### 💍\nPhoto coming soon")

            st.subheader(x["name"])

            st.caption(
                "92.5 sterling silver" +
                (" · BIS hallmarked" if x.get("hallmarked") else "")
            )

            g = st.selectbox(
                "Weight (g)",
                weights(x["weights"]),
                format_func=lambda v: f"{v:g}",
                key="w" + x["name"]
            )

            m = float(x.get("making") or 0)

            st.markdown(f"**₹{total(rate, g, m):,}**")

            st.caption(f"{g:g} g × ₹{rate:g} + ₹{m:g} making + 3% GST")

            if st.button("Choose", key="b" + x["name"]):
                st.session_state.pick = (x["name"], g)
                st.rerun()


def shop():
    st.title("Harsh Jewelery")

    st.caption(
        "Deepthi Sree Nagar, Madinaguda, Hyderabad - 500050 · Hyderabad orders only"
    )

    catalogue()

    st.link_button("WhatsApp us", f"https://wa.me/{PHONE}")

    if "pick" not in st.session_state:
        return

    name, g = st.session_state.pick

    d = load()

    x = next((x for x in d["items"] if x["name"] == name), None)

    if not x:
        return

    t = total(d["rate"], g, float(x.get("making") or 0))

    st.header(f"Order: {name}, {g:g} g, ₹{t:,}")

    st.link_button(
        "Order on WhatsApp",
        f"https://wa.me/{PHONE}?text=" +
        quote(f"Hi, I want {name}, {g:g} g, price shown ₹{t}.")
    )

    with st.form("order", clear_on_submit=False):

        n = st.text_input("Name")
        p = st.text_input("Phone")
        pin = st.text_input("Hyderabad pincode")
        a = st.text_area("Address")

        if st.form_submit_button("Place order"):

            if not (
                n.strip()
                and a.strip()
                and re.fullmatch(r"\d{10}", p)
                and re.fullmatch(r"500\d{3}", pin)
            ):
                st.error(
                    "Fill in all fields: 10-digit phone and a Hyderabad pincode (500xxx)."
                )

            else:
                key = str(time.time_ns())

                order = dict(
                    time=time.strftime("%d %b %Y %H:%M UTC", time.gmtime()),
                    item=name,
                    grams=g,
                    total=t,
                    name=n,
                    phone=p,
                    pincode=pin,
                    address=a
                )

                with engine().begin() as c:
                    c.execute(
                        text("INSERT INTO orders VALUES (:i, :d)"),
                        {"i": key, "d": json.dumps(order)}
                    )

                del st.session_state.pick
                st.success("Order received. We will call you.")


admin() if "admin" in st.query_params else shop()
