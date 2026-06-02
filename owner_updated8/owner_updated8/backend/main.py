"""
backend/main.py  —  SmartDashboard API المدمج
يطابق الهيكلة: OWNER_UPDATED/backend/

يربط:
  • قاعدة الكهرباء  (electricity_bills) → فقط للتوزيع (distribution)
  • قاعدة الإنفوايز (invoices_table, invoice_items) → لكل الكاردات الأخرى
  • مودل 2 الإنفوايز → POST http://localhost:PORT/analyze/customer (اختياري)
"""

import os
import mysql.connector
import requests
import pickle
import pandas as pd
from flask import Flask, jsonify, request
from flask_cors import CORS
from datetime import datetime

app = Flask(__name__)
CORS(app)

# ═══════════════════════════════════════════════════════════════
#  CONFIG  — عدّل حسب إعداداتك
# ═══════════════════════════════════════════════════════════════

# مسار الموديلات المحفوظة (هيكلة OWNER_UPDATED)
MODEL_DIR = os.path.join(os.path.dirname(__file__), 'model')

# قاعدة الكهرباء (فقط للتوزيع)
ELEC_DB = {
    'host':     os.getenv('ELEC_HOST',     'localhost'),
    'user':     os.getenv('ELEC_USER',     'root'),
    'password': os.getenv('ELEC_PASS',     ''),
    'database': os.getenv('ELEC_DB',       'electricity'),
    'charset':  'utf8mb4',
}

# قاعدة الإنفوايز (لجميع الكاردات الأخرى)
INV_DB = {
    'host':     os.getenv('INV_HOST',      'localhost'),
    'user':     os.getenv('INV_USER',      'root'),
    'password': os.getenv('INV_PASS',      ''),
    'database': os.getenv('INV_DB',        'invoice'),
    'charset':  'utf8mb4',
}

# timeout للـ ML calls (ثانية)
ML_TIMEOUT = int(os.getenv('ML_TIMEOUT', '15'))

# ═══════════════════════════════════════════════════════════════
#  DB HELPERS
# ═══════════════════════════════════════════════════════════════

def elec_conn():
    """اتصال بقاعدة الكهرباء (فقط للتوزيع)"""
    c = mysql.connector.connect(**ELEC_DB)
    c.autocommit = True
    return c

def inv_conn():
    """اتصال بقاعدة الإنفوايز (لباقي الكاردات)"""
    c = mysql.connector.connect(**INV_DB)
    c.autocommit = True
    return c

def month_filter(col, month, year, prefix="WHERE"):
    """يبني WHERE / AND حسب وجود month/year"""
    parts = []
    if month: parts.append(f"MONTH({col}) = {int(month)}")
    if year:  parts.append(f"YEAR({col})  = {int(year)}")
    if not parts: return ""
    return prefix + " " + " AND ".join(parts)

def qp():
    """يجيب month و year من query params"""
    m = request.args.get('month', type=int)
    y = request.args.get('year',  type=int)
    return m, y

def safe_float(v, default=0.0):
    try: return float(v) if v is not None else default
    except: return default

# ═══════════════════════════════════════════════════════════════
#  HEALTH CHECK
# ═══════════════════════════════════════════════════════════════

@app.route('/health')
def health():
    status = {'api': 'ok', 'timestamp': datetime.now().isoformat()}

    # فحص قاعدة الكهرباء (للتوزيع)
    try:
        c = elec_conn(); c.cursor().execute("SELECT 1"); c.close()
        status['db_electricity'] = 'ok'
    except Exception as e:
        status['db_electricity'] = f'error: {e}'

    # فحص قاعدة الإنفوايز (لباقي الكاردات)
    try:
        c = inv_conn(); c.cursor().execute("SELECT 1"); c.close()
        status['db_invoice'] = 'ok'
    except Exception as e:
        status['db_invoice'] = f'error: {e}'

    return jsonify(status)


# ═══════════════════════════════════════════════════════════════
#  1. KPIs  ←  invoices_table (من قاعدة الإنفوايز)
#  GET /api/kpis?month=5&year=2026
# ═══════════════════════════════════════════════════════════════

