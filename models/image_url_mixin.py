# -*- coding: utf-8 -*-
import base64

from odoo import models


class ImageFromURLMixin(models.AbstractModel):
    _inherit = 'carddecks.imageurl'

    def get_image_from_url(self, url):
        """Proxy URLs (/rg-images/...) are fetched from GitHub with
        the token; a plain requests.get would have no host and, once
        the repo is private, no access either."""
        url = (url or '').strip()
        if url.startswith('/rg-images/'):
            data = self.env['carddecks.images.github'].fetch(
                url[len('/rg-images/'):])
            if data:
                return base64.b64encode(data).replace(b"\n", b"")
            return b''
        return super().get_image_from_url(url)
