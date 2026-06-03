"""
Run once to create database and seed data.
Usage: python setup.py
"""
import pymysql
from werkzeug.security import generate_password_hash
import datetime, random, string

DB_HOST = 'localhost'
DB_USER = 'root'
DB_PASS = 'jm801050'
DB_NAME = 'washalert_db'

def run():
    conn = pymysql.connect(host=DB_HOST, user=DB_USER, password=DB_PASS,
                           cursorclass=pymysql.cursors.DictCursor)
    cur = conn.cursor()
    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    conn.select_db(DB_NAME)
    conn.commit()

    tables = [
        """CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            email VARCHAR(150) UNIQUE NOT NULL,
            password VARCHAR(255) NOT NULL,
            role ENUM('admin','staff','customer') DEFAULT 'customer',
            phone VARCHAR(20),
            status ENUM('active','inactive','suspended') DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS branches (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            address VARCHAR(255) NOT NULL,
            city VARCHAR(100),
            phone VARCHAR(20),
            manager_name VARCHAR(100),
            status ENUM('open','closed','maintenance') DEFAULT 'open',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS machines (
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
        )""",
        """CREATE TABLE IF NOT EXISTS bookings (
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
        )""",
        """CREATE TABLE IF NOT EXISTS inventory (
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
        )""",
        """CREATE TABLE IF NOT EXISTS deliveries (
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
        )""",
        """CREATE TABLE IF NOT EXISTS notifications (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT,
            title VARCHAR(150) NOT NULL,
            message TEXT NOT NULL,
            type ENUM('info','success','warning','alert') DEFAULT 'info',
            is_read TINYINT(1) DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS announcements (
            id INT AUTO_INCREMENT PRIMARY KEY,
            title VARCHAR(150) NOT NULL,
            content TEXT NOT NULL,
            author_id INT,
            target_audience ENUM('all','staff','customers') DEFAULT 'all',
            is_active TINYINT(1) DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE IF NOT EXISTS support_tickets (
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
        )""",
    ]
    for t in tables:
        cur.execute(t)
    conn.commit()
    print("✓ Tables created")

    # Users
    for name, email, role, pw in [
        ('Admin User', 'admin@washalert.com', 'admin', 'admin123'),
        ('Jane Staff', 'staff@washalert.com', 'staff', 'staff123'),
        ('Juan Dela Cruz', 'juan@email.com', 'customer', 'customer123'),
        ('Maria Santos', 'maria@email.com', 'customer', 'customer123'),
        ('Pedro Reyes', 'pedro@email.com', 'customer', 'customer123'),
    ]:
        cur.execute("SELECT id FROM users WHERE email=%s", (email,))
        if not cur.fetchone():
            cur.execute("INSERT INTO users (name,email,password,role) VALUES (%s,%s,%s,%s)",
                        (name, email, generate_password_hash(pw), role))
    conn.commit()
    print("✓ Users seeded")

    # Branches
    for name, addr, city, phone, mgr in [
        ('WashAlert Main Branch', '123 Laundry Street, Makati', 'Makati', '09171234567', 'Admin User'),
        ('WashAlert BGC Branch', '456 Bonifacio Ave, BGC', 'Taguig', '09281234567', 'Jane Staff'),
        ('WashAlert QC Branch', '789 Quezon Blvd, Quezon City', 'Quezon City', '09391234567', 'Branch Manager'),
    ]:
        cur.execute("SELECT id FROM branches WHERE name=%s", (name,))
        if not cur.fetchone():
            cur.execute("INSERT INTO branches (name,address,city,phone,manager_name) VALUES (%s,%s,%s,%s,%s)",
                        (name, addr, city, phone, mgr))
    conn.commit()

    cur.execute("SELECT id FROM branches ORDER BY id")
    bids = [r['id'] for r in cur.fetchall()]
    b1, b2, b3 = bids[0], bids[1], bids[2]

    # Machines
    for code, mtype, bid, cap, st in [
        ('WA-W001','washer',b1,7.5,'available'),
        ('WA-W002','washer',b1,10.0,'available'),
        ('WA-D001','dryer',b1,7.5,'available'),
        ('WA-W003','washer',b2,7.5,'available'),
        ('WA-D002','dryer',b2,10.0,'in_use'),
        ('WA-W004','washer',b3,7.5,'maintenance'),
        ('WA-D003','dryer',b3,10.0,'offline'),
    ]:
        cur.execute("SELECT id FROM machines WHERE machine_code=%s", (code,))
        if not cur.fetchone():
            cur.execute("INSERT INTO machines (machine_code,machine_type,branch_id,capacity_kg,status) VALUES (%s,%s,%s,%s,%s)",
                        (code, mtype, bid, cap, st))
    conn.commit()
    print("✓ Machines seeded")

    # Inventory
    cur.execute("SELECT COUNT(*) as c FROM inventory")
    if cur.fetchone()['c'] == 0:
        for item, cat, bid, qty, unit, rl, price, sup in [
            ('Ariel Detergent','detergent',b1,50,'kg',10,120.00,'P&G Supplies'),
            ('Downy Fabric Softener','fabric_softener',b1,30,'liters',5,85.00,'P&G Supplies'),
            ('Zonrox Bleach','bleach',b1,20,'liters',5,45.00,'Clorox PH'),
            ('Laundry Bags','supplies',b2,5,'pieces',20,15.00,'Local Supplier'),
            ('Ariel Detergent','detergent',b2,8,'kg',10,120.00,'P&G Supplies'),
            ('Plastic Hangers','supplies',b3,200,'pieces',50,5.00,'Local Supplier'),
            ('Zonrox Bleach','bleach',b2,3,'liters',5,45.00,'Clorox PH'),
        ]:
            cur.execute("""INSERT INTO inventory (item_name,category,branch_id,quantity,unit,reorder_level,unit_price,supplier)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""", (item, cat, bid, qty, unit, rl, price, sup))
        conn.commit()
        print("✓ Inventory seeded")

    # Sample bookings
    cur.execute("SELECT COUNT(*) as c FROM bookings")
    if cur.fetchone()['c'] == 0:
        cur.execute("SELECT id FROM users WHERE role='customer'")
        cust_ids = [r['id'] for r in cur.fetchall()]
        cur.execute("SELECT id FROM machines WHERE status='available' LIMIT 1")
        avail = cur.fetchone()
        mid = avail['id'] if avail else None
        services = [('wash',50),('dry',40),('wash_and_dry',80),('fold',30),('delivery',100)]
        statuses = ['pending','confirmed','in_progress','completed','completed','cancelled']
        payments  = ['unpaid','paid','paid','paid','unpaid','refunded']
        for i in range(20):
            cid = random.choice(cust_ids) if cust_ids else 1
            svc, base = random.choice(services)
            weight = round(random.uniform(1, 8), 1)
            total = base + weight * 15
            st = statuses[i % len(statuses)]
            py = payments[i % len(payments)]
            bid = bids[i % len(bids)]
            sched = datetime.datetime.now() + datetime.timedelta(days=random.randint(-15, 15))
            code = 'BK-' + ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
            cur.execute("""INSERT INTO bookings (booking_code,customer_id,machine_id,branch_id,
                           service_type,weight_kg,scheduled_at,status,total_amount,payment_status)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (code, cid, None, bid, svc, weight, sched, st, round(total,2), py))
        conn.commit()
        print("✓ Sample bookings seeded (20 records)")

    # Announcements
    cur.execute("SELECT COUNT(*) as c FROM announcements")
    if cur.fetchone()['c'] == 0:
        cur.execute("SELECT id FROM users WHERE role='admin' LIMIT 1")
        admin_id = cur.fetchone()['id']
        for title, content, audience in [
            ('Welcome to WashAlert!', 'Thank you for using our laundry management system. Enjoy fast, reliable service at all our branches.', 'all'),
            ('New Branch Opening', 'We are happy to announce the opening of our QC Branch. Visit us at 789 Quezon Blvd!', 'all'),
            ('Holiday Schedule', 'Branches may have reduced hours during the holidays. Check with your local branch.', 'customers'),
            ('Staff Meeting', 'All staff are required to attend the monthly meeting this Friday at 3PM.', 'staff'),
        ]:
            cur.execute("INSERT INTO announcements (title,content,author_id,target_audience) VALUES (%s,%s,%s,%s)",
                        (title, content, admin_id, audience))
        conn.commit()
        print("✓ Announcements seeded")

    cur.close()
    conn.close()
    print("\n✅ WashAlert database ready!")
    print("   Admin login: admin@washalert.com / admin123")
    print("   Staff login: staff@washalert.com / staff123")
    print("   Run: python app.py")

if __name__ == '__main__':
    run()