@app.route('/api/kpis')
def kpis():
    m, y = qp()
    where = month_filter('invoice_date', m, y)
    try:
        conn   = inv_conn()  # من قاعدة الإنفوايز
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT
                COALESCE(SUM(total_amount), 0)   AS total_revenue,
                COUNT(*)                          AS total_invoices,
                COALESCE(AVG(total_amount), 0)   AS avg_order_value
            FROM invoices_table
            {where}
        """)
        row = cursor.fetchone()
        conn.close()
        return jsonify({
            'total_revenue':   round(safe_float(row['total_revenue']),   2),
            'total_invoices':  int(row['total_invoices']),
            'avg_order_value': round(safe_float(row['avg_order_value']), 2),
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ═══════════════════════════════════════════════════════════════
#  2. Total Price Distribution  ←  electricity_bills (من قاعدة الكهرباء فقط!)
#  GET /api/distribution?month=5&year=2026
# ═══════════════════════════════════════════════════════════════

@app.route('/api/distribution')
def distribution():
    m, y = qp()
    try:
        # فقط من قاعدة الكهرباء، لا شيء غيرها
        conn   = elec_conn()  # من قاعدة الكهرباء
        cursor = conn.cursor(dictionary=True)
        where  = month_filter('bill_date', m, y)
        
        cursor.execute(f"""
            SELECT actual_price
            FROM electricity_bills
            {where}
            ORDER BY actual_price
        """)
        rows = cursor.fetchall()
        conn.close()

        prices = [safe_float(r['actual_price']) for r in rows if r['actual_price'] is not None]

        if not prices:
            # لا توجد بيانات للشهر المطلوب
            return jsonify({
                'labels': [],
                'values': [],
                'source': 'electricity_db',
                'message': f'لا توجد فواتير كهرباء للشهر {m}/{y}'
            })

        # بناء histogram بـ 14 bin من البيانات الفعلية
        min_p, max_p = min(prices), max(prices)
        n = 14
        step = (max_p - min_p) / n if max_p != min_p else 100
        labels = [str(round(min_p + i * step)) for i in range(n)]
        counts = [0] * n
        for p in prices:
            idx = min(int((p - min_p) / step), n - 1)
            counts[idx] += 1
            
        return jsonify({'labels': labels, 'values': counts, 'source': 'electricity_db'})

    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ═══════════════════════════════════════════════════════════════
#  3. Payment Distribution  ←  invoices_table (من قاعدة الإنفوايز)
#  GET /api/payments?month=5&year=2026
# ═══════════════════════════════════════════════════════════════

@app.route('/api/payments')
def payments():
    m, y = qp()
    where = month_filter('invoice_date', m, y)
    try:
        conn   = inv_conn()  # من قاعدة الإنفوايز
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT payment_method, COUNT(*) AS cnt
            FROM invoices_table
            {where}
            GROUP BY payment_method
            ORDER BY cnt DESC
        """)
        rows  = cursor.fetchall()
        conn.close()

        total  = sum(r['cnt'] for r in rows) or 1
        labels = [r['payment_method'] for r in rows]
        values = [round(r['cnt'] / total * 100) for r in rows]
        return jsonify({'labels': labels, 'values': values})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ═══════════════════════════════════════════════════════════════
#  4. Top Selling Items  ←  invoice_items + invoices_table (من قاعدة الإنفوايز)
#  GET /api/top_items?month=5&year=2026
# ═══════════════════════════════════════════════════════════════

