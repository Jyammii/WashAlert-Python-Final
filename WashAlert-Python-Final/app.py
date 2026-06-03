from flask import (Flask, render_template, request, redirect, url_for,
                   flash, session, jsonify, g)
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from config import Config
from db import get_db
import datetime
import random
import string
import io
import qrcode
import base64

app = Flask(__name__)
app.config.from_object(Config)

# ─── DB per-request ──────────────────────────────────────────────────────────

def get_conn():
    if 'db' not in g:
        g.db = get_db()
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db:
        db.close()

# ─── Helpers ─────────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to continue.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            flash('Admin access required.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated

def staff_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') not in ('admin', 'staff'):
            flash('Staff access required.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated

def generate_code(prefix='', length=8):
    return prefix + ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))

def get_unread_notifications():
    if 'user_id' not in session:
        return []
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM notifications WHERE user_id=%s AND is_read=0 ORDER BY created_at DESC LIMIT 10",
                    (session['user_id'],))
        return cur.fetchall()

def now():
    return datetime.datetime.now()

app.jinja_env.globals['now'] = now

# ─── Auth Routes ─────────────────────────────────────────────────────────────

@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form['email'].strip()
        password = request.form['password']
        conn = get_conn()
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE email=%s AND status='active'", (email,))
            user = cur.fetchone()
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['name'] = user['name']
            session['role'] = user['role']
            session['email'] = user['email']
            flash(f"Welcome back, {user['name']}!", 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid email or password.', 'danger')
    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form['name'].strip()
        email = request.form['email'].strip()
        phone = request.form.get('phone', '').strip()
        password = request.form['password']
        confirm = request.form['confirm_password']
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('signup.html')
        hashed = generate_password_hash(password)
        conn = get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO users (name, email, phone, password, role) VALUES (%s,%s,%s,%s,'customer')",
                            (name, email, phone, hashed))
                conn.commit()
                uid = cur.lastrowid
                cur.execute("INSERT INTO notifications (user_id, title, message, type) VALUES (%s,%s,%s,'success')",
                            (uid, 'Welcome to WashAlert!', f'Hi {name}, your account has been created successfully.'))
                conn.commit()
            flash('Account created! Please log in.', 'success')
            return redirect(url_for('login'))
        except Exception:
            conn.rollback()
            flash('Email already registered.', 'danger')
    return render_template('signup.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('login'))

# ─── Dashboard ───────────────────────────────────────────────────────────────

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) as c FROM bookings"); total_bookings = cur.fetchone()['c']
        cur.execute("SELECT COUNT(*) as c FROM bookings WHERE status='in_progress'"); active_bookings = cur.fetchone()['c']
        cur.execute("SELECT COUNT(*) as c FROM machines WHERE status='available'"); available_machines = cur.fetchone()['c']
        cur.execute("SELECT COUNT(*) as c FROM machines WHERE status='maintenance'"); machines_maintenance = cur.fetchone()['c']
        cur.execute("SELECT COALESCE(SUM(total_amount),0) as rev FROM bookings WHERE payment_status='paid'"); total_revenue = cur.fetchone()['rev']
        cur.execute("SELECT COUNT(*) as c FROM users WHERE role='customer'"); total_customers = cur.fetchone()['c']
        cur.execute("""SELECT b.*, u.name as customer_name, br.name as branch_name
                       FROM bookings b LEFT JOIN users u ON b.customer_id=u.id
                       LEFT JOIN branches br ON b.branch_id=br.id
                       ORDER BY b.created_at DESC LIMIT 5""")
        recent_bookings = cur.fetchall()
        cur.execute("""SELECT i.*, br.name as branch_name FROM inventory i
                       LEFT JOIN branches br ON i.branch_id=br.id
                       WHERE i.quantity <= i.reorder_level ORDER BY i.quantity ASC LIMIT 5""")
        low_stock = cur.fetchall()
        cur.execute("""SELECT DATE(created_at) as day, COUNT(*) as cnt, COALESCE(SUM(total_amount),0) as rev
                       FROM bookings WHERE created_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                       GROUP BY DATE(created_at) ORDER BY day""")
        weekly_stats = cur.fetchall()
        cur.execute("SELECT service_type, COUNT(*) as cnt FROM bookings GROUP BY service_type")
        service_stats = cur.fetchall()
    notifs = get_unread_notifications()
    return render_template('dashboard.html',
        total_bookings=total_bookings, active_bookings=active_bookings,
        available_machines=available_machines, machines_maintenance=machines_maintenance,
        total_revenue=float(total_revenue), total_customers=total_customers,
        recent_bookings=recent_bookings, low_stock=low_stock,
        weekly_stats=weekly_stats, service_stats=service_stats,
        notifications=notifs)

