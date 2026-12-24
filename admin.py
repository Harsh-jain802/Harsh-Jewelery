import streamlit as st
import pandas as pd
import json
import base64
import hmac
from sqlalchemy import create_engine, text

st.set_page_config(page_title='Harsh Jewellers Admin', page_icon='💎', layout='wide')

@st.cache_resource
def get_engine():
    url = st.secrets.get('DB_URL', '')
    if not url:
        st.error('DB_URL is missing from Streamlit Secrets.')
        st.stop()
    engine = create_engine(url, pool_pre_ping=True)
    with engine.begin() as conn:
        conn.execute(text('CREATE TABLE IF NOT EXISTS shop (id INTEGER PRIMARY KEY, data TEXT)'))
        conn.execute(text('CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, data TEXT)'))
    return engine

db = get_engine()

def load_shop():
    with db.connect() as conn:
        row = conn.execute(text('SELECT data FROM shop WHERE id = 1')).fetchone()
    return json.loads(row[0]) if row and row[0] else {'rate': 350.0, 'items': []}

def save_shop(shop):
    with db.begin() as conn:
        conn.execute(text('INSERT INTO shop (id, data) VALUES (1, :data) ON CONFLICT (id) DO UPDATE SET data = EXCLUDED.data'), {'data': json.dumps(shop, allow_nan=False)})

def refresh(message):
    st.session_state['notice'] = message
    st.session_state['editor_version'] = st.session_state.get('editor_version', 0) + 1
    st.rerun()

def label(i):
    item = shop['items'][i]
    return f"{i+1}. {item.get('category') or 'Uncategorized'} | {item.get('group') or 'General'} | {item.get('name') or 'Unnamed Product'}"

if not st.session_state.get('admin_logged_in', False):
    st.title('💎 Harsh Jewellers')
    st.subheader('Admin Login')
    with st.form('admin_login'):
        username = st.text_input('Username')
        password = st.text_input('Password', type='password')
        submitted = st.form_submit_button('Login')
    if submitted:
        expected_user = str(st.secrets.get('ADMIN_USER', ''))
        expected_password = str(st.secrets.get('ADMIN_PASSWORD', ''))
        if expected_user and expected_password and hmac.compare_digest(username.encode(), expected_user.encode()) and hmac.compare_digest(password.encode(), expected_password.encode()):
            st.session_state['admin_logged_in'] = True
            st.rerun()
        else:
            st.error('Incorrect username or password, or missing login configuration.')
    st.stop()

st.title('💎 Harsh Jewellers — Admin Dashboard')
st.caption('Manage your jewellery catalogue, silver rate and customer orders.')
if st.button('Logout'):
    st.session_state.clear()
    st.rerun()
if 'notice' in st.session_state:
    st.success(st.session_state.pop('notice'))
shop = load_shop()
shop.setdefault('rate', 350.0)
shop.setdefault('items', [])
version = st.session_state.get('editor_version', 0)
rate_tab, products_tab, photos_tab, orders_tab = st.tabs(['Silver Rate', 'Products', 'Product Photos', 'Orders'])

with rate_tab:
    st.subheader('Update Silver Rate')
    rate = st.number_input('Silver rate (₹ per gram)', min_value=0.0, value=float(shop['rate']), step=1.0)
    if st.button('Save Silver Rate'):
        shop['rate'] = rate
        save_shop(shop)
        st.success('Silver rate updated successfully!')

with products_tab:
    st.subheader('Manage Products')
    defaults = {'category': '', 'group': '', 'name': '', 'weights': '', 'making': 100.0, 'hallmarked': False, 'photo': ''}
    df = pd.DataFrame([{**defaults, **item} for item in shop['items']], columns=list(dict.fromkeys(list(defaults) + [k for item in shop['items'] for k in item])))
    for col in ['category', 'group', 'name', 'weights', 'photo']:
        df[col] = df[col].fillna('').astype(str)
    df['making'] = pd.to_numeric(df['making'], errors='coerce').fillna(100.0)
    df['hallmarked'] = df['hallmarked'].map(lambda v: str(v).lower() in ('true', '1', 'yes')).astype(bool)
    st.info('Edit products here, then click Save Product Changes. Enter weights as numbers separated by commas, e.g. 2,5,10. Upload photos in the Product Photos tab.')
    edited = st.data_editor(df, num_rows='dynamic', hide_index=True, use_container_width=True, key=f'products_editor_{version}', disabled=['photo'], column_config={'photo': None, 'making': st.column_config.NumberColumn('making', min_value=0.0), 'hallmarked': st.column_config.CheckboxColumn('hallmarked')})
    if st.button('Save Product Changes'):
        rows = edited.astype(object).where(pd.notna(edited), None).to_dict(orient='records')
        cleaned = []
        for item in rows:
            for col in ['category', 'group', 'name', 'weights', 'photo']:
                item[col] = str(item.get(col) or '').strip()
            if not any(item[col] for col in ['category', 'group', 'name', 'weights', 'photo']):
                continue
            item['making'] = float(item['making']) if item.get('making') is not None else 100.0
            item['hallmarked'] = bool(item.get('hallmarked'))
            cleaned.append(item)
        shop['items'] = cleaned
        save_shop(shop)
        refresh('Product changes saved!')
    st.divider()
    st.subheader('Delete a Product')
    if shop['items']:
        selected = st.selectbox('Select product to delete', range(len(shop['items'])), format_func=label, key=f'delete_{version}')
        if st.button('Delete Selected Product'):
            shop['items'].pop(selected)
            save_shop(shop)
            refresh('Product deleted.')
    else:
        st.caption('No products are currently available.')
    if st.button('Add New Product'):
        shop['items'].append({**defaults, 'category': 'Bracelets', 'name': 'New Product', 'weights': '5,10,15'})
        save_shop(shop)
        refresh('New product added. Edit its details in the table.')

with photos_tab:
    st.subheader('Upload Product Photos')
    if shop['items']:
        index = st.selectbox('Choose a product', range(len(shop['items'])), format_func=label, key=f'photo_select_{version}')
        item = shop['items'][index]
        st.write('Selected product:', label(index))
        if item.get('photo'):
            st.caption('A photo is already saved for this product.')
        uploaded = st.file_uploader('Choose a product image', type=['png', 'jpg', 'jpeg'], help='Upload an image smaller than 1 MB.', key=f'upload_{version}_{index}')
        if uploaded is not None:
            data = uploaded.getvalue()
            if len(data) > 1_000_000:
                st.error('Please upload an image smaller than 1 MB.')
            else:
                st.image(data, caption='Photo preview', width=250)
                if st.button('Save Product Photo'):
                    item['photo'] = base64.b64encode(data).decode('utf-8')
                    save_shop(shop)
                    refresh('Product photo saved!')
    else:
        st.info('Add a product first, then upload its photo.')

with orders_tab:
    st.subheader('Customer Orders')
    with db.connect() as conn:
        rows = conn.execute(text('SELECT data FROM orders ORDER BY id DESC')).fetchall()
    orders = []
    for row in rows:
        try:
            orders.append(json.loads(row[0]))
        except (TypeError, json.JSONDecodeError):
            continue
    if orders:
        st.success(f'Total orders: {len(orders)}')
        st.dataframe(pd.DataFrame(orders), use_container_width=True, hide_index=True)
        st.download_button('Download Orders Backup', data=json.dumps(orders, indent=2, ensure_ascii=False), file_name='orders.json', mime='application/json')
    else:
        st.info('No customer orders found yet.')
st.divider()
st.caption('Harsh Jewellers | Admin Panel')
