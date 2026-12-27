from datetime import datetime
from secrets import compare_digest, token_urlsafe

from flask import (
    Blueprint, abort, current_app, flash, g, redirect, render_template,
    request, session, url_for
)

from flask_app.db import get_db

bp = Blueprint('admin', __name__, url_prefix='/database')


# @bp.before_app_request takes effect for all requests across the entire application
# @bp.before_request only takes effect for requests handled by current blueprint
@bp.before_request
def check_admin():
    if g.user is None:
        return redirect(url_for('auth.login'))

    admin_username = current_app.config.get('ADMIN_USERNAME')
    if not admin_username or g.user['username'] != admin_username:
        abort(403)

    if request.method == 'POST':
        expected = session.get('admin_form_token')
        submitted = request.form.get('token', '')
        if not expected or not compare_digest(expected.encode(), submitted.encode()):
            abort(400)


@bp.route('')
def database():
    db = get_db()
    posts = db.execute(
        'SELECT p.id, p.created, p.author_id, u.username AS author_name,'
        ' substr(p.title, 1, 25) AS title, substr(p.body, 1, 25) AS body'
        ' FROM post p LEFT JOIN user u ON u.id = p.author_id'
        ' ORDER BY p.id'
    ).fetchall()

    users = db.execute(
        'SELECT id, username FROM user ORDER BY (id = ?) DESC, id',
        (g.user['id'],)
    ).fetchall()

    if 'admin_form_token' not in session:
        session['admin_form_token'] = token_urlsafe(32)

    return render_template(
        'admin/database.html', posts=posts, users=users,
        token=session['admin_form_token']
    )


@bp.route('/posts/<int:id>/created', methods=('POST',))
def update_created(id):
    value = request.form.get('created', '')
    try:
        # parse the string into a datetime object
        timestamp = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
    except ValueError:
        timestamp = None

    if timestamp is None or timestamp.isoformat(' ') != value: # round-trip check
        flash('Enter a valid timestamp in YYYY-MM-DD HH:MM:SS format.')
        return redirect(url_for('admin.database'))

    with get_db() as db:
        result = db.execute('UPDATE post SET created = ? WHERE id = ?', (value, id))
        if result.rowcount == 0:
            abort(404)

    return redirect(url_for('admin.database'))


@bp.route('/posts/<int:id>/delete', methods=('POST',))
def delete_post(id):
    with get_db() as db:
        result = db.execute('DELETE FROM post WHERE id = ?', (id,))
        if result.rowcount == 0:
            abort(404)

    return redirect(url_for('admin.database'))


@bp.route('/users/<int:id>/delete', methods=('POST',))
def delete_user(id):
    if id == g.user['id']:
        abort(403)

    with get_db() as db:
        result = db.execute(
            'DELETE FROM user WHERE id = ?'
            ' AND NOT EXISTS (SELECT 1 FROM post WHERE author_id = user.id)',
            (id,)
        )
        if result.rowcount == 0:
            if db.execute('SELECT id FROM user WHERE id = ?', (id,)).fetchone() is None:
                abort(404)
            flash("Delete this user's posts first.")

    return redirect(url_for('admin.database'))