# ─── Machines ────────────────────────────────────────────────────────────────

@app.route('/machines')
@login_required
def machines():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""SELECT m.*, b.name as branch_name FROM machines m
                       LEFT JOIN branches b ON m.branch_id=b.id ORDER BY m.id""")
        machines_list = cur.fetchall()
        cur.execute("SELECT id, name FROM branches ORDER BY name")
        branches = cur.fetchall()
    return render_template('machines.html', machines=machines_list, branches=branches,
                           notifications=get_unread_notifications())

@app.route('/machines/add', methods=['POST'])
@staff_required
def add_machine():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO machines (machine_code, machine_type, branch_id, capacity_kg) VALUES (%s,%s,%s,%s)",
                        (request.form['machine_code'].strip(), request.form['machine_type'],
                         request.form['branch_id'], request.form['capacity_kg']))
            conn.commit()
        flash('Machine added successfully.', 'success')
    except Exception:
        conn.rollback()
        flash('Machine code already exists.', 'danger')
    return redirect(url_for('machines'))

@app.route('/machines/edit/<int:mid>', methods=['POST'])
@staff_required
def edit_machine(mid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("UPDATE machines SET status=%s, branch_id=%s, capacity_kg=%s, last_maintenance=%s WHERE id=%s",
                    (request.form['status'], request.form['branch_id'], request.form['capacity_kg'],
                     request.form.get('last_maintenance') or None, mid))
        conn.commit()
    flash('Machine updated.', 'success')
    return redirect(url_for('machines'))

@app.route('/machines/delete/<int:mid>', methods=['POST'])
@admin_required
def delete_machine(mid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM machines WHERE id=%s", (mid,))
        conn.commit()
    flash('Machine deleted.', 'success')
    return redirect(url_for('machines'))

@app.route('/machines/qr/<int:mid>')
@login_required
def machine_qr(mid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM machines WHERE id=%s", (mid,))
        m = cur.fetchone()
    if not m:
        flash('Machine not found.', 'danger')
        return redirect(url_for('machines'))
    qr_data = f"WASHALERT|MACHINE|{m['machine_code']}|{m['machine_type'].upper()}"
    img = qrcode.make(qr_data)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    img_b64 = base64.b64encode(buf.getvalue()).decode()
    return render_template('qr_view.html', machine=m, qr_b64=img_b64, notifications=get_unread_notifications())

# ─── Bookings ────────────────────────────────────────────────────────────────

@app.route('/bookings')
@login_required
def bookings():
    conn = get_conn()
    with conn.cursor() as cur:
        if session['role'] == 'customer':
            cur.execute("""SELECT b.*, u.name as customer_name, m.machine_code, br.name as branch_name
                           FROM bookings b LEFT JOIN users u ON b.customer_id=u.id
                           LEFT JOIN machines m ON b.machine_id=m.id
                           LEFT JOIN branches br ON b.branch_id=br.id
                           WHERE b.customer_id=%s ORDER BY b.created_at DESC""", (session['user_id'],))
        else:
            cur.execute("""SELECT b.*, u.name as customer_name, m.machine_code, br.name as branch_name
                           FROM bookings b LEFT JOIN users u ON b.customer_id=u.id
                           LEFT JOIN machines m ON b.machine_id=m.id
                           LEFT JOIN branches br ON b.branch_id=br.id
                           ORDER BY b.created_at DESC""")
        bookings_list = cur.fetchall()
        cur.execute("SELECT id, name FROM branches ORDER BY name")
        branches = cur.fetchall()
        cur.execute("SELECT id, machine_code, machine_type FROM machines WHERE status='available'")
        available_machines = cur.fetchall()
        cur.execute("SELECT id, name FROM users WHERE role='customer' ORDER BY name")
        customers = cur.fetchall()
    return render_template('bookings.html', bookings=bookings_list, branches=branches,
                           available_machines=available_machines, customers=customers,
                           notifications=get_unread_notifications())

@app.route('/bookings/add', methods=['POST'])
@login_required
def add_booking():
    service = request.form['service_type']
    weight = float(request.form.get('weight_kg') or 0)
    machine_id = request.form.get('machine_id') or None
    branch_id = request.form['branch_id']
    scheduled = request.form.get('scheduled_at') or None
    notes = request.form.get('notes', '')
    customer_id = session['user_id'] if session['role'] == 'customer' else (request.form.get('customer_id') or session['user_id'])
    rates = {'wash': 50, 'dry': 40, 'wash_and_dry': 80, 'fold': 30, 'delivery': 100}
    total = rates.get(service, 50) + (weight * 15)
    code = generate_code('BK-')
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO bookings (booking_code, customer_id, machine_id, branch_id,
                       service_type, weight_kg, scheduled_at, total_amount, notes)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (code, customer_id, machine_id, branch_id, service, weight, scheduled, total, notes))
        conn.commit()
        if machine_id:
            cur.execute("UPDATE machines SET status='in_use' WHERE id=%s", (machine_id,))
            conn.commit()
        cur.execute("INSERT INTO notifications (user_id, title, message, type) VALUES (%s,%s,%s,'info')",
                    (customer_id, 'Booking Confirmed', f'Booking {code} placed. Total: ₱{total:.2f}'))
        conn.commit()
    flash(f'Booking {code} created. Total: ₱{total:.2f}', 'success')
    return redirect(url_for('bookings'))

@app.route('/bookings/update-status/<int:bid>', methods=['POST'])
@staff_required
def update_booking_status(bid):
    status = request.form['status']
    payment = request.form.get('payment_status')
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM bookings WHERE id=%s", (bid,))
        booking = cur.fetchone()
        if booking:
            cur.execute("UPDATE bookings SET status=%s WHERE id=%s", (status, bid))
            if payment:
                cur.execute("UPDATE bookings SET payment_status=%s WHERE id=%s", (payment, bid))
            if status == 'completed' and booking['machine_id']:
                cur.execute("UPDATE machines SET status='available' WHERE id=%s", (booking['machine_id'],))
            conn.commit()
            if booking['customer_id']:
                cur.execute("INSERT INTO notifications (user_id, title, message, type) VALUES (%s,%s,%s,'info')",
                            (booking['customer_id'], 'Booking Update',
                             f'Your booking {booking["booking_code"]} is now {status}.'))
                conn.commit()
    flash('Booking updated.', 'success')
    return redirect(url_for('bookings'))

@app.route('/bookings/delete/<int:bid>', methods=['POST'])
@staff_required
def delete_booking(bid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("SELECT machine_id FROM bookings WHERE id=%s", (bid,))
        b = cur.fetchone()
        cur.execute("DELETE FROM bookings WHERE id=%s", (bid,))
        conn.commit()
        if b and b['machine_id']:
            cur.execute("UPDATE machines SET status='available' WHERE id=%s", (b['machine_id'],))
            conn.commit()
    flash('Booking deleted.', 'success')
    return redirect(url_for('bookings'))

# ─── Inventory ───────────────────────────────────────────────────────────────

@app.route('/inventory')
@staff_required
def inventory():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""SELECT i.*, b.name as branch_name FROM inventory i
                       LEFT JOIN branches b ON i.branch_id=b.id ORDER BY i.quantity ASC""")
        items = cur.fetchall()
        cur.execute("SELECT id, name FROM branches ORDER BY name")
        branches = cur.fetchall()
    return render_template('inventory.html', items=items, branches=branches, notifications=get_unread_notifications())

