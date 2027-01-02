# -*- coding: utf-8 -*-
{
    'name': 'Card Decks Images',
    'version': '16.0.1.2.3',
    'author': 'Diogo Cordeiro',
    'summary': 'GitHub image storage: private-repo proxy and user uploads',
    'category': 'Website',
    # carddecks: deck/card models whose image URLs are rewritten to
    #   the proxy. website: public proxy + upload routes.
    # Deliberately depends on nothing else: subscription_plans,
    # carddecks_game_premium, carddecks_ai and carddecks_print depend
    # on this module, never the reverse (no cycles).
    'depends': ['carddecks', 'website'],
    'data': [
        'security/ir.model.access.csv',
        'security/rules.xml',
        'views/res_config_settings_views.xml',
        'views/image_upload_views.xml',
        'views/my_images_templates.xml',
        'views/draw_editor_templates.xml',
        'data/repo_size_cron.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'carddecks_images/static/src/js/image_upload.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
