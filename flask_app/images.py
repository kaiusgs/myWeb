import re
import time
from difflib import unified_diff
from io import BytesIO
from pathlib import Path
from secrets import token_hex

import click
from flask import Blueprint, abort, current_app, g, request, send_from_directory
from flask.cli import with_appcontext
from markdown_it import MarkdownIt
from PIL import Image, ImageOps
from werkzeug.exceptions import RequestEntityTooLarge

from flask_app.db import get_db


bp = Blueprint('images', __name__)

MAX_IMAGE_BYTES = 1_000_000
MAX_IMAGE_PIXELS = 16_000_000
IMAGE_FORMATS = {'jpg': 'JPEG', 'jpeg': 'JPEG', 'png': 'PNG'}

IMAGE_NAME = re.compile(r'img_[0-9a-f]{32}\.jpg')
IMAGE_PLACEHOLDER = re.compile(rf'!\[image\]\(({IMAGE_NAME.pattern})\)')
CLEANUP_AGE_SECONDS = 24 * 60 * 60

# create a markdown parser
markdown = MarkdownIt('js-default')

# check the first-line marker,
# return the marker-removed body if it has the marker,
# return None otherwise.
def get_markdown_source(body):
    lines = body.splitlines(keepends=True)
    if lines and lines[0].rstrip('\r\n') == 'MARKDOWN':
        return ''.join(lines[1:])
    return None

# select image elements, exclude other types e.g. code
def uploaded_images(tokens):
    for block in tokens:
        for token in block.children or ():
            if token.type == 'image' and IMAGE_NAME.fullmatch(token.attrs['src']):
                yield token

# get all the image filenames from body 
def referenced_images(body):
    source = get_markdown_source(body)
    if source is None:
        return set(IMAGE_PLACEHOLDER.findall(body))

    return {
        image.attrs['src'] for image in uploaded_images(markdown.parse(source))
    }


@bp.route('/upload-image', methods=('POST',))
def upload():
    # check logged in
    if g.user is None:
        return {'error': 'Log in to upload an image.'}, 401

    # check format
    extension = request.args.get('extension', '').lower()
    expected_format = IMAGE_FORMATS.get(extension)
    if expected_format is None:
        return {'error': 'Choose a JPG, JPEG, or PNG image.'}, 400

    # check size
    request.max_content_length = MAX_IMAGE_BYTES + 1
    try:
        data = request.get_data(cache=False)
    except RequestEntityTooLarge:
        return {'error': 'The image must be 1 MB or smaller.'}, 413
    if len(data) > MAX_IMAGE_BYTES:
        return {'error': 'The image must be 1 MB or smaller.'}, 413

    output = BytesIO()
    try:
        with Image.open(BytesIO(data), formats=[expected_format]) as image:
            
            # check pixel number limit
            if image.width * image.height > MAX_IMAGE_PIXELS:
                return {'error': 'The image must be 16 megapixels or smaller.'}, 400

            # applies any rotation or flip from phone camera EXIF tag
            ImageOps.exif_transpose(image, in_place=True)

            # converts the image to four channels: red, green, blue, and alpha (opacity)
            rgba = image.convert('RGBA')
            # create a backgroud white image
            jpeg = Image.new('RGB', rgba.size, 'white')
            # pastes the uploaded image onto the white background
            jpeg.paste(rgba, mask=rgba.getchannel('A'))

            # writes the result into output as JPEG
            jpeg.save(output, format='JPEG', quality=85)

    except Image.DecompressionBombError:
        return {'error': 'The image must be 16 megapixels or smaller.'}, 400
    except (OSError, ValueError, SyntaxError):
        return {'error': 'The file could not be read as a valid image.'}, 400

    folder = Path(current_app.config['IMAGE_FOLDER'])
    folder.mkdir(parents=True, exist_ok=True)
    filename = f'img_{token_hex(16)}.jpg'
    path = folder / filename
    with path.open('xb') as destination:
        try:
            destination.write(output.getbuffer())
            destination.flush()
        except OSError:
            path.unlink(missing_ok=True)
            raise

    return {'filename': filename}, 201


@bp.route('/images/<filename>')
def file(filename):
    if not IMAGE_NAME.fullmatch(filename):
        abort(404)
    return send_from_directory(current_app.config['IMAGE_FOLDER'], filename)


def check_post_images_for_save(body):
    filenames = referenced_images(body)
    if not filenames:
        return None

    db = get_db()
    # takes SQLite’s lock
    db.execute('BEGIN IMMEDIATE')

    folder = Path(current_app.config['IMAGE_FOLDER'])
    for filename in filenames:
        if not (folder / filename).is_file():
            db.rollback() # releases the lock
            return 'An image in this post is missing. Remove its placeholder or upload it again.'
    return None


def remove_unused_images():
    folder = Path(current_app.config['IMAGE_FOLDER'])

    if not folder.exists():
        return 0

    removed = 0
    with get_db() as db:
        # takes SQLite’s write lock before scanning posts and holds it through deletion
        db.execute('BEGIN IMMEDIATE')

        referenced = set()
        for post in db.execute('SELECT body FROM post'):
            referenced.update(referenced_images(post['body']))

        cutoff = time.time() - CLEANUP_AGE_SECONDS
        for path in folder.iterdir():
            if not IMAGE_NAME.fullmatch(path.name) or path.name in referenced:
                continue
            if path.is_symlink() or not path.is_file():
                continue
            if path.stat().st_mtime <= cutoff:
                path.unlink()
                removed += 1

    return removed


@click.command('cleanup-images')
@with_appcontext  # give access to the application’s configuration and database
def cleanup_images():
    removed = remove_unused_images()
    click.echo(f'Removed {removed} unused images.')


@click.command('migrate-post-images')
@click.option('--apply', is_flag=True, help='Write the converted post bodies.')
@with_appcontext
def migrate_post_images(apply):
    """Preview or apply the image placeholder migration."""
    old_placeholder = re.compile(rf'\[image:({IMAGE_NAME.pattern})\]')

    post_count = 0
    placeholder_count = 0
    with get_db() as db:
        if apply:
            db.execute('BEGIN IMMEDIATE') # acquire lock

        rows = db.execute(
            "SELECT id, body FROM post WHERE instr(body, '[image:') > 0 ORDER BY id"
        ).fetchall()
        for row in rows:
            post_id = row['id']
            before = row['body']
            after, count = old_placeholder.subn(r'![image](\1)', before)
            if not count:
                continue

            diff = unified_diff(
                before.splitlines(),
                after.splitlines(),
                fromfile=f'Post {post_id} (before)',
                tofile=f'Post {post_id} (after)',
                n=2,
                lineterm='',
            )
            click.echo('\n'.join(diff))

            if apply:
                db.execute('UPDATE post SET body = ? WHERE id = ?', (after, post_id))

            post_count += 1
            placeholder_count += count

    action = 'Converted' if apply else 'Would convert'
    click.echo(f'{action} {placeholder_count} placeholder(s) in {post_count} post(s).')
