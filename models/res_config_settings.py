# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Same legacy config_parameter keys carddecks_ai used, so the
    # token/repo already configured keep their values.
    carddecks_images_github_token = fields.Char(
        string='GitHub Token (relationalgames_images)',
        config_parameter='carddecks_ai.github_token')
    carddecks_images_github_images_repo = fields.Char(
        string='GitHub Images Repo',
        default='diogocsc/relationalgames_images',
        config_parameter='carddecks_ai.github_images_repo')
    carddecks_images_max_uploads_per_user = fields.Integer(
        string='Max Image Uploads per User (0 = unlimited)',
        default=200,
        config_parameter='carddecks_images.max_uploads_per_user')
    carddecks_images_repo_size_alert_gb = fields.Float(
        string='Repo Size Alert (GB, 0 = off)',
        default=4.0,
        config_parameter='carddecks_images.repo_size_alert_gb',
        help='Daily check of the GitHub images repo size. When it '
             'reaches this many GB, an email alert is sent (at most '
             'once every 7 days while above the limit). GitHub '
             'recommends keeping repos under 5 GB.')
    carddecks_images_repo_size_alert_email = fields.Char(
        string='Repo Size Alert Email',
        config_parameter='carddecks_images.repo_size_alert_email',
        help='Where the repo size alert goes. Leave empty to email '
             'the system administrators.')

    def action_check_repo_size(self):
        self.ensure_one()
        # Save first so the check uses the values on screen.
        self.set_values()
        result = self.env['carddecks.images.github'].sudo(
        ).check_repo_size(force=True)
        if result is None:
            raise UserError(_(
                'Could not read the repo size from GitHub. Check '
                'the token/repo above and the server log.'))
        size_gb, threshold_gb, emailed = result
        message = _('Images repo size: %.2f GB (alert at %.2f GB).') % (
            size_gb, threshold_gb)
        if emailed:
            message += ' ' + _('Alert email sent.')
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': _('GitHub Images Repo'),
                       'message': message, 'sticky': True},
        }
