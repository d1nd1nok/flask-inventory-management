-- Enable foreign keys (important in SQLite)
PRAGMA foreign_keys = ON;

----------------------------------------------------
-- TABLES
----------------------------------------------------

CREATE TABLE Product (
    Product_ID INTEGER PRIMARY KEY,
    Name TEXT NOT NULL,
    Category TEXT,
    General_Retail_Price REAL CHECK (General_Retail_Price >= 0),
    General_Wholesale_Price REAL CHECK (General_Wholesale_Price >= 0),
    Stock_Quantity INTEGER DEFAULT 0 CHECK (Stock_Quantity >= 0)
);

CREATE TABLE Customer (
    Customer_ID INTEGER PRIMARY KEY,
    Name TEXT NOT NULL,
    Type TEXT CHECK (Type IN ('Retail', 'Wholesale')) NOT NULL,
    Contact_Info TEXT
);

CREATE TABLE Sale (
    Sale_ID INTEGER PRIMARY KEY,
    Customer_ID INTEGER,
    Date TEXT NOT NULL DEFAULT CURRENT_DATE,
    Total_Amount REAL DEFAULT 0 CHECK (Total_Amount >= 0),
    Amount_Paid REAL DEFAULT 0 CHECK (Amount_Paid >= 0),
    FOREIGN KEY (Customer_ID) REFERENCES Customer(Customer_ID)
);

CREATE TABLE Sale_Details (
    Sale_Detail_ID INTEGER PRIMARY KEY,
    Sale_ID INTEGER,
    Product_ID INTEGER,
    Quantity INTEGER CHECK (Quantity > 0),
    Price REAL CHECK (Price >= 0),
    FOREIGN KEY (Sale_ID) REFERENCES Sale(Sale_ID),
    FOREIGN KEY (Product_ID) REFERENCES Product(Product_ID)
);

CREATE TABLE Supplier (
    Supplier_ID INTEGER PRIMARY KEY,
    Name TEXT NOT NULL,
    Contact_No TEXT
);

CREATE TABLE Purchases (
    Purchase_ID INTEGER PRIMARY KEY,
    Supplier_ID INTEGER,
    Date TEXT NOT NULL DEFAULT CURRENT_DATE,
    Total_Amount REAL DEFAULT 0 CHECK (Total_Amount >= 0),
    FOREIGN KEY (Supplier_ID) REFERENCES Supplier(Supplier_ID)
);

CREATE TABLE Purchase_Details (
    Purchase_Detail_ID INTEGER PRIMARY KEY,
    Purchase_ID INTEGER,
    Product_ID INTEGER,
    Quantity INTEGER CHECK (Quantity > 0),
    Price REAL CHECK (Price >= 0),
    FOREIGN KEY (Purchase_ID) REFERENCES Purchases(Purchase_ID),
    FOREIGN KEY (Product_ID) REFERENCES Product(Product_ID)
);

CREATE TABLE Inventory_Location (
    Location_ID INTEGER PRIMARY KEY,
    Location_Name TEXT NOT NULL
);

CREATE TABLE Product_Inventory (
    Product_ID INTEGER,
    Location_ID INTEGER,
    Quantity INTEGER DEFAULT 0 CHECK (Quantity >= 0),
    PRIMARY KEY (Product_ID, Location_ID),
    FOREIGN KEY (Product_ID) REFERENCES Product(Product_ID),
    FOREIGN KEY (Location_ID) REFERENCES Inventory_Location(Location_ID)
);

CREATE TABLE Inventory_Transfers (
    Transfer_ID INTEGER PRIMARY KEY,
    Product_ID INTEGER,
    From_Location_ID INTEGER,
    To_Location_ID INTEGER,
    Quantity INTEGER CHECK (Quantity > 0),
    Date TEXT NOT NULL DEFAULT CURRENT_DATE,
    FOREIGN KEY (Product_ID) REFERENCES Product(Product_ID),
    FOREIGN KEY (From_Location_ID) REFERENCES Inventory_Location(Location_ID),
    FOREIGN KEY (To_Location_ID) REFERENCES Inventory_Location(Location_ID)
);

CREATE TABLE Cargo_Services (
    Cargo_ID INTEGER PRIMARY KEY,
    Service_Name TEXT NOT NULL
);

