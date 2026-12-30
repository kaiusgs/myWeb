from flask import (
    Blueprint, flash, g, redirect, render_template, request, session, url_for
)
from markupsafe import Markup
from werkzeug.exceptions import abort

from flask_app.db import get_db
from flask_app.auth import login_required
from flask_app.images import (
    IMAGE_PLACEHOLDER, check_post_images_for_save, markdown, get_markdown_source,
    uploaded_images,
)

bp = Blueprint('blog', __name__)

# add some styling
markdown.core.ruler.push(
    'bootstrap_blocks', 
    lambda state, classes={
        'blockquote_open': 'ms-3 border-start border-3 ps-3', 
        'table_open': 'table table-bordered', 
        'fence': 'text-black', 
        'code_block': 'text-black'
    }: [token.attrJoin('class', classes[token.type]) 
        for token in state.tokens if token.type in classes]
)
# make wide tables independently horizontally scrollable 
markdown.renderer.rules.update(
    table_open=lambda *args: '<div class="table-responsive">\n' 
        + markdown.renderer.renderToken(*args),
    table_close=lambda *args: markdown.renderer.renderToken(*args) + '</div>\n',
)

def validate_title(title):
    if not title.strip():
        return 'Title is required.'
    if len(title) > 100:
        return 'Title must be 100 characters or fewer.'
    return None

@bp.route('/')
def index():
    per_page = 6

    # Reading page from the URL lets visitors bookmark a page 
    # or return to it with their browser’s Back button
    try:
        page = int(request.args.get('page', '1'))
    except ValueError:
        abort(404)

    post_source = ' FROM post p JOIN user u ON p.author_id = u.id'
    params = ()
    my_posts_only = g.user is not None and session.get('my_posts_only', False)
    if my_posts_only:
        post_source += ' WHERE p.author_id = ?'
        params = (g.user['id'],)

    db = get_db()
    total_posts = db.execute(
        'SELECT COUNT(*)' + post_source, params
    ).fetchone()[0]
    total_pages = max(1, (total_posts + per_page - 1) // per_page)
    
    if not 1 <= page <= total_pages:
        abort(404)

    # fetch at most per_page posts per request
    posts = db.execute(
        'SELECT p.id, title, body, created, author_id, username'
        + post_source
        + ' ORDER BY created DESC, p.id DESC LIMIT ? OFFSET ?',
        (*params, per_page, (page - 1) * per_page)
    ).fetchall()
    
    return render_template(
        'blog/index.html', posts=posts, page=page, total_pages=total_pages,
        my_posts_only=my_posts_only
    )

@bp.route('/post-filter', methods=('POST',))
@login_required
def set_post_filter():
    session['my_posts_only'] = request.form.get('scope') == 'mine'
    return redirect(url_for('blog.index'))

@bp.route('/create', methods=('GET', 'POST'))
@login_required
def create():
    if request.method == 'POST':
        title = request.form['title']
        body = request.form['body']
        error = validate_title(title) or check_post_images_for_save(body)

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

def get_return_page():
    return max(1, request.args.get('return_page', 1, type=int))

@bp.route('/<int:id>/detail')
def detail(id):
    post = get_post(id, check_author=False)
    body = post['body']

    markdown_html = None
    body_parts = ()

    markdown_source = get_markdown_source(body)
    if markdown_source is not None:
        # parse the markdown text
        markdown_parse_env = {}
        tokens = markdown.parse(markdown_source, markdown_parse_env)

        # select image elements and update the url
        for image in uploaded_images(tokens):
            filename = image.attrs['src']
            image.attrSet('src', url_for('images.file', filename=filename))
            image.attrJoin('class', 'd-block img-fluid mx-auto py-3')

        # render html
        markdown_html = Markup(markdown.renderer.render(tokens, markdown.options, markdown_parse_env))
    else:
        body_parts = IMAGE_PLACEHOLDER.split(body)

    return render_template(
        'blog/detail.html', post=post, return_page=get_return_page(),
        markdown_html=markdown_html, body_parts=body_parts
    )

@bp.route('/<int:id>/update', methods=('GET', 'POST'))
@login_required
def update(id):
    post = get_post(id)
    return_page = get_return_page()

    if request.method == 'POST':
        title = request.form['title']
        body = request.form['body']
        error = validate_title(title) or check_post_images_for_save(body)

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
            return redirect(url_for('blog.detail', id=id, return_page=return_page))

    return render_template('blog/update.html', post=post, return_page=return_page)

@bp.route('/<int:id>/delete', methods=('POST',))
@login_required
def delete(id):
    get_post(id)
    db = get_db()
    db.execute('DELETE FROM post WHERE id = ?', (id,))
    db.commit()
    return redirect(url_for('blog.index'))
