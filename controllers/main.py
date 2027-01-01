# -*- coding: utf-8 -*-
import hashlib
import json
import logging
import re
import uuid

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
# Magic bytes per extension; SVG is text and checked separately.
_MAGIC = {
    'jpg': [b'\xff\xd8\xff'], 'jpeg': [b'\xff\xd8\xff'],
    'png': [b'\x89PNG\r\n\x1a\n'], 'gif': [b'GIF87a', b'GIF89a'],
    'webp': [b'RIFF'],
}
_SVG_FORBIDDEN = re.compile(
    r'<\s*script|javascript:|\son\w+\s*=|<\s*foreignObject',
    re.IGNORECASE)


def _json(payload, status=200):
    return request.make_response(
        json.dumps(payload), status=status,
        headers=[('Content-Type', 'application/json')])


class CardDecksImagesController(http.Controller):

    @http.route('/rg-images/<path:path>', type='http', auth='public',
                website=True, csrf=False, methods=['GET', 'HEAD'])
    def proxy_image(self, path, **kwargs):
        """Serve an image from the (possibly private) GitHub repo.

        Public by design: deck/card images of public decks are
        public. User uploads live under users/<uid>/<uuid>.<ext>,
        unguessable and never listed.
        """
        service = request.env['carddecks.images.github']
        if not service.valid_path(path):
            return request.not_found()
        data = service.fetch(path)
        if not data:
            return request.not_found()
        etag = '"%s"' % hashlib.sha256(data).hexdigest()
        headers = [
            ('Content-Type', service.content_type(path)),
            ('Cache-Control', 'public, max-age=3600'),
            ('ETag', etag),
            ('X-Content-Type-Options', 'nosniff'),
            # Uploaded SVG must never run script in our origin.
            ('Content-Security-Policy', "default-src 'none'; sandbox"),
        ]
        if request.httprequest.headers.get('If-None-Match') == etag:
            return request.make_response('', status=304, headers=headers)
        return request.make_response(data, headers=headers)

    @http.route('/my/images/upload', type='http', auth='user',
                website=True, csrf=True, methods=['POST'])
    def upload_image(self, **kwargs):
        """Registered users (Free included) upload an image into
        their own folder of the images repo; returns the proxy URL
        as JSON for the deck/card editor to fill in."""
        lang_en = (request.env.context.get('lang') or '').startswith('en')

        def fail(pt, en, status=400):
            return _json({'error': en if lang_en else pt}, status=status)

        upload = request.httprequest.files.get('image_file')
        if not upload or not upload.filename:
            return fail('Nenhum ficheiro enviado.',
                        'No file was sent.')
        ext = upload.filename.rsplit('.', 1)[-1].lower() \
            if '.' in upload.filename else ''
        service = request.env['carddecks.images.github']
        if ext not in ('jpg', 'jpeg', 'png', 'webp', 'gif', 'svg'):
            return fail('Formato não suportado (usa JPG, PNG, WebP, '
                        'GIF ou SVG).',
                        'Unsupported format (use JPG, PNG, WebP, GIF '
                        'or SVG).')
        data = upload.read()
        if not data or len(data) > MAX_UPLOAD_BYTES:
            return fail('Imagem demasiado grande (máx. 5 MB).',
                        'Image too large (max 5 MB).')
        if ext == 'svg':
            text = data[:65536].decode('utf-8', 'ignore')
            if '<svg' not in text.lower() or _SVG_FORBIDDEN.search(text):
                return fail('SVG inválido ou com conteúdo ativo.',
                            'Invalid SVG or SVG with active content.')
        elif not any(data.startswith(m) for m in _MAGIC[ext]) or (
                ext == 'webp' and data[8:12] != b'WEBP'):
            return fail('O ficheiro não parece ser uma imagem %s.'
                        % ext.upper(),
                        'The file does not look like a %s image.'
                        % ext.upper())
        # Quota (Settings -> Card Decks Images; 0 = unlimited),
        # counted on the DB registry of active uploads.
        Upload = request.env['carddecks.image.upload'].sudo()
        max_uploads = int(request.env['ir.config_parameter'].sudo()
                          .get_param(
                              'carddecks_images.max_uploads_per_user',
                              '200') or 0)
        if max_uploads and Upload.search_count([
                ('user_id', '=', request.env.user.id),
                ('state', '=', 'active')]) >= max_uploads:
            return fail('Atingiste o limite de %d imagens. Apaga '
                        'algumas em As Minhas Imagens.' % max_uploads,
                        'You reached the limit of %d images. Delete '
                        'some in My Images.' % max_uploads, status=403)
        if not service.is_configured():
            return fail('Upload de imagens ainda não está configurado.',
                        'Image upload is not configured yet.', status=503)
        path = 'users/%d/%s.%s' % (request.env.user.id,
                                   uuid.uuid4().hex, ext)
        try:
            url = service.upload_bytes(
                path, data,
                message='User %d image upload' % request.env.user.id)
        except Exception:
            _logger.exception('carddecks_images: upload failed')
            return fail('Não foi possível guardar a imagem. '
                        'Tenta outra vez.',
                        'Could not save the image. Please try again.',
                        status=502)
        # DB registry: owner/date/size, so the upload can be listed,
        # deleted, moderated and counted against the quota even if
        # the user never saves the deck/card.
        record = Upload.create({
            'user_id': request.env.user.id,
            'path': path,
            'original_name': upload.filename,
            'size': len(data),
            'mimetype': service.content_type(path),
        })
        return _json({'url': url, 'id': record.id})

    @http.route('/my/images', type='http', auth='user',
                website=True, methods=['GET'])
    def my_images(self, **kwargs):
        uploads = request.env['carddecks.image.upload'].sudo().search([
            ('user_id', '=', request.env.user.id),
            ('state', '=', 'active')])
        return request.render('carddecks_images.my_images_page', {
            'uploads': uploads,
            'lang_en': (request.env.context.get('lang') or '')
                       .startswith('en'),
        })

    @http.route('/my/images/<int:upload_id>/delete', type='http',
                auth='user', website=True, csrf=True, methods=['POST'])
    def delete_my_image(self, upload_id, **kwargs):
        # Owner only (admins use the backend menu); sudo is scoped
        # by this search, never by the id alone.
        record = request.env['carddecks.image.upload'].sudo().search([
            ('id', '=', upload_id),
            ('user_id', '=', request.env.user.id)], limit=1)
        if record:
            try:
                record.action_delete_from_github()
            except Exception:
                _logger.exception(
                    'carddecks_images: user delete failed')
        return request.redirect('/my/images')
