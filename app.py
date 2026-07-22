import sqlite3
from datetime import datetime, timedelta
import pandas as pd
import streamlit as st

# ==========================================
# 1. DATABASE SETUP & FUNCTIONS
# ==========================================

def get_db_connection():
    """
    Connects to PostgreSQL in the cloud if deployed, 
    otherwise falls back to local SQLite for your VS Code environment.
    """
    # Check if we are running in Streamlit Cloud Secrets environment
    if "DATABASE_URL" in st.secrets:
        import psycopg2
        from psycopg2.extras import RealDictCursor
        
        # Connects directly to Neon/Supabase safely using secure secrets
        conn = psycopg2.connect(st.secrets["DATABASE_URL"])
        
        # This acts like row_factory = sqlite3.Row so your tables display exactly the same
        conn.cursor_factory = RealDictCursor
        return conn
    else:
        # Fall back to your local VS Code environment setup
        conn = sqlite3.connect("salon.db", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

def init_db():
    """Creates tables using PostgreSQL native syntax."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Appointments Table (Changed AUTOINCREMENT to SERIAL)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id SERIAL PRIMARY KEY,
            client_name TEXT NOT NULL,
            date TEXT NOT NULL,
            time TEXT NOT NULL,
            service TEXT NOT NULL,
            price REAL NOT NULL,
            duration INTEGER DEFAULT 30,
            status TEXT DEFAULT 'Scheduled'
        )
    """)

    # 2. Inventory Table (Changed AUTOINCREMENT to SERIAL)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS inventory (
            id SERIAL PRIMARY KEY,
            product_name TEXT UNIQUE NOT NULL,
            vendor_name TEXT,
            stock_level INTEGER NOT NULL,
            wholesale_cost REAL NOT NULL DEFAULT 0.0,
            retail_price REAL NOT NULL
        )
    """)

    # 3. Expenses Table (Changed AUTOINCREMENT to SERIAL)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id SERIAL PRIMARY KEY,
            date TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT,
            amount REAL NOT NULL
        )
    """)

    # 4. Sales Ledger Table (Changed AUTOINCREMENT to SERIAL)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS product_sales (
            id SERIAL PRIMARY KEY,
            date TEXT NOT NULL,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            total_revenue REAL NOT NULL,
            net_profit REAL NOT NULL DEFAULT 0.0
        )
    """)

    # --- HANDLING DUMMY DATA FOR CLOUD ---
    # We must explicitly check if the inventory has items using PostgreSQL styles
    cursor.execute("SELECT COUNT(*) FROM inventory;")
    count_row = cursor.fetchone()
    
    # In psycopg2, fetching from RealDictCursor returns a dictionary
    # or a tuple depending on configurations. We safeguard it here:
    count = count_row['count'] if isinstance(count_row, dict) else count_row[0]

    if count == 0:
        dummy_products = [
            ("Shampoo Pro 1L", "Supplier A", 10, 10.00, 25.00),
            ("Argan Hair Oil", "Supplier B", 5, 8.50, 18.50),
            ("Hydrating Conditioner", "Supplier A", 8, 9.00, 22.00)
        ]
        # Added columns vendor_name and wholesale_cost to match your updated schema
        cursor.executemany(
            """INSERT INTO inventory (product_name, vendor_name, stock_level, wholesale_cost, retail_price) 
               VALUES (%s, %s, %s, %s, %s)""",
            dummy_products
        )

    conn.commit()
    conn.close()

# Initialize database tables on startup
init_db()

# ==========================================
# 2. APP NAVIGATION & UI CONFIG
# ==========================================
st.set_page_config(
    page_title="Salon Manager Pro", page_icon="✂️", layout="centered"
)

st.title("✂️ Salon Management Dashboard")
st.write("---")

# Navigation Sidebar
menu = ["📅 Calendar & Booking", "🛍️ Product Inventory", "💰 Earnings & Expenses"]
choice = st.sidebar.selectbox("Navigate Modules", menu)

# ==========================================
# MODULE 1: CALENDAR & BOOKING
# ==========================================
if choice == "📅 Calendar & Booking":
    st.header("Appointment Diary")

    # Form to add a new appointment
    with st.form("appointment_form", clear_on_submit=True):
        st.subheader("Book New Appointment")
        client_name = st.text_input("Client Name")
        app_date = st.date_input("Date", min_value=datetime.today())
        app_time = st.time_input("Time")
        
        service = st.selectbox(
            "Service Provided",
            [
                "Haircut & Style",
                "Full Coloring",
                "Highlights",
                "Blow Dry",
                "Deep Conditioning",
            ],
        )
        
        # New Duration field: Optimized for mobile step inputs
        duration = st.number_input("Duration (Minutes)", min_value=15, max_value=240, value=60, step=15)
        price = st.number_input("Service Cost ($)", min_value=0.0, step=5.0)

        submit_btn = st.form_submit_button("Book Appointment")

        if submit_btn:
            if client_name.strip() == "":
                st.error("Please enter a client name.")
            else:
                conn = get_db_connection()
                cursor = conn.cursor()
                
                # CHANGED: Replaced all '?' placeholders with '%s' for PostgreSQL compatibility
                cursor.execute(
                    """
                    INSERT INTO appointments (client_name, date, time, service, price, duration)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        client_name,
                        str(app_date),
                        str(app_time)[:5],
                        service,
                        float(price),
                        int(duration)
                    ),
                )
                conn.commit()
                conn.close()
                st.success(f"Appointment booked for {client_name}!")
                st.rerun()


    # View Today's & Upcoming Schedule
    st.write("---")
    st.subheader("Upcoming Appointments")
    view_date = st.date_input("Filter schedule by date", datetime.today())

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        f"SELECT id, time, client_name, service, price, duration FROM appointments WHERE date = {current_placeholder} ORDER BY time ASC",
        (str(view_date),),
    )
    appointments_list = cursor.fetchall()
    conn.close()

    if not appointments_list:
        st.info("No appointments scheduled for this day.")
    else:
        # Dynamically calculate Stop Time for the display grid
        processed_appointments = []
        for app in appointments_list:
            start_str = app["time"]  # Format: "HH:MM"
            duration_mins = app["duration"]
            
            try:
                # Convert string to a datetime object to do math
                start_dt = datetime.strptime(start_str, "%H:%M")
                # Add the duration minutes to get the end datetime
                end_dt = start_dt + timedelta(minutes=duration_mins)
                # Format back to a clean string "HH:MM"
                end_str = end_dt.strftime("%H:%M")
                time_window = f"{start_str} - {end_str}"
            except Exception:
                # Fallback if time formatting has an unexpected layout
                time_window = start_str

            processed_appointments.append({
                "Time Window": time_window,
                "Client": app["client_name"],
                "Service": app["service"],
                "Duration": f"{duration_mins} mins",
                "Price ($)": app["price"],
            })

        # Convert our calculated list into a clean display table
        df_app = pd.DataFrame(processed_appointments)
        st.dataframe(df_app, use_container_width=True, hide_index=True)

        # Cancel / Delete Appointment Section
        with st.expander("❌ Cancel or Remove an Appointment"):
            appt_options = {
                f"{app['time']} ({app['duration']}m) - {app['client_name']}": app["id"]
                for app in appointments_list
            }

            selected_appt_label = st.selectbox(
                "Select appointment to remove:", list(appt_options.keys())
            )
            delete_id = appt_options[selected_appt_label]

            if st.button("Confirm Cancellation", type="primary"):
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("DELETE FROM appointments WHERE id = ?", (delete_id,))
                conn.commit()
                conn.close()
                st.success("Appointment successfully removed!")
                st.rerun()