CREATE TABLE Cargo_Transaction (
    Transaction_ID INTEGER PRIMARY KEY,
    Cargo_ID INTEGER,
    Supplier_ID INTEGER,
    Transport_Cost REAL CHECK (Transport_Cost >= 0),
    Date TEXT NOT NULL DEFAULT CURRENT_DATE,
    FOREIGN KEY (Cargo_ID) REFERENCES Cargo_Services(Cargo_ID),
    FOREIGN KEY (Supplier_ID) REFERENCES Supplier(Supplier_ID)
);

CREATE TABLE Employees (
    Employee_ID INTEGER PRIMARY KEY,
    Name TEXT NOT NULL,
    Contact TEXT,
    Monthly_Salary REAL CHECK (Monthly_Salary >= 0)
);

CREATE TABLE Employee_Salary_Payment (
    Employ_Payment_ID INTEGER PRIMARY KEY,
    Employee_ID INTEGER,
    Date TEXT NOT NULL DEFAULT CURRENT_DATE,
    Amount_Paid REAL CHECK (Amount_Paid >= 0),
    FOREIGN KEY (Employee_ID) REFERENCES Employees(Employee_ID)
);

----------------------------------------------------
-- TRIGGERS
----------------------------------------------------

-- Automatically reduce stock quantity when a product is sold
CREATE TRIGGER ReduceStockAfterSale
AFTER INSERT ON Sale_Details
FOR EACH ROW
BEGIN
    UPDATE Product
    SET Stock_Quantity = Stock_Quantity - NEW.Quantity
    WHERE Product_ID = NEW.Product_ID;
END;

-- Automatically increase stock quantity when a purchase is made
CREATE TRIGGER IncreaseStockAfterPurchase
AFTER INSERT ON Purchase_Details
FOR EACH ROW
BEGIN
    UPDATE Product
    SET Stock_Quantity = Stock_Quantity + NEW.Quantity
    WHERE Product_ID = NEW.Product_ID;
END;

-- Automatically update Total Amount in Sale after inserting Sale_Detail
CREATE TRIGGER UpdateSaleTotalAmount
AFTER INSERT ON Sale_Details
FOR EACH ROW
BEGIN
    UPDATE Sale
    SET Total_Amount = Total_Amount + (NEW.Quantity * NEW.Price)
    WHERE Sale_ID = NEW.Sale_ID;
END;

-- Automatically update Total Amount in Purchases after inserting Purchase_Detail
CREATE TRIGGER UpdatePurchaseTotalAmount
AFTER INSERT ON Purchase_Details
FOR EACH ROW
BEGIN
    UPDATE Purchases
    SET Total_Amount = Total_Amount + (NEW.Quantity * NEW.Price)
    WHERE Purchase_ID = NEW.Purchase_ID;
END;

----------------------------------------------------
-- VIEWS
----------------------------------------------------

-- View for simple sales report
CREATE VIEW Sales_Report AS
SELECT 
    s.Sale_ID,
    c.Name AS Customer_Name,
    s.Date,
    s.Total_Amount,
    s.Amount_Paid,
    (s.Total_Amount - s.Amount_Paid) AS Remaining_Balance
FROM Sale s
LEFT JOIN Customer c ON s.Customer_ID = c.Customer_ID;

-- View for inventory status
CREATE VIEW Inventory_Status AS
SELECT 
    p.Product_ID,
    p.Name AS Product_Name,
    SUM(pi.Quantity) AS Total_Quantity
FROM Product p
LEFT JOIN Product_Inventory pi ON p.Product_ID = pi.Product_ID
GROUP BY p.Product_ID;

-- View for employee payment summary
CREATE VIEW Employee_Payment_Summary AS
SELECT 
    e.Employee_ID,
    e.Name,
    SUM(esp.Amount_Paid) AS Total_Paid
FROM Employees e
LEFT JOIN Employee_Salary_Payment esp ON e.Employee_ID = esp.Employee_ID
GROUP BY e.Employee_ID;

----------------------------------------------------
-- INDEXES (for performance)
----------------------------------------------------

CREATE INDEX idx_sale_customer ON Sale(Customer_ID);
CREATE INDEX idx_purchase_supplier ON Purchases(Supplier_ID);
CREATE INDEX idx_product_inventory ON Product_Inventory(Product_ID, Location_ID);
CREATE INDEX idx_sale_details_product ON Sale_Details(Product_ID);
CREATE INDEX idx_purchase_details_product ON Purchase_Details(Product_ID);
