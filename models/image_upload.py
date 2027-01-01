# -*- coding: utf-8 -*-
"""DB registry of user image uploads.

The file itself lives in the GitHub images repo under
users/<user_id>/<uuid>.<ext>; this record is what makes it
listable, deletable, moderatable and quota-able. Without it an
upload abandoned before saving the deck/card would be an orphan
file nobody could find again.
"""
import logging
import re
import uuid

from odoo import api, fields, models
from odoo.exceptions import UserError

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


class ImageUploadError(UserError):
    """Upload refusal carrying the HTTP status for the JSON route."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class ImageUpload(models.Model):
    _name = 'carddecks.image.upload'
    _description = 'User image upload (GitHub images repo)'
    _order = 'create_date desc'

    user_id = fields.Many2one(
        'res.users', string='User', required=True, index=True,
        default=lambda self: self.env.user, ondelete='cascade')
    path = fields.Char(
        string='Repo Path', required=True, index=True,
        help='Path inside the GitHub images repository, '
             'e.g. users/12/<uuid>.jpg')
    url = fields.Char(
        string='Proxy URL', compute='_compute_url', store=True)
    original_name = fields.Char(string='Original File Name')
    size = fields.Integer(string='Size (bytes)')
    mimetype = fields.Char(string='MIME Type')
    state = fields.Selection(
        [('active', 'Active'), ('deleted', 'Deleted')],
        string='State', default='active', required=True, index=True)

    _sql_constraints = [
        ('path_unique', 'unique(path)',
         'This image path is already registered.'),
    ]

    @api.depends('path')
    def _compute_url(self):
        for rec in self:
            rec.url = '/rg-images/' + rec.path if rec.path else ''

    @api.model
    def register_upload(self, filename, data, user=None, lang_en=None):
        """Validate, commit to GitHub and register one user upload.

        Single path used by the JSON upload route AND by the deck/
        card editor forms (multipart file field on Save), so the
        cover persists and is registered even when the editor JS
        never ran or its fetch failed. Returns the registry record;
        raises ImageUploadError with a PT/EN user message.
        """
        user = user or self.env.user
        if lang_en is None:
            lang_en = (self.env.context.get('lang') or '').startswith('en')

        def fail(pt, en, status=400):
            raise ImageUploadError(en if lang_en else pt, status=status)

        if not filename or not data:
            fail('Nenhum ficheiro enviado.', 'No file was sent.')
        ext = filename.rsplit('.', 1)[-1].lower() \
            if '.' in filename else ''
        if ext not in ('jpg', 'jpeg', 'png', 'webp', 'gif', 'svg'):
            fail('Formato não suportado (usa JPG, PNG, WebP, '
                 'GIF ou SVG).',
                 'Unsupported format (use JPG, PNG, WebP, GIF '
                 'or SVG).')
        if len(data) > MAX_UPLOAD_BYTES:
            fail('Imagem demasiado grande (máx. 5 MB).',
                 'Image too large (max 5 MB).')
        if ext == 'svg':
            text = data[:65536].decode('utf-8', 'ignore')
            if '<svg' not in text.lower() or _SVG_FORBIDDEN.search(text):
                fail('SVG inválido ou com conteúdo ativo.',
                     'Invalid SVG or SVG with active content.')
        elif not any(data.startswith(m) for m in _MAGIC[ext]) or (
                ext == 'webp' and data[8:12] != b'WEBP'):
            fail('O ficheiro não parece ser uma imagem %s.'
                 % ext.upper(),
                 'The file does not look like a %s image.'
                 % ext.upper())
        # Quota (Settings -> Card Decks Images; 0 = unlimited),
        # counted on the DB registry of active uploads.
        Upload = self.sudo()
        max_uploads = int(self.env['ir.config_parameter'].sudo()
                          .get_param(
                              'carddecks_images.max_uploads_per_user',
                              '200') or 0)
        if max_uploads and Upload.search_count([
                ('user_id', '=', user.id),
                ('state', '=', 'active')]) >= max_uploads:
            fail('Atingiste o limite de %d imagens. Apaga '
                 'algumas em As Minhas Imagens.' % max_uploads,
                 'You reached the limit of %d images. Delete '
                 'some in My Images.' % max_uploads, status=403)
        service = self.env['carddecks.images.github']
        if not service.is_configured():
            fail('Upload de imagens ainda não está configurado.',
                 'Image upload is not configured yet.', status=503)
        path = 'users/%d/%s.%s' % (user.id, uuid.uuid4().hex, ext)
        try:
            service.upload_bytes(
                path, data,
                message='User %d image upload' % user.id)
        except Exception:
            _logger.exception('carddecks_images: upload failed')
            fail('Não foi possível guardar a imagem. '
                 'Tenta outra vez.',
                 'Could not save the image. Please try again.',
                 status=502)
        try:
            return Upload.create({
                'user_id': user.id,
                'path': path,
                'original_name': filename,
                'size': len(data),
                'mimetype': service.content_type(path),
            })
        except Exception:
            # Never leave an unregistered orphan in the repo.
            _logger.exception(
                'carddecks_images: registry create failed for %s',
                path)
            service.delete(path)
            fail('Não foi possível registar a imagem. '
                 'Tenta outra vez.',
                 'Could not register the image. Please try again.',
                 status=502)

    def action_delete_from_github(self):
        """Delete the file from GitHub and mark the record deleted.

        Decks/cards still pointing at the URL will simply stop
        showing the image (proxy 404); the record stays for audit.
        """
        service = self.env['carddecks.images.github']
        for rec in self:
            if rec.state == 'deleted':
                continue
            if not service.delete(rec.path):
                raise UserError(
                    'Could not delete %s from GitHub. '
                    'Check the token in Settings -> Card Decks Images.'
                    % rec.path)
            rec.state = 'deleted'
        return True