# ==========================================
# MODULE 2: PRODUCT INVENTORY
# ==========================================
elif choice == "🛍️ Product Inventory":
    st.header("Inventory & Product Sales")

    # Section A: Log a Product Sale
    st.subheader("🛒 Log Retail Product Sale")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT product_name, stock_level, wholesale_cost, retail_price FROM inventory")
    products = cursor.fetchall()
    conn.close()

    if products:
        prod_options = {
            p["product_name"]: {
                "stock": p["stock_level"],
                "wholesale": p["wholesale_cost"],
                "retail": p["retail_price"],
            }
            for p in products
        }

        with st.form("sale_form", clear_on_submit=True):
            selected_prod = st.selectbox("Select Product", list(prod_options.keys()))
            qty_sold = st.number_input("Quantity Sold", min_value=1, step=1)
            sale_date = st.date_input("Sale Date", datetime.today())

            submit_sale = st.form_submit_button("Complete Sale")

            if submit_sale:
                current_stock = prod_options[selected_prod]["stock"]
                w_cost = prod_options[selected_prod]["wholesale"]
                r_price = prod_options[selected_prod]["retail"]
                
                total_earned = r_price * qty_sold
                # Calculate actual profit: (Retail - Wholesale) * Quantity
                actual_profit = (r_price - w_cost) * qty_sold

                if qty_sold > current_stock:
                    st.error(f"Not enough stock! Only {current_stock} remaining.")
                else:
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    # 1. Deduct stock
                    cursor.execute(
                        "UPDATE inventory SET stock_level = stock_level - ? WHERE product_name = ?",
                        (qty_sold, selected_prod),
                    )
                    # 2. Log sale transaction with actual profit included
                    cursor.execute(
                        """INSERT INTO product_sales (date, product_name, quantity, total_revenue, net_profit) 
                           VALUES (?, ?, ?, ?, ?)""",
                        (str(sale_date), selected_prod, qty_sold, total_earned, actual_profit),
                    )
                    conn.commit()
                    conn.close()
                    st.success(f"Sold {qty_sold}x {selected_prod}. Stock updated!")
                    st.rerun()
    else:
        st.warning("No products available in inventory.")

    # Section B: Current Stock Status
    st.subheader("📦 Current Stock Levels")
    conn = get_db_connection()
    df_inv = pd.read_sql_query(
        """SELECT product_name AS Product, vendor_name AS Vendor, stock_level AS [In Stock], 
                  wholesale_cost AS [Cost ($)], retail_price AS [Price ($)] FROM inventory""",
        conn,
    )
    conn.close()
    st.dataframe(df_inv, use_container_width=True, hide_index=True)

    # Section C: Restock / Add New Product
    with st.expander("➕ Add New Product / Restock Existing Item"):
        with st.form("add_product_form", clear_on_submit=True):
            new_name = st.text_input("Product Name")
            new_vendor = st.text_input("Vendor / Supplier Name")
            new_stock = st.number_input("Initial Stock / Units Added", min_value=1, step=1)
            new_cost = st.number_input("Wholesale Cost ($)", min_value=0.0, step=1.0)
            new_price = st.number_input("Retail Price ($)", min_value=0.0, step=1.0)
            submit_prod = st.form_submit_button("Save Product")

            if submit_prod and new_name.strip() != "":
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO inventory (product_name, vendor_name, stock_level, wholesale_cost, retail_price)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(product_name) DO UPDATE SET
                    vendor_name = excluded.vendor_name,
                    stock_level = stock_level + excluded.stock_level,
                    wholesale_cost = excluded.wholesale_cost,
                    retail_price = excluded.retail_price
                """,
                    (new_name.strip(), new_vendor.strip(), new_stock, new_cost, new_price),
                )
                conn.commit()
                conn.close()
                st.success(f"Inventory database updated for '{new_name}'!")
                st.rerun()

# ==========================================
# MODULE 3: EARNINGS & EXPENSES
# ==========================================
elif choice == "💰 Earnings & Expenses":
    st.header("Financial Ledger")

    # Section A: Log Business Expenses
    with st.form("expense_form", clear_on_submit=True):
        st.subheader("💸 Log Salon Expense")
        exp_date = st.date_input("Expense Date", datetime.today())
        exp_cat = st.selectbox(
            "Category", ["Rent/Space", "Product Restock", "Utilities", "Marketing", "Other"]
        )
        exp_desc = st.text_input("Description (optional)")
        exp_amt = st.number_input("Amount Paid ($)", min_value=0.0, step=5.0)

        submit_exp = st.form_submit_button("Record Expense")

        if submit_exp and exp_amt > 0:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO expenses (date, category, description, amount) VALUES (?, ?, ?, ?)",
                (str(exp_date), exp_cat, exp_desc, exp_amt),
            )
            conn.commit()
            conn.close()
            st.success("Expense logged safely!")
            st.rerun()

    # Section B: Financial Summary View
    st.subheader("📈 Financial Performance Summary")
    summary_date = st.date_input("Select Date for Summary View", datetime.today())

    conn = get_db_connection()

    # 1. Total Appointments Earnings for Day
    cur = conn.cursor()
    cur.execute("SELECT SUM(price) FROM appointments WHERE date = ?", (str(summary_date),))
    row_service = cur.fetchone()
    service_rev = row_service[0] if row_service and row_service[0] is not None else 0.0

    # 2. Total Retail Product NET PROFIT for Day (Pulling from our new net_profit column!)
    cur.execute("SELECT SUM(net_profit) FROM product_sales WHERE date = ?", (str(summary_date),))
    row_product = cur.fetchone()
    product_prof = row_product[0] if row_product and row_product[0] is not None else 0.0

    # 3. Total Expenses for Day
    cur.execute("SELECT SUM(amount) FROM expenses WHERE date = ?", (str(summary_date),))
    row_expense = cur.fetchone()
    day_expenses = row_expense[0] if row_expense and row_expense[0] is not None else 0.0

    conn.close()

    # Combined actual clear: Service total revenue + Retail actual profit - outgoings
    net_profit = (service_rev + product_prof) - day_expenses

    # Display clean financial scorecards
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Service Rev", f"${service_rev:,.2f}")
    col2.metric("Product Profit", f"${product_prof:,.2f}", help="Retail sales minus wholesale cost")
    col3.metric("Expenses", f"${day_expenses:,.2f}")
    col4.metric(
        "Net Profit",
        f"${net_profit:,.2f}",
        delta=f"${net_profit:,.2f}",
        help="Service Revenue + Product Profit minus Day Expenses",
    )

    # Section C: Historical Records Log
    st.write("---")
    st.subheader("📜 Historical Transaction Logs")
    
    log_type = st.selectbox("View Log For", ["Appointments", "Product Sales List", "Expenses List"])
    
    conn = get_db_connection()
    
    if log_type == "Appointments":
        df_hist = pd.read_sql_query(
            "SELECT date AS Date, time AS Time, client_name AS Client, service AS Service, duration AS [Duration (Mins)], price AS [Price ($)] FROM appointments ORDER BY date DESC, time DESC", 
            conn
        )
        if df_hist.empty:
            st.info("No appointments found in the historical record.")
        else:
            st.dataframe(df_hist, use_container_width=True, hide_index=True)
            
    elif log_type == "Product Sales List":
        # Pulling both total revenue and our actual recorded net profit to show historical details cleanly
        df_hist = pd.read_sql_query(
            """SELECT date AS Date, product_name AS Product, quantity AS Quantity, 
                      total_revenue AS [Gross Revenue ($)], net_profit AS [Net Profit ($)] 
               FROM product_sales ORDER BY date DESC""", 
            conn
        )
        if df_hist.empty:
            st.info("No retail product sales found in the historical record.")
        else:
            st.dataframe(df_hist, use_container_width=True, hide_index=True)
            
    elif log_type == "Expenses List":
        df_hist = pd.read_sql_query(
            "SELECT date AS Date, category AS Category, description AS Description, amount AS [Amount ($)] FROM expenses ORDER BY date DESC", 
            conn
        )
        if df_hist.empty:
            st.info("No business expenses found in the historical record.")
        else:
            st.dataframe(df_hist, use_container_width=True, hide_index=True)
            
    conn.close()
