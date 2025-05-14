from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import json

app = Flask(__name__)
app.secret_key = 'your_secret_key'  # Change this in production

# Configure Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Database helper functions
def get_db_connection():
    conn = sqlite3.connect('InventoryDB.db')
    conn.row_factory = sqlite3.Row
    return conn

# Admin User model for Flask-Login
class User(UserMixin):
    def __init__(self, id, username, password_hash):
        self.id = id
        self.username = username
        self.password_hash = password_hash

# Initialize the database with an admin user if it doesn't exist
def init_admin():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if admin table exists, if not create it
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS admin_users (
        id INTEGER PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL
    )
    ''')
    
    # Check if admin user exists
    cursor.execute("SELECT COUNT(*) FROM admin_users WHERE username = 'admin'")
    if cursor.fetchone()[0] == 0:
        # Create default admin user
        cursor.execute(
            "INSERT INTO admin_users (username, password_hash) VALUES (?, ?)",
            ('admin', generate_password_hash('admin123'))
        )
    
    conn.commit()
    conn.close()

# Call init_admin on startup
init_admin()

@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM admin_users WHERE id = ?", (user_id,))
    user_data = cursor.fetchone()
    conn.close()
    
    if user_data:
        return User(user_data['id'], user_data['username'], user_data['password_hash'])
    return None

# Authentication routes
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM admin_users WHERE username = ?", (username,))
        user_data = cursor.fetchone()
        conn.close()
        
        if user_data and check_password_hash(user_data['password_hash'], password):
            user = User(user_data['id'], user_data['username'], user_data['password_hash'])
            login_user(user)
            return redirect(url_for('dashboard'))
        
        flash('Invalid username or password', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# Main routes
@app.route('/')
@login_required
def index():
    return redirect(url_for('dashboard'))

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db_connection()
    
    # Get summary data for dashboard
    cursor = conn.cursor()
    
    # Total products
    cursor.execute("SELECT COUNT(*) FROM Product")
    total_products = cursor.fetchone()[0]
    
    # Total customers
    cursor.execute("SELECT COUNT(*) FROM Customer")
    total_customers = cursor.fetchone()[0]
    
    # Total sales today
    cursor.execute("SELECT COUNT(*), SUM(Total_Amount) FROM Sale WHERE Date = DATE('now')")
    sales_data = cursor.fetchone()
    sales_today = sales_data[0] or 0
    sales_amount_today = sales_data[1] or 0
    
    # Low stock products
    cursor.execute("SELECT COUNT(*) FROM Product WHERE Stock_Quantity < 10")  # Define low stock as < 10
    low_stock = cursor.fetchone()[0]
    
    # Recent sales for display
    cursor.execute("""
        SELECT s.Sale_ID, c.Name, s.Date, s.Total_Amount, s.Amount_Paid
        FROM Sale s
        LEFT JOIN Customer c ON s.Customer_ID = c.Customer_ID
        ORDER BY s.Date DESC LIMIT 5
    """)
    recent_sales = cursor.fetchall()
    
    # Get sales data for chart (last 7 days)
    cursor.execute("""
        SELECT Date, SUM(Total_Amount) as Daily_Sales
        FROM Sale
        WHERE Date >= date('now', '-7 days')
        GROUP BY Date
        ORDER BY Date
    """)
    sales_chart_data = cursor.fetchall()
    
    # Get top selling products
    cursor.execute("""
        SELECT p.Name, SUM(sd.Quantity) as Total_Sold
        FROM Sale_Details sd
        JOIN Product p ON sd.Product_ID = p.Product_ID
        JOIN Sale s ON sd.Sale_ID = s.Sale_ID
        WHERE s.Date >= date('now', '-30 days')
        GROUP BY p.Product_ID
        ORDER BY Total_Sold DESC
        LIMIT 5
    """)
    top_products = cursor.fetchall()
    
    conn.close()
    
    return render_template('dashboard.html', 
                          total_products=total_products,
                          total_customers=total_customers,
                          sales_today=sales_today,
                          sales_amount_today=sales_amount_today,
                          low_stock=low_stock,
                          recent_sales=recent_sales,
                          sales_chart_data=json.dumps({item['Date']: item['Daily_Sales'] for item in sales_chart_data}),
                          top_products=top_products)

# Customer Routes
@app.route('/customers')
@login_required
def customers():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Customer ORDER BY Customer_ID")
    customers = cursor.fetchall()
    conn.close()
    return render_template('customers/list.html', customers=customers)

@app.route('/customers/add', methods=['GET', 'POST'])
@login_required
def add_customer():
    if request.method == 'POST':
        name = request.form['name']
        customer_type = request.form['type']
        contact_info = request.form['contact_info']
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO Customer (Name, Type, Contact_Info) VALUES (?, ?, ?)",
            (name, customer_type, contact_info)
        )
        conn.commit()
        customer_id = cursor.lastrowid
        conn.close()
        
        flash(f'Customer added successfully with ID: {customer_id}', 'success')
        return redirect(url_for('customers'))
    
    return render_template('customers/add.html')

@app.route('/customers/search', methods=['GET'])
@login_required
def search_customer():
    query = request.args.get('query', '')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM Customer WHERE Customer_ID LIKE ? OR Name LIKE ? OR Contact_Info LIKE ?",
        (f'%{query}%', f'%{query}%', f'%{query}%')
    )
    customers = cursor.fetchall()
    conn.close()
    
    return jsonify([dict(customer) for customer in customers])

@app.route('/customers/edit/<int:customer_id>', methods=['GET', 'POST'])
@login_required
def edit_customer(customer_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if request.method == 'POST':
        name = request.form['name']
        customer_type = request.form['type']
        contact_info = request.form['contact_info']
        
        cursor.execute(
            "UPDATE Customer SET Name = ?, Type = ?, Contact_Info = ? WHERE Customer_ID = ?",
            (name, customer_type, contact_info, customer_id)
        )
        conn.commit()
        flash('Customer updated successfully', 'success')
        return redirect(url_for('customers'))
    
    cursor.execute("SELECT * FROM Customer WHERE Customer_ID = ?", (customer_id,))
    customer = cursor.fetchone()
    conn.close()
    
    if customer is None:
        flash('Customer not found', 'danger')
        return redirect(url_for('customers'))
    
    return render_template('customers/edit.html', customer=customer)

# Product Routes
@app.route('/products')
@login_required
def products():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT p.*, 
               (SELECT SUM(pi.Quantity) FROM Product_Inventory pi WHERE pi.Product_ID = p.Product_ID) as Total_Inventory
        FROM Product p
        ORDER BY p.Product_ID
    """)
    products = cursor.fetchall()
    conn.close()
    return render_template('products/list.html', products=products)

@app.route('/products/add', methods=['GET', 'POST'])
@login_required
def add_product():
    if request.method == 'POST':
        name = request.form['name']
        category = request.form['category']
        retail_price = float(request.form['retail_price'])
        wholesale_price = float(request.form['wholesale_price'])
        stock_quantity = int(request.form['stock_quantity'])
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO Product (Name, Category, General_Retail_Price, General_Wholesale_Price, Stock_Quantity) VALUES (?, ?, ?, ?, ?)",
            (name, category, retail_price, wholesale_price, stock_quantity)
        )
        conn.commit()
        product_id = cursor.lastrowid
        conn.close()
        
        flash(f'Product added successfully with ID: {product_id}', 'success')
        return redirect(url_for('products'))
    
    # Get all categories for dropdown
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT Category FROM Product WHERE Category IS NOT NULL")
    categories = [row['Category'] for row in cursor.fetchall()]
    conn.close()
    
    return render_template('products/add.html', categories=categories)

@app.route('/products/edit/<int:product_id>', methods=['GET', 'POST'])
@login_required
def edit_product(product_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if request.method == 'POST':
        name = request.form['name']
        category = request.form['category']
        retail_price = float(request.form['retail_price'])
        wholesale_price = float(request.form['wholesale_price'])
        
        cursor.execute(
            "UPDATE Product SET Name = ?, Category = ?, General_Retail_Price = ?, General_Wholesale_Price = ? WHERE Product_ID = ?",
            (name, category, retail_price, wholesale_price, product_id)
        )
        conn.commit()
        flash('Product updated successfully', 'success')
        return redirect(url_for('products'))
    
    cursor.execute("SELECT * FROM Product WHERE Product_ID = ?", (product_id,))
    product = cursor.fetchone()
    
    # Get all categories for dropdown
    cursor.execute("SELECT DISTINCT Category FROM Product WHERE Category IS NOT NULL AND Category != ''")
    categories = [row['Category'] for row in cursor.fetchall()]
    
    conn.close()
    
    if product is None:
        flash('Product not found', 'danger')
        return redirect(url_for('products'))
    
    return render_template('products/edit.html', product=product, categories=categories)

@app.route('/products/search', methods=['GET'])
@login_required
def search_product():
    query = request.args.get('query', '')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT p.*, 
               (SELECT SUM(pi.Quantity) FROM Product_Inventory pi WHERE pi.Product_ID = p.Product_ID) as Total_Inventory
        FROM Product p
        WHERE p.Product_ID LIKE ? OR p.Name LIKE ? OR p.Category LIKE ?
        ORDER BY p.Product_ID
        """,
        (f'%{query}%', f'%{query}%', f'%{query}%')
    )
    products = cursor.fetchall()
    conn.close()
    
    return jsonify([dict(product) for product in products])

# Supplier Routes
@app.route('/suppliers')
@login_required
def suppliers():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Supplier ORDER BY Supplier_ID")
    suppliers = cursor.fetchall()
    conn.close()
    return render_template('suppliers/list.html', suppliers=suppliers)

@app.route('/suppliers/add', methods=['GET', 'POST'])
@login_required
def add_supplier():
    if request.method == 'POST':
        name = request.form['name']
        contact_no = request.form['contact_no']
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO Supplier (Name, Contact_No) VALUES (?, ?)",
            (name, contact_no)
        )
        conn.commit()
        supplier_id = cursor.lastrowid
        conn.close()
        
        flash(f'Supplier added successfully with ID: {supplier_id}', 'success')
        return redirect(url_for('suppliers'))
    
    return render_template('suppliers/add.html')

@app.route('/suppliers/search', methods=['GET'])
@login_required
def search_supplier():
    query = request.args.get('query', '')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM Supplier WHERE Supplier_ID LIKE ? OR Name LIKE ? OR Contact_No LIKE ?",
        (f'%{query}%', f'%{query}%', f'%{query}%')
    )
    suppliers = cursor.fetchall()
    conn.close()
    
    return jsonify([dict(supplier) for supplier in suppliers])

# Inventory Location Routes
@app.route('/locations')
@login_required
def locations():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Inventory_Location ORDER BY Location_ID")
    locations = cursor.fetchall()
    conn.close()
    return render_template('locations/list.html', locations=locations)

@app.route('/locations/add', methods=['GET', 'POST'])
@login_required
def add_location():
    if request.method == 'POST':
        name = request.form['name']
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO Inventory_Location (Location_Name) VALUES (?)",
            (name,)
        )
        conn.commit()
        location_id = cursor.lastrowid
        conn.close()
        
        flash(f'Location added successfully with ID: {location_id}', 'success')
        return redirect(url_for('locations'))
    
    return render_template('locations/add.html')

# Sale Routes
@app.route('/sales')
@login_required
def sales():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT s.*, c.Name as Customer_Name
        FROM Sale s
        LEFT JOIN Customer c ON s.Customer_ID = c.Customer_ID
        ORDER BY s.Date DESC, s.Sale_ID DESC
    """)
    sales = cursor.fetchall()
    conn.close()
    return render_template('sales/list.html', sales=sales)

@app.route('/sales/new', methods=['GET', 'POST'])
@login_required
def new_sale():
    if request.method == 'POST':
        # Process the form data to create a new sale
        customer_id = request.form.get('customer_id')
        if customer_id == 'walking':
            customer_id = 9999  # Walking customer ID
            # Check if walking customer exists, if not create it
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM Customer WHERE Customer_ID = 9999")
            if cursor.fetchone()[0] == 0:
                cursor.execute(
                    "INSERT INTO Customer (Customer_ID, Name, Type, Contact_Info) VALUES (9999, 'Walking Customer', 'Retail', 'N/A')"
                )
                conn.commit()
            conn.close()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        # Create new sale record
        cursor.execute(
            "INSERT INTO Sale (Customer_ID, Date, Total_Amount, Amount_Paid) VALUES (?, date('now'), 0, ?)",
            (customer_id, float(request.form.get('amount_paid', 0)))
        )
        sale_id = cursor.lastrowid
        
        # Process sale items (fix: support indexed keys from JS)
        product_ids = []
        quantities = []
        prices = []
        for key in request.form:
            if key.startswith('product_id['):
                product_ids.append(request.form[key])
            elif key.startswith('quantity['):
                quantities.append(request.form[key])
            elif key.startswith('price['):
                prices.append(request.form[key])
        
        for i in range(len(product_ids)):
            if product_ids[i] and quantities[i] and prices[i]:
                cursor.execute(
                    "INSERT INTO Sale_Details (Sale_ID, Product_ID, Quantity, Price) VALUES (?, ?, ?, ?)",
                    (sale_id, product_ids[i], int(quantities[i]), float(prices[i]))
                )
        
        conn.commit()
        conn.close()
        
        flash('Sale completed successfully!', 'success')
        return redirect(url_for('sales'))
    
    # Get products for the sale form
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Product WHERE Stock_Quantity > 0 ORDER BY Name")
    products = cursor.fetchall()
    conn.close()
    
    # Check if walking customer exists
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM Customer WHERE Customer_ID = 9999")
    walking_exists = cursor.fetchone()[0] > 0
    conn.close()
    
    return render_template('sales/new.html', products=products, walking_exists=walking_exists)

@app.route('/sales/details/<int:sale_id>')
@login_required
def sale_details(sale_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get sale info
    cursor.execute("""
        SELECT s.*, c.Name as Customer_Name
        FROM Sale s
        LEFT JOIN Customer c ON s.Customer_ID = c.Customer_ID
        WHERE s.Sale_ID = ?
    """, (sale_id,))
    sale = cursor.fetchone()
    
    if not sale:
        conn.close()
        flash('Sale not found', 'danger')
        return redirect(url_for('sales'))
    
    # Get sale details
    cursor.execute("""
        SELECT sd.*, p.Name as Product_Name
        FROM Sale_Details sd
        JOIN Product p ON sd.Product_ID = p.Product_ID
        WHERE sd.Sale_ID = ?
    """, (sale_id,))
    sale_details = cursor.fetchall()
    
    conn.close()
    return render_template('sales/details.html', sale=sale, sale_details=sale_details)

# Purchase Routes
@app.route('/purchases')
@login_required
def purchases():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT p.*, s.Name as Supplier_Name
        FROM Purchases p
        LEFT JOIN Supplier s ON p.Supplier_ID = s.Supplier_ID
        ORDER BY p.Date DESC, p.Purchase_ID DESC
    """)
    purchases = cursor.fetchall()
    conn.close()
    return render_template('purchases/list.html', purchases=purchases)

@app.route('/purchases/new', methods=['GET', 'POST'])
@login_required
def new_purchase():
    if request.method == 'POST':
        supplier_id = request.form['supplier_id']
        if supplier_id == 'new':
            # Create new supplier
            supplier_name = request.form['supplier_name']
            supplier_contact = request.form['supplier_contact']
            
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO Supplier (Name, Contact_No) VALUES (?, ?)",
                (supplier_name, supplier_contact)
            )
            supplier_id = cursor.lastrowid
            conn.commit()
            conn.close()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Create new purchase record
        cursor.execute(
            "INSERT INTO Purchases (Supplier_ID, Date, Total_Amount) VALUES (?, date('now'), 0)",
            (supplier_id,)
        )
        purchase_id = cursor.lastrowid
        
        # Process purchase items
        product_ids = request.form.getlist('product_id[]')
        quantities = request.form.getlist('quantity[]')
        prices = request.form.getlist('price[]')
        locations = request.form.getlist('location_id[]')
        
        for i in range(len(product_ids)):
            if product_ids[i] and quantities[i] and prices[i]:
                # Insert purchase detail
                cursor.execute(
                    "INSERT INTO Purchase_Details (Purchase_ID, Product_ID, Quantity, Price) VALUES (?, ?, ?, ?)",
                    (purchase_id, product_ids[i], int(quantities[i]), float(prices[i]))
                )
                
                # Update inventory for this location
                location_id = locations[i]
                if location_id:
                    # Check if product exists in this location
                    cursor.execute(
                        "SELECT COUNT(*) FROM Product_Inventory WHERE Product_ID = ? AND Location_ID = ?",
                        (product_ids[i], location_id)
                    )
                    if cursor.fetchone()[0] > 0:
                        cursor.execute(
                            "UPDATE Product_Inventory SET Quantity = Quantity + ? WHERE Product_ID = ? AND Location_ID = ?",
                            (int(quantities[i]), product_ids[i], location_id)
                        )
                    else:
                        cursor.execute(
                            "INSERT INTO Product_Inventory (Product_ID, Location_ID, Quantity) VALUES (?, ?, ?)",
                            (product_ids[i], location_id, int(quantities[i]))
                        )
        
        conn.commit()
        conn.close()
        
        flash('Purchase recorded successfully!', 'success')
        return redirect(url_for('purchases'))
    
    # Get products and locations for the purchase form
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Product ORDER BY Name")
    products = cursor.fetchall()
    
    cursor.execute("SELECT * FROM Supplier ORDER BY Name")
    suppliers = cursor.fetchall()
    
    cursor.execute("SELECT * FROM Inventory_Location ORDER BY Location_Name")
    locations = cursor.fetchall()
    
    conn.close()
    
    return render_template('purchases/new.html', products=products, suppliers=suppliers, locations=locations)

@app.route('/purchases/details/<int:purchase_id>')
@login_required
def purchase_details(purchase_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get purchase info
    cursor.execute("""
        SELECT p.*, s.Name as Supplier_Name
        FROM Purchases p
        LEFT JOIN Supplier s ON p.Supplier_ID = s.Supplier_ID
        WHERE p.Purchase_ID = ?
    """, (purchase_id,))
    purchase = cursor.fetchone()
    
    if not purchase:
        conn.close()
        flash('Purchase not found', 'danger')
        return redirect(url_for('purchases'))
    
    # Get purchase details
    cursor.execute("""
        SELECT pd.*, p.Name as Product_Name
        FROM Purchase_Details pd
        JOIN Product p ON pd.Product_ID = p.Product_ID
        WHERE pd.Purchase_ID = ?
    """, (purchase_id,))
    purchase_details = cursor.fetchall()
    
    conn.close()
    return render_template('purchases/details.html', purchase=purchase, purchase_details=purchase_details)

# Employee Routes
@app.route('/employees')
@login_required
def employees():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Employees ORDER BY Employee_ID")
    employees = cursor.fetchall()
    conn.close()
    return render_template('employees/list.html', employees=employees)

@app.route('/employees/add', methods=['GET', 'POST'])
@login_required
def add_employee():
    if request.method == 'POST':
        name = request.form['name']
        contact = request.form['contact']
        salary = float(request.form['salary'])
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO Employees (Name, Contact, Monthly_Salary) VALUES (?, ?, ?)",
            (name, contact, salary)
        )
        conn.commit()
        employee_id = cursor.lastrowid
        conn.close()
        
        flash(f'Employee added successfully with ID: {employee_id}', 'success')
        return redirect(url_for('employees'))
    
    return render_template('employees/add.html')

# Reports Routes
@app.route('/reports')
@login_required
def reports():
    return render_template('reports/index.html')

@app.route('/reports/sales', methods=['GET', 'POST'])
@login_required
def sales_report():
    start_date = request.form.get('start_date', datetime.now().strftime('%Y-%m-01'))
    end_date = request.form.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT s.Date, COUNT(*) as Sale_Count, SUM(s.Total_Amount) as Daily_Total
        FROM Sale s
        WHERE s.Date BETWEEN ? AND ?
        GROUP BY s.Date
        ORDER BY s.Date
    """, (start_date, end_date))
    
    daily_sales = cursor.fetchall()
    
    # Get product category sales
    cursor.execute("""
        SELECT p.Category, SUM(sd.Quantity) as Quantity_Sold, SUM(sd.Quantity * sd.Price) as Total_Sales
        FROM Sale_Details sd
        JOIN Product p ON sd.Product_ID = p.Product_ID
        JOIN Sale s ON sd.Sale_ID = s.Sale_ID
        WHERE s.Date BETWEEN ? AND ?
        GROUP BY p.Category
        ORDER BY Total_Sales DESC
    """, (start_date, end_date))
    
    category_sales = cursor.fetchall()
    
    conn.close()
    
    # Format data for Chart.js
    dates = [item['Date'] for item in daily_sales]
    sales_amounts = [item['Daily_Total'] for item in daily_sales]
    
    chart_data = {
        'labels': dates,
        'datasets': [{
            'label': 'Daily Sales',
            'data': sales_amounts,
            'backgroundColor': 'rgba(75, 192, 192, 0.2)',
            'borderColor': 'rgba(75, 192, 192, 1)',
            'borderWidth': 1
        }]
    }
    
    # Category chart data
    category_labels = [item['Category'] or 'Uncategorized' for item in category_sales]
    category_amounts = [item['Total_Sales'] for item in category_sales]
    
    category_chart_data = {
        'labels': category_labels,
        'datasets': [{
            'label': 'Sales by Category',
            'data': category_amounts,
            'backgroundColor': [
                'rgba(255, 99, 132, 0.2)',
                'rgba(54, 162, 235, 0.2)',
                'rgba(255, 206, 86, 0.2)',
                'rgba(75, 192, 192, 0.2)',
                'rgba(153, 102, 255, 0.2)',
                'rgba(255, 159, 64, 0.2)'
            ],
            'borderColor': [
                'rgba(255, 99, 132, 1)',
                'rgba(54, 162, 235, 1)',
                'rgba(255, 206, 86, 1)',
                'rgba(75, 192, 192, 1)',
                'rgba(153, 102, 255, 1)',
                'rgba(255, 159, 64, 1)'
            ],
            'borderWidth': 1
        }]
    }
    
    return render_template('reports/sales.html', 
                          start_date=start_date, 
                          end_date=end_date, 
                          daily_sales=daily_sales,
                          category_sales=category_sales,
                          chart_data=json.dumps(chart_data),
                          category_chart_data=json.dumps(category_chart_data))

@app.route('/reports/inventory')
@login_required
def inventory_report():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT p.Product_ID, p.Name, p.Category, p.Stock_Quantity,
               p.General_Retail_Price, p.General_Wholesale_Price,
               (p.Stock_Quantity * p.General_Retail_Price) as Retail_Value,
               (p.Stock_Quantity * p.General_Wholesale_Price) as Cost_Value
        FROM Product p
        ORDER BY p.Category, p.Name
    """)
    
    inventory = cursor.fetchall()
    
    # Get inventory by location
    cursor.execute("""
        SELECT l.Location_Name, SUM(pi.Quantity) as Total_Items,
               COUNT(DISTINCT pi.Product_ID) as Unique_Products
        FROM Product_Inventory pi
        JOIN Inventory_Location l ON pi.Location_ID = l.Location_ID
        GROUP BY l.Location_ID
        ORDER BY l.Location_Name
    """)
    
    location_summary = cursor.fetchall()
    
    conn.close()
    
    # Calculate totals
    total_retail_value = sum(item['Retail_Value'] for item in inventory)
    total_cost_value = sum(item['Cost_Value'] for item in inventory)
    total_items = sum(item['Stock_Quantity'] for item in inventory)
    
    # Get inventory by category
    category_data = {}
    for item in inventory:
        category = item['Category'] or 'Uncategorized'
        if category not in category_data:
            category_data[category] = {
                'count': 0,
                'value': 0
            }
        category_data[category]['count'] += item['Stock_Quantity']
        category_data[category]['value'] += item['Retail_Value']
    
    # Format data for Chart.js
    category_chart_data = {
        'labels': list(category_data.keys()),
        'datasets': [{
            'label': 'Stock Quantity',
            'data': [d['count'] for d in category_data.values()],
            'backgroundColor': 'rgba(54, 162, 235, 0.2)',
            'borderColor': 'rgba(54, 162, 235, 1)',
            'borderWidth': 1
        }]
    }
    
    location_chart_data = {
        'labels': [item['Location_Name'] for item in location_summary],
        'datasets': [{
            'label': 'Items per Location',
            'data': [item['Total_Items'] for item in location_summary],
            'backgroundColor': 'rgba(255, 159, 64, 0.2)',
            'borderColor': 'rgba(255, 159, 64, 1)',
            'borderWidth': 1
        }]
    }
    
    return render_template('reports/inventory.html',
                          inventory=inventory,
                          location_summary=location_summary,
                          total_retail_value=total_retail_value,
                          total_cost_value=total_cost_value,
                          total_items=total_items,
                          category_chart_data=json.dumps(category_chart_data),
                          location_chart_data=json.dumps(location_chart_data))

# API Routes for AJAX
@app.route('/api/product/<int:product_id>')
@login_required
def api_product(product_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Product WHERE Product_ID = ?", (product_id,))
    product = cursor.fetchone()
    conn.close()
    
    if product:
        return jsonify(dict(product))
    return jsonify({'error': 'Product not found'}), 404

@app.route('/api/customer/<int:customer_id>')
@login_required
def api_customer(customer_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Customer WHERE Customer_ID = ?", (customer_id,))
    customer = cursor.fetchone()
    conn.close()
    
    if customer:
        return jsonify(dict(customer))
    return jsonify({'error': 'Customer not found'}), 404

@app.route('/api/inventory/transfer', methods=['POST'])
@login_required
def api_inventory_transfer():
    product_id = request.form.get('product_id')
    from_location = request.form.get('from_location')
    to_location = request.form.get('to_location')
    quantity = int(request.form.get('quantity'))
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Check if we have enough stock at the source location
        cursor.execute(
            "SELECT Quantity FROM Product_Inventory WHERE Product_ID = ? AND Location_ID = ?",
            (product_id, from_location)
        )
        result = cursor.fetchone()
        
        if not result or result['Quantity'] < quantity:
            conn.close()
            return jsonify({'error': 'Not enough inventory at source location'}), 400
        
        # Begin transaction
        conn.execute("BEGIN TRANSACTION")
        
        # Reduce quantity at source
        cursor.execute(
            "UPDATE Product_Inventory SET Quantity = Quantity - ? WHERE Product_ID = ? AND Location_ID = ?",
            (quantity, product_id, from_location)
        )
        
        # Check if product exists at destination location
        cursor.execute(
            "SELECT COUNT(*) FROM Product_Inventory WHERE Product_ID = ? AND Location_ID = ?", 
            (product_id, to_location)
        )
        
        if cursor.fetchone()[0] > 0:
            # Update existing record
            cursor.execute(
                "UPDATE Product_Inventory SET Quantity = Quantity + ? WHERE Product_ID = ? AND Location_ID = ?",
                (quantity, product_id, to_location)
            )
        else:
            # Create new record
            cursor.execute(
                "INSERT INTO Product_Inventory (Product_ID, Location_ID, Quantity) VALUES (?, ?, ?)",
                (product_id, to_location, quantity)
            )
        
        # Record the transfer
        cursor.execute(
            "INSERT INTO Inventory_Transfers (Product_ID, From_Location_ID, To_Location_ID, Quantity, Date) VALUES (?, ?, ?, ?, date('now'))",
            (product_id, from_location, to_location, quantity)
        )
        
        # Commit transaction
        conn.execute("COMMIT")
        
        return jsonify({'success': True, 'message': 'Inventory transferred successfully'})
        
    except Exception as e:
        conn.execute("ROLLBACK")
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

# Inventory transfer page
@app.route('/inventory/transfer', methods=['GET', 'POST'])
@login_required
def inventory_transfer():
    if request.method == 'POST':
        product_id = request.form.get('product_id')
        from_location = request.form.get('from_location')
        to_location = request.form.get('to_location')
        quantity = int(request.form.get('quantity'))
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        try:
            # Check if we have enough stock at source location
            cursor.execute(
                "SELECT Quantity FROM Product_Inventory WHERE Product_ID = ? AND Location_ID = ?",
                (product_id, from_location)
            )
            result = cursor.fetchone()
            
            if not result or result['Quantity'] < quantity:
                flash('Not enough inventory at source location', 'danger')
                conn.close()
                return redirect(url_for('inventory_transfer'))
            
            # Begin transaction
            conn.execute("BEGIN TRANSACTION")
            
            # Reduce quantity at source
            cursor.execute(
                "UPDATE Product_Inventory SET Quantity = Quantity - ? WHERE Product_ID = ? AND Location_ID = ?",
                (quantity, product_id, from_location)
            )
            
            # Check if product exists at destination location
            cursor.execute(
                "SELECT COUNT(*) FROM Product_Inventory WHERE Product_ID = ? AND Location_ID = ?", 
                (product_id, to_location)
            )
            
            if cursor.fetchone()[0] > 0:
                # Update existing record
                cursor.execute(
                    "UPDATE Product_Inventory SET Quantity = Quantity + ? WHERE Product_ID = ? AND Location_ID = ?",
                    (quantity, product_id, to_location)
                )
            else:
                # Create new record
                cursor.execute(
                    "INSERT INTO Product_Inventory (Product_ID, Location_ID, Quantity) VALUES (?, ?, ?)",
                    (product_id, to_location, quantity)
                )
            
            # Record the transfer
            cursor.execute(
                "INSERT INTO Inventory_Transfers (Product_ID, From_Location_ID, To_Location_ID, Quantity, Date) VALUES (?, ?, ?, ?, date('now'))",
                (product_id, from_location, to_location, quantity)
            )
            
            # Commit transaction
            conn.execute("COMMIT")
            
            flash('Inventory transferred successfully', 'success')
            
        except Exception as e:
            conn.execute("ROLLBACK")
            flash(f'Error: {str(e)}', 'danger')
        finally:
            conn.close()
            
        return redirect(url_for('inventory_transfer'))
    
    # Get products and locations for the form
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM Product ORDER BY Name")
    products = cursor.fetchall()
    
    cursor.execute("SELECT * FROM Inventory_Location ORDER BY Location_Name")
    locations = cursor.fetchall()
    
    # Get inventory by location and product
    cursor.execute("""
        SELECT pi.Product_ID, pi.Location_ID, pi.Quantity, 
               p.Name as Product_Name, l.Location_Name
        FROM Product_Inventory pi
        JOIN Product p ON pi.Product_ID = p.Product_ID
        JOIN Inventory_Location l ON pi.Location_ID = l.Location_ID
        ORDER BY p.Name, l.Location_Name
    """)
    inventory = cursor.fetchall()
    
    conn.close()
    
    return render_template('inventory/transfer.html', 
                          products=products, 
                          locations=locations,
                          inventory=inventory)

# Employee Salary Payment
@app.route('/employees/salary', methods=['GET', 'POST'])
@login_required
def employee_salary():
    if request.method == 'POST':
        employee_id = request.form.get('employee_id')
        amount = float(request.form.get('amount'))
        date = request.form.get('date', datetime.now().strftime('%Y-%m-%d'))
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute(
            "INSERT INTO Employee_Salary_Payment (Employee_ID, Date, Amount_Paid) VALUES (?, ?, ?)",
            (employee_id, date, amount)
        )
        conn.commit()
        conn.close()
        
        flash('Salary payment recorded successfully', 'success')
        return redirect(url_for('employee_salary'))
    
    # Get employees and their payment history
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM Employees ORDER BY Name")
    employees = cursor.fetchall()
    
    cursor.execute("""
        SELECT esp.*, e.Name as Employee_Name
        FROM Employee_Salary_Payment esp
        JOIN Employees e ON esp.Employee_ID = e.Employee_ID
        ORDER BY esp.Date DESC
    """)
    payments = cursor.fetchall()
    
    conn.close()
    
    return render_template('employees/salary.html', employees=employees, payments=payments)

# Category Management (New feature)
@app.route('/categories')
@login_required
def categories():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT Category, COUNT(*) as Product_Count
        FROM Product
        WHERE Category IS NOT NULL AND Category != ''
        GROUP BY Category
        ORDER BY Category
    """)
    categories = cursor.fetchall()
    
    conn.close()
    
    return render_template('categories/list.html', categories=categories)

@app.route('/categories/add', methods=['GET', 'POST'])
@login_required
def add_category():
    if request.method == 'POST':
        category = request.form.get('category')
        
        if category:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Check if the category exists
            cursor.execute("SELECT COUNT(*) FROM Product WHERE Category = ?", (category,))
            if cursor.fetchone()[0] == 0:
                # Create a placeholder product with this category
                cursor.execute(
                    "INSERT INTO Product (Name, Category, General_Retail_Price, General_Wholesale_Price, Stock_Quantity) VALUES (?, ?, 0, 0, 0)",
                    (f"{category} - Category", category)
                )
                conn.commit()
                flash(f'Category "{category}" added successfully', 'success')
            else:
                flash(f'Category "{category}" already exists', 'warning')
            
            conn.close()
        
        return redirect(url_for('categories'))
    
    return render_template('categories/add.html')

# Main entry point
if __name__ == '__main__':
    app.run(debug=True)