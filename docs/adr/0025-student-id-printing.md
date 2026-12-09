# ADR 0025 · Student ID PDF printing

An authorized operator can download a single CR80 student card from the student profile. The card is 85.60 × 53.98 mm. The same permission allows a batch API request for up to 40 active students as A4 sheets with up to eight cards per page. The endpoint accepts only students in the current school and audits each card rendered.

The first template prints the school name, student name and admission number in English or Nepali. It excludes student photos, public identifiers and wallet credentials. PDF responses are marked no-store. The endpoint renders small requests immediately.

Enable the tenant feature flag `school-id-cards`. Refresh system grants with `python backend/manage.py seed_roles <tenant-slug>`. Owner and Admin receive the print permission by default. The route is `POST /api/v1/school/students/id-cards/`, with `student_ids`, optional `layout` of `card` or `sheet`, and optional `language` of `en` or `ne`.
