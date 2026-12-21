import sqlite3
import os
from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv

load_dotenv('.env.poppy')

DB_PATH = os.path.join(os.path.dirname(__file__), 'social.db')

ENCRYPT_KEY = os.environ.get('ENCRYPT_KEY')
if not ENCRYPT_KEY:
    raise RuntimeError(
        "No 'ENCRYPT_KEY' inside enviroment variables! "
        "Set it up in .env.poppy (look at .env.example)."
    )

cipher = Fernet(ENCRYPT_KEY.encode())

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_login_logs_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS login_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            ip_address TEXT,
            browser TEXT,
            os TEXT,
            device_type TEXT,
            user_agent_raw TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    conn.commit()

def encrypt_text(text: str) -> str:
    if not text:
        return text
    return cipher.encrypt(text.encode('utf-8')).decode('utf-8')

def decrypt_text(encrypted_text: str) -> str:
    if not encrypted_text:
        return ''
    if not encrypted_text.startswith('gAAAAAB'):
        return encrypted_text  # stare, niezaszyfrowane
    try:
        return cipher.decrypt(encrypted_text.encode('utf-8')).decode('utf-8')
    except InvalidToken:
        return ''  # lub '[uszkodzone]' – żeby nie 500

def allowed_file(filename):
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'mp4', 'webm', 'pdf', 'txt', 'doc', 'docx', 'wav', 'ico', 'mov', 'jfif', 'webp', 'mkv', 'svg'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_media_type(filename):
    ext = filename.rsplit('.', 1)[1].lower()
    if ext in {'png', 'jpg', 'jpeg', 'gif', 'jfif', 'webp', 'ico', 'svg'}:
        return 'image'
    elif ext in {'mp4', 'webm', 'mov', 'mkv'}:
        return 'video'
    else:
        return 'file'

def init_db():
    conn = get_db_connection()
    c = conn.cursor()

    # Tabela users
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            avatar TEXT,
            banner TEXT,
            banner_style TEXT DEFAULT 'cover',
            bio TEXT,
            profile_background TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Dodanie kolumny mobile_nav – bezpiecznie, tylko jeśli nie istnieje
    try:
        c.execute("ALTER TABLE users ADD COLUMN mobile_nav INTEGER DEFAULT 0")
        conn.commit()
        print("'mobile_nav' has been succesfully added to the user table")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e).lower():
             print("'mobile_nav' already exists - skipping")
        else:
            raise

    # Tabela posts
    c.execute('''
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            media_file TEXT,
            media_type TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )
    ''')

    # Tabela reactions
    c.execute('''
        CREATE TABLE IF NOT EXISTS reactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            post_id INTEGER NOT NULL,
            reaction_type TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (post_id) REFERENCES posts (id) ON DELETE CASCADE,
            UNIQUE(user_id, post_id)
        )
    ''')

    # Tabela messages
    c.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (sender_id) REFERENCES users (id) ON DELETE CASCADE,
            FOREIGN KEY (receiver_id) REFERENCES users (id) ON DELETE CASCADE
        )
    ''')

    # Tabela link_styles
    c.execute('''
        CREATE TABLE IF NOT EXISTS link_styles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            domain TEXT UNIQUE NOT NULL,
            color TEXT,
            gradient TEXT,
            embed_type TEXT
        )
    ''')
    c.execute('INSERT OR IGNORE INTO link_styles (domain, color, gradient, embed_type) VALUES (?, ?, ?, ?)',
              ('youtube.com', '#ff0000', None, 'youtube'))
    c.execute('INSERT OR IGNORE INTO link_styles (domain, color, gradient, embed_type) VALUES (?, ?, ?, ?)',
              ('youtu.be', '#ff0000', None, 'youtube'))
    c.execute('INSERT OR IGNORE INTO link_styles (domain, color, gradient, embed_type) VALUES (?, ?, ?, ?)',
              ('instagram.com', None, 'linear-gradient(45deg, #f09433, #e6683c, #dc2743, #cc2366, #bc1888)', 'none'))
    c.execute('INSERT OR IGNORE INTO link_styles (domain, color, gradient, embed_type) VALUES (?, ?, ?, ?)',
              ('x.com', '#000000', None, 'none'))
    c.execute('INSERT OR IGNORE INTO link_styles (domain, color, gradient, embed_type) VALUES (?, ?, ?, ?)',
              ('twitter.com', '#1da1f2', None, 'none'))  # easteregg
    c.execute('INSERT OR IGNORE INTO link_styles (domain, color, gradient, embed_type) VALUES (?, ?, ?, ?)',
              ('plus.google.com', '#db4437', None, 'none'))  # easteregg google+

    # Tabela login_logs
    init_login_logs_table(conn)

    conn.commit()
    conn.close()
