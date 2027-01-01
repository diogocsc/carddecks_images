# -*- coding: utf-8 -*-
"""DB registry of user image uploads.

The file itself lives in the GitHub images repo under
users/<user_id>/<uuid>.<ext>; this record is what makes it
listable, deletable, moderatable and quota-able. Without it an
upload abandoned before saving the deck/card would be an orphan
file nobody could find again.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError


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