@app.route('/inventory/add', methods=['POST'])
@staff_required
def add_inventory():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO inventory (item_name, category, branch_id, quantity, unit, reorder_level, unit_price, supplier)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (request.form['item_name'], request.form['category'], request.form['branch_id'],
                     request.form['quantity'], request.form['unit'], request.form['reorder_level'],
                     request.form['unit_price'], request.form['supplier']))
        conn.commit()
    flash('Inventory item added.', 'success')
    return redirect(url_for('inventory'))

@app.route('/inventory/edit/<int:iid>', methods=['POST'])
@staff_required
def edit_inventory(iid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""UPDATE inventory SET item_name=%s, category=%s, quantity=%s, unit=%s,
                       reorder_level=%s, unit_price=%s, supplier=%s, last_restocked=%s WHERE id=%s""",
                    (request.form['item_name'], request.form['category'], request.form['quantity'],
                     request.form['unit'], request.form['reorder_level'], request.form['unit_price'],
                     request.form['supplier'], datetime.date.today(), iid))
        conn.commit()
    flash('Inventory updated.', 'success')
    return redirect(url_for('inventory'))

@app.route('/inventory/delete/<int:iid>', methods=['POST'])
@admin_required
def delete_inventory(iid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM inventory WHERE id=%s", (iid,))
        conn.commit()
    flash('Item deleted.', 'success')
    return redirect(url_for('inventory'))

# ─── Branches ────────────────────────────────────────────────────────────────

@app.route('/branches')
@staff_required
def branches():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""SELECT b.*, COUNT(m.id) as machine_count FROM branches b
                       LEFT JOIN machines m ON b.id=m.branch_id GROUP BY b.id ORDER BY b.name""")
        branches_list = cur.fetchall()
    return render_template('branches.html', branches=branches_list, notifications=get_unread_notifications())

