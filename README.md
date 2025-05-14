# Inventory Management System

A web-based Inventory Management System built with Flask and SQLite. This application allows you to manage products, customers, suppliers, sales, purchases, employees, locations, and generate reports.

## Features

- User authentication (admin login)
- Dashboard with key metrics and charts
- Product management (add, edit, search, low stock alerts)
- Customer management (add, edit, search, support for walking customers)
- Supplier management
- Sales and purchase recording
- Employee management and salary payment
- Inventory tracking by location
- Category management
- Reporting (sales, inventory, category-wise)
- Responsive UI with Bootstrap 5

## Getting Started

### Prerequisites
- Python 3.8+
- pip

### Installation
1. Clone the repository or copy the project files.
2. Install dependencies:
   ```bash
   pip install flask flask-login werkzeug
   ```
3. Run the application:
   ```bash
   python app.py
   ```
4. Open your browser and go to `http://127.0.0.1:5000/`

### Default Admin Login
- **Username:** admin
- **Password:** admin123

## Project Structure

```
Inventory/
  app.py
  InventoryDB.db
  static/
    styles.css
  templates/
    base.html
    ...
```

## Database
- The app uses SQLite (`InventoryDB.db`).
- The database and tables are auto-created on first run if not present.

## Customization
- Update `app.secret_key` in `app.py` for production.
- You can extend the models and templates as needed.

## License
This project is for educational purposes.
