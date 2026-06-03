CREATE DATABASE IF NOT EXISTS washalert_db;
USE washalert_db;

CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    role ENUM('admin','staff','customer') DEFAULT 'customer',
    phone VARCHAR(20),
    status ENUM('active','inactive','suspended') DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS branches (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    address VARCHAR(255) NOT NULL,
    city VARCHAR(100),
    phone VARCHAR(20),
    manager_name VARCHAR(100),
    status ENUM('open','closed','maintenance') DEFAULT 'open',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS machines (
    id INT AUTO_INCREMENT PRIMARY KEY,
    machine_code VARCHAR(50) UNIQUE NOT NULL,
    machine_type ENUM('washer','dryer') NOT NULL,
    branch_id INT,
    capacity_kg DECIMAL(5,2),
    status ENUM('available','in_use','maintenance','offline') DEFAULT 'available',
    last_maintenance DATE,
    qr_code VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS bookings (
    id INT AUTO_INCREMENT PRIMARY KEY,
    booking_code VARCHAR(50) UNIQUE NOT NULL,
    customer_id INT,
    machine_id INT,
    branch_id INT,
    service_type ENUM('wash','dry','wash_and_dry','fold','delivery') NOT NULL,
    weight_kg DECIMAL(5,2),
    scheduled_at DATETIME,
    status ENUM('pending','confirmed','in_progress','completed','cancelled') DEFAULT 'pending',
    total_amount DECIMAL(10,2),
    payment_status ENUM('unpaid','paid','refunded') DEFAULT 'unpaid',
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (machine_id) REFERENCES machines(id) ON DELETE SET NULL,
    FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS inventory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    item_name VARCHAR(100) NOT NULL,
    category ENUM('detergent','fabric_softener','bleach','supplies','equipment') NOT NULL,
    branch_id INT,
    quantity INT DEFAULT 0,
    unit VARCHAR(30),
    reorder_level INT DEFAULT 10,
    unit_price DECIMAL(10,2),
    supplier VARCHAR(100),
    last_restocked DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (branch_id) REFERENCES branches(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS deliveries (
    id INT AUTO_INCREMENT PRIMARY KEY,
    booking_id INT,
    driver_name VARCHAR(100),
    pickup_address TEXT,
    delivery_address TEXT,
    status ENUM('pending','picked_up','in_transit','delivered','failed') DEFAULT 'pending',
    scheduled_pickup DATETIME,
    actual_delivery DATETIME,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    title VARCHAR(150) NOT NULL,
    message TEXT NOT NULL,
    type ENUM('info','success','warning','alert') DEFAULT 'info',
    is_read TINYINT(1) DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS announcements (
    id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    content TEXT NOT NULL,
    author_id INT,
    target_audience ENUM('all','staff','customers') DEFAULT 'all',
    is_active TINYINT(1) DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS support_tickets (
    id INT AUTO_INCREMENT PRIMARY KEY,
    ticket_code VARCHAR(50) UNIQUE NOT NULL,
    customer_id INT,
    subject VARCHAR(150) NOT NULL,
    description TEXT,
    priority ENUM('low','medium','high','urgent') DEFAULT 'medium',
    status ENUM('open','in_progress','resolved','closed') DEFAULT 'open',
    assigned_to INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (assigned_to) REFERENCES users(id) ON DELETE SET NULL
);

-- Seed admin user (password: admin123)
INSERT IGNORE INTO users (name, email, password, role) VALUES
('Admin User', 'admin@washalert.com', 'scrypt:32768:8:1$salt$hash', 'admin');

-- Seed branches
INSERT IGNORE INTO branches (name, address, city, phone, manager_name, status) VALUES
('WashAlert Main Branch', '123 Laundry Street, Makati', 'Makati', '09171234567', 'Juan Dela Cruz', 'open'),
('WashAlert BGC Branch', '456 Bonifacio Ave, BGC', 'Taguig', '09281234567', 'Maria Santos', 'open'),
('WashAlert QC Branch', '789 Quezon Blvd, Quezon City', 'Quezon City', '09391234567', 'Pedro Reyes', 'open');

-- Seed machines
INSERT IGNORE INTO machines (machine_code, machine_type, branch_id, capacity_kg, status) VALUES
('WA-W001', 'washer', 1, 7.5, 'available'),
('WA-W002', 'washer', 1, 10.0, 'available'),
('WA-D001', 'dryer', 1, 7.5, 'available'),
('WA-W003', 'washer', 2, 7.5, 'in_use'),
('WA-D002', 'dryer', 2, 10.0, 'available'),
('WA-W004', 'washer', 3, 7.5, 'maintenance');

-- Seed inventory
INSERT IGNORE INTO inventory (item_name, category, branch_id, quantity, unit, reorder_level, unit_price, supplier) VALUES
('Ariel Detergent', 'detergent', 1, 50, 'kg', 10, 120.00, 'P&G Supplies'),
('Downy Fabric Softener', 'fabric_softener', 1, 30, 'liters', 5, 85.00, 'P&G Supplies'),
('Zonrox Bleach', 'bleach', 1, 20, 'liters', 5, 45.00, 'Clorox PH'),
('Laundry Bags', 'supplies', 2, 5, 'pieces', 20, 15.00, 'Local Supplier'),
('Ariel Detergent', 'detergent', 2, 8, 'kg', 10, 120.00, 'P&G Supplies'),
('Plastic Hangers', 'supplies', 3, 200, 'pieces', 50, 5.00, 'Local Supplier');