@app.route('/api/top_items')
def top_items():
    m, y = qp()
    date_filter = month_filter('it.invoice_date', m, y, prefix="AND")
    try:
        conn   = inv_conn()  # من قاعدة الإنفوايز
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT
                ii.product_name AS name,
                SUM(ii.quantity) AS sales,
                SUM(ii.subtotal) AS revenue
            FROM invoice_items ii
            JOIN invoices_table it ON it.invoice_id = ii.invoice_id
            WHERE 1=1 {date_filter}
            GROUP BY ii.product_name
            ORDER BY sales DESC
            LIMIT 5
        """)
        rows = cursor.fetchall()
        conn.close()
        items = [{'name': r['name'], 'sales': int(r['sales']), 'revenue': round(safe_float(r['revenue']), 2)} for r in rows]
        return jsonify({'items': items})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ═══════════════════════════════════════════════════════════════
#  5. Revenue Trend  ←  invoices_table (من قاعدة الإنفوايز)
#  GET /api/trend?month=5&year=2026
# ═══════════════════════════════════════════════════════════════

@app.route('/api/trend')
def trend():
    m, y = qp()
    where = month_filter('invoice_date', m, y)
    try:
        conn   = inv_conn()  # من قاعدة الإنفوايز
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT
                DAY(invoice_date)      AS day,
                SUM(total_amount)      AS revenue
            FROM invoices_table
            {where}
            GROUP BY DAY(invoice_date)
            ORDER BY day
        """)
        rows = cursor.fetchall()
        conn.close()
        labels = [str(r['day'])            for r in rows]
        values = [round(safe_float(r['revenue']), 2) for r in rows]
        return jsonify({'labels': labels, 'values': values})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ═══════════════════════════════════════════════════════════════
#  6. Spending Breakdown  ←  invoice_items + invoices_table (من قاعدة الإنفوايز)
#  GET /api/spending?month=5&year=2026
# ═══════════════════════════════════════════════════════════════

@app.route('/api/spending')
def spending():
    m, y = qp()
    date_filter = month_filter('it.invoice_date', m, y, prefix="AND")
    try:
        conn   = inv_conn()  # من قاعدة الإنفوايز
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT
                ii.product_name,
                SUM(ii.subtotal) AS amount
            FROM invoice_items ii
            JOIN invoices_table it ON it.invoice_id = ii.invoice_id
            WHERE 1=1 {date_filter}
            GROUP BY ii.product_name
            ORDER BY amount DESC
        """)
        rows = cursor.fetchall()
        conn.close()

        # تجميع في فئات بسيطة بناءً على كلمات المفتاح
        categories = {}
        keyword_map = {
            'Coffee': ['coffee', 'latte', 'espresso', 'mocha', 'brew', 'cappuccino'],
            'Food':   ['subway', 'burger', 'pizza', 'sandwich', 'meal', 'tray', 'platter', 'box', 'bmt', 'teriyaki', 'veggie'],
            'Bakery': ['cake', 'cookies', 'bread', 'pastry'],
        }

        for r in rows:
            name   = r['product_name'].lower()
            amount = safe_float(r['amount'])
            cat    = 'Other'
            for c, keywords in keyword_map.items():
                if any(k in name for k in keywords):
                    cat = c
                    break
            categories[cat] = categories.get(cat, 0) + amount

        total   = sum(categories.values()) or 1
        labels  = list(categories.keys())
        amounts = [round(v, 2)                    for v in categories.values()]
        values  = [round(v / total * 100)         for v in categories.values()]
        return jsonify({'labels': labels, 'values': values, 'amounts': amounts})
    except Exception as e:
        return jsonify({'error': str(e)}), 500



# ═══════════════════════════════════════════════════════════════
#  RUN
# ═══════════════════════════════════════════════════════════════

if __name__ == '__main__':
    print("=" * 60)
    print("🚀  SmartDashboard API — http://localhost:5000")
    print("=" * 60)
    print("📊  توزيع البيانات:")
    print("   • /api/distribution  → من قاعدة الكهرباء (electricity_bills)")
    print("   • باقي الكاردات     → من قاعدة الإنفوايز (invoices_table)")
    print("-" * 60)
    print(f"📦  DB electricity → {ELEC_DB['host']}/{ELEC_DB['database']}")
    print(f"📦  DB invoice     → {INV_DB['host']}/{INV_DB['database']}")
    print("-" * 60)

    # اختبار الاتصالات
    for label, cfg, test_table in [("electricity (for distribution)", ELEC_DB, "electricity_bills"), 
                                    ("invoice (for all other cards)", INV_DB, "invoices_table")]:
        try:
            c = mysql.connector.connect(**cfg)
            cur = c.cursor()
            cur.execute(f"SELECT COUNT(*) FROM {test_table}")
            cnt = cur.fetchone()[0]
            c.close()
            print(f"  ✅  {label}: {cnt} records")
        except Exception as e:
            print(f"  ❌  {label}: {e}")

    print("=" * 60)
    app.run(debug=True, host='0.0.0.0', port=5000)