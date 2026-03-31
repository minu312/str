import os
import sqlite3
from functools import wraps
from flask import Flask, render_template, request, jsonify, g, redirect, url_for, session

app = Flask(__name__)
# Secret key for sessions/admin flash messages if needed later
app.secret_key = 'super_secret_dev_key'

DATABASE = 'streaming_app.db'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        cursor = db.cursor()
        
        # Create table for Movies/TV Shows
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS videos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                poster_url TEXT,
                video_url TEXT,
                type TEXT DEFAULT 'Movie', -- 'Movie' or 'TV Show'
                category TEXT DEFAULT 'Action',
                views INTEGER DEFAULT 0
            )
        ''')

        # Create table for general traffic
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS traffic (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT NOT NULL,
                views INTEGER DEFAULT 0
            )
        ''')
        
        db.commit()

        # Seed initial data if empty
        cursor.execute('SELECT COUNT(*) FROM videos')
        if cursor.fetchone()[0] == 0:
            seed_data = [
                ("The Great Adventure", "An epic journey through unknown lands.", "https://images.unsplash.com/photo-1536440136628-849c177e76a1?auto=format&fit=crop&q=80&w=800", "https://www.youtube.com/embed/dQw4w9WgXcQ", "Movie", "Action"),
                ("Space Frontiers", "Exploring the vast emptiness of space.", "https://images.unsplash.com/photo-1451187580459-43490279c0fa?auto=format&fit=crop&q=80&w=800", "", "TV Show", "Sci-Fi"),
                ("Urban Legends", "Uncovering the truth behind city myths.", "https://images.unsplash.com/photo-1509347528160-9a9e33742cdb?auto=format&fit=crop&q=80&w=800", "", "TV Show", "Drama"),
                ("Comedy Nights", "Stand-up specials and hilarious skits.", "https://images.unsplash.com/photo-1585699324541-61012ab6eb8a?auto=format&fit=crop&q=80&w=800", "", "Movie", "Comedy"),
            ]
            cursor.executemany('INSERT INTO videos (title, description, poster_url, video_url, type, category) VALUES (?, ?, ?, ?, ?, ?)', seed_data)
            db.commit()


def record_traffic(path):
    # Quick function to record page views
    db = get_db()
    cursor = db.cursor()
    cursor.execute('SELECT id FROM traffic WHERE path = ?', (path,))
    row = cursor.fetchone()
    if row:
        cursor.execute('UPDATE traffic SET views = views + 1 WHERE id = ?', (row['id'],))
    else:
        cursor.execute('INSERT INTO traffic (path, views) VALUES (?, 1)', (path,))
    db.commit()


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        if request.form['username'] != 'admin' or request.form['password'] != '4ebdMdc9mDKkJclZ':
            error = 'Invalid Credentials. Please try again.'
        else:
            session['logged_in'] = True
            return redirect(url_for('admin'))
    return render_template('login.html', error=error)

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('index'))


@app.route('/')
def index():
    record_traffic('/')
    db = get_db()
    
    # Get featured video (random or highest viewed, let's just pick ID 1 for now)
    featured = db.cursor().execute("SELECT * FROM videos ORDER BY RANDOM() LIMIT 1").fetchone()
    
    # Get all categories
    cursor = db.cursor().execute("SELECT DISTINCT category FROM videos")
    categories = [row['category'] for row in cursor.fetchall()]
    
    collection = {}
    for cat in categories:
        videos = db.cursor().execute("SELECT * FROM videos WHERE category = ?", (cat,)).fetchall()
        collection[cat] = videos
        
    return render_template('index.html', featured=featured, collection=collection)

@app.route('/watch/<int:video_id>')
def watch(video_id):
    record_traffic(f'/watch/{video_id}')
    db = get_db()
    cursor = db.cursor()
    
    video = cursor.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    if not video:
        return "Video not found", 404
        
    # Increment view count for the specific video
    cursor.execute("UPDATE videos SET views = views + 1 WHERE id = ?", (video_id,))
    db.commit()
    
    return render_template('player.html', video=video)

@app.route('/admin')
@login_required
def admin():
    record_traffic('/admin')
    db = get_db()
    
    # Get total video views
    total_views_row = db.cursor().execute("SELECT SUM(views) as total FROM videos").fetchone()
    total_views = total_views_row['total'] if total_views_row and total_views_row['total'] else 0
    
    # Get traffic data
    traffic_data = db.cursor().execute("SELECT * FROM traffic ORDER BY views DESC").fetchall()
    
    # Get all videos
    all_videos = db.cursor().execute("SELECT * FROM videos ORDER BY id DESC").fetchall()
    
    return render_template('admin.html', traffic_data=traffic_data, all_videos=all_videos, total_views=total_views)

@app.route('/api/add_video', methods=['POST'])
@login_required
def add_video():
    data = request.json
    db = get_db()
    cursor = db.cursor()
    cursor.execute('''
        INSERT INTO videos (title, description, poster_url, video_url, type, category) 
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (data.get('title'), data.get('description'), data.get('poster_url'), data.get('video_url'), data.get('type', 'Movie'), data.get('category', 'Uncategorized')))
    db.commit()
    return jsonify({"status": "success"})

@app.route('/api/delete_video/<int:video_id>', methods=['DELETE'])
@login_required
def delete_video(video_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("DELETE FROM videos WHERE id = ?", (video_id,))
    db.commit()
    return jsonify({"status": "success"})


if __name__ == '__main__':
    # Initialize DB before running
    if not os.path.exists(DATABASE):
        with app.app_context():
            get_db() # creates the file
            
    init_db()
    app.run(debug=True, port=5000)
