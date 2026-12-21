import flask
from flask import render_template, request, redirect, session, flash, current_app, send_from_directory, jsonify, url_for, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3
import os
import re
import sys
import time
from markupsafe import Markup
from urllib.parse import urlparse
from datetime import datetime
from user_agents import parse
from database import get_db_connection, encrypt_text, decrypt_text, DB_PATH
from flask_socketio import emit, join_room, leave_room
from collections import deque

def allowed_file(filename):
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'mp4', 'webm', 'pdf', 'txt', 'doc', 'docx', 'wav', 'ico', 'mov', 'jfif', 'webp', 'mkv', 'svg'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_media_type(filename):
    ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
    if ext in {'png', 'jpg', 'jpeg', 'gif', 'jfif', 'webp', 'ico', 'svg'}:
        return 'image'
    elif ext in {'mp4', 'webm', 'mov', 'mkv'}:
        return 'video'
    else:
        return 'file'

def get_post_reactions(post_id, user_id=None):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM reactions WHERE post_id = ? AND reaction_type = "plus"', (post_id,))
    plus_count = c.fetchone()[0]
    c.execute('SELECT COUNT(*) FROM reactions WHERE post_id = ? AND reaction_type = "minus"', (post_id,))
    minus_count = c.fetchone()[0]
    user_reaction = None
    if user_id:
        c.execute('SELECT reaction_type FROM reactions WHERE post_id = ? AND user_id = ?', (post_id, user_id))
        result = c.fetchone()
        if result:
            user_reaction = result[0]
    conn.close()
    return plus_count, minus_count, user_reaction

# === FILTR AUTOLINK – musi być zarejestrowany przed uruchomieniem app ===
def register_autolink_filter(app):
    @app.template_filter('autolink')
    def autolink(text):
        if not text:
            return ''

        url_regex = re.compile(r'((https?://|www\.)[^\s<>"\']+)', re.IGNORECASE)

        def make_link(match):
            raw_url = match.group(1)
            if raw_url.startswith('www.'):
                url = 'https://' + raw_url
            else:
                url = raw_url

            try:
                domain = urlparse(url).netloc.lower().replace('www.', '')
            except:
                domain = ''

            # ZAUFANE DOMENY AUUU AUUU AUUU

            trusted_domains = [
                'youtube.com', 'youtu.be', 'tiktok.com', 'google.com', 'g.co',
                'x.com', 'twitter.com', 'instagram.com', 'ivy.a1429.lol', 'bitview.net', 'malinka.cockatoo-beaver.ts.net', 'steampowered.com', 'dell.com', 'archive.org', 'web.archive.org', 'spacehey.com', 'escargot.chat', 'nina.chat', 'kde.org', 'newgrounds.com', 'bsky.social', 'mastodon.social', 'wafrn.net', 'discord.com', 'pixabay', 'threads.com', 'pinterest.com', 'blogpost.com', 'apkmirror.com', 'github.com', 'gitlabs.com', 'reddit.com', 'microslop.com', 'fedoraproject.org', 'wiki.archlinux.org', 'archlinux.com', 'elektroda.pl', 'debian.org', 'duckduckgo.com', 'startpage.com', "polytoria.com", 'wego.here.com', 'flathub.org'
                'localhost', '127.0.0.1', 'market.lyano.ovh', 'playit.gg', 'plus.jaisur.isroot.in', 'grid.jaisur.isroot.in'
            ]
            is_trusted = any(d in domain for d in trusted_domains)

            if is_trusted:
                return f'<a href="{url}" target="_blank" rel="noopener noreferrer" title="Otwiera się w nowej karcie">{raw_url}</a>'
            else:
                return f'<a href="{url}" target="_blank" rel="noopener noreferrer" ' \
                       f'onclick="return confirm(\'⚠️ Otwierasz zewnętrzny link:\\n{url}\\n\\nCzy na pewno chcesz kontynuować?\');" ' \
                       f'title="Zewnętrzny link – ostrzeżenie!">{raw_url}</a>'

        linked_text = url_regex.sub(make_link, text)
        return Markup(linked_text)

    @app.before_request
    def track_request():
        if request.path.startswith('/assets') or request.path.startswith('/uploads'):
            return
        info = get_client_info(request)
        session['device_type'] = info['device_type']
        app.request_log.appendleft({
            'method': request.method,
            'path': request.path,
            'time': datetime.now().strftime('%H:%M:%S'),
            'ip': info['ip'],
        })
# # # # # # # # # # # lokalne zapisywanie sesji uwu

def get_client_info(request):
    ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    if ip and ',' in ip:
        ip = ip.split(',')[0].strip()

    ua_string = request.headers.get('User-Agent', '')
    ua = parse(ua_string)

    if ua.is_mobile:
        device_type = "mobile"
    elif ua.is_tablet:
        device_type = "tablet"
    elif ua.is_pc:
        device_type = "pc"
    else:
        device_type = "unknown"

    language = request.accept_languages.best or "nieznany"

    return {
        "ip": ip,
        "browser": f"{ua.browser.family} {ua.browser.version_string}",
        "os": f"{ua.os.family} {ua.os.version_string}",
        "device_type": device_type,
        "language": language,
        "raw": ua_string,
    }


# === PROCESOWANIE TREŚCI (linki + deszyfrowanie) ===
def process_content(text):
    if not text:
        return ''
    # Tutaj możesz dodać więcej przetwarzania w przyszłości
    return text

def get_comment_count(post_id):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM comments WHERE post_id = ?', (post_id,))
    count = c.fetchone()[0]
    conn.close()
    return count

