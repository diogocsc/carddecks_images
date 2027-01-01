# carddecks_images

GitHub image storage for Relational Games card decks.

- Images live in the `diogocsc/relationalgames_images` repository,
  which may be **private**. Browsers never read GitHub directly:
  the public proxy `GET /rg-images/<path>` fetches each image with
  the configured token (Settings -> Card Decks Images) and serves
  it with cache headers, `nosniff` and a sandboxed CSP (uploaded
  SVG cannot run script in our origin).
- Registered users (Free included) upload images from the deck/card
  editor; files land in `users/<user_id>/<uuid>.<ext>` (JPG, PNG,
  WebP, GIF or SVG, max 5 MB, magic bytes checked) and the editor
  fills the image URL with the proxy URL.
- Every user upload is registered in the DB
  (`carddecks.image.upload`: user, path, original name, size,
  MIME type, state) so it can be listed/deleted by the owner at
  `/my/images`, moderated by the admin (backend menu
  Card Decks Images -> Image Uploads) and counted against the
  per-user quota (Settings -> Card Decks Images, default 200,
  0 = unlimited). Deleting removes the GitHub file and marks the
  record deleted.
- AI-generated images (`carddecks_ai`) commit through the same
  gateway and also get proxy URLs.
- On install, stored `raw.githubusercontent.com/.../main/...` URLs
  in deck/card (and print card-back/box-back) fields are rewritten
  to `/rg-images/...` (idempotent).

Depends only on `carddecks` + `website`; `subscription_plans`,
`carddecks_game_premium`, `carddecks_ai` and `carddecks_print`
depend on it, never the reverse.

Sequence: install this module and upgrade the dependents in
staging, verify images, then production, and only then make
`relationalgames_images` private. The GitHub token needs Contents
read/write on that repo.
