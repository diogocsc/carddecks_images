# -*- coding: utf-8 -*-
import hashlib
import json
import logging

from odoo import http
from odoo.http import request

from ..models.image_upload import ImageUploadError

_logger = logging.getLogger(__name__)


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
        as JSON for the deck/card editor to fill in. Validation,
        GitHub commit and DB registry live in register_upload(),
        shared with the editor forms' multipart Save fallback."""
        lang_en = (request.env.context.get('lang') or '').startswith('en')
        upload = request.httprequest.files.get('image_file')
        if not upload or not upload.filename:
            return _json(
                {'error': 'No file was sent.' if lang_en
                 else 'Nenhum ficheiro enviado.'}, status=400)
        try:
            record = request.env['carddecks.image.upload'].sudo() \
                .register_upload(upload.filename, upload.read(),
                                 user=request.env.user,
                                 lang_en=lang_en)
        except ImageUploadError as exc:
            return _json({'error': str(exc)}, status=exc.status)
        return _json({'url': record.url, 'id': record.id})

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