def init_routes(app, socketio):
    register_autolink_filter(app)


    @app.before_request
    def track_request():
        if request.path.startswith('/assets') or request.path.startswith('/uploads'):
            return
        app.request_log.appendleft({
            'method': request.method,
            'path': request.path,
            'time': datetime.now().strftime('%H:%M:%S'),
            'ip': get_client_info(request)['ip'],
        })

    @app.route('/react-status/<int:post_id>')
    def react_status(post_id):
        plus_count, minus_count, user_reaction = get_post_reactions(post_id, session.get('user_id'))
        return jsonify({'plus_count': plus_count, 'minus_count': minus_count, 'user_reaction': user_reaction})



    # === HOME ===
    # === HOME - strona główna z paginacją ===
    @app.route('/')
    def home():
        page = request.args.get('page', 1, type=int)
        per_page = 12

        conn = get_db_connection()
        c = conn.cursor()

        c.execute('''SELECT posts.id, users.username, posts.content, posts.created_at,
                            posts.media_file, posts.media_type, users.avatar
                    FROM posts
                    JOIN users ON posts.user_id = users.id
                    ORDER BY posts.created_at DESC
                    LIMIT ? OFFSET ?''',
                (per_page, (page - 1) * per_page))

        raw_posts = c.fetchall()

        posts_with_reactions = []
        for row in raw_posts:
            decrypted_content = decrypt_text(row['content'])
            processed_content = process_content(decrypted_content)

            plus_count, minus_count, user_reaction = get_post_reactions(row['id'], session.get('user_id'))

            posts_with_reactions.append({
                'id': row['id'],
                'username': row['username'],
                'content': decrypted_content,
                'created_at': row['created_at'],
                'media_file': row['media_file'],
                'media_type': row['media_type'],
                'avatar': row['avatar'],
                'plus_count': plus_count,
                'minus_count': minus_count,
                'user_reaction': user_reaction,
                'is_owner': row['username'] == session.get('username'),
                'comment_count': get_comment_count(row['id']),
                'total_reactions': plus_count + minus_count
            })

        # Czy są kolejne posty?
        c.execute('SELECT COUNT(*) FROM posts')
        total_posts = c.fetchone()[0]
        has_more = (page * per_page) < total_posts

        conn.close()

        return render_template('home.html',
                            posts=posts_with_reactions,
                            page=page,
                            has_more=has_more)

    # === SYSTEM REAKCJI ===
    @app.route('/react/<int:post_id>/<reaction_type>', methods=['POST'])
    def react(post_id, reaction_type):
        if not session.get('user_id'):
            return jsonify({'error': 'Musisz być zalogowany'}), 401

        if reaction_type not in ['plus', 'minus']:
            return jsonify({'error': 'Nieprawidłowy typ reakcji'}), 400

        conn = get_db_connection()
        c = conn.cursor()

        # Sprawdź czy post istnieje
        c.execute('SELECT id FROM posts WHERE id = ?', (post_id,))
        if not c.fetchone():
            conn.close()
            return jsonify({'error': 'Post nie istnieje'}), 404

        # Sprawdź czy user już zareagował
        c.execute('SELECT reaction_type FROM reactions WHERE user_id = ? AND post_id = ?',
                  (session['user_id'], post_id))
        existing = c.fetchone()

        if existing:
            if existing[0] == reaction_type:
                # Usuń reakcję (toggle off)
                c.execute('DELETE FROM reactions WHERE user_id = ? AND post_id = ?',
                          (session['user_id'], post_id))
            else:
                # Zmień reakcję
                c.execute('UPDATE reactions SET reaction_type = ? WHERE user_id = ? AND post_id = ?',
                          (reaction_type, session['user_id'], post_id))
        else:
            # Dodaj nową reakcję
            c.execute('INSERT INTO reactions (user_id, post_id, reaction_type) VALUES (?, ?, ?)',
                      (session['user_id'], post_id, reaction_type))

        conn.commit()

        # Pobierz zaktualizowane liczniki
        plus_count, minus_count, user_reaction = get_post_reactions(post_id, session['user_id'])
        conn.close()

        return jsonify({
            'plus_count': plus_count,
            'minus_count': minus_count,
            'user_reaction': user_reaction
        })

    # === LOAD MORE POSTS - WERSJA Z DEBUGOWANIEM ===
    @app.route('/load-more-posts')
    def load_more_posts():
        try:
            offset = int(request.args.get('offset', 0))
            limit = 15

            conn = get_db_connection()
            c = conn.cursor()

            c.execute('''SELECT posts.id, users.username, posts.content, posts.created_at,
                                posts.media_file, posts.media_type, users.avatar
                        FROM posts
                        JOIN users ON posts.user_id = users.id
                        ORDER BY posts.created_at DESC
                        LIMIT ? OFFSET ?''', (limit, offset))

            raw_posts = c.fetchall()

            posts_list = []
            current_user = session.get('username')

            for row in raw_posts:
                decrypted = decrypt_text(row['content'])
                processed = process_content(decrypted)

                plus_count, minus_count, user_reaction = get_post_reactions(row['id'], session.get('user_id'))

                posts_list.append({
                    'id': row['id'],
                    'username': row['username'],
                    'content': processed,
                    'created_at': row['created_at'],
                    'media_file': row['media_file'],
                    'media_type': row['media_type'],
                    'avatar': row['avatar'],
                    'plus_count': plus_count,
                    'minus_count': minus_count,
                    'user_reaction': user_reaction,
                    'is_owner': row['username'] == current_user,
                    'comment_count': get_comment_count(row['id']),
                    'total_reactions': plus_count + minus_count
                })

            conn.close()

            return jsonify({
                'posts': posts_list,
                'has_more': len(posts_list) == limit
            })

        except Exception as e:
            print(f"[LOAD MORE] BŁĄD: {e}")
            import traceback
            traceback.print_exc()
            return jsonify({'error': str(e), 'posts': [], 'has_more': False}), 500

    @app.route('/post/<int:post_id>', methods=['GET', 'POST'])
    def post_detail(post_id):
        conn = get_db_connection()
        c = conn.cursor()

        try:
            # === Pobierz sam post ===
            c.execute('''SELECT posts.id, users.username, posts.content, posts.created_at,
                        posts.media_file, posts.media_type, users.avatar
                        FROM posts JOIN users ON posts.user_id = users.id
                        WHERE posts.id = ?''', (post_id,))
            raw_post = c.fetchone()

            if not raw_post:
                return render_template('404.html', requested_path=request.path), 404

            # Deszyfruj i przetwórz treść posta
            post = dict(raw_post)
            post['content'] = process_content(decrypt_text(post['content']))

            # === Dodawanie komentarza ===
            if request.method == 'POST':
                if 'user_id' not in session:
                    flash('Musisz być zalogowany, aby dodać komentarz!')
                    return redirect('/login')

                content = request.form.get('content', '').strip()
                if content:
                    encrypted_content = encrypt_text(content)
                    c.execute('INSERT INTO comments (post_id, user_id, content) VALUES (?, ?, ?)',
                            (post_id, session['user_id'], encrypted_content))
                    conn.commit()

                return redirect(f'/post/{post_id}')

            # === Pobierz komentarze – najnowsze od góry ===
            if session.get('user_id'):
                c.execute('''SELECT comments.id, users.username, comments.content,
                            comments.created_at, users.avatar
                            FROM comments JOIN users ON comments.user_id = users.id
                            WHERE comments.post_id = ?
                            ORDER BY comments.created_at DESC''', (post_id,))
            else:
                c.execute('''SELECT comments.id, users.username, comments.content,
                            comments.created_at, users.avatar
                            FROM comments JOIN users ON comments.user_id = users.id
                            WHERE comments.post_id = ?
                            ORDER BY comments.created_at DESC LIMIT 5''', (post_id,))

            raw_comments = c.fetchall()

            # Deszyfruj komentarze
            comments = []
            for row in raw_comments:
                comment = dict(row)
                comment['content'] = decrypt_text(comment['content'])
                comments.append(comment)

            return render_template('post_detail.html', post=post, comments=comments)

        finally:
            conn.close()

    @app.route('/edit-post/<int:post_id>', methods=['GET', 'POST'])
    def edit_post(post_id):
        if 'user_id' not in session:
            flash('Musisz być zalogowany.')
            return redirect('/login')

        conn = get_db_connection()
        c = conn.cursor()

        c.execute('''
            SELECT posts.id, posts.content, posts.media_file, posts.media_type, users.username
            FROM posts
            JOIN users ON posts.user_id = users.id
            WHERE posts.id = ?
        ''', (post_id,))
        raw_post = c.fetchone()

        if not raw_post:
            conn.close()
            abort(404)

        if raw_post['username'] != session['username']:
            conn.close()
            flash('Możesz edytować tylko swoje posty.')
            return redirect('/')

        post = dict(raw_post)
        post['content'] = decrypt_text(post['content'])

        if request.method == 'POST':
            action = request.form.get('action')

            # === USUŃ CAŁY POST ===
            if action == 'delete_post':
                # Usuń plik z dysku jeśli istnieje
                if post['media_file']:
                    file_path = os.path.join(current_app.static_folder, 'uploads', post['media_file'])
                    if os.path.exists(file_path):
                        os.remove(file_path)
                c.execute('DELETE FROM reactions WHERE post_id = ?', (post_id,))
                c.execute('DELETE FROM comments WHERE post_id = ?', (post_id,))
                c.execute('DELETE FROM posts WHERE id = ?', (post_id,))
                conn.commit()
                conn.close()
                flash('Post został usunięty.')
                return redirect('/')

            # === USUŃ TYLKO ZAŁĄCZNIK ===
            if action == 'delete_media':
                if post['media_file']:
                    file_path = os.path.join(current_app.static_folder, 'uploads', post['media_file'])
                    if os.path.exists(file_path):
                        os.remove(file_path)
                c.execute('UPDATE posts SET media_file = NULL, media_type = NULL WHERE id = ?', (post_id,))
                conn.commit()
                flash('Załącznik został usunięty.')
                # Odśwież post bez załącznika
                post['media_file'] = None
                post['media_type'] = None
                conn.close()
                return render_template('edit_post.html', post=post)

            # === ZAPISZ ZMIANY TREŚCI ===
            new_content = request.form.get('content', '').strip()
            if not new_content:
                flash('Treść nie może być pusta.')
            else:
                encrypted_content = encrypt_text(new_content)
                c.execute('UPDATE posts SET content = ? WHERE id = ?', (encrypted_content, post_id))
                conn.commit()
                flash('Post został zaktualizowany!')
                conn.close()
                return redirect(f'/post/{post_id}')

        conn.close()
        return render_template('edit_post.html', post=post)

    # === USUWANIE POSTA ===
    @app.route('/post/delete/<int:post_id>', methods=['POST'])
    def delete_post(post_id):
        if 'user_id' not in session:
            flash('Musisz być zalogowany, aby usuwać posty.', 'error')
            return redirect(url_for('login'))

        conn = get_db_connection()
        c = conn.cursor()
        c.execute('SELECT user_id FROM posts WHERE id = ?', (post_id,))
        post = c.fetchone()

        if not post:
            conn.close()
            flash('Post nie istnieje.', 'error')
            return redirect(request.referrer or url_for('home'))

        # ✅ poprawka: post to krotka, więc indeks [0]
        if post[0] != session['user_id']:
            conn.close()
            flash('Nie możesz usuwać cudzych postów.', 'error')
            return redirect(url_for('home'))

        c.execute('DELETE FROM posts WHERE id = ?', (post_id,))
        conn.commit()
        conn.close()

        flash('Post został usunięty.', 'success')

        referer = request.referrer or ''
        if '/profile/' in referer:
            return redirect(referer)

        return redirect(url_for('home'))

    # === STRONA REAKCJI ===
    @app.route('/post/reactions/<int:post_id>')
    def post_reactions_detail(post_id):
        if not session.get('user_id'):
            return redirect('/login')

        conn = get_db_connection()
        c = conn.cursor()

        # Sprawdź czy post istnieje
        c.execute('SELECT id FROM posts WHERE id = ?', (post_id,))
        if not c.fetchone():
            flash('Post nie istnieje!')
            conn.close()
            return redirect('/')

        # Pobierz użytkowników którzy dali plusa
        c.execute('''SELECT users.username, users.avatar FROM reactions
                     JOIN users ON reactions.user_id = users.id
                     WHERE reactions.post_id = ? AND reactions.reaction_type = "plus"
                     ORDER BY reactions.created_at DESC''', (post_id,))
        plus_users = c.fetchall()

        # Pobierz użytkowników którzy dali minusa
        c.execute('''SELECT users.username, users.avatar FROM reactions
                     JOIN users ON reactions.user_id = users.id
                     WHERE reactions.post_id = ? AND reactions.reaction_type = "minus"
                     ORDER BY reactions.created_at DESC''', (post_id,))
        minus_users = c.fetchall()

        conn.close()
        return render_template('post_reactions.html',
                               post_id=post_id,
                               plus_users=plus_users,
                               minus_users=minus_users)

    # === REJESTRACJA ===
    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if request.method == 'POST':
            username = request.form['username']
            password = request.form['password']
            password2 = request.form['password2']

            if password != password2:
                flash('Hasła nie są zgodne!')
                return redirect('/register')

            conn = get_db_connection()
            c = conn.cursor()
            try:
                hashed = generate_password_hash(password)
                c.execute('INSERT INTO users (username, password) VALUES (?, ?)', (username, hashed))
                conn.commit()
                flash('Konto utworzone! Możesz się zalogować.')
                return redirect('/login')
            except sqlite3.IntegrityError:
                flash('Użytkownik już istnieje!')
            finally:
                conn.close()

        return render_template('register.html')

    # === LOGOWANIE ===
    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            username = request.form['username']
            password = request.form['password']

            conn = get_db_connection()
            c = conn.cursor()
            c.execute('SELECT id, username, password FROM users WHERE username = ?', (username,))
            user = c.fetchone()
            conn.close()

            if user and check_password_hash(user[2], password):
                session['user_id'] = user[0]
                session['username'] = user[1]

                # Zapisz log logowania
                info = get_client_info(request)
                conn2 = get_db_connection()
                conn2.execute('''
                    INSERT INTO login_logs (user_id, ip_address, browser, os, device_type, user_agent_raw)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (user[0], info['ip'], info['browser'], info['os'], info['device_type'], info['raw']))
                conn2.commit()
                conn2.close()

                flash('Zalogowano pomyślnie!')
                return redirect('/')
            else:
                flash('Nieprawidłowe dane logowania!')

        return render_template('login.html')

    # === WYLOGOWANIE ===
    @app.route('/logout')
    def logout():
        session.clear()
        flash('Wylogowano!')
        return redirect('/')

    # === PUBLIKOWANIE POSTA ===
    @app.route('/post', methods=['POST'])
    def add_post():
        if 'user_id' not in session:
            flash('Musisz być zalogowany.')
            return redirect('/login')

        content = request.form.get('content', '').strip()
        if not content:
            flash('Treść nie może być pusta!')
            return redirect('/')

        encrypted_content = encrypt_text(content)

        media_file = None
        media_type = None

        if 'media' in request.files:
            file = request.files['media']
            if file and file.filename != '' and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
                file.save(save_path)
                media_file = filename
                media_type = get_media_type(filename)

        conn = get_db_connection()
        c = conn.cursor()
        c.execute(
            'INSERT INTO posts (user_id, content, media_file, media_type) VALUES (?, ?, ?, ?)',
            (session['user_id'], encrypted_content, media_file, media_type)
        )
        conn.commit()
        conn.close()

        flash('Post opublikowany!')
        return redirect('/')

    @app.route('/messages')
    def messages():
        if 'user_id' not in session:
            flash('Zaloguj się, żeby zobaczyć wiadomości.')
            return redirect('/login')

        conn = get_db_connection()
        c = conn.cursor()
        c.execute("""
            SELECT id, username
            FROM users
            WHERE id != ?
            ORDER BY username ASC
        """, (session['user_id'],))
        users = c.fetchall()
        conn.close()

        return render_template('messages.html', users=users)

    # POJEDYNCZY CZAT – /messages/<id>
    @app.route('/messages/<int:receiver_id>', methods=['GET', 'POST'])
    def chat(receiver_id):
        if 'user_id' not in session:
            flash('Musisz być zalogowany.')
            return redirect('/login')

        conn = get_db_connection()
        c = conn.cursor()

        # Pobierz nazwę odbiorcy
        c.execute('SELECT username FROM users WHERE id = ?', (receiver_id,))
        receiver = c.fetchone()
        if not receiver:
            flash('Użytkownik nie istnieje.')
            return redirect('/messages')

        receiver_name = receiver['username']
        user_id = session['user_id']

        # Unikalny pokój
        ids = sorted([user_id, receiver_id])
        room = f"chat_{ids[0]}_{ids[1]}"

        # Historia wiadomości – surowe dane
        # Historia wiadomości – z avatarem
        c.execute('''
            SELECT m.id, u.username AS sender, u.avatar, m.content, m.created_at
            FROM messages m
            JOIN users u ON m.sender_id = u.id
            WHERE (m.sender_id = ? AND m.receiver_id = ?)
               OR (m.sender_id = ? AND m.receiver_id = ?)
            ORDER BY m.created_at ASC
        ''', (user_id, receiver_id, receiver_id, user_id))

        raw_messages = c.fetchall()

        # Deszyfrowanie + przygotowanie danych
        messages = []
        for row in raw_messages:
            msg = dict(row)
            content = msg.get('content', '')
            if content and content.startswith('gAAAAAB'):
                try:
                    msg['content'] = decrypt_text(content)
                except:
                    msg['content'] = "[nie można odszyfrować]"
            else:
                msg['content'] = content or ""
            messages.append(msg)

        # Obsługa wysyłania przez formularz (dla kompatybilności)
        if request.method == 'POST':
            content = request.form.get('content', '').strip()
            if content:
                encrypted = encrypt_text(content)
                c.execute(
                    'INSERT INTO messages (sender_id, receiver_id, content) VALUES (?, ?, ?)',
                    (user_id, receiver_id, encrypted)
                )
                conn.commit()

                # Wysyłamy plain text przez socket.io
                emit('new_message', {
                    'sender': session.get('username', 'Anon'),
                    'sender_avatar': session.get('avatar'),  # ← dodaj to (trzeba mieć avatar w sesji lub pobrać)
                    'content': content,
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }, room=room)

            return redirect(url_for('chat', receiver_id=receiver_id))

        conn.close()

        return render_template('chat.html',
                              messages=messages,
                              receiver_name=receiver_name,
                              room=room)

    # ────────────────────────────────────────────────
    # SOCKET.IO HANDLERY
    # ────────────────────────────────────────────────

    @socketio.on('join_chat')
    def on_join(data):
        room = data.get('room')
        if room:
            join_room(room)
            emit('status', {
                'msg': f"{session.get('username', 'Ktoś')} dołączył do rozmowy"
            }, room=room)

    @socketio.on('leave_chat')
    def on_leave(data):
        room = data.get('room')
        if room:
            leave_room(room)
            emit('status', {
                'msg': f"{session.get('username', 'Ktoś')} opuścił rozmowę"
            }, room=room)

    @socketio.on('send_message')
    def handle_message(data):
        room = data.get('room')
        content = data.get('content', '').strip()

        if not room or not content:
            return

        user_id = session.get('user_id')
        if not user_id:
            return

        try:
            _, id1, id2 = room.split('_')
            receiver_id = int(id1) if int(id1) != user_id else int(id2)
        except:
            return

        conn = get_db_connection()
        c = conn.cursor()
        encrypted = encrypt_text(content)
        c.execute(
            'INSERT INTO messages (sender_id, receiver_id, content) VALUES (?, ?, ?)',
            (user_id, receiver_id, encrypted)
        )
        conn.commit()
        conn.close()

        emit('new_message', {
            'sender': session.get('username', 'Anon'),
            'content': content,           # plain text
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }, room=room)

    # @app.route('/api/search-users')
    # def api_search_users():
    #     if 'user_id' not in session:
    #         return jsonify([])
    #
    #     query = request.args.get('q', '').strip()
    #     if not query:
    #         return jsonify([])
    #
    #     conn = get_db_connection()
    #     c = conn.cursor()
    #     c.execute('SELECT id, username, avatar FROM users WHERE username LIKE ? AND id != ? LIMIT 20',
    #             (f'%{query}%', session['user_id']))
    #     users = c.fetchall()
    #     conn.close()
    #
    #     result = [{'id': u['id'], 'username': u['username'], 'avatar': u['avatar']} for u in users]
    #     return jsonify(result)

    # === PROFIL ===
    @app.route('/profile/<username>')
    def profile(username):
        try:
            conn = get_db_connection()
            c = conn.cursor()
            c.execute('''SELECT id, username, created_at, avatar, banner, banner_style, bio, profile_background
                        FROM users WHERE username = ?''', (username,))
            user_row = c.fetchone()
            if not user_row:
                flash('Użytkownik nie istnieje!')
                conn.close()
                return redirect('/')

            user = dict(user_row)
            user['bio'] = decrypt_text(user['bio'])

            c.execute('''SELECT posts.id, posts.content, posts.created_at, posts.media_file, posts.media_type,
                        users.avatar, users.username
                        FROM posts JOIN users ON posts.user_id = users.id
                        WHERE users.username = ?
                        ORDER BY posts.created_at DESC
                        LIMIT 15''', (username,))
            raw_posts = c.fetchall()

            posts = []
            for row in raw_posts:
                post = dict(row)
                post['content'] = decrypt_text(post['content'])
                post['content'] = process_content(post['content'])
                plus_count, minus_count, user_reaction = get_post_reactions(post['id'], session.get('user_id'))
                post['plus_count'] = plus_count
                post['minus_count'] = minus_count
                post['user_reaction'] = user_reaction
                post['is_owner'] = session.get('username') == post['username']       # <- dodaj
                post['comment_count'] = get_comment_count(post['id'])                 # <- dodaj
                posts.append(post)

            post_count = len(posts)
            conn.close()
            return render_template('profile.html', user=user, posts=posts, post_count=post_count)
        except Exception as e:
            print(f"BŁĄD W PROFILE {username}: {e}")
            import traceback
            traceback.print_exc()
            flash('Błąd serwera – spróbuj później')
            return redirect('/')

    @app.route('/profile/<username>/load-more-posts')
    def load_more_profile_posts(username):
        try:
            offset = int(request.args.get('offset', 0))
            limit = 15

            conn = get_db_connection()
            c = conn.cursor()

            c.execute('''SELECT posts.id, users.username, posts.content, posts.created_at,
                                posts.media_file, posts.media_type, users.avatar
                        FROM posts
                        JOIN users ON posts.user_id = users.id
                        WHERE users.username = ?
                        ORDER BY posts.created_at DESC
                        LIMIT ? OFFSET ?''', (username, limit, offset))

            raw_posts = c.fetchall()
            current_user = session.get('username')

            posts_list = []
            for row in raw_posts:
                decrypted = decrypt_text(row['content'])
                processed = process_content(decrypted)
                plus_count, minus_count, user_reaction = get_post_reactions(row['id'], session.get('user_id'))

                posts_list.append({
                    'id': row['id'],
                    'username': row['username'],
                    'content': processed,
                    'created_at': row['created_at'],
                    'media_file': row['media_file'],
                    'media_type': row['media_type'],
                    'avatar': row['avatar'],
                    'plus_count': plus_count,
                    'minus_count': minus_count,
                    'user_reaction': user_reaction,
                    'is_owner': row['username'] == current_user,
                    'comment_count': get_comment_count(row['id']),
                })

            conn.close()

            return jsonify({
                'posts': posts_list,
                'has_more': len(posts_list) == limit
            })

        except Exception as e:
            print(f"[LOAD MORE PROFILE] BŁĄD: {e}")
            import traceback
            traceback.print_exc()
            return jsonify({'error': str(e), 'posts': [], 'has_more': False}), 500

    # === WYSZUKIWARKA ===
    @app.route('/search')
    def search():
        query = request.args.get('q', '').strip()
        if not query:
            return redirect('/')

        conn = get_db_connection()
        c = conn.cursor()

        c.execute('SELECT id, username, avatar FROM users WHERE username LIKE ? LIMIT 10',
                (f'%{query}%',))
        users = c.fetchall()

        # Pobierz wszystkie posty, odszyfruj, filtruj w Pythonie
        c.execute('''SELECT posts.id, users.username, posts.content, posts.created_at,
                            posts.media_file, posts.media_type, users.avatar
                    FROM posts JOIN users ON posts.user_id = users.id
                    ORDER BY posts.created_at DESC''')
        raw_posts = c.fetchall()
        conn.close()

        query_lower = query.lower()
        posts = []
        for row in raw_posts:
            decrypted = decrypt_text(row['content'])
            if query_lower in decrypted.lower():
                post = dict(row)
                post['content'] = process_content(decrypted)
                post['is_owner'] = session.get('username') == row['username']
                post['comment_count'] = get_comment_count(row['id'])
                plus_count, minus_count, user_reaction = get_post_reactions(row['id'], session.get('user_id'))
                post['plus_count'] = plus_count
                post['minus_count'] = minus_count
                post['user_reaction'] = user_reaction
                posts.append(post)
                if len(posts) >= 20:
                    break

        return render_template('search.html', query=query, users=users, posts=posts)

    # === USTAWIENIA ===
    @app.route('/settings', methods=['GET', 'POST'])
    def settings():
        if 'user_id' not in session:
            return redirect('/login')

        conn = get_db_connection()
        c = conn.cursor()

        # Obsługa zapisu ustawień (POST)
        if request.method == 'POST':
            mobile_nav = 1 if request.form.get('mobile_nav') == 'on' else 0

            c.execute("""
                UPDATE users
                SET mobile_nav = ?
                WHERE id = ?
            """, (mobile_nav, session['user_id']))

            conn.commit()

            # Aktualizujemy sesję od razu, żeby navbar się zmienił bez wylogowywania
            session['mobile_nav'] = mobile_nav

            flash("Ustawienia nawigacji zapisane!", "success")

        # Pobieramy aktualne dane użytkownika (do wyświetlenia checkboxa)
        c.execute("SELECT mobile_nav FROM users WHERE id = ?", (session['user_id'],))
        user_data = c.fetchone()

        conn.close()

        # Dla bezpieczeństwa – jeśli coś poszło nie tak
        mobile_nav_value = user_data['mobile_nav'] if user_data else 0

        return render_template(
            'settings.html',
            mobile_nav=mobile_nav_value   # przekazujemy tylko to co potrzebne
        )

    @app.route('/settings/change-password', methods=['POST'])
    def change_password():
        if not session.get('user_id'):
            return redirect('/login')

        old_password = request.form['old_password']
        new_password = request.form['new_password']
        new_password2 = request.form['new_password2']

        if new_password != new_password2:
            flash('Nowe hasła nie są zgodne!')
            return redirect('/settings')

        conn = get_db_connection()
        c = conn.cursor()
        c.execute('SELECT password FROM users WHERE id = ?', (session['user_id'],))
        user = c.fetchone()

        if not user or not check_password_hash(user[0], old_password):
            flash('Stare hasło jest nieprawidłowe!')
            conn.close()
            return redirect('/settings')

        hashed = generate_password_hash(new_password)
        c.execute('UPDATE users SET password = ? WHERE id = ?', (hashed, session['user_id']))
        conn.commit()
        conn.close()

        flash('Hasło zostało zmienione!')
        return redirect('/settings')

    @app.route('/settings/delete-account', methods=['POST'])
    def delete_account():
        if not session.get('user_id'):
            return redirect('/login')

        user_id = session['user_id']
        conn = get_db_connection()
        c = conn.cursor()

        # Najpierw dzieci, potem rodzice
        c.execute('DELETE FROM reactions WHERE user_id = ?', (user_id,))
        c.execute('DELETE FROM comments WHERE user_id = ?', (user_id,))
        c.execute('''
            DELETE FROM reactions
            WHERE post_id IN (SELECT id FROM posts WHERE user_id = ?)
        ''', (user_id,))
        c.execute('''
            DELETE FROM comments
            WHERE post_id IN (SELECT id FROM posts WHERE user_id = ?)
        ''', (user_id,))
        c.execute('DELETE FROM posts WHERE user_id = ?', (user_id,))
        c.execute('DELETE FROM messages WHERE sender_id = ? OR receiver_id = ?', (user_id, user_id))
        c.execute('DELETE FROM login_logs WHERE user_id = ?', (user_id,))
        c.execute('DELETE FROM users WHERE id = ?', (user_id,))

        conn.commit()
        conn.close()

        session.clear()
        flash('Konto zostało usunięte.')
        return redirect('/')

    @app.route('/settings/edit-profile', methods=['GET', 'POST'])
    def edit_profile():
        if 'user_id' not in session:
            return redirect('/login')

        conn = get_db_connection()
        c = conn.cursor()

        # Pobieramy aktualne dane
        c.execute('''SELECT avatar, banner, banner_style, bio, profile_background
                    FROM users WHERE id = ?''', (session['user_id'],))
        user_row = c.fetchone()
        if not user_row:
            flash('Błąd profilu!')
            conn.close()
            return redirect('/')

        user_data = dict(user_row)
        user_data['bio'] = decrypt_text(user_data['bio'])  # deszyfrowanie przy GET

        if request.method == 'POST':
            # Bio – szyfrujemy
            bio = request.form.get('bio', '').strip()
            encrypted_bio = encrypt_text(bio) if bio else None

            # Avatar
            avatar = user_data['avatar']
            if 'avatar' in request.files:
                file = request.files['avatar']
                if file and file.filename != '' and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                    avatar = filename

            # Baner
            banner = user_data['banner']
            if 'banner' in request.files:
                file = request.files['banner']
                if file and file.filename != '' and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                    banner = filename

            banner_style = request.form.get('banner_style', 'cover')

            # Tło profilu (pełnoekranowe)
            profile_background = user_data['profile_background']
            if 'background' in request.files:
                file = request.files['background']
                if file and file.filename != '' and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                    profile_background = filename

            # Update w bazie
            c.execute('''UPDATE users SET
                        avatar = ?, banner = ?, banner_style = ?, bio = ?, profile_background = ?
                        WHERE id = ?''',
                    (avatar, banner, banner_style, encrypted_bio, profile_background, session['user_id']))
            conn.commit()
            flash('Profil zaktualizowany!')
            conn.close()
            return redirect(f'/profile/{session["username"]}')

        conn.close()
        return render_template('edit_profile.html', user_data=user_data)

    # === PRZYKŁADOWY ENDPOINT PRZEKIEROWUJĄCY DO HTML ===
    @app.route('/about')
    def about():
        return render_template('about.html',
                               title='O nas',
                               version='1.0.0')

    @app.route('/mate/bro/rascal')
    def rascal():
        return render_template('rascal.html',
                               title='O nas',
                               version='1.0.0')
    @app.route('/credits')
    def credits():
        return render_template('credits.html')

    @app.route('/download')
    def download():
        return render_template('download.html',
                               title='Wydania Plusa',
                               version='1.0.0')

    @app.route('/games')
    def games_library():
        """Główna strona biblioteki gier"""
        if not session.get('user_id'):
            flash('Musisz być zalogowany, aby grać w gry!', 'error')
            return redirect('/login')

        # Lista gier – możesz to potem zautomatyzować (skanowanie folderu)
        # Miniaturki są w wymiarach 460 x 215 lub 510 x 380 px tempy chuju >:(
        games = [
            {
                'slug': 'reflex',
                'title': 'Test Refleksu 2.0',
                'description': 'Sprawdź swój refleks – klikaj w cele jak najszybciej!',
                'author': 'Menfik',
                'thumbnail': 'game-thumbnails/reflex.png'  # potem zmienisz na prawdziwą miniaturkę
            },
            {
                'slug': 'bomboclat4',
                'title': 'Labyrinth',
                'description': '"Prosta" gra labiryntowa <3',
                'author': 'Kapi',
                'thumbnail': 'game-thumbnails/labyrinth.png'
            }
        ]

        return render_template('games.html', games=games)

    # Obsługa indywidualnych gier – statyczne pliki z folderu stuff/games/
    @app.route('/games/<path:filename>')
    def serve_game(filename):
        """Serwuje pliki gier z folderu stuff/games/"""
        return send_from_directory(os.path.join(app.template_folder, 'games'), filename)


    @app.errorhandler(404)
    def page_not_found(e):
        """
        Renderuje własny szablon 404.
        """
        # optionalnie możesz zalogować nieistniejące URL‑e
        # app.logger.warning(f"404 – {request.method} {request.path}")
        return render_template("404.html", requested_path=request.path), 404

    @app.route('/admin', methods=['GET'])
    def admin_panel():
        if 'username' not in session or session['username'] not in ['Kapi', 'Igi1']:
            flash('Brak dostępu do panelu administratora!')
            return redirect('/')
        return render_template('admin.html')


    # === ADMIN: USUŃ UŻYTKOWNIKA ===
    @app.route('/admin/delete-user', methods=['POST'])
    def admin_delete_user():
        if 'username' not in session or session['username'] not in ['Kapi', 'Igi1']:
            flash('Brak dostępu do panelu administratora!')
            return redirect('/')

        user_id = request.form.get('user_id')
        if not user_id:
            flash('Nie podano ID użytkownika!')
            return redirect('/admin')

        conn = get_db_connection()
        c = conn.cursor()

        # Najpierw strzelać w dzieci a POTEM w rodziców

        # Usuń reakcje od użytkownika 1
        c.execute('DELETE FROM reactions WHERE user_id = ?', (user_id,))
        # Usuń komentarze od użytkownika 2
        c.execute('DELETE FROM comments WHERE user_id = ?', (user_id,))
        # Usuń reakcje i komentarze pod postami użytkownika 3
        c.execute('''
            DELETE FROM reactions
            WHERE post_id IN (SELECT id FROM posts WHERE user_id = ?)
        ''', (user_id,))

        c.execute('''
            DELETE FROM comments
            WHERE post_id IN (SELECT id FROM posts WHERE user_id = ?)
        ''', (user_id,))
        # Usuń posty użytkownika 4
        c.execute('DELETE FROM posts WHERE user_id = ?', (user_id,))
        # Usuń wiadomości użytkownika 5
        c.execute('DELETE FROM messages WHERE sender_id = ? OR receiver_id = ?', (user_id, user_id))
        # Usuń logi użytkownika 6
        c.execute('DELETE FROM login_logs WHERE user_id = ?', (user_id,))
        # Usuń użytkownika 7
        c.execute('DELETE FROM users WHERE id = ?', (user_id,))

        conn.commit()
        conn.close()

        flash(f'Użytkownik o ID {user_id} został usunięty!')
        return redirect('/admin')


    # === ADMIN: USUŃ POST ===
    @app.route('/admin/delete-post', methods=['POST'])
    def admin_delete_post():
        if 'username' not in session or session['username'] not in ['Kapi', 'Igi1']:
            flash('Brak dostępu do panelu administratora!')
            return redirect('/')

        post_id = request.form.get('post_id')
        if not post_id:
            flash('Nie podano ID posta!')
            return redirect('/admin')

        conn = get_db_connection()
        c = conn.cursor()

        # Usuń reakcje powiązane z postem
        c.execute('DELETE FROM reactions WHERE post_id = ?', (post_id,))
        # Usuń komentarze powiązane z postem
        c.execute('DELETE FROM comments WHERE post_id = ?', (post_id,))
        # Usuń post
        c.execute('DELETE FROM posts WHERE id = ?', (post_id,))

        conn.commit()
        conn.close()

        flash(f'Post o ID {post_id} został usunięty!')
        return redirect('/admin')


    # === ADMIN: RESET HASŁA UŻYTKOWNIKA ===
    @app.route('/admin/reset-password', methods=['POST'])
    def admin_reset_password():
        if 'username' not in session or session['username'] not in ['Kapi', 'Igi1']:
            flash('Brak dostępu do panelu administratora!')
            return redirect('/')

        user_id = request.form.get('user_id')
        new_password = request.form.get('new_password')

        if not user_id or not new_password:
            flash('Nie podano ID użytkownika lub nowego hasła!')
            return redirect('/admin')

        conn = get_db_connection()
        c = conn.cursor()
        from werkzeug.security import generate_password_hash
        hashed = generate_password_hash(new_password)
        c.execute('UPDATE users SET password = ? WHERE id = ?', (hashed, user_id))
        conn.commit()
        conn.close()

        flash(f'Hasło użytkownika o ID {user_id} zostało zresetowane!')
        return redirect('/admin')

    # wersja dla admina – linki do profilu
    @app.route('/admin/all-users')
    @app.route('/admin/all-users/<sort>')
    def admin_all_users(sort='username'):
        if 'username' not in session or session['username'] not in ['Kapi', 'Igi1']:
            flash('Brak dostępu.')
            return redirect('/')

        conn = get_db_connection()
        c = conn.cursor()

        # walidacja sortowania
        if sort not in ['username', 'id']:
            sort = 'username'

        order_by = 'username ASC' if sort == 'username' else 'id ASC'

        c.execute(f"""
            SELECT id, username
            FROM users
            ORDER BY {order_by}
        """)
        users = c.fetchall()
        conn.close()

        return render_template('all-users.html',
                            users=users,
                            mode='admin',
                            current_sort=sort)
    @app.route('/debug')
    def debug_menu():
        return render_template('debug.html')

    @app.route('/debug/session')
    def debug_session():
        info = get_client_info(request)
        session_data = dict(session)
        session_data.update(info)
        return render_template('debug_session.html', session_data=session_data)

    @app.route('/debug/env')
    def debug_env():
        is_via_funnel = 'X-Forwarded-For' in request.headers
        uptime = datetime.now() - app.start_time
        data = {
            'Python': sys.version.split()[0],
            'Flask': flask.__version__,
            'Debug mode': app.debug,
            'Uptime': str(uptime).split('.')[0],
            'Prawdopodobnie przez Funnel/proxy': is_via_funnel,
        }
        return render_template('debug_table.html', title='Środowisko', data=data)

    @app.route('/debug/stats')
    def debug_stats():
        conn = get_db_connection()
        c = conn.cursor()
        tables = ['users', 'posts', 'reactions', 'messages', 'comments', 'login_logs']
        counts = {}
        for t in tables:
            try:
                c.execute(f'SELECT COUNT(*) FROM {t}')
                counts[t] = c.fetchone()[0]
            except sqlite3.OperationalError:
                counts[t] = 'brak tabeli'
        conn.close()

        db_size = os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0
        upload_size = sum(
            os.path.getsize(os.path.join(dp, f))
            for dp, _, files in os.walk(app.config['UPLOAD_FOLDER'])
            for f in files
        )

        data = {**counts,
                'Rozmiar bazy (MB)': round(db_size / 1024 / 1024, 2),
                'Rozmiar uploads (MB)': round(upload_size / 1024 / 1024, 2)}
        return render_template('debug_table.html', title='Statystyki bazy', data=data)  # <- zmienione

    @app.route('/debug/requests')
    def debug_requests():
        columns = ['method', 'path', 'time', 'ip']
        return render_template('debug_list.html', title='Ostatnie requesty', columns=columns, rows=list(app.request_log))

    @app.route('/debug/headers')
    def debug_headers():
        return render_template('debug_table.html', title='Nagłówki requestu', data=dict(request.headers))

    @app.route('/debug/login-logs')
    def debug_login_logs():
        conn = get_db_connection()
        c = conn.cursor()
        c.execute('''SELECT login_logs.*, users.username FROM login_logs
                    JOIN users ON login_logs.user_id = users.id
                    ORDER BY login_logs.created_at DESC LIMIT 20''')
        raw_logs = c.fetchall()
        conn.close()

        columns = ['username', 'ip_address', 'browser', 'os', 'device_type', 'created_at']
        rows = [dict(row) for row in raw_logs]
        return render_template('debug_list.html', title='Historia logowań', columns=columns, rows=rows)

    @app.route('/debug/crypto-test', methods=['GET', 'POST'])
    def debug_crypto_test():
        result = None
        if request.method == 'POST':
            text = request.form.get('text', '')
            encrypted = encrypt_text(text)
            decrypted = decrypt_text(encrypted)
            result = {'original': text, 'encrypted': encrypted, 'decrypted': decrypted, 'match': text == decrypted}
        return render_template('debug_crypto_test.html', result=result)
