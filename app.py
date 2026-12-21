from flask import Flask, send_from_directory, render_template, request, redirect, session, flash, jsonify, url_for
from flask_socketio import SocketIO
from routes import init_routes
from database import init_db
import os
from dotenv import load_dotenv
from datetime import datetime
from collections import deque
from flask_wtf.csrf import CSRFProtect




load_dotenv('.env.poppy')
with open(".ascii", "r", encoding="utf-8") as f:

    content = f.read()



print(content)

app = Flask(__name__,
            static_folder='assets',
            static_url_path='/assets/',
            template_folder='stuff')

app.start_time = datetime.now()
app.request_log = deque(maxlen=50)

app.secret_key = os.environ.get('SECRET_KEY')
if not app.secret_key:
    raise RuntimeError("Brak SECRET_KEY w .env.poppy!")

csrf = CSRFProtect(app)

# Folder uploadów
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB bo jebać discorda <333

@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

socketio = SocketIO(app)

init_routes(app, socketio)

if __name__ == '__main__':
    init_db()
    debug_mode = os.environ.get('FLASK_DEBUG', '0') == '1'
    socketio.run(app, debug=debug_mode, host='0.0.0.0', port=5000)