@app.route('/branches/add', methods=['POST'])
@admin_required
def add_branch():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("INSERT INTO branches (name, address, city, phone, manager_name) VALUES (%s,%s,%s,%s,%s)",
                    (request.form['name'], request.form['address'], request.form['city'],
                     request.form['phone'], request.form['manager_name']))
        conn.commit()
    flash('Branch added.', 'success')
    return redirect(url_for('branches'))

@app.route('/branches/edit/<int:bid>', methods=['POST'])
@admin_required
def edit_branch(bid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("UPDATE branches SET name=%s, address=%s, city=%s, phone=%s, manager_name=%s, status=%s WHERE id=%s",
                    (request.form['name'], request.form['address'], request.form['city'],
                     request.form['phone'], request.form['manager_name'], request.form['status'], bid))
        conn.commit()
    flash('Branch updated.', 'success')
    return redirect(url_for('branches'))

@app.route('/branches/delete/<int:bid>', methods=['POST'])
@admin_required
def delete_branch(bid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM branches WHERE id=%s", (bid,))
        conn.commit()
    flash('Branch deleted.', 'success')
    return redirect(url_for('branches'))

# ─── Users ───────────────────────────────────────────────────────────────────

@app.route('/users')
@admin_required
def users():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users ORDER BY role, name")
        users_list = cur.fetchall()
    return render_template('users.html', users=users_list, notifications=get_unread_notifications())

@app.route('/users/add', methods=['POST'])
@admin_required
def add_user():
    hashed = generate_password_hash(request.form['password'])
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO users (name, email, phone, password, role) VALUES (%s,%s,%s,%s,%s)",
                        (request.form['name'], request.form['email'], request.form.get('phone', ''),
                         hashed, request.form['role']))
            conn.commit()
        flash('User added.', 'success')
    except Exception:
        conn.rollback()
        flash('Email already exists.', 'danger')
    return redirect(url_for('users'))

@app.route('/users/edit/<int:uid>', methods=['POST'])
@admin_required
def edit_user(uid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("UPDATE users SET name=%s, phone=%s, role=%s, status=%s WHERE id=%s",
                    (request.form['name'], request.form['phone'], request.form['role'],
                     request.form['status'], uid))
        conn.commit()
    flash('User updated.', 'success')
    return redirect(url_for('users'))

@app.route('/users/delete/<int:uid>', methods=['POST'])
@admin_required
def delete_user(uid):
    if uid == session['user_id']:
        flash('Cannot delete yourself.', 'danger')
        return redirect(url_for('users'))
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM users WHERE id=%s", (uid,))
        conn.commit()
    flash('User deleted.', 'success')
    return redirect(url_for('users'))

# ─── Deliveries ──────────────────────────────────────────────────────────────

@app.route('/deliveries')
@staff_required
def deliveries():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""SELECT d.*, b.booking_code, u.name as customer_name FROM deliveries d
                       LEFT JOIN bookings b ON d.booking_id=b.id
                       LEFT JOIN users u ON b.customer_id=u.id ORDER BY d.created_at DESC""")
        deliveries_list = cur.fetchall()
        cur.execute("""SELECT b.id, b.booking_code FROM bookings b
                       WHERE b.service_type='delivery' AND b.id NOT IN
                       (SELECT booking_id FROM deliveries WHERE booking_id IS NOT NULL)""")
        pending_bookings = cur.fetchall()
    return render_template('deliveries.html', deliveries=deliveries_list,
                           pending_bookings=pending_bookings, notifications=get_unread_notifications())

@app.route('/deliveries/add', methods=['POST'])
@staff_required
def add_delivery():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO deliveries (booking_id, driver_name, pickup_address, delivery_address, scheduled_pickup)
                       VALUES (%s,%s,%s,%s,%s)""",
                    (request.form['booking_id'], request.form['driver_name'],
                     request.form['pickup_address'], request.form['delivery_address'],
                     request.form.get('scheduled_pickup') or None))
        conn.commit()
    flash('Delivery created.', 'success')
    return redirect(url_for('deliveries'))

@app.route('/deliveries/update/<int:did>', methods=['POST'])
@staff_required
def update_delivery(did):
    actual = datetime.datetime.now() if request.form['status'] == 'delivered' else None
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("UPDATE deliveries SET status=%s, actual_delivery=%s WHERE id=%s",
                    (request.form['status'], actual, did))
        conn.commit()
    flash('Delivery updated.', 'success')
    return redirect(url_for('deliveries'))

# ─── Support Tickets ─────────────────────────────────────────────────────────

@app.route('/support')
@login_required
def support():
    conn = get_conn()
    with conn.cursor() as cur:
        if session['role'] == 'customer':
            cur.execute("""SELECT t.*, u.name as assigned_name FROM support_tickets t
                           LEFT JOIN users u ON t.assigned_to=u.id
                           WHERE t.customer_id=%s ORDER BY t.created_at DESC""", (session['user_id'],))
        else:
            cur.execute("""SELECT t.*, u.name as customer_name, a.name as assigned_name FROM support_tickets t
                           LEFT JOIN users u ON t.customer_id=u.id
                           LEFT JOIN users a ON t.assigned_to=a.id ORDER BY t.created_at DESC""")
        tickets = cur.fetchall()
        cur.execute("SELECT id, name FROM users WHERE role IN ('admin','staff')")
        staff_list = cur.fetchall()
    return render_template('support.html', tickets=tickets, staff_list=staff_list, notifications=get_unread_notifications())

@app.route('/support/add', methods=['POST'])
@login_required
def add_ticket():
    code = generate_code('TK-')
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO support_tickets (ticket_code, customer_id, subject, description, priority)
                       VALUES (%s,%s,%s,%s,%s)""",
                    (code, session['user_id'], request.form['subject'],
                     request.form['description'], request.form['priority']))
        conn.commit()
    flash(f'Ticket {code} submitted.', 'success')
    return redirect(url_for('support'))

@app.route('/support/update/<int:tid>', methods=['POST'])
@staff_required
def update_ticket(tid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("UPDATE support_tickets SET status=%s, assigned_to=%s WHERE id=%s",
                    (request.form['status'], request.form.get('assigned_to') or None, tid))
        conn.commit()
    flash('Ticket updated.', 'success')
    return redirect(url_for('support'))

# ─── Announcements ───────────────────────────────────────────────────────────

@app.route('/announcements')
@login_required
def announcements():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""SELECT a.*, u.name as author_name FROM announcements a
                       LEFT JOIN users u ON a.author_id=u.id
                       WHERE a.is_active=1 ORDER BY a.created_at DESC""")
        announcements_list = cur.fetchall()
    return render_template('announcements.html', announcements=announcements_list, notifications=get_unread_notifications())

