#!/bin/bash
# WashAlert Python — Quick Start
cd "$(dirname "$0")"

if [ ! -d "venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv venv
  source venv/bin/activate
  pip install -q -r requirements.txt
else
  source venv/bin/activate
fi

# Setup DB if first run
python -c "import pymysql; c=pymysql.connect(host='localhost',user='root',password='jm801050'); cur=c.cursor(); cur.execute('SHOW DATABASES LIKE \"washalert_db\"'); r=cur.fetchone(); c.close(); exit(0 if r else 1)" 2>/dev/null || python setup.py

echo ""
echo "Starting WashAlert on http://localhost:5000"
echo "Admin: admin@washalert.com / admin123"
echo ""
python app.py
