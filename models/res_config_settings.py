# -*- coding: utf-8 -*-
from odoo import fields, models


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
