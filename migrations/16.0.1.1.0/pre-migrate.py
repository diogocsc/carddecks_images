# -*- coding: utf-8 -*-
"""Unlock the settings view before data reload.

A stored/noupdate copy of the Card Decks Images settings view
would hide the new repo-size alert fields after upgrade (same
failure seen with the featured carousel settings). Clearing
noupdate on exactly that view lets the upgrade write the current
arch. Idempotent; touches nothing else.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute(
        """
        UPDATE ir_ui_view v
           SET noupdate = FALSE
          FROM ir_model_data d
         WHERE d.model = 'ir.ui.view'
           AND d.res_id = v.id
           AND d.module = 'carddecks_images'
           AND d.name = 'res_config_settings_view_form_carddecks_images'
           AND v.noupdate IS TRUE
        """)
    if cr.rowcount:
        _logger.info(
            'carddecks_images 16.0.1.1.0: unlocked settings view')
