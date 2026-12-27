from flask import (
    Blueprint, flash, g, redirect, render_template, request, url_for
)
from werkzeug.exceptions import abort

from flask_app.db import get_db
from flask_app.auth import login_required

bp = Blueprint('blog', __name__)

def validate_title(title):
    if not title.strip():
        return 'Title is required.'
    if len(title) > 100:
        return 'Title must be 100 characters or fewer.'
    return None

@bp.route('/')
def index():
    per_page = 8
    # Reading page from the URL lets visitors bookmark a page 
    # or return to it with their browser’s Back button
    try:
        page = int(request.args.get('page', '1'))
    except ValueError:
        abort(404)

    db = get_db()
    total_posts = db.execute(
        'SELECT COUNT(*) FROM post p JOIN user u ON p.author_id = u.id'
    ).fetchone()[0]
    total_pages = max(1, (total_posts + per_page - 1) // per_page)
    
    if not 1 <= page <= total_pages:
        abort(404)

    # fetch at most 8 posts per request
    posts = db.execute(
        'SELECT p.id, title, body, created, author_id, username'
        ' FROM post p JOIN user u ON p.author_id = u.id'
        ' ORDER BY created DESC, p.id DESC'
        ' LIMIT ? OFFSET ?',
        (per_page, (page - 1) * per_page)
    ).fetchall()
    
    return render_template(
        'blog/index.html', posts=posts, page=page, total_pages=total_pages
    )

@bp.route('/create', methods=('GET', 'POST'))
@login_required
def create():
    if request.method == 'POST':
        title = request.form['title']
        body = request.form['body']
        error = validate_title(title)

        if error is not None:
            flash(error)
        else:
            db = get_db()
            db.execute(
                'INSERT INTO post (title, body, author_id)'
                ' VALUES (?, ?, ?)',
                (title, body, g.user['id'])
            )
            db.commit()
            return redirect(url_for('blog.index'))

    return render_template('blog/create.html')

def get_post(id, check_author = True):
    post = get_db().execute(
        'SELECT p.id, title, body, created, author_id, username'
        ' FROM post p JOIN user u ON p.author_id = u.id'
        ' WHERE p.id = ?',
        (id,)
    ).fetchone()

    if post is None:
        # abort() will raise a special exception that returns an HTTP status code
        abort(404, f"Post id {id} doesn't exist.") # 404 Not Found

    if check_author and post['author_id'] != g.user['id']:
        abort(403) # 403 Forbidden.

    return post

@bp.route('/<int:id>/detail')
def detail(id):
    post = get_post(id, check_author=False)
    return render_template('blog/detail.html', post=post)

@bp.route('/<int:id>/update', methods=('GET', 'POST'))
@login_required
def update(id):
    post = get_post(id)

    if request.method == 'POST':
        title = request.form['title']
        body = request.form['body']
        error = validate_title(title)

        if error is not None:
            flash(error)
        else:
            db = get_db()
            db.execute(
                'UPDATE post SET title = ?, body = ?'
                ' WHERE id = ?',
                (title, body, id)
            )
            db.commit()
            return redirect(url_for('blog.detail', id=id))

    return render_template('blog/update.html', post=post)

@bp.route('/<int:id>/delete', methods=('POST',))
@login_required
def delete(id):
    get_post(id)
    db = get_db()
    db.execute('DELETE FROM post WHERE id = ?', (id,))
    db.commit()
    return redirect(url_for('blog.index'))
