
import streamlit as st
import pandas as pd
import json
import base64
from sqlalchemy import create_engine, text

st.set_page_config(
    page_title="Harsh Jewellers Admin",
    page_icon="💎",
    layout="wide"
)

# ---------- DATABASE ----------
def secret(key, default=""):
    return st.secrets.get(key, default)

@st.cache_resource
def get_engine():
    db_url = secret("DB_URL")
    if not db_url:
        st.error("DB_URL is missing from Streamlit Secrets.")
        st.stop()

    db = create_engine(db_url, pool_pre_ping=True)

    with db.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS shop (
                id INTEGER PRIMARY KEY,
                data TEXT
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                data TEXT
            )
        """))

    return db

db = get_engine()

def load_shop():
    with db.connect() as conn:
        result = conn.execute(
            text("SELECT data FROM shop WHERE id = 1")
        ).fetchone()

    if result and result[0]:
        return json.loads(result[0])

    return {"rate": 350.0, "items": []}

def save_shop(data):
    with db.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO shop (id, data)
                VALUES (1, :data)
                ON CONFLICT (id)
                DO UPDATE SET data = EXCLUDED.data
            """),
            {"data": json.dumps(data)}
        )

# ---------- LOGIN ----------
def login():
    st.title("💎 Harsh Jewellers")
    st.subheader("Admin Login")

    with st.form("admin_login"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Login")

    if submitted:
        if (
            username == secret("ADMIN_USER")
            and password == secret("ADMIN_PASSWORD")
        ):
            st.session_state["admin_logged_in"] = True
            st.rerun()
        else:
            st.error("Incorrect username or password.")

if not st.session_state.get("admin_logged_in", False):
    login()
    st.stop()

# ---------- ADMIN DASHBOARD ----------
st.title("💎 Harsh Jewellers — Admin Dashboard")
st.caption("Manage your jewellery catalogue, silver rate and customer orders.")

if st.button("Logout"):
    st.session_state["admin_logged_in"] = False
    st.rerun()

shop = load_shop()
shop.setdefault("rate", 350.0)
shop.setdefault("items", [])

tab_rate, tab_products, tab_photos, tab_orders = st.tabs(
    ["Silver Rate", "Products", "Product Photos", "Orders"]
)

# ---------- SILVER RATE ----------
with tab_rate:
    st.subheader("Update Silver Rate")

    current_rate = float(shop.get("rate", 350.0))
    new_rate = st.number_input(
        "Silver rate (₹ per gram)",
        min_value=0.0,
        value=current_rate,
        step=1.0
    )

    if st.button("Save Silver Rate"):
        shop["rate"] = new_rate
        save_shop(shop)
        st.success("Silver rate updated successfully!")

# ---------- PRODUCTS ----------
with tab_products:
    st.subheader("Manage Products")

    if shop["items"]:
        products_df = pd.DataFrame(shop["items"])
    else:
        products_df = pd.DataFrame(columns=[
            "category", "group", "name", "weights",
            "making", "hallmarked", "photo"
        ])

    # Ensure the expected columns exist
    for column, default in {
        "category": "",
        "group": "",
        "name": "",
        "weights": "",
        "making": 100.0,
        "hallmarked": False,
        "photo": ""
    }.items():
        if column not in products_df.columns:
            products_df[column] = default

    st.info("Edit product details directly in the table. Keep the photo field unchanged here; use the Product Photos tab to upload images.")

    edited_df = st.data_editor(
        products_df,
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        key="products_editor"
    )

    if st.button("Save Product Changes"):
        updated_items = edited_df.fillna("").to_dict(orient="records")
        save_shop({
            "rate": shop["rate"],
            "items": updated_items
        })
        st.success("Product changes saved!")

    st.divider()
    st.subheader("Delete a Product")

    if shop["items"]:
        product_names = [
            f"{i + 1}. {item.get('name', 'Unnamed product')}"
            for i, item in enumerate(shop["items"])
        ]
        selected_product = st.selectbox(
            "Select product to delete",
            range(len(product_names)),
            format_func=lambda i: product_names[i]
        )

        if st.button("Delete Selected Product"):
            shop["items"].pop(selected_product)
            save_shop(shop)
            st.success("Product deleted.")
            st.rerun()
    else:
        st.caption("No products are currently available.")

    if st.button("Add New Product"):
        shop["items"].append({
            "category": "Bracelets",
            "group": "",
            "name": "New Product",
            "weights": "5,10,15",
            "making": 100.0,
            "hallmarked": False,
            "photo": ""
        })
        save_shop(shop)
        st.success("New product added. Edit its details in the table.")
        st.rerun()

# ---------- PRODUCT PHOTOS ----------
with tab_photos:
    st.subheader("Upload Product Photos")

    if shop["items"]:
        product_index = st.selectbox(
            "Choose a product",
            range(len(shop["items"])),
            format_func=lambda i: shop["items"][i].get("name", f"Product {i + 1}")
        )

        selected_item = shop["items"][product_index]
        st.write("Selected product:", selected_item.get("name", ""))

        uploaded_photo = st.file_uploader(
            "Choose a product image",
            type=["png", "jpg", "jpeg"],
            help="Upload an image smaller than 1 MB."
        )

        if uploaded_photo:
            image_bytes = uploaded_photo.getvalue()

            if len(image_bytes) > 1_000_000:
                st.error("Please upload an image smaller than 1 MB.")
            else:
                st.image(image_bytes, caption="Photo preview", width=250)

                if st.button("Save Product Photo"):
                    selected_item["photo"] = base64.b64encode(
                        image_bytes
                    ).decode("utf-8")
                    save_shop(shop)
                    st.success("Product photo saved!")
                    st.rerun()

        if selected_item.get("photo"):
            st.caption("A photo is already saved for this product.")
    else:
        st.info("Add a product first, then upload its photo.")

# ---------- CUSTOMER ORDERS ----------
with tab_orders:
    st.subheader("Customer Orders")

    with db.connect() as conn:
        order_rows = conn.execute(
            text("SELECT data FROM orders ORDER BY id DESC")
        ).fetchall()

    orders = []
    for row in order_rows:
        try:
            orders.append(json.loads(row[0]))
        except (TypeError, json.JSONDecodeError):
            continue

    if orders:
        st.success(f"Total orders: {len(orders)}")
        st.dataframe(
            pd.DataFrame(orders),
            use_container_width=True,
            hide_index=True
        )

        backup = json.dumps(orders, indent=2, ensure_ascii=False)
        st.download_button(
            "Download Orders Backup",
            data=backup,
            file_name="orders.json",
            mime="application/json"
        )
    else:
        st.info("No customer orders found yet.")

st.divider()
st.caption("Harsh Jewellers | Admin Panel")