@app.route('/announcements/add', methods=['POST'])
@staff_required
def add_announcement():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("INSERT INTO announcements (title, content, author_id, target_audience) VALUES (%s,%s,%s,%s)",
                    (request.form['title'], request.form['content'],
                     session['user_id'], request.form['target_audience']))
        conn.commit()
    flash('Announcement posted.', 'success')
    return redirect(url_for('announcements'))

@app.route('/announcements/delete/<int:aid>', methods=['POST'])
@staff_required
def delete_announcement(aid):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("UPDATE announcements SET is_active=0 WHERE id=%s", (aid,))
        conn.commit()
    flash('Announcement removed.', 'success')
    return redirect(url_for('announcements'))

# ─── Notifications ───────────────────────────────────────────────────────────

@app.route('/notifications')
@login_required
def notifications():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM notifications WHERE user_id=%s ORDER BY created_at DESC",
                    (session['user_id'],))
        notifs_all = cur.fetchall()
        cur.execute("UPDATE notifications SET is_read=1 WHERE user_id=%s", (session['user_id'],))
        conn.commit()
    return render_template('notifications.html', notifications_all=notifs_all,
                           notifications=[])

# ─── Analytics ───────────────────────────────────────────────────────────────

@app.route('/analytics')
@staff_required
def analytics():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""SELECT DATE_FORMAT(created_at,'%Y-%m') as month, COUNT(*) as cnt,
                       COALESCE(SUM(total_amount),0) as revenue
                       FROM bookings WHERE created_at >= DATE_SUB(NOW(), INTERVAL 6 MONTH)
                       GROUP BY month ORDER BY month""")
        monthly = cur.fetchall()
        cur.execute("""SELECT service_type, COUNT(*) as cnt, COALESCE(SUM(total_amount),0) as revenue
                       FROM bookings GROUP BY service_type""")
        by_service = cur.fetchall()
        cur.execute("""SELECT br.name, COUNT(b.id) as bookings, COALESCE(SUM(b.total_amount),0) as revenue
                       FROM branches br LEFT JOIN bookings b ON br.id=b.branch_id
                       GROUP BY br.id, br.name ORDER BY revenue DESC""")
        by_branch = cur.fetchall()
        cur.execute("SELECT status, COUNT(*) as cnt FROM bookings GROUP BY status")
        by_status = cur.fetchall()
        cur.execute("SELECT COUNT(*) as c FROM users WHERE role='customer'"); total_customers = cur.fetchone()['c']
        cur.execute("SELECT COUNT(*) as c FROM bookings WHERE payment_status='paid'"); paid_bookings = cur.fetchone()['c']
        cur.execute("SELECT COALESCE(SUM(total_amount),0) as r FROM bookings WHERE payment_status='paid'"); total_revenue = cur.fetchone()['r']
    return render_template('analytics.html', monthly=monthly, by_service=by_service,
                           by_branch=by_branch, by_status=by_status,
                           total_customers=total_customers, paid_bookings=paid_bookings,
                           total_revenue=float(total_revenue), notifications=get_unread_notifications())

# ─── Profile ─────────────────────────────────────────────────────────────────

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    conn = get_conn()
    with conn.cursor() as cur:
        if request.method == 'POST':
            name = request.form['name']
            phone = request.form['phone']
            cur.execute("UPDATE users SET name=%s, phone=%s WHERE id=%s",
                        (name, phone, session['user_id']))
            if request.form.get('new_password'):
                cur.execute("SELECT password FROM users WHERE id=%s", (session['user_id'],))
                u = cur.fetchone()
                if check_password_hash(u['password'], request.form.get('current_password', '')):
                    cur.execute("UPDATE users SET password=%s WHERE id=%s",
                                (generate_password_hash(request.form['new_password']), session['user_id']))
                else:
                    conn.rollback()
                    flash('Current password is incorrect.', 'danger')
                    return redirect(url_for('profile'))
            conn.commit()
            session['name'] = name
            flash('Profile updated.', 'success')
        cur.execute("SELECT * FROM users WHERE id=%s", (session['user_id'],))
        user = cur.fetchone()
        cur.execute("SELECT COUNT(*) as c FROM bookings WHERE customer_id=%s", (session['user_id'],))
        booking_count = cur.fetchone()['c']
    return render_template('profile.html', user=user, booking_count=booking_count,
                           notifications=get_unread_notifications())

if __name__ == '__main__':
    app.run(debug=True, port=5000)
