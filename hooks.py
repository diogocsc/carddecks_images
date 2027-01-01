# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)

# Columns that may hold a raw.githubusercontent.com URL of the images
# repo. card_back_url / print_box_back_url belong to carddecks_print
# and only exist when that module is installed.
_COLUMNS = [
    ('carddecks_deck', 'url'),
    ('carddecks_card', 'url'),
    ('carddecks_deck', 'card_back_url'),
    ('carddecks_deck', 'print_box_back_url'),
]


def rewrite_raw_urls(cr, repo):
    """Point stored raw GitHub URLs at the /rg-images/ proxy.

    Idempotent: already-rewritten values no longer match the prefix.
    """
    prefix = 'https://raw.githubusercontent.com/%s/main/' % repo
    for table, column in _COLUMNS:
        cr.execute(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = %s AND column_name = %s",
            (table, column))
        if not cr.fetchone():
            continue
        cr.execute(
            'UPDATE "%s" SET "%s" = %%s || substring("%s" from %%s) '
            'WHERE "%s" LIKE %%s' % (table, column, column, column),
            ('/rg-images/', len(prefix) + 1, prefix + '%'))
        if cr.rowcount:
            _logger.info('carddecks_images: rewrote %s %s.%s URLs '
                         'to /rg-images/', cr.rowcount, table, column)


def post_init_hook(cr, registry):
    from odoo import api, SUPERUSER_ID
    env = api.Environment(cr, SUPERUSER_ID, {})
    repo = env['carddecks.images.github'].repo()
    rewrite_raw_urls(cr, repo)
