# -*- coding: utf-8 -*-
"""Single gateway to the GitHub images repository.

The repo (diogocsc/relationalgames_images) may be private: browsers
never talk to GitHub directly. Images are served by the public
/rg-images/<path> proxy (controllers/main.py), which fetches them
here with the configured token. Uploads (user files and AI images)
commit through here too.

Config parameters (Settings -> Card Decks Images). The legacy
carddecks_ai.* keys are read as fallback so the token already
configured in production keeps working without re-entry:
  carddecks_images.github_token / carddecks_ai.github_token
  carddecks_images.github_images_repo / carddecks_ai.github_images_repo
"""
import base64
import logging
import re

from odoo import models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {
    'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'png': 'image/png',
    'webp': 'image/webp', 'gif': 'image/gif', 'svg': 'image/svg+xml',
}
# Repo-relative path: plain segments, image extension, no dotfiles,
# no traversal. Anything else is refused by proxy and upload alike.
_PATH_RE = re.compile(
    r'^(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9._/-]*\.(?:jpg|jpeg|png|webp|gif|svg)$',
    re.IGNORECASE)


class GithubImages(models.AbstractModel):
    _name = 'carddecks.images.github'
    _description = 'GitHub images repository gateway'

    def _param(self, key, default=''):
        ICP = self.env['ir.config_parameter'].sudo()
        return (ICP.get_param('carddecks_images.' + key)
                or ICP.get_param('carddecks_ai.' + key, default))

    def repo(self):
        return self._param('github_images_repo',
                           'diogocsc/relationalgames_images')

    def _token(self):
        return self._param('github_token')

    def is_configured(self):
        return bool(self._token())

    @staticmethod
    def valid_path(path):
        return bool(path) and bool(_PATH_RE.match(path)) \
            and '//' not in path and '/.' not in path

    @staticmethod
    def content_type(path):
        ext = path.rsplit('.', 1)[-1].lower()
        return ALLOWED_EXTENSIONS.get(ext, 'application/octet-stream')

    def _headers(self, raw=False):
        headers = {'Authorization': 'Bearer ' + self._token()}
        headers['Accept'] = ('application/vnd.github.raw+json' if raw
                             else 'application/vnd.github+json')
        return headers

    def fetch(self, path):
        """Image bytes for a repo path, or None. Works public/private."""
        if not self.valid_path(path) or not self._token():
            return None
        import requests
        url = 'https://api.github.com/repos/%s/contents/%s' % (
            self.repo(), path)
        try:
            resp = requests.get(url, headers=self._headers(raw=True),
                                timeout=30)
        except Exception:
            _logger.exception('carddecks_images: fetch %s failed', path)
            return None
        if resp.status_code != 200 or not resp.content:
            _logger.warning('carddecks_images: fetch %s -> HTTP %s',
                            path, resp.status_code)
            return None
        return resp.content

    def upload(self, path, image_b64, message=None):
        """Commit image (base64 str) to the repo; return proxy URL.

        Returns '' when no token is configured (callers keep the
        binary image only, as before). Raises on GitHub errors.
        """
        if not self.valid_path(path):
            raise UserError('Invalid image path: %s' % path)
        if not self._token():
            return ''
        import requests
        url = 'https://api.github.com/repos/%s/contents/%s' % (
            self.repo(), path)
        headers = self._headers()
        sha = None
        existing = requests.get(url, headers=headers, timeout=30)
        if existing.status_code == 200:
            sha = existing.json().get('sha')
        payload = {'message': message or 'Image %s' % path,
                   'content': image_b64}
        if sha:
            payload['sha'] = sha
        resp = requests.put(url, headers=headers, json=payload,
                            timeout=60)
        resp.raise_for_status()
        return '/rg-images/' + path

    def delete(self, path):
        """Delete a file from the repo. True when gone (or already
        gone), False on error / not configured."""
        if not self.valid_path(path) or not self._token():
            return False
        import requests
        url = 'https://api.github.com/repos/%s/contents/%s' % (
            self.repo(), path)
        headers = self._headers()
        try:
            existing = requests.get(url, headers=headers, timeout=30)
            if existing.status_code == 404:
                return True
            if existing.status_code != 200:
                return False
            resp = requests.delete(url, headers=headers, timeout=60,
                                   json={'message': 'Delete %s' % path,
                                         'sha': existing.json().get('sha')})
            return resp.status_code in (200, 404)
        except Exception:
            _logger.exception('carddecks_images: delete %s failed', path)
            return False

    def upload_bytes(self, path, data, message=None):
        return self.upload(path, base64.b64encode(data).decode(),
                           message=message)

    # ---- Repo size alert -------------------------------------------
    # GitHub recommends repos stay under 5 GB (hard limit ~100 GB).
    # A daily cron emails the admin once the images repo reaches the
    # configured size (Settings -> Card Decks Images, default 4 GB),
    # at most once every 7 days while it stays above, so there is
    # time to plan a move (e.g. Cloudflare R2) before it hurts.

    def repo_size_gb(self):
        """Repo size in GB from the GitHub API, or None.

        GitHub reports `size` in KB and caches it, so the value can
        lag recent uploads; fine for a threshold alert.
        """
        if not self._token():
            return None
        import requests
        url = 'https://api.github.com/repos/%s' % self.repo()
        try:
            resp = requests.get(url, headers=self._headers(),
                                timeout=30)
        except Exception:
            _logger.exception('carddecks_images: repo size failed')
            return None
        if resp.status_code != 200:
            _logger.warning('carddecks_images: repo size -> HTTP %s',
                            resp.status_code)
            return None
        size_kb = resp.json().get('size')
        if size_kb is None:
            return None
        return size_kb / 1024.0 / 1024.0

    def _alert_recipients(self):
        ICP = self.env['ir.config_parameter'].sudo()
        email = (ICP.get_param(
            'carddecks_images.repo_size_alert_email') or '').strip()
        if email:
            return [e.strip() for e in email.split(',') if e.strip()]
        admins = self.env.ref('base.group_system').sudo().users
        return [u.email for u in admins if u.email]

    def check_repo_size(self, force=False):
        """Alert if the repo reached the configured size.

        Returns (size_gb, threshold_gb, emailed) or None when the
        size could not be read. force=True (Settings button) sends
        even inside the 7-day quiet period.
        """
        from datetime import datetime, timedelta
        ICP = self.env['ir.config_parameter'].sudo()
        try:
            threshold = float(ICP.get_param(
                'carddecks_images.repo_size_alert_gb', '4.0'))
        except (TypeError, ValueError):
            threshold = 4.0
        size_gb = self.repo_size_gb()
        if size_gb is None:
            return None
        _logger.info('carddecks_images: repo %s is %.2f GB '
                     '(alert at %.2f GB)', self.repo(), size_gb,
                     threshold)
        emailed = False
        if threshold > 0 and size_gb >= threshold:
            last = ICP.get_param(
                'carddecks_images.repo_size_alert_last', '')
            due = force
            if not due:
                try:
                    due = datetime.fromisoformat(last) <= (
                        datetime.utcnow() - timedelta(days=7))
                except ValueError:
                    due = True
            recipients = self._alert_recipients() if due else []
            if recipients:
                self.env['mail.mail'].sudo().create({
                    'subject': 'Relational Games: images repo '
                               'reached %.2f GB' % size_gb,
                    'body_html':
                        '<p>The GitHub images repository <b>%s</b> '
                        'is now <b>%.2f GB</b>, at or above the '
                        '%.2f GB alert configured in Settings '
                        '&rarr; Card Decks Images.</p>'
                        '<p>GitHub recommends keeping repositories '
                        'under 5 GB. Time to plan moving the images '
                        '(e.g. to Cloudflare R2) before uploads '
                        'start failing. This alert repeats at most '
                        'once every 7 days while the repo stays '
                        'above the limit.</p>'
                        % (self.repo(), size_gb, threshold),
                    'email_to': ','.join(recipients),
                }).send()
                ICP.set_param(
                    'carddecks_images.repo_size_alert_last',
                    datetime.utcnow().isoformat())
                emailed = True
        return size_gb, threshold, emailed

    def _cron_check_repo_size(self):
        self.check_repo_size()
