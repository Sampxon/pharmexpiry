from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import cv2
import numpy as np
from pyzbar import pyzbar
import pytesseract
from PIL import Image
import io
import base64
import json
import os
from datetime import datetime
import re
from functools import wraps

app = Flask(__name__)
app.secret_key = 'pharmexpiry-secret-key-2024'

DATA_FILE = 'data.json'
USERS = {'admin': 'admin123', 'pharmacy': 'pharma123'}  # username: password

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    return {'products': [], 'cabinets': ['Antibiotics', 'Pain Relief', 'Refrigerated', 'General', 'Counter']}

def save_data(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f)

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        data = request.json
        if USERS.get(data['username']) == data['password']:
            session['user'] = data['username']
            return jsonify({'success': True})
        return jsonify({'success': False})
    return render_template('index.html')

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    return render_template('index.html')

@app.route('/api/data', methods=['GET', 'POST'])
@login_required
def handle_data():
    if request.method == 'GET':
        return jsonify(load_data())
    data = request.json
    save_data(data)
    return jsonify({'success': True})

@app.route('/api/scan', methods=['POST'])
@login_required
def scan():
    try:
        data = request.json
        img_data = base64.b64decode(data['image'].split(',')[1])
        nparr = np.frombuffer(img_data, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        result = {'barcode': '', 'name': '', 'expiry': '', 'success': False}
        
        # Barcode
        barcodes = pyzbar.decode(img)
        if barcodes:
            result['barcode'] = barcodes[0].data.decode('utf-8')
            result['success'] = True
        
        # OCR
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
        pil_img = Image.fromarray(gray)
        text = pytesseract.image_to_string(pil_img)
        
        # Extract expiry
        exp_patterns = [
            r'(?:EXP|EXPIRY|EXPIRES)[\s:.-]*(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})',
            r'(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})'
        ]
        for pattern in exp_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                m, d, y = match.groups()
                if len(y) == 2: y = '20' + y
                result['expiry'] = f"{y}-{m.zfill(2)}-{d.zfill(2)}"
                result['success'] = True
                break
        
        # Product name matching
        products = ['Amoxicillin','Paracetamol','Ibuprofen','Aspirin','Metformin','Omeprazole','Insulin','Atorvastatin']
        for prod in products:
            if prod.lower() in text.lower():
                result['name'] = prod
                result['success'] = True
                break
        
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5001)))
